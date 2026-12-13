"""Vendor-neutral field tools: override sweep, network scan analysis, clock check, alarm audit,
points-list export and settings snapshots. Pure functions over stored data, so they can be
tested without a controller; server.py wraps them as tools.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from .vendor_names import vendor_label

# ASHRAE 135, clause 19.2.1.1: standard use of the 16 command priorities
STANDARD_PRIORITIES = {
    1: "Manual life safety", 2: "Automatic life safety", 5: "Critical equipment control",
    6: "Minimum on/off", 8: "Manual operator",
}


def priority_meaning(p: int, vendor: dict[int, str] | None = None) -> str:
    if vendor and p in vendor:
        return vendor[p]
    return STANDARD_PRIORITIES.get(p, "Available (site or vendor use)")


# ------------------------------------------------------------------ override sweep
MANUAL_WORDS = ("manual", "override", "operator")


def analyze_overrides(rows: list[dict], *, ours: dict[int, dict], our_priority: int,
                      vendor_priorities: dict[int, str] | None = None) -> dict:
    """rows: point name/units/object_type plus priority_array, relinquish_default, out_of_service.

    ours: point_id -> active override placed through this tool (active_overrides table).
    "In hand" means a manual slot is in control: priorities 1-7 (life safety and critical), this tool's write
    priority, or a slot the vendor's own tools use for manual/override writes. Anything else in control is
    the controller's or supervisor's own logic or schedules.
    """
    manual = {8, our_priority} | {p for p, m in (vendor_priorities or {}).items()
                                  if any(w in m.lower() for w in MANUAL_WORDS)}
    in_hand, oos, life_safety, odd_rd, unknown, logic = [], [], [], [], [], []
    by_priority: Counter = Counter()
    for r in rows:
        pa = r.get("priority_array")
        if r.get("out_of_service"):
            oos.append(r["name"])
        if pa is None:
            unknown.append(r["name"])
            continue
        slots = [(i + 1, v) for i, v in enumerate(pa) if v is not None]
        for p, _v in slots:
            by_priority[p] += 1
        # the lowest slots belong to the controller's own logic/schedule on many vendors; report the
        # highest-priority (lowest number) slot as what is in control
        if slots:
            active_p, active_v = slots[0]
            item = {"point": r["name"], "in_control": {"priority": active_p, "value": active_v,
                                                       "meaning": priority_meaning(active_p, vendor_priorities)},
                    "slots": {str(p): v for p, v in slots}}
            mine = ours.get(r["id"])
            if mine and mine.get("priority") in [p for p, _ in slots]:
                item["placed_by"] = "this tool (list_active_overrides)"
            elif any(p == our_priority for p, _ in slots):
                item["placed_by"] = f"someone else at priority {our_priority} (not through this tool)"
            if active_p <= 7:
                life_safety.append(item)
            elif active_p in manual or any(p in manual for p, _ in slots[:1]):
                in_hand.append(item)
            else:
                logic.append({"point": r["name"], "priority": active_p, "value": active_v,
                              "meaning": item["in_control"]["meaning"]})
                if "placed_by" in item:  # a manual slot under the logic's: still worth seeing
                    in_hand.append(item)
        rd = r.get("relinquish_default")
        if isinstance(rd, (int, float)) and r.get("object_type", "").startswith("analog") \
                and re.search(r"(?i)temp|degrees|sp\b|setp|_sp|stpt", f"{r['name']} {r.get('units', '')}") and rd == 0:
            odd_rd.append({"point": r["name"], "relinquish_default": rd,
                           "why": "a temperature or setpoint that falls back to 0 when every slot is released"})
    summary = {"commandable_points": len(rows), "in_hand": len(in_hand), "priorities_1_to_7": len(life_safety),
               "commanded_by_logic": len(logic), "out_of_service": len(oos),
               "slots_by_priority": {str(k): by_priority[k] for k in sorted(by_priority)}}
    out: dict[str, Any] = {"summary": summary}
    if life_safety:
        out["priorities_1_to_7"] = life_safety[:50]
    out["in_hand"] = in_hand[:100]
    if logic:
        out["commanded_by_logic"] = logic[:100]
    cut = [k for k, v in (("in_hand", in_hand), ("commanded_by_logic", logic)) if len(v) > 100]
    if cut:
        out["truncated"] = f"Lists cut at 100 entries: {', '.join(cut)} (see summary for the full counts)."
    if oos:
        out["out_of_service"] = oos[:100]
    if odd_rd:
        out["suspect_relinquish_defaults"] = odd_rd[:50]
    if unknown:
        out["no_priority_array_read"] = unknown[:50]
    return out


# ------------------------------------------------------------------ network scan
def parse_address(addr: str) -> tuple[str, str]:
    """'2001:5' -> ('2001', '5') (MS/TP network 2001, MAC 5); '10.0.0.5' -> ('IP', '10.0.0.5')."""
    m = re.fullmatch(r"(\d{1,5}):(.+)", addr or "")  # 'net:mac' (a dotted IP never matches \d{1,5}:)
    if m:
        return m.group(1), m.group(2)
    return "IP", addr


def analyze_network(devices: list[dict]) -> dict:
    """devices: network_devices rows. Finds duplicate instances, MS/TP MAC gaps and quiet devices."""
    by_inst: dict[int, list[str]] = defaultdict(list)
    nets: dict[str, list[str]] = defaultdict(list)
    # duplicates and MAC maps only from devices that answered the last scan: a re-addressed controller's old
    # row must not look like a second device
    for d in (x for x in devices if not x.get("missed")):
        by_inst[int(d["device_instance"])].append(d["address"])
        net, mac = parse_address(d["address"])
        nets[net].append(mac)
    dup = [{"device_instance": k, "addresses": sorted(v)} for k, v in by_inst.items() if len(set(v)) > 1]
    networks = []
    for net, macs in sorted(nets.items()):
        entry: dict[str, Any] = {"network": net, "devices": len(macs)}
        nums = sorted(int(m) for m in macs if re.fullmatch(r"\d+", m))
        if net != "IP" and nums and len(nums) == len(macs):
            entry["macs"] = nums
            entry["highest_mac"] = nums[-1]
            gaps = [n for n in range(nums[0], nums[-1]) if n not in set(nums)]
            if gaps:
                entry["mac_gaps"] = gaps[:40]
            if nums[-1] > 127:
                entry["note"] = ("MACs above 127 are slave-only on MS/TP: those devices never get the token and "
                                 "only answer when asked.")
            dupm = [m for m, c in Counter(nums).items() if c > 1]
            if dupm:
                entry["duplicate_macs"] = dupm
        networks.append(entry)
    unset = [d["address"] for d in devices if not d.get("missed") and int(d["device_instance"]) == 4194303]
    quiet = [{"address": d["address"], "device_instance": d["device_instance"], "name": d.get("name"),
              "missed_scans": d["missed"]} for d in devices if d.get("missed")]
    out: dict[str, Any] = {"devices": len(devices), "answering": sum(1 for d in devices if not d.get("missed")),
                           "networks": networks}
    if dup:
        out["duplicate_instances"] = dup
    if unset:
        out["unset_instance"] = {"addresses": unset, "note": "Device instance 4194303 is BACnet's wildcard ('not "
                                 "set'): a device answering with it has not been given its own instance."}
    if quiet:
        out["not_answering_now"] = quiet[:100]
    vendors = Counter(vendor_label(d.get("vendor_id"), d.get("vendor")) for d in devices)
    out["by_vendor"] = dict(vendors.most_common())
    return out


# ------------------------------------------------------------------ clock
def clock_audit(clock: dict, tz_name: str | None) -> dict:
    """Device local time vs this computer's clock in the site's time zone."""
    out: dict[str, Any] = {}
    laptop = datetime.fromtimestamp(float(clock["laptop_utc_ts"]), tz=timezone.utc)
    tz = None
    if tz_name:
        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(tz_name)
        except Exception:
            tz = None
    local = laptop.astimezone(tz) if tz else laptop.astimezone()
    out["site_time_here"] = local.strftime("%Y-%m-%d %H:%M:%S %Z")
    stamp = clock.get("stamp")
    if not stamp:
        out["problem"] = "The device would not give its local date and time."
        return out
    y, mo, d, h, mi, s, hs = stamp
    try:
        dev = datetime(y, mo, d, h, mi, s, (hs or 0) * 10000, tzinfo=local.tzinfo)
    except (TypeError, ValueError):
        out["problem"] = f"The device reports an impossible date/time {stamp}; its clock may have lost its setting."
        return out
    out["device_time"] = dev.strftime("%Y-%m-%d %H:%M:%S")
    drift = (dev.replace(tzinfo=None) - local.replace(tzinfo=None)).total_seconds()
    out["drift_s"] = round(drift, 1)
    findings = []
    if abs(drift) >= 3000 and abs(abs(drift) - 3600) < 300:
        findings.append("About one hour out: a daylight saving setting or time zone mismatch, not drift.")
    elif abs(drift) > 300:
        findings.append("More than 5 minutes out: schedules and trend timestamps will be off. Check time sync "
                        "from the supervisor, or set the clock.")
    elif abs(drift) > 60:
        findings.append("More than a minute out; fine for most schedules, but time sync is not reaching it.")
    if "utc_offset_min" in clock and tz:
        # ASHRAE 135 (Device object, UTC_Offset): minutes between local STANDARD time and UTC, positive west of
        # Greenwich, so Winnipeg (UTC-6) is +360 all year; daylight time is carried by Daylight_Savings_Status.
        offs = [datetime(local.year, m, 15, 12, tzinfo=tz).utcoffset() for m in (1, 7)]
        std = -int(min(o for o in offs if o is not None).total_seconds() // 60)
        now_off = -int(local.utcoffset().total_seconds() // 60)
        out["utc_offset_min"] = clock["utc_offset_min"]
        if clock["utc_offset_min"] == now_off and now_off != std:
            findings.append(f"UTC offset is {clock['utc_offset_min']} min, which includes daylight time; BACnet "
                            f"expects the standard-time offset ({std}) with the DST flag set. Check how the "
                            "controller's time sync applies DST, or times may be an hour out.")
        elif clock["utc_offset_min"] == -std and std != 0:
            findings.append(f"UTC offset is {clock['utc_offset_min']} min: the sign is reversed ({std} expected; "
                            "BACnet counts minutes west of Greenwich as positive). Some controllers do this; check "
                            "the time-sync settings if times are off.")
        elif clock["utc_offset_min"] != std:
            findings.append(f"UTC offset is {clock['utc_offset_min']} min; {std} is expected for {tz_name} "
                            "(minutes from local standard time to UTC, positive west of Greenwich).")
    if "dst" in clock and tz:
        in_dst = bool(local.dst() and local.dst().total_seconds())
        out["dst_flag"] = clock["dst"]
        if clock["dst"] != in_dst:
            findings.append(f"Daylight saving flag is {clock['dst']}, but {tz_name} is "
                            f"{'in' if in_dst else 'not in'} daylight time now.")
    out["findings"] = findings or ["Clock agrees with this computer."]
    return out


# ------------------------------------------------------------------ alarm audit
def alarm_audit(alarms: list[dict], since: float, until: float) -> dict:
    """alarms: rows from the alarms table (point name joined as 'name')."""
    rows = [a for a in alarms if a["start_ts"] >= since]
    by_point = Counter(a["name"] for a in rows)
    short = Counter(a["name"] for a in rows if a.get("end_ts") and a["end_ts"] - a["start_ts"] < 60)
    open_now = [a for a in alarms if a.get("end_ts") is None]
    total = len(rows)
    top = by_point.most_common(15)
    out: dict[str, Any] = {"alarms": total, "points_alarming": len(by_point),
                           "top_sources": [{"point": n, "count": c} for n, c in top]}
    if total and top:
        share = sum(c for _, c in by_point.most_common(max(1, len(by_point) // 10))) / total
        out["top_10pct_share"] = round(share, 2)
        if share > 0.5 and len(by_point) >= 5:
            out["note"] = ("A few points make most of the alarms: tune those (delay, deadband, or suppress while "
                           "the equipment is off) before anything else.")
    if short:
        out["cleared_within_60s"] = [{"point": n, "count": c} for n, c in short.most_common(15)]
    if open_now:
        oldest = sorted(open_now, key=lambda a: a["start_ts"])[:15]
        out["still_open"] = [{"point": a["name"], "kind": a.get("kind"),
                              "open_hours": round((until - a["start_ts"]) / 3600, 1)} for a in oldest]
    days = max((until - since) / 86400, 1e-9)
    out["per_day"] = round(total / days, 1)
    return out


# ------------------------------------------------------------------ export
EDE_HEADER = ["keyname", "device obj.-instance", "object-name", "object-type", "object-instance", "description",
              "present-value-default", "min-present-value", "max-present-value", "settable", "supports COV",
              "hi-limit", "low-limit", "state-text-reference", "unit-code", "vendor-specific-address"]
TYPE_NUM = {"analog-input": 0, "analog-output": 1, "analog-value": 2, "binary-input": 3, "binary-output": 4,
            "binary-value": 5, "multi-state-input": 13, "multi-state-output": 14, "multi-state-value": 19}


def unit_code(name: str) -> str:
    if not name:
        return ""
    try:
        from bacpypes3.basetypes import EngineeringUnits

        v = EngineeringUnits._enum_map.get(name)  # type: ignore[attr-defined]
        return "" if v is None else str(int(v))
    except Exception:
        return ""


def points_csv(points: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = ["name", "object", "object_type", "instance", "description", "units", "commandable", "equip",
            "value", "tags"]
    w.writerow(cols)
    for p in points:
        w.writerow([p.get(c, "") for c in cols])
    return buf.getvalue()


def points_ede(points: list[dict], device_instance: int | None, project: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["#Engineering-Data-Exchange - B.I.G.-EU"])
    w.writerow(["PROJECT_NAME", project])
    w.writerow(["VERSION_OF_REFERENCEFILE", "1"])
    w.writerow(["TIMESTAMP_OF_LAST_CHANGE", datetime.now().strftime("%Y-%m-%d")])
    w.writerow(["AUTHOR_OF_LAST_CHANGE", "niagara-mcp"])
    w.writerow(["VERSION_OF_LAYOUT", "2.3"])
    w.writerow(["#mandatory"] + ["mandatory"] * 4 + ["optional"] * (len(EDE_HEADER) - 5))
    w.writerow(["# " + EDE_HEADER[0], *EDE_HEADER[1:]])
    for p in points:
        if p["object_type"] not in TYPE_NUM:
            continue
        w.writerow([p["name"], device_instance or "", p["name"], TYPE_NUM[p["object_type"]], p["instance"],
                    p.get("description", ""), "", "", "", "Y" if p.get("commandable") else "N", "", "", "", "",
                    unit_code(p.get("units", "")), ""])
    return buf.getvalue()


# ------------------------------------------------------------------ settings snapshot
def compare_snapshots(before: dict, after: dict, tolerance: float = 1e-3) -> dict:
    """Snapshots: {"identity": {...}, "points": {name: {"object", "value", "relinquish_default", "slots"}}}."""
    out: dict[str, Any] = {}
    idiff = {k: {"before": before["identity"].get(k), "after": after["identity"].get(k)}
             for k in sorted(set(before["identity"]) | set(after["identity"]))
             if k not in ("read_ts",) and before["identity"].get(k) != after["identity"].get(k)}
    if idiff:
        out["identity_changed"] = idiff
    bp, ap = before["points"], after["points"]
    missing = sorted(set(bp) - set(ap))
    new = sorted(set(ap) - set(bp))
    changed = []
    for name in sorted(set(bp) & set(ap)):
        b, a = bp[name], ap[name]
        for key in ("object", "value", "relinquish_default", "slots"):
            vb, va = b.get(key), a.get(key)
            if isinstance(vb, (int, float)) and isinstance(va, (int, float)):
                if abs(float(vb) - float(va)) <= tolerance:
                    continue
            elif vb == va:
                continue
            changed.append({"point": name, "what": key, "before": vb, "after": va})
    if missing:
        out["missing_now"] = missing[:100]
    if new:
        out["new_points"] = new[:100]
    if changed:
        out["values_changed"] = changed[:200]
    out["summary"] = {"points_before": len(bp), "points_after": len(ap), "missing_now": len(missing),
                      "new_points": len(new), "values_changed": len(changed)}
    if not (idiff or missing or new or changed):
        out["result"] = "Identical: same identity, same points, same writable values."
    return out

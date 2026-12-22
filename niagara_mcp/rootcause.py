"""Which alarms belong together, and what most likely started them.

Three ideas, in order: a point that is both in-alarm and in fault is one problem; points of one controller that all went
into fault together are a lost controller; and a pump, boiler or fan that is called to run but is not running explains
the temperature alarms downstream of it. Everything else is listed on its own. "Likely" is meant: this is reasoning
from which equipment serves what in general, not from the piping drawing.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Any

from . import db, fdd, tagger

TOGETHER_S = 180.0   # faults this close in time started together
SETTLE_S = 120.0


def merge(rows: list[dict]) -> list[dict]:
    """One row per problem: BACnet sets in-alarm as well whenever a point's event state is fault."""
    faults = defaultdict(list)
    for r in rows:
        if r["kind"] == "fault":
            faults[r["point_id"]].append(r)
    out = []
    for r in rows:
        if r["kind"] == "in-alarm" and (r.get("event_state") in (None, "", "fault")) and any(
                abs(f["start_ts"] - r["start_ts"]) <= 5 for f in faults[r["point_id"]]):
            continue
        out.append(r)
    return out


def device_of(name: str, equip: str | None) -> str | None:
    """The controller a point most likely sits on: the device in a slot path, else its equipment."""
    m = tagger.NIAGARA_SLOT_RE.match(name or "")
    return m.group(1) if m else equip


def _burst(rows: list[dict]) -> list[dict]:
    """The largest set of rows that started within TOGETHER_S of each other; the latest one if two are equal.
    Going by the oldest would let one fault from last month hide what went down today."""
    rows = sorted(rows, key=lambda r: r["start_ts"])
    best: list[dict] = []
    for i, r in enumerate(rows):
        run = [x for x in rows[i:] if x["start_ts"] - r["start_ts"] <= TOGETHER_S]
        if len(run) >= len(best):
            best = run
    return best


def _down(conn: sqlite3.Connection, active: list[dict]) -> tuple[list[dict], set[int]]:
    total: dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT name, equip_id FROM points WHERE present=1"):
        dev = device_of(r["name"], r["equip_id"])
        if dev:
            total[dev] += 1
    by_dev: dict[str, list[dict]] = defaultdict(list)
    for a in active:
        dev = device_of(a["name"], a["equip_id"])
        if a["kind"] == "fault" and dev:
            by_dev[dev].append(a)
    groups, used = [], set()
    for dev, rows in by_dev.items():
        ids = {r["point_id"] for r in rows}     # a point that was already in fault went down with the rest
        together = _burst(rows)
        start = min(r["start_ts"] for r in together)
        if len({r["point_id"] for r in together}) >= max(3, len(ids) / 2) and len(ids) >= 0.8 * total[dev]:
            groups.append({"kind": "controller_lost", "equip": dev, "start_ts": start, "alarms": len(ids),
                           "points": sorted({r["name"] for r in rows}),
                           "cause": f"{dev}: all of its points went into fault together ({len(ids)} of {total[dev]}). The "
                                    "station has most likely lost the controller. Check its power and its network connection "
                                    "(network_scan shows what still answers)."})
            used |= {id(r) for r in rows}
    near = _burst(groups)
    if len(near) >= 3:
        names = ", ".join(sorted(g["equip"] for g in near))
        first = min(g["start_ts"] for g in near)
        # a controller can carry a point or two of other equipment: they went at the same moment
        extra = [a for a in active if a["kind"] == "fault" and id(a) not in used and abs(a["start_ts"] - first) <= TOGETHER_S]
        used |= {id(a) for a in extra}
        points = sorted({p for g in near for p in g["points"]} | {a["name"] for a in extra})
        groups = [g for g in groups if g not in near] + [{
            "kind": "network_lost", "equip": None, "start_ts": first, "alarms": len(points), "points": points,
            "cause": f"{len(near)} controllers were lost at the same time ({names}). Look for one shared cause: the trunk, "
                     "a router or switch, or a power supply."}]
    return groups, used


def _not_running(conn: sqlite3.Connection, now: float) -> list[dict]:
    """Fans, pumps and boilers that are commanded on but not proving, or that report their own alarm."""
    points = fdd._load_points(conn, None)
    kinds = {r["id"]: r["kind"] for r in conn.execute("SELECT id, kind FROM equips")}
    cur = {r["point_id"]: r for r in conn.execute("SELECT point_id, value, ts, status_flags FROM current")}
    out = []
    for equip, pts in fdd._by_equip(points).items():
        kind = kinds.get(equip) or ""
        for cmd, sts in fdd._pair_run_points(pts):
            c, s = cur.get(cmd["id"]), cur.get(sts["id"])
            if not c or not s or c["value"] is None or s["value"] is None or "fault" in (s["status_flags"] or ""):
                continue
            if c["value"] > 0.5 and s["value"] <= 0.5:
                began = conn.execute("SELECT MAX(ts) AS t FROM readings WHERE point_id IN (?,?) AND ts<=? AND "
                                     "((point_id=? AND value<=0.5) OR (point_id=? AND value>0.5))",
                                     (cmd["id"], sts["id"], now, cmd["id"], sts["id"])).fetchone()["t"]
                if began is None or now - began >= SETTLE_S:
                    what = "fan" if "fan" in cmd["m"] else "pump" if "pump" in cmd["m"] or "Pump" in kind else kind
                    out.append({"equip": equip, "kind": kind, "what": what, "m": cmd["m"], "since": began,
                                "text": f"{cmd['name']} is on but {sts['name']} does not prove"})
        for p in pts:
            c = cur.get(p["id"])
            if "alarm" in p["m"] and fdd._is_binary(p) and c and c["value"] is not None and c["value"] > 0.5 \
                    and kind in ("boiler", "chiller", "ahu", "rtu", "mau"):
                out.append({"equip": equip, "kind": kind, "what": kind, "m": p["m"], "since": None, "alarm": True, "point": p["name"],
                            "text": f"{p['name']} is active"})
    return out


def _explains(cause: dict, a: dict, tags: set[str], kinds: dict) -> bool:
    if a["equip_id"] == cause["equip"] and "alarm" not in tags:
        return True
    if "temp" not in tags:
        return False
    low, high = a.get("event_state") == "low-limit", a.get("event_state") == "high-limit"
    kind = cause["kind"]
    if kind in ("hwPump", "boiler"):
        return low and not tags & {"chilled", "outside"}
    if kind in ("chwPump", "chiller", "coolingTower", "cwPump"):
        return high and not tags & {"hot", "outside"}
    if kind in ("ahu", "mau") and (cause.get("alarm") or not cause["m"] & {"return", "exhaust"}):
        return kinds.get(a["equip_id"]) == "vav" and "zone" in tags and (low or high)
    return False


def group(conn: sqlite3.Connection, rows: list[dict], now: float | None = None) -> list[dict]:
    """rows: active alarm rows (point_id, name, equip_id, kind, event_state, start_ts). Largest group first."""
    now = now or db.now()
    active = merge(rows)
    groups, used = _down(conn, active)
    rest = [a for a in active if id(a) not in used]
    lost = {g["equip"] for g in groups}
    tags = {r["id"]: fdd.markers(db.jl(r["tags"]) or db.jl(r["proposed"]).get("tags", {}))
            for r in conn.execute("SELECT id, tags, proposed FROM points")}
    kinds = {r["id"]: r["kind"] for r in conn.execute("SELECT id, kind FROM equips")}
    causes = [c for c in _not_running(conn, now) if c["equip"] not in lost]
    # upstream first: water plant, then air handler, then the rest
    order = {"hwPump": 0, "chwPump": 0, "cwPump": 0, "boiler": 1, "chiller": 1, "ahu": 2, "mau": 2, "rtu": 2}
    merged: dict[str, dict[str, Any]] = {}
    for c in sorted(causes, key=lambda c: order.get(c["kind"], 3)):
        g = merged.setdefault(c["equip"], {"kind": "equipment_not_running", "equip": c["equip"], "start_ts": c["since"],
                                           "points": [], "alarms": 0, "texts": [], "causes": []})
        g["texts"].append(c["text"])
        g["causes"].append(c)
    for g in merged.values():
        own = {c.get("point") for c in g["causes"]}
        mine = [a for a in rest if a["name"] in own]
        rest = [a for a in rest if a not in mine]
        hits = [a for a in rest if any(_explains(c, a, tags.get(a["point_id"], set()), kinds) for c in g["causes"])]
        g["points"] = sorted({a["name"] for a in hits + mine})
        g["alarms"] = len(hits) + len(mine)
        rest = [a for a in rest if a not in hits]
        g["cause"] = f"{g['equip']}: {'; '.join(dict.fromkeys(g.pop('texts')))}." + (
            f" This likely explains {len(hits)} alarm{'s' if len(hits) != 1 else ''} downstream. Fix this first." if hits else
            "" if mine else " No alarm on the station shows this.")
        g.pop("causes")
        groups.append(g)
    groups.sort(key=lambda g: -g["alarms"])
    if rest:
        groups.append({"kind": "unexplained", "equip": None, "start_ts": min(a["start_ts"] for a in rest), "alarms": len(rest),
                       "points": sorted({a["name"] for a in rest}), "cause": "No shared cause found; treat these one by one."})
    return groups


def active_rows(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT a.*, p.name, p.equip_id FROM alarms a JOIN points p ON p.id=a.point_id WHERE a.end_ts IS NULL "
        "AND p.present=1 ORDER BY a.start_ts")]

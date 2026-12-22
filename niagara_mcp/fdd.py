"""Fault detection and diagnostics (FDD) over the stored point history.

A small set of rule-based checks a technician would run by eye on trend logs:
simultaneous heating and cooling, a run command its status does not follow,
short cycling, a stuck (flatlined) sensor and values outside a plausible range.

Everything here reads the database only: no network, no writes. Points are
picked by their Haystack tags, so the checks work on any equipment the tagger
has classified. Readings are deadband/heartbeat compressed, so each series is
treated as a step function: a value holds until the next stored row. The
`current` table can add one newer value than the last stored row.
"""

from __future__ import annotations

import bisect
import itertools
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from . import db, pointhistory
from .tagger import norm_key

DEFAULTS: dict[str, Any] = {
    "window_hours": 24,
    "min_duration_min": 15,
    "sample_min": 5,
    "valve_open_pct": 10.0,
    "flatline_hours": 6,
    "max_starts_per_hour": 6,
    "temp_c_range": [-45.0, 130.0],
    "humidity_range": [0.0, 100.0],
    # a stored value is trusted for at most this long after its row (the poller
    # writes a heartbeat row about every 15 min, so a longer gap means it was down)
    "stale_min": 60,
}

RULES = ("simultaneous_heating_cooling", "command_status_mismatch", "short_cycling", "flatline_sensor", "out_of_range",
         "leaking_valve", "mixed_air_mismatch", "off_setpoint", "airflow_off_setpoint")
UNIT_RULES = RULES[5:]  # rules that compare several points of one unit (fddrules.py)
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
SETTLE_S = 120.0  # grace after a command change before a status mismatch counts
PCT_TOLERANCE = 0.01
ANALOG_QUANTITIES = ("temp", "pressure", "humidity", "flow")
# markers that tell two fans (or two pumps) on one equip apart
QUALIFIERS = {"discharge", "supply", "return", "exhaust", "outside", "relief", "hot", "chilled", "condenser",
              "domestic", "primary", "secondary", "lead", "lag"}


# ---------------------------------------------------------------- helpers
def markers(tags: dict[str, Any]) -> set[str]:
    return {k for k, v in tags.items() if v is True}


def _settings(settings: dict | None) -> dict:
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (settings or {}).items() if v is not None})
    return merged


def _fmt_min(minutes: float) -> str:
    if minutes >= 120:
        return f"{minutes / 60:.1f} h"
    return f"{minutes:.0f} min"


def _is_binary(point: dict) -> bool:
    return str(point["object_type"]).startswith("binary")


@dataclass
class Series:
    """A point's step-function history: sorted (ts, value) rows, the first one
    possibly from before the window so the value at the window start is known."""

    rows: list[tuple[float, float | None]]
    stale_s: float
    _ts: list[float] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._ts = [r[0] for r in self.rows]

    def at(self, t: float) -> float | None:
        """The value holding at time t, or None when unknown or stale."""
        i = bisect.bisect_right(self._ts, t) - 1
        if i < 0:
            return None
        ts, value = self.rows[i]
        if t - ts > self.stale_s:
            return None
        return value

    def in_window(self, start_ts: float, end_ts: float) -> list[tuple[float, float | None]]:
        return [r for r in self.rows if start_ts <= r[0] <= end_ts]

    def changes(self) -> list[float]:
        """Times the value changed from the row before it."""
        out = []
        for (_, a), (t, b) in itertools.pairwise(self.rows):
            if a is not None and b is not None and abs(a - b) > 1e-9:
                out.append(t)
        return out


class Context:
    """Shared state for one run: the window, the sample grid and cached series."""

    def __init__(self, conn: sqlite3.Connection, s: dict, start_ts: float, end_ts: float):
        self.conn = conn
        self.s = s
        self.start = float(start_ts)
        self.end = float(end_ts)
        self.step_s = max(1.0, float(s["sample_min"]) * 60.0)
        n = int((self.end - self.start) // self.step_s)
        self.grid = [self.start + i * self.step_s for i in range(max(0, n))]
        self.min_samples = max(1, int(-(-float(s["min_duration_min"]) * 60.0 // self.step_s)))
        self.no_data: set[int] = set()
        self.from_station: set[int] = set()  # points whose copied station history filled part of the window
        self._cache: dict[int, Series] = {}

    def series(self, point_id: int) -> Series:
        if point_id in self._cache:
            return self._cache[point_id]
        rows, from_station = pointhistory.point_rows(self.conn, point_id, self.start, self.end)
        if from_station:
            self.from_station.add(point_id)
        cur = self.conn.execute("SELECT value, ts FROM current WHERE point_id=?", (point_id,)).fetchone()
        if cur and cur["ts"] is not None and cur["value"] is not None:
            cts = float(cur["ts"])
            if (not rows or cts > rows[-1][0]) and cts <= self.end:
                rows.append((cts, cur["value"]))
        ser = Series(rows, float(self.s["stale_min"]) * 60.0)
        self._cache[point_id] = ser
        return ser

    def samples(self, point: dict) -> list[float | None] | None:
        """The point's value at every grid time, or None (and noted) when it has no data in the window."""
        ser = self.series(point["id"])
        vals = [ser.at(t) for t in self.grid]
        if all(v is None for v in vals):
            self.no_data.add(point["id"])
            return None
        return vals

    def spells(self, flags: list[bool]) -> tuple[int, float | None, float | None]:
        """(number of true samples, first true time, last true time)."""
        hits = [t for t, f in zip(self.grid, flags, strict=True) if f]
        return len(hits), (hits[0] if hits else None), (hits[-1] if hits else None)


def _finding(rule: str, severity: str, equip: str | None, points: list[str], message: str, evidence: dict,
             first_ts: float | None, last_ts: float | None, duration_min: float) -> dict:
    return {"rule": rule, "severity": severity, "equip": equip, "points": points, "message": message,
            "evidence": evidence, "first_ts": first_ts, "last_ts": last_ts, "duration_min": round(duration_min, 1)}


def _load_points(conn: sqlite3.Connection, equip: str | None) -> list[dict]:
    sql = "SELECT id, object_type, name, units, equip_id, tags FROM points WHERE present=1 AND tag_status != 'excluded'"
    out = []
    for r in conn.execute(sql + " ORDER BY equip_id, name"):
        p = dict(r)
        if equip and norm_key(p["equip_id"] or "") != norm_key(equip):   # AHU1, ahu-01 and AHU-1 are the same unit
            continue
        p["m"] = markers(db.jl(r["tags"]))
        out.append(p)
    return out


def _by_equip(points: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for p in points:
        if p["equip_id"]:
            groups.setdefault(p["equip_id"], []).append(p)
    return groups


def _on(v: float | None) -> bool | None:
    return None if v is None else v > 0.5


# ------------------------------------------------------------------ rules
def _valve_open(point: dict, v: float | None, open_pct: float) -> bool:
    if v is None:
        return False
    return v > 0.5 if _is_binary(point) else v > open_pct


def check_simultaneous_heating_cooling(ctx: Context, points: list[dict]) -> tuple[list[dict], int]:
    """Per equip: a heating valve and a cooling valve both commanded open at the same time."""
    findings: list[dict] = []
    checked = 0
    open_pct = float(ctx.s["valve_open_pct"])
    for equip, pts in _by_equip(points).items():
        valves = [p for p in pts if {"valve", "cmd"} <= p["m"]]
        heat = [p for p in valves if p["m"] & {"hot", "heating", "steam"}]
        cool = [p for p in valves if p["m"] & {"chilled", "cooling"}]
        if not heat or not cool:
            continue
        checked += 1
        for h in heat:
            hv = ctx.samples(h)
            if hv is None:
                continue
            for c in cool:
                cv = ctx.samples(c)
                if cv is None:
                    continue
                flags = [_valve_open(h, a, open_pct) and _valve_open(c, b, open_pct) for a, b in zip(hv, cv, strict=True)]
                n, first, last = ctx.spells(flags)
                if n < ctx.min_samples:
                    continue
                minutes = n * ctx.step_s / 60
                peak_h = max(a for a, f in zip(hv, flags, strict=True) if f)
                peak_c = max(b for b, f in zip(cv, flags, strict=True) if f)
                findings.append(_finding(
                    "simultaneous_heating_cooling", "high", equip, [h["name"], c["name"]],
                    f"{equip}: heating valve {h['name']} and cooling valve {c['name']} were both open more than "
                    f"{open_pct:g}% at the same time for {_fmt_min(minutes)} (peaks {peak_h:g}% heating, {peak_c:g}% cooling).",
                    {"overlap_min": round(minutes, 1), "valve_open_pct": open_pct, "peak_heating": peak_h,
                     "peak_cooling": peak_c, "samples": n},
                    first, last, minutes))
    return findings, checked


def _device_kind(m: set[str]) -> str | None:
    return "fan" if "fan" in m else "pump" if "pump" in m else None


def _pair_run_points(pts: list[dict]) -> list[tuple[dict, dict]]:
    """Match each binary run command on an equip to the run status of the same device."""
    cmds = [p for p in pts if _is_binary(p) and {"cmd", "run"} <= p["m"]]
    stats = [p for p in pts if _is_binary(p) and "run" in p["m"] and "sensor" in p["m"] and "cmd" not in p["m"]]
    pairs: list[tuple[dict, dict]] = []
    used: set[int] = set()
    for c in cmds:
        kind = _device_kind(c["m"])
        if kind is None:
            continue
        cands = [s for s in stats if _device_kind(s["m"]) == kind and s["id"] not in used]
        if not cands:
            continue

        def score(s: dict, c: dict = c) -> tuple[int, int]:
            differing = len((s["m"] & QUALIFIERS) ^ (c["m"] & QUALIFIERS))
            prefix = len(_common_prefix(s["name"].lower(), c["name"].lower()))
            return (-differing, prefix)

        cands.sort(key=score, reverse=True)
        if len(cands) > 1 and score(cands[0]) == score(cands[1]):
            continue  # ambiguous: two equally good statuses
        pairs.append((c, cands[0]))
        used.add(cands[0]["id"])
    if not pairs and len(cmds) == 1 and len(stats) == 1:
        pairs.append((cmds[0], stats[0]))
    return pairs


def _common_prefix(a: str, b: str) -> str:
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[:i]


def check_command_status_mismatch(ctx: Context, points: list[dict]) -> tuple[list[dict], int]:
    """Per equip: a run command its run status does not follow (after a short settling grace)."""
    findings: list[dict] = []
    checked = 0
    for equip, pts in _by_equip(points).items():
        for cmd, sts in _pair_run_points(pts):
            checked += 1
            cv, sv = ctx.samples(cmd), ctx.samples(sts)
            if cv is None or sv is None:
                continue
            changes = ctx.series(cmd["id"]).changes()
            on_off = off_on = 0
            flags = []
            for t, a, b in zip(ctx.grid, cv, sv, strict=True):
                ca, sb = _on(a), _on(b)
                bad = ca is not None and sb is not None and ca != sb
                if bad:
                    i = bisect.bisect_right(changes, t) - 1
                    if i >= 0 and t - changes[i] < SETTLE_S:
                        bad = False
                if bad:
                    if ca:
                        on_off += 1
                    else:
                        off_on += 1
                flags.append(bad)
            n, first, last = ctx.spells(flags)
            if n < ctx.min_samples:
                continue
            step = ctx.step_s / 60
            minutes = n * step
            parts = []
            if on_off:
                parts.append(f"commanded on but status off for {_fmt_min(on_off * step)}")
            if off_on:
                parts.append(f"commanded off but status on for {_fmt_min(off_on * step)}")
            findings.append(_finding(
                "command_status_mismatch", "high", equip, [cmd["name"], sts["name"]],
                f"{equip}: {sts['name']} did not follow {cmd['name']} for {_fmt_min(minutes)} ({'; '.join(parts)}).",
                {"mismatch_min": round(minutes, 1), "cmd_on_status_off_min": round(on_off * step, 1),
                 "cmd_off_status_on_min": round(off_on * step, 1), "settle_s": SETTLE_S},
                first, last, minutes))
    return findings, checked


def check_short_cycling(ctx: Context, points: list[dict]) -> tuple[list[dict], int]:
    """Binary run points that start (off -> on) more often per hour than allowed, over the window."""
    findings: list[dict] = []
    checked = 0
    limit = float(ctx.s["max_starts_per_hour"])
    for p in points:
        if not (_is_binary(p) and "run" in p["m"] and p["m"] & {"sensor", "cmd"}):
            continue
        checked += 1
        ser = ctx.series(p["id"])
        inside = ser.in_window(ctx.start, ctx.end)
        if not inside:
            ctx.no_data.add(p["id"])
            continue
        prev = ser.rows[0][1] if ser.rows and ser.rows[0][0] < ctx.start else None
        starts: list[float] = []
        for t, v in inside:
            if prev is not None and v is not None and prev <= 0.5 < v:
                starts.append(t)
            if v is not None:
                prev = v
        if len(starts) < 3:
            continue
        # per hour of data, not of window: a poller or history that covers half the window must not halve the rate
        times = [t for t, v in ser.rows if v is not None] + [ctx.end]
        covered = sum(min(b, ctx.end, a + ser.stale_s) - max(a, ctx.start) for a, b in itertools.pairwise(times)
                      if min(b, ctx.end, a + ser.stale_s) > max(a, ctx.start))
        # at least an hour (or the whole window, if shorter), so a few minutes of data cannot make a high rate
        hours = max(min(1.0, (ctx.end - ctx.start) / 3600.0), covered / 3600.0)
        rate = len(starts) / hours
        # the busiest single hour counts too, so an hour of hard cycling is not averaged away over a long window
        peak = max(bisect.bisect_left(starts, t + 3600) - i for i, t in enumerate(starts))
        if rate <= limit and peak <= limit:
            continue
        span_min = (starts[-1] - starts[0]) / 60
        why = (f"{rate:.1f} starts per hour on average" if rate > limit else
               f"{peak} starts in its busiest hour, {rate:.1f} per hour on average")
        findings.append(_finding(
            "short_cycling", "medium", p["equip_id"], [p["name"]],
            f"{p['name']} started {len(starts)} times in {_fmt_min(hours * 60)} ({why}; "
            f"limit {limit:g} per hour), which points to short cycling.",
            {"starts": len(starts), "window_hours": round(hours, 2), "starts_per_hour": round(rate, 2),
             "max_starts_per_hour": limit, "peak_starts_in_one_hour": peak},
            starts[0], starts[-1], span_min))
    return findings, checked


def check_flatline_sensor(ctx: Context, points: list[dict]) -> tuple[list[dict], int]:
    """Analog sensors whose value has not changed at all for at least flatline_hours."""
    findings: list[dict] = []
    checked = 0
    need_s = float(ctx.s["flatline_hours"]) * 3600.0
    for p in points:
        m = p["m"]
        if _is_binary(p) or not str(p["object_type"]).startswith("analog"):
            continue
        if "sensor" not in m or m & {"sp", "cmd"} or not m & set(ANALOG_QUANTITIES):
            continue
        checked += 1
        data = [(t, v) for t, v in ctx.series(p["id"]).in_window(ctx.start, ctx.end) if v is not None]
        if not data:
            ctx.no_data.add(p["id"])
            continue
        if len(data) < 2:
            continue
        values = [v for _, v in data]
        span = data[-1][0] - data[0][0]
        if max(values) - min(values) >= 1e-6 or span < need_s:
            continue
        minutes = span / 60
        findings.append(_finding(
            "flatline_sensor", "medium", p["equip_id"], [p["name"]],
            f"{p['name']} has read exactly {values[0]:g} for {_fmt_min(minutes)} ({len(data)} readings); "
            f"the sensor, its wiring or the input may be stuck.",
            {"value": values[0], "flat_hours": round(span / 3600, 2), "readings": len(data),
             "flatline_hours": float(ctx.s["flatline_hours"])},
            data[0][0], data[-1][0], minutes))
    return findings, checked


def _range_kind(p: dict, s: dict) -> tuple[str, float, float, str] | None:
    """(what, low, high, unit label) for a point the range rule applies to, else None. Temps are checked in °C."""
    m, units = p["m"], p["units"] or ""
    if not str(p["object_type"]).startswith("analog"):
        return None
    if "sensor" in m and "temp" in m and units in ("degrees-celsius", "degrees-fahrenheit", "degrees-kelvin"):
        lo, hi = s["temp_c_range"]
        return "temperature", float(lo), float(hi), "°C"
    if "sensor" in m and ("humidity" in m or units == "percent-relative-humidity"):
        lo, hi = s["humidity_range"]
        return "humidity", float(lo), float(hi), "%RH"
    if "cmd" in m and units == "percent":
        return "command", 0.0, 100.0, "%"
    return None


def _to_c(v: float, units: str) -> float:
    if units == "degrees-fahrenheit":
        return (v - 32.0) * 5.0 / 9.0
    if units == "degrees-kelvin":
        return v - 273.15
    return v


def check_out_of_range(ctx: Context, points: list[dict]) -> tuple[list[dict], int]:
    """Temperatures, humidities and percent commands outside a physically plausible range."""
    findings: list[dict] = []
    checked = 0
    for p in points:
        kind = _range_kind(p, ctx.s)
        if kind is None:
            continue
        what, lo, hi, label = kind
        checked += 1
        raw = ctx.samples(p)
        if raw is None:
            continue
        units = p["units"] or ""
        vals = [None if v is None else (_to_c(v, units) if what == "temperature" else v) for v in raw]
        tol = PCT_TOLERANCE if what == "command" else 0.0
        flags = [v is not None and (v < lo - tol or v > hi + tol) for v in vals]
        n, first, last = ctx.spells(flags)
        if n < ctx.min_samples:
            continue
        bad = [v for v, f in zip(vals, flags, strict=True) if f]
        worst = max(bad, key=lambda v: max(lo - v, v - hi))
        minutes = n * ctx.step_s / 60
        shown = f"{worst:.1f} {label}"
        if what == "temperature" and units == "degrees-fahrenheit":
            shown += f" ({worst * 9 / 5 + 32:.1f} °F)"
        findings.append(_finding(
            "out_of_range", "high", p["equip_id"], [p["name"]],
            f"{p['name']} read as far out as {shown}, outside the plausible {what} range of {lo:g} to {hi:g} {label}, "
            f"for {_fmt_min(minutes)}; check the sensor, wiring or scaling.",
            {"kind": what, "worst": round(worst, 2), "min": round(min(bad), 2), "max": round(max(bad), 2),
             "range": [lo, hi], "unit": label, "samples": n},
            first, last, minutes))
    return findings, checked


CHECKS = {
    "simultaneous_heating_cooling": check_simultaneous_heating_cooling,
    "command_status_mismatch": check_command_status_mismatch,
    "short_cycling": check_short_cycling,
    "flatline_sensor": check_flatline_sensor,
    "out_of_range": check_out_of_range,
    # rules that compare several points of one unit live in fddrules.py
    **{name: (lambda ctx, points, name=name: _unit_rule(name, ctx, points))
       for name in ("leaking_valve", "mixed_air_mismatch", "off_setpoint", "airflow_off_setpoint")},
}


def _unit_rule(name: str, ctx: Context, points: list[dict]) -> tuple[list[dict], int]:
    from . import fddrules  # it finds points with seqinfer, which itself builds on this module

    return fddrules.CHECKS[name](ctx, points)


# -------------------------------------------------------------------- API
def run(conn: sqlite3.Connection, settings: dict, start_ts: float, end_ts: float, *, equip: str | None = None) -> dict:
    """Run every FDD rule over [start_ts, end_ts] and return the findings, worst first.

    settings is the cfg["fdd"] dict; missing keys take the defaults. equip limits
    the run to one equip id (case-insensitive).
    """
    s = _settings(settings)
    notes: list[str] = []
    result: dict = {"window": {"start_ts": float(start_ts), "end_ts": float(end_ts)}, "findings": [],
                    "checked": {name: 0 for name in RULES}, "notes": notes}
    if end_ts <= start_ts:
        notes.append("The window is empty (end is not after start).")
        return result
    ctx = Context(conn, s, start_ts, end_ts)
    points = _load_points(conn, equip)
    if equip and not points:
        notes.append(f"No present, non-excluded points belong to equip {equip!r}.")
    findings: list[dict] = []
    for name, fn in CHECKS.items():
        found, checked = fn(ctx, points)
        findings += found
        result["checked"][name] = checked
    # a stuck sensor makes every rule that compares it with something else fire: keep the finding about the sensor
    stuck = {f["points"][0] for f in findings if f["rule"] == "flatline_sensor"}
    resting = [f for f in findings if f["rule"] in UNIT_RULES and stuck & set(f["points"])]
    if resting:
        findings = [f for f in findings if f not in resting]
        names = sorted({p for f in resting for p in f["points"]} & stuck)
        notes.append(f"{len(resting)} finding{'s' if len(resting) != 1 else ''} that compare{'s' if len(resting) == 1 else ''} "
                     f"other points with {', '.join(names)} left out, because that sensor looks stuck. Fix it, then run this again.")
    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), -f["duration_min"], f["rule"], f["points"]))
    result["findings"] = findings
    if ctx.no_data:
        n = len(ctx.no_data)
        notes.append(f"{n} point{'s' if n != 1 else ''} had no data in the window and {'were' if n != 1 else 'was'} skipped.")
    if ctx.from_station:
        n = len(ctx.from_station)
        notes.append(f"{n} point{'s' if n != 1 else ''} used the station's own history where the poller has no samples.")
    return result


def summarize(result: dict) -> str:
    """A short Markdown summary of a run() result."""
    w = result.get("window", {})
    lines = [f"**FDD window:** {db.iso(w.get('start_ts'))} to {db.iso(w.get('end_ts'))}", ""]
    findings = result.get("findings", [])
    checked = result.get("checked", {})
    checked_text = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in checked.items())
    if not findings:
        lines.append("No faults found.")
        lines.append("")
        lines.append(f"Checked: {checked_text}.")
    else:
        lines.append(f"{len(findings)} finding{'s' if len(findings) != 1 else ''}.")
        lines.append("")
        lines.append("| Severity | Rule | Equip | Points | Duration | Finding |")
        lines.append("|---|---|---|---|---|---|")
        for f in findings:
            msg = str(f["message"]).replace("|", "\\|")
            lines.append(f"| {f['severity']} | {f['rule'].replace('_', ' ')} | {f['equip'] or '-'} | "
                         f"{', '.join(f['points'])} | {_fmt_min(f['duration_min'])} | {msg} |")
        lines.append("")
        lines.append(f"Checked: {checked_text}.")
    for n in result.get("notes", []):
        lines.append(f"- {n}")
    return "\n".join(lines)

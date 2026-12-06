"""Energy summaries from electrical meters in the stored point history.

Finds the site's electrical meters (kWh counters and kW demand points, plus
station histories of a meter that has no exported point) and works out, for a
window: total kWh, kWh per local day, energy used outside occupied hours, peak
demand, baseload and cost.

Everything here reads the database only: no network, no writes. Readings are
deadband/heartbeat compressed, so each series is treated as a step function.

* kWh counters: consumption is the sum of the increments between consecutive
  samples. A drop is a counter reset or rollover: the reading after it is
  counted as a fresh count from 0. A single increment far above the window's
  typical demand (spike_factor x the median kW) is a glitch and is left out.
  Each increment is spread evenly over its interval when it is split into
  days, occupied / after-hours time and hours.
* kW points: the step function is integrated. A value holds until the next
  sample but for at most stale_min after it, so no energy is invented across
  an outage; that time counts as no data.

Day boundaries and occupied hours are local time in the site's time zone.
"""

from __future__ import annotations

import bisect
import itertools
import re
import sqlite3
import statistics
from datetime import date, datetime, time, timedelta
from typing import Any

import db

DEFAULTS: dict[str, Any] = {
    "occupied_days": [0, 1, 2, 3, 4],  # Monday = 0
    "occupied_start": "07:00",
    "occupied_end": "18:00",
    "rate_per_kwh": None,
    "currency": "CAD",
    "baseload_percentile": 10,
    # a stored value (or a counter interval) is trusted for at most this long;
    # the poller writes a heartbeat row about every 15 min, so a longer gap means it was down
    "stale_min": 60,
    # a single counter increment implying more than this many times the window's median kW is a glitch
    "spike_factor": 10.0,
}

ENERGY_UNITS = {"kilowatt-hours": 1.0, "watt-hours": 0.001, "megawatt-hours": 1000.0}
POWER_UNITS = {"kilowatts": 1.0, "watts": 0.001, "megawatts": 1000.0}
TAG_UNITS = {"kWh": ("energy", 1.0), "Wh": ("energy", 0.001), "MWh": ("energy", 1000.0),
             "kW": ("power", 1.0), "W": ("power", 0.001), "MW": ("power", 1000.0)}
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# name words that mark a value as something other than metered consumption or demand
NOT_METERED = {"peak", "max", "min", "limit", "sp", "setpoint", "target", "cmd"}
# name words for something that is not active electrical energy
NOT_ELEC = {"gas", "water", "steam", "btu", "thermal", "volt", "volts", "amp", "amps", "pf", "freq", "hz",
            "factor", "kva", "kvah", "kvar", "kvarh", "reactive", "apparent", "temp", "flow", "pressure"}
ENERGY_WORDS = {"energy", "consumption", "usage"}
POWER_WORDS = {"power", "demand"}
METER_WORDS = {"meter", "mtr", "elec", "electric", "electrical", "elecmeter", "pm", "em"}
# words dropped from a name to get the meter it belongs to ('Main_kW' and 'Main_kWh' -> 'main')
STEM_DROP = {"kw", "kwh", "wh", "mw", "mwh", "power", "energy", "demand", "consumption", "usage", "total"}


# ---------------------------------------------------------------- helpers
def markers(tags: dict[str, Any]) -> set[str]:
    return {k for k, v in tags.items() if v is True}


def _settings(settings: dict | None) -> dict:
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (settings or {}).items() if v is not None})
    return merged


def _words(text: str) -> tuple[set[str], set[str]]:
    """(raw words, raw + camelCase-split words), lower case. 'Elec_Meter_kWh' -> raw {elec, meter, kwh}.
    Unit words are only trusted from the raw split, so 'kWh' never yields a lone 'w'."""
    raw = [w for w in re.split(r"[^A-Za-z0-9]+|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])", text or "") if w]
    camel = [p for w in raw for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+", w)]
    low = {w.lower() for w in raw}
    return low, low | {w.lower() for w in camel}


def _history_kind(name: str, description: str) -> tuple[str, float] | None:
    """(kind, scale to kW / kWh) for an unlinked history that looks like an electrical meter, else None."""
    raw, every = _words(f"{name} {description}")
    if every & NOT_METERED or every & NOT_ELEC:
        return None
    if raw & {"kwh", "kwhr"}:
        return "energy", 1.0
    if "mwh" in raw:
        return "energy", 1000.0
    if "wh" in raw:
        return "energy", 0.001
    if "kw" in raw:
        return "power", 1.0
    if "mw" in raw:
        return "power", 1000.0
    if every & ENERGY_WORDS:
        return "energy", 1.0
    if every & POWER_WORDS:
        return "power", 1.0
    if every & METER_WORDS and every & {"meter", "mtr", "elecmeter"}:
        return "energy", 1.0
    return None


def _point_kind(row: sqlite3.Row) -> tuple[str, float] | None:
    units = row["units"] or ""
    m = markers(tags := db.jl(row["tags"]))
    raw, every = _words(row["name"])
    if str(row["object_type"]) == "analog-output" or m & {"sp", "cmd"} or every & NOT_METERED:
        return None
    if units in ENERGY_UNITS:
        return "energy", ENERGY_UNITS[units]
    if units in POWER_UNITS:
        return "power", POWER_UNITS[units]
    if units:
        return None  # some other quantity (kVA, amps...)
    if m & {"reactive", "apparent"} or "elec" not in m:
        return None
    unit_tag = tags.get("unit")
    if unit_tag in TAG_UNITS:
        return TAG_UNITS[unit_tag]
    if "energy" in m:
        return "energy", 1.0
    if "power" in m:
        return "power", 1.0
    return None


def _stem(name: str) -> str:
    return " ".join(w.lower() for w in re.split(r"[^A-Za-z0-9]+", name or "") if w and w.lower() not in STEM_DROP)


def _parse_hhmm(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(text))
    if not m or int(m.group(1)) > 24 or int(m.group(2)) > 59 or (int(m.group(1)) == 24 and int(m.group(2))):
        raise ValueError(f"Occupied time {text!r} is not HH:MM.")
    return int(m.group(1)), int(m.group(2))


def _percentile(values: list[float], pct: float) -> float | None:
    """Linear interpolation between closest ranks (as numpy's default)."""
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * max(0.0, min(100.0, float(pct))) / 100.0
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def _r(x: float | None, nd: int = 3) -> float | None:
    return None if x is None else round(x + 0.0, nd)


def _fmt_h(seconds: float) -> str:
    h = seconds / 3600
    if h < 2:
        return f"{seconds / 60:.0f} min"
    return f"{h:.1f} h" if h < 48 else f"{h / 24:.1f} days"


# --------------------------------------------------------------- calendar
class Calendar:
    """Local days of the window and the occupied spans in each, as epoch seconds."""

    def __init__(self, s: dict, tz, start: float, end: float):
        self.tz = tz
        sh, sm = _parse_hhmm(s["occupied_start"])
        eh, em = _parse_hhmm(s["occupied_end"])
        occ_days = {int(d) for d in s["occupied_days"]}
        first = datetime.fromtimestamp(start, tz).date()
        last = datetime.fromtimestamp(end, tz).date()
        self.days: list[tuple[date, float, float, list[tuple[float, float]]]] = []
        d = first
        while d <= last:
            d0 = self._epoch(d, 0, 0)
            d1 = self._epoch(d + timedelta(days=1), 0, 0)
            occ: list[tuple[float, float]] = []
            if d.weekday() in occ_days:
                a, b = self._epoch(d, sh, sm), self._epoch(d, eh, em)
                if (sh, sm) < (eh, em):
                    occ.append((a, b))
                elif (sh, sm) > (eh, em):  # an overnight shift: the morning end, then the evening start
                    occ += [(d0, b), (a, d1)]
            if d1 > start and d0 < end:
                self.days.append((d, d0, d1, occ))
            d += timedelta(days=1)
        self.starts = [x[1] for x in self.days]

    def _epoch(self, d: date, h: int, m: int) -> float:
        if h == 24:
            d, h = d + timedelta(days=1), 0
        return datetime.combine(d, time(h, m), tzinfo=self.tz).timestamp()

    def day_index(self, t: float) -> int:
        return bisect.bisect_right(self.starts, t) - 1

    def split(self, a: float, b: float):
        """Yield (day index, seconds, occupied seconds) for the span [a, b)."""
        i = max(0, self.day_index(a))
        while i < len(self.days) and self.days[i][1] < b:
            _, d0, d1, occ = self.days[i]
            lo, hi = max(a, d0), min(b, d1)
            if hi > lo:
                occ_s = sum(max(0.0, min(hi, ob) - max(lo, oa)) for oa, ob in occ)
                yield i, hi - lo, occ_s
            i += 1

    def describe(self, s: dict) -> str:
        days = sorted({int(d) for d in s["occupied_days"]})
        if not days:
            return "never occupied"
        runs = []
        for _, grp in itertools.groupby(enumerate(days), key=lambda x: x[1] - x[0]):
            g = [d for _, d in grp]
            runs.append(DAY_NAMES[g[0]] if len(g) == 1 else f"{DAY_NAMES[g[0]]}-{DAY_NAMES[g[-1]]}")
        return f"{', '.join(runs)} {s['occupied_start']}-{s['occupied_end']}"


# ----------------------------------------------------------------- meters
def find_meters(conn: sqlite3.Connection) -> list[dict]:
    """Electrical energy sources: kWh counters and kW points, plus unlinked station histories of a meter.

    Each is {source: point|history, id, name, kind: energy|power, units, equip_id, scale, log_id}.
    scale converts the stored value to kWh (energy) or kW (power). log_id is a point's linked
    station history (used when the point has no readings in a window), or the history itself.
    """
    out: list[dict] = []
    links: dict[int, int] = {}
    for r in conn.execute("SELECT id, point_id FROM trendlogs WHERE point_id IS NOT NULL AND present=1 ORDER BY id"):
        links.setdefault(int(r["point_id"]), int(r["id"]))
    sql = ("SELECT id, object_type, name, description, units, equip_id, tags FROM points "
           "WHERE present=1 AND tag_status != 'excluded' AND object_type LIKE 'analog%' ORDER BY name, id")
    for r in conn.execute(sql):
        kind = _point_kind(r)
        if kind is None:
            continue
        out.append({"source": "point", "id": int(r["id"]), "name": r["name"], "kind": kind[0],
                    "units": r["units"] or ("kWh" if kind[0] == "energy" else "kW"), "equip_id": r["equip_id"],
                    "scale": kind[1], "log_id": links.get(int(r["id"]))})
    for r in conn.execute("SELECT id, name, description FROM trendlogs WHERE point_id IS NULL AND present=1 ORDER BY name, id"):
        kind = _history_kind(r["name"], r["description"])
        if kind is None:
            continue
        out.append({"source": "history", "id": int(r["id"]), "name": r["name"], "kind": kind[0],
                    "units": "kWh" if kind[0] == "energy" else "kW", "equip_id": None,
                    "scale": kind[1], "log_id": int(r["id"])})
    return out


def _rows(conn: sqlite3.Connection, meter: dict, start: float, end: float, use_history: bool) -> list[tuple[float, float]]:
    """Sorted (ts, value) samples: the last one before the window, those in it, and the first one after it."""
    if use_history:
        table, key, ident = "station_history", "log_id", meter["log_id"]
    else:
        table, key, ident = "readings", "point_id", meter["id"]
    q = f"SELECT ts, value FROM {table} WHERE {key}=? AND value IS NOT NULL AND "
    rows: list[tuple[float, float]] = []
    before = conn.execute(q + "ts<? ORDER BY ts DESC LIMIT 1", (ident, start)).fetchone()
    if before:
        rows.append((float(before["ts"]), float(before["value"])))
    rows += [(float(r["ts"]), float(r["value"])) for r in conn.execute(q + "ts>=? AND ts<=? ORDER BY ts", (ident, start, end))]
    after = conn.execute(q + "ts>? ORDER BY ts LIMIT 1", (ident, end)).fetchone()
    if not use_history:
        cur = conn.execute("SELECT value, ts FROM current WHERE point_id=?", (ident,)).fetchone()
        if cur and cur["ts"] is not None and cur["value"] is not None:
            cts = float(cur["ts"])
            if (not rows or cts > rows[-1][0]) and cts <= end:
                rows.append((cts, float(cur["value"])))
    if after:
        rows.append((float(after["ts"]), float(after["value"])))
    scale = float(meter["scale"])
    return [(t, v * scale) for t, v in rows]


def _counter_segments(rows: list[tuple[float, float]], s: dict, tz, notes: list[str]) -> list[tuple[float, float, float, bool]]:
    """(a, b, kWh, covered) spans from a cumulative counter."""
    stale_s = float(s["stale_min"]) * 60.0
    spans = []  # [a, b, inc, kind]
    for (t0, v0), (t1, v1) in itertools.pairwise(rows):
        if t1 <= t0:
            continue
        if v1 >= v0:
            spans.append([t0, t1, v1 - v0, "up"])
        elif v0 - v1 <= max(0.001, abs(v0) * 1e-7):
            spans.append([t0, t1, 0.0, "up"])  # rounding jitter, not a reset
        else:
            spans.append([t0, t1, max(0.0, v1), "reset"])
    rates = [inc / (b - a) * 3600.0 for a, b, inc, k in spans if k == "up" and inc > 0]
    median_kw = statistics.median(rates) if rates else 0.0
    limit = float(s["spike_factor"]) * median_kw
    out: list[tuple[float, float, float, bool]] = []
    resets: list[float] = []
    bad_resets: list[float] = []
    spikes: list[tuple[float, float]] = []
    for a, b, inc, kind in spans:
        kw = inc / (b - a) * 3600.0
        if median_kw > 0 and kw > limit:
            if kind == "reset":
                bad_resets.append(b)
            else:
                spikes.append((b, inc))
            out.append((a, b, 0.0, False))  # left out, and counted as no data
            continue
        if kind == "reset":
            resets.append(b)
        out.append((a, b, inc, (b - a) <= stale_s + 1.0))
    when = lambda t: datetime.fromtimestamp(t, tz).strftime("%a %b %d %H:%M")  # noqa: E731
    if resets:
        notes.append(f"Counter reset or rollover detected {len(resets)} time{'s' if len(resets) != 1 else ''} "
                     f"(first {when(resets[0])}); the reading after each reset was counted as new consumption from 0.")
    if bad_resets:
        notes.append(f"The counter dropped {len(bad_resets)} time{'s' if len(bad_resets) != 1 else ''} to a reading too high "
                     f"to be a fresh count (first {when(bad_resets[0])}); those intervals were left out.")
    if spikes:
        notes.append(f"Ignored {len(spikes)} counter jump{'s' if len(spikes) != 1 else ''} of more than "
                     f"{float(s['spike_factor']):g}x the typical demand of {median_kw:.1f} kW (first {when(spikes[0][0])}, "
                     f"{spikes[0][1]:,.1f} kWh); likely a meter glitch or replacement.")
    return out


def _power_segments(rows: list[tuple[float, float]], s: dict, end: float) -> tuple[list[tuple[float, float, float, bool]], int]:
    """(spans, number of held values cut short at stale_min) from a kW step series."""
    stale_s = float(s["stale_min"]) * 60.0
    out: list[tuple[float, float, float, bool]] = []
    cut = 0
    for i, (t, v) in enumerate(rows):
        nxt = rows[i + 1][0] if i + 1 < len(rows) else end
        b = min(nxt, t + stale_s, end)
        if t + stale_s < min(nxt, end):
            cut += 1
        if b > t:
            out.append((t, b, v * (b - t) / 3600.0, True))
    return out, cut


# ----------------------------------------------------------------- one meter
def _meter_summary(conn: sqlite3.Connection, meter: dict, s: dict, cal: Calendar, start: float, end: float) -> dict:
    tz = cal.tz
    notes: list[str] = []
    out = {k: meter[k] for k in ("source", "id", "name", "kind", "units", "equip_id")}
    out.update({"total_kwh": None, "occupied_kwh": None, "after_hours_kwh": None, "after_hours_pct": None,
                "peak_kw": None, "peak_ts": None, "peak_at": None, "baseload_kw": None, "cost": None,
                "data_coverage_pct": 0.0, "days": [], "notes": notes})
    use_history = meter["source"] == "history"
    rows = _rows(conn, meter, start, end, use_history)
    inside = [r for r in rows if start <= r[0] <= end]
    if not inside and meter["source"] == "point" and meter.get("log_id"):
        hist = _rows(conn, meter, start, end, True)
        if any(start <= t <= end for t, _ in hist):
            rows, inside, use_history = hist, [r for r in hist if start <= r[0] <= end], True
            notes.append("No polled readings in the window; used the station history linked to this point.")

    peaks: list[tuple[float, float]] = []  # (ts, kW) candidate peak samples (power meters)
    if meter["kind"] == "energy":
        segs = _counter_segments(rows, s, tz, notes)
    else:
        segs, _ = _power_segments([r for r in rows if r[0] <= end], s, end)
        stale_s = float(s["stale_min"]) * 60.0
        pre = [r for r in rows if r[0] < start]
        if pre and start - pre[-1][0] <= stale_s:
            peaks.append((start, pre[-1][1]))
        peaks += inside

    # clip to the window
    clipped: list[tuple[float, float, float, bool]] = []
    for a, b, kwh, cov in segs:
        lo, hi = max(a, start), min(b, end)
        if hi > lo:
            clipped.append((lo, hi, kwh * (hi - lo) / (b - a), cov))

    # hour bins (epoch hours, as readings_hourly): [covered kWh, covered seconds]
    hours: dict[int, list[float]] = {}
    for a, b, kwh, cov in clipped:
        if not cov:
            continue
        h = int(a // 3600) * 3600
        while h < b:
            lo, hi = max(a, h), min(b, h + 3600)
            if hi > lo:
                bin_ = hours.setdefault(h, [0.0, 0.0])
                bin_[0] += kwh * (hi - lo) / (b - a)
                bin_[1] += hi - lo
            h += 3600

    # power meters: hours with no raw readings at all fall back to the stored hourly rollup
    if meter["kind"] == "power" and not use_history:
        rolled = 0
        for r in conn.execute("SELECT hour_ts, vavg, vmax FROM readings_hourly WHERE point_id=? AND hour_ts>? AND hour_ts<? "
                              "AND n>0 AND vavg IS NOT NULL ORDER BY hour_ts", (meter["id"], start - 3600, end)):
            h = int(r["hour_ts"])
            if hours.get(h, [0.0, 0.0])[1] > 0:
                continue
            lo, hi = max(float(h), start), min(h + 3600.0, end)
            if hi <= lo:
                continue
            kw = float(r["vavg"]) * float(meter["scale"])
            clipped.append((lo, hi, kw * (hi - lo) / 3600.0, True))
            hours[h] = [kw * (hi - lo) / 3600.0, hi - lo]
            if r["vmax"] is not None:
                peaks.append((max(float(h), start), float(r["vmax"]) * float(meter["scale"])))
            rolled += 1
        if rolled:
            notes.append(f"{rolled} hour{'s' if rolled != 1 else ''} with no raw readings (purged or never polled) "
                         f"came from the stored hourly averages.")

    covered = sum(b - a for a, b, _, cov in clipped if cov)
    window_s = end - start
    out["data_coverage_pct"] = _r(min(100.0, covered / window_s * 100.0), 1)
    if not clipped or (not any(cov for *_, cov in clipped) and not any(k for _, _, k, _ in clipped)):
        notes.append("No data in the window.")
        return out

    # days and occupied / after-hours
    days = [{"kwh": 0.0, "occ": 0.0, "cov": 0.0, "peak": None, "peak_ts": None} for _ in cal.days]
    occupied = 0.0
    total = 0.0
    for a, b, kwh, cov in clipped:
        rate = kwh / (b - a)
        total += kwh
        for i, secs, occ_s in cal.split(a, b):
            days[i]["kwh"] += rate * secs
            days[i]["occ"] += rate * occ_s
            if cov:
                days[i]["cov"] += secs
            occupied += rate * occ_s

    # hourly average kW, peak and baseload
    hourly: list[tuple[int, float]] = []
    for h, (e, cov_s) in sorted(hours.items()):
        span = min(h + 3600.0, end) - max(float(h), start)
        if span >= 900 and cov_s >= 0.5 * span:
            hourly.append((h, e / cov_s * 3600.0))
    if meter["kind"] == "energy":
        peaks = [(float(h), kw) for h, kw in hourly]
    for t, kw in peaks:
        i = cal.day_index(t)
        if 0 <= i < len(days) and (days[i]["peak"] is None or kw > days[i]["peak"]):
            days[i]["peak"], days[i]["peak_ts"] = kw, t
    if peaks:
        pt, pk = max(peaks, key=lambda x: (x[1], -x[0]))
        out.update(peak_kw=_r(pk), peak_ts=pt, peak_at=db.iso(pt, tz))
    out["baseload_kw"] = _r(_percentile([kw for _, kw in hourly], s["baseload_percentile"]))

    after = total - occupied
    out.update(total_kwh=_r(total), occupied_kwh=_r(occupied), after_hours_kwh=_r(after),
               after_hours_pct=_r(after / total * 100.0, 1) if total > 0 else None,
               cost=_cost(s, total, after))
    for (d, d0, d1, _), x in zip(cal.days, days, strict=True):
        out["days"].append({
            "date": d.isoformat(), "kwh": _r(x["kwh"]), "occupied_kwh": _r(x["occ"]), "after_hours_kwh": _r(x["kwh"] - x["occ"]),
            "peak_kw": _r(x["peak"]), "peak_at": db.iso(x["peak_ts"], tz) if x["peak_ts"] is not None else None,
            "coverage_pct": _r(x["cov"] / (min(d1, end) - max(d0, start)) * 100.0, 1),
            "partial": d0 < start or d1 > end,
        })

    # gaps
    gaps = _gaps(clipped, start, end, float(s["stale_min"]) * 60.0)
    if gaps:
        lost = sum(b - a for a, b in gaps)
        longest = max(gaps, key=lambda g: g[1] - g[0])
        spread = any(k > 0 and not c for _, _, k, c in clipped)
        what = ("the meter's count across a gap was spread evenly over it" if spread
                else "no energy is counted for that time")
        notes.append(f"{len(gaps)} gap{'s' if len(gaps) != 1 else ''} in the data totalling {_fmt_h(lost)} "
                     f"(longest {_fmt_h(longest[1] - longest[0])}, from {_when(db.iso(longest[0], tz))}); {what}.")
    return out


def _gaps(clipped: list[tuple[float, float, float, bool]], start: float, end: float, min_gap: float) -> list[tuple[float, float]]:
    """Uncovered spans of the window, merged; spans under a minute are ignored."""
    cov = sorted((a, b) for a, b, _, c in clipped if c)
    gaps: list[tuple[float, float]] = []
    t = start
    for a, b in cov:
        if a > t:
            gaps.append((t, a))
        t = max(t, b)
    if t < end:
        gaps.append((t, end))
    return [g for g in gaps if g[1] - g[0] >= 60.0]


def _cost(s: dict, total: float, after: float) -> dict | None:
    rate = s.get("rate_per_kwh")
    if rate is None:
        return None
    rate = float(rate)
    return {"currency": s["currency"], "rate_per_kwh": rate, "total": round(total * rate, 2),
            "after_hours": round(after * rate, 2)}


# -------------------------------------------------------------------- API
def summary(conn: sqlite3.Connection, settings: dict, start_ts: float, end_ts: float, tz, *, meter: str | None = None) -> dict:
    """Energy use per meter over [start_ts, end_ts], with day boundaries and occupied hours in tz.

    settings is the cfg["energy"] dict; missing keys take the defaults. tz is a tzinfo (or an IANA
    name). meter limits the result to meters with that name or on that equip id (case-insensitive).
    """
    if isinstance(tz, str):
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(tz)
    s = _settings(settings)
    start, end = float(start_ts), float(end_ts)
    notes: list[str] = []
    result: dict = {"window": {"start_ts": start, "end_ts": end, "start": db.iso(start, tz), "end": db.iso(end, tz),
                               "tz": str(getattr(tz, "key", tz)), "hours": _r(max(0.0, end - start) / 3600.0, 2)},
                    "meters": [], "totals": None, "notes": notes}
    if end <= start:
        notes.append("The window is empty (end is not after start).")
        return result
    cal = Calendar(s, tz, start, end)
    result["window"]["occupied"] = cal.describe(s)
    meters = find_meters(conn)
    if meter:
        key = meter.strip().lower()
        picked = [m for m in meters if m["name"].lower() == key or (m["equip_id"] or "").lower() == key]
        if not picked:
            names = ", ".join(m["name"] for m in meters) or "none found"
            notes.append(f"No meter is named {meter!r} or belongs to equip {meter!r}. Meters: {names}.")
        meters = picked
    elif not meters:
        notes.append("No electrical meters found: no kW / kWh points and no station history named like a meter.")
    result["meters"] = [_meter_summary(conn, m, s, cal, start, end) for m in meters]
    result["totals"] = _totals(result["meters"], s, notes)
    return result


def _totals(meters: list[dict], s: dict, notes: list[str]) -> dict | None:
    with_data = [m for m in meters if m["total_kwh"] is not None]
    energy = [m for m in with_data if m["kind"] == "energy"]
    counted: list[dict] = []
    for m in meters:
        m["in_totals"] = False
    for m in with_data:
        if m["kind"] == "power":
            twin = next((e for e in energy if (m["equip_id"] and e["equip_id"] == m["equip_id"])
                         or (e["equip_id"] == m["equip_id"] and _stem(e["name"]) == _stem(m["name"]))), None)
            if twin is not None:
                where = f"on the same equipment ({m['equip_id']})" if m["equip_id"] else "for the same meter"
                notes.append(f"{m['name']} (kW) is left out of the totals: {twin['name']} (kWh counter) {where} "
                             f"already counts that energy.")
                continue
        m["in_totals"] = True
        counted.append(m)
    if not counted:
        return None
    total = sum(m["total_kwh"] for m in counted)
    after = sum(m["after_hours_kwh"] for m in counted)
    if len(counted) > 1:
        notes.append(f"The totals add {len(counted)} meters together; if one is a sub-meter of another, "
                     f"its energy is counted twice.")
    return {"kwh": _r(total), "occupied_kwh": _r(total - after), "after_hours_kwh": _r(after),
            "after_hours_pct": _r(after / total * 100.0, 1) if total > 0 else None,
            "cost": _cost(s, total, after), "meters": [m["name"] for m in counted]}


# ---------------------------------------------------------------- summary
def _kwh(x: float | None) -> str:
    return "-" if x is None else f"{x:,.1f} kWh"


def _money(cost: dict | None, key: str = "total") -> str:
    if not cost:
        return "-"
    return f"${cost[key]:,.2f} {cost['currency']}"


def _when(iso_text: str | None) -> str:
    if not iso_text:
        return ""
    return datetime.fromisoformat(iso_text).strftime("%a %b %d %H:%M")


def summarize(result: dict) -> str:
    """A short Markdown summary of a summary() result."""
    w = result.get("window", {})
    lines = [f"**Energy window:** {_when(w.get('start'))} to {_when(w.get('end'))} ({w.get('tz')})"]
    if w.get("occupied"):
        lines.append(f"Occupied hours: {w['occupied']}. Anything outside those hours counts as after hours.")
    lines.append("")
    meters = result.get("meters", [])
    tot = result.get("totals")
    if tot and len(tot["meters"]) > 1:
        cost = f", cost {_money(tot['cost'])} ({_money(tot['cost'], 'after_hours')} after hours)" if tot.get("cost") else ""
        pct = "" if tot["after_hours_pct"] is None else f" ({tot['after_hours_pct']:g}%)"
        lines += [f"**Total ({', '.join(tot['meters'])}):** {_kwh(tot['kwh'])}, of which "
                  f"{_kwh(tot['after_hours_kwh'])}{pct} after hours{cost}.", ""]
    if not meters:
        lines.append("No meter data to show.")
    short = (w.get("hours") or 0) <= 14 * 24
    for m in meters:
        what = "kWh counter" if m["kind"] == "energy" else "kW demand"
        src = ", station history" if m["source"] == "history" else ""
        equip = f", {m['equip_id']}" if m["equip_id"] else ""
        left_out = " - not in the totals" if m["total_kwh"] is not None and not m.get("in_totals", True) else ""
        lines.append(f"### {m['name']} ({what}{equip}{src}){left_out}")
        if m["total_kwh"] is None:
            lines.append("")
            lines += [f"- {n}" for n in m["notes"]]
            lines.append("")
            continue
        pct = "" if m["after_hours_pct"] is None else f" ({m['after_hours_pct']:g}%)"
        peak = "-" if m["peak_kw"] is None else f"{m['peak_kw']:,.1f} kW {_when(m['peak_at'])}"
        base = "-" if m["baseload_kw"] is None else f"{m['baseload_kw']:,.1f} kW"
        lines += ["", "| Total | After hours | Peak demand | Baseload | Cost | Data |", "|---|---|---|---|---|---|",
                  f"| {_kwh(m['total_kwh'])} | {_kwh(m['after_hours_kwh'])}{pct} | {peak} | {base} | {_money(m['cost'])} | "
                  f"{m['data_coverage_pct']:g}% |", ""]
        if short and m["days"]:
            lines += ["| Day | kWh | Occupied | After hours | Peak kW |", "|---|---|---|---|---|"]
            for d in m["days"]:
                day = datetime.fromisoformat(d["date"]).strftime("%a %b %d") + (" (part)" if d["partial"] else "")
                pk = "-" if d["peak_kw"] is None else f"{d['peak_kw']:,.1f}"
                lines.append(f"| {day} | {d['kwh']:,.1f} | {d['occupied_kwh']:,.1f} | {d['after_hours_kwh']:,.1f} | {pk} |")
            lines.append("")
        lines += [f"- {n}" for n in m["notes"]]
        if m["notes"]:
            lines.append("")
    lines += [f"- {n}" for n in result.get("notes", [])]
    if any(m["baseload_kw"] is not None for m in meters):
        lines += ["", "Baseload is the low end of the hourly average demand: the load that never switches off."]
    return "\n".join(lines).rstrip() + "\n"

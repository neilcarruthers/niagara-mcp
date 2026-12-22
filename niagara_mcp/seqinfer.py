"""Reverse-engineer a sequence of operations from what the controllers report and how they behave.

On an existing system the programming files are often out of reach. What the station does export still
says a lot: Loop objects state their PID loops outright, alarm limits and schedules are configuration,
and weeks of trend history show what turns on when. This module turns that into a draft sequence of
operations (SOO), one statement at a time, each marked:

* confirmed  stated by the controller's own configuration (a Loop object, an alarm limit, a schedule)
* observed   inferred from trend history, with a confidence and the evidence behind it
* unknown    a part of the sequence the data cannot show yet (no point for it, or the condition never
             happened in the window, such as heating in summer)

It reads the database only: no network, no writes. Loop objects and alarm limits come from the
control_meta table, which the read_control_details tool fills (a read-only BACnet sweep).

Equipment covered: air handlers and rooftop units (AHU/RTU/MAU), VAV boxes, fan coils and heat pumps,
hot water (boiler) plants and chilled water plants. Points are found by role from their Haystack tags
plus the words in their names, so a site does not have to be perfectly tagged.

Every inference is a pattern in data, not a reading of the program: correlation can mislead, and a
behaviour that never happened in the window cannot be seen. The output says so, and to_test_plan()
turns the observed statements into a commissioning plan (cx.py) so each can be checked against the
equipment.
"""

from __future__ import annotations

import math
import sqlite3
import statistics
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from . import db, fdd, tagger
from .tagger import norm_key

DEFAULTS: dict[str, Any] = {
    "days": 14,
    "sample_min": 5,
    "stale_min": 60,
    "min_on_samples": 6,         # an on-state must be seen this often before rules about it are stated
    "valve_open_pct": 5.0,       # a modulating output above this counts as on
    "interlock_max_violation": 0.02,
}

STATUSES = ("confirmed", "observed", "unknown")
KINDS = ("ahu", "vav", "fcu", "heatPump", "hwPlant", "chwPlant")
KIND_LABEL = {"ahu": "Air handler", "vav": "VAV box", "fcu": "Fan coil", "heatPump": "Heat pump",
              "hwPlant": "Hot water plant", "chwPlant": "Chilled water plant"}

# words the tagger does not expand but sequences need
EXTRA_ABBREV: dict[str, list[str]] = {
    "stg": ["stage"], "stage": ["stage"], "stg1": ["stage"], "stg2": ["stage"],
    "comp": ["compressor"], "cmp": ["compressor"], "compr": ["compressor"], "compressor": ["compressor"],
    "dx": ["cool", "stage"], "rv": ["reversing"], "rev": ["reversing"], "reversing": ["reversing"],
    "mode": ["mode"], "econ": ["economizer"], "economizer": ["economizer"], "hp": ["heatPump"],
    "heatpump": ["heatPump"], "wshp": ["heatPump"], "ashp": ["heatPump"], "boiler": ["boiler"],
    "blr": ["boiler"], "chiller": ["chiller"], "chlr": ["chiller"], "ch": ["chiller"],
    "burner": ["boiler"], "fire": ["firing"], "firing": ["firing"],
    "ct": ["tower"], "tower": ["tower"], "reheat": ["heat"], "rht": ["heat"],
    "pump": ["pump"], "pmp": ["pump"], "hwp": ["pump", "hot", "water"], "chwp": ["pump", "chilled", "water"],
    "ahu": ["ahu"], "rtu": ["ahu"], "mau": ["ahu"], "vav": ["vav"], "fcu": ["fcu"],
}

SECTIONS = {
    "ahu": ["Run conditions and occupancy", "Supply fan and static pressure", "Discharge air temperature",
            "Economizer and outside air", "Cooling", "Heating", "Alarms and limits", "Control loops"],
    "vav": ["Occupancy", "Airflow", "Zone temperature and reheat", "Alarms and limits", "Control loops"],
    "fcu": ["Occupancy and fan", "Heating and cooling", "Alarms and limits", "Control loops"],
    "heatPump": ["Occupancy and fan", "Heating and cooling", "Alarms and limits", "Control loops"],
    "hwPlant": ["Plant enable", "Supply temperature and reset", "Boiler staging and rotation", "Pumps",
                "Alarms and limits", "Control loops"],
    "chwPlant": ["Plant enable", "Supply temperature and reset", "Chiller staging and rotation", "Pumps and towers",
                 "Alarms and limits", "Control loops"],
}


@dataclass
class Statement:
    section: str
    text: str
    status: str                      # confirmed | observed | unknown
    confidence: float | None = None  # observed only, 0-1
    points: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    check: dict | None = None        # a cx passive step that verifies it
    active: dict | None = None       # a cx active step that would test it (only built when asked)


# ---------------------------------------------------------------- point roles
@dataclass
class Pt:
    id: int
    name: str
    otype: str
    units: str
    words: set[str]
    commandable: bool
    equip: str | None

    @property
    def binary(self) -> bool:
        return self.otype.startswith("binary")

    @property
    def multistate(self) -> bool:
        return self.otype.startswith("multi")

    @property
    def analog(self) -> bool:
        return self.otype.startswith("analog")

    @property
    def is_input(self) -> bool:
        return self.otype.endswith("input")


# role -> (alternatives of required words, excluded words, value kind: 'a' analog, 'b' binary/multistate, None)
ROLES: dict[str, tuple[list[set[str]], set[str], str | None]] = {
    "oat": ([{"outside", "temp"}], {"sp", "mixed", "damper"}, "a"),
    "occ": ([{"occupied"}], {"alarm", "sp"}, "b"),
    "sf_cmd": ([{"fan", "discharge", "cmd"}, {"fan", "discharge", "run"}, {"fan", "run", "cmd"}, {"fan", "cmd"}],
               {"status", "alarm", "speed", "return", "exhaust", "sensor"}, "b"),
    "sf_sts": ([{"fan", "status"}, {"fan", "run", "sensor"}], {"cmd", "alarm", "speed", "return", "exhaust"}, "b"),
    "sf_spd": ([{"fan", "speed"}], {"return", "exhaust", "sp"}, "a"),
    "dat": ([{"discharge", "air", "temp"}, {"discharge", "temp"}], {"sp", "pressure", "flow"}, "a"),
    "dat_sp": ([{"discharge", "air", "temp", "sp"}, {"discharge", "temp", "sp"}], {"pressure", "flow"}, "a"),
    "mat": ([{"mixed", "temp"}], {"sp", "damper"}, "a"),
    "rat": ([{"return", "temp"}], {"sp", "water", "damper"}, "a"),
    "oad": ([{"outside", "damper"}, {"economizer"}], {"status", "alarm", "min"}, "a"),
    "dsp": ([{"discharge", "pressure"}], {"sp", "delta", "water", "filter"}, "a"),
    "dsp_sp": ([{"discharge", "pressure", "sp"}], {"delta", "water"}, "a"),
    "clg": ([{"chilled", "valve"}, {"cool", "valve"}, {"cool", "stage"}, {"compressor"}, {"cool", "cmd"}],
            {"status", "alarm", "sp", "hot", "heat", "temp", "reversing"}, None),
    "htg": ([{"hot", "valve"}, {"heat", "valve"}, {"heat", "stage"}, {"heat", "cmd"}, {"heat", "enable"}],
            {"status", "alarm", "sp", "chilled", "cool", "temp", "reversing", "pump"}, None),
    "zone_t": ([{"zone", "temp"}], {"sp", "heat", "cool"}, "a"),
    "zone_sp": ([{"zone", "temp", "sp"}, {"zone", "sp", "effective"}], {"heat", "cool", "pressure"}, "a"),
    "zone_hsp": ([{"zone", "sp", "heat"}, {"temp", "sp", "heat"}, {"heat", "sp"}],
                 {"cool", "pressure", "water", "discharge", "flow"}, "a"),
    "zone_csp": ([{"zone", "sp", "cool"}, {"temp", "sp", "cool"}, {"cool", "sp"}],
                 {"heat", "pressure", "water", "discharge", "flow"}, "a"),
    "flow": ([{"flow"}], {"sp", "water", "min", "max"}, "a"),
    "flow_sp": ([{"flow", "sp"}], {"water", "min", "max"}, "a"),
    "flow_min": ([{"flow", "min"}], {"water"}, "a"),
    "flow_max": ([{"flow", "max"}], {"water"}, "a"),
    "vav_dmp": ([{"damper"}], {"status", "alarm", "outside", "return", "exhaust", "mixed"}, "a"),
    "rev": ([{"reversing"}], {"alarm"}, None),
    "comp": ([{"compressor"}], {"alarm", "status"}, None),
    "hws": ([{"hot", "water", "leaving", "temp"}, {"hot", "water", "temp"}], {"sp", "entering", "domestic"}, "a"),
    "hws_sp": ([{"hot", "water", "temp", "sp"}, {"hot", "water", "sp"}], {"entering", "domestic", "pressure"}, "a"),
    "hwr": ([{"hot", "water", "entering", "temp"}], {"sp", "domestic"}, "a"),
    "chws": ([{"chilled", "water", "leaving", "temp"}, {"chilled", "water", "temp"}], {"sp", "entering"}, "a"),
    "chws_sp": ([{"chilled", "water", "temp", "sp"}, {"chilled", "water", "sp"}], {"entering", "pressure"}, "a"),
    "chwr": ([{"chilled", "water", "entering", "temp"}], {"sp"}, "a"),
}


def _words(conn: sqlite3.Connection, name: str, description: str, tags: dict, abbrev: dict) -> set[str]:
    words = {k for k, v in (tags or {}).items() if v is True}
    for text in (name, description):
        atoms, _unknown = tagger.expand(tagger.tokenize(text or ""), abbrev)
        words |= atoms
    if "supply" in words:
        words.add("discharge")
    if {"humidity", "valve"} <= words:  # RH VLV: a reheat valve, not humidity
        words -= {"humidity"}
        words.add("heat")
    if "status" in words:
        words.discard("cmd")
    return words


def load_points(conn: sqlite3.Connection, equip: str | None = None) -> list[Pt]:
    abbrev = tagger.load_abbrev(conn)
    abbrev.update(EXTRA_ABBREV)
    sql = ("SELECT id, name, description, object_type, units, commandable, equip_id, tags FROM points "
           "WHERE present=1 AND tag_status != 'excluded'")
    args: tuple = ()
    if equip:
        sql += " AND lower(equip_id)=lower(?)"
        args = (equip,)
    out = []
    for r in conn.execute(sql + " ORDER BY name", args):
        out.append(Pt(r["id"], r["name"], r["object_type"], r["units"] or "",
                      _words(conn, r["name"], r["description"], db.jl(r["tags"]) or {}, abbrev),
                      bool(r["commandable"]), r["equip_id"]))
    return out


COMMAND_ROLES = {"sf_cmd", "sf_spd", "oad", "clg", "htg", "vav_dmp", "rev", "comp"}


def find(points: list[Pt], role: str) -> Pt | None:
    """The best point for a role: the first alternative that matches wins (they are ordered most specific
    first). Among equal matches an output wins for a command role and an input for a measurement."""
    alts, excluded, kind = ROLES[role]
    want_output = role in COMMAND_ROLES
    for need in alts:
        hits = [p for p in points if need <= p.words and not (p.words & excluded)
                and (kind is None or (kind == "a" and p.analog) or (kind == "b" and not p.analog))]
        if hits:
            hits.sort(key=lambda p: (0 if (not p.is_input) == want_output else 1, len(p.words), p.name))
            return hits[0]
    return None


def find_all(points: list[Pt], role: str) -> list[Pt]:
    alts, excluded, kind = ROLES[role]
    seen: dict[int, Pt] = {}
    for need in alts:
        for p in points:
            if need <= p.words and not (p.words & excluded) and p.id not in seen \
                    and (kind is None or (kind == "a" and p.analog) or (kind == "b" and not p.analog)):
                seen[p.id] = p
    return sorted(seen.values(), key=lambda p: p.name)


# ---------------------------------------------------------------- equipment grouping
def classify(conn: sqlite3.Connection, equip_id: str, kind: str | None, pts: list[Pt]) -> str | None:
    words = set().union(*(p.words for p in pts)) if pts else set()
    k = (kind or "").lower()
    if k in ("ahu", "rtu", "mau", "hrv") or "ahu" in words:
        return "ahu"
    if k == "vav" or "vav" in words:
        return "vav"
    if "heatPump" in words or "reversing" in words:
        return "heatPump"
    if k == "fcu" or "fcu" in words:
        return "fcu"
    if k == "unitheater":
        return "fcu"
    return None


def groups(conn: sqlite3.Connection, equip: str | None = None) -> list[dict]:
    """Equipment to analyse: each air-side unit on its own, plus one hot water and one chilled water plant
    made of every boiler, chiller, pump and plant-level water point on the site."""
    pts = load_points(conn, equip)
    kinds = {r["id"]: r["kind"] for r in conn.execute("SELECT id, kind FROM equips")}
    by_equip: dict[str, list[Pt]] = {}
    for p in pts:
        if p.equip:
            by_equip.setdefault(p.equip, []).append(p)
    out: list[dict] = []
    hw: list[Pt] = []
    chw: list[Pt] = []
    for eid, eps in sorted(by_equip.items()):
        k = kinds.get(eid)
        if k in ("boiler", "hwPump") or (k is None and any("boiler" in p.words for p in eps)):
            hw += eps
            continue
        if k in ("chiller", "chwPump", "cwPump", "coolingTower"):
            chw += eps
            continue
        kind = classify(conn, eid, k, eps)
        if kind:
            out.append({"id": eid, "kind": kind, "points": eps})
        else:
            # plant-level points on a generic equip (a "Plant" or "Boiler Room" folder)
            if any({"hot", "water"} <= p.words for p in eps) and not any({"chilled"} <= p.words for p in eps):
                hw += eps
            elif any({"chilled", "water"} <= p.words for p in eps):
                chw += eps
    # Plant water points often carry no equipment in their name (HW_HWS_T, CHWS_SP): they belong to the plant.
    # Only for a plant the site is known to have, and never domestic water.
    for p in pts:
        if p.equip or "domestic" in p.words or "water" not in p.words or {"meter", "energy", "volume"} & p.words:
            continue
        if hw and "hot" in p.words and "chilled" not in p.words:
            hw.append(p)
        elif chw and "chilled" in p.words and "hot" not in p.words:
            chw.append(p)
    oat = find(pts, "oat")
    if hw:
        out.append({"id": "Hot water plant", "kind": "hwPlant", "points": hw + ([oat] if oat and oat not in hw else [])})
    if chw:
        out.append({"id": "Chilled water plant", "kind": "chwPlant",
                    "points": chw + ([oat] if oat and oat not in chw else [])})
    # an outdoor air sensor on another equip still drives resets and lockouts: lend it to every group
    if oat:
        for g in out:
            if find(g["points"], "oat") is None:
                g["points"] = g["points"] + [oat]
    return out


# ---------------------------------------------------------------- data access
class Data:
    """Sampled history for one window, on top of fdd.Context."""

    def __init__(self, conn: sqlite3.Connection, s: dict, start: float, end: float, tz=None):
        self.ctx = fdd.Context(conn, {**fdd.DEFAULTS, **s, "min_duration_min": s["sample_min"]}, start, end)
        self.s = s
        self.tz = tz
        self._v: dict[int, list[float | None] | None] = {}

    @property
    def grid(self) -> list[float]:
        return self.ctx.grid

    def v(self, p: Pt | None) -> list[float | None] | None:
        if p is None:
            return None
        if p.id not in self._v:
            self._v[p.id] = self.ctx.samples({"id": p.id})
        return self._v[p.id]

    def on(self, p: Pt | None) -> list[bool | None] | None:
        vals = self.v(p)
        if vals is None:
            return None
        cut = 0.5 if not p.analog else self.s["valve_open_pct"]
        return [None if x is None else x > cut for x in vals]

    def changes(self, p: Pt) -> list[tuple[float, float]]:
        """(time, new value) at every stored change of the point, inside the window."""
        ser = self.ctx.series(p.id)
        out = []
        last = None
        for t, val in ser.rows:
            if val is None:
                continue
            if last is not None and val != last and self.ctx.start <= t <= self.ctx.end:
                out.append((t, val))
            last = val
        return out


# ---------------------------------------------------------------- inference primitives
def _pairs(*series):
    if any(x is None for x in series):
        return []
    return [vals for vals in zip(*series, strict=True) if all(v is not None for v in vals)]


def _r2(y: list[float], fit: list[float]) -> float:
    mean = statistics.fmean(y)
    ss_tot = sum((a - mean) ** 2 for a in y)
    ss_res = sum((a - b) ** 2 for a, b in zip(y, fit, strict=True))
    return 1.0 if ss_tot == 0 else max(0.0, 1 - ss_res / ss_tot)


def diff(a, b, absolute: bool = False):
    """a - b sample by sample (None where either is unknown), or None when either series has no data."""
    if a is None or b is None:
        return None
    return [None if x is None or y is None else (abs(x - y) if absolute else x - y) for x, y in zip(a, b, strict=True)]


def mask(vals, when):
    """vals where `when` is true, None elsewhere (when=None keeps everything)."""
    if vals is None or when is None:
        return vals
    return [v if w else None for v, w in zip(vals, when, strict=True)]


def interlock(a_on, b_on, s) -> dict | None:
    """Does B only run when A runs? Returns stats when B was seen on often enough."""
    pairs = _pairs(a_on, b_on)
    b_runs = [a for a, b in pairs if b]
    if len(b_runs) < s["min_on_samples"]:
        return None
    viol = sum(1 for a in b_runs if not a) / len(b_runs)
    a_off = sum(1 for a, _b in pairs if not a)
    return {"b_on_samples": len(b_runs), "violation": round(viol, 3), "a_off_samples": a_off}


def lag(data: Data, a: Pt, b: Pt, max_s: float = 1800) -> float | None:
    """Median delay from A switching on to B switching on (both binary or on/off by threshold)."""
    a_on_t = [t for t, v in data.changes(a) if (v > 0.5 if not a.analog else v > data.s["valve_open_pct"])]
    b_on_t = [t for t, v in data.changes(b) if (v > 0.5 if not b.analog else v > data.s["valve_open_pct"])]
    lags = []
    for t in a_on_t:
        nxt = [u - t for u in b_on_t if 0 <= u - t <= max_s]
        if nxt:
            lags.append(min(nxt))
    return statistics.median(lags) if len(lags) >= 2 else None


def threshold(x, y_on, s) -> dict | None:
    """Best single threshold on x that explains y being on: y_on ~ (x < t) or (x > t).

    Also gives the hysteresis seen at the switching points, when y changes state.
    """
    pairs = _pairs(x, y_on)
    if len(pairs) < 20:
        return None
    n_on = sum(1 for _x, y in pairs if y)
    if n_on < s["min_on_samples"] or len(pairs) - n_on < s["min_on_samples"]:
        return None
    xs = sorted({round(a, 2) for a, _y in pairs})
    if len(xs) < 3:
        return None
    step = max(1, len(xs) // 200)
    best = None
    for t in xs[::step]:
        for below in (True, False):
            hit = sum(1 for a, y in pairs if (a < t if below else a > t) == y)
            acc = hit / len(pairs)
            if best is None or acc > best[0]:
                best = (acc, t, below)
    acc, t, below = best
    if acc < max(n_on, len(pairs) - n_on) / len(pairs) + 0.02:
        return None  # no better than saying "always on" or "always off": x does not explain y
    # switching points: x when y turned on, and when it turned off
    on_x, off_x = [], []
    prev = None
    for (a, y) in pairs:
        if prev is not None and y != prev:
            (on_x if y else off_x).append(a)
        prev = y
    return {"threshold": round(t, 2), "on_when": "below" if below else "above", "accuracy": round(acc, 3),
            "on_at": round(statistics.median(on_x), 2) if len(on_x) >= 2 else None,
            "off_at": round(statistics.median(off_x), 2) if len(off_x) >= 2 else None,
            "switches": len(on_x) + len(off_x), "x_range": [round(xs[0], 2), round(xs[-1], 2)]}


def reset_fit(x, y) -> dict | None:
    """Fit y as a clamped straight line of x (the shape of nearly every reset schedule):
    y = y_a below x_a, y_b above x_b, linear between. Also reports a fixed value when y barely moves."""
    pairs = _pairs(x, y)
    if len(pairs) < 30:
        return None
    ys = [b for _a, b in pairs]
    span_y = max(ys) - min(ys)
    if span_y < 0.2:
        return {"type": "fixed", "value": round(statistics.median(ys), 2)}
    xs_sorted = sorted(a for a, _b in pairs)
    qs = [xs_sorted[int(q * (len(xs_sorted) - 1))] for q in [i / 20 for i in range(0, 21)]]
    best = None
    for i, xa in enumerate(qs):
        for xb in qs[i + 1:]:
            if xb - xa < 1e-6:
                continue
            lo = [b for a, b in pairs if a <= xa]
            hi = [b for a, b in pairs if a >= xb]
            mid = [(a, b) for a, b in pairs if xa < a < xb]
            ya = statistics.median(lo) if lo else None
            yb = statistics.median(hi) if hi else None
            if ya is None or yb is None:
                continue
            fit = [ya if a <= xa else yb if a >= xb else ya + (yb - ya) * (a - xa) / (xb - xa) for a, _b in pairs]
            r2 = _r2(ys, fit)
            if best is None or r2 > best["r2"]:
                best = {"type": "reset", "x_a": round(xa, 2), "y_a": round(ya, 2), "x_b": round(xb, 2),
                        "y_b": round(yb, 2), "r2": round(r2, 3), "mid_samples": len(mid)}
    if best is None:
        return None
    # a simple straight line can win when the clamps were never reached
    try:
        slope, icpt = statistics.linear_regression([a for a, _ in pairs], ys)
        r2_lin = _r2(ys, [icpt + slope * a for a, _ in pairs])
        if r2_lin > best["r2"] + 0.02:
            return {"type": "linear", "slope": round(slope, 3), "intercept": round(icpt, 2), "r2": round(r2_lin, 3),
                    "x_range": [round(xs_sorted[0], 2), round(xs_sorted[-1], 2)]}
    except statistics.StatisticsError:
        pass
    return best


def tracking(pv, sp, when=None) -> dict | None:
    if pv is None or sp is None:
        return None
    rows = [(a, b) for i, (a, b) in enumerate(zip(pv, sp, strict=True))
            if a is not None and b is not None and (when is None or when[i])]
    if len(rows) < 20:
        return None
    err = [abs(a - b) for a, b in rows]
    return {"median_error": round(statistics.median(err), 2), "p90_error": round(sorted(err)[int(0.9 * (len(err) - 1))], 2),
            "samples": len(rows)}


def clamp(vals, when=None) -> dict | None:
    if vals is None:
        return None
    rows = [v for i, v in enumerate(vals) if v is not None and (when is None or when[i])]
    if len(rows) < 20:
        return None
    rows.sort()
    return {"min": round(rows[0], 2), "p05": round(rows[int(0.05 * (len(rows) - 1))], 2),
            "p95": round(rows[int(0.95 * (len(rows) - 1))], 2), "max": round(rows[-1], 2), "samples": len(rows)}


def occupancy(data: Data, on: list[bool | None]) -> dict | None:
    """Typical start and stop times per weekday from an on/off series (occupancy or fan run)."""
    if on is None or sum(1 for x in on if x) < data.s["min_on_samples"]:
        return None
    starts: dict[int, list[float]] = {}
    stops: dict[int, list[float]] = {}
    seen: dict[int, list[int]] = {}  # weekday -> [samples with data, samples on]
    dates: set = set()
    prev = None
    for t, x in zip(data.grid, on, strict=True):
        if x is None:
            continue
        dt = datetime.fromtimestamp(t, data.tz) if data.tz else datetime.fromtimestamp(t)
        hour = dt.hour + dt.minute / 60
        count = seen.setdefault(dt.weekday(), [0, 0])
        count[0] += 1
        count[1] += bool(x)
        dates.add(dt.date())
        if prev is not None and x != prev:
            (starts if x else stops).setdefault(dt.weekday(), []).append(hour)
        prev = x
    always = sum(1 for x in on if x) / max(1, sum(1 for x in on if x is not None))
    out = {"on_fraction": round(always, 3), "days": {},
           "starts_per_day": round(sum(len(v) for v in starts.values()) / max(1, len(dates)), 1),
           "no_data_days": [wd for wd in range(7) if wd not in seen],
           "all_day": [wd for wd, (n, on_n) in seen.items() if on_n == n]}
    for wd in range(7):
        st, sp = starts.get(wd, []), stops.get(wd, [])
        if st or sp:
            out["days"][wd] = {"start": _hhmm(statistics.median(st)) if st else None,
                               "stop": _hhmm(statistics.median(sp)) if sp else None, "n": max(len(st), len(sp))}
    return out


def _hhmm(h: float) -> str:
    h = h % 24
    return f"{int(h):02d}:{int(round((h - int(h)) * 60)) % 60:02d}"


WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _days_text(occ: dict) -> str:
    """'Mon-Fri 07:00-18:00; Sat-Sun off' from occupancy()."""
    parts = []
    run: list[int] = []
    last_key = None

    def key(wd):
        d = occ["days"].get(wd)
        if d:
            return f"{d['start'] or '?'}-{d['stop'] or '?'}"
        return "not seen (no data)" if wd in occ["no_data_days"] else "all day" if wd in occ["all_day"] else "off"

    def flush():
        if not run:
            return
        k = key(run[0])
        label = WEEKDAYS[run[0]] if len(run) == 1 else f"{WEEKDAYS[run[0]]}-{WEEKDAYS[run[-1]]}"
        parts.append(f"{label} {k}")

    for wd in range(7):
        k = key(wd)
        if run and k != last_key:
            flush()
            run = []
        run.append(wd)
        last_key = k
    flush()
    return "; ".join(parts)


CYCLING_STARTS = 4.0  # more starts a day than this is cycling on demand, where a typical start time means nothing


def _cycling_text(occ: dict) -> str:
    return f"about {occ['starts_per_day']:g} starts a day, on {occ['on_fraction']:.0%} of the time"


def _conf(acc: float, n: int, floor: float = 0.5) -> float:
    """Confidence from how well a rule fits and how much data backs it."""
    weight = min(1.0, n / 200)
    return round(max(0.0, min(0.99, floor * (1 - weight) + acc * weight)), 2)


def _fmt(v: Any, units: str = "") -> str:
    if v is None:
        return "?"
    sym = tagger.unit_symbol(units)
    if isinstance(v, float):
        v = f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v} {sym}".strip()


# ---------------------------------------------------------------- confirmed evidence
def configured(conn: sqlite3.Connection, pts: list[Pt]) -> list[Statement]:
    """Loop objects, alarm limits and command priorities: stated by the controller, not inferred."""
    out: list[Statement] = []
    by_obj = {}
    for r in conn.execute("SELECT id, object_type, instance, name, units FROM points"):
        by_obj[(r["object_type"], r["instance"])] = dict(r)
    ids = {p.id for p in pts}
    names = {p.id: p for p in pts}
    for r in conn.execute("SELECT data FROM control_meta WHERE kind='loop'"):
        lp = db.jl(r["data"]) or {}
        refs = {k: lp.get(k) for k in ("controlled_variable_reference", "manipulated_variable_reference")}
        sp_ref = lp.get("setpoint_reference")
        linked = []
        desc = {}
        for key, ref in [*refs.items(), ("setpoint_reference", sp_ref)]:
            if ref and (ref.get("type"), ref.get("instance")) in by_obj:
                pt = by_obj[(ref["type"], ref["instance"])]
                desc[key] = pt["name"]
                if pt["id"] in ids:
                    linked.append(pt["name"])
        if not linked:
            continue
        cv = desc.get("controlled_variable_reference", "its controlled variable")
        mv = desc.get("manipulated_variable_reference", "its output")
        spv = desc.get("setpoint_reference") or (f"a setpoint of {_fmt(lp.get('setpoint'))}"
                                                  if lp.get("setpoint") is not None else "its setpoint")
        gains = ", ".join(f"{k} {lp[g]}" for k, g in (("P", "proportional_constant"), ("I", "integral_constant"),
                                                        ("D", "derivative_constant")) if lp.get(g) is not None)
        rng = ""
        if lp.get("minimum_output") is not None and lp.get("maximum_output") is not None:
            rng = f", output limited to {_fmt(lp['minimum_output'])}-{_fmt(lp['maximum_output'])}"
        out.append(Statement(
            "Control loops",
            f"PID loop '{lp.get('object_name') or lp['instance']}' modulates {mv} to hold {cv} at {spv} "
            f"({lp.get('action') or 'action not reported'} acting{'; ' + gains if gains else ''}{rng}).",
            "confirmed", points=linked, evidence={"loop": lp}))
    for r in conn.execute("SELECT ref, data FROM control_meta WHERE kind='limits'"):
        pid = int(r["ref"])
        if pid not in ids:
            continue
        p = names[pid]
        lim = db.jl(r["data"]) or {}
        en = lim.get("limit_enable")
        lo_on = hi_on = True
        if isinstance(en, list) and len(en) >= 2:
            lo_on, hi_on = bool(en[0]), bool(en[1])
        elif isinstance(en, str):
            lo_on, hi_on = "low" in en.lower(), "high" in en.lower()
        bits, when = [], None
        if lim.get("high_limit") is not None and hi_on:
            bits.append(f"high limit {_fmt(lim['high_limit'], p.units)}")
        if lim.get("low_limit") is not None and lo_on:
            bits.append(f"low limit {_fmt(lim['low_limit'], p.units)}")
        if lim.get("alarm_value") is not None:
            when = f"alarms when {lim['alarm_value']}"
        if not bits and not when:
            continue
        extra = []
        if lim.get("deadband") is not None:
            extra.append(f"deadband {_fmt(lim['deadband'], p.units)}")
        if lim.get("time_delay") is not None:
            extra.append(f"delay {_fmt(lim['time_delay'])} s")
        out.append(Statement("Alarms and limits",
                             f"{p.name} " + " and ".join(([f"alarms at {', '.join(bits)}"] if bits else []) + ([when] if when else []))
                             + (f" ({', '.join(extra)})" if extra else "") + ".",
                             "confirmed", points=[p.name], evidence={"limits": lim}))
    # who commands each output right now: priority 16 is usually the controller's own logic
    for r in conn.execute("SELECT point_id, priority_array FROM command_state"):
        if r["point_id"] not in ids:
            continue
        pa = db.jl(r["priority_array"]) or []
        active = [i + 1 for i, v in enumerate(pa) if v is not None]
        if not active:
            continue
        p = names[r["point_id"]]
        top = active[0]
        who = {16: "the station's own logic (priority 16)", 8: "an operator or supervisor override (priority 8)",
               1: "a manual life-safety command (priority 1)"}.get(top, f"priority {top}")
        out.append(Statement("Control loops", f"{p.name} is currently commanded by {who}.", "confirmed",
                             points=[p.name], evidence={"active_priorities": active}))
    return out


# ---------------------------------------------------------------- equipment analysers
def _missing(section: str, what: str, pt: Pt | None = None) -> Statement:
    if pt is not None:
        return Statement(section, f"Not determined: {pt.name} ({what}) has no history in this window.", "unknown",
                         points=[pt.name])
    return Statement(section, f"Not determined: no {what} point was found for this equipment.", "unknown")


def _not_seen(section: str, what: str, why: str) -> Statement:
    return Statement(section, f"Not seen in this window: {what} ({why}).", "unknown")


def _when_on(p: Pt) -> dict:
    return {"point": p.name, "op": "==", "value": "on"} if not p.analog else {"point": p.name, "op": ">", "value": 0}


def _off_expect(p: Pt) -> dict:
    return {"point": p.name, "op": "==", "value": "off"} if not p.analog else {"point": p.name, "op": "<=", "value": 0.5}


def analyse_ahu(d: Data, pts: list[Pt], s: dict) -> list[Statement]:
    out: list[Statement] = []
    sec = SECTIONS["ahu"]
    cmd, sts, spd = find(pts, "sf_cmd"), find(pts, "sf_sts"), find(pts, "sf_spd")
    fan = cmd or sts
    fan_on = d.on(fan) if fan else None
    occ = find(pts, "occ")
    oat = find(pts, "oat")
    # ---- run conditions
    if fan_on is not None:
        o = occupancy(d, fan_on)
        if o and o["on_fraction"] > 0.97:
            out.append(Statement(sec[0], f"The supply fan ran continuously ({o['on_fraction']:.0%} of the window).",
                                 "observed", 0.9, [fan.name], {"occupancy": o}))
        elif o and o["starts_per_day"] > CYCLING_STARTS:
            out.append(Statement(sec[0], f"The supply fan cycles on demand for at least part of the time ({_cycling_text(o)}).",
                                 "observed", 0.7, [fan.name], {"occupancy": o}))
        elif o and o["days"]:
            out.append(Statement(sec[0], f"The supply fan runs on a schedule: {_days_text(o)}.", "observed",
                                 _conf(0.85, sum(v['n'] for v in o["days"].values()) * 20), [fan.name], {"occupancy": o}))
        if occ is not None and d.on(occ) is not None:
            il = interlock(d.on(occ), fan_on, s)
            if il and il["violation"] <= 0.1 and il["a_off_samples"] > s["min_on_samples"]:
                out.append(Statement(sec[0], f"The supply fan runs when {occ.name} is occupied and stops when it "
                                             f"is unoccupied (night setback/setup cycling not seen).",
                                     "observed", _conf(1 - il["violation"], il["b_on_samples"]), [occ.name, fan.name], il,
                                     check={"title": "Fan off when unoccupied", "expect": [_off_expect(fan) | {
                                         "when": {"point": occ.name, "op": "==", "value": "off"}}]}))
    else:
        out.append(_missing(sec[0], "supply fan command or status", fan))
    # ---- fan proof and speed
    if cmd and sts and d.on(cmd) is not None and d.on(sts) is not None:
        il = interlock(d.on(cmd), d.on(sts), s)
        lg = lag(d, cmd, sts)
        if il:
            out.append(Statement(sec[1], f"{sts.name} proves {cmd.name}" + (f" about {lg:.0f} s after the start command"
                                                                              if lg else "") + ".",
                                 "observed", _conf(1 - il["violation"], il["b_on_samples"]), [cmd.name, sts.name],
                                 {**il, "lag_s": lg},
                                 check={"title": "Fan status follows command",
                                        "expect": [{"point": sts.name, "op": "follows", "ref_point": cmd.name,
                                                    "hold_s": 0}]}))
    dsp, dsp_sp = find(pts, "dsp"), find(pts, "dsp_sp")
    if spd and fan_on is not None:
        c = clamp(d.v(spd), fan_on)
        if c:
            out.append(Statement(sec[1], f"The supply fan speed modulates between about {_fmt(c['p05'], spd.units)} "
                                         f"and {_fmt(c['p95'], spd.units)} while running (lowest seen "
                                         f"{_fmt(c['min'], spd.units)}: likely the VFD minimum).",
                                 "observed", 0.8, [spd.name], c))
    if dsp and dsp_sp and fan_on is not None:
        tr = tracking(d.v(dsp), d.v(dsp_sp), fan_on)
        rs = reset_fit(d.v(spd), d.v(dsp_sp)) if spd else None
        if tr:
            out.append(Statement(sec[1], f"Fan speed holds duct static pressure {dsp.name} at {dsp_sp.name} "
                                         f"(median error {_fmt(tr['median_error'], dsp.units)}).",
                                 "observed", 0.85 if tr["median_error"] < 25 else 0.5, [dsp.name, dsp_sp.name, *([spd.name] if spd else [])],
                                 tr, check={"title": "Static pressure tracks setpoint",
                                            "expect": [{"point": dsp.name, "op": "approx", "ref_point": dsp_sp.name,
                                                        "tolerance": max(25.0, tr["p90_error"]),
                                                        "when": _when_on(fan)}]}))
        c = clamp(d.v(dsp_sp), fan_on)
        if c and c["max"] - c["min"] > 10:
            out.append(Statement(sec[1], f"The static pressure setpoint is reset between {_fmt(c['min'], dsp_sp.units)} "
                                         f"and {_fmt(c['max'], dsp_sp.units)} (trim-and-respond or similar).",
                                 "observed", 0.7, [dsp_sp.name], c))
        elif c:
            out.append(Statement(sec[1], f"The static pressure setpoint is fixed at {_fmt(c['p95'], dsp_sp.units)}.",
                                 "observed", 0.85, [dsp_sp.name], c))
        del rs
    elif dsp is None and spd is not None:
        out.append(_missing(sec[1], "duct static pressure"))
    # ---- discharge air temperature
    dat, dat_sp = find(pts, "dat"), find(pts, "dat_sp")
    if dat_sp and fan_on is not None:
        fit = reset_fit(d.v(oat), d.v(dat_sp)) if oat else None
        if fit and fit["type"] == "fixed":
            out.append(Statement(sec[2], f"The discharge air temperature setpoint is fixed at {_fmt(fit['value'], dat_sp.units)}.",
                                 "observed", 0.85, [dat_sp.name], fit))
        elif fit and fit["type"] == "reset" and fit["r2"] >= 0.7:
            out.append(Statement(sec[2], f"The discharge air setpoint is reset from outside air: {_fmt(fit['y_a'], dat_sp.units)} "
                                         f"at {_fmt(fit['x_a'], oat.units)} OAT and below, to {_fmt(fit['y_b'], dat_sp.units)} "
                                         f"at {_fmt(fit['x_b'], oat.units)} and above.",
                                 "observed", _conf(fit["r2"], 400), [dat_sp.name, oat.name], fit))
        elif fit and fit["type"] == "linear" and fit["r2"] >= 0.7:
            out.append(Statement(sec[2], f"The discharge air setpoint follows outside air linearly ({fit['slope']:+.2f} per degree OAT "
                                         f"over {fit['x_range'][0]}-{fit['x_range'][1]}; the end limits were not reached).",
                                 "observed", _conf(fit["r2"], 400), [dat_sp.name, oat.name], fit))
        else:
            c = clamp(d.v(dat_sp), fan_on)
            if c:
                out.append(Statement(sec[2], f"The discharge air setpoint varies between {_fmt(c['min'], dat_sp.units)} and "
                                             f"{_fmt(c['max'], dat_sp.units)}, not as a clean function of outside air: likely "
                                             "reset from zone demand (trim-and-respond or warmest/coolest zone).",
                                     "observed", 0.5, [dat_sp.name], {"range": c, "oat_fit": fit}))
        if dat:
            tr = tracking(d.v(dat), d.v(dat_sp), fan_on)
            if tr:
                out.append(Statement(sec[2], f"Heating, cooling and economizer hold {dat.name} at {dat_sp.name} "
                                             f"(median error {_fmt(tr['median_error'], dat.units)}).",
                                     "observed", 0.85 if tr["median_error"] < 1.5 else 0.5, [dat.name, dat_sp.name], tr,
                                     check={"title": "Discharge air tracks setpoint",
                                            "expect": [{"point": dat.name, "op": "approx", "ref_point": dat_sp.name,
                                                        "tolerance": max(1.5, tr["p90_error"]), "when": _when_on(fan)}]}))
    elif dat is None:
        out.append(_missing(sec[2], "discharge air temperature"))
    # ---- economizer
    oad = find(pts, "oad")
    if oad and fan_on is not None:
        vals = d.v(oad)
        c = clamp(vals, fan_on)
        if c:
            minpos = c["p05"]
            if fan_on and occ is not None and d.on(occ) is not None:
                occ_on = d.on(occ)
                c_occ = clamp(vals, [bool(f and o) for f, o in zip(fan_on, occ_on, strict=True)])
                if c_occ:
                    minpos = c_occ["p05"]
            out.append(Statement(sec[3], f"The outside air damper holds a minimum of about {_fmt(minpos, oad.units)} "
                                         "while the fan runs.", "observed", 0.75, [oad.name], c,
                                 check={"title": "Outside air damper at or above minimum",
                                        "expect": [{"point": oad.name, "op": ">=", "value": max(0.0, minpos - 2),
                                                    "when": _when_on(fan)}]}))
            econ_on = [None if v is None or not f else v > minpos + 10 for v, f in zip(vals, fan_on, strict=True)]
            if oat and sum(1 for x in econ_on if x) >= s["min_on_samples"]:
                oat_v = d.v(oat)
                th = threshold(oat_v, econ_on, s)
                low = None
                if th and th["on_when"] == "above":
                    # opens only in a band: a low cut-off (mixed-air low limit, heating) and a high limit above it
                    low = th
                    th = threshold(mask(oat_v, [x is not None and x > low["threshold"] for x in oat_v]), econ_on, s)
                if low and th and th["on_when"] == "below":
                    out.append(Statement(sec[3], f"Below about {_fmt(low['threshold'], oat.units)} outside air the damper "
                                                 "stays at minimum (cold-weather limit: a mixed air low limit or heating "
                                                 "taking over).", "observed", _conf(low["accuracy"], low["switches"] * 10) * 0.8,
                                         [oad.name, oat.name], low))
                if th and th["on_when"] == "below":
                    out.append(Statement(sec[3], f"The economizer opens beyond minimum only when outside air is below about "
                                                 f"{_fmt(th['threshold'], oat.units)} (high-limit lockout"
                                                 + (f"; seen enabling at {_fmt(th['on_at'], oat.units)} and locking out at "
                                                    f"{_fmt(th['off_at'], oat.units)}" if th['on_at'] and th['off_at'] else "")
                                                 + ").", "observed", _conf(th["accuracy"], th["switches"] * 10),
                                         [oad.name, oat.name], th,
                                         check={"title": "Economizer locked out above the high limit",
                                                "expect": [{"point": oad.name, "op": "<=", "value": minpos + 5,
                                                            "when": {"point": oat.name, "op": ">",
                                                                     "value": round(th["threshold"] + 2, 1)}}]}))
            elif oat:
                rng = clamp(d.v(oat))
                out.append(_not_seen(sec[3], "economizer operation above minimum position",
                                     f"outside air ranged {_fmt(rng['min'] if rng else None, oat.units)} to "
                                     f"{_fmt(rng['max'] if rng else None, oat.units)}"))
    elif oad is None or d.v(oad) is None:
        out.append(_missing(sec[3], "outside air damper", oad))
    # ---- cooling and heating
    for idx, role, label in ((4, "clg", "Cooling"), (5, "htg", "Heating")):
        dev = find(pts, role)
        if dev is None:
            out.append(_missing(sec[idx], label.lower() + " output"))
            continue
        dev_on = d.on(dev)
        if dev_on is None:
            out.append(_missing(sec[idx], label.lower() + " output", dev))
            continue
        if sum(1 for x in dev_on if x) < s["min_on_samples"]:
            rng = clamp(d.v(oat)) if oat else None
            out.append(_not_seen(sec[idx], f"{label.lower()} operation", "the output stayed off in this window"
                                 + (f"; outside air ranged {_fmt(rng['min'], oat.units)} to {_fmt(rng['max'], oat.units)}"
                                    if rng else "")))
            continue
        if fan_on is not None:
            il = interlock(fan_on, dev_on, s)
            if il and il["violation"] <= s["interlock_max_violation"]:
                out.append(Statement(sec[idx], f"{label} ({dev.name}) only runs with the supply fan proven.", "observed",
                                     _conf(1 - il["violation"], il["b_on_samples"]), [dev.name, fan.name], il,
                                     check={"title": f"{label} off when the fan is off",
                                            "expect": [_off_expect(dev) | {"when": _off_expect(fan)}]}))
            elif il:
                out.append(Statement(sec[idx], f"{label} ({dev.name}) was seen on with the fan off "
                                               f"({il['violation']:.0%} of its run time): no fan interlock, or a "
                                               "freeze-protection/morning warm-up mode.", "observed", 0.6,
                                     [dev.name, fan.name], il))
        if oat:
            th = threshold(mask(d.v(oat), fan_on), dev_on, s)
            if th and th["accuracy"] >= 0.85:
                word = "below" if th["on_when"] == "below" else "above"
                out.append(Statement(sec[idx], f"{label} runs only with outside air {word} about "
                                               f"{_fmt(th['threshold'], oat.units)} (an outside air lockout, or "
                                               "simply when the load is there).", "observed",
                                     _conf(th["accuracy"], th["switches"] * 10) * 0.85, [dev.name, oat.name], th))
        if dev.analog:
            c = clamp(d.v(dev), dev_on)
            if c:
                out.append(Statement(sec[idx], f"{dev.name} modulates ({_fmt(c['p05'], dev.units)}-"
                                               f"{_fmt(c['p95'], dev.units)} while active).", "observed", 0.8,
                                     [dev.name], c))
    clg, htg = find(pts, "clg"), find(pts, "htg")
    if clg and htg and d.on(clg) is not None and d.on(htg) is not None:
        both = sum(1 for a, b in zip(d.on(clg), d.on(htg), strict=True) if a and b)
        if both == 0:
            out.append(Statement(sec[2], "Heating and cooling never run together (sequenced from one loop or locked "
                                         "against each other).", "observed", 0.8, [clg.name, htg.name], {"overlap_samples": 0},
                                 check={"title": "No simultaneous heating and cooling",
                                        "expect": [_off_expect(htg) | {"when": _when_on(clg)}]}))
    return out


def analyse_vav(d: Data, pts: list[Pt], s: dict) -> list[Statement]:
    out: list[Statement] = []
    sec = SECTIONS["vav"]
    occ = find(pts, "occ")
    occ_on = d.on(occ) if occ else None
    if occ_on is not None:
        o = occupancy(d, occ_on)
        if o and o["days"]:
            out.append(Statement(sec[0], f"Occupied hours: {_days_text(o)}.", "observed", 0.8, [occ.name], o))
    else:
        out.append(_missing(sec[0], "occupancy", occ))
    flow, flow_sp = find(pts, "flow"), find(pts, "flow_sp")
    fmin, fmax = find(pts, "flow_min"), find(pts, "flow_max")
    if flow_sp:
        c = clamp(d.v(flow_sp), occ_on)
        if fmin and fmax and d.v(fmin) and d.v(fmax):
            cmin, cmax = clamp(d.v(fmin)), clamp(d.v(fmax))
            if cmin and cmax:
                out.append(Statement(sec[1], f"Airflow is reset between the configured minimum {_fmt(cmin['p95'], fmin.units)} "
                                             f"and maximum {_fmt(cmax['p95'], fmax.units)}.", "confirmed",
                                     points=[fmin.name, fmax.name], evidence={"min": cmin, "max": cmax}))
        if c:
            out.append(Statement(sec[1], f"The airflow setpoint ranges {_fmt(c['min'], flow_sp.units)} to "
                                         f"{_fmt(c['max'], flow_sp.units)}" + (" while occupied" if occ_on else "")
                                 + f"; it sits at its minimum ({_fmt(c['p05'], flow_sp.units)}) most of the time when the "
                                   "zone is satisfied.", "observed", 0.75, [flow_sp.name], c,
                                 check={"title": "Airflow setpoint within its range",
                                        "expect": [{"point": flow_sp.name, "op": "between",
                                                    "value": c["min"], "value2": c["max"]}]}))
        if flow:
            tr = tracking(d.v(flow), d.v(flow_sp), occ_on)
            if tr:
                out.append(Statement(sec[1], f"The damper holds {flow.name} at {flow_sp.name} (median error "
                                             f"{_fmt(tr['median_error'], flow.units)}): pressure-independent control.",
                                     "observed", 0.85, [flow.name, flow_sp.name], tr,
                                     check={"title": "Airflow tracks setpoint",
                                            "expect": [{"point": flow.name, "op": "approx", "ref_point": flow_sp.name,
                                                        "tolerance": max(20.0, tr["p90_error"])}]}))
    elif flow is None:
        out.append(_missing(sec[1], "airflow"))
    zt = find(pts, "zone_t")
    hsp, csp, zsp = find(pts, "zone_hsp"), find(pts, "zone_csp"), find(pts, "zone_sp")
    rh = find(pts, "htg")
    if zt and (hsp or zsp) and rh and d.on(rh) is not None:
        ref = hsp or zsp
        err = diff(d.v(zt), d.v(ref))
        rh_on = d.on(rh)
        if sum(1 for x in rh_on if x) >= s["min_on_samples"]:
            th = threshold(err, rh_on, s)
            if th and th["on_when"] == "below":
                out.append(Statement(sec[2], f"Reheat ({rh.name}) comes on when the zone falls about "
                                             f"{_fmt(abs(th['threshold']))} below {ref.name}.", "observed",
                                     _conf(th["accuracy"], th["switches"] * 10), [zt.name, ref.name, rh.name], th))
            if flow_sp:
                fl = clamp(d.v(flow_sp), rh_on)
                if fl:
                    out.append(Statement(sec[2], f"During reheat the airflow setpoint is about {_fmt(fl['p05'], flow_sp.units)} "
                                                 f"to {_fmt(fl['p95'], flow_sp.units)} (heating minimum airflow).",
                                         "observed", 0.7, [flow_sp.name, rh.name], fl))
        else:
            out.append(_not_seen(sec[2], "reheat", "the reheat output stayed off"))
    elif rh is None:
        out.append(Statement(sec[2], "No reheat output found: cooling-only box, or reheat is not exported.", "unknown"))
    if zt and (csp or zsp) and flow_sp:
        ref = csp or zsp
        err = diff(d.v(zt), d.v(ref))
        c_sp = clamp(d.v(flow_sp))
        if c_sp:
            above_min = [None if v is None else v > c_sp["p05"] * 1.15 + 1 for v in d.v(flow_sp)]
            th = threshold(err, above_min, s)
            if th and th["on_when"] == "above":
                out.append(Statement(sec[2], f"Cooling airflow rises above minimum when the zone is more than about "
                                             f"{_fmt(abs(th['threshold']))} above {ref.name}.", "observed",
                                     _conf(th["accuracy"], th["switches"] * 10), [zt.name, ref.name, flow_sp.name], th))
    return out


def analyse_terminal(d: Data, pts: list[Pt], s: dict, kind: str) -> list[Statement]:
    """Fan coils and heat pumps: fan, heating/cooling around the zone setpoints, changeover."""
    out: list[Statement] = []
    sec = SECTIONS[kind]
    occ = find(pts, "occ")
    fan = find(pts, "sf_cmd") or find(pts, "sf_sts")
    fan_on = d.on(fan) if fan else None
    if fan_on is not None:
        o = occupancy(d, fan_on)
        if o and o["on_fraction"] > 0.97:
            out.append(Statement(sec[0], "The fan runs continuously.", "observed", 0.85, [fan.name], o))
        elif o and o["starts_per_day"] > CYCLING_STARTS:
            out.append(Statement(sec[0], f"The fan cycles on demand for at least part of the time ({_cycling_text(o)}).",
                                 "observed", 0.7, [fan.name], o))
        elif o and o["days"]:
            out.append(Statement(sec[0], f"The fan runs {_days_text(o)} (cycles with demand when off-hours, if any).",
                                 "observed", 0.7, [fan.name], o))
        if occ and d.on(occ) is not None:
            il = interlock(d.on(occ), fan_on, s)
            if il and il["violation"] < 0.1:
                out.append(Statement(sec[0], f"The fan runs only when {occ.name} is occupied.", "observed",
                                     _conf(1 - il["violation"], il["b_on_samples"]), [occ.name, fan.name], il))
    zt = find(pts, "zone_t")
    hsp, csp, zsp = find(pts, "zone_hsp"), find(pts, "zone_csp"), find(pts, "zone_sp")
    rev = find(pts, "rev")
    comp = find(pts, "comp")
    heat = find(pts, "htg")
    cool = find(pts, "clg")
    if kind == "heatPump" and comp is not None and rev is not None and d.on(comp) is not None and d.on(rev) is not None:
        comp_on, rev_on = d.on(comp), d.on(rev)
        heat_on = [None if a is None or b is None else bool(a and b) for a, b in zip(comp_on, rev_on, strict=True)]
        cool_on = [None if a is None or b is None else bool(a and not b) for a, b in zip(comp_on, rev_on, strict=True)]
        out.append(Statement(sec[1], f"{rev.name} switches the compressor between heating and cooling "
                                     "(reversing valve energised in heating, by the data: check the unit, as some "
                                     "makes energise it in cooling).", "observed", 0.6, [rev.name, comp.name]))
        heat, cool = None, None
        pairs = (("heating", heat_on, hsp or zsp, "below"), ("cooling", cool_on, csp or zsp, "above"))
    else:
        pairs = (("heating", d.on(heat) if heat else None, hsp or zsp, "below"),
                 ("cooling", d.on(cool) if cool else None, csp or zsp, "above"))
    if zt is None:
        out.append(_missing(sec[1], "zone temperature"))
        return out
    for label, on, ref, side in pairs:
        if on is None:
            out.append(_missing(sec[1], f"{label} output"))
            continue
        if sum(1 for x in on if x) < s["min_on_samples"]:
            out.append(_not_seen(sec[1], label, f"the {label} output stayed off"))
            continue
        if ref is None:
            out.append(_missing(sec[1], f"{label} setpoint"))
            continue
        err = diff(d.v(zt), d.v(ref))
        th = threshold(err, on, s)
        if th and th["on_when"] == side:
            start_at = th["on_at"] if th["on_at"] is not None else th["threshold"]
            th["start_at"] = start_at
            out.append(Statement(sec[1], f"{label.capitalize()} starts when the zone is about {_fmt(abs(start_at))} "
                                         f"{'below' if side == 'below' else 'above'} {ref.name}"
                                 + (f" (on at {_fmt(th['on_at'])}, off at {_fmt(th['off_at'])} from setpoint)"
                                    if th["on_at"] is not None and th["off_at"] is not None else "") + ".",
                                 "observed", _conf(th["accuracy"], th["switches"] * 10), [zt.name, ref.name], th))
        if fan_on is not None:
            il = interlock(fan_on, on, s)
            if il and il["violation"] <= s["interlock_max_violation"]:
                out.append(Statement(sec[1], f"{label.capitalize()} only runs with the fan on.", "observed",
                                     _conf(1 - il["violation"], il["b_on_samples"]), [fan.name], il))
    return out


def analyse_plant(d: Data, pts: list[Pt], s: dict, kind: str) -> list[Statement]:
    out: list[Statement] = []
    sec = SECTIONS[kind]
    hot = kind == "hwPlant"
    unit_word = "boiler" if hot else "chiller"
    sup = find(pts, "hws" if hot else "chws")
    sup_sp = find(pts, "hws_sp" if hot else "chws_sp")
    ret = find(pts, "hwr" if hot else "chwr")
    oat = find(pts, "oat")
    units = [p for p in pts if unit_word in p.words and not p.analog and not ({"alarm", "status"} & p.words)
             and ({"enable", "run", "cmd"} & p.words)]
    if not units:
        units = [p for p in pts if unit_word in p.words and not p.analog and not ({"alarm"} & p.words)]
    pumps = [p for p in pts if "pump" in p.words and not p.analog and not ({"alarm", "status"} & p.words)]
    if not pumps:
        pumps = [p for p in pts if "pump" in p.words and not p.analog and "alarm" not in p.words]
    any_on = None
    if units:
        ons = [d.on(u) for u in units if d.on(u) is not None]
        if ons:
            any_on = [None if all(x is None for x in col) else any(bool(x) for x in col) for col in zip(*ons, strict=True)]
    # ---- plant enable
    if any_on is not None and oat:
        th = threshold(d.v(oat), any_on, s)
        want = "below" if hot else "above"
        if th and th["on_when"] == want and th["accuracy"] >= 0.8:
            out.append(Statement(sec[0], f"The plant is enabled when outside air is {want} about "
                                         f"{_fmt(th['threshold'], oat.units)}"
                                 + (f" (seen enabling at {_fmt(th['on_at'], oat.units)} and disabling at "
                                    f"{_fmt(th['off_at'], oat.units)})" if th["on_at"] and th["off_at"] else "") + ".",
                                 "observed", _conf(th["accuracy"], th["switches"] * 10), [oat.name, *[u.name for u in units]], th,
                                 check={"title": f"Plant off with outside air {'above' if hot else 'below'} the enable point",
                                        "expect": [_off_expect(u) | {"when": {"point": oat.name, "op": ">" if hot else "<",
                                                                              "value": round(th["threshold"] + (2 if hot else -2), 1)}}
                                                   for u in units[:1]]}))
        elif any_on is not None and all(x for x in any_on if x is not None):
            out.append(Statement(sec[0], "The plant ran the whole window; its outside air enable point (if any) was not "
                                         "crossed.", "unknown"))
    elif not units:
        out.append(_missing(sec[0], f"{unit_word} enable/command"))
    # ---- supply temperature and reset
    if sup_sp and oat:
        fit = reset_fit(d.v(oat), d.v(sup_sp))
        if fit and fit["type"] == "fixed":
            out.append(Statement(sec[1], f"The supply water setpoint is fixed at {_fmt(fit['value'], sup_sp.units)}.",
                                 "observed", 0.85, [sup_sp.name], fit))
        elif fit and fit["type"] in ("reset", "linear") and fit["r2"] >= 0.7:
            if fit["type"] == "reset":
                txt = (f"The supply water setpoint is reset from outside air: {_fmt(fit['y_a'], sup_sp.units)} at "
                       f"{_fmt(fit['x_a'], oat.units)} OAT and below, to {_fmt(fit['y_b'], sup_sp.units)} at "
                       f"{_fmt(fit['x_b'], oat.units)} and above.")
            else:
                txt = (f"The supply water setpoint follows outside air ({fit['slope']:+.2f} per degree) over "
                       f"{fit['x_range'][0]}-{fit['x_range'][1]}; the end limits were not reached.")
            out.append(Statement(sec[1], txt, "observed", _conf(fit["r2"], 400), [sup_sp.name, oat.name], fit))
        if sup:
            tr = tracking(d.v(sup), d.v(sup_sp), any_on)
            if tr:
                out.append(Statement(sec[1], f"The {unit_word}s hold {sup.name} at {sup_sp.name} "
                                             f"(median error {_fmt(tr['median_error'], sup.units)}).", "observed",
                                     0.85 if tr["median_error"] < 2 else 0.5, [sup.name, sup_sp.name], tr,
                                     check={"title": "Supply water tracks setpoint",
                                            "expect": [{"point": sup.name, "op": "approx", "ref_point": sup_sp.name,
                                                        "tolerance": max(2.0, tr["p90_error"])}
                                                       | ({"when": _when_on(units[0])} if units else {})]}))
    elif sup and oat and any_on is not None:
        fit = reset_fit(d.v(oat), mask(d.v(sup), [o is not False for o in any_on]))
        if fit and fit["type"] in ("reset", "linear") and fit["r2"] >= 0.6:
            out.append(Statement(sec[1], f"No setpoint point is exported, but {sup.name} follows outside air "
                                         "(an outdoor reset, likely inside the boiler/chiller controller).",
                                 "observed", 0.55, [sup.name, oat.name], fit))
    elif sup is None:
        out.append(_missing(sec[1], "supply water temperature"))
    if ret and sup:
        dt = diff(d.v(sup), d.v(ret), absolute=True)
        c = clamp(dt, any_on)
        if c:
            out.append(Statement(sec[1], f"Loop delta-T while running is about {_fmt(c['p05'])}-{_fmt(c['p95'])}.",
                                 "observed", 0.7, [sup.name, ret.name], c))
    # ---- staging and rotation
    if len(units) >= 2:
        first_on: list[str] = []
        all_changes = []
        for u in units:
            for t, v in d.changes(u):
                all_changes.append((t, u.name, v > 0.5))
        all_changes.sort()
        running: set[str] = set()
        for _t, name, on in all_changes:
            if on and not running:
                first_on.append(name)
            (running.add if on else running.discard)(name)
        lead_counts = {n: first_on.count(n) for n in {u.name for u in units}}
        if len(first_on) >= 2:
            leaders = [n for n, c in lead_counts.items() if c]
            if len(leaders) > 1:
                out.append(Statement(sec[2], f"Lead {unit_word} rotates: each start was led by "
                                             + ", ".join(f"{n} ({c}x)" for n, c in sorted(lead_counts.items())) + ".",
                                     "observed", 0.7, sorted(lead_counts), {"lead_counts": lead_counts}))
            else:
                out.append(Statement(sec[2], f"{leaders[0]} always started first in this window: fixed lead, or the "
                                             "rotation period is longer than the window.", "observed", 0.55,
                                     leaders, {"lead_counts": lead_counts}))
        ons = [(u, d.on(u)) for u in units if d.on(u) is not None]
        n_on = [None if any(o[i] is None for _u, o in ons) else sum(1 for _u, o in ons if o[i])
                for i in range(len(d.grid))]
        if oat and sum(1 for n in n_on if n and n >= 2) >= s["min_on_samples"]:
            th = threshold(d.v(oat), [None if n is None else n >= 2 for n in n_on], s)
            if th:
                out.append(Statement(sec[2], f"A second {unit_word} stages on mostly with outside air "
                                             f"{'below' if th['on_when'] == 'below' else 'above'} about "
                                             f"{_fmt(th['threshold'], oat.units)} (staging is usually on load; this "
                                             "is the outdoor temperature where it happened).", "observed",
                                     _conf(th["accuracy"], th["switches"] * 10) * 0.8, [u.name for u in units], th))
    # ---- pumps
    if pumps and units and any_on is not None:
        p_ons = [d.on(p) for p in pumps if d.on(p) is not None]
        if p_ons:
            any_pump = [None if all(x is None for x in col) else any(bool(x) for x in col)
                        for col in zip(*p_ons, strict=True)]
            il = interlock(any_pump, any_on, s)
            if il and il["violation"] <= s["interlock_max_violation"]:
                names = ", ".join(p.name for p in pumps[:4])
                out.append(Statement(sec[3], f"The {unit_word}s only run with a pump running ({names}): a flow proof "
                                             "interlock.", "observed", _conf(1 - il["violation"], il["b_on_samples"]),
                                     [p.name for p in pumps], il))
        if len(pumps) >= 2:
            ons = [d.on(p) for p in pumps]
            if all(o is not None for o in ons):
                both = sum(1 for col in zip(*ons, strict=True) if sum(1 for x in col if x) >= 2)
                one = sum(1 for col in zip(*ons, strict=True) if sum(1 for x in col if x) == 1)
                if one and both / max(1, one + both) < 0.05:
                    out.append(Statement(sec[3], "Pumps run one at a time (lead/standby).", "observed", 0.7,
                                         [p.name for p in pumps], {"one": one, "both": both}))
    return out


# ---------------------------------------------------------------- driver
def infer(conn: sqlite3.Connection, settings: dict | None, start: float, end: float, *, equip: str | None = None,
          tz=None) -> dict:
    s = {**DEFAULTS, **{k: v for k, v in (settings or {}).items() if v is not None}}
    data = Data(conn, s, start, end, tz)
    results = []
    for g in groups(conn, None):
        if equip and norm_key(g["id"]) != norm_key(equip) and not (equip.lower() in ("plant", "plants") and g["kind"] in ("hwPlant", "chwPlant")):
            continue
        pts = g["points"]
        kind = g["kind"]
        if kind == "ahu":
            stmts = analyse_ahu(data, pts, s)
        elif kind == "vav":
            stmts = analyse_vav(data, pts, s)
        elif kind in ("fcu", "heatPump"):
            stmts = analyse_terminal(data, pts, s, kind)
        else:
            stmts = analyse_plant(data, pts, s, kind)
        stmts = configured(conn, pts) + stmts
        no_data = [p.name for p in pts if p.id in data.ctx.no_data]
        results.append({"equip": g["id"], "kind": kind, "label": KIND_LABEL[kind],
                        "statements": [asdict(x) for x in stmts], "no_data_points": no_data,
                        "counts": {st: sum(1 for x in stmts if x.status == st) for st in STATUSES}})
    return {"start": start, "end": end, "days": round((end - start) / 86400, 1), "equipment": results,
            "settings": s}


def to_markdown(result: dict, site: str = "", tz=None) -> str:
    def ts(t):
        dt = datetime.fromtimestamp(t, tz) if tz else datetime.fromtimestamp(t)
        return dt.strftime("%Y-%m-%d %H:%M")

    lines = [f"# Inferred sequences of operation{(' — ' + site) if site else ''}", "",
             f"Trend window {ts(result['start'])} to {ts(result['end'])} ({result['days']} days).", "",
             "Each statement is marked **Confirmed** (stated by the controller's own configuration: a Loop object, "
             "an alarm limit, a command priority), **Observed** (inferred from trend history, with a confidence) or "
             "**Unknown** (the data cannot show it yet). Observed statements are patterns in data, not a reading of the "
             "program: verify them before relying on them, for example with the commissioning plan this tool can build.",
             ""]
    for eq in result["equipment"]:
        lines += [f"## {eq['equip']} ({eq['label']})", ""]
        by_sec: dict[str, list[dict]] = {}
        for st in eq["statements"]:
            by_sec.setdefault(st["section"], []).append(st)
        n = 0
        for sec in SECTIONS[eq["kind"]]:
            items = by_sec.get(sec)
            if not items:
                continue
            n += 1
            lines += [f"### {n}. {sec}", ""]
            for st in items:
                tag = {"confirmed": "Confirmed", "observed": f"Observed, {int(round((st['confidence'] or 0) * 100))}%",
                       "unknown": "Unknown"}[st["status"]]
                lines.append(f"- **[{tag}]** {st['text']}")
            lines.append("")
        if eq["no_data_points"]:
            lines += [f"_No history in this window for: {', '.join(eq['no_data_points'][:20])}._", ""]
    lines += ["---", "Generated by niagara-mcp infer_sequence. Inferred from data; the controller program is the "
              "authority."]
    return "\n".join(lines)


def to_test_plan(result: dict, equip: str, *, include_active: bool = False) -> dict | None:
    """A cx plan (see cx.py) that checks the observed statements of one equipment. Passive by default."""
    eq = next((e for e in result["equipment"] if e["equip"].lower() == equip.lower()), None)
    if eq is None:
        return None
    steps = []
    for st in eq["statements"]:
        if st["status"] != "observed":
            continue
        if st.get("check"):
            steps.append({"title": st["check"]["title"], "soo_ref": st["text"], "mode": "passive",
                          "expect": st["check"]["expect"]})
        if include_active and st.get("active"):
            steps.append({**st["active"], "soo_ref": st["text"], "mode": "active"})
    if not steps:
        return None
    return {"title": f"{eq['equip']}: verify the inferred sequence", "equip": eq["equip"],
            "source": "Inferred by niagara-mcp infer_sequence from trend history", "steps": steps[:50]}


def active_suggestions(result: dict, conn: sqlite3.Connection, equip: str) -> list[dict]:
    """Bump-and-watch tests for terminal units: raise or lower a commandable zone setpoint and expect heating or
    cooling to respond. Built only when active checks are switched on; each still needs the usual
    propose/confirm and is released afterwards."""
    eq = next((e for e in result["equipment"] if e["equip"].lower() == equip.lower()), None)
    if eq is None or eq["kind"] not in ("vav", "fcu", "heatPump"):
        return []
    pts = load_points(conn, equip)
    zt = find(pts, "zone_t")
    out = []
    for role, out_role, delta, label in (("zone_hsp", "htg", 3.0, "heating"), ("zone_csp", "clg", -3.0, "cooling")):
        sp = find(pts, role) or find(pts, "zone_sp")
        dev = find(pts, out_role)
        if not (zt and sp and dev and sp.commandable):
            continue
        cur = conn.execute("SELECT value FROM current WHERE point_id=?", (zt.id,)).fetchone()
        if not cur or cur["value"] is None:
            continue
        target = round(float(cur["value"]) + delta, 1)
        out.append({"title": f"Call for {label}: {sp.name} to {target}", "setup": [{"point": sp.name, "value": target}],
                    "settle_s": 30, "expect": [_when_on(dev) | {"within_s": 600}],
                    "notes": f"Moves {sp.name} {abs(delta):.0f} degrees past the zone temperature and expects {dev.name} "
                             "to respond within 10 minutes; the override is released afterwards."})
    return out


def summarize(result: dict) -> list[dict]:
    return [{"equip": e["equip"], "kind": e["label"], **e["counts"],
             "highlights": [x["text"] for x in e["statements"] if x["status"] in ("confirmed", "observed")][:6],
             "gaps": [x["text"] for x in e["statements"] if x["status"] == "unknown"][:6]}
            for e in result["equipment"]]


def is_finite(x: Any) -> bool:
    return isinstance(x, int | float) and math.isfinite(x)

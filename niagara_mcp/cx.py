"""Commissioning (functional performance testing) against a sequence of operations.

The user pastes a sequence of operations (SOO). Claude turns it into a test plan,
saves it with save_plan, then runs it:

* passive steps check stored history (or current values) only; nothing is written.
* active steps place temporary overrides through the normal safe write path
  (allowlist, limits, the configured write priority, 8 by default), check how the equipment responds, and
  ALWAYS release every override they applied, even when the step fails or errors.

Results are kept per run in cx_results; report_markdown turns the latest result of
each step into a commissioning report.

Plan format (JSON; this is what Claude writes)
----------------------------------------------
{
  "title": "AHU-1 functional test",             required
  "equip": "AHU-1",                              optional
  "source": "<SOO text, or where it came from>", optional
  "steps": [                                     1-50 steps
    {
      "id": "S1",                  optional, unique; defaults to S1, S2, ... by position
      "title": "Supply fan status follows command",
      "soo_ref": "The supply fan shall start ...",   clause quoted from the SOO
      "mode": "passive" | "active",                  default passive
      "setup": [{"point": "EF1_Cmd", "value": "on"}], active only: temporary overrides,
                                                     applied in order, released in reverse
      "settle_s": 10,              wait after setup before the first check (0-900, default 10)
      "expect": [ <expectation>, ... ],               at least one
      "notes": "free text"
    }
  ]
}

Expectation:
{
  "point": "RTU2_SAT",
  "op": "==" | "!=" | ">" | ">=" | "<" | "<=" | "between" | "approx" | "follows",
  "value": 13 | "on" | "off" | "active" | "inactive",
  "value2": 16,              upper bound for "between" (value is the lower bound)
  "tolerance": 0.5,          for "approx" (default 0.5)
  "ref_point": "RTU2_SAT_SP",  compare against this point's value instead of "value"
                             (any op except between); required for "follows", which
                             means the point equals ref_point (e.g. status follows command)
  "within_s": 30,            active: how long to keep polling after settle_s (default settle_s, max 900)
  "hold_s": 900,             passive history: the condition must hold continuously for at
                             least this long (longest unbroken run); active: once true it
                             must stay true this long
  "when": {"point": "AHU1_SF_Sts", "op": "==", "value": "on"}
                             only evaluate at times this is true (any op except follows;
                             "value2"/"tolerance"/"ref_point" work as above)
}

on/active/true -> 1 and off/inactive/false -> 0. "==" and "!=" on analog values use a
1e-6 tolerance; use "approx" for real measurements.

Timing of an active step: setup overrides -> wait settle_s -> poll every 2 s until each
expectation is true or within_s has passed. time_to_pass_s is measured from the end of setup.

Passive history: the window is sampled (every 60 s, finer for short windows); a stored
value holds until the next stored row, for at most max_gap_s. An expectation passes when it
holds for >= 95 % of the sampled time where data exists and "when" is true. A window with
start == end checks current values only.
"""

from __future__ import annotations

import asyncio
import bisect
import math
import sqlite3
from typing import Any, Awaitable, Callable

from . import db
from . import overrides

OPS = ("==", "!=", ">", ">=", "<", "<=", "between", "approx", "follows")
MODES = ("passive", "active")
STATUSES = ("pass", "fail", "error", "skipped")
DEFAULT_SETTLE_S = 10.0
MAX_SETTLE_S = 900.0
MAX_WITHIN_S = 900.0
MAX_HOLD_S = 7 * 86400.0
MAX_SETUP = 10
POLL_EVERY_S = 2.0
EQ_TOL = 1e-6
_TRUE = {"on", "active", "true", "1", "yes", "start", "run", "open", "enabled", "enable"}
_FALSE = {"off", "inactive", "false", "0", "no", "stop", "closed", "close", "disabled", "disable"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS cx_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT, equip TEXT, source_text TEXT,
    plan TEXT NOT NULL DEFAULT '{}',
    created_ts REAL, updated_ts REAL
);
CREATE TABLE IF NOT EXISTS cx_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL,
    step_id TEXT NOT NULL,
    run_ts REAL NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS cx_results_plan ON cx_results(plan_id, step_id, id);
"""


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


# ------------------------------------------------------------------ values
def to_num(value: Any) -> float | None:
    """Comparison value: numbers as float, on/off words as 1/0. None if unusable."""
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        f = float(value)
        return None if math.isnan(f) or math.isinf(f) else f
    text = str(value).strip().lower()
    if text in _TRUE:
        return 1.0
    if text in _FALSE:
        return 0.0
    try:
        f = float(text)
    except ValueError:
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _is_binary(otype: str | None) -> bool:
    return bool(otype) and otype in overrides.BINARY


def _fmt(value: float | None, otype: str | None = None) -> str:
    if value is None:
        return "no data"
    if _is_binary(otype):
        return "on" if value >= 0.5 else "off"
    if otype in overrides.MULTISTATE:
        return str(int(value))
    return f"{value:.6g}"


def compare(op: str, v: float | None, target: float | None = None, target2: float | None = None,
            tolerance: float = 0.5, binary: bool = False) -> bool | None:
    """Evaluate one comparison. None when a value is missing."""
    if v is None or target is None:
        return None
    if binary:
        v, target = float(v >= 0.5), float(target >= 0.5)
    if op in ("==", "follows"):
        return abs(v - target) <= EQ_TOL
    if op == "!=":
        return abs(v - target) > EQ_TOL
    if op == ">":
        return v > target
    if op == ">=":
        return v >= target - EQ_TOL
    if op == "<":
        return v < target
    if op == "<=":
        return v <= target + EQ_TOL
    if op == "approx":
        return abs(v - target) <= tolerance + EQ_TOL
    if op == "between":
        if target2 is None:
            return None
        lo, hi = min(target, target2), max(target, target2)
        return lo - EQ_TOL <= v <= hi + EQ_TOL
    raise ValueError(f"unknown op {op!r}")


def _cond_eval(cond: dict, values: dict[str, float | None], kinds: dict[str, str] | None = None) -> bool | None:
    """Evaluate an expectation or 'when' condition against {point name: value}."""
    v = values.get(cond["point"])
    target = values.get(cond["ref_point"]) if cond.get("ref_point") else cond.get("value")
    binary = _is_binary((kinds or {}).get(cond["point"]))
    return compare(cond["op"], v, target, cond.get("value2"), float(cond.get("tolerance", 0.5)), binary)


def _points_of(exp: dict) -> list[str]:
    names = [exp["point"]]
    if exp.get("ref_point"):
        names.append(exp["ref_point"])
    when = exp.get("when")
    if when:
        names.append(when["point"])
        if when.get("ref_point"):
            names.append(when["ref_point"])
    return list(dict.fromkeys(names))


def describe(cond: dict, kinds: dict[str, str] | None = None) -> str:
    """Human wording of an expectation or condition."""
    kinds = kinds or {}
    otype = kinds.get(cond["point"])
    op = cond["op"]
    if op == "follows":
        text = f"{cond['point']} follows {cond['ref_point']}"
    elif op == "between":
        text = f"{cond['point']} between {_fmt(cond.get('value'), otype)} and {_fmt(cond.get('value2'), otype)}"
    else:
        target = cond["ref_point"] if cond.get("ref_point") else _fmt(cond.get("value"), otype)
        if op == "approx":
            text = f"{cond['point']} within ±{float(cond.get('tolerance', 0.5)):g} of {target}"
        else:
            text = f"{cond['point']} {op} {target}"
    if cond.get("hold_s"):
        text += f" for {_dur(cond['hold_s'])}"
    if cond.get("when"):
        text += f" (when {describe(cond['when'], kinds)})"
    return text


def _dur(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    s = float(seconds)
    if s < 120:
        return f"{s:.0f} s"
    if s < 7200:
        return f"{s / 60:.0f} min"
    return f"{s / 3600:.1f} h"


# -------------------------------------------------------------- validation
def _num_field(obj: dict, key: str, default: float | None, lo: float, hi: float, where: str) -> float | None:
    raw = obj.get(key)
    if raw is None:
        return default
    try:
        val = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{where}: {key} must be a number of seconds, not {raw!r}.") from None
    if math.isnan(val) or not (lo <= val <= hi):
        raise ValueError(f"{where}: {key} must be between {lo:g} and {hi:g}.")
    return val


def _norm_cond(conn, raw: Any, where: str, unknown: list[str], kinds: dict[str, str], *, is_when: bool = False) -> dict:
    if not isinstance(raw, dict):
        raise ValueError(f"{where} must be an object like {{\"point\": ..., \"op\": ..., \"value\": ...}}.")
    out: dict[str, Any] = {}

    def canon(name: Any, field: str) -> str | None:
        try:
            row = db.resolve_point(conn, name)
        except db.PointNotFound as exc:
            unknown.append(f"{where}.{field} {name!r}: {exc}")
            return None
        kinds[row["name"]] = row["object_type"]
        return row["name"]

    out["point"] = canon(raw.get("point"), "point")
    op = str(raw.get("op", "==")).strip().lower()
    op = {"=": "==", "eq": "==", "ne": "!=", "<>": "!=", "gt": ">", "ge": ">=", "lt": "<", "le": "<=",
          "~": "approx", "≈": "approx"}.get(op, op)
    if op not in OPS:
        raise ValueError(f"{where}: op {raw.get('op')!r} is not one of {', '.join(OPS)}.")
    if is_when and op == "follows":
        raise ValueError(f"{where}: 'follows' cannot be used in a when condition; use == with ref_point.")
    out["op"] = op
    if raw.get("ref_point") not in (None, ""):
        if op == "between":
            raise ValueError(f"{where}: 'between' takes value and value2, not ref_point.")
        out["ref_point"] = canon(raw.get("ref_point"), "ref_point")
    elif op == "follows":
        raise ValueError(f"{where}: 'follows' needs ref_point (the point it should follow, e.g. the command).")
    if "ref_point" not in out:
        v = to_num(raw.get("value"))
        if v is None:
            raise ValueError(f"{where}: value must be a number or on/off, not {raw.get('value')!r}.")
        out["value"] = v
    if op == "between":
        v2 = to_num(raw.get("value2"))
        if v2 is None:
            raise ValueError(f"{where}: 'between' needs value2 (the upper bound).")
        out["value2"] = v2
    if op == "approx":
        tol = to_num(raw.get("tolerance", 0.5))
        if tol is None or tol < 0:
            raise ValueError(f"{where}: tolerance must be a number of 0 or more.")
        out["tolerance"] = tol
    return out


def validate_plan(conn: sqlite3.Connection, cfg, plan: dict, *, max_steps: int = 50) -> dict:
    """Normalize and check a plan. Raises ValueError with a message safe to show."""
    if not isinstance(plan, dict):
        raise ValueError("The plan must be an object with title and steps.")
    title = str(plan.get("title") or "").strip()
    if not title:
        raise ValueError("The plan needs a title.")
    steps_in = plan.get("steps")
    if not isinstance(steps_in, list) or not steps_in:
        raise ValueError("The plan needs at least one step in 'steps'.")
    if len(steps_in) > max_steps:
        raise ValueError(f"The plan has {len(steps_in)} steps; at most {max_steps} are allowed. Split it into several plans.")
    unknown: list[str] = []
    refused: list[str] = []
    kinds: dict[str, str] = {}
    seen_ids: set[str] = set()
    steps: list[dict] = []
    for idx, raw in enumerate(steps_in, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"Step {idx} must be an object.")
        sid = str(raw.get("id") or f"S{idx}").strip()
        if sid in seen_ids:
            raise ValueError(f"Step id {sid!r} is used twice; step ids must be unique.")
        seen_ids.add(sid)
        where = f"step {sid}"
        mode = str(raw.get("mode") or "passive").strip().lower()
        if mode not in MODES:
            raise ValueError(f"{where}: mode must be 'passive' or 'active', not {raw.get('mode')!r}.")
        settle = _num_field(raw, "settle_s", DEFAULT_SETTLE_S, 0, MAX_SETTLE_S, where)
        step: dict[str, Any] = {
            "id": sid,
            "title": str(raw.get("title") or "").strip() or sid,
            "soo_ref": str(raw.get("soo_ref") or "").strip(),
            "mode": mode,
            "setup": [],
            "settle_s": settle,
            "expect": [],
            "notes": str(raw.get("notes") or "").strip(),
        }
        setup_in = raw.get("setup") or []
        if not isinstance(setup_in, list):
            raise ValueError(f"{where}: setup must be a list of {{point, value}}.")
        if setup_in and mode != "active":
            raise ValueError(f"{where} is passive but has setup overrides. Passive steps never write; "
                             "make it an active step or remove the setup.")
        if len(setup_in) > MAX_SETUP:
            raise ValueError(f"{where}: at most {MAX_SETUP} setup overrides per step.")
        setup_points: set[str] = set()
        for j, s in enumerate(setup_in, start=1):
            sw = f"{where} setup {j}"
            if not isinstance(s, dict):
                raise ValueError(f"{sw} must be an object {{point, value}}.")
            try:
                row = db.resolve_point(conn, s.get("point"))
            except db.PointNotFound as exc:
                unknown.append(f"{sw} {s.get('point')!r}: {exc}")
                continue
            kinds[row["name"]] = row["object_type"]
            if row["name"] in setup_points:
                raise ValueError(f"{sw}: {row['name']} is overridden twice in one step.")
            setup_points.add(row["name"])
            if cfg is None:
                raise ValueError("Active steps need the station configuration to check the write allowlist.")
            try:
                entry = overrides.check_allowed(cfg, row)
                val = overrides.coerce_value(row, s.get("value"), entry)
            except overrides.OverrideRefused as exc:
                refused.append(f"{sw}: {exc}")
                continue
            step["setup"].append({"point": row["name"], "value": val})
        exp_in = raw.get("expect") or []
        if not isinstance(exp_in, list) or not exp_in:
            raise ValueError(f"{where} needs at least one expectation in 'expect'.")
        for k, e in enumerate(exp_in, start=1):
            ew = f"{where} expect {k}"
            exp = _norm_cond(conn, e, ew, unknown, kinds)
            if mode == "active":
                exp["within_s"] = _num_field(e, "within_s", settle, 0, MAX_WITHIN_S, ew)
            hold = _num_field(e, "hold_s", None, 0, MAX_HOLD_S, ew)
            if hold:
                exp["hold_s"] = hold
            if e.get("when"):
                exp["when"] = _norm_cond(conn, e["when"], f"{ew} when", unknown, kinds, is_when=True)
            step["expect"].append(exp)
        steps.append(step)
    problems = []
    if unknown:
        problems.append("Unknown points:\n  - " + "\n  - ".join(unknown))
    if refused:
        problems.append("Setup overrides that the write rules refuse:\n  - " + "\n  - ".join(refused))
    if problems:
        raise ValueError("The plan was not saved.\n" + "\n".join(problems))
    out = {"title": title, "equip": str(plan.get("equip") or "").strip() or None,
           "source": str(plan.get("source") or "").strip(), "steps": steps}
    if plan.get("id") is not None:
        out["id"] = int(plan["id"])
    return out


# ------------------------------------------------------------------- plans
def save_plan(conn: sqlite3.Connection, cfg, plan: dict) -> int:
    """Validate and store a plan; with "id" present the existing plan is replaced."""
    norm = validate_plan(conn, cfg, plan)
    body = {k: v for k, v in norm.items() if k != "id"}
    ts = db.now()
    if "id" in norm:
        n = conn.execute(
            "UPDATE cx_plans SET title=?, equip=?, source_text=?, plan=?, updated_ts=? WHERE id=?",
            (norm["title"], norm["equip"], norm["source"], db.jd(body), ts, norm["id"])).rowcount
        if n != 1:
            raise ValueError(f"No commissioning plan with id {norm['id']}; leave id out to create a new plan.")
        return norm["id"]
    cur = conn.execute(
        "INSERT INTO cx_plans(title, equip, source_text, plan, created_ts, updated_ts) VALUES (?,?,?,?,?,?)",
        (norm["title"], norm["equip"], norm["source"], db.jd(body), ts, ts))
    return int(cur.lastrowid)


def get_plan(conn: sqlite3.Connection, plan_id: int) -> dict:
    row = conn.execute("SELECT * FROM cx_plans WHERE id=?", (int(plan_id),)).fetchone()
    if row is None:
        raise ValueError(f"No commissioning plan with id {plan_id}.")
    plan = db.jl(row["plan"])
    plan["id"] = row["id"]
    plan["created_ts"] = row["created_ts"]
    plan["updated_ts"] = row["updated_ts"]
    return plan


def list_plans(conn: sqlite3.Connection) -> list[dict]:
    out = []
    for row in conn.execute("SELECT * FROM cx_plans ORDER BY id"):
        plan = db.jl(row["plan"])
        steps = plan.get("steps") or []
        latest = _latest_results(conn, row["id"])
        counts = {s: 0 for s in STATUSES}
        for st in steps:
            r = latest.get(st["id"])
            if r is not None:
                counts[r["status"]] += 1
        out.append({
            "id": row["id"], "title": row["title"], "equip": row["equip"],
            "steps": len(steps),
            "active_steps": sum(1 for s in steps if s.get("mode") == "active"),
            "results": counts, "not_run": len(steps) - sum(counts.values()),
            "created_ts": row["created_ts"], "updated_ts": row["updated_ts"],
        })
    return out


def _kinds(conn: sqlite3.Connection, names) -> dict[str, str]:
    out = {}
    for n in set(names):
        row = conn.execute("SELECT object_type FROM points WHERE name=? COLLATE NOCASE ORDER BY present DESC",
                           (n,)).fetchone()
        if row:
            out[n] = row["object_type"]
    return out


def point_kinds(conn: sqlite3.Connection, step: dict) -> dict[str, str]:
    """Point name -> BACnet object type for every point a step uses (for run_active_step's wording)."""
    return _kinds(conn, _step_points(step))


def _step_points(step: dict) -> list[str]:
    names = [s["point"] for s in step.get("setup") or []]
    for e in step.get("expect") or []:
        names += _points_of(e)
    return names


def describe_writes(conn: sqlite3.Connection, cfg, step: dict) -> list[dict]:
    """Preview of the overrides an active step would place (nothing is written)."""
    out = []
    for s in step.get("setup") or []:
        item: dict[str, Any] = {"point": s.get("point"), "value": s.get("value"), "current_value": None}
        try:
            p = db.resolve_point(conn, s.get("point"))
            item["point"] = p["name"]
            entry = overrides.check_allowed(cfg, p)
            val = overrides.coerce_value(p, s.get("value"), entry)
            item["value"] = overrides.display_value(p, val)
            cur = conn.execute("SELECT value, ts FROM current WHERE point_id=?", (p["id"],)).fetchone()
            if cur is not None and cur["value"] is not None:
                item["current_value"] = overrides.display_value(p, cur["value"])
                item["current_as_of_ts"] = cur["ts"]
            if p["units"]:
                item["units"] = p["units"]
            item["write_priority"] = cfg.write_priority
        except (db.PointNotFound, overrides.OverrideRefused) as exc:
            item["refused"] = str(exc)
        out.append(item)
    return out


# ------------------------------------------------------------------ passive
def _series(conn: sqlite3.Connection, name: str, start: float, end: float) -> tuple[list[float], list[float]]:
    """Stored rows for a point covering [start, end], as parallel (ts, value) lists."""
    row = conn.execute("SELECT id FROM points WHERE name=? COLLATE NOCASE ORDER BY present DESC", (name,)).fetchone()
    if row is None:
        return [], []
    pid = row["id"]
    rows = []
    before = conn.execute(
        "SELECT ts, value FROM readings WHERE point_id=? AND ts<? AND value IS NOT NULL ORDER BY ts DESC LIMIT 1",
        (pid, start)).fetchone()
    if before:
        rows.append((before["ts"], before["value"]))
    rows += [(r["ts"], r["value"]) for r in conn.execute(
        "SELECT ts, value FROM readings WHERE point_id=? AND ts>=? AND ts<=? AND value IS NOT NULL ORDER BY ts",
        (pid, start, end))]
    cur = conn.execute("SELECT ts, value FROM current WHERE point_id=?", (pid,)).fetchone()
    if cur and cur["value"] is not None and cur["ts"] is not None and cur["ts"] <= end:
        if not rows or cur["ts"] > rows[-1][0]:
            rows.append((cur["ts"], cur["value"]))
    rows.sort()
    return [r[0] for r in rows], [float(r[1]) for r in rows]


def _value_at(series: tuple[list[float], list[float]], t: float, max_gap_s: float) -> float | None:
    ts, vals = series
    i = bisect.bisect_right(ts, t) - 1
    if i < 0 or t - ts[i] > max_gap_s:
        return None
    return vals[i]


def _current_values(conn: sqlite3.Connection, names) -> tuple[dict[str, float | None], dict[str, float | None]]:
    vals, ages = {}, {}
    for n in names:
        row = conn.execute(
            "SELECT c.value, c.ts FROM points p JOIN current c ON c.point_id=p.id WHERE p.name=? COLLATE NOCASE "
            "ORDER BY p.present DESC", (n,)).fetchone()
        vals[n] = None if row is None or row["value"] is None else float(row["value"])
        ages[n] = None if row is None or row["ts"] is None else round(db.now() - row["ts"], 1)
    return vals, ages


def _step_status(checks: list[dict]) -> str:
    sts = [c["status"] for c in checks]
    if not sts:
        return "skipped"
    if "error" in sts:
        return "error"
    if "fail" in sts:
        return "fail"
    if all(s == "pass" for s in sts):
        return "pass"
    return "skipped"


def evaluate_passive(conn: sqlite3.Connection, step: dict, start_ts: float, end_ts: float, *,
                     min_fraction: float = 0.95, max_gap_s: float = 1800.0) -> dict:
    """Check a step's expectations against stored history (or current values when start == end).

    Nothing is written. A stored value is taken to hold until the next stored row, for at most
    max_gap_s (the poller stores a heartbeat row every 15 min even when nothing changes).
    """
    kinds = _kinds(conn, _step_points(step))
    checks = []
    now_mode = float(start_ts) >= float(end_ts)
    if now_mode:
        names = {n for e in step["expect"] for n in _points_of(e)}
        vals, ages = _current_values(conn, names)
        for exp in step["expect"]:
            observed = {n: _fmt(vals.get(n), kinds.get(n)) for n in _points_of(exp)}
            check: dict[str, Any] = {"expectation": exp, "description": describe(exp, kinds), "observed": observed,
                                     "age_s": {n: ages.get(n) for n in _points_of(exp)}}
            if exp.get("when") is not None:
                w = _cond_eval(exp["when"], vals, kinds)
                if w is None:
                    check.update(status="skipped", message="no current value for the 'when' condition")
                    checks.append(check)
                    continue
                if not w:
                    check.update(status="skipped", message=f"condition not met now: {describe(exp['when'], kinds)}")
                    checks.append(check)
                    continue
            ok = _cond_eval(exp, vals, kinds)
            if ok is None:
                check.update(status="skipped", message="no data: no current value polled")
            else:
                check.update(status="pass" if ok else "fail",
                             message="holds now" if ok else "does not hold now")
            checks.append(check)
        return {"step_id": step["id"], "mode": "passive", "status": _step_status(checks),
                "window": {"start_ts": start_ts, "end_ts": end_ts, "mode": "now"}, "checks": checks}

    start_ts, end_ts = float(start_ts), float(end_ts)
    span = end_ts - start_ts
    dt = 60.0 if span >= 6000 else max(1.0, span / 100.0)
    n = int(span // dt) + 1
    samples = [start_ts + i * dt for i in range(n)]
    cache: dict[str, tuple[list[float], list[float]]] = {}
    for exp in step["expect"]:
        for name in _points_of(exp):
            if name not in cache:
                cache[name] = _series(conn, name, start_ts, end_ts)
        evaluated = held = no_data = when_false = 0
        run = best_run = 0.0
        run_start = None
        obs_min = obs_max = None
        last_v = None
        for t in samples:
            vals = {name: _value_at(cache[name], t, max_gap_s) for name in _points_of(exp)}
            if exp.get("when") is not None:
                w = _cond_eval(exp["when"], vals, kinds)
                if w is None:
                    no_data += 1
                    run_start = None
                    continue
                if not w:
                    when_false += 1
                    run_start = None
                    continue
            ok = _cond_eval(exp, vals, kinds)
            if ok is None:
                no_data += 1
                run_start = None
                continue
            evaluated += 1
            v = vals[exp["point"]]
            last_v = v
            obs_min = v if obs_min is None else min(obs_min, v)
            obs_max = v if obs_max is None else max(obs_max, v)
            if ok:
                held += 1
                run_start = t if run_start is None else run_start
                run = t - run_start + dt
                best_run = max(best_run, run)
            else:
                run_start = None
        check = {"expectation": exp, "description": describe(exp, kinds)}
        otype = kinds.get(exp["point"])
        frac = held / evaluated if evaluated else None
        check["observed"] = {
            "fraction_true": None if frac is None else round(frac, 4),
            "evaluated_s": round(evaluated * dt),
            "no_data_s": round(no_data * dt),
            "condition_false_s": round(when_false * dt) if exp.get("when") else None,
            "min": _fmt(obs_min, otype) if obs_min is not None else None,
            "max": _fmt(obs_max, otype) if obs_max is not None else None,
            "last": _fmt(last_v, otype) if last_v is not None else None,
            "longest_true_run_s": round(min(best_run, span)) if evaluated else None,
        }
        if not evaluated:
            if exp.get("when") and when_false:
                check.update(status="skipped", message=f"condition never met in the window: {describe(exp['when'], kinds)}")
            else:
                check.update(status="skipped", message="no data: no stored values for these points in the window")
        elif exp.get("hold_s"):
            ok = best_run >= float(exp["hold_s"]) - dt / 2
            check.update(status="pass" if ok else "fail",
                         message=(f"held continuously for {_dur(best_run)} (needed {_dur(exp['hold_s'])}); "
                                  f"true {frac:.0%} of {_dur(evaluated * dt)} evaluated"))
        else:
            ok = frac >= min_fraction
            check.update(status="pass" if ok else "fail",
                         message=f"true {frac:.0%} of {_dur(evaluated * dt)} evaluated (needs {min_fraction:.0%})")
        checks.append(check)
    return {"step_id": step["id"], "mode": "passive", "status": _step_status(checks),
            "window": {"start_ts": start_ts, "end_ts": end_ts, "sample_s": dt}, "checks": checks}


# ------------------------------------------------------------------- active
def _is_failure(result: Any) -> str | None:
    if isinstance(result, dict):
        if result.get("error"):
            return str(result["error"])
        if result.get("ok") is False:
            return str(result.get("message") or "refused")
    return None


async def run_active_step(
    step: dict,
    *,
    override: Callable[[str, Any, str], Awaitable[Any]],
    release: Callable[[str, str], Awaitable[Any]],
    read: Callable[[str], Awaitable[dict]],
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    clock: Callable[[], float] | None = None,
    reason_prefix: str = "Cx test",
    kinds: dict[str, str] | None = None,
) -> dict:
    """Run one active step: override, settle, poll the expectations, then release.

    Every override that was applied is released in reverse order in a finally block, even
    when an override fails, a read raises or the task is cancelled. The I/O is injected so
    the same code runs against the poller or against fakes in tests. kinds (point name ->
    BACnet object type, from point_kinds) only improves the wording (on/off for binary points).
    """
    kinds = kinds or {}
    if clock is None:
        loop = asyncio.get_running_loop()
        clock = loop.time
    reason = f"{reason_prefix} {step['id']}: {step.get('title') or ''}".strip()
    t_start = clock()
    result: dict[str, Any] = {"step_id": step["id"], "mode": "active", "status": "error", "setup": [],
                              "checks": [], "releases": []}
    applied: list[str] = []
    cancelled: BaseException | None = None
    try:
        # before-values, for the record
        for s in step.get("setup") or []:
            entry: dict[str, Any] = {"point": s["point"], "value": s["value"], "before": None}
            try:
                r = await read(s["point"])
                entry["before"] = to_num((r or {}).get("value"))
            except Exception as exc:  # noqa: BLE001 - informational only
                entry["before_error"] = str(exc)
            result["setup"].append(entry)
        # apply overrides in order; stop at the first failure
        for entry in result["setup"]:
            # Counted as applied BEFORE the write is attempted: a write can land even when the
            # call fails afterwards (no acknowledgement, read-back mismatch, a higher priority in
            # control, cancellation after the command was queued). Releasing a point that was never
            # written is harmless, because its slot was checked empty before the step started.
            applied.append(entry["point"])
            try:
                r = await override(entry["point"], entry["value"], reason)
            except Exception as exc:  # noqa: BLE001
                entry.update(applied=False, error=str(exc))
                result["error"] = f"Override of {entry['point']} failed: {exc}"
                return result
            fail = _is_failure(r)
            if fail:
                entry.update(applied=False, error=fail, result=r)
                result["error"] = f"Override of {entry['point']} failed: {fail}"
                return result
            entry.update(applied=True, result=r)
        t_setup = clock()
        result["setup_s"] = round(t_setup - t_start, 2)
        settle = float(step.get("settle_s", DEFAULT_SETTLE_S))
        if settle > 0:
            await sleep(settle)
        t_settled = clock()
        checks = []
        for exp in step["expect"]:
            within = float(exp.get("within_s", settle))
            checks.append({"expectation": exp, "status": None, "observed": None, "ref_observed": None,
                           "time_to_pass_s": None, "_deadline": t_settled + within + float(exp.get("hold_s") or 0),
                           "_since": None, "_read_error": None, "_reads": 0})
        while True:
            pending = [c for c in checks if c["status"] is None]
            if not pending:
                break
            names = list(dict.fromkeys(n for c in pending for n in _points_of(c["expectation"])))
            vals: dict[str, float | None] = {}
            errors: dict[str, str] = {}
            for n in names:
                try:
                    r = await read(n)
                    vals[n] = to_num((r or {}).get("value"))
                except Exception as exc:  # noqa: BLE001
                    vals[n] = None
                    errors[n] = str(exc)
            now = clock()
            for c in pending:
                exp = c["expectation"]
                pts = _points_of(exp)
                c["observed"] = vals.get(exp["point"])
                ref = exp.get("ref_point")
                c["ref_observed"] = vals.get(ref) if ref else None
                err = next((errors[n] for n in pts if n in errors), None)
                c["_read_error"] = err
                c["_reads"] += 1
                ok = _cond_eval(exp, vals, kinds)
                if ok and exp.get("when") is not None:
                    ok = bool(_cond_eval(exp["when"], vals, kinds))
                if ok:
                    if c["_since"] is None:
                        c["_since"] = now
                    if now - c["_since"] >= float(exp.get("hold_s") or 0):
                        c["status"] = "pass"
                        c["time_to_pass_s"] = round(c["_since"] - t_setup, 2)
                        continue
                else:
                    c["_since"] = None
                if now >= c["_deadline"]:
                    c["status"] = "error" if (ok is None and err) else "fail"
            if all(c["status"] is not None for c in checks):
                break
            await sleep(POLL_EVERY_S)
        for c in checks:
            exp = c["expectation"]
            obs = _fmt(c["observed"], kinds.get(exp["point"]))
            if c["status"] == "pass":
                c["message"] = f"true after {c['time_to_pass_s']:.1f} s"
            elif c["status"] == "error":
                c["message"] = f"could not read: {c['_read_error']}"
            else:
                ref = exp.get("ref_point")
                extra = f", {ref} = {_fmt(c['ref_observed'], kinds.get(ref))}" if ref else ""
                c["message"] = (f"not true within {float(exp.get('within_s', settle)):.0f} s after settle "
                                f"(last {exp['point']} = {obs}{extra})")
            c["description"] = describe(exp, kinds)
            for k in ("_deadline", "_since", "_read_error"):
                c.pop(k, None)
            c["reads"] = c.pop("_reads")
        result["checks"] = checks
        result["status"] = _step_status(checks)
    except asyncio.CancelledError as exc:
        cancelled = exc
        result["error"] = "cancelled"
    except Exception as exc:  # noqa: BLE001
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        # Shielded: an MCP request cancelled by the client (anyio cancel scope) must not cancel the
        # releases. Each release is tried twice.
        import anyio

        with anyio.CancelScope(shield=True):
            for name in reversed(applied):
                rel: dict[str, Any] = {"point": name}
                for attempt in (1, 2):
                    try:
                        r = await release(name, f"{reason} - release")
                        fail = _is_failure(r)
                        rel.update(ok=fail is None, result=r, attempts=attempt)
                        if fail:
                            rel["error"] = fail
                    except BaseException as exc:  # noqa: BLE001 - keep releasing the rest, even when cancelled
                        rel.update(ok=False, error=f"{type(exc).__name__}: {exc}", attempts=attempt)
                        if isinstance(exc, asyncio.CancelledError) and cancelled is None:
                            cancelled = exc
                    if rel.get("ok"):
                        break
                result["releases"].append(rel)
        failed = [r["point"] for r in result["releases"] if not r.get("ok")]
        if failed:
            result["status"] = "error"
            result["unreleased"] = failed
            result["warning"] = ("Release failed for " + ", ".join(failed) +
                                 ". The override may still be in place: release it manually and check the priority array.")
        result["duration_s"] = round(clock() - t_start, 2)
    if cancelled is not None:
        raise cancelled
    return result


# ----------------------------------------------------------------- results
def record_result(conn: sqlite3.Connection, plan_id: int, step_id: str, mode: str, result: dict) -> int:
    status = (result or {}).get("status")
    if mode not in MODES:
        raise ValueError(f"mode must be passive or active, not {mode!r}")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}, not {status!r}")
    cur = conn.execute(
        "INSERT INTO cx_results(plan_id, step_id, run_ts, mode, status, detail) VALUES (?,?,?,?,?,?)",
        (int(plan_id), str(step_id), db.now(), mode, status, db.jd(result)))
    return int(cur.lastrowid)


def _latest_results(conn: sqlite3.Connection, plan_id: int) -> dict[str, dict]:
    out = {}
    for row in conn.execute(
            "SELECT r.* FROM cx_results r JOIN (SELECT step_id, MAX(id) AS mid FROM cx_results WHERE plan_id=? "
            "GROUP BY step_id) m ON m.mid=r.id", (int(plan_id),)):
        d = dict(row)
        d["detail"] = db.jl(row["detail"])
        out[row["step_id"]] = d
    return out


def _cell(text: Any, limit: int = 160) -> str:
    s = " ".join(str(text or "").split()).replace("|", "\\|")
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _evidence(detail: dict, kinds: dict[str, str]) -> str:
    parts = []
    if detail.get("error"):
        parts.append(f"error: {detail['error']}")
    for c in detail.get("checks") or []:
        exp = c.get("expectation") or {}
        desc = describe(exp, kinds) if exp.get("point") else (c.get("description") or "")
        parts.append(f"{desc}: {c.get('status')} ({c.get('message') or ''})")
    if detail.get("unreleased"):
        parts.append("NOT RELEASED: " + ", ".join(detail["unreleased"]))
    return "; ".join(parts) or "-"


def _expected_vs_observed(c: dict, kinds: dict[str, str]) -> tuple[str, str]:
    exp = c.get("expectation") or {}
    expected = describe(exp, kinds) if exp.get("point") else (c.get("description") or "-")
    obs = c.get("observed")
    if isinstance(obs, dict):
        if "fraction_true" in obs:
            bits = []
            if obs.get("fraction_true") is not None:
                bits.append(f"true {obs['fraction_true']:.0%} of {_dur(obs.get('evaluated_s'))}")
            if obs.get("longest_true_run_s") is not None and exp.get("hold_s"):
                bits.append(f"longest run {_dur(obs['longest_true_run_s'])}")
            if obs.get("min") is not None:
                bits.append(f"range {obs['min']} to {obs['max']}")
            observed = ", ".join(bits)
        else:
            observed = ", ".join(f"{k} = {v}" for k, v in obs.items())
    elif obs is None:
        observed = "no value read"
    else:
        observed = f"{exp.get('point')} = {_fmt(obs, kinds.get(exp.get('point')))}"
        if exp.get("ref_point") and c.get("ref_observed") is not None:
            observed += f", {exp['ref_point']} = {_fmt(c['ref_observed'], kinds.get(exp['ref_point']))}"
    return expected, observed or (c.get("message") or "-")


def report_markdown(conn: sqlite3.Connection, plan_id: int, site_name: str, tz=None, priority: int = 8) -> str:
    """Commissioning report from the latest result of each step."""
    plan = get_plan(conn, plan_id)
    steps = plan.get("steps") or []
    latest = _latest_results(conn, plan_id)
    kinds = _kinds(conn, [n for s in steps for n in _step_points(s)])
    counts = {s: 0 for s in STATUSES}
    for st in steps:
        r = latest.get(st["id"])
        if r is not None:
            counts[r["status"]] += 1
    not_run = len(steps) - sum(counts.values())
    run_ts = [r["run_ts"] for r in latest.values()]
    date = db.iso(max(run_ts), tz) if run_ts else db.iso(db.now(), tz)
    lines = [f"# Commissioning report: {plan['title']}", ""]
    lines.append(f"- **Site:** {site_name}")
    if plan.get("equip"):
        lines.append(f"- **Equipment:** {plan['equip']}")
    lines.append(f"- **Plan:** #{plan['id']} ({len(steps)} steps)")
    lines.append(f"- **Date:** {date[:10]}" + (f" (tests run {db.iso(min(run_ts), tz)} to {db.iso(max(run_ts), tz)})"
                                               if run_ts else " (no tests run yet)"))
    if plan.get("source"):
        lines.append(f"- **Sequence of operations:** {_cell(plan['source'], 200)}")
    lines += ["", "## Summary", "",
              "| Pass | Fail | Error | Skipped / no data | Not run |", "|---|---|---|---|---|",
              f"| {counts['pass']} | {counts['fail']} | {counts['error']} | {counts['skipped']} | {not_run} |", ""]
    lines += ["## Test steps", "", "| Step | Title | SOO clause | Mode | Status | Evidence |", "|---|---|---|---|---|---|"]
    for st in steps:
        r = latest.get(st["id"])
        status = r["status"].upper() if r else "NOT RUN"
        ev = _evidence(r["detail"], kinds) if r else "-"
        when = f" ({db.iso(r['run_ts'], tz)})" if r else ""
        lines.append(f"| {_cell(st['id'], 20)} | {_cell(st.get('title'), 80)} | {_cell(st.get('soo_ref'), 160)} | "
                     f"{st.get('mode')} | {status}{when} | {_cell(ev, 400)} |")
    lines += ["", "## Deficiencies", ""]
    defs = []
    for st in steps:
        r = latest.get(st["id"])
        if not r or r["status"] not in ("fail", "error"):
            continue
        detail = r["detail"]
        if detail.get("error"):
            defs.append(f"- **{st['id']} {st.get('title')}**: test error: {detail['error']}")
        if detail.get("unreleased"):
            defs.append(f"- **{st['id']} {st.get('title')}**: override NOT released on {', '.join(detail['unreleased'])}; "
                        "check the priority array and release it manually.")
        for c in detail.get("checks") or []:
            if c.get("status") in ("fail", "error"):
                expected, observed = _expected_vs_observed(c, kinds)
                ref = f" SOO: \"{_cell(st.get('soo_ref'), 160)}\"" if st.get("soo_ref") else ""
                defs.append(f"- **{st['id']} {st.get('title')}**: expected {expected}; observed {observed}.{ref}")
    lines += defs or ["None found in the tests that were run."]
    lines += ["", "## Not tested", ""]
    nt = []
    for st in steps:
        r = latest.get(st["id"])
        if r is None:
            nt.append(f"- {st['id']} {st.get('title')} ({st.get('mode')}): not run")
        elif r["status"] == "skipped":
            reasons = "; ".join(sorted({c.get("message") or "" for c in r["detail"].get("checks") or []
                                        if c.get("status") == "skipped"} - {""}))
            nt.append(f"- {st['id']} {st.get('title')} ({st.get('mode')}): skipped" + (f" - {reasons}" if reasons else ""))
    lines += nt or ["Every step has a result."]
    active = [latest[s["id"]] for s in steps if s.get("mode") == "active" and s["id"] in latest]
    lines += ["", "## Notes", ""]
    if active:
        released = sum(1 for r in active for x in r["detail"].get("releases") or [] if x.get("ok"))
        unreleased = sorted({p for r in active for p in r["detail"].get("unreleased") or []})
        note = (f"Active tests used temporary overrides at BACnet priority {priority} through the normal allowlisted write path; "
                f"{released} override(s) were released after their tests.")
        if unreleased:
            note += f" **Release failed for: {', '.join(unreleased)}** - verify these points manually."
        else:
            note += " No test overrides were left in place."
        lines.append(note)
    else:
        lines.append("No active tests have been run; no values were written for this report.")
    lines.append("Passive checks used stored trend data and current values only. Results reflect the latest run of each step.")
    return "\n".join(lines) + "\n"

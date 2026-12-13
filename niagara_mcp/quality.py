"""Tag quality checks and coverage tracking.

A point is resolved when it is tagged and passes every check here, or is
explicitly excluded with a reason. Nothing else counts toward 100%.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from . import db
from .tagger import DEVICES, FUNCTIONS, NON_SEMANTIC, QUANTITIES, unit_quantity, unit_symbol

# Brick classes too vague to count as a classification
GENERIC_BRICK = {"Point", "Sensor", "Setpoint", "Command", "Status", "Alarm", "Parameter", "Equipment"}

STATE_TAGS = {"run", "enable", "alarm", "occupied", "speed"}

# plausible live-value ranges, in the units shown. Outside air goes to -55 for northern sites.
TEMP_RANGES_C = {
    "zone": (5, 40), "return": (5, 40), "discharge": (0, 65), "mixed": (-45, 50),
    "outside": (-55, 55), "exhaust": (-10, 60), "hot": (5, 115), "chilled": (-5, 35),
    "condenser": (0, 50), "domestic": (5, 90), None: (-60, 150),
}


def markers(tags: dict[str, Any]) -> set[str]:
    return {k for k, v in tags.items() if v is True}


def structural_failures(point: Any, tags: dict[str, Any], equip_id: str | None) -> list[str]:
    """Checks that need only the point record: tag set, units, object type."""
    fails: list[str] = []
    m = markers(tags)
    otype = point["object_type"]
    if "point" not in m:
        fails.append("missing the point marker")
    funcs = [f for f in FUNCTIONS if f in m]
    if len(funcs) != 1:
        fails.append(f"needs exactly one of sensor/cmd/sp (has {', '.join(funcs) or 'none'})")
    semantic = m - NON_SEMANTIC - set(FUNCTIONS) - {"air", "water"}
    if not (semantic & (set(QUANTITIES) | set(DEVICES) | STATE_TAGS)):
        fails.append("no tag says what it measures or controls")
    if not equip_id:
        fails.append("no equipRef")
    # units against the tagged quantity
    uq = unit_quantity(point["units"] or "")
    quantity = next((q for q in QUANTITIES if q in m), None)
    if quantity and uq and otype.startswith("analog"):
        ok = uq == quantity or (uq == "percent" and quantity in ("speed", "humidity", "pf"))
        if not ok:
            fails.append(f"tagged {quantity} but the units are {unit_symbol(point['units'])}")
    # function against the object type
    if funcs:
        func = funcs[0]
        if func == "sensor" and otype.endswith("output"):
            fails.append("tagged sensor but the object is an output")
        if func == "cmd" and not (otype.endswith("output") or point["commandable"] or otype.endswith("value")):
            fails.append("tagged cmd but the object is an input")
        if func == "sp" and otype.endswith("input"):
            fails.append("tagged sp but the object is an input, which cannot be written")
    return fails


def plausibility(point: Any, tags: dict[str, Any], value: float | None) -> str | None:
    """A reason the live value looks wrong for the tagged quantity, or None."""
    if value is None or not point["object_type"].startswith("analog"):
        return None
    m = markers(tags)
    units = point["units"] or ""
    sym = unit_symbol(units)
    if "temp" in m and unit_quantity(units) == "temp":
        v = (value - 32) * 5 / 9 if units == "degrees-fahrenheit" else value - 273.15 if units == "degrees-kelvin" else value
        subject = next((k for k in ("zone", "return", "discharge", "mixed", "outside", "exhaust",
                                    "hot", "chilled", "condenser", "domestic") if k in m), None)
        lo, hi = TEMP_RANGES_C[subject]
        if not (lo <= v <= hi):
            return f"{value:g} {sym} is outside the plausible range for a {subject or ''} temp ({lo} to {hi} °C)".replace("  ", " ")
    if "humidity" in m and not (0 <= value <= 100):
        return f"humidity of {value:g} {sym} is outside 0 to 100"
    if units == "percent" and not (-1 <= value <= 101):
        return f"{value:g} % is outside 0 to 100"
    if "co2" in m and not (200 <= value <= 10000):
        return f"CO2 of {value:g} ppm is outside 200 to 10000"
    if "flow" in m and value < -1:
        return f"negative flow ({value:g} {sym})"
    if "pressure" in m and "air" in m and units == "pascals" and not (-1000 <= value <= 5000):
        return f"air pressure of {value:g} Pa is outside -1000 to 5000"
    if "elec" in m and "freq" in m and units in ("hertz", "", "no-units") and not (45 <= value <= 65):
        return f"line frequency of {value:g} Hz is outside 45 to 65"
    if "elec" in m and "volt" in m and value < 0:
        return f"negative voltage ({value:g} {sym})"
    return None


def check_point(conn: sqlite3.Connection, point: Any) -> list[str]:
    """Every failure for a tagged point; an empty list means it passes."""
    tags = db.jl(point["tags"])
    fails = structural_failures(point, tags, point["equip_id"])
    if point["equip_id"]:
        equip = conn.execute("SELECT site_id FROM equips WHERE id=?", (point["equip_id"],)).fetchone()
        if equip is None:
            fails.append(f"equipRef {point['equip_id']} does not exist")
        elif not conn.execute("SELECT 1 FROM sites WHERE id=?", (equip["site_id"],)).fetchone():
            fails.append("no siteRef")
    if not point["brick_class"]:
        fails.append("no Brick class")
    elif point["brick_class"] in GENERIC_BRICK:
        fails.append(f"Brick class {point['brick_class']} is too generic")
    cur = conn.execute("SELECT value FROM current WHERE point_id=?", (point["id"],)).fetchone()
    reason = plausibility(point, tags, cur["value"] if cur else None)
    if reason:
        fails.append(reason)
    return fails


def classify(conn: sqlite3.Connection, point: Any) -> tuple[str, list[str]]:
    """('tagged' | 'excluded' | 'review' | 'failing' | 'untagged', reasons)."""
    status = point["tag_status"]
    if status == "excluded":
        return "excluded", [point["exclude_reason"] or "excluded"]
    if status == "review":
        return "review", [point["review_reason"] or "needs review"]
    if status in ("auto", "approved"):
        fails = check_point(conn, point)
        return ("failing", fails) if fails else ("tagged", [])
    return "untagged", ["not processed by the tagger yet"]


def coverage(conn: sqlite3.Connection) -> dict:
    """Counts by state, overall and per equip, plus the points still unresolved."""
    overall = {"tagged": 0, "excluded": 0, "review": 0, "failing": 0, "untagged": 0}
    by_equip: dict[str, dict[str, int]] = {}
    unresolved: list[dict] = []
    rows = conn.execute("SELECT * FROM points WHERE present=1 ORDER BY name").fetchall()
    for p in rows:
        state, reasons = classify(conn, p)
        overall[state] += 1
        key = p["equip_id"] or "(no equip)"
        if state == "excluded":
            key = "(excluded)"
        elif state in ("review", "untagged"):
            proposed = db.jl(p["proposed"]) if p["proposed"] else {}
            key = (proposed.get("equip") or {}).get("id") or "(no equip)"
        bucket = by_equip.setdefault(key, {"tagged": 0, "excluded": 0, "review": 0, "failing": 0, "untagged": 0})
        bucket[state] += 1
        if state in ("review", "failing", "untagged"):
            unresolved.append({"point": p["name"], "state": state, "reasons": reasons})
    total = len(rows)
    resolved = overall["tagged"] + overall["excluded"]
    return {
        "total_points": total,
        "resolved": resolved,
        "resolved_pct": round(100.0 * resolved / total, 1) if total else 0.0,
        "complete": total > 0 and resolved == total,
        "overall": overall,
        "by_equip": by_equip,
        "unresolved": unresolved,
    }

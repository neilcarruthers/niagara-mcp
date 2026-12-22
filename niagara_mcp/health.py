"""Is the JACE itself in trouble? CPU, Java heap and memory against limits (health_limits in config.yaml).

The limits are this tool's defaults, not Tridium's: a JACE that sits above 80% CPU has little left for alarms, histories
and someone opening a graphic, and a Java heap that stays nearly full after each garbage collection ends in a restart.
Heap use climbs and drops by design, so the lowest value in the window is what is judged, not the latest.
"""

from __future__ import annotations

import sqlite3
import statistics

from . import db

WINDOW_S = 1800.0
DEFAULTS = {"cpu_pct": 80.0, "cpu_critical_pct": 95.0, "heap_pct": 85.0, "heap_critical_pct": 95.0, "mem_free_mb": 50.0}


def _values(conn: sqlite3.Connection, name: str, since: float, settled: bool = False) -> list[float]:
    """The point's values since then. settled: nothing until it has been watched for a quarter of an hour, because one
    high CPU sample, or a heap that has not been collected yet, means nothing."""
    row = conn.execute("SELECT p.id, c.value, c.ts FROM points p JOIN current c ON c.point_id=p.id "
                       "WHERE p.name=? COLLATE NOCASE AND p.present=1", (name,)).fetchone()
    if row is None or row["value"] is None or row["ts"] is None or row["ts"] < since:
        return []
    if settled and conn.execute("SELECT 1 FROM readings WHERE point_id=? AND ts BETWEEN ? AND ? LIMIT 1",
                                (row["id"], since - WINDOW_S, since + WINDOW_S / 2)).fetchone() is None:
        return []
    vals = [float(r["value"]) for r in conn.execute(
        "SELECT value FROM readings WHERE point_id=? AND ts>=? AND value IS NOT NULL", (row["id"], since))]
    return vals + [float(row["value"])]


def assess(conn: sqlite3.Connection, cfg, now: float | None = None) -> list[dict]:
    """[{level: warning|critical, what, value, limit, message}], worst first; empty when the station is fine."""
    if not cfg.is_niagara:
        return []
    lim = {**DEFAULTS, **{k: v for k, v in dict(cfg.data.get("health_limits") or {}).items() if v is not None}}
    names = cfg.health_names()
    since = (now or db.now()) - WINDOW_S
    out: list[dict] = []

    def add(level, what, value, limit, message):
        out.append({"level": level, "what": what, "value": round(value, 1), "limit": limit, "message": message})

    cpu = _values(conn, names["cpu_pct"], since, True) if "cpu_pct" in names else []
    if cpu:
        v = statistics.median(cpu)
        if v >= float(lim["cpu_pct"]):
            add("critical" if v >= float(lim["cpu_critical_pct"]) else "warning", "cpu", v, float(lim["cpu_pct"]),
                f"Station CPU is around {v:.0f}% (limit {float(lim['cpu_pct']):g}%). Look for fast poll rates or COV on the "
                "driver networks, program objects in a loop, and history or graphics load.")
    if "heap_used_mb" in names and "heap_max_mb" in names:
        used, top = _values(conn, names["heap_used_mb"], since, True), _values(conn, names["heap_max_mb"], since)
        if used and top and max(top) > 0:
            v = 100.0 * min(used) / max(top)
            if v >= float(lim["heap_pct"]):
                add("critical" if v >= float(lim["heap_critical_pct"]) else "warning", "heap", v, float(lim["heap_pct"]),
                    f"The Java heap has not dropped below {v:.0f}% used in the last half hour (limit {float(lim['heap_pct']):g}%). "
                    "The station may slow down or restart. Check point, history and alarm counts against the platform's size.")
    mem = _values(conn, names["mem_free_mb"], since) if "mem_free_mb" in names else []
    if mem and statistics.median(mem) < float(lim["mem_free_mb"]):
        v = statistics.median(mem)
        add("warning", "memory", v, float(lim["mem_free_mb"]),
            f"Only about {v:.0f} MB of physical memory is free (limit {float(lim['mem_free_mb']):g} MB).")
    return sorted(out, key=lambda x: x["level"] != "critical")

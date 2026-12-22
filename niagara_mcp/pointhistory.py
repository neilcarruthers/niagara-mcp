"""One point's stored history, whichever way it was recorded.

A point can have two records: the poller's own samples (`readings`), which start the day niagara-mcp was installed and
stop whenever the poller is off, and the station's history of it, copied from a Trend Log (`station_history`), which
often goes back much further. The analysis tools want one series. The poller's samples win; the station's records fill
the time before them and any gap in them.
"""

from __future__ import annotations

import sqlite3

GAP_S = 1800.0        # poller samples further apart than this leave a gap the station may fill (its heartbeat is 15 min)
HOLD_STEP_S = 900.0   # a value the station is known to have held is repeated this often, like the poller's heartbeat


def _station_rows(conn: sqlite3.Connection, point_id: int, start: float, end: float) -> list[tuple[float, float | None]]:
    """The linked station history over [start, end], with the last record before it, held values repeated."""
    log = conn.execute(
        "SELECT t.id, t.enabled, t.log_interval_s, t.last_sync_ts, t.sync_state, "
        "(SELECT COUNT(*) FROM station_history s WHERE s.log_id=t.id AND s.ts>=? AND s.ts<=?) AS n "
        "FROM trendlogs t WHERE t.point_id=? ORDER BY n DESC, t.present DESC, t.id LIMIT 1", (start, end, point_id)).fetchone()
    if log is None:
        return []
    before = conn.execute("SELECT ts, value FROM station_history WHERE log_id=? AND ts<? ORDER BY ts DESC LIMIT 1",
                          (log["id"], start)).fetchone()
    recs = ([before] if before else []) + conn.execute(
        "SELECT ts, value FROM station_history WHERE log_id=? AND ts>=? AND ts<=? ORDER BY ts", (log["id"], start, end)).fetchall()
    step = log["log_interval_s"]
    # Logged on change: a value holds until the next record, and after the last one for as long as the copy was known
    # to be complete. Logged on an interval: it holds until the next record is due, and a missed record is a gap.
    on_change = step == 0 and log["enabled"] != 0
    known_to = float(log["last_sync_ts"]) if log["sync_state"] == "ok" and log["last_sync_ts"] else 0.0
    out: list[tuple[float, float | None]] = []
    for i, r in enumerate(recs):
        ts, value = float(r["ts"]), None if r["value"] is None else float(r["value"])
        out.append((ts, value))
        if value is None:
            continue
        nxt = float(recs[i + 1]["ts"]) if i + 1 < len(recs) else None
        if on_change:
            until = nxt if nxt is not None else min(end, known_to)
        elif step and nxt is not None and nxt - ts <= 1.5 * step:
            until = nxt
        else:
            continue
        t = ts + HOLD_STEP_S
        if t < start:   # a change long before the window: only its last repeat before the start matters
            t += ((start - t) // HOLD_STEP_S) * HOLD_STEP_S
        while t < until:
            out.append((t, value))
            t += HOLD_STEP_S
    return out


def point_rows(conn: sqlite3.Connection, point_id: int, start: float, end: float) -> tuple[list[tuple[float, float | None]], int]:
    """(sorted (ts, value) rows, how many came from the station) covering [start, end].

    The first row may be from before `start`, so the value at the start is known. Values may be None (not readable).
    """
    start, end = float(start), float(end)
    before = conn.execute("SELECT ts, value FROM readings WHERE point_id=? AND ts<? ORDER BY ts DESC LIMIT 1",
                          (point_id, start)).fetchone()
    polled = ([(float(before["ts"]), before["value"])] if before else []) + [
        (float(r["ts"]), r["value"]) for r in conn.execute(
            "SELECT ts, value FROM readings WHERE point_id=? AND ts>=? AND ts<=? ORDER BY ts", (point_id, start, end))]
    edges = [float("-inf")] + [t for t, _ in polled] + [float("inf")]
    gaps = [(a, b) for a, b in zip(edges, edges[1:], strict=False) if min(b, end) - max(a, start) > 0
            and (a == float("-inf") or min(b, end) - a > GAP_S)]
    if not gaps:
        return polled, 0
    fill, g = [], 0
    for t, v in _station_rows(conn, point_id, start, end):
        while g < len(gaps) and gaps[g][1] <= t:
            g += 1
        if g == len(gaps):
            break
        if gaps[g][0] < t:
            fill.append((t, v))
    if not fill:
        return polled, 0
    rows = sorted(polled + fill, key=lambda r: r[0])
    # keep only the newest row from before the window
    first = next((i for i, (t, _) in enumerate(rows) if t >= start), len(rows))
    return rows[max(0, first - 1):], sum(1 for t, _ in fill if t >= start)

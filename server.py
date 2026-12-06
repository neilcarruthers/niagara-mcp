"""niagara-bacnet MCP server (stdio) for Claude Desktop.

This process never talks BACnet. It reads the SQLite database the poller keeps
live, and asks the poller for anything that needs the wire (fresh reads,
priority arrays, overrides, releases) through the commands table.

Nothing here may print to stdout: stdout is the MCP transport.
"""

from __future__ import annotations

import asyncio
import functools
import json
import re
import secrets
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

import db
import overrides
import quality
import tagger
import trendlog
from config import ConfigError, load_config

try:
    CFG = load_config()
except ConfigError as exc:  # fail with a readable message in the Claude Desktop MCP log
    print(f"niagara-mcp: {exc}", file=sys.stderr)
    raise SystemExit(2) from None

with closing(db.connect(CFG.db_path)) as _c:
    db.init(_c, CFG)

READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
LOCAL_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
EQUIPMENT_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)

mcp = MCPServer(
    "niagara-bacnet",
    instructions=(
        "Tools for one Niagara JACE reached over BACnet/IP through a local poller. "
        "Values come from a local database the poller refreshes about once a minute; pass live=true "
        "when the reading must be fresh. Temperatures are Celsius unless the point's units say otherwise. "
        "History comes from two places: the poller's own samples (from the day it first saw a point) and the "
        "station's own histories, copied from the trend logs it exports (list_histories); get_history picks "
        "between them and says which it used. "
        "Overrides are two steps: propose_override shows a preview and returns a token, and nothing is "
        "written until the user has seen that preview and agreed; only then call confirm_override. "
        "Never call confirm_override in the same turn as propose_override. Overrides do not expire: "
        "they stay until release_override is called, so remind the user of any still active "
        "(list_active_overrides). If a tool reports that the poller is not running, say so plainly; "
        "do not retry writes."
    ),
)


# ---------------------------------------------------------------- helpers
def _conn() -> sqlite3.Connection:
    return db.connect(CFG.db_path)


@functools.lru_cache(maxsize=1)
def _tz():
    """Site time zone, looked up once (None falls back to the laptop's local time)."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(CFG["site"]["tz"])
    except Exception:
        return None


def _iso(ts: float | None) -> str | None:
    return db.iso(ts, _tz())


def _point(conn: sqlite3.Connection, ref: Any) -> sqlite3.Row:
    try:
        return db.resolve_point(conn, ref)
    except db.PointNotFound as exc:
        raise ToolError(str(exc)) from None


def _stale_after() -> float:
    return max(180.0, 3.0 * float(CFG["poller"]["poll_interval_s"]))


def _value(point: sqlite3.Row, cur: sqlite3.Row | None) -> dict:
    """Current value of a point as shown to the user."""
    out: dict[str, Any] = {"point": point["name"], "object": db.short_id(point["object_type"], point["instance"])}
    if cur is None or cur["ts"] is None:
        out.update({"value": None, "note": "no value polled yet"})
        return out
    extra = db.jl(point["extra"])
    value: Any = cur["value"]
    if point["object_type"].startswith("binary") and value is not None:
        text = extra.get("active_text") if int(value) else extra.get("inactive_text")
        out["value"] = cur["value_text"] or ("active" if int(value) else "inactive")
        if text:
            out["state"] = text
    elif point["object_type"].startswith("multi") and value is not None:
        out["value"] = int(value)
        states = extra.get("state_text") or []
        if 1 <= int(value) <= len(states):
            out["state"] = states[int(value) - 1]
    else:
        out["value"] = value
    unit = tagger.unit_symbol(point["units"])
    if unit:
        out["units"] = unit
    if cur["status_flags"]:
        out["status_flags"] = cur["status_flags"]
    if cur["error"]:
        out["error"] = cur["error"]
    age = db.now() - cur["ts"]
    out["as_of"] = _iso(cur["ts"])
    out["age_s"] = round(age)
    if age > _stale_after():
        out["stale"] = True
    return out


def _poller_health(conn: sqlite3.Connection) -> dict:
    st = db.poller_state(conn)
    age = st.get("heartbeat_age_s")
    running = age is not None and age < 15 and st.get("pid") is not None
    return {
        "running": running,
        "heartbeat_age_s": age,
        "jace_online": bool(st.get("device_online")) if running else None,
        "last_error": st.get("last_error"),
        "last_poll": _iso(st.get("last_poll_ts")),
        "last_poll_ms": st.get("last_poll_ms"),
        "points_polled": st.get("points_polled"),
        "jace_address": st.get("jace_address"),
        "device_instance": st.get("device_instance"),
        "local_address": st.get("local_address"),
        "last_discovery": _iso(st.get("last_discovery_ts")),
    }


def _require_poller(conn: sqlite3.Connection) -> None:
    if not _poller_health(conn)["running"]:
        raise ToolError(
            "The poller is not running, so nothing can be read live or written. Start it on the "
            r"laptop (run_poller.bat, or the 'niagara-mcp poller' scheduled task), then try again. "
            "Stored values and history are still available."
        )


async def _command(kind: str, point_id: int | None = None, value: float | None = None,
                   priority: int | None = None, reason: str | None = None,
                   timeout: float | None = None) -> dict:
    """Hand a request to the poller and wait for its result."""
    timeout = timeout or float(CFG["writes"].get("command_timeout_s", 15))
    with closing(_conn()) as conn:
        _require_poller(conn)
        cid = db.enqueue_command(conn, kind, point_id, value, priority, reason)
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            await asyncio.sleep(0.2)
            row = db.get_command(conn, cid)
            if row["status"] == "done":
                return db.jl(row["result"])
            if row["status"] in ("failed", "expired"):
                raise ToolError(row["error"] or "The poller could not complete the request.")
            if asyncio.get_running_loop().time() > deadline:
                cancelled = conn.execute(
                    "UPDATE commands SET status='cancelled', completed_ts=?, error='timed out waiting for the poller' "
                    "WHERE id=? AND status='pending'", (db.now(), cid)).rowcount
                if cancelled:
                    raise ToolError("The poller did not pick the request up in time; it was cancelled and nothing was sent.")
                raise ToolError(
                    "The poller started the request but has not finished. Do not repeat it; check the "
                    "point with get_priority_array first."
                )


def _parse_time(text: str, default: float) -> float:
    """'-24h', '-7d', '-30m', 'now', or an ISO date/time (site time zone if none given)."""
    t = (text or "").strip().lower()
    if not t:
        return default
    if t == "now":
        return db.now()
    m = re.fullmatch(r"-\s*(\d+(?:\.\d+)?)\s*(m|min|h|hr|hour|hours|d|day|days|w|week|weeks)", t)
    if m:
        n = float(m.group(1))
        unit = m.group(2)[0]
        return db.now() - n * {"m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]
    try:
        dt = datetime.fromisoformat(text.strip())
    except ValueError:
        raise ToolError(f"Could not read the time {text!r}. Use '-24h', '-7d' or an ISO date like 2026-12-03T08:00.") from None
    if dt.tzinfo is None:
        tz = _tz()
        dt = dt.replace(tzinfo=tz) if tz else dt.astimezone()
    return dt.timestamp()


def _audit(conn, event: str, **kw) -> None:
    db.audit(conn, event, log_path=CFG.audit_log_path, **kw)


# ============================================================== read tools
@mcp.tool(annotations=READ)
def list_points(name_filter: str = "", equip: str = "", include_excluded: bool = True, limit: int = 300) -> dict:
    """List the points the JACE exports over BACnet: name, object, units, equipment and current value.

    name_filter matches any part of the name or description. equip limits the list to one
    piece of equipment (e.g. 'AHU-1').
    """
    with closing(_conn()) as conn:
        where, params = ["p.present=1"], []
        if name_filter:
            where.append("(p.name LIKE ? OR p.description LIKE ?)")
            params += [f"%{name_filter}%", f"%{name_filter}%"]
        if equip:
            key = tagger.norm_key(equip)
            ids = [r["id"] for r in conn.execute("SELECT id FROM equips") if tagger.norm_key(r["id"]) == key]
            if not ids:
                raise ToolError(f"No equipment called {equip!r}. Known: "
                                f"{', '.join(r['id'] for r in conn.execute('SELECT id FROM equips ORDER BY id')) or 'none yet'}.")
            where.append("p.equip_id = ?")
            params.append(ids[0])
        if not include_excluded:
            where.append("p.tag_status != 'excluded'")
        rows = conn.execute(
            "SELECT p.*, c.value, c.value_text, c.status_flags, c.ts, c.error FROM points p "
            f"LEFT JOIN current c ON c.point_id=p.id WHERE {' AND '.join(where)} ORDER BY p.name LIMIT ?",
            (*params, max(1, min(limit, 1000))),
        ).fetchall()
        total = conn.execute(f"SELECT COUNT(*) AS n FROM points p WHERE {' AND '.join(where)}", params).fetchone()["n"]
        points = []
        for r in rows:
            item = {"name": r["name"], "object": db.short_id(r["object_type"], r["instance"])}
            if r["description"]:
                item["description"] = r["description"]
            v = _value(r, r)
            item["value"] = v.get("value")
            if v.get("units"):
                item["units"] = v["units"]
            if v.get("status_flags"):
                item["status_flags"] = v["status_flags"]
            if r["commandable"]:
                item["commandable"] = True
            if r["equip_id"]:
                item["equip"] = r["equip_id"]
            if v.get("stale"):
                item["stale"] = True
            points.append(item)
        out: dict[str, Any] = {"count": len(points), "total_matching": total, "points": points}
        health = _poller_health(conn)
        if not health["running"]:
            out["warning"] = "The poller is not running; these are the last stored values."
        elif health["jace_online"] is False:
            out["warning"] = f"The JACE is not answering ({health['last_error']}); these are the last stored values."
        return out


@mcp.tool(annotations=READ)
async def read_point(point: str, live: bool = False) -> dict:
    """Read one point: present value, units and status flags.

    point is the BACnet object name (e.g. 'AHU1_SAT') or object id ('AI:1'). The value comes
    from the last poll; live=true forces a fresh BACnet read through the poller.
    """
    with closing(_conn()) as conn:
        p = _point(conn, point)
    if live:
        await _command("read", p["id"])
    with closing(_conn()) as conn:
        cur = conn.execute("SELECT * FROM current WHERE point_id=?", (p["id"],)).fetchone()
        out = _value(p, cur)
        if p["description"]:
            out["description"] = p["description"]
        if p["equip_id"]:
            out["equip"] = p["equip_id"]
        out["source"] = "live BACnet read" if live else "last poll"
        ov = conn.execute("SELECT * FROM active_overrides WHERE point_id=?", (p["id"],)).fetchone()
        if ov:
            out["override_active"] = {"value": overrides.display_value(p, ov["value"]), "priority": ov["priority"],
                                      "since": _iso(ov["set_ts"]), "reason": ov["reason"]}
        return out


@mcp.tool(annotations=READ)
async def read_points(points: list[str], live: bool = False) -> dict:
    """Read several points at once. Unknown names are reported without failing the rest."""
    found, errors = [], []
    with closing(_conn()) as conn:
        for ref in points[:200]:
            try:
                found.append(db.resolve_point(conn, ref))
            except db.PointNotFound as exc:
                errors.append({"point": ref, "error": str(exc)})
    if live:
        for p in found:
            try:
                await _command("read", p["id"])
            except ToolError as exc:
                errors.append({"point": p["name"], "error": str(exc)})
                break
    with closing(_conn()) as conn:
        values = [_value(p, conn.execute("SELECT * FROM current WHERE point_id=?", (p["id"],)).fetchone())
                  for p in found]
    out: dict[str, Any] = {"values": values, "source": "live BACnet read" if live else "last poll"}
    if errors:
        out["errors"] = errors
    return out


@mcp.tool(annotations=READ)
async def get_priority_array(point: str) -> dict:
    """Show all 16 BACnet priority slots of a commandable point and which one is in control.

    Read live from the JACE. Priority 8 is where this server writes overrides.
    """
    with closing(_conn()) as conn:
        p = _point(conn, point)
    if not p["commandable"]:
        raise ToolError(f"{p['name']} is not commandable, so it has no priority array.")
    snap = await _command("priority_array", p["id"])
    pa = snap.get("priority_array") or []
    slots = {str(i + 1): overrides.display_value(p, v) for i, v in enumerate(pa) if v is not None}
    return {
        "point": p["name"],
        "present_value": overrides.display_value(p, snap.get("value")),
        "units": tagger.unit_symbol(p["units"]) or None,
        "active_priority": snap.get("active_priority"),
        "active_slots": slots,
        "empty_slots": [i + 1 for i, v in enumerate(pa) if v is None],
        "relinquish_default": overrides.display_value(p, snap.get("relinquish_default")),
        "note": "No slot is active, so the point sits at its relinquish default." if not slots else None,
    }


@mcp.tool(annotations=READ)
def get_station_health() -> dict:
    """How hard the JACE is working: CPU %, Java heap used/max, free memory, plus poller state.

    Values come from the health points the station exports as BACnet AVs.
    """
    with closing(_conn()) as conn:
        out: dict[str, Any] = {}
        missing = []
        raw: dict[str, float] = {}
        for key, name in CFG.health_names().items():
            row = conn.execute(
                "SELECT p.*, c.value, c.value_text, c.status_flags, c.ts, c.error FROM points p "
                "LEFT JOIN current c ON c.point_id=p.id WHERE p.name = ? COLLATE NOCASE AND p.present=1", (name,)
            ).fetchone()
            if row is None or row["ts"] is None:
                missing.append(name)
                continue
            raw[key] = row["value"]
            item = {"value": row["value"], "point": row["name"], "age_s": round(db.now() - row["ts"])}
            if db.now() - row["ts"] > _stale_after():
                item["stale"] = True
            out[key] = item
        if "heap_used_mb" in raw and raw.get("heap_max_mb"):
            out["heap_used_pct"] = round(100.0 * raw["heap_used_mb"] / raw["heap_max_mb"], 1)
        if missing:
            out["not_available"] = missing
            out["note"] = ("These health points are not in the BACnet export table (or have not been polled yet). "
                           "Check health_points in config.yaml against the export table names.")
        out["poller"] = _poller_health(conn)
        return out


def _thin(rows: list, max_rows: int) -> tuple[list, str | None]:
    if len(rows) <= max_rows:
        return rows, None
    step = len(rows) / max_rows
    return ([rows[int(i * step)] for i in range(max_rows)],
            f"Thinned to {max_rows} evenly spaced samples; min and max above cover all of them.")


def _log_label(hist: sqlite3.Row) -> str:
    return f"{hist['name']} (TL:{hist['instance']})"


@mcp.tool(annotations=READ)
def get_history(point: str, start: str = "-24h", end: str = "now", rollup: str = "auto", max_rows: int = 300,
                source: str = "auto") -> dict:
    """History of one point between two times.

    start/end: '-24h', '-7d', 'now' or an ISO date/time. rollup: 'raw' (stored samples),
    'hourly' (min/avg/max per hour) or 'auto' (raw up to 48 h, hourly beyond).
    source: 'poller' = this laptop's own samples, stored on change (past the point's deadband) or
    every 15 minutes since the poller first saw the point. 'station' = the station's own history,
    copied from the trend log it exports, which can reach back before the poller existed.
    'auto' = the station's history when the window starts before the poller's samples do,
    otherwise the poller's. The reply says which was used.
    point may also be the name of an exported history that has no point (see list_histories).
    """
    if rollup not in ("auto", "raw", "hourly"):
        raise ToolError("rollup must be 'auto', 'raw' or 'hourly'.")
    if source not in ("auto", "poller", "station"):
        raise ToolError("source must be 'auto', 'poller' or 'station'.")
    with closing(_conn()) as conn:
        asked_hist = None
        try:
            p = db.resolve_point(conn, point)
        except db.PointNotFound as exc:
            asked_hist = trendlog.resolve_log(conn, point)
            if asked_hist is None:
                raise ToolError(f"{exc} Exported station histories are listed by list_histories.") from None
            p = (conn.execute("SELECT * FROM points WHERE id=?", (asked_hist["point_id"],)).fetchone()
                 if asked_hist["point_id"] else None)
        t1 = _parse_time(end, db.now())
        t0 = _parse_time(start, t1 - 86400)
        if t0 >= t1:
            raise ToolError("start must be before end.")
        mode = rollup if rollup != "auto" else ("raw" if (t1 - t0) <= 48 * 3600 else "hourly")
        max_rows = max(10, min(max_rows, 2000))

        # ---- which source
        hist, hist_rows = asked_hist, 0
        if hist is None and p is not None:
            best = conn.execute(
                "SELECT t.id, (SELECT COUNT(*) FROM station_history s WHERE s.log_id=t.id AND s.ts>=? AND s.ts<=?) AS n "
                "FROM trendlogs t WHERE t.point_id=? ORDER BY n DESC, t.present DESC, t.id LIMIT 1",
                (t0, t1, p["id"])).fetchone()
            if best:
                hist = conn.execute("SELECT * FROM trendlogs WHERE id=?", (best["id"],)).fetchone()
                hist_rows = best["n"]
        elif hist is not None:
            hist_rows = conn.execute("SELECT COUNT(*) AS n FROM station_history WHERE log_id=? AND ts>=? AND ts<=?",
                                     (hist["id"], t0, t1)).fetchone()["n"]
        poller_first = (conn.execute("SELECT MIN(ts) AS t FROM readings WHERE point_id=?", (p["id"],)).fetchone()["t"]
                        if p is not None else None)
        if source == "station":
            if hist is None:
                raise ToolError(f"No station history is linked to {p['name']}. list_histories shows what the JACE "
                                "exports; link_history ties one to a point.")
            use = "station"
        elif source == "poller":
            if p is None:
                raise ToolError(f"{asked_hist['name']} is a station history with no point, so there are no poller samples for it.")
            use = "poller"
        elif asked_hist is not None:
            use = "station"
        else:
            # the poller's samples win unless they start after the window does
            covers = poller_first is not None and poller_first <= t0 + 900
            use = "station" if (hist is not None and hist_rows and not covers) else "poller"

        out: dict[str, Any] = {"point": p["name"] if p is not None else None,
                               "units": (tagger.unit_symbol(p["units"]) or None) if p is not None else None,
                               "from": _iso(t0), "to": _iso(t1), "rollup": mode}
        if use == "station":
            out["source"] = f"station history {_log_label(hist)}"
            rows = conn.execute("SELECT ts, value, flags FROM station_history WHERE log_id=? AND ts>=? AND ts<=? ORDER BY ts",
                                (hist["id"], t0, t1)).fetchall()
            if poller_first is not None and poller_first <= t1:
                out["other_source"] = f"poller samples from {_iso(max(poller_first, t0))} (source='poller')"
        else:
            out["source"] = "poller samples"
            rows = None
            if hist is not None and hist_rows:
                out["other_source"] = f"station history {_log_label(hist)}, {hist_rows} records in this window (source='station')"

        if mode == "raw":
            if rows is None:
                rows = conn.execute(
                    "SELECT ts, value, status_flags AS flags FROM readings WHERE point_id=? AND ts>=? AND ts<=? ORDER BY ts",
                    (p["id"], t0, t1)).fetchall()
            values = [r["value"] for r in rows if r["value"] is not None]
            out["samples"] = len(rows)
            if values:
                out["min"], out["max"] = min(values), max(values)
                out["mean_of_samples"] = round(sum(values) / len(values), 3)
                out["first"], out["last"] = values[0], values[-1]
            rows, note = _thin(list(rows), max_rows)
            if note:
                out["note"] = note
            out["rows"] = [[_iso(r["ts"]), r["value"]] + ([r["flags"]] if r["flags"] else []) for r in rows]
        else:
            if use == "station":
                carry = conn.execute("SELECT value FROM station_history WHERE log_id=? AND ts<? AND value IS NOT NULL "
                                     "ORDER BY ts DESC LIMIT 1", (hist["id"], t0)).fetchone()
                hours = trendlog.hourly([(r["ts"], r["value"]) for r in rows], t0, min(t1, db.now()),
                                        carry["value"] if carry else None)
                hours = [dict(hour_ts=h[0], vmin=h[1], vavg=h[2], vmax=h[3]) for h in hours]
            else:
                hours = conn.execute(
                    "SELECT hour_ts, vmin, vavg, vmax FROM readings_hourly WHERE point_id=? AND hour_ts>=? AND hour_ts<=? "
                    "ORDER BY hour_ts", (p["id"], t0 - 3600, t1)).fetchall()
                out["hint"] = "Hourly rollups cover completed hours only; use rollup='raw' for the current hour."
            out["hours"] = len(hours)
            if hours:
                out["min"], out["max"] = min(r["vmin"] for r in hours), max(r["vmax"] for r in hours)
            if len(hours) > max_rows:
                hours = hours[-max_rows:]
                out["note"] = f"Showing the most recent {max_rows} hours."
            out["columns"] = ["hour_start", "min", "avg", "max"]
            out["rows"] = [[_iso(r["hour_ts"]), r["vmin"], None if r["vavg"] is None else round(r["vavg"], 3), r["vmax"]]
                           for r in hours]
        if not out["rows"]:
            if use == "station":
                span = conn.execute("SELECT MIN(ts) AS a, MAX(ts) AS b FROM station_history WHERE log_id=?",
                                    (hist["id"],)).fetchone()
                out["note"] = ("Nothing has been copied from this station history yet." if span["a"] is None else
                               f"No records in that window. This history covers {_iso(span['a'])} to {_iso(span['b'])}.")
            else:
                out["note"] = ("No history stored for this point yet." if poller_first is None
                               else f"No data in that window. History for this point starts {_iso(poller_first)}.")
        return out


def _sync_text(hist: sqlite3.Row) -> str:
    if not hist["present"]:
        return "no longer exported; the copied records are kept"
    state = hist["sync_state"]
    if state == "ok":
        return "up to date"
    if state == "catching_up":
        return "copying (more records still on the station)"
    if state == "error":
        return f"error: {hist['last_error']}"
    return "waiting for the first copy"


@mcp.tool(annotations=READ)
def list_histories(name_filter: str = "", limit: int = 200) -> dict:
    """Station histories the JACE exports as BACnet Trend Logs, and how much of each has been copied.

    A history linked to a point is read with get_history(point). One with no point is read with
    get_history(history name). name_filter matches part of the history or point name.
    """
    with closing(_conn()) as conn:
        stats = {r["log_id"]: r for r in conn.execute(
            "SELECT log_id, COUNT(*) AS n, MIN(ts) AS a, MAX(ts) AS b FROM station_history GROUP BY log_id")}
        rows = conn.execute(
            "SELECT t.*, p.name AS point_name FROM trendlogs t LEFT JOIN points p ON p.id = t.point_id "
            "ORDER BY t.present DESC, t.name COLLATE NOCASE").fetchall()
        needle = name_filter.strip().lower()
        items = []
        for r in rows:
            if needle and needle not in r["name"].lower() and needle not in (r["point_name"] or "").lower():
                continue
            st = stats.get(r["id"])
            item: dict[str, Any] = {
                "history": r["name"],
                "object": f"TL:{r['instance']}",
                "point": r["point_name"],
                "records_copied": st["n"] if st else 0,
                "from": _iso(st["a"]) if st else None,
                "to": _iso(st["b"]) if st else None,
                "records_on_station": r["record_count"],
                "sync": _sync_text(r),
            }
            if r["point_name"]:
                item["linked_by"] = {"reference": "the station names the point", "name": "matching name",
                                     "name-partial": "partly matching name (check it)", "manual": "set by hand"}.get(
                                         r["link_src"] or "", r["link_src"])
            if r["log_interval_s"] is not None:
                item["logs"] = "on change" if not r["log_interval_s"] else f"every {r['log_interval_s']:g} s"
            if r["description"]:
                item["description"] = r["description"]
            items.append(item)
        out: dict[str, Any] = {"count": len(items), "histories": items[: max(1, limit)]}
        if len(items) > limit:
            out["note"] = f"Showing {limit} of {len(items)}. Narrow it with name_filter."
        if not rows:
            out["note"] = ("The JACE exports no histories yet. In Workbench open BacnetNetwork > Local Device > "
                           "Export Table, switch to the Bacnet Niagara Log Export Manager view, Discover, add the "
                           "histories, then run refresh_points.")
        skew = conn.execute("SELECT value FROM meta WHERE key='station_clock_skew_s'").fetchone()
        try:
            skew_s = float(skew["value"]) if skew else 0.0
        except ValueError:
            skew_s = 0.0
        if abs(skew_s) > 120:
            way = "ahead of" if skew_s > 0 else "behind"
            out["clock_warning"] = (
                f"The station clock reads {abs(skew_s) / 60:.0f} min {way} this laptop, taking the station to be in "
                f"{CFG['site']['tz']}. History times follow the station clock, so check the station's time and "
                "time zone, and site.tz in config.yaml.")
        health = _poller_health(conn)
        if not health["running"]:
            out["warning"] = "The poller is not running, so nothing new is being copied from the station."
        return out


@mcp.tool(annotations=LOCAL_WRITE)
def link_history(history: str, point: str = "") -> dict:
    """Tie an exported station history to the point it records, or pass point='' to unlink it.

    Only needed when the two names differ too much for the automatic match. A link set here is
    kept through later discoveries.
    """
    with closing(_conn()) as conn:
        hist = trendlog.resolve_log(conn, history)
        if hist is None:
            raise ToolError(f"No exported history named {history!r}. list_histories shows them.")
        p = _point(conn, point) if point.strip() else None
        conn.execute("UPDATE trendlogs SET point_id=?, link_src='manual' WHERE id=?",
                     (p["id"] if p is not None else None, hist["id"]))
        _audit(conn, "link_history", obj=hist["name"], new_value=p["name"] if p is not None else None, result="ok")
        return {"history": hist["name"], "object": f"TL:{hist['instance']}",
                "point": p["name"] if p is not None else None,
                "note": "Linked." if p is not None else "Unlinked; read it with get_history using the history name."}


@mcp.tool(annotations=READ)
def poller_status() -> dict:
    """Whether the poller is running and the JACE is answering, with database counts."""
    with closing(_conn()) as conn:
        out = _poller_health(conn)
        out["points"] = conn.execute("SELECT COUNT(*) AS n FROM points WHERE present=1").fetchone()["n"]
        out["history_rows"] = conn.execute("SELECT COUNT(*) AS n FROM readings").fetchone()["n"]
        first = conn.execute("SELECT MIN(ts) AS t FROM readings").fetchone()["t"]
        out["history_since"] = _iso(first)
        out["station_histories"] = conn.execute("SELECT COUNT(*) AS n FROM trendlogs WHERE present=1").fetchone()["n"]
        out["station_history_rows"] = conn.execute("SELECT COUNT(*) AS n FROM station_history").fetchone()["n"]
        out["active_overrides"] = conn.execute("SELECT COUNT(*) AS n FROM active_overrides").fetchone()["n"]
        out["database"] = str(CFG.db_path)
        if not out["running"]:
            out["note"] = "The poller is not running. Start run_poller.bat or the scheduled task on the laptop."
        return out


@mcp.tool(annotations=LOCAL_WRITE)
async def refresh_points() -> dict:
    """Re-read the JACE export table now (after adding or renaming exported points or histories in Workbench)."""
    result = await _command("discover", timeout=120)
    out = {"discovery": {k: result.get(k) for k in ("objects", "added", "changed", "removed")},
           "tagger": result.get("tagger")}
    if result.get("histories") is not None:
        out["histories"] = result["histories"]
        if result["histories"].get("added"):
            out["note"] = "New histories start copying now; list_histories shows progress."
    return out


# ========================================================= override tools
@mcp.tool(annotations=LOCAL_WRITE)
async def propose_override(point: str, value: float | bool | str, reason: str) -> dict:
    """Step 1 of 2: check an override and preview it. Nothing is written.

    Checks the allowlist and limits, reads the current value and priority array live, and
    returns a preview with a one-time token that expires in 2 minutes. Show the preview to
    the user. Only after they agree, call confirm_override with the token.
    value is a number, or on/off for binary points. reason is recorded in the audit log.
    """
    with closing(_conn()) as conn:
        p = _point(conn, point)
        try:
            if not (reason or "").strip():
                raise overrides.OverrideRefused("A reason is required; it goes in the audit log.")
            entry = overrides.check_allowed(CFG, p)
            val = overrides.coerce_value(p, value, entry)
        except overrides.OverrideRefused as exc:
            _audit(conn, "override_refused", obj=p["name"], new_value=value, reason=reason, result=str(exc))
            raise ToolError(f"Refused: {exc}") from None
    snap = await _command("priority_array", p["id"])
    prio = CFG.write_priority
    pa = snap.get("priority_array") or []
    active = snap.get("active_priority")
    token = secrets.token_urlsafe(9)
    ttl = int(CFG["writes"]["token_ttl_s"])
    unit = tagger.unit_symbol(p["units"])
    preview: dict[str, Any] = {
        "point": p["name"],
        "object": db.short_id(p["object_type"], p["instance"]),
        "current_value": overrides.display_value(p, snap.get("value")),
        "new_value": overrides.display_value(p, val),
        "units": unit or None,
        "write_priority": prio,
        "currently_in_control": f"priority {active}" if active else "relinquish default (no priority active)",
        "slot_8_now": overrides.display_value(p, pa[prio - 1]) if len(pa) >= prio else None,
        "allowed_range": ([entry["min"], entry["max"]] if entry.get("min") is not None else None),
        "reason": reason.strip(),
    }
    warnings = []
    if active is not None and active < prio:
        warnings.append(
            f"Priority {active} is active and outranks priority {prio}. The override will be stored but "
            f"will NOT take control until priority {active} is released.")
    if len(pa) >= prio and pa[prio - 1] is not None:
        warnings.append(f"Priority {prio} already holds {overrides.display_value(p, pa[prio - 1])}; this replaces it.")
    warnings.append("Overrides do not expire. It stays until release_override is called.")
    with closing(_conn()) as conn:
        conn.execute("DELETE FROM pending_overrides WHERE expires_ts < ?", (db.now(),))
        conn.execute(
            "INSERT INTO pending_overrides(token, point_id, value, reason, created_ts, expires_ts, preview) "
            "VALUES (?,?,?,?,?,?,?)",
            (token, p["id"], val, reason.strip(), db.now(), db.now() + ttl, db.jd(preview)))
        _audit(conn, "override_proposed", obj=p["name"], old_value=snap.get("value"), new_value=val,
               priority=prio, reason=reason.strip(), result="awaiting confirmation")
    return {"status": "PREVIEW ONLY - nothing has been written", "preview": preview, "warnings": warnings,
            "token": token, "token_expires_in_s": ttl,
            "next": "Show this preview to the user. If they agree, call confirm_override with the token."}


@mcp.tool(annotations=EQUIPMENT_WRITE)
async def confirm_override(token: str) -> dict:
    """Step 2 of 2: write a previewed override to the JACE at the configured write priority (8 by default).

    Call only after the user has seen the propose_override preview and agreed. The value is
    read back; a mismatch is reported as a failure. Tokens work once and expire after 2 minutes.
    """
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM pending_overrides WHERE token=?", (token.strip(),)).fetchone()
        if row is None:
            raise ToolError("Unknown token. Call propose_override again to get a fresh preview.")
        if row["used_ts"] is not None:
            raise ToolError("That token was already used. Call propose_override again for a new one.")
        if row["expires_ts"] < db.now():
            raise ToolError("That token has expired (2 minutes). Call propose_override again.")
        p = conn.execute("SELECT * FROM points WHERE id=?", (row["point_id"],)).fetchone()
        try:
            entry = overrides.check_allowed(CFG, p)
            val = overrides.coerce_value(p, row["value"], entry)
        except overrides.OverrideRefused as exc:
            _audit(conn, "override_refused", obj=p["name"], new_value=row["value"], reason=row["reason"], result=str(exc))
            raise ToolError(f"Refused: {exc}") from None
        _require_poller(conn)
        # burn the token before anything is sent, so it can never be replayed
        if conn.execute("UPDATE pending_overrides SET used_ts=? WHERE token=? AND used_ts IS NULL",
                        (db.now(), row["token"])).rowcount != 1:
            raise ToolError("That token was already used.")
    prio = CFG.write_priority
    result = await _command("override", p["id"], val, prio, row["reason"])
    unit = tagger.unit_symbol(p["units"])
    out: dict[str, Any] = {
        "status": "WRITTEN and read back",
        "point": p["name"],
        "priority": prio,
        "previous_value": overrides.display_value(p, result.get("old_value")),
        "present_value_now": overrides.display_value(p, result.get("new_value")),
        "priority_8_slot": overrides.display_value(p, result.get("slot_value")),
        "units": unit or None,
        "in_control": bool(result.get("in_control")),
        "reason": row["reason"],
        "reminder": "This override stays until release_override is called.",
    }
    if not result.get("in_control"):
        out["status"] = "WRITTEN, but not in control"
        out["warning"] = (f"Priority {result.get('active_priority')} outranks priority {prio}, so the present value "
                          f"is still {out['present_value_now']}. The override takes effect when that priority is released.")
    return out


@mcp.tool(annotations=EQUIPMENT_WRITE)
async def release_override(point: str, reason: str = "") -> dict:
    """Release this server's override: write NULL at the write priority (8 by default), then read the point back.

    The point falls back to its next active priority, or its relinquish default.
    """
    with closing(_conn()) as conn:
        p = _point(conn, point)
        try:
            overrides.check_allowed(CFG, p)
        except overrides.OverrideRefused as exc:
            _audit(conn, "release_refused", obj=p["name"], reason=reason, result=str(exc))
            raise ToolError(f"Refused: {exc}") from None
    prio = CFG.write_priority
    result = await _command("release", p["id"], None, prio, reason.strip() or "release")
    active = result.get("active_priority")
    return {
        "status": "RELEASED and read back",
        "point": p["name"],
        "priority_released": prio,
        "previous_value": overrides.display_value(p, result.get("old_value")),
        "present_value_now": overrides.display_value(p, result.get("new_value")),
        "units": tagger.unit_symbol(p["units"]) or None,
        "now_controlled_by": f"priority {active}" if active else "relinquish default",
    }


@mcp.tool(annotations=READ)
def list_active_overrides() -> dict:
    """Overrides this server has written that have not been released yet."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT o.*, p.name, p.object_type, p.units FROM active_overrides o JOIN points p ON p.id=o.point_id "
            "ORDER BY o.set_ts").fetchall()
        items = [{"point": r["name"], "value": overrides.display_value(r, r["value"]),
                  "units": tagger.unit_symbol(r["units"]) or None, "priority": r["priority"],
                  "since": _iso(r["set_ts"]), "reason": r["reason"]} for r in rows]
        return {"count": len(items), "overrides": items,
                "note": "Tracks overrides written through this server only. Use get_priority_array to see everything on a point."}


@mcp.tool(annotations=READ)
def get_audit_log(limit: int = 30, point: str = "") -> dict:
    """Recent audit entries: overrides, releases, refusals, tag approvals and imports."""
    with closing(_conn()) as conn:
        where, params = "1=1", []
        if point:
            where, params = "object = ? COLLATE NOCASE", [point]
        rows = conn.execute(
            f"SELECT * FROM audit WHERE {where} ORDER BY id DESC LIMIT ?", (*params, max(1, min(limit, 200)))).fetchall()
        entries = []
        for r in rows:
            item = {"time": _iso(r["ts"]), "event": r["event"], "by": r["actor"]}
            for k in ("object", "old_value", "new_value", "priority", "reason", "result"):
                if r[k] is not None:
                    item[k] = r[k]
            entries.append(item)
        return {"count": len(entries), "entries": entries, "file_copy": str(CFG.audit_log_path)}


# ============================================================ tagging tools
def _markers(tags: dict) -> list[str]:
    hidden = {"point", "cur", "writable", "his"}
    return sorted(k for k, v in tags.items() if v is True and k not in hidden)


@mcp.tool(annotations=READ)
def find_points(tags: list[str] | None = None, brick_class: str = "", equip_kind: str = "", equip: str = "",
                with_values: bool = True, limit: int = 100) -> dict:
    """Find points by meaning instead of name.

    tags: Haystack markers that must all be present, e.g. ['discharge','air','temp','sensor'].
    brick_class: a Brick class, e.g. 'Zone_Air_Temperature_Sensor'. equip_kind: ahu, vav,
    boiler, hwPump... equip: one piece of equipment. Example: all discharge air temps on
    AHUs = tags ['discharge','air','temp','sensor'] with equip_kind 'ahu'.
    """
    with closing(_conn()) as conn:
        where, params = ["p.present=1", "p.tag_status IN ('auto','approved')"], []
        if brick_class:
            where.append("p.brick_class = ? COLLATE NOCASE")
            params.append(brick_class.replace(" ", "_").replace("brick:", ""))
        if equip_kind:
            where.append("e.kind = ? COLLATE NOCASE")
            params.append(equip_kind)
        if equip:
            key = tagger.norm_key(equip)
            ids = [r["id"] for r in conn.execute("SELECT id FROM equips") if tagger.norm_key(r["id"]) == key]
            where.append("p.equip_id = ?")
            params.append(ids[0] if ids else "?none?")
        rows = conn.execute(
            "SELECT p.*, e.kind AS equip_kind, c.value, c.value_text, c.status_flags, c.ts, c.error FROM points p "
            "LEFT JOIN equips e ON e.id=p.equip_id LEFT JOIN current c ON c.point_id=p.id "
            f"WHERE {' AND '.join(where)} ORDER BY p.equip_id, p.name", params).fetchall()
        wanted = {t.strip() for t in (tags or []) if t.strip()}
        out = []
        for r in rows:
            t = db.jl(r["tags"])
            have = {k for k, v in t.items() if v is True}
            if not wanted <= have:
                continue
            item: dict[str, Any] = {"point": r["name"], "equip": r["equip_id"], "tags": " ".join(_markers(t)),
                                    "brick_class": r["brick_class"]}
            if with_values:
                v = _value(r, r)
                item["value"] = v.get("value")
                if v.get("units"):
                    item["units"] = v["units"]
                if v.get("stale"):
                    item["stale"] = True
            out.append(item)
        result: dict[str, Any] = {"count": len(out), "points": out[: max(1, min(limit, 500))]}
        if not out:
            result["note"] = ("Nothing matched. Only tagged points are searched; see tag_coverage for what is "
                              "still in review, or loosen the tags.")
        return result


@mcp.tool(annotations=READ)
def get_equip(equip: str) -> dict:
    """One piece of equipment with its tags, Brick class, and every point with tags and current value."""
    with closing(_conn()) as conn:
        key = tagger.norm_key(equip)
        erow = next((r for r in conn.execute("SELECT * FROM equips") if tagger.norm_key(r["id"]) == key), None)
        if erow is None:
            known = ", ".join(r["id"] for r in conn.execute("SELECT id FROM equips ORDER BY id")) or "none yet"
            raise ToolError(f"No equipment called {equip!r}. Known equipment: {known}.")
        rows = conn.execute(
            "SELECT p.*, c.value, c.value_text, c.status_flags, c.ts, c.error FROM points p "
            "LEFT JOIN current c ON c.point_id=p.id WHERE p.present=1 AND p.equip_id=? ORDER BY p.name",
            (erow["id"],)).fetchall()
        points = []
        for r in rows:
            v = _value(r, r)
            item = {"point": r["name"], "value": v.get("value"), "tags": " ".join(_markers(db.jl(r["tags"]))),
                    "brick_class": r["brick_class"]}
            if v.get("units"):
                item["units"] = v["units"]
            if r["description"]:
                item["description"] = r["description"]
            if v.get("stale"):
                item["stale"] = True
            points.append(item)
        pending = [r["name"] for r in conn.execute(
            "SELECT name, proposed FROM points WHERE present=1 AND tag_status='review'")
            if tagger.norm_key(((db.jl(r["proposed"]).get("equip") or {}).get("id")) or "") == key]
        etags = db.jl(erow["tags"])
        out = {"equip": erow["id"], "kind": erow["kind"], "site": erow["site_id"],
               "tags": " ".join(sorted(k for k, v in etags.items() if v is True)),
               "brick_class": erow["brick_class"], "point_count": len(points), "points": points}
        if etags.get("vbisTag"):
            out["vbis"] = etags["vbisTag"]
        if pending:
            out["in_review"] = pending
        return out


@mcp.tool(annotations=READ)
def review_tags(limit: int = 30) -> dict:
    """The tag review queue: points the tagger could not resolve, with proposed tags and why.

    Also lists tagged points that fail a quality check. Resolve each with approve_tags.
    """
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT p.*, c.value FROM points p LEFT JOIN current c ON c.point_id=p.id "
            "WHERE p.present=1 AND p.tag_status='review' ORDER BY p.name").fetchall()
        queue = []
        for r in rows[: max(1, min(limit, 200))]:
            proposed = db.jl(r["proposed"])
            ntags = conn.execute("SELECT tags FROM niagara_tags WHERE point_id=?", (r["id"],)).fetchone()
            item = {"point": r["name"], "object": db.short_id(r["object_type"], r["instance"]),
                    "description": r["description"] or None, "units": tagger.unit_symbol(r["units"]) or None,
                    "commandable": bool(r["commandable"]), "current_value": r["value"],
                    "proposed_tags": _markers(proposed.get("tags") or {}),
                    "proposed_equip": (proposed.get("equip") or {}).get("id"),
                    "confidence": proposed.get("confidence"), "why_in_review": r["review_reason"]}
            if ntags:
                item["niagara_tags"] = _markers(db.jl(ntags["tags"]))
            queue.append(item)
        failing = []
        for r in conn.execute("SELECT * FROM points WHERE present=1 AND tag_status IN ('auto','approved')"):
            fails = quality.check_point(conn, r)
            if fails:
                failing.append({"point": r["name"], "tags": _markers(db.jl(r["tags"])), "equip": r["equip_id"],
                                "brick_class": r["brick_class"], "failing_checks": fails})
        return {"in_review": len(rows), "showing": len(queue), "queue": queue, "failing_checks": failing,
                "how_to_resolve": "approve_tags with action 'accept' (take the proposal), 'edit' (give tags and "
                                  "equip) or 'exclude' (give a reason). add_abbreviation teaches the tagger a "
                                  "site-specific abbreviation and re-runs it."}


@mcp.tool(annotations=LOCAL_WRITE)
def approve_tags(items: list[dict]) -> dict:
    """Resolve points in the tag review queue. Each change is audited and marked manual so re-runs keep it.

    items: [{"point": "AHU1_Misc_7", "action": "...", ...}] where action is:
      "accept"  - take the proposed tags (optionally give "equip" if none was proposed)
      "edit"    - set "tags": ["discharge","air","temp","sensor"], and "equip": "AHU-1";
                  optional "equip_kind" for new equipment and "brick_class" to pin the class
      "exclude" - mark as not a building point; needs "reason" (e.g. "spare AI on controller 3")
      "reopen"  - drop manual tags or an exclusion and run the rules again
    """
    import brick

    results, changed = [], False
    with closing(_conn()) as conn:
        for item in items or []:
            name = item.get("point")
            action = (item.get("action") or "").lower()
            try:
                p = db.resolve_point(conn, name)
            except db.PointNotFound as exc:
                results.append({"point": name, "error": str(exc)})
                continue
            proposed = db.jl(p["proposed"]) if p["proposed"] else {}
            try:
                with db.transaction(conn):
                    if action == "exclude":
                        reason = (item.get("reason") or "").strip()
                        if not reason:
                            raise ValueError("exclude needs a reason")
                        conn.execute(
                            "UPDATE points SET tag_status='excluded', exclude_reason=?, tags='{}', tag_src=?, "
                            "proposed=NULL, review_reason=NULL, equip_id=NULL, brick_class=NULL WHERE id=?",
                            (reason, db.jd({"_exclude": "manual"}), p["id"]))
                        _audit(conn, "tags_excluded", obj=p["name"], reason=reason, result="excluded")
                        results.append({"point": p["name"], "result": "excluded", "reason": reason})
                    elif action == "reopen":
                        conn.execute(
                            "UPDATE points SET tag_status='untagged', tags='{}', tag_src='{}', proposed=NULL, "
                            "review_reason=NULL, exclude_reason=NULL, equip_id=NULL, brick_class=NULL WHERE id=?",
                            (p["id"],))
                        _audit(conn, "tags_reopened", obj=p["name"], result="reopened")
                        results.append({"point": p["name"], "result": "reopened; rules will run again"})
                    elif action in ("accept", "edit"):
                        base = proposed.get("tags") or db.jl(p["tags"])
                        if action == "edit":
                            given = item.get("tags")
                            if not isinstance(given, list) or not given:
                                raise ValueError("edit needs a 'tags' list")
                            keep = {k: v for k, v in base.items() if v is not True}
                            tags = {**keep, **{str(t).strip(): True for t in given if str(t).strip()}}
                            tags["point"] = True
                        else:
                            if not base:
                                raise ValueError("nothing proposed to accept; use action 'edit' with tags")
                            tags = dict(base)
                        tags.setdefault("dis", p["name"])
                        tags.setdefault("bacnetCur", db.short_id(p["object_type"], p["instance"]).replace(":", ""))
                        tags["cur"] = True
                        equip_name = item.get("equip") or (proposed.get("equip") or {}).get("id") or p["equip_id"]
                        equip_id = None
                        if equip_name:
                            eq, rest = tagger.split_equip(tagger.tokenize(str(equip_name)))
                            if eq is None or rest:
                                eq = {"id": str(equip_name), "kind": item.get("equip_kind"), "dis": str(equip_name)}
                            if item.get("equip_kind"):
                                eq["kind"] = item["equip_kind"]
                            equip_id = tagger.ensure_equip(conn, CFG, eq, "manual")
                        src = {k: "manual" for k in tags}
                        if item.get("brick_class"):
                            src["_brick"] = "manual"
                        conn.execute(
                            "UPDATE points SET tags=?, tag_src=?, equip_id=?, tag_status='approved', tag_confidence=1.0, "
                            "proposed=NULL, review_reason=NULL, exclude_reason=NULL, brick_class=? WHERE id=?",
                            (db.jd(tags), db.jd(src), equip_id,
                             str(item["brick_class"]).replace("brick:", "") if item.get("brick_class") else None, p["id"]))
                        _audit(conn, "tags_approved", obj=p["name"], new_value=" ".join(_markers(tags)),
                               result=action, detail={"equip": equip_id, "brick_class": item.get("brick_class")})
                        results.append({"point": p["name"], "result": "approved", "tags": _markers(tags), "equip": equip_id})
                    else:
                        raise ValueError("action must be accept, edit, exclude or reopen")
                    changed = True
            except ValueError as exc:
                results.append({"point": p["name"], "error": str(exc)})
        summary: dict[str, Any] = {}
        if changed:
            tagger.run(conn, CFG)  # picks up reopened points
            try:
                summary["brick"] = {k: v for k, v in brick.derive(conn, CFG).items()
                                    if k in ("engine", "unclassified", "note")}
            except Exception as exc:
                summary["brick"] = {"error": f"{exc.__class__.__name__}: {exc}"}
            for r in results:
                if r.get("result") == "approved":
                    row = db.resolve_point(conn, r["point"])
                    r["brick_class"] = row["brick_class"]
                    fails = quality.check_point(conn, row)
                    if fails:
                        r["still_failing"] = fails
        cov = quality.coverage(conn)
        return {"results": results, **summary,
                "coverage": {"resolved_pct": cov["resolved_pct"], **cov["overall"]}}


@mcp.tool(annotations=READ)
def tag_coverage() -> dict:
    """How much of the point list is resolved: tagged and passing checks, excluded, in review, failing.

    The target is 100% resolved. Exports are marked incomplete until then.
    """
    with closing(_conn()) as conn:
        cov = quality.coverage(conn)
        cov["unresolved"] = cov["unresolved"][:60]
        return cov


@mcp.tool(annotations=LOCAL_WRITE)
def add_abbreviation(token: str, expansion: str) -> dict:
    """Teach the tagger a site-specific abbreviation, then re-run it on unresolved points.

    expansion is space-separated concept words, e.g. token 'HWSUP' -> 'hot water leaving',
    token 'DAP' -> 'discharge air pressure'. Known words include: discharge return mixed
    outside exhaust zone air, chilled hot condenser water leaving entering, temp pressure
    humidity flow co2 speed, fan damper valve pump filter, sp cmd status run enable alarm.
    """
    token, expansion = token.strip().lower(), " ".join(expansion.lower().split())
    if not re.fullmatch(r"[a-z0-9]+", token) or not expansion:
        raise ToolError("token must be letters/digits only, and expansion must not be empty.")
    with closing(_conn()) as conn:
        conn.execute(
            "INSERT INTO abbrev(token, expansion, source) VALUES (?,?, 'site') "
            "ON CONFLICT(token) DO UPDATE SET expansion=excluded.expansion", (token, expansion))
        _audit(conn, "abbreviation_added", obj=token, new_value=expansion)
        ids = [r["id"] for r in conn.execute("SELECT id FROM points WHERE present=1 AND tag_status IN ('review','untagged')")]
        summary = tagger.run(conn, CFG, point_ids=ids, force=True) if ids else {"processed": 0}
        cov = quality.coverage(conn)
        return {"added": {token: expansion}, "retagged": {k: summary.get(k) for k in ("processed", "auto", "review")},
                "coverage": {"resolved_pct": cov["resolved_pct"], **cov["overall"]}}


@mcp.tool(annotations=LOCAL_WRITE)
def retag(points: list[str] | None = None, all_unapproved: bool = False) -> dict:
    """Run the tagging rules again. Manually approved points and manual exclusions are never touched.

    points: specific points to re-run. all_unapproved=true re-runs every point that is not
    manually approved (use after changing exclusion patterns in config.yaml).
    """
    with closing(_conn()) as conn:
        ids = None
        if points:
            ids = [_point(conn, ref)["id"] for ref in points]
        elif not all_unapproved:
            raise ToolError("Give points, or set all_unapproved=true.")
        summary = tagger.run(conn, CFG, point_ids=ids, force=True)
        cov = quality.coverage(conn)
        return {"tagger": summary, "coverage": {"resolved_pct": cov["resolved_pct"], **cov["overall"]}}


@mcp.tool(annotations=LOCAL_WRITE)
def export_model(format: str = "all", validate: bool = True) -> dict:
    """Write the tagged model to data/exports: Haystack JSON, Brick .ttl, a CSV tag sheet, or all.

    format: 'haystack', 'hayson', 'brick', 'csv', 'vbis' or 'all'. The Brick export includes
    approved drawing relations (feeds, hasPart, hasLocation) and is SHACL-validated.
    Files are marked _INCOMPLETE until tag_coverage is 100%.
    """
    import model_export

    fmt = format.lower()
    if fmt not in ("haystack", "hayson", "brick", "csv", "vbis", "all"):
        raise ToolError("format must be haystack, hayson, brick, csv, vbis or all.")
    with closing(_conn()) as conn:
        out: dict[str, Any] = {}
        if fmt in ("haystack", "all"):
            out["haystack"] = model_export.export_haystack(conn, CFG)
        if fmt == "hayson":
            out["hayson"] = model_export.export_haystack(conn, CFG, hayson=True)
        if fmt in ("csv", "all"):
            out["csv"] = model_export.export_csv(conn, CFG)
        if fmt in ("vbis", "all"):
            out["vbis"] = model_export.vbis_tags(conn, CFG)
        if fmt in ("brick", "all"):
            out["brick"] = model_export.export_brick(conn, CFG, validate=validate)
        cov = quality.coverage(conn)
        out["coverage"] = {"complete": cov["complete"], "resolved_pct": cov["resolved_pct"], **cov["overall"]}
        if not cov["complete"]:
            out["warning"] = (f"{cov['total_points'] - cov['resolved']} point(s) are unresolved, so these exports "
                              "are marked _INCOMPLETE. See review_tags.")
        _audit(conn, "model_exported", obj=fmt, result="complete" if cov["complete"] else "incomplete")
        return out


@mcp.tool(annotations=LOCAL_WRITE)
def import_niagara_tags(file: str = "", export_table_file: str = "", url: str = "") -> dict:
    """Import Haystack tags that already exist in the Niagara station. They win over name-based rules.

    file: path on this laptop to a CSV exported from Workbench (a NEQL/BQL tag query), or a
    saved nHaystack JSON. export_table_file: optional CSV of the BACnet export table, so
    points join exactly on object type and instance instead of by name. url: read live from
    nHaystack instead (defaults to nhaystack.url in config.yaml). Reports matched, unmatched
    and conflicting points; conflicts go to the review queue.
    """
    import niagara_import

    with closing(_conn()) as conn:
        if file:
            report = niagara_import.import_from_file(conn, CFG, file, export_table_file or None)
        elif url or CFG["nhaystack"].get("url"):
            report = niagara_import.import_from_url(CFG, conn, url or None)
        else:
            raise ToolError("Give a file path, or a url (or set nhaystack.url in config.yaml).")
        if report.get("error"):
            raise ToolError(report["error"])
        cov = quality.coverage(conn)
        report["coverage"] = {"resolved_pct": cov["resolved_pct"], **cov["overall"]}
        return report


# ============================================================== graph tools
@mcp.tool(annotations=READ)
def drawing_extract_schema() -> dict:
    """The JSON format for load_drawing_extract. Read this before extracting from drawings."""
    import graph

    return {
        "how_to": graph.EXTRACT_GUIDE,
        "what_to_pull": {
            "points_list": "point name, I/O type, description, controller -> point entities with 'of' and 'controller'",
            "controls_schematic": "where sensors and devices sit on the equipment -> part entities, points with 'part'",
            "network_riser": "controllers, addresses, trunks -> controller entities, connectsTo relations",
            "equipment_schedule": "equipment tags, capacities, serves column -> equip entities with 'serves' and attrs",
            "flow_diagram": "duct and pipe connections -> feeds relations",
            "floor_plan": "VAV and zone locations -> zone/room/floor entities, hasLocation relations",
        },
        "schema": graph.EXTRACT_SCHEMA,
        "example": {
            "drawing_set": "Controls IFC rev 2",
            "entities": [
                {"kind": "equip", "name": "AHU-1", "type": "ahu", "sheet": "M-601", "serves": ["Zone 2-01"]},
                {"kind": "part", "name": "Supply Fan", "of": "AHU-1", "type": "supply_fan", "sheet": "C-201"},
                {"kind": "point", "name": "AHU1_SAT", "of": "AHU-1", "io_type": "AI",
                 "description": "Supply air temperature", "controller": "DDC-1", "sheet": "C-301"},
                {"kind": "controller", "name": "DDC-1", "sheet": "C-101", "attrs": {"address": "MSTP 1:4"}},
            ],
            "relations": [{"subject": "AHU-1", "predicate": "feeds", "object": "VAV-2-04", "sheet": "M-301"}],
        },
    }


@mcp.tool(annotations=LOCAL_WRITE)
def load_drawing_extract(extract: dict | None = None, file: str = "") -> dict:
    """Load equipment, points and connections read from drawings into the graph, as proposed items.

    extract: JSON in the drawing_extract_schema format, or file: a path to that JSON on this
    laptop. Drawing points link to BACnet points by name (exact matches automatically, near
    matches go to review). Nothing is used by trace until approve_graph accepts it, because
    drawings are often out of date against the as-built station.
    """
    import graph

    if file:
        path = Path(file)
        if not path.exists():
            raise ToolError(f"File not found: {file}")
        try:
            extract = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise ToolError(f"{file} is not valid JSON: {exc}") from None
    if not extract:
        raise ToolError("Give an extract (JSON object) or a file path.")
    with closing(_conn()) as conn:
        try:
            return graph.load_extract(conn, CFG, extract)
        except graph.GraphError as exc:
            raise ToolError(str(exc)) from None


@mcp.tool(annotations=READ)
def crosscheck_drawing_pdf(pdf_path: str, extract: dict) -> dict:
    """Check an extract against the PDF's own text layer (vector PDFs only).

    pdf_path is a path on this laptop. Reports names Claude read that the text layer does
    not contain (possible misreads) and equipment tags in the text that the extract skipped.
    Scanned sheets have no text layer and are reported as such.
    """
    import graph

    result = graph.crosscheck_pdf(pdf_path, extract or {})
    if result.get("error"):
        raise ToolError(result["error"])
    return result


@mcp.tool(annotations=READ)
def review_graph(kind: str = "", sheet: str = "", limit: int = 100) -> dict:
    """Proposed drawing entities and relations awaiting approval, plus drawing points with no BACnet match."""
    import graph

    with closing(_conn()) as conn:
        return graph.review(conn, kind or None, sheet or None, max(1, min(limit, 500)))


@mcp.tool(annotations=LOCAL_WRITE)
def approve_graph(approve_all: bool = False, sheet: str = "", entity_ids: list[str] | None = None,
                  relation_ids: list[int] | None = None, reject_entity_ids: list[str] | None = None,
                  reject_relation_ids: list[int] | None = None, link_points: list[dict] | None = None) -> dict:
    """Accept, reject or correct proposed graph items from drawings.

    approve_all=true accepts everything proposed (optionally only one sheet). Or give
    entity_ids / relation_ids to accept line by line, reject_* to throw items out, and
    link_points [{"entity": "point:AHU-1-SAT", "point": "AHU1_SAT"}] to tie a drawing point
    to the right BACnet point. Unmatched drawing points stay in review until linked or rejected.
    """
    import graph

    with closing(_conn()) as conn:
        return graph.approve(
            conn, approve_all=approve_all, sheet=sheet or None, entity_ids=entity_ids, relation_ids=relation_ids,
            reject_entity_ids=reject_entity_ids, reject_relation_ids=reject_relation_ids, link_points=link_points)


@mcp.tool(annotations=READ)
def trace(start: str, direction: str = "downstream", include_proposed: bool = False) -> dict:
    """Follow what feeds what, with live values along the way.

    downstream: everything served by start (e.g. what is affected if Boiler-1 trips).
    upstream: what feeds start (e.g. what feeds VAV-2-04). Uses approved relations only
    unless include_proposed=true.
    """
    import graph

    with closing(_conn()) as conn:
        try:
            return graph.trace(conn, start, direction, "feeds", include_proposed)
        except graph.GraphError as exc:
            raise ToolError(str(exc)) from None


@mcp.tool(annotations=READ)
def get_equip_graph(equip: str) -> dict:
    """One piece of equipment with its parts, points, live values, what feeds it and what it serves."""
    import graph

    with closing(_conn()) as conn:
        try:
            return graph.equip_graph(conn, equip)
        except graph.GraphError as exc:
            raise ToolError(str(exc)) from None


if __name__ == "__main__":
    mcp.run()

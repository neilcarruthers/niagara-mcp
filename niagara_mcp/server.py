"""niagara-bacnet MCP server (stdio) for Claude Desktop.

This process never talks BACnet. It reads the SQLite database the poller keeps
live, and asks the poller for anything that needs the wire (fresh reads,
priority arrays, overrides, releases) through the commands table.

Nothing here may print to stdout: stdout is the MCP transport.
"""

from __future__ import annotations

import asyncio
import contextvars
import functools
import inspect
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

from . import db
from . import fieldtools
from . import fox
from . import health
from . import overrides
from . import quality
from . import rootcause
from . import schedules as sched
from . import tagger
from . import trendlog
from . import vendors
from .config import Config, ConfigError, load_stations
from .vendor_names import vendor_label

try:
    STATIONS: dict[str, Config] = load_stations()
except ConfigError as exc:  # fail with a readable message in the Claude Desktop MCP log
    print(f"niagara-mcp: {exc}", file=sys.stderr)
    raise SystemExit(2) from None

DEFAULT_STATION = next(iter(STATIONS))
MULTI = len(STATIONS) > 1
_STATION: contextvars.ContextVar[str] = contextvars.ContextVar("station", default=DEFAULT_STATION)


class _CurrentConfig:
    """CFG: the settings of the station the current tool call is about."""

    def _cfg(self) -> Config:
        return STATIONS[_STATION.get()]

    def __getitem__(self, key: str) -> Any:
        return self._cfg()[key]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._cfg(), name)


CFG: Any = _CurrentConfig()

for _cfg in STATIONS.values():
    with closing(db.connect(_cfg.db_path)) as _c:
        db.init(_c, _cfg)

READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
LOCAL_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
EQUIPMENT_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)

_STATION_NOTE = (
    f"This server covers {len(STATIONS)} stations: {', '.join(STATIONS)} (list_stations describes them). Every tool "
    f"takes an optional station argument; without it the tool uses {DEFAULT_STATION!r}. Name the station whenever "
    "the user's building or site is not the default, and never mix values from different stations. "
    if MULTI else ""
)

mcp = MCPServer(
    "niagara-bacnet",
    instructions=(
        _STATION_NOTE
        + "Tools for Niagara JACEs and other BACnet/IP controllers, reached through a local poller. "
        "Values come from a local database the poller refreshes about once a minute; pass live=true "
        "when the reading must be fresh. Temperatures are Celsius unless the point's units say otherwise. "
        "History comes from two places: the poller's own samples (from the day it first saw a point) and the "
        "station's own histories, copied from the trend logs it exports (list_histories); get_history picks "
        "between them and says which it used. "
        "Overrides are two steps: propose_override shows a preview and returns a token, and nothing is "
        "written until the user has seen that preview and agreed; only then call confirm_override. "
        "Never call confirm_override in the same turn as propose_override. An override stays until "
        "release_override is called, unless it was given a time limit (release_after_min), in which case the poller "
        "releases it; suggest a limit for tests, and remind the user of any still active (list_active_overrides). If a tool reports that the poller is not running, say so plainly; "
        "do not retry writes. Schedule changes follow the same two steps (propose_schedule_change, then "
        "confirm_schedule_change after the user agrees), and so do active commissioning tests."
    ),
)


def _label(result: Any) -> Any:
    """With several stations, every answer names the station and site it came from."""
    if MULTI and isinstance(result, dict) and "station" not in result and "stations" not in result:
        cfg = STATIONS[_STATION.get()]
        return {"station": cfg.station, "site": cfg["site"]["name"], **result}
    return result


def _tool(annotations):
    """mcp.tool(), plus an optional `station` argument on every tool.

    The station picks which station's database, config and poller the call uses.
    """

    def deco(fn):
        sig = inspect.signature(fn, eval_str=True)
        station_param = inspect.Parameter("station", inspect.Parameter.KEYWORD_ONLY, default=None,
                                          annotation=str | None)
        params = list(sig.parameters.values())
        new_sig = sig.replace(parameters=params + [station_param])

        # anything that previews or makes a write must say which station, once there are several
        needs_station = annotations is EQUIPMENT_WRITE or fn.__name__.startswith("propose_") \
            or fn.__name__ == "cx_propose_test"

        def enter(station):
            if MULTI and needs_station and not (station or "").strip():
                raise ToolError(f"This server covers several stations ({', '.join(STATIONS)}). Say which one with "
                                "the station argument; writes never fall back to a default station.")
            name = (station or "").strip() or DEFAULT_STATION
            if name not in STATIONS:
                match = [s for s in STATIONS if s.lower() == name.lower()]
                if not match:
                    raise ToolError(f"No station named {station!r}. Stations: {', '.join(STATIONS)}.")
                name = match[0]
            return _STATION.set(name)

        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def wrapper(*args, station: str | None = None, **kwargs):
                token = enter(station)
                try:
                    return _label(await fn(*args, **kwargs))
                finally:
                    _STATION.reset(token)
        else:
            @functools.wraps(fn)
            def wrapper(*args, station: str | None = None, **kwargs):
                token = enter(station)
                try:
                    return _label(fn(*args, **kwargs))
                finally:
                    _STATION.reset(token)

        wrapper.__signature__ = new_sig
        if MULTI and wrapper.__doc__:
            wrapper.__doc__ = wrapper.__doc__.rstrip() + (
                f"\n\n    station: which station ({', '.join(STATIONS)}); default {DEFAULT_STATION!r}.\n")
        return mcp.tool(annotations=annotations)(wrapper)

    return deco


# ---------------------------------------------------------------- helpers
def _conn() -> sqlite3.Connection:
    return db.connect(CFG.db_path)


@functools.lru_cache(maxsize=16)
def _zone(name: str):
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception:
        return None


def _tz():
    """The current station's time zone (None falls back to the laptop's local time)."""
    return _zone(CFG["site"]["tz"])


def _iso(ts: float | None) -> str | None:
    return db.iso(ts, _tz())


def _point(conn: sqlite3.Connection, ref: Any) -> sqlite3.Row:
    try:
        return db.resolve_point(conn, ref)
    except db.PointNotFound as exc:
        hint = db.export_warning(conn)
        raise ToolError(f"{exc} {hint}" if hint else str(exc)) from None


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


def _niagara_version(info: dict) -> dict | None:
    """'4.14.0.162' from the device's software/firmware strings, with what it means for support."""
    for key in ("firmware", "software"):
        m = re.search(r"\b([345])\.(\d{1,2})(?:\.(\d{1,3}))?(?:\.(\d{1,5}))?\b", str(info.get(key) or ""))
        if m:
            major, minor = int(m.group(1)), int(m.group(2))
            break
    else:
        return None
    out: dict[str, Any] = {"version": m.group(0), "major": major, "minor": minor}
    if major >= 5:
        out["note"] = ("Niagara 5. This tool talks plain BACnet, so it should work, but it has not been tested "
                       "against an N5 station yet. Report anything odd.")
    elif major == 4 and minor >= 15:
        out["note"] = "Niagara 4.15, the last Niagara 4 release (Tridium's long-term support release)."
    elif major == 4:
        out["note"] = (f"Niagara 4.{minor}. 4.15 is the last Niagara 4 release and Tridium's long-term support "
                       "release; plan the upgrade path to 4.15 or Niagara 5 with the station's SMA status.")
    else:
        out["note"] = "An older Niagara release (AX or earlier); BACnet reads should still work."
    return out


def _device_info(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
    if row is None:
        return None
    info = db.jl(row["value"])
    out = {k: info.get(k) for k in ("name", "vendor", "model", "software", "firmware", "bacnet_protocol_revision",
                                    "device_instance") if info.get(k) is not None}
    out["read_at"] = _iso(info.get("read_ts"))
    vendor = str(info.get("vendor") or "").lower()
    if CFG.is_niagara or "tridium" in vendor or "niagara" in vendor:
        nv = _niagara_version(info)
        if nv:
            out["niagara"] = nv
    return out


def _require_poller(conn: sqlite3.Connection) -> None:
    if not _poller_health(conn)["running"]:
        raise ToolError(
            "The poller is not running, so nothing can be read live or written. Start it on the "
            r"laptop (run_poller.bat, or the 'niagara-mcp poller' scheduled task), then try again. "
            "Stored values and history are still available."
        )


async def _command(kind: str, point_id: int | None = None, value: float | None = None,
                   priority: int | None = None, reason: str | None = None,
                   timeout: float | None = None, payload: dict | None = None, pending_msg: str | None = None) -> dict:
    """Hand a request to the poller and wait for its result."""
    timeout = timeout or float(CFG["writes"].get("command_timeout_s", 15))
    with closing(_conn()) as conn:
        _require_poller(conn)
        cid = db.enqueue_command(conn, kind, point_id, value, priority, reason, payload)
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
                raise ToolError(pending_msg or (
                    "The poller started the request but has not finished. Do not repeat it; check the "
                    "point with get_priority_array first."
                ))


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
@_tool(READ)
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
            if v.get("state"):  # multistate and binary: the station's state text
                item["state"] = v["state"]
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
        hint = db.export_warning(conn)
        if hint and not total:
            out["export_warning"] = hint
        health = _poller_health(conn)
        if not health["running"]:
            out["warning"] = "The poller is not running; these are the last stored values."
        elif health["jace_online"] is False:
            out["warning"] = f"The JACE is not answering ({health['last_error']}); these are the last stored values."
        return out


@_tool(READ)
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


@_tool(READ)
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


@_tool(READ)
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


@_tool(READ)
def get_station_health() -> dict:
    """How hard the JACE is working: CPU %, Java heap used/max, free memory, plus poller state.

    Values come from the health points the station exports as BACnet AVs. For a plain BACnet
    controller (kind: bacnet) only the poller and communication state are reported.
    """
    with closing(_conn()) as conn:
        out: dict[str, Any] = {"station": CFG.station, "kind": CFG.kind}
        device = _device_info(conn)
        if device:
            out["device"] = device
        if not CFG.is_niagara:
            out["note"] = ("This station is a plain BACnet controller, not a JACE, so it has no CPU or heap points. "
                           "Communication state is below.")
            out["poller"] = _poller_health(conn)
            return out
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
        warnings = health.assess(conn, CFG)
        if warnings:
            out["warnings"] = [{k: w[k] for k in ("level", "what", "message")} for w in warnings]
        if db.export_warning(conn):
            out["export_warning"] = db.export_warning(conn)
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


@_tool(READ)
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


@_tool(READ)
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


@_tool(LOCAL_WRITE)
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


@_tool(READ)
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
        if db.export_warning(conn):
            out["export_warning"] = db.export_warning(conn)
        if not out["running"]:
            out["note"] = "The poller is not running. Start run_poller.bat or the scheduled task on the laptop."
        return out


@_tool(LOCAL_WRITE)
async def refresh_points() -> dict:
    """Re-read the JACE export table now (after adding or renaming exported points or histories in Workbench)."""
    result = await _command("discover", timeout=120)
    out = {"discovery": {k: result.get(k) for k in ("objects", "added", "changed", "removed")},
           "tagger": result.get("tagger")}
    if result.get("warning"):
        out["export_warning"] = result["warning"]
    if result.get("histories") is not None:
        out["histories"] = result["histories"]
        if result["histories"].get("added"):
            out["note"] = "New histories start copying now; list_histories shows progress."
    return out


# ========================================================= override tools
@_tool(LOCAL_WRITE)
async def propose_override(point: str, value: float | bool | str, reason: str,
                           release_after_min: float | None = None) -> dict:
    """Step 1 of 2: check an override and preview it. Nothing is written.

    Checks the allowlist and limits, reads the current value and priority array live, and
    returns a preview with a one-time token that expires in 2 minutes. Show the preview to
    the user. Only after they agree, call confirm_override with the token.
    value is a number, or on/off for binary points. reason is recorded in the audit log.
    release_after_min: the poller releases the override by itself after this many minutes (1 to 10080).
    0 = it stays until released. Left out, the site's default applies (writes.release_after_min in config.yaml).
    """
    limit = CFG["writes"].get("release_after_min") if release_after_min is None else release_after_min
    if limit and not 1 <= float(limit) <= 10080:
        raise ToolError("release_after_min must be 1 to 10080 minutes (a week), or 0 for no limit.")
    release_s = float(limit) * 60.0 if limit else None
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
    if overrides.state_name(p, val):  # multistate: show the state's name beside its number
        preview["new_state"] = overrides.state_name(p, val)
        preview["current_state"] = overrides.state_name(p, snap.get("value"))
    warnings = []
    if active is not None and active < prio:
        warnings.append(
            f"Priority {active} is active and outranks priority {prio}. The override will be stored but "
            f"will NOT take control until priority {active} is released.")
    if len(pa) >= prio and pa[prio - 1] is not None:
        warnings.append(f"Priority {prio} already holds {overrides.display_value(p, pa[prio - 1])}; this replaces it.")
    if release_s:
        preview["released_after"] = _duration(release_s)
        warnings.append(f"The poller releases this override {_duration(release_s)} after it is written. The poller has to be "
                        "running then; if it is not, the release happens when it is started again.")
    else:
        warnings.append("Overrides do not expire. It stays until release_override is called.")
    with closing(_conn()) as conn:
        _info, act = _vendor_ctx(conn)
    for prof, line, _ in act:
        q = prof.line_quirks(line)
        use = (q.get("priorities") or {}).get(prio)
        if use:
            warnings.append(f"{prof.name} uses priority {prio} for: {use}. A vendor tool or operator action at that "
                            "priority can clear this override, and this override can clear theirs.")
        if q.get("write_note"):  # a vendor caveat that applies to a write at any priority
            warnings.append(f"{prof.name}: {q['write_note']}"
                            + (f" [{q['write_note_status']}]" if q.get("write_note_status") else ""))
        if q.get("write_refresh_s") and not q.get("write_note"):
            warnings.append(f"{prof.name}: values written over BACnet are expected to be rewritten at least every "
                            f"{int(q['write_refresh_s']) // 60} min, or the controller goes back to its local value. "
                            "A one-time override may not hold; check it with get_priority_array later.")
    with closing(_conn()) as conn:
        conn.execute("DELETE FROM pending_overrides WHERE expires_ts < ?", (db.now(),))
        conn.execute(
            "INSERT INTO pending_overrides(token, point_id, value, reason, created_ts, expires_ts, preview, release_after_s) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (token, p["id"], val, reason.strip(), db.now(), db.now() + ttl, db.jd(preview), release_s))
        _audit(conn, "override_proposed", obj=p["name"], old_value=snap.get("value"), new_value=val,
               priority=prio, reason=reason.strip(), result="awaiting confirmation")
    return {"status": "PREVIEW ONLY - nothing has been written", "preview": preview, "warnings": warnings,
            "token": token, "token_expires_in_s": ttl,
            "next": "Show this preview to the user. If they agree, call confirm_override with the token."}


@_tool(EQUIPMENT_WRITE)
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
        _refuse_if_under_test(p)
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
    result = await _command("override", p["id"], val, prio, row["reason"],
                            payload={"release_after_s": row["release_after_s"]} if row["release_after_s"] else None)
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
        "reminder": (f"The poller releases this override in {_duration(row['release_after_s'])}." if row["release_after_s"]
                     else "This override stays until release_override is called."),
    }
    if overrides.state_name(p, result.get("new_value")):
        out["state_now"] = overrides.state_name(p, result.get("new_value"))
    if not result.get("in_control"):
        out["status"] = "WRITTEN, but not in control"
        out["warning"] = (f"Priority {result.get('active_priority')} outranks priority {prio}, so the present value "
                          f"is still {out['present_value_now']}. The override takes effect when that priority is released.")
    return out


@_tool(EQUIPMENT_WRITE)
async def release_override(point: str, reason: str = "") -> dict:
    """Release this server's override: write NULL at the write priority (8 by default), then read the point back.

    The point falls back to its next active priority, or its relinquish default.
    """
    with closing(_conn()) as conn:
        p = _point(conn, point)
        _refuse_if_under_test(p)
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


@_tool(READ)
def list_active_overrides() -> dict:
    """Overrides this server has written that have not been released yet."""
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT o.*, p.name, p.object_type, p.units FROM active_overrides o JOIN points p ON p.id=o.point_id "
            "ORDER BY o.set_ts").fetchall()
        items = [{"point": r["name"], "value": overrides.display_value(r, r["value"]),
                  "units": tagger.unit_symbol(r["units"]) or None, "priority": r["priority"],
                  "since": _iso(r["set_ts"]), "reason": r["reason"],
                  "released_automatically_at": _iso(r["release_ts"])} for r in rows]
        for item, r in zip(items, rows, strict=True):
            if r["release_ts"] and db.now() - r["release_ts"] > 60:
                item["overdue"] = ("Its time limit has passed but it has not been released. The poller tries again every five "
                                   "minutes while it runs; the audit log says why it failed.")
        return {"count": len(items), "overrides": items,
                "note": "Tracks overrides written through this server only. Use get_priority_array to see everything on a point."}


@_tool(READ)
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


@_tool(READ)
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


@_tool(READ)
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


@_tool(READ)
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


@_tool(LOCAL_WRITE)
def approve_tags(items: list[dict]) -> dict:
    """Resolve points in the tag review queue. Each change is audited and marked manual so re-runs keep it.

    items: [{"point": "AHU1_Misc_7", "action": "...", ...}] where action is:
      "accept"  - take the proposed tags (optionally give "equip" if none was proposed)
      "edit"    - set "tags": ["discharge","air","temp","sensor"], and "equip": "AHU-1";
                  optional "equip_kind" for new equipment and "brick_class" to pin the class
      "exclude" - mark as not a building point; needs "reason" (e.g. "spare AI on controller 3")
      "reopen"  - drop manual tags or an exclusion and run the rules again
    """
    from . import brick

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


@_tool(READ)
def tag_coverage() -> dict:
    """How much of the point list is resolved: tagged and passing checks, excluded, in review, failing.

    The target is 100% resolved. Exports are marked incomplete until then.
    """
    with closing(_conn()) as conn:
        cov = quality.coverage(conn)
        cov["unresolved"] = cov["unresolved"][:60]
        return cov


@_tool(LOCAL_WRITE)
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


@_tool(LOCAL_WRITE)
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


@_tool(LOCAL_WRITE)
def export_model(format: str = "all", validate: bool = True) -> dict:
    """Write the tagged model to data/exports: Haystack JSON, Brick .ttl, ASHRAE 223P .ttl, a CSV tag sheet, or all.

    format: 'haystack', 'hayson', 'brick', 's223', 'csv', 'vbis' or 'all'. The Brick export includes
    approved drawing relations (feeds, hasPart, hasLocation) and is SHACL-validated. The 223P export
    models equipment, connection points, sensors and properties with BACnet references; its
    validation takes minutes, so it is run from the command line (the result says how).
    Files are marked _INCOMPLETE until tag_coverage is 100%.
    """
    from . import model_export

    fmt = format.lower()
    if fmt in ("223", "223p", "ashrae223", "s223p"):
        fmt = "s223"
    if fmt not in ("haystack", "hayson", "brick", "s223", "csv", "vbis", "all"):
        raise ToolError("format must be haystack, hayson, brick, s223, csv, vbis or all.")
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
        if fmt in ("s223", "all"):
            out["s223"] = model_export.export_s223(conn, STATIONS[CFG.station])
        cov = quality.coverage(conn)
        out["coverage"] = {"complete": cov["complete"], "resolved_pct": cov["resolved_pct"], **cov["overall"]}
        if not cov["complete"]:
            out["warning"] = (f"{cov['total_points'] - cov['resolved']} point(s) are unresolved, so these exports "
                              "are marked _INCOMPLETE. See review_tags.")
        _audit(conn, "model_exported", obj=fmt, result="complete" if cov["complete"] else "incomplete")
        return out


@_tool(LOCAL_WRITE)
def import_niagara_tags(file: str = "", export_table_file: str = "", url: str = "") -> dict:
    """Import Haystack tags that already exist in the Niagara station. They win over name-based rules.

    file: path on this laptop to a CSV exported from Workbench (a NEQL/BQL tag query), or a
    saved nHaystack JSON. export_table_file: optional CSV of the BACnet export table, so
    points join exactly on object type and instance instead of by name. url: read live from
    nHaystack instead (defaults to nhaystack.url in config.yaml). Reports matched, unmatched
    and conflicting points; conflicts go to the review queue.
    """
    from . import niagara_import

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
@_tool(READ)
def drawing_extract_schema() -> dict:
    """The JSON format for load_drawing_extract. Read this before extracting from drawings."""
    from . import graph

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


@_tool(LOCAL_WRITE)
def load_drawing_extract(extract: dict | None = None, file: str = "") -> dict:
    """Load equipment, points and connections read from drawings into the graph, as proposed items.

    extract: JSON in the drawing_extract_schema format, or file: a path to that JSON on this
    laptop. Drawing points link to BACnet points by name (exact matches automatically, near
    matches go to review). Nothing is used by trace until approve_graph accepts it, because
    drawings are often out of date against the as-built station.
    """
    from . import graph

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


@_tool(READ)
def crosscheck_drawing_pdf(pdf_path: str, extract: dict) -> dict:
    """Check an extract against the PDF's own text layer (vector PDFs only).

    pdf_path is a path on this laptop. Reports names Claude read that the text layer does
    not contain (possible misreads) and equipment tags in the text that the extract skipped.
    Scanned sheets have no text layer and are reported as such.
    """
    from . import graph

    result = graph.crosscheck_pdf(pdf_path, extract or {})
    if result.get("error"):
        raise ToolError(result["error"])
    return result


@_tool(READ)
def review_graph(kind: str = "", sheet: str = "", limit: int = 100) -> dict:
    """Proposed drawing entities and relations awaiting approval, plus drawing points with no BACnet match."""
    from . import graph

    with closing(_conn()) as conn:
        return graph.review(conn, kind or None, sheet or None, max(1, min(limit, 500)))


@_tool(LOCAL_WRITE)
def approve_graph(approve_all: bool = False, sheet: str = "", entity_ids: list[str] | None = None,
                  relation_ids: list[int] | None = None, reject_entity_ids: list[str] | None = None,
                  reject_relation_ids: list[int] | None = None, link_points: list[dict] | None = None) -> dict:
    """Accept, reject or correct proposed graph items from drawings.

    approve_all=true accepts everything proposed (optionally only one sheet). Or give
    entity_ids / relation_ids to accept line by line, reject_* to throw items out, and
    link_points [{"entity": "point:AHU-1-SAT", "point": "AHU1_SAT"}] to tie a drawing point
    to the right BACnet point. Unmatched drawing points stay in review until linked or rejected.
    """
    from . import graph

    with closing(_conn()) as conn:
        return graph.approve(
            conn, approve_all=approve_all, sheet=sheet or None, entity_ids=entity_ids, relation_ids=relation_ids,
            reject_entity_ids=reject_entity_ids, reject_relation_ids=reject_relation_ids, link_points=link_points)


@_tool(READ)
def trace(start: str, direction: str = "downstream", include_proposed: bool = False) -> dict:
    """Follow what feeds what, with live values along the way.

    downstream: everything served by start (e.g. what is affected if Boiler-1 trips).
    upstream: what feeds start (e.g. what feeds VAV-2-04). Uses approved relations only
    unless include_proposed=true.
    """
    from . import graph

    with closing(_conn()) as conn:
        try:
            return graph.trace(conn, start, direction, "feeds", include_proposed)
        except graph.GraphError as exc:
            raise ToolError(str(exc)) from None


@_tool(READ)
def get_equip_graph(equip: str) -> dict:
    """One piece of equipment with its parts, points, live values, what feeds it and what it serves."""
    from . import graph

    with closing(_conn()) as conn:
        try:
            return graph.equip_graph(conn, equip)
        except graph.GraphError as exc:
            raise ToolError(str(exc)) from None



# ============================================================== stations
@mcp.tool(annotations=READ)
def list_stations() -> dict:
    """Every station this server covers: kind (JACE or plain BACnet controller), address, poller and data state."""
    out = []
    for name, cfg in STATIONS.items():
        token = _STATION.set(name)
        try:
            with closing(_conn()) as conn:
                health = _poller_health(conn)
                device = _device_info(conn) or {}
                counts = conn.execute(
                    "SELECT (SELECT COUNT(*) FROM points WHERE present=1) AS points, "
                    "(SELECT COUNT(*) FROM alarms WHERE end_ts IS NULL) AS active_alarms, "
                    "(SELECT COUNT(*) FROM active_overrides) AS active_overrides, "
                    "(SELECT COUNT(*) FROM schedules WHERE present=1) AS schedules").fetchone()
            out.append({
                "station": name, "default": name == DEFAULT_STATION, "kind": cfg.kind,
                "site": cfg["site"]["name"], "time_zone": cfg["site"]["tz"],
                "address": cfg["bacnet"]["jace_address"], "device_instance": health.get("device_instance"),
                "software": (device.get("niagara") or {}).get("version") or device.get("software"),
                "poller_running": health["running"], "online": health["jace_online"],
                "last_poll": health["last_poll"], **dict(counts),
            })
        finally:
            _STATION.reset(token)
    note = None
    if any(not s["poller_running"] for s in out):
        note = ("A station whose poller is not running still answers from stored data, but nothing can be read live "
                "or written there. Each station has its own poller (run_poller.bat <station>).")
    return {"count": len(out), "stations": out, "note": note}


# ================================================================ alarms
def _duration(seconds: float | None) -> str | None:
    if seconds is None:
        return None
    s = int(seconds)
    if s < 120:
        return f"{s} s"
    if s < 7200:
        return f"{s // 60} min"
    if s < 172800:
        return f"{s / 3600:.1f} h"
    return f"{s / 86400:.1f} days"


@_tool(READ)
def list_alarms(active_only: bool = True, since: str = "-24h", point: str = "", equip: str = "",
                limit: int = 200) -> dict:
    """Points in alarm or in fault, from each point's BACnet status flags as the poller sees them.

    active_only=true (default): what is in alarm right now, longest first.
    active_only=false: every alarm that began or was still active since `since` ('-24h', '-7d',
    or an ISO date), with when it started, when it cleared and how long it lasted.
    Filter by point name or equip id. 'fault' means the controller reports the point unreliable
    (failed sensor, out of range); 'in-alarm' means its alarm condition (limit, off-normal) is active.
    With active_only and no filter, `groups` puts the alarms together by likely cause (a lost controller, a pump that
    does not run); start from those. "Likely" is reasoning, not proof.
    """
    if not CFG["alarms"].get("enabled", True):
        raise ToolError("Alarm tracking is turned off for this station (alarms.enabled in config.yaml).")
    start = _parse_time(since, db.now() - 86400)
    sql = ("SELECT a.*, p.name, p.equip_id, p.units, p.object_type, p.instance, c.value AS cur_value "
           "FROM alarms a JOIN points p ON p.id=a.point_id LEFT JOIN current c ON c.point_id=p.id WHERE 1=1")
    args: list[Any] = []
    if active_only:
        sql += " AND a.end_ts IS NULL"
    else:
        sql += " AND (a.end_ts IS NULL OR a.end_ts >= ?)"
        args.append(start)
    with closing(_conn()) as conn:
        if point:
            p = _point(conn, point)
            sql += " AND a.point_id=?"
            args.append(p["id"])
        if equip:
            sql += " AND p.equip_id = ? COLLATE NOCASE"
            args.append(equip)
        sql += " ORDER BY (a.end_ts IS NOT NULL), a.start_ts LIMIT ?"
        args.append(max(1, min(int(limit), 1000)))
        rows = rootcause.merge([dict(r) for r in conn.execute(sql, args)])
        poller = _poller_health(conn)
        groups = rootcause.group(conn, rootcause.active_rows(conn)) if active_only and not point and not equip else []
    now = db.now()
    items = []
    for r in rows:
        active = r["end_ts"] is None
        unit = tagger.unit_symbol(r["units"])
        items.append({
            "point": r["name"], "object": db.short_id(r["object_type"], r["instance"]), "equip": r["equip_id"],
            "kind": r["kind"], "event_state": r["event_state"], "active": active,
            "started": _iso(r["start_ts"]), "cleared": _iso(r["end_ts"]),
            "duration": _duration((now if active else r["end_ts"]) - r["start_ts"]),
            "value_at_start": r["start_value"], "value_now" if active else "value_at_clear":
                r["cur_value"] if active else r["end_value"],
            "units": unit or None,
        })
        if r["flaps"]:
            items[-1]["flaps"] = r["flaps"]
            items[-1]["flap_note"] = (f"Cleared and came back {r['flaps']} time(s) within "
                                      f"{int(CFG['alarms'].get('flap_window_s', 120))} s; counted as one alarm.")
    out: dict[str, Any] = {"active_only": active_only, "count": len(items)}
    if groups:
        out["groups"] = [{"likely_cause": g["cause"], "alarms": g["alarms"], "since": _iso(g["start_ts"]),
                          "points": g["points"][:30]} for g in groups]
    out["alarms"] = items
    if not active_only:
        out["since"] = _iso(start)
    if not poller["running"]:
        out["warning"] = ("The poller is not running, so this is the alarm picture from its last poll at "
                          f"{poller['last_poll']}, not now.")
    if active_only and not items:
        out["note"] = "No point reports in-alarm or fault in its status flags."
    return out


# ============================================================= schedules
def _schedule_row(conn, ref: str) -> sqlite3.Row:
    text = (ref or "").strip()
    m = re.fullmatch(r"(?:schedule|sch)\s*[:,]?\s*(\d+)", text, re.I)
    row = (conn.execute("SELECT * FROM schedules WHERE instance=?", (int(m.group(1)),)).fetchone() if m else
           conn.execute("SELECT * FROM schedules WHERE name=? COLLATE NOCASE", (text,)).fetchone())
    if row is None:
        names = [r["name"] for r in conn.execute("SELECT name FROM schedules WHERE present=1")]
        import difflib

        close = difflib.get_close_matches(text, names, n=3, cutoff=0.5)
        hint = f" Did you mean {', '.join(close)}?" if close else (
            f" Schedules on this station: {', '.join(names)}." if names else
            " No schedules have been found on this station (the export table may not include any).")
        raise ToolError(f"No schedule named {ref!r}.{hint}")
    return row


def _calendars(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT value FROM meta WHERE key='calendars'").fetchone()
    return db.jl(row["value"]) if row else {}


def _calendar_public(c: dict) -> dict:
    out = {"calendar": c.get("name"), "object": f"calendar:{c.get('instance')}",
           "dates": [sched.describe_when(d) for d in c.get("dates") or []], "active_when_read": c.get("active"),
           "read_at": _iso(c.get("read_ts"))}
    if c.get("error"):
        out["error"] = c["error"]
    return out


def _schedule_public(row: sqlite3.Row, detail: bool, calendars: dict | None = None) -> dict:
    weekly = db.jl(row["weekly"], [])
    pv, default = db.jl(row["present_value"], None), db.jl(row["schedule_default"], None)
    out: dict[str, Any] = {
        "schedule": row["name"], "object": f"schedule:{row['instance']}", "description": row["description"] or None,
        "present_value": pv.get("value") if pv else None, "default_value": default.get("value") if default else None,
        "value_type": sched.value_type(weekly, default),
        "editable": row["name"] in CFG.schedule_allowlist and bool(CFG["writes"].get("enabled", True)),
        "controls": db.jl(row["refs"], []) or None,
        "read_at": _iso(row["read_ts"]),
    }
    if row["error"]:
        out["error"] = row["error"]
    exc_list = db.jl(row["exception_list"], None) if row["exception_list"] else None
    if row["exceptions"]:
        out["exception_entries"] = row["exceptions"]
        out["exception_note"] = ("Holiday / special-event exceptions outrank the weekly program on their dates "
                                 "(lower priority number wins when they overlap).")
    if detail and exc_list:
        out["exceptions"] = [{"index": i, "when": sched.describe_when(e), "priority": e.get("priority"),
                              "program": sched.describe_day(e.get("periods") or []),
                              "editable_here": e.get("kind") in ("date", "date_range")}
                             for i, e in enumerate(exc_list)]
        for item, e in zip(out["exceptions"], exc_list, strict=True):
            cal = (calendars or {}).get(str(e.get("calendar") or "").partition(":")[2]) if e.get("kind") == "calendar" else None
            if cal:
                item["when"] = f"the dates in the calendar {cal['name']}"
                item["calendar"] = _calendar_public(cal)
    if detail:
        out["weekly"] = sched.pretty_week(weekly)
        out["weekly_raw"] = weekly
    else:
        out["weekdays"] = sched.describe_day(weekly[0]) if weekly else None
    return out


@_tool(READ)
def list_schedules() -> dict:
    """BACnet Schedule objects on the station: name, present value and whether Claude may edit each."""
    with closing(_conn()) as conn:
        rows = conn.execute("SELECT * FROM schedules WHERE present=1 ORDER BY name").fetchall()
        cals = _calendars(conn)
    items = [_schedule_public(r, detail=False) for r in rows]
    out: dict[str, Any] = {"count": len(items), "schedules": items}
    if cals:
        out["calendars"] = [_calendar_public(c) for c in cals.values()]
    if not items:
        out["note"] = ("No Schedule objects were found in the BACnet export table. In Workbench, export the station's "
                       "BooleanSchedule / NumericSchedule components as BACnet Schedule objects to see them here.")
    return out


@_tool(READ)
async def get_schedule(schedule: str, live: bool = False) -> dict:
    """One schedule's full weekly program (Monday to Sunday), present value and default.

    live=true reads it from the station now instead of from the last discovery.
    """
    with closing(_conn()) as conn:
        row = _schedule_row(conn, schedule)
    if live:
        await _command("read_schedule", payload={"schedule_id": row["id"]})
        with closing(_conn()) as conn:
            row = conn.execute("SELECT * FROM schedules WHERE id=?", (row["id"],)).fetchone()
    with closing(_conn()) as conn:
        cals = _calendars(conn)
    return _schedule_public(row, detail=True, calendars=cals)


@_tool(LOCAL_WRITE)
async def propose_schedule_change(schedule: str, day: str, periods: list[dict], reason: str) -> dict:
    """Step 1 of 2: preview a change to one day of a weekly schedule. Nothing is written.

    day: a weekday name ('Monday'). periods: the complete new program for that day, as
    [{"time": "07:00", "value": "on"}, {"time": "18:00", "value": "off"}] (24-hour times; values
    as on/off/occupied/unoccupied or numbers to match the schedule; "default" hands back to the
    schedule default). An empty list clears the day. The schedule must be listed under
    writes.schedules in config.yaml. Show the before/after preview to the user; only after they
    agree, call confirm_schedule_change with the token. To change several days, propose each day.
    """
    if not CFG["writes"].get("enabled", True):
        raise ToolError("Writes are turned off for this station (writes.enabled in config.yaml).")
    if not (reason or "").strip():
        raise ToolError("A reason is required; it goes in the audit log.")
    with closing(_conn()) as conn:
        row = _schedule_row(conn, schedule)
        if row["name"] not in CFG.schedule_allowlist:
            _audit(conn, "schedule_refused", obj=row["name"], reason=reason, result="not in writes.schedules")
            raise ToolError(f"Refused: {row['name']} is not listed under writes.schedules in config.yaml, so Claude "
                            "may not change it.")
    data = await _command("read_schedule", payload={"schedule_id": row["id"]})
    weekly = data["weekly"]
    default = data.get("schedule_default")
    entry = CFG.schedule_allowlist.get(row["name"]) or {}
    try:
        d = sched.parse_day(day)
        new_day = sched.build_day(periods, sched.value_type(weekly, default), entry,
                                  int(CFG["writes"].get("max_periods_per_day", 6)))
    except sched.ScheduleError as exc:
        raise ToolError(f"Refused: {exc}") from None
    if sched.same_day(new_day, weekly[d]):
        raise ToolError(f"{sched.DAYS[d].capitalize()} already reads {sched.describe_day(weekly[d])}. Nothing to change.")
    token = secrets.token_urlsafe(9)
    ttl = int(CFG["writes"]["token_ttl_s"])
    preview = {
        "schedule": row["name"], "day": sched.DAYS[d].capitalize(),
        "before": sched.describe_day(weekly[d]), "after": sched.describe_day(new_day),
        "default_value": default.get("value") if default else None,
        "present_value_now": (data.get("present_value") or {}).get("value"),
        "reason": reason.strip(),
    }
    warnings = []
    if data.get("exceptions"):
        warnings.append("This schedule has holiday/special-event exceptions; they still outrank the weekly program "
                        "on their dates.")
    warnings.append("This changes the weekly program every week from now on, not just this week.")
    with closing(_conn()) as conn:
        conn.execute("DELETE FROM pending_schedule_changes WHERE expires_ts < ?", (db.now(),))
        conn.execute(
            "INSERT INTO pending_schedule_changes(token, schedule_id, day, periods, base_weekly, reason, created_ts, "
            "expires_ts, preview) VALUES (?,?,?,?,?,?,?,?,?)",
            (token, row["id"], d, db.jd(new_day), db.jd(weekly), reason.strip(), db.now(), db.now() + ttl,
             db.jd(preview)))
        _audit(conn, "schedule_proposed", obj=row["name"], old_value=preview["before"], new_value=preview["after"],
               reason=reason.strip(), result="awaiting confirmation", detail={"day": preview["day"]})
    return {"status": "PREVIEW ONLY - nothing has been written", "preview": preview, "warnings": warnings,
            "token": token, "token_expires_in_s": ttl,
            "next": "Show this preview to the user. If they agree, call confirm_schedule_change with the token."}


@_tool(LOCAL_WRITE)
async def propose_schedule_exception(schedule: str, action: str, reason: str, date: str = "", end_date: str = "",
                                     periods: list[dict] | None = None, priority: int = 10,
                                     index: int | None = None) -> dict:
    """Step 1 of 2: preview adding or removing a holiday / special-event exception. Nothing is written.

    action='add': date ('2026-12-25', or '*-12-25' for every year), optional end_date for a range,
    periods = that day's program as [{"time": "00:00", "value": "off"}] (same rules as
    propose_schedule_change), priority 1 (highest) to 16 (lowest, default 10). Example: building closed
    for the holidays = add date 2026-12-24, end_date 2027-01-02, periods [{"time": "00:00", "value": "off"}].
    action='remove': index = the exception's number from get_schedule. Only date and date-range
    exceptions can be added; any kind can be removed. The schedule must be under writes.schedules.
    Show the preview; only after the user agrees, call confirm_schedule_exception with the token.
    """
    if not CFG["writes"].get("enabled", True):
        raise ToolError("Writes are turned off for this station (writes.enabled in config.yaml).")
    if not (reason or "").strip():
        raise ToolError("A reason is required; it goes in the audit log.")
    act = (action or "").strip().lower()
    if act not in ("add", "remove"):
        raise ToolError("action must be 'add' or 'remove'.")
    with closing(_conn()) as conn:
        row = _schedule_row(conn, schedule)
        if row["name"] not in CFG.schedule_allowlist:
            _audit(conn, "exception_refused", obj=row["name"], reason=reason, result="not in writes.schedules")
            raise ToolError(f"Refused: {row['name']} is not listed under writes.schedules in config.yaml, so Claude "
                            "may not change it.")
    data = await _command("read_schedule", payload={"schedule_id": row["id"]})
    base = data.get("exception_list")
    if base is None:
        why = data.get("exception_error") or "not supported by this station"
        raise ToolError(f"The exception schedule of {row['name']} could not be read ({why}), so it cannot be edited here.")
    entry = CFG.schedule_allowlist.get(row["name"]) or {}
    try:
        if act == "add":
            if len(base) >= sched.MAX_EXCEPTIONS:
                raise sched.ScheduleError(f"{row['name']} already has {len(base)} exceptions.")
            new = sched.build_exception(date, end_date, periods or [],
                                        priority, sched.value_type(data["weekly"], data.get("schedule_default")), entry,
                                        int(CFG["writes"].get("max_periods_per_day", 6)))
            idx = None
            last_day = new.get("end") or new.get("date")
            today = datetime.now(_tz()).date().isoformat()
            if not last_day.startswith("*") and last_day < today:
                raise sched.ScheduleError(f"{last_day} is in the past.")
            if any(sched.same_exception(new, e) for e in base):
                raise sched.ScheduleError("That exact exception is already on the schedule.")
        else:
            if index is None or not 0 <= int(index) < len(base):
                raise sched.ScheduleError(f"There is no exception number {index}; get_schedule lists them from 0.")
            idx = int(index)
            new = base[idx]
    except sched.ScheduleError as exc:
        raise ToolError(f"Refused: {exc}") from None
    token = secrets.token_urlsafe(9)
    ttl = int(CFG["writes"]["token_ttl_s"])
    preview = {"schedule": row["name"], "action": act, "exception": sched.describe_exception(new),
               "exceptions_now": [sched.describe_exception(e) for e in base], "reason": reason.strip()}
    with closing(_conn()) as conn:
        conn.execute("DELETE FROM pending_exception_changes WHERE expires_ts < ?", (db.now(),))
        conn.execute(
            "INSERT INTO pending_exception_changes(token, schedule_id, action, idx, entry, base_exceptions, reason, "
            "created_ts, expires_ts, preview) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (token, row["id"], act, idx, db.jd(new), db.jd(base), reason.strip(), db.now(), db.now() + ttl,
             db.jd(preview)))
        _audit(conn, "exception_proposed", obj=row["name"], new_value=preview["exception"], reason=reason.strip(),
               result="awaiting confirmation", detail={"action": act})
    return {"status": "PREVIEW ONLY - nothing has been written", "preview": preview, "token": token,
            "token_expires_in_s": ttl,
            "next": "Show this preview to the user. If they agree, call confirm_schedule_exception with the token."}


@_tool(EQUIPMENT_WRITE)
async def confirm_schedule_exception(token: str) -> dict:
    """Step 2 of 2: write a previewed exception change to the station, then read the schedule back.

    Call only after the user has seen the propose_schedule_exception preview and agreed. Refused if
    the station's exceptions changed since the preview. Tokens work once and expire after 2 minutes.
    """
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM pending_exception_changes WHERE token=?", (token.strip(),)).fetchone()
        if row is None:
            raise ToolError("Unknown token. Call propose_schedule_exception again to get a fresh preview.")
        if row["used_ts"] is not None:
            raise ToolError("That token was already used. Call propose_schedule_exception again for a new one.")
        if row["expires_ts"] < db.now():
            raise ToolError("That token has expired. Call propose_schedule_exception again.")
        srow = conn.execute("SELECT * FROM schedules WHERE id=?", (row["schedule_id"],)).fetchone()
        if srow is None or srow["name"] not in CFG.schedule_allowlist:
            raise ToolError("Refused: that schedule is no longer listed under writes.schedules in config.yaml.")
        _require_poller(conn)
        if conn.execute("UPDATE pending_exception_changes SET used_ts=? WHERE token=? AND used_ts IS NULL",
                        (db.now(), row["token"])).rowcount != 1:
            raise ToolError("That token was already used.")
    result = await _command("exception_write", reason=row["reason"], payload={
        "schedule_id": row["schedule_id"], "action": row["action"], "index": row["idx"],
        "entry": db.jl(row["entry"]), "base_exceptions": db.jl(row["base_exceptions"], [])})
    return {"status": "WRITTEN and read back", "schedule": result["schedule"], "action": result["action"],
            "exception": sched.describe_exception(result["exception"]),
            "exceptions_now": [sched.describe_exception(e) for e in result.get("exceptions_now") or []],
            "reason": row["reason"]}


@_tool(EQUIPMENT_WRITE)
async def confirm_schedule_change(token: str) -> dict:
    """Step 2 of 2: write a previewed schedule change to the station, then read the schedule back.

    Call only after the user has seen the propose_schedule_change preview and agreed. The poller
    refuses if the schedule was changed on the station since the preview. Tokens work once and
    expire after 2 minutes.
    """
    with closing(_conn()) as conn:
        row = conn.execute("SELECT * FROM pending_schedule_changes WHERE token=?", (token.strip(),)).fetchone()
        if row is None:
            raise ToolError("Unknown token. Call propose_schedule_change again to get a fresh preview.")
        if row["used_ts"] is not None:
            raise ToolError("That token was already used. Call propose_schedule_change again for a new one.")
        if row["expires_ts"] < db.now():
            raise ToolError("That token has expired. Call propose_schedule_change again.")
        srow = conn.execute("SELECT * FROM schedules WHERE id=?", (row["schedule_id"],)).fetchone()
        if srow is None or srow["name"] not in CFG.schedule_allowlist:
            raise ToolError("Refused: that schedule is no longer listed under writes.schedules in config.yaml.")
        _require_poller(conn)
        if conn.execute("UPDATE pending_schedule_changes SET used_ts=? WHERE token=? AND used_ts IS NULL",
                        (db.now(), row["token"])).rowcount != 1:
            raise ToolError("That token was already used.")
    result = await _command("schedule_write", reason=row["reason"], payload={
        "schedule_id": row["schedule_id"], "day": row["day"], "periods": db.jl(row["periods"], []),
        "base_weekly": db.jl(row["base_weekly"], [])})
    return {"status": "WRITTEN and read back", "schedule": result["schedule"], "day": result["day"].capitalize(),
            "before": sched.describe_day(result["before"]), "after": sched.describe_day(result["after"]),
            "present_value_now": (result.get("present_value") or {}).get("value"), "reason": row["reason"]}



# ======================================================== fault detection
@_tool(READ)
def run_fault_checks(since: str = "-24h", end: str = "now", equip: str = "") -> dict:
    """Run the fault-detection rules over stored history and say what looks wrong.

    Rules: heating and cooling valves open together, a fan or pump whose status does not follow its
    command, short cycling, a sensor stuck at one value, readings outside physical limits, a coil that
    heats or cools with its valve shut (leaking valve), mixed air that does not fit the outside air damper
    (stuck damper or wrong sensor), supply air or plant water far off setpoint with the valve wide open or
    the plant running, and VAV airflow off its setpoint (stuck damper).
    Each finding names the equipment and points, how long it lasted and the evidence. Thresholds are
    under fdd in config.yaml. These are leads for a technician to confirm, not diagnoses; they rely
    on the point tags, so untagged points are not checked (see tag_coverage).
    """
    from . import fdd

    start_ts = _parse_time(since, db.now() - 86400)
    end_ts = _parse_time(end, db.now())
    if end_ts <= start_ts:
        raise ToolError("end must be after since.")
    with closing(_conn()) as conn:
        result = fdd.run(conn, dict(CFG["fdd"]), start_ts, end_ts, equip=equip or None)
        cov = quality.coverage(conn)
    for f in result["findings"]:
        f["from"] = _iso(f.pop("first_ts", None))
        f["to"] = _iso(f.pop("last_ts", None))
    result["window"] = {"from": _iso(start_ts), "to": _iso(end_ts)}
    result["count"] = len(result["findings"])
    if not cov["complete"]:
        result.setdefault("notes", []).append(
            f"Tagging is {cov['resolved_pct']}% resolved, so some points may not have been checked.")
    return result


@_tool(READ)
def comfort_report(since: str = "-7d", end: str = "now", equip: str = "") -> dict:
    """Were the zones comfortable while people were in, and how much did the equipment run?

    Per zone: the share of occupied time within tolerance of setpoint (comfort.tolerance_c in config.yaml), hours too
    cold and too hot, and the worst of each. Per fan, pump, boiler and compressor: run hours, starts, and hours run
    outside occupied time. Occupied time is the zone's own occupancy point, else the occupied hours in config.yaml.
    equip limits it to one unit.
    """
    from . import comfort

    start_ts = _parse_time(since, db.now() - 7 * 86400)
    end_ts = _parse_time(end, db.now())
    if end_ts <= start_ts:
        raise ToolError("end must be after since.")
    if end_ts - start_ts > 120 * 86400:
        raise ToolError("Use a window of 120 days or less.")
    with closing(_conn()) as conn:
        out = comfort.report(conn, STATIONS[CFG.station], start_ts, end_ts, _tz(), equip or None)
    return {"window": {"from": _iso(start_ts), "to": _iso(end_ts)}, **out}


# ============================================================ commissioning
def _cx_conn() -> sqlite3.Connection:
    from . import cx

    conn = _conn()
    cx.init(conn)
    conn.execute("CREATE TABLE IF NOT EXISTS cx_pending (token TEXT PRIMARY KEY, plan_id INTEGER NOT NULL, "
                 "step_id TEXT NOT NULL, created_ts REAL, expires_ts REAL, used_ts REAL, step TEXT)")
    return conn


# the longest an active step may keep a point overridden before checking ends
CX_MAX_ACTIVE_S = 240
# (station, point id) of points an active commissioning step is driving right now
_CX_HELD: set[tuple[str, int]] = set()


def _refuse_if_under_test(point_row) -> None:
    if (CFG.station, point_row["id"]) in _CX_HELD:
        raise ToolError(f"{point_row['name']} is being driven by a commissioning test right now. Wait for the test "
                        "to finish; it releases its overrides itself.")


@_tool(LOCAL_WRITE)
def cx_save_plan(plan: dict) -> dict:
    """Save a commissioning test plan written from a sequence of operations (SOO). Nothing is written to equipment.

    Turn the user's SOO into steps, each quoting the SOO clause it tests (soo_ref). Passive steps check
    stored history or current values; active steps briefly override allowlisted points (setup) and check
    the response. Plan shape:
    {"title", "equip", "source": "<SOO text>", "steps": [{"id": "S1", "title", "soo_ref", "mode": "passive"|"active",
      "setup": [{"point", "value"}], "settle_s": 10,
      "expect": [{"point", "op": "=="|"!="|">"|">="|"<"|"<="|"between"|"approx"|"follows", "value", "value2",
                  "tolerance", "ref_point", "within_s", "hold_s", "when": {"point", "op", "value"}}]}]}
    "follows" means the point equals ref_point (status follows command). "when" limits a passive check to
    times the condition is true (e.g. fan proven). on/off/active/inactive work as values. Include "id" (a
    saved plan's number) to replace that plan. Show the user the plan before running active steps.
    """
    from . import cx

    with closing(_cx_conn()) as conn:
        try:
            pid = cx.save_plan(conn, STATIONS[CFG.station], plan)
        except ValueError as exc:
            raise ToolError(f"Plan not saved: {exc}") from None
        saved = cx.get_plan(conn, pid)
    steps = saved.get("steps") or []
    return {"plan_id": pid, "title": saved.get("title"), "equip": saved.get("equip"), "steps": len(steps),
            "active_steps": [s["id"] for s in steps if s.get("mode") == "active"],
            "passive_steps": [s["id"] for s in steps if s.get("mode") != "active"],
            "next": "Run passive steps with cx_run_passive. Each active step needs cx_propose_test, the user's "
                    "agreement, then cx_confirm_test."}


@_tool(READ)
def cx_list_plans() -> dict:
    """Saved commissioning plans with their step counts and latest results."""
    from . import cx

    with closing(_cx_conn()) as conn:
        plans = cx.list_plans(conn)
    return {"count": len(plans), "plans": plans}


@_tool(READ)
def cx_get_plan(plan_id: int) -> dict:
    """One commissioning plan in full: every step, its SOO clause, setup writes and expectations."""
    from . import cx

    with closing(_cx_conn()) as conn:
        try:
            return cx.get_plan(conn, int(plan_id))
        except (KeyError, ValueError) as exc:
            raise ToolError(f"No plan {plan_id}: {exc}") from None


@_tool(LOCAL_WRITE)
def cx_run_passive(plan_id: int, steps: list[str] | None = None, since: str = "-24h", end: str = "now") -> dict:
    """Run passive commissioning steps against stored history (or current values). Nothing is written to equipment.

    steps: step ids to run (default: every passive step). since/end set the history window
    ('-24h', '-7d', ISO dates); since='now' checks current values only. Results are saved for the report.
    """
    from . import cx

    start_ts = _parse_time(since, db.now() - 86400)
    end_ts = _parse_time(end, db.now())
    if end_ts < start_ts:
        raise ToolError("end must not be before since.")
    with closing(_cx_conn()) as conn:
        try:
            plan = cx.get_plan(conn, int(plan_id))
        except (KeyError, ValueError) as exc:
            raise ToolError(f"No plan {plan_id}: {exc}") from None
        wanted = {s.strip().upper() for s in steps} if steps else None
        results = []
        for st in plan.get("steps") or []:
            if wanted is not None and st["id"].upper() not in wanted:
                continue
            if st.get("mode") == "active":
                if wanted is not None:
                    results.append({"step_id": st["id"], "status": "not run",
                                    "message": "Active step: use cx_propose_test and cx_confirm_test."})
                continue
            res = cx.evaluate_passive(conn, st, start_ts, end_ts)
            cx.record_result(conn, int(plan_id), st["id"], "passive", res)
            results.append(res)
    counts = {k: sum(1 for r in results if r.get("status") == k) for k in ("pass", "fail", "skipped", "error")}
    return {"plan_id": int(plan_id), "window": {"from": _iso(start_ts), "to": _iso(end_ts)}, "summary": counts,
            "results": results}


@_tool(LOCAL_WRITE)
async def cx_propose_test(plan_id: int, step: str) -> dict:
    """Step 1 of 2 for an ACTIVE commissioning step: preview every override it will make. Nothing is written.

    Shows each setup write (point, test value, current value, priority), what will be checked and how long
    the points stay overridden. Show this to the user; only after they agree call cx_confirm_test with the
    token. All overrides are released when the step ends, pass or fail.
    """
    from . import cx

    if not CFG["writes"].get("enabled", True):
        raise ToolError("Writes are turned off for this station (writes.enabled in config.yaml).")
    with closing(_cx_conn()) as conn:
        try:
            plan = cx.get_plan(conn, int(plan_id))
        except (KeyError, ValueError) as exc:
            raise ToolError(f"No plan {plan_id}: {exc}") from None
        st = next((s for s in plan.get("steps") or [] if s["id"].upper() == step.strip().upper()), None)
        if st is None:
            raise ToolError(f"Plan {plan_id} has no step {step!r}.")
        if st.get("mode") != "active":
            raise ToolError(f"Step {st['id']} is passive; run it with cx_run_passive.")
        writes = cx.describe_writes(conn, STATIONS[CFG.station], st)
        refused = [w for w in writes if w.get("refused")]
        if refused:
            raise ToolError("Refused: " + "; ".join(f"{w['point']}: {w['refused']}" for w in refused))
        longest = float(st.get("settle_s") or 0) + max(float(e.get("within_s") or 0) + float(e.get("hold_s") or 0)
                                                       for e in st["expect"])
        if longest > CX_MAX_ACTIVE_S:
            raise ToolError(f"Step {st['id']} could keep points overridden for {longest:.0f} s; the limit is "
                            f"{CX_MAX_ACTIVE_S} s. Shorten settle_s/within_s or split the step.")
        token = secrets.token_urlsafe(9)
        ttl = int(CFG["writes"]["token_ttl_s"])
        conn.execute("DELETE FROM cx_pending WHERE expires_ts < ?", (db.now(),))
        # the step exactly as previewed: confirm refuses if the saved plan changes in between
        conn.execute("INSERT INTO cx_pending(token, plan_id, step_id, created_ts, expires_ts, step) VALUES (?,?,?,?,?,?)",
                     (token, int(plan_id), st["id"], db.now(), db.now() + ttl, db.jd(st)))
        _audit(conn, "cx_test_proposed", obj=f"plan {plan_id} {st['id']}", reason=st.get("title"),
               result="awaiting confirmation", detail={"writes": writes})
    kinds = None
    with closing(_conn()) as conn:
        kinds = cx.point_kinds(conn, st)
    return {"status": "PREVIEW ONLY - nothing has been written", "plan_id": int(plan_id), "step": st["id"],
            "title": st.get("title"), "soo_ref": st.get("soo_ref"), "writes": writes,
            "checks": [cx.describe(e, kinds) for e in st["expect"]],
            "max_override_time_s": round(longest), "release": "Every override is released when the step ends.",
            "token": token, "token_expires_in_s": ttl,
            "next": "Show this preview to the user. If they agree, call cx_confirm_test with the token."}


@_tool(EQUIPMENT_WRITE)
async def cx_confirm_test(token: str) -> dict:
    """Step 2 of 2: run a previewed ACTIVE commissioning step on the equipment, then release its overrides.

    Call only after the user has seen the cx_propose_test preview and agreed. Each setup point is checked
    first: the step is refused if this server already overrides it or something else holds its write
    priority, so a test never clears someone else's override. The result is saved for the report.
    """
    from . import cx

    with closing(_cx_conn()) as conn:
        row = conn.execute("SELECT * FROM cx_pending WHERE token=?", (token.strip(),)).fetchone()
        if row is None:
            raise ToolError("Unknown token. Call cx_propose_test again.")
        if row["used_ts"] is not None:
            raise ToolError("That token was already used. Call cx_propose_test again for a new one.")
        if row["expires_ts"] < db.now():
            raise ToolError("That token has expired. Call cx_propose_test again.")
        plan = cx.get_plan(conn, row["plan_id"])
        st = next((s for s in plan["steps"] if s["id"] == row["step_id"]), None)
        if st is None or db.jd(st) != row["step"]:
            raise ToolError("Refused: the plan was changed after the preview, so this step may no longer match what "
                            "the user agreed to. Call cx_propose_test again.")
        try:  # the allowlist may have changed since the preview
            cx.validate_plan(conn, STATIONS[CFG.station], {**plan, "steps": [st]})
        except ValueError as exc:
            raise ToolError(f"Refused: {exc}") from None
        _require_poller(conn)
        points = {s["point"]: _point(conn, s["point"]) for s in st.get("setup") or []}
        held = [n for n, p in points.items()
                if conn.execute("SELECT 1 FROM active_overrides WHERE point_id=?", (p["id"],)).fetchone()]
        if held:
            raise ToolError(f"Refused: {', '.join(held)} already carries an override from this server. Release it "
                            "first, or the test's release would remove it.")
        if conn.execute("UPDATE cx_pending SET used_ts=? WHERE token=? AND used_ts IS NULL",
                        (db.now(), row["token"])).rowcount != 1:
            raise ToolError("That token was already used.")
        kinds = cx.point_kinds(conn, st)
    prio = CFG.write_priority
    for name, p in points.items():
        snap = await _command("priority_array", p["id"])
        pa = snap.get("priority_array") or []
        if len(pa) >= prio and pa[prio - 1] is not None:
            raise ToolError(f"Refused: priority {prio} of {name} already holds {pa[prio - 1]!r} from another source. "
                            "The test's release would clear it, so nothing was written.")

    async def override(name: str, value: Any, reason: str) -> dict:
        p = points[name]
        try:
            entry = overrides.check_allowed(CFG, p)
            val = overrides.coerce_value(p, value, entry)
        except overrides.OverrideRefused as exc:
            raise ToolError(f"Refused: {exc}") from None
        res = await _command("override", p["id"], val, prio, reason)
        if not res.get("in_control"):
            raise ToolError(f"{name}: a higher priority ({res.get('active_priority')}) is in control, so the test "
                            "cannot drive it.")
        return res

    async def release(name: str, reason: str) -> dict:
        return await _command("release", points[name]["id"], None, prio, reason)

    async def read(name: str) -> dict:
        with closing(_conn()) as conn:
            p = _point(conn, name)
        snap = await _command("read", p["id"])
        return {"value": snap.get("value"), "ts": snap.get("ts")}

    held = {(CFG.station, p["id"]) for p in points.values()}
    if held & _CX_HELD:
        raise ToolError("Another commissioning test is driving one of these points right now.")
    _CX_HELD.update(held)
    try:
        result = await cx.run_active_step(st, override=override, release=release, read=read, kinds=kinds)
    finally:
        _CX_HELD.difference_update(held)
    with closing(_cx_conn()) as conn:
        cx.record_result(conn, row["plan_id"], st["id"], "active", result)
        _audit(conn, "cx_test", obj=f"plan {row['plan_id']} {st['id']}", reason=st.get("title"),
               result=result.get("status"), detail={"unreleased": result.get("unreleased")})
    return result


@_tool(LOCAL_WRITE)
def cx_report(plan_id: int, save: bool = True) -> dict:
    """Commissioning report for a plan: pass/fail per step with evidence, deficiencies and what was not tested.

    Uses the latest result of each step. save=true also writes it to reports/<station>/cx_<plan>_<date>.md.
    Returns Markdown; offer to turn it into a document for the user.
    """
    from . import cx

    with closing(_cx_conn()) as conn:
        try:
            md = cx.report_markdown(conn, int(plan_id), CFG["site"]["name"], _tz(), priority=CFG.write_priority)
        except (KeyError, ValueError) as exc:
            raise ToolError(f"No plan {plan_id}: {exc}") from None
    path = None
    if save:
        folder = CFG.reports_dir
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"cx_{int(plan_id)}_{datetime.now(_tz()):%Y-%m-%d_%H%M}.md"
        path.write_text(md, encoding="utf-8")
    return {"plan_id": int(plan_id), "saved_to": str(path) if path else None, "markdown": md}


# ===================================================== sequence inference
@_tool(READ)
async def read_control_details(equip: str = "") -> dict:
    """Read, over BACnet, what the controllers state about their own control logic: every Loop object (the PID
    loop's controlled point, setpoint, output point, direct/reverse action, gains, output limits) and the alarm
    limits configured on each point (high/low limit, deadband, delay). Read-only; nothing is written.

    infer_sequence uses these as confirmed facts. equip limits the alarm-limit read to one equipment's points
    (Loop objects are always all read). Needs the poller. Niagara exports Loop objects only where the station
    has a BACnet loop export; many sites have none, and that is normal.
    """
    payload: dict = {}
    if equip:
        with closing(_conn()) as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM points WHERE present=1 AND lower(equip_id)=lower(?)",
                                                 (equip,))]
        if not ids:
            raise ToolError(f"No points on equipment {equip!r}. list_equipment shows the names.")
        payload["point_ids"] = ids
    result = await _command("control_meta", payload=payload, timeout=_SLOW_TIMEOUT, pending_msg=_SLOW_PENDING)
    result["ts"] = _iso(result.get("ts"))
    result["next"] = "Run infer_sequence to draft the sequence of operations with these as confirmed facts."
    return result


@_tool(LOCAL_WRITE)
def infer_sequence(equip: str = "", since: str = "", end: str = "now", save: bool = True,
                   build_test_plan: bool = False, include_active: bool = False) -> dict:
    """Reverse-engineer the sequence of operations of the equipment from its trend history and its controllers'
    own settings, for sites where the program files are not available. Covers air handlers and rooftop units,
    VAV boxes, fan coils, heat pumps, and the hot water (boiler) and chilled water plants.

    Each statement is Confirmed (stated by the controller: Loop objects and alarm limits from
    read_control_details, command priorities), Observed (inferred from history, with a confidence and its
    evidence: schedules, interlocks and proofs with their delay, setpoint resets as straight-line schedules,
    outdoor air lockouts and enable points with hysteresis, economizer limits, minimum positions, staging and
    lead/lag rotation) or Unknown (no point for it, or the condition never happened in the window, e.g.
    heating in summer). A longer window that spans more weather shows more. These are patterns in data,
    not the program: present them as a draft to verify.

    equip: one equipment id, or 'plant' for the water plants; empty for all. since: default 14 days.
    save=true writes the draft to reports/<station>/soo_<equip>_<date>.md. build_test_plan=true (one equip)
    saves a commissioning plan whose passive steps check the observed statements (run it with cx_run_passive).
    include_active=true also adds setpoint-bump steps for VAV boxes, fan coils and heat pumps, only when
    seqinfer.active_checks is true in config.yaml; each still needs cx_propose_test and the user's agreement.
    """
    from . import cx, seqinfer

    settings = dict(CFG["seqinfer"])
    start_ts = _parse_time(since, db.now() - float(settings.get("days", 14)) * 86400) if since else \
        db.now() - float(settings.get("days", 14)) * 86400
    end_ts = _parse_time(end, db.now())
    if end_ts <= start_ts:
        raise ToolError("end must be after since.")
    if end_ts - start_ts > 120 * 86400:
        raise ToolError("Use a window of 120 days or less.")
    if (build_test_plan or include_active) and not equip:
        raise ToolError("build_test_plan needs one equip (an equipment id or 'plant').")
    if include_active and not settings.get("active_checks"):
        raise ToolError("Active checks are off. Set seqinfer.active_checks: true in config.yaml to let the test plan "
                        "include setpoint-bump steps (each still needs the user's confirmation).")
    with closing(_cx_conn()) as conn:
        result = seqinfer.infer(conn, settings, start_ts, end_ts, equip=equip or None, tz=_tz())
        if not result["equipment"]:
            raise ToolError("No equipment to analyse" + (f" named {equip!r}" if equip else "") + ". Sequence inference "
                            "needs points grouped into equipment (list_equipment); plants are found from boiler, "
                            "chiller, pump and water-temperature points.")
        md = seqinfer.to_markdown(result, CFG["site"]["name"], _tz())
        plans = []
        if build_test_plan:
            for eq in result["equipment"]:
                plan = seqinfer.to_test_plan(result, eq["equip"])
                if include_active:
                    extra = seqinfer.active_suggestions(result, conn, eq["equip"])
                    if extra:
                        plan = plan or {"title": f"{eq['equip']}: verify the inferred sequence", "equip": eq["equip"],
                                        "source": "Inferred by niagara-mcp infer_sequence", "steps": []}
                        plan["steps"] = (plan["steps"] + [{**a, "mode": "active"} for a in extra])[:50]
                if not plan:
                    continue
                try:
                    pid = cx.save_plan(conn, STATIONS[CFG.station], plan)
                except ValueError as exc:
                    plans.append({"equip": eq["equip"], "error": f"Plan not saved: {exc}"})
                    continue
                steps = cx.get_plan(conn, pid).get("steps") or []
                plans.append({"equip": eq["equip"], "plan_id": pid, "passive_steps": sum(1 for x in steps
                              if x.get("mode") != "active"), "active_steps": [x["id"] for x in steps
                                                                                if x.get("mode") == "active"]})
    path = None
    if save:
        folder = CFG.reports_dir
        folder.mkdir(parents=True, exist_ok=True)
        tag = re.sub(r"[^A-Za-z0-9_-]+", "_", equip or "site").strip("_") or "site"
        path = folder / f"soo_{tag}_{datetime.now(_tz()):%Y-%m-%d_%H%M}.md"
        path.write_text(md, encoding="utf-8")
    out = {"window": {"from": _iso(start_ts), "to": _iso(end_ts), "days": result["days"]},
           "equipment": seqinfer.summarize(result), "saved_to": str(path) if path else None,
           "confirmed_sources": "Loop objects and alarm limits come from read_control_details; run it first if "
                                "none are listed."}
    if len(md) <= 60_000:
        out["markdown"] = md
    else:
        out["note"] = "The draft is long; it is in saved_to. Ask for one equip to see it here."
    if plans:
        out["test_plans"] = plans
        out["next"] = "Run cx_run_passive on each plan to check the statements against history; active steps need " \
                      "cx_propose_test and the user's agreement."
    return out


# ================================================================= energy
@_tool(READ)
def energy_summary(since: str = "-7d", end: str = "now", meter: str = "", commodity: str = "") -> dict:
    """Utility use from the station's meters: electricity (kWh, kW), thermal energy from BTU meters
    (heating and cooling, in kBTU with kWh and GJ equivalents; tons and ton-hours handled), natural
    gas (m³ or therms), domestic water (m³) and steam (kg).

    For each meter: use per day, peak rate and when, baseload, how much was used outside occupied
    hours, data coverage, and cost where a rate is set under energy in config.yaml. Totals are per
    commodity, never added across commodities. Counters, rate points and the station's own meter
    histories are all used; with a rate and a counter for the same meter, totals use the counter.
    commodity: electricity, thermal, heating, cooling, gas, water or steam. meter: one meter's name
    or equip id. Occupied hours are under energy in config.yaml (default Mon-Fri 07:00-18:00).
    """
    from . import energy

    start_ts = _parse_time(since, db.now() - 7 * 86400)
    end_ts = _parse_time(end, db.now())
    if end_ts <= start_ts:
        raise ToolError("end must be after since.")
    with closing(_conn()) as conn:
        result = energy.summary(conn, dict(CFG["energy"]), start_ts, end_ts, _tz() or CFG["site"]["tz"],
                                meter=meter or None, commodity=commodity or None)
    if not result.get("meters"):
        result["note"] = ("No utility meters were found: no exported points in energy, demand, volume or flow units "
                          "(kWh, kW, kBTU, tons, ton-hours, m³, gallons, therms, lb), and no station history named "
                          "like a meter. Export the meter points with their units, or name/tag them clearly.")
    return result


# ================================================================ vendor bolt-ons
API_READ = ToolAnnotations(read_only_hint=True, open_world_hint=True)


def _vendor_ctx(conn: sqlite3.Connection) -> tuple[dict, list]:
    row = conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
    info = db.jl(row["value"]) if row else {}
    return info, vendors.active(CFG, info)


def _vendor(name: str):
    reg = vendors.registry()
    key = (name or "").strip().lower()
    if key in reg:
        return reg[key]
    for prof in reg.values():
        if key in (a.lower() for a in prof.aliases):
            return prof
    for prof in reg.values():
        if key and (key in prof.name.lower() or prof.name.lower().startswith(key)):
            return prof
    raise ToolError(f"No bolt-on called {name!r}. Bolt-ons: {', '.join(f'{p.id} ({p.name})' for p in reg.values())}.")


@_tool(READ)
def vendor_info() -> dict:
    """Which vendor bolt-ons this station uses, and what they know about its controller: product line,
    BACnet behaviour (APDU size, segmentation, priorities the vendor's own logic uses), engineering tools
    and file types, and the read-only web API actions available.

    Facts carry a status: VERIFIED (vendor document), LIKELY (credible secondary source) or UNVERIFIED.
    Say so when you pass on anything that is not VERIFIED.
    """
    with closing(_conn()) as conn:
        info, act = _vendor_ctx(conn)
    device = {k: info.get(k) for k in ("name", "vendor", "vendor_id", "model", "firmware", "software")
              if info.get(k) is not None}
    out: dict[str, Any] = {"device": device or None, "setting": vendors.enabled_setting(CFG)}
    if not info:
        out["note"] = "The poller has not read the device object yet; detection needs a discovery pass."
    out["active"] = [{**prof.describe(line), "matched_by": why} for prof, line, why in act]
    act_ids = {p.id for p, _, _ in act}
    others = [d for d in vendors.detect(info) if d["id"] not in act_ids]
    if others:
        out["also_matches"] = [{"id": d["id"], "reason": d["reason"], "score": d["score"]} for d in others]
    advice = []
    for prof, line, _ in act:
        q = prof.line_quirks(line)
        rpm = q.get("rpm_batch")
        if isinstance(rpm, int) and int(CFG["poller"]["rpm_batch"]) > rpm:
            advice.append(f"{prof.name}: poller.rpm_batch is {CFG['poller']['rpm_batch']}; {rpm} or fewer is "
                          "suggested for this controller.")
        if q.get("write_refresh_s"):
            advice.append(f"{prof.name}: some BACnet-written values must be rewritten every "
                          f"{int(q['write_refresh_s']) // 60} min or the controller reverts; one-time overrides may "
                          "not hold." + (f" {q['write_note']}" if q.get("write_note") else ""))
        elif q.get("write_note"):
            advice.append(f"{prof.name}: {q['write_note']}")
        if q.get("skip_trend_logs"):
            advice.append(f"{prof.name}: the poller does not read this controller's trend logs (reading them can "
                          "overload it).")
        use = (q.get("priorities") or {}).get(CFG.write_priority)
        if use:
            advice.append(f"{prof.name} uses priority {CFG.write_priority} for: {use}. Overrides from this tool sit in "
                          "the same slot, so a vendor tool or 'set to auto' can clear them, and they can clear the "
                          "vendor's.")
            used = q.get("priorities") or {}
            free = [p for p in range(9, 16) if p not in used]
            if q.get("priority_advice"):  # the vendor's own release behaviour makes a plain "free slot" list wrong
                advice.append(f"{prof.name}: {q['priority_advice']}")
            elif free:
                advice.append(f"If that matters on this site, priorities this bolt-on does not list a use for: "
                              f"{', '.join(map(str, free[:4]))} (writes.priority). Agree it with whoever looks after "
                              "the controller first.")
    if advice:
        out["config_advice"] = advice
    out["available"] = vendors.ids()
    return out


def _check_context(conn: sqlite3.Connection, info: dict, line) -> vendors.CheckContext:
    pts = [dict(r) for r in conn.execute(
        "SELECT id, name, object_type, instance, units, commandable, description, extra FROM points WHERE present=1")]
    cur = {r["point_id"]: dict(r) for r in conn.execute("SELECT * FROM current")}
    return vendors.CheckContext(points=pts, current=cur, info=info, cfg=CFG, product_line=line)


@_tool(READ)
def vendor_checks() -> dict:
    """Run the checks the station's vendor bolt-ons know about (diagnostic points out of range,
    vendor-specific configuration problems), plus the vendor-neutral field checks every station gets.
    Uses the last poll; nothing is written.
    """
    from . import vendor_common

    with closing(_conn()) as conn:
        info, act = _vendor_ctx(conn)
        ctx = _check_context(conn, info, act[0][1] if act else None)
    findings = [f.as_dict() for f in vendor_common.run(ctx)]
    for prof, line, _ in act:
        ctx.product_line = line
        try:
            found = vendor_common.health(prof, ctx) + prof.checks(ctx) + prof.compat_findings(info)
        except Exception as exc:  # noqa: BLE001 - one bolt-on's bug must not hide the other findings
            findings.append({"bolt_on": prof.id, "level": "info", "check": "bolt_on_error",
                             "message": f"The {prof.name} bolt-on's checks stopped on an error "
                                        f"({type(exc).__name__}: {str(exc)[:120]}); its findings are missing from this list."})
            continue
        for f in found:
            findings.append({"bolt_on": prof.id, **f.as_dict()})
    order = {"fault": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: order.get(f["level"], 3))
    return {"bolt_ons": [p.id for p, _, _ in act], "findings": findings,
            "summary": {lvl: sum(f["level"] == lvl for f in findings) for lvl in ("fault", "warn", "info")}}


@_tool(READ)
def vendor_guide(vendor: str = "", topic: str = "") -> dict:
    """Field notes for a vendor's product line: programming and configuration workflow, commissioning,
    MS/TP and IP setup, backups and firmware, tool file types, known problems and their fixes.

    No vendor: lists the bolt-ons. A vendor without a topic: lists its topics. With a topic: that section.
    Quote it as field notes with their sources, not as the vendor's own instructions.
    """
    reg = vendors.registry()
    if not vendor:
        return {"bolt_ons": [{"id": p.id, "name": p.name, "topics": list(vendors.guide_sections(p.id))}
                             for p in reg.values()]}
    prof = _vendor(vendor)
    sections = vendors.guide_sections(prof.id)
    if not sections:
        return {"vendor": prof.name, "topics": [], "note": "No guide written for this bolt-on yet."}
    if not topic:
        return {"vendor": prof.name, "topics": list(sections), "overview": sections.get("Overview", "")}
    key = topic.strip().lower()
    hit = next((t for t in sections if t.lower() == key), None) or \
        next((t for t in sections if key in t.lower()), None) or \
        next((t for t in sections if key in sections[t].lower()), None)
    if hit is None:
        raise ToolError(f"No topic like {topic!r} for {prof.name}. Topics: {', '.join(sections)}.")
    return {"vendor": prof.name, "topic": hit, "text": sections[hit]}


@_tool(LOCAL_WRITE)
def import_points_list(path: str, format: str = "auto", all_devices: bool = False) -> dict:
    """Load the points list the engineering tool says this controller should have, to check the station
    against it (compare_points_list). Replaces the station's previous imported list.

    path: a file on this computer. Formats: ede (BACnet EDE export, written by many tools), csv, xlsx (a
    header row naming the object name and type/instance, or a combined object id such as AV:12).
    Rows for other device instances are left out unless all_devices=true.
    """
    from .vendors import importers as vimp

    try:
        res = vimp.load(path, format)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    with closing(_conn()) as conn:
        dev = conn.execute("SELECT device_instance FROM poller_status WHERE id=1").fetchone()["device_instance"] \
            or CFG["bacnet"].get("jace_device_instance")
        rows = res.points
        others = 0
        if dev is not None and not all_devices and any(p.device_instance is not None for p in rows):
            keep = [p for p in rows if p.device_instance in (None, int(dev))]
            others = len(rows) - len(keep)
            rows = keep
        if not rows:
            raise ToolError("Nothing to import: " + ("; ".join(res.warnings) or "the file has no points") +
                            (f" ({others} rows were for other devices; pass all_devices=true)" if others else ""))
        with db.transaction(conn):
            conn.execute("DELETE FROM imported_points")
            conn.executemany(
                "INSERT INTO imported_points(name, object_type, instance, device_instance, description, units, "
                "settable, extra) VALUES (?,?,?,?,?,?,?,?)",
                [(p.name, p.object_type, p.instance, p.device_instance, p.description, p.units,
                  None if p.settable is None else int(p.settable), db.jd(p.extra)) for p in rows])
            conn.execute("INSERT INTO meta(key, value) VALUES ('points_list', ?) ON CONFLICT(key) DO UPDATE SET "
                         "value=excluded.value", (db.jd({"source": str(Path(path).expanduser()), "format": res.format,
                                                         "meta": res.meta, "ts": db.now(), "rows": len(rows)}),))
        _audit(conn, "import_points_list", obj=Path(path).name, new_value=f"{len(rows)} rows ({res.format})",
               result="ok")
    out: dict[str, Any] = {"imported": len(rows), "format": res.format, "file": Path(path).name}
    if others:
        out["other_devices_skipped"] = others
    if res.meta:
        out["file_info"] = res.meta
    if res.warnings:
        out["warnings"] = res.warnings[:20]
    out["comparison"] = _compare_points()["counts"]
    return out


@_tool(READ)
def compare_points_list() -> dict:
    """Compare the imported engineering points list with what the station actually exports: points
    missing on the station, station points not in the list, renamed objects, units that differ, and points
    the list says are settable but the station does not export as commandable.
    """
    return _compare_points()


def _compare_points() -> dict:
    from .vendors import importers as vimp

    with closing(_conn()) as conn:
        meta = conn.execute("SELECT value FROM meta WHERE key='points_list'").fetchone()
        if meta is None:
            raise ToolError("No points list imported for this station yet. Use import_points_list first.")
        expected = [dict(r) for r in conn.execute("SELECT * FROM imported_points")]
        station = [dict(r) for r in conn.execute(
            "SELECT name, object_type, instance, units, commandable FROM points WHERE present=1 "
            "AND object_type NOT IN ('device', 'trend-log')")]
    result = vimp.compare(expected, station)
    m = db.jl(meta["value"])
    result["list"] = {"file": Path(m.get("source", "")).name, "format": m.get("format"), "imported_at": _iso(m.get("ts"))}
    return result


@_tool(API_READ)
def vendor_api(vendor: str, action: str = "", params: dict | None = None) -> dict:
    """Ask a controller's own web API for something BACnet does not show (read-only). Needs
    vendors.<id>.api in config.yaml; credentials come from environment variables.

    No action: lists the actions this bolt-on offers. Nothing is ever written through these APIs.
    """
    prof = _vendor(vendor)
    if not prof.api_actions:
        raise ToolError(f"The {prof.name} bolt-on has no web API actions.")
    if not action:
        return {"vendor": prof.name, "actions": [{"name": a.name, "description": a.description,
                                                  "params": list(a.params), "status": a.status}
                                                 for a in prof.api_actions]}
    act = next((a for a in prof.api_actions if a.name == action), None)
    if act is None:
        raise ToolError(f"No action {action!r}. Actions: {', '.join(a.name for a in prof.api_actions)}.")
    params = dict(params or {})
    unknown = set(params) - set(act.params)
    if unknown:
        raise ToolError(f"Unknown parameter(s) {sorted(unknown)}; {action} takes {list(act.params) or 'none'}.")
    try:
        api = vendors.api_client(CFG, prof)
        data = act.run(api, params)
    except vendors.ApiError as exc:
        raise ToolError(exc.message) from None
    raw = json.dumps(data, default=str)
    if len(raw) > 200_000:
        data = {"truncated": True, "bytes": len(raw), "first_part": raw[:200_000],
                "note": "Large reply cut at 200 kB; ask for one object type or object instead."}
    out = {"vendor": prof.name, "action": action, "status": act.status, "data": data}
    if act.status != "VERIFIED":
        out["note"] = ("This API call is built from documentation that has not been checked against a real "
                       "controller yet. Treat odd results as a possible mismatch in the bolt-on, not the controller.")
    return out


# ================================================================ field tools (every station)
_SLOW_TIMEOUT = 300.0
_SLOW_PENDING = ("The poller is still working through it (sweeps and scans run beside polling and never hold up "
                 "overrides or releases). Wait a minute and call again with live=false to see the result.")

def _vendor_priorities(conn: sqlite3.Connection) -> dict[int, str]:
    _info, act = _vendor_ctx(conn)
    out: dict[int, str] = {}
    for prof, line, _ in act:
        for k, v in (prof.line_quirks(line).get("priorities") or {}).items():
            out.setdefault(int(k), f"{v} ({prof.name})")
    return out


@_tool(READ)
async def override_sweep(live: bool = True) -> dict:
    """What is in hand: every commandable point's priority array, relinquish default and out-of-service flag.

    Lists points with any priority slot in use, what is in control and what that priority means (the BACnet
    standard meaning, or the vendor's own use from its bolt-on), points held by priorities 1-7, overrides at
    this tool's priority that were not placed through it, out-of-service points, and relinquish defaults that
    look unsafe. live=true reads everything fresh through the poller first (one ReadPropertyMultiple pass);
    live=false uses the last sweep.
    """
    warning = None
    if live:
        try:
            await _command("pa_sweep", timeout=_SLOW_TIMEOUT, pending_msg=_SLOW_PENDING)
        except ToolError as exc:
            warning = f"Live sweep not done ({exc}); showing the last stored sweep."
    with closing(_conn()) as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT p.id, p.name, p.object_type, p.units, s.priority_array, s.relinquish_default, s.out_of_service, "
            "s.ts FROM points p JOIN command_state s ON s.point_id=p.id WHERE p.present=1 AND p.commandable=1")]
        if not rows:
            raise ToolError("No sweep stored yet for this station. Run override_sweep with live=true (needs the poller).")
        for r in rows:
            r["priority_array"] = db.jl(r["priority_array"])
            r["relinquish_default"] = db.jl(r["relinquish_default"])
        ours = {r["point_id"]: dict(r) for r in conn.execute("SELECT * FROM active_overrides")}
        vp = _vendor_priorities(conn)
    out = fieldtools.analyze_overrides(rows, ours=ours, our_priority=CFG.write_priority, vendor_priorities=vp)
    out["read_at"] = _iso(min(r["ts"] or 0 for r in rows))  # the oldest reading among them
    if warning:
        out["warning"] = warning
    if vp:
        out["vendor_priority_use"] = {str(k): v for k, v in sorted(vp.items())}
    return out


@_tool(READ)
async def network_scan(live: bool = True, timeout_s: float = 5.0, target: str = "") -> dict:
    """Who-Is sweep of the BACnet network the poller is on (including MS/TP trunks behind routers): every
    device that answers, duplicate device instances, MS/TP MAC gaps and duplicates per network, slave-only
    MACs above 127, and devices that answered before but not this time. Each device's vendor bolt-on is named.

    live=false shows the last scan. target limits the Who-Is to one address (e.g. '2001:5' or '10.0.0.40').
    Broadcasts reach other subnets only through a BBMD. Up to 40 new devices are described (name, vendor,
    model) per scan; scan again to fill in the rest on a big site.
    """
    target = (target or "").strip()
    if target and not re.fullmatch(r"(\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?|\d{1,5}:(\d{1,3}|\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?))",
                                   target):
        raise ToolError("target: an IP (10.0.0.40 or 10.0.0.40:47809) or network:MAC (2001:5).")
    if not 1 <= float(timeout_s) <= 30:
        raise ToolError("timeout_s must be 1-30.")
    warning = None
    if live:
        try:
            await _command("network_scan", payload={"timeout_s": timeout_s, "target": target or None},
                           timeout=_SLOW_TIMEOUT + 4 * float(timeout_s), pending_msg=_SLOW_PENDING)
        except ToolError as exc:
            warning = f"Live scan not done ({exc}); showing the last stored scan."
    with closing(_conn()) as conn:
        devs = [dict(r) for r in conn.execute("SELECT * FROM network_devices ORDER BY address")]
        last = conn.execute("SELECT value FROM meta WHERE key='last_network_scan'").fetchone()
    if not devs:
        raise ToolError("No devices recorded yet. Run network_scan with live=true (needs the poller).")
    out = fieldtools.analyze_network(devs)
    if warning:
        out["warning"] = warning
    reg = vendors.registry()
    by_prof: dict[str, list[dict]] = {}
    listing = []
    for d in devs:
        hits = vendors.detect({"vendor_id": d.get("vendor_id"), "vendor": d.get("vendor"), "model": d.get("model")})
        item = {"address": d["address"], "device_instance": d["device_instance"], "name": d.get("name"),
                "vendor": d.get("vendor"), "vendor_id": d.get("vendor_id"), "model": d.get("model"),
                "software": d.get("software"), "firmware": d.get("firmware") or None, "last_seen": _iso(d.get("last_seen"))}
        if hits:
            item["bolt_on"] = hits[0]["id"]
            if not d.get("missed"):
                by_prof.setdefault(hits[0]["id"], []).append(d)
            if hits[0]["line"] is not None:
                item["product_line"] = hits[0]["line"].name
        listing.append({k: v for k, v in item.items() if v is not None})
    notes = []
    for pid, items in by_prof.items():
        notes += [{"bolt_on": pid, **f.as_dict()} for f in reg[pid].network_notes(items)]
        for d in items:
            for f in reg[pid].compat_findings({"model": d.get("model"), "software": d.get("software"),
                                                   "firmware": d.get("firmware") or None}):
                notes.append({"bolt_on": pid, "device": d["address"], **f.as_dict()})
    if notes:
        out["vendor_notes"] = notes
    out["device_list"] = listing[:300]
    if last:
        lm = db.jl(last["value"])
        out["last_scan"] = {"at": _iso(lm.get("ts")), "answered": lm.get("answered"), "target": lm.get("target")}
    return out


@_tool(READ)
def device_inventory() -> dict:
    """The station's identity (vendor, model, firmware, software, database revision, max APDU, segmentation)
    and every change seen since the poller started watching: a firmware update or a program download shows
    up here. Also counts the devices found by network_scan by vendor and model.
    """
    with closing(_conn()) as conn:
        info = _device_info(conn) or {}
        row = conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
        raw = db.jl(row["value"]) if row else {}
        changes = [{"at": _iso(r["ts"]), "field": r["field"], "from": r["old"], "to": r["new"]}
                   for r in conn.execute("SELECT * FROM device_changes ORDER BY ts DESC LIMIT 100")]
        models = conn.execute("SELECT vendor, vendor_id, model, software, COUNT(*) AS n "
                              "FROM network_devices GROUP BY 1, 2, 3, 4 ORDER BY n DESC").fetchall()
        fox_row = conn.execute("SELECT value FROM meta WHERE key='fox_info'").fetchone()
    for k in ("vendor_id", "max_apdu", "segmentation", "database_revision"):
        if raw.get(k) is not None:
            info[k] = raw[k]
    out: dict[str, Any] = {"station": info or None, "changes": changes}
    if not changes:
        out["note"] = "No identity changes seen yet (the poller records them at each discovery)."
    if models:
        out["network_models"] = [{"vendor": vendor_label(r["vendor_id"], r["vendor"]), "model": r["model"],
                                  "software": r["software"], "count": r["n"]} for r in models][:100]
    if fox_row:
        fi = db.jl(fox_row["value"]) or {}
        out["fox"] = {"read_at": _iso(fi.get("ts")), **(fi.get("summary") or {})}
    return out


def _fox_target(port: int | None) -> tuple[str, int, bool | None]:
    host = str(CFG["bacnet"]["jace_address"]).strip()
    if host.startswith("[") and "]" in host:  # [ipv6]:port
        host = host[1:host.index("]")]
    elif host.count(":") == 1:  # ipv4:bacnet_port
        host = host.split(":", 1)[0]
    fcfg = CFG.get("fox") or {}
    return host, int(port or fcfg.get("port") or fox.PLAIN_PORT), fcfg.get("tls")


@_tool(READ)
async def fox_hello(port: int | None = None) -> dict:
    """What the Niagara station says about itself on Fox before any login: station name, Niagara build,
    OEM brand (licence brandId, e.g. a Honeywell WEBs or Vykon station that both report BACnet vendor 36),
    licence host ID, Java VM, operating system and time zone. Sends one Fox hello (TCP 1911, or 4911 with TLS),
    reads the reply and disconnects; never logs in. Off unless fox.enabled is true in config.yaml. The result is
    kept and shown by device_inventory; a change of build, brand or host ID is recorded as an identity change.
    """
    fcfg = CFG.get("fox") or {}
    if not CFG.is_niagara:
        raise ToolError("Fox is a Niagara protocol; this station is configured as kind: bacnet.")
    if not fcfg.get("enabled"):
        raise ToolError("The Fox hello is off. To use it, set fox: {enabled: true} in config.yaml (port 1911, or "
                        "port: 4911 for TLS) and restart the server. It opens one extra TCP connection to the station "
                        "and reads only the pre-login hello.")
    host, prt, tls = _fox_target(port)
    try:
        res = await asyncio.to_thread(fox.hello, host, prt, tls, float(fcfg.get("timeout_s") or 5),
                                      bool(fcfg.get("verify_tls")))
    except (OSError, ValueError) as exc:
        raise ToolError(f"No Fox hello from {host}:{prt}: {exc}. Check that Fox is enabled on the station "
                        "(FoxService), the port (1911 plain, 4911 TLS) and any firewall between here and the JACE.") from exc
    if "fatal" in res["fields"]:
        raise ToolError(f"The station refused the hello: {res['fields']['fatal']}")
    ts = db.now()
    with closing(_conn()) as conn:
        prev = conn.execute("SELECT value FROM meta WHERE key='fox_info'").fetchone()
        old = (db.jl(prev["value"]) or {}).get("fields", {}) if prev else {}
        for key in ("app.version", "brandId", "hostId", "station.name"):
            if old.get(key) is not None and res["fields"].get(key) is not None \
                    and str(old[key]) != str(res["fields"][key]):
                conn.execute("INSERT INTO device_changes(ts, field, old, new) VALUES (?,?,?,?)",
                             (ts, f"fox {key}", str(old[key]), str(res["fields"][key])))
        conn.execute("INSERT INTO meta(key, value) VALUES ('fox_info', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (db.jd({"ts": ts, "fields": res["fields"], "summary": res["summary"]}),))
    return {"station": f"{host}:{prt}", "tls": res["tls"], "ms": res["ms"], **res["summary"]}


@_tool(READ)
async def check_clock() -> dict:
    """The controller's clock against this computer's, in the site's time zone: drift, a one-hour (DST or
    time zone) error, and the BACnet UTC offset and daylight-saving flag where the device reports them.
    """
    clock = await _command("device_clock")
    return fieldtools.clock_audit(clock, CFG["site"].get("tz"))


@_tool(READ)
async def read_controller(address: str, compare: bool = True, max_points: int = 300) -> dict:
    """Read a field controller directly, past the station: its identity, points, live values and priority arrays.

    address: network:MAC for a controller on a trunk behind the station ('2001:5'), or an IP address with an optional port.
    network_scan lists them. compare=true sets each value beside the station's point of the same name, which shows what
    the station cannot: an override made at the controller, or a value the station no longer gets. Nothing is written or
    stored. It adds traffic to the trunk, so use it on one controller at a time, not to sweep a site.
    """
    addr = (address or "").strip()
    if not re.fullmatch(r"(\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?|\d{1,5}:\d{1,3}|\d{1,5}:\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?)", addr):
        raise ToolError("address: network:MAC (2001:5) or an IP (10.0.0.40 or 10.0.0.40:47809). network_scan lists them.")
    if ":" in addr and "." not in addr:
        net, mac = (int(x) for x in addr.split(":"))
        if not 1 <= net <= 65534 or mac > 254:
            raise ToolError("network is 1 to 65534 and MAC 0 to 254 (255 is a broadcast).")
    else:
        ip, _, port = addr.split(":", 1)[-1].partition(":") if re.match(r"\d+:\d+\.", addr) else addr.partition(":")
        if any(int(x) > 255 for x in ip.split(".")) or ip.startswith(("0.", "255.")) or (port and not 1 <= int(port) <= 65535):
            raise ToolError(f"{addr} is not a valid IP address.")
    data = await _command("read_device", payload={"address": addr, "max_points": max_points}, timeout=120,
                          pending_msg="The controller is still being read. Try again with a smaller max_points.")
    rows, matched, differ, in_hand = [], 0, [], []
    with closing(_conn()) as conn:
        station: dict[str, list] = {}
        for r in conn.execute("SELECT p.*, c.value, c.ts, c.status_flags FROM points p LEFT JOIN current c ON c.point_id=p.id "
                              "WHERE p.present=1"):
            station.setdefault(r["name"].lower(), []).append(r)
            m = tagger.NIAGARA_SLOT_RE.match(r["name"])
            if m:
                dev = str(data["device"].get("name") or "").lower()
                if m.group(1).lower() == dev:
                    station.setdefault(m.group(2).lower(), []).append(r)
    for p in data["points"]:
        shown = {**p, "extra": db.jd(p["extra"])}
        item: dict[str, Any] = {"point": p["name"], "object": db.short_id(p["object_type"], p["instance"]),
                                "value": overrides.display_value(shown, p["value"]), "units": tagger.unit_symbol(p["units"]) or None}
        if p["status_flags"]:
            item["status_flags"] = p["status_flags"]
        slots = p.get("slots") or {}
        if slots:
            item["priority_array"] = {k: overrides.display_value(shown, v) for k, v in slots.items()}
        hand = [int(k) for k in slots if int(k) <= 8]
        if hand:
            in_hand.append({"point": p["name"], "priority": min(hand), "value": item["priority_array"][str(min(hand))]})
        twins = station.get(p["name"].lower()) or []
        if compare and len(twins) == 1:
            t = twins[0]
            matched += 1
            item["station_value"] = overrides.display_value(t, t["value"])
            a, b = p["value"], t["value"]
            tol = max(0.5, 0.02 * abs(a or 0)) if p["object_type"].startswith("analog") else 0
            if a is not None and b is not None and abs(a - b) > tol:
                differ.append({"point": p["name"], "controller": item["value"], "station": item["station_value"],
                               "station_value_age_s": round(db.now() - t["ts"]) if t["ts"] else None})
            elif "fault" in (t["status_flags"] or ""):
                differ.append({"point": p["name"], "controller": item["value"], "station": "in fault"})
        rows.append(item)
    out: dict[str, Any] = {"address": addr, "device": data["device"], "points_on_controller": data["objects"], "points": rows}
    if len(rows) < data["objects"]:
        out["note"] = f"Showing {len(rows)} of {data['objects']} points (max_points)."
    if in_hand:
        out["in_hand_at_the_controller"] = in_hand
        out["in_hand_note"] = ("Priority 8 or higher is held at the controller itself. That can be this station's own override, "
                               "or someone's at the controller or in the vendor's tool, which the station does not show.")
    if compare:
        out["compared"] = {"matched_by_name": matched, "differ": differ}
        if not matched:
            out["compared"]["note"] = ("No station point has the same name as a point here, so nothing could be compared. "
                                       "Station names often differ from the controller's.")
        elif differ:
            out["compared"]["note"] = "Station values are from its last poll, so a fast-moving value can differ for a minute."
    return out


@_tool(READ)
def alarm_audit(since: str = "-7d") -> dict:
    """Alarm tuning help: the points that make most of the alarms, alarms that cleared within a minute
    (chatter), alarms still open and for how long, and alarms per day.
    """
    start = _parse_time(since, db.now() - 7 * 86400)
    with closing(_conn()) as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT a.*, p.name FROM alarms a JOIN points p ON p.id=a.point_id WHERE a.start_ts >= ? OR a.end_ts IS NULL",
            (start,))]
    out = fieldtools.alarm_audit(rootcause.merge(rows), start, db.now())
    out["since"] = _iso(start)
    return out


@_tool(LOCAL_WRITE)
def export_points_list(format: str = "csv") -> dict:
    """Write the station's points list to a file for I/O sheets, labels or another tool: csv (name, object,
    description, units, commandable, equipment, last value, tags), xlsx, or ede (BACnet EDE, which most
    engineering tools and supervisors can import). Saved under the exports folder.
    """
    fmt = format.lower().strip()
    if fmt not in ("csv", "xlsx", "ede"):
        raise ToolError("format must be csv, xlsx or ede.")
    with closing(_conn()) as conn:
        rows = conn.execute(
            "SELECT p.*, c.value, c.value_text FROM points p LEFT JOIN current c ON c.point_id=p.id "
            "WHERE p.present=1 ORDER BY p.name").fetchall()
        dev = conn.execute("SELECT device_instance FROM poller_status WHERE id=1").fetchone()["device_instance"]
    pts = [{"name": r["name"], "object": db.short_id(r["object_type"], r["instance"]), "object_type": r["object_type"],
            "instance": r["instance"], "description": r["description"], "units": r["units"],
            "commandable": bool(r["commandable"]), "equip": r["equip_id"] or "",
            "value": r["value_text"] if r["value_text"] is not None else r["value"],
            "tags": " ".join(sorted(k for k, v in (db.jl(r["tags"]) or {}).items() if v is True or v == "m:"))}
           for r in rows]
    if not pts:
        raise ToolError("No points stored yet; let the poller run a discovery first.")
    out_dir = CFG.exports_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{CFG['site']['id']}_{CFG.station}_points_{datetime.now().strftime('%Y%m%d')}"
    if fmt == "csv":
        path = out_dir / f"{stem}.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:  # csv already ends lines with \r\n
            fh.write(fieldtools.points_csv(pts))
    elif fmt == "ede":
        path = out_dir / f"{stem}_EDE.csv"
        # EDE readers expect the Windows (ANSI) code page; characters it lacks become '?'
        with open(path, "w", encoding="cp1252", errors="replace", newline="") as fh:
            fh.write(fieldtools.points_ede(pts, dev, CFG["site"]["name"]))
    else:
        try:
            import openpyxl
        except ImportError:
            raise ToolError("openpyxl is not installed; run setup again, or use format=csv.") from None
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Points"
        cols = ["name", "object", "description", "units", "commandable", "equip", "value", "tags"]
        ws.append(["Object Name", "Object ID", "Description", "Units", "Commandable", "Equipment", "Value", "Tags"])
        for p in pts:
            ws.append([p[c] if not isinstance(p[c], bool) else ("Yes" if p[c] else "") for c in cols])
        ws.freeze_panes = "A2"
        for col, width in zip("ABCDEFGH", (34, 10, 40, 18, 12, 14, 12, 40), strict=True):
            ws.column_dimensions[col].width = width
        path = out_dir / f"{stem}.xlsx"
        wb.save(path)
    return {"saved_to": str(path), "points": len(pts), "format": fmt}


def _snapshot_data(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
    identity = {k: v for k, v in (db.jl(row["value"]) if row else {}).items() if k != "read_ts"}
    pts = {}
    for r in conn.execute(
            "SELECT p.name, p.object_type, p.instance, p.commandable, c.value, c.value_text, s.priority_array, "
            "s.relinquish_default FROM points p LEFT JOIN current c ON c.point_id=p.id "
            "LEFT JOIN command_state s ON s.point_id=p.id WHERE p.present=1"):
        item: dict[str, Any] = {"object": db.short_id(r["object_type"], r["instance"])}
        if r["commandable"] or r["object_type"].endswith("-value"):
            item["value"] = r["value_text"] if r["value_text"] is not None else r["value"]
        if r["priority_array"] is not None:
            pa = db.jl(r["priority_array"]) or []
            item["slots"] = {str(i + 1): v for i, v in enumerate(pa) if v is not None}
            item["relinquish_default"] = db.jl(r["relinquish_default"])
        pts[r["name"]] = item
    return {"identity": identity, "points": pts}


@_tool(LOCAL_WRITE)
async def snapshot_settings(label: str, live: bool = True) -> dict:
    """Save a named snapshot of the controller: identity (instance, vendor, model, firmware, software) and every
    point with its object id, current value of writable/value objects, priority slots and relinquish default.
    Take one before a controller swap, firmware update or program download, then compare_settings after.
    live=true runs a fresh override sweep first so priority slots and relinquish defaults are current.
    """
    label = (label or "").strip()
    if not re.fullmatch(r"[\w .:-]{1,60}", label):
        raise ToolError("label: 1-60 letters, digits, spaces, . _ : -")
    if live:
        await _command("pa_sweep", timeout=_SLOW_TIMEOUT, pending_msg=_SLOW_PENDING)
    with closing(_conn()) as conn:
        data = _snapshot_data(conn)
        if not data["points"]:
            raise ToolError("No points stored yet; let the poller run a discovery first.")
        conn.execute("INSERT INTO settings_snapshots(label, ts, data) VALUES (?,?,?) ON CONFLICT(label) DO UPDATE "
                     "SET ts=excluded.ts, data=excluded.data", (label, db.now(), db.jd(data)))
        _audit(conn, "snapshot_settings", obj=label, new_value=f"{len(data['points'])} points", result="ok")
    return {"label": label, "points": len(data["points"]), "identity": data["identity"]}


@_tool(READ)
async def compare_settings(label: str, live: bool = True) -> dict:
    """Compare the controller now with a saved snapshot: identity changes (instance, firmware, model),
    points missing or new, and writable values, priority slots or relinquish defaults that changed.
    No label lists the saved snapshots.
    """
    with closing(_conn()) as conn:
        if not label:
            return {"snapshots": [{"label": r["label"], "at": _iso(r["ts"])}
                                  for r in conn.execute("SELECT label, ts FROM settings_snapshots ORDER BY ts DESC")]}
        row = conn.execute("SELECT * FROM settings_snapshots WHERE label=?", (label.strip(),)).fetchone()
    if row is None:
        raise ToolError(f"No snapshot called {label!r}. Call compare_settings with no label to list them.")
    warning = None
    if live:
        try:
            await _command("pa_sweep", timeout=_SLOW_TIMEOUT, pending_msg=_SLOW_PENDING)
        except ToolError as exc:
            warning = f"Live sweep not done ({exc}); compared with the last stored values."
    with closing(_conn()) as conn:
        now = _snapshot_data(conn)
    out = fieldtools.compare_snapshots(db.jl(row["data"]), now)
    out["snapshot"] = {"label": row["label"], "taken": _iso(row["ts"])}
    if warning:
        out["warning"] = warning
    return out


# ================================================================ reports
@_tool(LOCAL_WRITE)
def building_report(days: float = 7.0, save: bool = True) -> dict:
    """Building health report for the station: communication and station load, alarms, faults found by
    the fault rules, overrides and schedule changes, tagging coverage and commissioning results.

    Covers the last `days` days of stored data. save=true also writes it to reports/<station>/<date>.md.
    Returns the report as Markdown; show it to the user or turn it into a document.
    """
    from . import report

    if not 0.05 <= days <= 366:
        raise ToolError("days must be between 0.05 and 366.")
    md, path = report.run_for(STATIONS[CFG.station], days, save=save)
    return {"station": CFG.station, "days": days, "saved_to": str(path) if path else None, "markdown": md}


def main() -> None:
    """Run the MCP server on stdio."""
    mcp.run()


if __name__ == "__main__":
    main()

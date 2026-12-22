"""SQLite storage shared by the poller and the MCP server.

One file (data/bas.db) in WAL mode, so the always-on poller can write while the
MCP server reads. Times are stored as UTC epoch seconds.
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = 5

OBJ_SHORT = {
    "analog-input": "AI", "analog-output": "AO", "analog-value": "AV",
    "binary-input": "BI", "binary-output": "BO", "binary-value": "BV",
    "multi-state-input": "MSI", "multi-state-output": "MSO", "multi-state-value": "MSV",
}
SHORT_OBJ = {v: k for k, v in OBJ_SHORT.items()}

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

-- priority array / relinquish default / out-of-service of commandable points (override_sweep)
CREATE TABLE IF NOT EXISTS control_meta (
    kind TEXT NOT NULL,          -- 'loop' (a BACnet Loop object) or 'limits' (a point's intrinsic alarm settings)
    ref TEXT NOT NULL,           -- loop instance, or the point id
    data TEXT NOT NULL DEFAULT '{}',
    ts REAL,
    PRIMARY KEY (kind, ref)
);

CREATE TABLE IF NOT EXISTS command_state (
    point_id INTEGER PRIMARY KEY,
    priority_array TEXT, relinquish_default TEXT, out_of_service INTEGER, ts REAL
);

-- devices that answered Who-Is (network_scan)
CREATE TABLE IF NOT EXISTS network_devices (
    address TEXT NOT NULL, device_instance INTEGER NOT NULL,
    vendor_id INTEGER, name TEXT, vendor TEXT, model TEXT, software TEXT, firmware TEXT,
    first_seen REAL, last_seen REAL, seen INTEGER NOT NULL DEFAULT 0, missed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (address, device_instance)
);

-- changes in the station's identity: firmware, software, model, database revision (device_inventory)
CREATE TABLE IF NOT EXISTS device_changes (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, field TEXT NOT NULL, old TEXT, new TEXT
);

-- named snapshots of identity and writable values, for controller swaps (snapshot_settings)
CREATE TABLE IF NOT EXISTS settings_snapshots (
    label TEXT PRIMARY KEY, ts REAL NOT NULL, data TEXT NOT NULL
);

-- the points list an engineering tool says the station should have (import_points_list)
CREATE TABLE IF NOT EXISTS imported_points (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    object_type TEXT, instance INTEGER, device_instance INTEGER,
    description TEXT NOT NULL DEFAULT '', units TEXT NOT NULL DEFAULT '',
    settable INTEGER, extra TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS sites (
    id TEXT PRIMARY KEY, dis TEXT, tz TEXT, tags TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS equips (
    id TEXT PRIMARY KEY,
    site_id TEXT, dis TEXT, kind TEXT,
    tags TEXT NOT NULL DEFAULT '{}',
    brick_class TEXT,
    source TEXT,
    created_ts REAL, updated_ts REAL
);

CREATE TABLE IF NOT EXISTS points (
    id INTEGER PRIMARY KEY,
    object_type TEXT NOT NULL,
    instance INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    units TEXT NOT NULL DEFAULT '',
    commandable INTEGER NOT NULL DEFAULT 0,
    extra TEXT NOT NULL DEFAULT '{}',
    present INTEGER NOT NULL DEFAULT 1,
    first_seen REAL, last_seen REAL,
    deadband REAL,
    meta_hash TEXT,
    equip_id TEXT,
    tags TEXT NOT NULL DEFAULT '{}',
    tag_src TEXT NOT NULL DEFAULT '{}',
    brick_class TEXT,
    vbis TEXT,
    tag_status TEXT NOT NULL DEFAULT 'untagged',
    tag_confidence REAL,
    proposed TEXT,
    review_reason TEXT,
    exclude_reason TEXT,
    UNIQUE(object_type, instance)
);
CREATE INDEX IF NOT EXISTS points_name ON points(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS points_equip ON points(equip_id);

CREATE TABLE IF NOT EXISTS current (
    point_id INTEGER PRIMARY KEY,
    value REAL, value_text TEXT, status_flags TEXT, ts REAL, error TEXT
);

CREATE TABLE IF NOT EXISTS readings (
    point_id INTEGER NOT NULL, ts REAL NOT NULL, value REAL, status_flags TEXT
);
CREATE INDEX IF NOT EXISTS readings_pt_ts ON readings(point_id, ts);

CREATE TABLE IF NOT EXISTS readings_hourly (
    point_id INTEGER NOT NULL, hour_ts INTEGER NOT NULL,
    vmin REAL, vavg REAL, vmax REAL, n INTEGER,
    PRIMARY KEY (point_id, hour_ts)
);

CREATE TABLE IF NOT EXISTS commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    point_id INTEGER,
    value REAL,
    priority INTEGER,
    reason TEXT,
    requested_ts REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    started_ts REAL, completed_ts REAL,
    result TEXT, error_kind TEXT, error TEXT
);
CREATE INDEX IF NOT EXISTS commands_status ON commands(status);
CREATE INDEX IF NOT EXISTS commands_completed ON commands(completed_ts);

CREATE TABLE IF NOT EXISTS pending_overrides (
    token TEXT PRIMARY KEY,
    point_id INTEGER NOT NULL, value REAL NOT NULL, reason TEXT,
    created_ts REAL, expires_ts REAL, used_ts REAL, preview TEXT
);

CREATE TABLE IF NOT EXISTS active_overrides (
    point_id INTEGER PRIMARY KEY,
    value REAL, priority INTEGER, reason TEXT, set_ts REAL, command_id INTEGER
);

CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL, actor TEXT, event TEXT NOT NULL, object TEXT,
    old_value TEXT, new_value TEXT, priority INTEGER, reason TEXT,
    result TEXT, detail TEXT
);
CREATE INDEX IF NOT EXISTS audit_object ON audit(object COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS poller_status (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    pid INTEGER, started_ts REAL, heartbeat_ts REAL,
    last_poll_ts REAL, last_poll_ms REAL, points_polled INTEGER,
    device_online INTEGER, last_error TEXT, last_discovery_ts REAL,
    local_address TEXT, jace_address TEXT, device_instance INTEGER
);

CREATE TABLE IF NOT EXISTS abbrev (
    token TEXT PRIMARY KEY, expansion TEXT NOT NULL, source TEXT
);

CREATE TABLE IF NOT EXISTS niagara_tags (
    point_id INTEGER PRIMARY KEY,
    ord TEXT, tags TEXT NOT NULL DEFAULT '{}', match TEXT, imported_ts REAL
);

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    brick_class TEXT,
    point_id INTEGER,
    equip_id TEXT,
    source TEXT, sheet TEXT,
    status TEXT NOT NULL DEFAULT 'proposed',
    confidence REAL,
    attrs TEXT NOT NULL DEFAULT '{}',
    created_ts REAL
);
CREATE INDEX IF NOT EXISTS entities_kind ON entities(kind);

CREATE TABLE IF NOT EXISTS relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT NOT NULL, predicate TEXT NOT NULL, object TEXT NOT NULL,
    source TEXT, sheet TEXT,
    status TEXT NOT NULL DEFAULT 'proposed',
    confidence REAL, note TEXT, created_ts REAL,
    UNIQUE(subject, predicate, object)
);
CREATE INDEX IF NOT EXISTS relations_subject ON relations(subject, predicate);
CREATE INDEX IF NOT EXISTS relations_object ON relations(object, predicate);

-- Station histories: Niagara histories exported as BACnet Trend Log objects.
CREATE TABLE IF NOT EXISTS trendlogs (
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    ref TEXT NOT NULL DEFAULT '{}',      -- log-device-object-property, when the station fills it
    point_id INTEGER,                    -- the point this history belongs to (NULL = not linked)
    link_src TEXT,                       -- reference | name | name-partial | manual
    present INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER,
    record_count INTEGER, total_record_count INTEGER, buffer_size INTEGER, log_interval_s REAL,
    first_seen REAL, last_seen REAL,
    last_local TEXT,                     -- station-local stamp of the newest stored record, as received
    last_ts REAL,
    last_sync_ts REAL, sync_state TEXT, last_error TEXT
);

CREATE TABLE IF NOT EXISTS station_history (
    log_id INTEGER NOT NULL, ts REAL NOT NULL, value REAL, flags TEXT,
    PRIMARY KEY (log_id, ts)
) WITHOUT ROWID;

-- Alarms: one row per spell of a point being in alarm or in fault, from its status flags.
CREATE TABLE IF NOT EXISTS alarms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    point_id INTEGER NOT NULL,
    kind TEXT NOT NULL,                  -- in-alarm | fault
    start_ts REAL NOT NULL,
    end_ts REAL,                         -- NULL while still active
    start_value REAL, end_value REAL,
    event_state TEXT                     -- the point's event-state when the alarm began, if readable
);
CREATE INDEX IF NOT EXISTS alarms_open ON alarms(end_ts);
CREATE INDEX IF NOT EXISTS alarms_point ON alarms(point_id, start_ts);

-- BACnet Schedule objects in the export table.
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY,
    instance INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    present_value TEXT,                  -- JSON {type, value}
    schedule_default TEXT,               -- JSON {type, value}
    weekly TEXT,                         -- JSON: 7 days, Monday first, each [{time, type, value}]
    exceptions INTEGER,                  -- number of exception-schedule entries (NULL = not readable)
    refs TEXT NOT NULL DEFAULT '[]',     -- objects the schedule writes, as short ids
    present INTEGER NOT NULL DEFAULT 1,
    read_ts REAL, error TEXT
);

CREATE TABLE IF NOT EXISTS pending_exception_changes (
    token TEXT PRIMARY KEY,
    schedule_id INTEGER NOT NULL,
    action TEXT NOT NULL,                -- add | remove
    idx INTEGER,                         -- the entry removed (remove only)
    entry TEXT,                          -- the entry added, or the one being removed, as previewed
    base_exceptions TEXT NOT NULL,       -- the exception list the preview was built from
    reason TEXT, created_ts REAL, expires_ts REAL, used_ts REAL, preview TEXT
);

CREATE TABLE IF NOT EXISTS pending_schedule_changes (
    token TEXT PRIMARY KEY,
    schedule_id INTEGER NOT NULL,
    day INTEGER NOT NULL,                -- 0 = Monday
    periods TEXT NOT NULL,               -- JSON [{time, type, value}]
    base_weekly TEXT NOT NULL,           -- the weekly schedule the preview was built from
    reason TEXT, created_ts REAL, expires_ts REAL, used_ts REAL, preview TEXT
);
"""

# columns added after the first release: (table, column, declaration)
MIGRATIONS = [
    ("commands", "payload", "TEXT"),
    ("schedules", "exception_list", "TEXT"),        # JSON: exception-schedule entries (see schedules.py)
    ("alarms", "flaps", "INTEGER NOT NULL DEFAULT 0"),  # times it cleared and came back straight away
    ("pending_overrides", "release_after_s", "REAL"),   # how long the override stays; NULL = until released
    ("active_overrides", "release_ts", "REAL"),         # when the poller releases it; NULL = never
    ("network_devices", "firmware", "TEXT"),        # firmware-revision (vendor version rules key on it)
]


def now() -> float:
    return time.time()


def iso(ts: float | None, tz=None) -> str | None:
    """Epoch seconds -> ISO string in the given tzinfo (local time if None)."""
    if ts is None:
        return None
    dt = datetime.fromtimestamp(float(ts), tz=timezone.utc).astimezone(tz)
    return dt.isoformat(timespec="seconds")


def jd(obj: Any) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, default=str)


# Shown wherever "0 points" would otherwise be the whole story. Source: Niagara 4 BACnet Guide shipped with
# Niagara 4.15 (docBacnet), topic "Limits imposed by the BACnet licenses": with the licence's export attribute false
# only the Device object is exported and every descriptor goes into fault, Fault Cause "Server capability not licensed".
NO_EXPORT_MESSAGE = (
    "The station exports only its Device object: its object list holds no points, histories or schedules. If the "
    "Export Table in Workbench has points in it, the station's BACnet licence most likely has its `export` attribute "
    "set to false (the descriptors then show fault, Fault Cause \"Server capability not licensed\"): get a licence "
    "with BACnet export enabled and restart the station. If the table is simply empty, add the points in Workbench. "
    "See the README troubleshooting table, then run refresh_points."
)


def export_warning(conn: sqlite3.Connection) -> str | None:
    """NO_EXPORT_MESSAGE when the last discovery found nothing but the Device object, else None."""
    row = conn.execute("SELECT value FROM meta WHERE key='export_state'").fetchone()
    return NO_EXPORT_MESSAGE if row is not None and jl(row["value"]).get("only_device") else None


def jl(text: str | None, default: Any = None) -> Any:
    if text is None or text == "":
        return {} if default is None else default
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return {} if default is None else default


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init(conn: sqlite3.Connection, cfg=None) -> None:
    conn.executescript(SCHEMA)
    for table, column, decl in MIGRATIONS:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
            except sqlite3.OperationalError as exc:  # another process added it first
                if "duplicate column" not in str(exc).lower():
                    raise
    conn.execute("UPDATE meta SET value=? WHERE key='schema_version' AND CAST(value AS INTEGER) < ?",
                 (str(SCHEMA_VERSION), SCHEMA_VERSION))
    conn.execute(
        "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),)
    )
    conn.execute("INSERT OR IGNORE INTO poller_status(id) VALUES (1)")
    if cfg is not None:
        site = cfg["site"]
        conn.execute(
            "INSERT INTO sites(id, dis, tz, tags) VALUES (?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET dis=excluded.dis, tz=excluded.tz",
            (site["id"], site["name"], site["tz"], jd({"site": True})),
        )


class transaction:
    """`with transaction(conn):` -> BEGIN IMMEDIATE ... COMMIT / ROLLBACK."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def __enter__(self):
        self.conn.execute("BEGIN IMMEDIATE")
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.conn.execute("COMMIT")
        else:
            self.conn.execute("ROLLBACK")
        return False


# ------------------------------------------------------------------ points
def short_id(object_type: str, instance: int) -> str:
    return f"{OBJ_SHORT.get(object_type, object_type)}:{instance}"


_OBJ_REF = re.compile(r"^\s*([A-Za-z][A-Za-z\- ]*?)\s*[:,#]?\s*(\d+)\s*$")


def parse_object_ref(ref: str) -> tuple[str, int] | None:
    """'AV:10', 'AV10', 'analogValue:10', 'analog-value,10' -> ('analog-value', 10)."""
    m = _OBJ_REF.match(ref or "")
    if not m:
        return None
    raw, inst = m.group(1).strip(), int(m.group(2))
    if raw.upper() in SHORT_OBJ:
        return SHORT_OBJ[raw.upper()], inst
    hyphen = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", raw).replace(" ", "-").replace("_", "-").lower()
    hyphen = hyphen.replace("multistate", "multi-state")
    if hyphen in OBJ_SHORT:
        return hyphen, inst
    return None


class PointNotFound(LookupError):
    pass


def resolve_point(conn: sqlite3.Connection, ref: Any) -> sqlite3.Row:
    """Find one point by name, short id ('AV:10') or database id ('#12')."""
    if isinstance(ref, int):
        row = conn.execute("SELECT * FROM points WHERE id=?", (ref,)).fetchone()
        if row:
            return row
        raise PointNotFound(f"No point with id {ref}.")
    text = str(ref or "").strip()
    if not text:
        raise PointNotFound("No point given.")
    if text.startswith("#") and text[1:].isdigit():
        row = conn.execute("SELECT * FROM points WHERE id=?", (int(text[1:]),)).fetchone()
        if row:
            return row
        raise PointNotFound(f"No point with id {text}.")
    rows = conn.execute(
        "SELECT * FROM points WHERE name = ? COLLATE NOCASE ORDER BY present DESC", (text,)
    ).fetchall()
    if len(rows) == 1 or (rows and rows[0]["present"] and not rows[1]["present"]):
        return rows[0]
    if len(rows) > 1:
        ids = ", ".join(short_id(r["object_type"], r["instance"]) for r in rows)
        raise PointNotFound(
            f"{len(rows)} objects are named {text!r} ({ids}). Use the object id instead, e.g. {ids.split(', ')[0]}."
        )
    parsed = parse_object_ref(text)
    if parsed:
        row = conn.execute(
            "SELECT * FROM points WHERE object_type=? AND instance=?", parsed
        ).fetchone()
        if row:
            return row
    names = [r["name"] for r in conn.execute("SELECT name FROM points WHERE present=1")]
    close = difflib.get_close_matches(text, names, n=4, cutoff=0.6)
    if not close:
        low = text.lower()
        close = [n for n in names if low in n.lower()][:4]
    hint = f" Did you mean: {', '.join(close)}?" if close else " Use list_points to see what is exported."
    raise PointNotFound(f"No exported point named {text!r}.{hint}")


def point_public(row: sqlite3.Row) -> dict:
    """The fields of a point that are useful to show."""
    return {
        "name": row["name"],
        "object": short_id(row["object_type"], row["instance"]),
        "description": row["description"] or None,
        "units": row["units"] or None,
        "commandable": bool(row["commandable"]),
        "equip": row["equip_id"],
    }


# ------------------------------------------------------------------- audit
def audit(
    conn: sqlite3.Connection,
    event: str,
    *,
    actor: str = "mcp",
    obj: str | None = None,
    old_value: Any = None,
    new_value: Any = None,
    priority: int | None = None,
    reason: str | None = None,
    result: str | None = None,
    detail: Any = None,
    log_path: Path | None = None,
) -> None:
    ts = now()
    conn.execute(
        "INSERT INTO audit(ts, actor, event, object, old_value, new_value, priority, reason, result, detail) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            ts, actor, event, obj,
            None if old_value is None else str(old_value),
            None if new_value is None else str(new_value),
            priority, reason, result,
            None if detail is None else jd(detail),
        ),
    )
    if log_path is not None:
        line = {
            "ts": iso(ts), "actor": actor, "event": event, "object": obj,
            "old_value": old_value, "new_value": new_value, "priority": priority,
            "reason": reason, "result": result, "detail": detail,
        }
        try:
            Path(log_path).parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(line, default=str) + "\n")
        except OSError:
            pass  # the database row is the record; the flat file is a convenience copy


# ---------------------------------------------------------------- commands
def enqueue_command(
    conn: sqlite3.Connection,
    kind: str,
    point_id: int | None = None,
    value: float | None = None,
    priority: int | None = None,
    reason: str | None = None,
    payload: dict | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO commands(kind, point_id, value, priority, reason, requested_ts, payload) VALUES (?,?,?,?,?,?,?)",
        (kind, point_id, value, priority, reason, now(), None if payload is None else jd(payload)),
    )
    return int(cur.lastrowid)


def get_command(conn: sqlite3.Connection, command_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()


def poller_state(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM poller_status WHERE id=1").fetchone()
    d = dict(row) if row else {}
    hb = d.get("heartbeat_ts")
    d["heartbeat_age_s"] = None if hb is None else round(now() - hb, 1)
    return d


def chunks(items: Iterable, size: int):
    items = list(items)
    for i in range(0, len(items), size):
        yield items[i : i + size]

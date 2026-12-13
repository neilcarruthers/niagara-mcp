"""Station history helpers: the pure logic behind BACnet Trend Log sync.

A Niagara history exported through the Export Table shows up on BACnet as a
Trend Log object. The poller reads its log buffer and stores the records in
station_history. Nothing in this module touches the network or the database
connection of another process, so all of it can be unit tested.

Trend log timestamps are the station's local wall-clock time with no zone.
They are converted to UTC with site.tz from config.yaml, which must be the
station's time zone.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Sequence

# (year, month, day, hour, minute, second, hundredths) in station local time
LocalStamp = tuple[int, int, int, int, int, int, int]

# Name endings people add to a history's BACnet object name. Stripped before a
# trend log is matched to a point by name.
NAME_SUFFIXES = ("trendlog", "history", "trend", "hist", "log", "tl")


def site_tz(cfg) -> Any:
    """tzinfo for the station (None = this laptop's local zone)."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(cfg["site"]["tz"])
    except Exception:
        return None


# ------------------------------------------------------------------- time
def stamp_text(stamp: LocalStamp) -> str:
    y, mo, d, h, mi, s, hs = stamp
    return f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}.{hs:02d}"


def parse_stamp(text: str | None) -> LocalStamp | None:
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\.(\d\d)", text or "")
    return tuple(int(g) for g in m.groups()) if m else None  # type: ignore[return-value]


def _aware(stamp: LocalStamp, tz, fold: int) -> datetime:
    y, mo, d, h, mi, s, hs = stamp
    dt = datetime(y, mo, d, h, mi, s, hs * 10000, fold=fold)
    return dt.replace(tzinfo=tz) if tz is not None else dt.astimezone()


def to_epoch(stamp: LocalStamp, tz, after: float | None = None) -> float | None:
    """Station local time -> UTC epoch seconds.

    The hour that repeats when clocks go back is ambiguous. Records arrive in
    time order, so a stamp that would land before the previous record (`after`)
    is taken as the second pass through that hour.
    """
    try:
        first = _aware(stamp, tz, 0).timestamp()
        second = _aware(stamp, tz, 1).timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    if second != first and after is not None and first < after:
        return second
    return first


def from_epoch(ts: float, tz) -> LocalStamp:
    """UTC epoch seconds -> station local stamp (hundredths rounded down)."""
    dt = datetime.fromtimestamp(float(ts), tz=timezone.utc)
    dt = dt.astimezone(tz) if tz is not None else dt.astimezone()
    return (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond // 10000)


def add_hours_floor(stamp: LocalStamp, hours: int = 1) -> LocalStamp:
    """Top of the hour `hours` after the stamp. Used to step past a repeated hour."""
    y, mo, d, h, *_ = stamp
    dt = datetime(y, mo, d, h) + timedelta(hours=hours)
    return (dt.year, dt.month, dt.day, dt.hour, 0, 0, 0)


def convert_page(records: Sequence[tuple], tz, last_ts: float | None) -> tuple[list[tuple], float | None]:
    """Turn one ReadRange page into rows that are newer than what is stored.

    records: (stamp, value, flags, kind) in the order the station sent them.
    Returns ([(ts, value, flags, kind, stamp)], newest ts). Rows at or before
    last_ts are dropped: a station repeats the boundary record whenever its own
    clock resolution is finer than BACnet's hundredths of a second.
    """
    rows: list[tuple] = []
    prev = last_ts
    for stamp, value, flags, kind in records:
        if stamp is None:
            continue
        ts = to_epoch(stamp, tz, prev)
        if ts is None:
            continue
        if last_ts is not None and ts <= last_ts:
            continue
        rows.append((ts, value, flags, kind, stamp))
        prev = ts if prev is None else max(prev, ts)
    return rows, (max(r[0] for r in rows) if rows else last_ts)


# ---------------------------------------------------------------- linking
def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def base_name(log_name: str) -> str:
    """'/MyStation/RTU1_SpaceTemp_History' -> 'RTU1_SpaceTemp'."""
    name = (log_name or "").strip().replace("\\", "/").rstrip("/")
    name = name.rsplit("/", 1)[-1]
    low = name.lower()
    for suffix in NAME_SUFFIXES:
        for sep in ("_", "-", " ", "."):
            if low.endswith(sep + suffix) and len(name) > len(suffix) + 1:
                return name[: -(len(suffix) + 1)]
    return name


def match_point(log_name: str, points: Iterable[tuple[int, str]]) -> tuple[int, str] | None:
    """Find the point a trend log belongs to by name.

    Returns (point_id, 'name') for an exact match on the cleaned-up names, or
    (point_id, 'name-partial') when exactly one point name ends with the history
    name (a history called 'SpaceTemp' and a single point 'RTU1_SpaceTemp').
    """
    points = list(points)
    full, base = norm(log_name.rsplit("/", 1)[-1]), norm(base_name(log_name))
    for key in dict.fromkeys((full, base)):
        if not key:
            continue
        hits = [pid for pid, name in points if norm(name) == key]
        if len(hits) == 1:
            return hits[0], "name"
        if len(hits) > 1:
            return None
    if len(base) >= 6:
        hits = [pid for pid, name in points if norm(name).endswith(base) or base.endswith(norm(name)) and len(norm(name)) >= 6]
        if len(hits) == 1:
            return hits[0], "name-partial"
    return None


def link_all(conn, device_instance: int | None = None) -> dict:
    """Link every trend log to its point. Manual links are left alone."""
    from . import db

    points = [(r["id"], r["name"]) for r in conn.execute("SELECT id, name FROM points WHERE present=1")]
    linked = unlinked = 0
    for log in conn.execute("SELECT * FROM trendlogs WHERE present=1").fetchall():
        if log["link_src"] == "manual":
            linked += 1 if log["point_id"] else 0
            unlinked += 0 if log["point_id"] else 1
            continue
        point_id, how = None, None
        ref = db.jl(log["ref"])
        if ref.get("type") and (ref.get("device") in (None, device_instance) or device_instance is None):
            row = conn.execute("SELECT id FROM points WHERE object_type=? AND instance=? AND present=1",
                               (ref["type"], ref["instance"])).fetchone()
            if row:
                point_id, how = row["id"], "reference"
        if point_id is None:
            hit = match_point(log["name"], points)
            if hit:
                point_id, how = hit
        if (point_id, how) != (log["point_id"], log["link_src"]):
            conn.execute("UPDATE trendlogs SET point_id=?, link_src=? WHERE id=?", (point_id, how, log["id"]))
        linked += 1 if point_id else 0
        unlinked += 0 if point_id else 1
    return {"linked": linked, "unlinked": unlinked}


def resolve_log(conn, ref: str):
    """Find one trend log by name, 'TL:3', base name, or the name of its linked point."""
    text = str(ref or "").strip()
    if not text:
        return None
    m = re.fullmatch(r"(?i)\s*(?:tl|trend-?log)\s*[:,#]?\s*(\d+)\s*", text)
    if m:
        return conn.execute("SELECT * FROM trendlogs WHERE instance=?", (int(m.group(1)),)).fetchone()
    rows = conn.execute("SELECT * FROM trendlogs ORDER BY present DESC, id").fetchall()
    for test in (lambda r: r["name"].lower() == text.lower(),
                 lambda r: norm(r["name"].rsplit("/", 1)[-1]) == norm(text),
                 lambda r: norm(base_name(r["name"])) == norm(text)):
        hits = [r for r in rows if test(r)]
        if len(hits) == 1 or (hits and hits[0]["present"] and not hits[1]["present"]):
            return hits[0]
    return None


# ----------------------------------------------------------------- rollup
def hourly(rows: Sequence[tuple[float, float | None]], t0: float, t1: float,
           carry: float | None = None) -> list[list]:
    """Time-weighted min/avg/max per clock hour from (ts, value) rows in time order.

    carry is the last value before t0, so an hour that starts between samples
    is weighted from its first second. Hours with nothing to go on are left out.
    """
    out: list[list] = []
    samples = [(ts, v) for ts, v in rows if v is not None]
    hour = int(t0 // 3600) * 3600
    idx = 0
    last = carry
    while hour < t1:
        end = hour + 3600
        inside: list[tuple[float, float]] = []
        while idx < len(samples) and samples[idx][0] < end:
            if samples[idx][0] >= hour:
                inside.append(samples[idx])
            else:
                last = samples[idx][1]
            idx += 1
        points = ([(float(hour), last)] if last is not None else []) + inside
        stop = min(end, t1)  # the hour still in progress is weighted up to t1 only
        if points and stop > points[0][0]:
            area = 0.0
            for i, (ts, v) in enumerate(points):
                nxt = points[i + 1][0] if i + 1 < len(points) else stop
                area += v * (nxt - ts)
            span = stop - points[0][0]
            values = [v for _, v in points]
            out.append([hour, min(values), area / span if span > 0 else values[-1], max(values), len(inside)])
            last = points[-1][1]
        hour = end
    return out

"""Weekly schedules: the plain-data form shared by the poller, the server and the tests.

A weekly schedule is 7 days, Monday first. Each day is a list of entries
{"time": "07:00", "type": "enumerated", "value": 1}, sorted by time. At each time
the schedule's output changes to the value; "null" entries hand control back to
the schedule default. Types follow the BACnet primitive the station uses:
real, enumerated, boolean, unsigned, signed, null.

Nothing here talks BACnet; bacnet_client.py converts to and from the wire.
"""

from __future__ import annotations

import math
import re
from typing import Any

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DAY_ALIASES = {d[:3]: i for i, d in enumerate(DAYS)} | {d: i for i, d in enumerate(DAYS)} | {
    "tues": 1, "thur": 3, "thurs": 3,
}
TYPES = ("real", "enumerated", "boolean", "unsigned", "signed", "null")
ON_WORDS = {"active", "on", "occupied", "occ", "true", "yes", "start", "enable", "enabled"}
OFF_WORDS = {"inactive", "off", "unoccupied", "unocc", "false", "no", "stop", "disable", "disabled"}


class ScheduleError(ValueError):
    """A schedule change that cannot be made, with a message for the operator."""


def parse_day(day: Any) -> int:
    """'Monday', 'mon', 0..6 (0 = Monday) -> day index."""
    if isinstance(day, int) and not isinstance(day, bool):
        if 0 <= day <= 6:
            return day
        raise ScheduleError("Day numbers run 0 (Monday) to 6 (Sunday).")
    key = str(day or "").strip().lower()
    if key in DAY_ALIASES:
        return DAY_ALIASES[key]
    raise ScheduleError(f"Unknown day {day!r}. Use a weekday name such as 'Monday'.")


def parse_time(text: Any) -> str:
    """'7:00', '07:00', '0700', '7:00 pm', '19:30:00' -> 'HH:MM' (or 'HH:MM:SS' when seconds given)."""
    t = str(text or "").strip().lower().replace(".", ":")
    m = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        raise ScheduleError(f"Could not read the time {text!r}. Use 24-hour HH:MM, for example 07:30 or 18:00.")
    h, mi, s, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3), m.group(4)
    if ampm:
        if not 1 <= h <= 12:
            raise ScheduleError(f"{text!r} is not a valid 12-hour time.")
        h = h % 12 + (12 if ampm == "pm" else 0)
    if h > 23 or mi > 59 or (s is not None and int(s) > 59):
        raise ScheduleError(f"{text!r} is not a valid time of day.")
    return f"{h:02d}:{mi:02d}" + (f":{int(s):02d}" if s is not None and int(s) else "")


def time_key(text: str) -> tuple[int, int, int, int]:
    """'HH:MM', 'HH:MM:SS' or 'HH:MM:SS.hh' -> (h, m, s, hundredths)."""
    hms, _, hs = str(text).partition(".")
    parts = [int(p) for p in hms.split(":")] + [0, 0]
    return parts[0], parts[1], parts[2], int(hs or 0)


def value_type(weekly: list[list[dict]], default: dict | None) -> str | None:
    """The value type a schedule uses: the first non-null entry, else its default."""
    for day in weekly or []:
        for e in day:
            if e.get("type") not in (None, "null"):
                return e["type"]
    if default and default.get("type") not in (None, "null"):
        return default["type"]
    return None


MAX_ENUM_STATE = 255


def _limits(limits: dict | list | None) -> tuple[list | None, float | None, float | None]:
    """writes.schedules entry ({values: [...]} and/or {min, max}), or a bare list of values."""
    if limits is None:
        return None, None, None
    if isinstance(limits, list):
        return limits, None, None
    lo, hi = limits.get("min"), limits.get("max")
    return limits.get("values"), (None if lo is None else float(lo)), (None if hi is None else float(hi))


def coerce(value: Any, vtype: str | None, limits: dict | list | None = None) -> tuple[str, Any]:
    """User value -> (type, value) matching the schedule's own type, inside the schedule's limits.

    limits is the schedule's writes.schedules entry. Numeric schedules (real, unsigned, signed)
    must have values or min/max there, the way analog overrides need limits.
    """
    allowed, lo, hi = _limits(limits)
    if value is None or (isinstance(value, str) and value.strip().lower() in ("null", "none", "default", "release")):
        return "null", None
    if vtype is None:
        raise ScheduleError(
            "This schedule has no entries or default to show what kind of value it holds, so a new value "
            "cannot be typed safely. Add the first entry in Workbench."
        )
    text = str(value).strip().lower() if isinstance(value, str) else None
    if vtype in ("real", "unsigned", "signed") and allowed is None and (lo is None or hi is None):
        raise ScheduleError("This schedule holds numbers, so writes.schedules needs values or min and max for it "
                            "in config.yaml before it can be edited.")
    if vtype == "real":
        try:
            out: Any = float(value)
        except (TypeError, ValueError):
            raise ScheduleError(f"This schedule holds numbers; {value!r} is not a number.") from None
        if not math.isfinite(out):
            raise ScheduleError(f"{value!r} is not a usable number.")
    elif vtype in ("enumerated", "unsigned", "signed"):
        if text in ON_WORDS:
            out = 1
        elif text in OFF_WORDS:
            out = 0
        elif isinstance(value, bool):
            out = int(value)
        else:
            try:
                f = float(value)
                if not math.isfinite(f):
                    raise ValueError
                whole = int(f)
            except (TypeError, ValueError, OverflowError):
                raise ScheduleError(f"This schedule holds states or whole numbers; {value!r} is neither.") from None
            if f != whole or (vtype != "signed" and f < 0):
                raise ScheduleError(f"This schedule holds whole numbers; {value!r} is not one.")
            if vtype == "enumerated" and whole > MAX_ENUM_STATE:
                raise ScheduleError(f"{value!r} is not a plausible state number.")
            out = whole
    elif vtype == "boolean":
        if isinstance(value, bool):
            out = value
        elif text in ON_WORDS or text == "1":
            out = True
        elif text in OFF_WORDS or text == "0":
            out = False
        else:
            raise ScheduleError(f"This schedule holds on/off values; {value!r} is not one.")
    else:
        raise ScheduleError(f"Schedules of type {vtype!r} cannot be edited here.")
    if vtype != "boolean" and (lo is not None or hi is not None) and not (
            (lo is None or float(out) >= lo) and (hi is None or float(out) <= hi)):
        raise ScheduleError(f"{value!r} is outside the limits set for this schedule ({lo:g} to {hi:g}).")
    if allowed is not None:
        ok = {str(a).strip().lower() for a in allowed}
        shown = str(out).lower()
        if shown not in ok and not (vtype == "real" and any(_num_eq(out, a) for a in allowed)):
            raise ScheduleError(f"{value!r} is not one of the values allowed for this schedule: {allowed}.")
    return vtype, out


def _num_eq(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return False


def build_day(periods: list, vtype: str | None, allowed: dict | list | None, max_periods: int) -> list[dict]:
    """[{time, value}, ...] from the user -> validated, sorted entries for one day."""
    if not isinstance(periods, list):
        raise ScheduleError("periods must be a list of {time, value} entries (an empty list clears the day).")
    if len(periods) > max_periods:
        raise ScheduleError(f"At most {max_periods} entries per day can be written here; {len(periods)} were given.")
    out: list[dict] = []
    seen: set[str] = set()
    for p in periods:
        if not isinstance(p, dict) or "time" not in p:
            raise ScheduleError("Each entry needs a time and a value, like {\"time\": \"07:00\", \"value\": \"on\"}.")
        t = parse_time(p["time"])
        if t in seen:
            raise ScheduleError(f"Two entries at {t}. Give each time once.")
        seen.add(t)
        typ, val = coerce(p.get("value"), vtype, allowed)
        out.append({"time": t, "type": typ, "value": val})
    out.sort(key=lambda e: time_key(e["time"]))
    return out


def same_day(a: list[dict], b: list[dict]) -> bool:
    """Two days hold the same entries (times compared to the second, values by type)."""
    if len(a) != len(b):
        return False
    for x, y in zip(a, b, strict=True):
        if time_key(x["time"]) != time_key(y["time"]):
            return False
        if (x.get("type") == "null") != (y.get("type") == "null"):
            return False
        if x.get("type") != y.get("type"):
            return False
        if x.get("type") == "real" or y.get("type") == "real":
            if not _num_eq(x.get("value"), y.get("value")):
                return False
        elif str(x.get("value")).lower() != str(y.get("value")).lower():
            return False
    return True


def same_week(a: list[list[dict]], b: list[list[dict]]) -> bool:
    return len(a) == len(b) == 7 and all(same_day(x, y) for x, y in zip(a, b, strict=True))


def describe_value(entry: dict, labels: dict | None = None) -> str:
    if entry.get("type") == "null":
        return "release to default"
    v = entry.get("value")
    if labels and str(v) in labels:
        return f"{labels[str(v)]} ({v})"
    return str(v)


def describe_day(day: list[dict], labels: dict | None = None) -> str:
    if not day:
        return "no changes (holds the last value / default)"
    return ", ".join(f"{e['time']} -> {describe_value(e, labels)}" for e in day)


def pretty_week(weekly: list[list[dict]], labels: dict | None = None) -> dict[str, str]:
    return {DAYS[i].capitalize(): describe_day(d, labels) for i, d in enumerate(weekly or [])}


def value_at(weekly: list[list[dict]], default: dict | None, day: int, hhmm: str) -> dict | None:
    """What the weekly part of a schedule gives at a day and time (ignores exceptions)."""
    key = time_key(hhmm)
    current = None
    for e in weekly[day]:
        if time_key(e["time"]) <= key:
            current = e
    if current is None or current.get("type") == "null":
        return default
    return current


# ------------------------------------------------------------ exceptions
# An exception-schedule entry (BACnet SpecialEvent) in plain form:
#   {"kind": "date", "date": "2026-12-25"}              one day ("*-12-25" = every year)
#   {"kind": "date_range", "start": "2026-12-24", "end": "2027-01-02"}
#   {"kind": "weekday_pattern", "pattern": "..."}        read only
#   {"kind": "calendar", "calendar": "calendar:1"}       read only
# plus "priority" (1 = highest, 16 = lowest) and "periods" ([{time, type, value}], like a day).
MAX_EXCEPTIONS = 64


def parse_date(text: Any, allow_any_year: bool = True) -> str:
    """'2026-12-25', 'Dec 25 2026', '*-12-25' (every year) -> 'YYYY-MM-DD' or '*-MM-DD'."""
    from datetime import date, datetime

    t = str(text or "").strip()
    m = re.fullmatch(r"\*-(\d{1,2})-(\d{1,2})", t)
    if m:
        if not allow_any_year:
            raise ScheduleError("Give a full date (YYYY-MM-DD) here.")
        mo, d = int(m.group(1)), int(m.group(2))
        try:
            date(2024, mo, d)  # a leap year, so Feb 29 is allowed as a yearly date
        except ValueError:
            raise ScheduleError(f"{text!r} is not a valid month and day.") from None
        return f"*-{mo:02d}-{d:02d}"
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y"):
        try:
            dt = datetime.strptime(t.replace(",", ""), fmt).date()
        except ValueError:
            continue
        # BACnet dates carry the year as one byte from 1900; 2155 would read as "any year"
        if not 1990 <= dt.year <= 2150:
            raise ScheduleError(f"{text!r}: give a year between 1990 and 2150.")
        return dt.isoformat()
    raise ScheduleError(f"Could not read the date {text!r}. Use YYYY-MM-DD (or *-MM-DD for every year).")


def date_key(text: str) -> tuple[int, int, int]:
    y, m, d = text.split("-")
    return (0 if y == "*" else int(y), int(m), int(d))


def build_exception(date: Any, end_date: Any, periods: list, priority: Any, vtype: str | None,
                    limits: dict | list | None, max_periods: int) -> dict:
    """A new date or date-range exception from the user's input, validated."""
    if isinstance(priority, bool) or (isinstance(priority, float) and not priority.is_integer()):
        raise ScheduleError("priority must be a whole number from 1 (highest) to 16 (lowest).")
    try:
        prio = int(str(priority).strip()) if isinstance(priority, str) else int(priority)
    except (TypeError, ValueError):
        raise ScheduleError("priority must be a whole number from 1 (highest) to 16 (lowest).") from None
    if not 1 <= prio <= 16:
        raise ScheduleError("priority must be from 1 (highest) to 16 (lowest).")
    start = parse_date(date)
    day = build_day(periods, vtype, limits, max_periods)
    if not day:
        raise ScheduleError("An exception needs at least one time and value, e.g. [{\"time\": \"00:00\", \"value\": \"off\"}].")
    if end_date in (None, "") or parse_date(end_date) == start:
        return {"kind": "date", "date": start, "priority": prio, "periods": day}
    end = parse_date(end_date, allow_any_year=False)
    if start.startswith("*"):
        raise ScheduleError("A date range needs full dates (YYYY-MM-DD) at both ends.")
    if date_key(end) < date_key(start):
        raise ScheduleError("The end date is before the start date.")
    return {"kind": "date_range", "start": start, "end": end, "priority": prio, "periods": day}


_WEEKDAY_SUFFIX = re.compile(r"(\d{4}-\d{2}-\d{2}) \((?:mon|tue|wed|thu|fri|sat|sun)\)")


def _plain_date(text: Any) -> Any:
    """'2012-11-18 (sun)' -> '2012-11-18'. The weekday of a fully given date adds nothing, and devices differ in
    whether they fill it in (a real device's exceptions come back with it; a date written without it may not).
    A weekday on a partly wildcarded date ('*-*-* (mon)') is a real restriction and is kept."""
    m = _WEEKDAY_SUFFIX.fullmatch(text) if isinstance(text, str) else None
    return m.group(1) if m else text


def same_exception(a: dict, b: dict) -> bool:
    keys = ("kind", "date", "start", "end", "pattern", "calendar", "priority")
    return (all(_plain_date(a.get(k)) == _plain_date(b.get(k)) for k in keys)
            and same_day(a.get("periods") or [], b.get("periods") or []))


def same_exceptions(a: list[dict], b: list[dict]) -> bool:
    return len(a) == len(b) and all(same_exception(x, y) for x, y in zip(a, b, strict=True))


def describe_when(e: dict) -> str:
    kind = e.get("kind")
    if kind == "date":
        d = e["date"]
        return f"every year on {d[2:]}" if d.startswith("*") else d
    if kind == "date_range":
        return f"{e['start']} to {e['end']}"
    if kind == "weekday_pattern":
        return f"pattern {e.get('pattern')}"
    if kind == "calendar":
        return f"days in {e.get('calendar')}"
    return str(kind)


def describe_exception(e: dict, labels: dict | None = None) -> str:
    return f"{describe_when(e)} (priority {e.get('priority')}): {describe_day(e.get('periods') or [], labels)}"

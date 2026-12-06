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


def time_key(text: str) -> tuple[int, int, int]:
    parts = [int(p) for p in text.split(":")] + [0, 0]
    return parts[0], parts[1], parts[2]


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

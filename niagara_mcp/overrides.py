"""Write-safety rules, shared by the MCP server and the poller.

The MCP server checks a request before it issues a confirmation token. The
poller checks again before it touches BACnet, because the commands table is
the trust boundary: nothing gets written just because a row appeared there.
"""

from __future__ import annotations

import math
from typing import Any

from .config import MIN_WRITE_PRIORITY, Config

ANALOG = {"analog-input", "analog-output", "analog-value"}
BINARY = {"binary-input", "binary-output", "binary-value"}
MULTISTATE = {"multi-state-input", "multi-state-output", "multi-state-value"}

_TRUE = {"1", "true", "on", "active", "start", "run", "enable", "enabled", "yes", "open"}
_FALSE = {"0", "false", "off", "inactive", "stop", "disable", "disabled", "no", "closed", "close"}


class OverrideRefused(Exception):
    """The request breaks a safety rule. The message is safe to show as-is."""


def check_writes_enabled(cfg: Config) -> None:
    if not cfg["writes"].get("enabled", False):
        raise OverrideRefused("Writes are disabled (writes.enabled is false in config.yaml).")
    prio = cfg.write_priority
    if prio < MIN_WRITE_PRIORITY or prio > 16:
        raise OverrideRefused(
            f"Configured write priority {prio} is not allowed. Only {MIN_WRITE_PRIORITY}-16 are written."
        )


def check_allowed(cfg: Config, point: Any) -> dict:
    """Return the allowlist entry for this point or refuse."""
    check_writes_enabled(cfg)
    name = point["name"]
    entry = cfg.allow_entry(name)
    if entry is None:
        raise OverrideRefused(
            f"{name} is not on the write allowlist. Only these points can be written: "
            f"{', '.join(sorted(cfg.allowlist)) or '(none)'}. Add it to writes.allowlist in "
            "config.yaml if it should be writable."
        )
    if not point["present"]:
        raise OverrideRefused(f"{name} is no longer in the JACE export table.")
    if not point["commandable"]:
        raise OverrideRefused(
            f"{name} is not commandable (it has no priority array), so an override could "
            "not be released afterwards. Export it as a commandable point in the JACE "
            "export table first."
        )
    return entry


def coerce_value(point: Any, raw: Any, entry: dict) -> float:
    """Validate a requested value against the point type and its limits."""
    otype = point["object_type"]
    name = point["name"]
    if raw is None:
        raise OverrideRefused("No value given.")
    if otype in BINARY:
        if isinstance(raw, bool):
            return 1.0 if raw else 0.0
        text = str(raw).strip().lower()
        if text in _TRUE or text in ("1.0",):
            return 1.0
        if text in _FALSE or text in ("0.0",):
            return 0.0
        raise OverrideRefused(f"{name} is binary; give on/off (or true/false, 1/0), not {raw!r}.")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise OverrideRefused(f"{name} needs a number, not {raw!r}.") from None
    if math.isnan(value) or math.isinf(value):
        raise OverrideRefused(f"{value} is not a usable value.")
    lo, hi = entry.get("min"), entry.get("max")
    if otype in MULTISTATE:
        if value != int(value) or value < 1:
            raise OverrideRefused(f"{name} is multistate; give a whole state number of 1 or more.")
        if lo is not None and not (float(lo) <= value <= float(hi)):
            raise OverrideRefused(f"State {int(value)} is outside the allowed range {lo} to {hi} for {name}.")
        return value
    if lo is None or hi is None:
        raise OverrideRefused(
            f"{name} is on the allowlist but has no min/max limits. Analog points need both "
            "before they can be written; add them in config.yaml."
        )
    if not (float(lo) <= value <= float(hi)):
        units = f" {point['units']}" if point["units"] else ""
        raise OverrideRefused(
            f"{value:g}{units} is outside the allowed range for {name} ({lo:g} to {hi:g}{units})."
        )
    return value


def values_match(object_type: str, a: Any, b: Any) -> bool:
    """Compare a requested value with a read-back (REAL is 32-bit on the wire)."""
    if a is None or b is None:
        return a is None and b is None
    try:
        fa, fb = float(a), float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)
    if object_type in ANALOG:
        return math.isclose(fa, fb, rel_tol=1e-5, abs_tol=1e-4)
    return int(fa) == int(fb)


def active_priority(priority_array: list) -> int | None:
    """Lowest-numbered (highest) active priority, or None when all are empty."""
    for idx, slot in enumerate(priority_array or []):
        if slot is not None:
            return idx + 1
    return None


def display_value(point: Any, value: Any) -> Any:
    """Value as an operator would say it: on/off for binary, number otherwise."""
    if value is None:
        return None
    if point["object_type"] in BINARY:
        return "active" if int(float(value)) else "inactive"
    if point["object_type"] in MULTISTATE:
        return int(float(value))
    return float(value)

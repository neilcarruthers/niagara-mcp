"""BACnet/IP client for the JACE: connect, list, read, write, release.

BAC0 starts the BACnet stack (device object, network port, optional foreign
device registration). Reads and writes go through the bacpypes3 application
that BAC0 wraps, because that layer raises on every device error. BAC0's own
write() is fire-and-forget and swallows some failures, which is the wrong
behaviour for confirmed overrides.

Run standalone to prove the station side before anything else:

    niagara-mcp-bacnet whois
    niagara-mcp-bacnet list
    niagara-mcp-bacnet read MCP_Test_SP
    niagara-mcp-bacnet pa MCP_Test_SP
    niagara-mcp-bacnet write MCP_Test_SP 22
    niagara-mcp-bacnet release MCP_Test_SP
    niagara-mcp-bacnet histories              (exported station histories)
    niagara-mcp-bacnet history NAME [count]   (the first records of one history)

The command line uses local UDP port 47810 by default so it can run while the
poller holds 47808. Pass --port N to change it.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import datetime as _dt
import logging
import math
import socket
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Iterable

from .config import MIN_WRITE_PRIORITY, Config, load_config

log = logging.getLogger("niagara_mcp.bacnet")
RPM_RETRY_S = 3600  # how long to stay on single reads after a device refuses a minimal RPM

# object types the poller treats as points: bacpypes3 name -> short code
OBJ_SHORT = {
    "analog-input": "AI",
    "analog-output": "AO",
    "analog-value": "AV",
    "binary-input": "BI",
    "binary-output": "BO",
    "binary-value": "BV",
    "multi-state-input": "MSI",
    "multi-state-output": "MSO",
    "multi-state-value": "MSV",
}
SHORT_OBJ = {v: k for k, v in OBJ_SHORT.items()}
ANALOG = {"analog-input", "analog-output", "analog-value"}
BINARY = {"binary-input", "binary-output", "binary-value"}
MULTISTATE = {"multi-state-input", "multi-state-output", "multi-state-value"}
# outputs always carry a priority array; values only when exported commandable
ALWAYS_COMMANDABLE = {"analog-output", "binary-output", "multi-state-output"}
MAYBE_COMMANDABLE = {"analog-value", "binary-value", "multi-state-value"}



def clean_text(value: Any) -> str:
    """A device string as text, without the NUL padding and spaces some controllers add.

    Seen on the wire: a Delta enteliZONE (2011 plugfest capture) returns Application_Software_Version
    "V3.40\\x00" and Firmware_Revision "1403\\x00".
    """
    return str(value).replace("\x00", "").strip()


class BacnetError(Exception):
    """A BACnet failure with a short machine-readable kind and a clean message."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message

    def to_dict(self) -> dict:
        return {"kind": self.kind, "message": self.message}


@dataclass
class ObjectMeta:
    object_type: str
    instance: int
    name: str
    description: str = ""
    units: str = ""
    commandable: bool = False
    extra: dict = field(default_factory=dict)


@dataclass
class Reading:
    object_type: str
    instance: int
    value: float | None
    value_text: str | None
    status_flags: str
    error: str | None = None


@dataclass
class TrendLogMeta:
    """One exported station history (a BACnet Trend Log object)."""

    instance: int
    name: str
    description: str = ""
    enabled: bool | None = None
    record_count: int | None = None
    total_record_count: int | None = None
    buffer_size: int | None = None
    log_interval_s: float | None = None
    # the property being logged, when the station says: {"type", "instance", "device"}
    ref: dict = field(default_factory=dict)


@dataclass
class LogPage:
    """One ReadRange reply from a trend log buffer."""

    # (stamp, value, flags, kind): stamp is station local time as
    # (year, month, day, hour, minute, second, hundredths); kind is
    # value | null | status | failure
    records: list[tuple]
    count: int  # records the station says it sent
    first_item: bool
    last_item: bool
    more_items: bool
    first_sequence: int | None = None
    skipped: int = 0  # records of a kind that is not stored (time changes, bit strings)
    last_stamp: tuple | None = None  # stamp of the last record sent, stored or not


def short_id(object_type: str, instance: int) -> str:
    if object_type == "trend-log":
        return f"TL:{instance}"
    return f"{OBJ_SHORT.get(object_type, object_type)}:{instance}"


def detect_local_ip(jace_address: str) -> str:
    """Local IPv4 address of the interface that routes to the JACE."""
    host = jace_address.split(":")[0]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((host, 47808))
        return s.getsockname()[0]
    except OSError as exc:
        raise BacnetError(
            "network",
            f"No route from this laptop to {host}: {exc}. Check the cable/Wi-Fi and "
            "set bacnet.local_ip in config.yaml.",
        ) from None
    finally:
        s.close()


def _classify(exc: BaseException, what: str) -> BacnetError:
    """Turn any stack exception into a BacnetError with a plain message."""
    if isinstance(exc, BacnetError):
        return exc
    text = str(exc) or exc.__class__.__name__
    low = text.lower()
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or "no-response" in low:
        return BacnetError(
            "timeout",
            f"No response from the JACE while trying to {what}. Check that it is "
            "powered, on the network, and that UDP 47808 is open.",
        )
    if "unknown-object" in low:
        return BacnetError("unknown_object", f"The JACE has no such object ({what}).")
    if "unknown-property" in low:
        return BacnetError("unknown_property", f"The object lacks that property ({what}).")
    if "write-access-denied" in low:
        return BacnetError(
            "write_denied",
            f"The JACE refused the write ({what}): WRITE_ACCESS_DENIED (access denied). On a Niagara station "
            "this means the point's export descriptor does not list that priority under BACnet Writable, or the "
            "driver's `BACnet` user has no write permission on the point's category, or the point is not exported "
            "as commandable, or the BACnet licence does not allow writes in. Nothing was changed. "
            "See the README, \"Allow BACnet writes\".",
        )
    if "value-out-of-range" in low:
        return BacnetError("out_of_range", f"The JACE rejected the value as out of range ({what}).")
    if isinstance(exc, OSError):
        return BacnetError("network", f"Network error while trying to {what}: {text}")
    return BacnetError("device_error", f"The JACE returned an error for {what}: {text}")


def _py_value(object_type: str, raw: Any) -> tuple[float | None, str | None]:
    """Convert a bacpypes3 present-value into (number, text)."""
    if raw is None:
        return None, None
    if object_type in BINARY:
        try:
            n = int(raw)
        except (TypeError, ValueError):
            n = 1 if str(raw) == "active" else 0
        return float(n), "active" if n else "inactive"
    try:
        # BACnet REAL is 32-bit: trim the float noise (12.890000343 -> 12.89)
        return float(f"{float(raw):.7g}"), None
    except (TypeError, ValueError):
        return None, str(raw)


def _status_text(raw: Any) -> str:
    """StatusFlags -> 'fault,overridden' ('' when all clear)."""
    if raw is None:
        return ""
    text = str(raw)
    if text.startswith("<"):
        return ""
    return text.replace(";", ",")


def _slot_value(slot: Any) -> Any:
    """One priority-array slot -> Python value, None when the slot is empty."""
    choice = getattr(slot, "_choice", None)
    if choice in (None, "null"):
        return None
    raw = getattr(slot, choice)
    if choice == "enumerated":
        return int(raw)
    try:
        return float(f"{float(raw):.7g}") if choice in ("real", "double") else int(raw)
    except (TypeError, ValueError):
        return str(raw)


_ATOMIC_TYPES = (
    # bacpypes3 class name -> schedule value type
    ("Real", "real"), ("Double", "real"), ("Enumerated", "enumerated"), ("Boolean", "boolean"),
    ("Unsigned", "unsigned"), ("Integer", "signed"), ("Null", "null"), ("CharacterString", "text"),
)


def _atomic_json(raw: Any) -> dict:
    """A schedule value (AnyAtomic or a primitive) -> {"type", "value"}."""
    if raw is None:
        return {"type": "null", "value": None}
    inner = raw.get_value() if hasattr(raw, "get_value") else raw
    names = [c.__name__ for c in type(inner).__mro__]
    for cls, kind in _ATOMIC_TYPES:
        if cls in names:
            if kind == "null":
                return {"type": "null", "value": None}
            if kind == "real":
                return {"type": kind, "value": float(f"{float(inner):.7g}")}
            if kind == "boolean":
                return {"type": kind, "value": bool(inner)}
            if kind == "text":
                return {"type": kind, "value": str(inner)}
            return {"type": kind, "value": int(inner)}
    return {"type": "text", "value": str(inner)}


def _atomic_wire(entry: dict) -> Any:
    """{"type", "value"} -> the bacpypes3 primitive written into a schedule."""
    from bacpypes3.primitivedata import Boolean, Enumerated, Integer, Null, Real, Unsigned

    kind, value = entry.get("type"), entry.get("value")
    if kind == "null" or value is None:
        return Null(())
    if kind == "real":
        return Real(float(value))
    if kind == "enumerated":
        return Enumerated(int(value))
    if kind == "boolean":
        return Boolean(bool(value))
    if kind == "unsigned":
        return Unsigned(int(value))
    if kind == "signed":
        return Integer(int(value))
    raise BacnetError("unsupported", f"Schedule values of type {kind!r} cannot be written.")


def _time_text(t: Any) -> str:
    """bacpypes3 Time -> 'HH:MM' or 'HH:MM:SS'."""
    try:
        h, m, s, hs = (int(x) for x in tuple(t))
    except (TypeError, ValueError):
        text = str(t)
        h, m, s = (int(x) for x in text.split(".")[0].split(":"))
        hs = int(text.split(".")[1]) if "." in text else 0
    # 255 = "unspecified". Seconds and hundredths left unspecified mean :00 (a real device wrote hundredths = 255
    # on every schedule time); without this "07:00" read back as "07:00:00.255" and never matched what was written.
    s = 0 if s == 255 else s
    hs = 0 if hs == 255 else hs
    out = f"{h:02d}:{m:02d}"
    if s or hs:
        out += f":{s:02d}"
    if hs:
        out += f".{hs:02d}"
    return out


def _time_wire(text: str) -> str:
    hms, _, hs = str(text).partition(".")
    parts = [int(p) for p in hms.split(":")] + [0, 0]
    return f"{parts[0]:02d}:{parts[1]:02d}:{parts[2]:02d}" + (f".{int(hs):02d}" if hs else "")


def _date_text(d: Any) -> str:
    """bacpypes3 Date (year-1900, month, day, weekday; 255 = any) -> 'YYYY-MM-DD' with * wildcards."""
    y, m, day, dow = (int(x) for x in tuple(d))
    ys = "*" if y == 255 else f"{y + 1900:04d}"
    ms = "*" if m == 255 else ("odd" if m == 13 else "even" if m == 14 else f"{m:02d}")
    ds = "*" if day == 255 else ("last" if day == 32 else f"{day:02d}")
    text = f"{ys}-{ms}-{ds}"
    if dow != 255:  # a day-of-week restriction (1 = Monday) is part of the date: keep it visible and compared
        names = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        text += f" ({names[dow - 1] if 1 <= dow <= 7 else f'dow {dow}'})"
    return text


def _date_wire(text: str):
    from bacpypes3.primitivedata import Date

    y, m, d = text.split("-")
    if y != "*" and not 1990 <= int(y) <= 2150:
        raise BacnetError("refused", f"Year {y} cannot be written as a BACnet date.")
    if not (1 <= int(m) <= 12 and 1 <= int(d) <= 31):
        raise BacnetError("refused", f"{text} is not a writable date.")
    return Date((255 if y == "*" else int(y) - 1900, int(m), int(d), 255))


def _calendar_entry_json(ce: Any) -> dict:
    """A CalendarEntry (a date, a date range or a week-and-day pattern) in plain form."""
    if getattr(ce, "date", None) is not None:
        return {"kind": "date", "date": _date_text(ce.date)}
    if getattr(ce, "dateRange", None) is not None:
        return {"kind": "date_range", "start": _date_text(ce.dateRange.startDate), "end": _date_text(ce.dateRange.endDate)}
    wnd = getattr(ce, "weeknday", None)
    return {"kind": "weekday_pattern", "pattern": str(tuple(wnd)) if wnd is not None else "?"}


def _special_event_json(ev: Any) -> dict:
    """One exception-schedule entry (SpecialEvent) -> plain form (see schedules.py)."""
    out: dict[str, Any] = {"priority": int(ev.eventPriority)}
    period = ev.period
    ce = getattr(period, "calendarEntry", None)
    ref = getattr(period, "calendarReference", None)
    if ce is not None:
        out.update(_calendar_entry_json(ce))
    elif ref is not None:
        out.update(kind="calendar", calendar=f"{ref[0]}:{int(ref[1])}")
    else:
        out.update(kind="unknown")
    out["periods"] = [{"time": _time_text(tv.time), **_atomic_json(tv.value)} for tv in (ev.listOfTimeValues or [])]
    return out


def _special_event_wire(entry: dict):
    from bacpypes3.basetypes import CalendarEntry, DateRange, SpecialEvent, SpecialEventPeriod, TimeValue
    from bacpypes3.primitivedata import Time

    if entry.get("kind") == "date":
        ce = CalendarEntry(date=_date_wire(entry["date"]))
    elif entry.get("kind") == "date_range":
        ce = CalendarEntry(dateRange=DateRange(startDate=_date_wire(entry["start"]), endDate=_date_wire(entry["end"])))
    else:
        raise BacnetError("unsupported", "Only date and date-range exceptions can be written.")
    return SpecialEvent(
        period=SpecialEventPeriod(calendarEntry=ce),
        listOfTimeValues=[TimeValue(time=Time(_time_wire(e["time"])), value=_atomic_wire(e)) for e in entry["periods"]],
        eventPriority=int(entry["priority"]),
    )


def _stamp(dt: Any) -> tuple | None:
    """BACnet DateTime -> (year, month, day, hour, minute, second, hundredths), None if not a real time."""
    try:
        d, t = dt.date, dt.time
        year, month, day = int(d[0]), int(d[1]), int(d[2])
        hour, minute, second, hundredths = int(t[0]), int(t[1]), int(t[2]), int(t[3])
    except Exception:
        return None
    if hundredths == 255:
        hundredths = 0
    if year == 255 or not (1 <= month <= 12 and 1 <= day <= 31 and hour < 24 and minute < 60
                           and second < 60 and hundredths < 100):
        return None
    return (year + 1900, month, day, hour, minute, second, hundredths)


def _log_record(rec: Any) -> tuple | None:
    """One LogRecord -> (stamp, value, flags, kind), or None for a kind that is not stored."""
    datum = rec.logDatum
    choice = getattr(datum, "_choice", None)
    raw = getattr(datum, choice, None) if choice else None
    flags = _status_text(getattr(rec, "statusFlags", None))
    stamp = _stamp(rec.timestamp)
    if choice == "realValue":
        value = float(raw)
        if math.isnan(value) or math.isinf(value):
            return (stamp, None, ",".join(x for x in (flags, "not-a-number") if x), "null")
        return (stamp, float(f"{value:.7g}"), flags, "value")
    if choice in ("booleanValue", "enumeratedValue", "unsignedValue", "integerValue"):
        try:
            return (stamp, float(int(raw)), flags, "value")
        except (TypeError, ValueError):
            return None
    if choice == "nullValue":
        return (stamp, None, flags, "null")
    if choice == "logStatus":
        bits = _status_text(raw)
        return (stamp, None, "log:" + (bits or "enabled"), "status")
    if choice == "failure":
        return (stamp, None, "failure", "failure")
    return None  # time changes, bit strings and vendor types are not stored


class BacnetClient:
    """One BACnet/IP connection to one JACE."""

    def __init__(self, cfg: Config, local_port: int | None = None):
        self.cfg = cfg
        b = cfg["bacnet"]
        self.jace_address = str(b["jace_address"])
        self.device_instance: int | None = b.get("jace_device_instance")
        self.local_port = int(local_port or b["local_port"])
        self._bacnet = None
        self._app = None
        self._addr = None
        self.local_address = ""
        # Set when the device refuses even a tiny ReadPropertyMultiple but answers single reads (seen on the wire:
        # an Alerton controller aborting every RPM from a JACE, which kept resending it). Until then, use single
        # reads; afterwards try RPM again.
        self._rpm_off_until = 0.0

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        import BAC0  # imported late: it is slow and noisy, and the MCP server never needs it
        from bacpypes3.pdu import Address

        b = self.cfg["bacnet"]
        local_ip = b.get("local_ip") or "auto"
        if str(local_ip).lower() == "auto":
            local_ip = f"{detect_local_ip(self.jace_address)}/24"
        if "/" not in str(local_ip):
            local_ip = f"{local_ip}/24"
        self.local_address = f"{local_ip}:{self.local_port}"

        # bacpypes3 retries a failed bind forever without saying so, which would
        # look like a dead JACE. Check the address and port here first.
        ip_only = str(local_ip).split("/")[0]
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.bind((ip_only, self.local_port))
        except OSError as exc:
            in_use = getattr(exc, "winerror", None) == 10048 or exc.errno in (98, 48, 10048)
            if in_use:
                raise BacnetError(
                    "bind",
                    f"UDP port {self.local_port} on {ip_only} is already in use. Only one BACnet program "
                    "can hold it: close Workbench's BACnet tools or YABE, or check that another poller "
                    "is not already running.",
                ) from None
            raise BacnetError(
                "bind",
                f"Cannot open BACnet on {ip_only}:{self.local_port} ({exc}). Check that bacnet.local_ip "
                "in config.yaml is an address on this laptop.",
            ) from None
        finally:
            probe.close()

        try:
            # log_this=False stops BAC0 announcing every logger it adjusts
            BAC0.log_level("error", log_this=False)
        except Exception:  # pragma: no cover - cosmetic only
            pass
        kwargs: dict[str, Any] = dict(
            ip=local_ip,
            port=self.local_port,
            deviceId=int(b["local_device_instance"]) + (self.local_port - 47808),
            localObjName="niagara-mcp",
            ping=False,
        )
        if b.get("bbmd_address"):
            kwargs["bbmdAddress"] = b["bbmd_address"]
            kwargs["bbmdTTL"] = int(b.get("bbmd_ttl") or 900)
        try:
            self._bacnet = BAC0.start(**kwargs)
        except Exception as exc:
            raise BacnetError(
                "bind",
                f"Could not open BACnet on {self.local_address}: {exc}. Another program "
                "(Workbench BACnet, YABE, a second poller) may be holding the port, or "
                "bacnet.local_ip is not an address on this laptop.",
            ) from None
        self._app = self._bacnet.this_application.app
        for layer in (getattr(self._app, "link_layers", None) or {}).values():
            ready = getattr(getattr(layer, "server", None), "_local_transport_ready", None)
            if ready is not None:
                try:
                    await asyncio.wait_for(ready.wait(), timeout=5)
                except asyncio.TimeoutError:
                    await self.stop()
                    raise BacnetError(
                        "bind", f"The BACnet socket on {self.local_address} did not open. Another program "
                        "may be holding the port.") from None
        dev = getattr(self._app, "device_object", None)
        if dev is not None:
            dev.apduTimeout = int(b["apdu_timeout_ms"])
            dev.numberOfApduRetries = int(b["apdu_retries"])
        self._addr = Address(self.jace_address)

    async def stop(self) -> None:
        if self._bacnet is not None:
            try:
                await self._bacnet._disconnect()
            except Exception:  # pragma: no cover
                pass
            self._bacnet = None
            self._app = None

    async def __aenter__(self) -> "BacnetClient":
        await self.start()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.stop()

    @property
    def _budget(self) -> float:
        b = self.cfg["bacnet"]
        return (int(b["apdu_timeout_ms"]) / 1000.0) * (int(b["apdu_retries"]) + 1) + 2.0

    async def _call(self, coro, what: str, budget: float | None = None):
        try:
            return await asyncio.wait_for(coro, timeout=budget or self._budget)
        except BaseException as exc:  # bacpypes3 raises PDU objects that are not Exception subclasses of one family
            if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)):
                raise
            raise _classify(exc, what) from None

    def _oid(self, object_type: str, instance: int):
        from bacpypes3.primitivedata import ObjectIdentifier

        return ObjectIdentifier(f"{object_type},{int(instance)}")

    # ------------------------------------------------------------ discovery
    async def identify(self) -> int:
        """Confirm the JACE answers and return its device instance."""
        # Unicast Who-Is first: its I-Am tells the stack the JACE's max APDU and
        # segmentation support. Some devices answer with a broadcast that an
        # alternate local port never sees, so fall back to a wildcard read.
        try:
            iams = await asyncio.wait_for(self._app.who_is(address=self._addr, timeout=2), 4)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)):
                raise
            iams = []
        found: int | None = None
        if iams:
            try:
                await self._app.device_info_cache.set_device_info(iams[0])
            except Exception:  # pragma: no cover
                pass
            found = int(iams[0].iAmDeviceIdentifier[1])
        else:
            oid = await self._call(
                self._app.read_property(self._addr, self._oid("device", 4194303), "object-identifier"),
                "identify the JACE",
            )
            found = int(oid[1])
        if self.device_instance is not None and int(self.device_instance) != found:
            raise BacnetError(
                "wrong_device",
                f"The device at {self.jace_address} reports instance {found}, but "
                f"config.yaml expects {self.device_instance}. Fix bacnet.jace_device_instance "
                "or the address.",
            )
        self.device_instance = found
        return found

    async def discover(self, target: str | None = None, timeout: float = 3.0,
                       known: set[tuple[str, int]] | None = None, max_details: int = 1000,
                       lock: asyncio.Lock | None = None) -> list[dict]:
        """Who-Is (global broadcast, or one address) and a short description of every device that answers.

        Used by the setup wizard before any station is configured. Each entry has address,
        device_instance, vendor_id and, where the device answers the reads, name, vendor,
        model and software version.
        """
        from bacpypes3.pdu import Address

        held = lock if lock is not None else contextlib.nullcontext()
        try:
            addr = Address(target) if target else None
        except Exception:
            raise BacnetError("bad_address", f"{target!r} is not a BACnet address (e.g. 10.0.0.40, 10.0.0.40:47809 "
                                             "or 2001:5 for MAC 5 on network 2001).") from None
        try:
            # not under the lock: the Who-Is itself is one broadcast, and waiting for I-Ams must not stall polling
            iams = await asyncio.wait_for(self._app.who_is(address=addr, timeout=timeout), timeout + 2)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)):
                raise
            # a failed Who-Is is not "nobody answered": never let it mark every known device missing
            raise BacnetError("scan_failed", f"The Who-Is could not be sent: {exc or exc.__class__.__name__}") from None
        out: list[dict] = []
        seen: set[tuple[str, int]] = set()
        for iam in iams or []:
            try:
                inst = int(iam.iAmDeviceIdentifier[1])
                src = iam.pduSource
            except Exception:  # pragma: no cover - malformed I-Am
                continue
            key = (str(src), inst)
            if key in seen:
                continue
            seen.add(key)
            entry: dict[str, Any] = {"address": str(src), "device_instance": inst,
                                     "vendor_id": int(getattr(iam, "vendorID", 0) or 0)}
            if (known and key in known) or max_details <= 0:  # described earlier, or the budget is spent
                out.append(entry)
                continue
            max_details -= 1  # up to five reads, 2 s each
            oid = self._oid("device", inst)
            for prop, name in (("object-name", "name"), ("vendor-name", "vendor"), ("model-name", "model"),
                               ("application-software-version", "software"), ("firmware-revision", "firmware")):
                try:
                    async with held:
                        value = await asyncio.wait_for(self._app.read_property(src, oid, prop), 2)
                    entry[name] = clean_text(value)
                except BaseException as exc:
                    if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)):
                        raise
            entry.setdefault("firmware", "")
            entry.setdefault("name", "")  # described (even if it would not say its name): not retried every scan
            out.append(entry)
        return sorted(out, key=lambda e: (e["address"], e["device_instance"]))

    async def read_device_info(self) -> dict:
        """Vendor, model, firmware and software version from the device object (best effort)."""
        if self.device_instance is None:
            await self.identify()
        oid = self._oid("device", self.device_instance)
        out: dict[str, Any] = {"device_instance": self.device_instance}
        for prop, key in (("object-name", "name"), ("vendor-name", "vendor"), ("model-name", "model"),
                          ("firmware-revision", "firmware"), ("application-software-version", "software"),
                          ("protocol-revision", "bacnet_protocol_revision"), ("location", "location"),
                          ("vendor-identifier", "vendor_id"), ("max-apdu-length-accepted", "max_apdu"),
                          ("segmentation-supported", "segmentation"), ("database-revision", "database_revision")):
            try:
                raw = await self._call(self._app.read_property(self._addr, oid, prop), f"read {prop}")
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise
                continue
            out[key] = int(raw) if key in ("bacnet_protocol_revision", "vendor_id", "max_apdu", "database_revision") \
                else clean_text(raw)
        return out

    def at(self, address: str) -> "BacnetClient":
        """The same BACnet connection, talking to another device (e.g. '2001:5', MAC 5 behind the station)."""
        from bacpypes3.pdu import Address

        other = copy.copy(self)
        other.jace_address, other._addr = str(address), Address(str(address))
        other.device_instance, other._rpm_off_until = None, 0.0
        return other

    async def object_list_all(self) -> list[tuple[str, int]]:
        """Every object in the JACE export table as (type, instance)."""
        if self.device_instance is None:
            await self.identify()
        raw = await self._call(
            self._app.read_object_list(self._addr, self._oid("device", self.device_instance)),
            "read the object list",
            budget=120,
        )
        return [(str(oid[0]), int(oid[1])) for oid in raw]

    async def object_list(self) -> list[tuple[str, int]]:
        """All point-like objects in the JACE export table as (type, instance)."""
        return [(t, i) for t, i in await self.object_list_all() if t in OBJ_SHORT]

    async def _rpm(self, specs: list[tuple[str, int, list[str]]], what: str) -> dict:
        """ReadPropertyMultiple -> {(type, inst): {prop: value-or-Exception}}."""
        params = [(self._oid(t, i), props) for t, i, props in specs]
        result = await self._call(self._app.read_property_multiple(self._addr, params), what)
        out: dict = {}
        for oid, prop, _idx, value in result:
            key = (str(oid[0]), int(oid[1]))
            # a per-property failure comes back as an error value, not an exception
            if hasattr(value, "errorClass") and hasattr(value, "errorCode"):
                value = BacnetError("property_error", f"{value.errorClass}: {value.errorCode}")
            out.setdefault(key, {})[str(prop)] = value
        return out

    async def _rpm_adaptive(self, chunk, what: str) -> dict:
        """One RPM; if the device rejects it (reply too big, RPM unsupported) split and retry.

        A reply that does not fit the JACE's APDU without segmentation is aborted,
        so halve the request until it fits, down to one property per read.
        """
        if time.monotonic() < self._rpm_off_until:
            return await self._single_reads(chunk, what)
        try:
            return await self._rpm(chunk, what)
        except BacnetError as exc:
            if exc.kind == "timeout":
                raise
        if len(chunk) > 1:
            mid = len(chunk) // 2
            out = await self._rpm_adaptive(chunk[:mid], what)
            out.update(await self._rpm_adaptive(chunk[mid:], what))
            return out
        out = await self._single_reads(chunk, what)
        # An RPM this small (one object, at most two properties) cannot be too big for any APDU, so a refusal means
        # the device will not do RPM at all. If single reads work, stop asking for a while.
        if len(chunk[0][2]) <= 2 and any(not isinstance(v, BacnetError) for v in out.get((chunk[0][0], chunk[0][1]), {}).values()):
            self._rpm_off_until = time.monotonic() + RPM_RETRY_S
            log.warning("%s refuses ReadPropertyMultiple; using single reads for %d minutes", self.jace_address,
                        RPM_RETRY_S // 60)
        return out

    async def _single_reads(self, chunk, what: str) -> dict:
        """One ReadProperty per property: the fallback for devices that refuse ReadPropertyMultiple."""
        out: dict = {}
        for t, i, props in chunk:
            for prop in props:
                try:
                    value = await self._call(self._app.read_property(self._addr, self._oid(t, i), prop), what)
                except BacnetError as inner:
                    if inner.kind == "timeout":
                        raise
                    value = inner
                out.setdefault((t, i), {})[prop] = value
        return out

    async def _rpm_batched(self, specs, what: str, size: int | None = None) -> dict:
        """RPM in batches of the configured size."""
        size = max(1, int(size or self.cfg["poller"]["rpm_batch"]))
        out: dict = {}
        for start in range(0, len(specs), size):
            out.update(await self._rpm_adaptive(specs[start : start + size], what))
        return out

    async def read_meta(self, objects: Iterable[tuple[str, int]]) -> list[ObjectMeta]:
        """Name, description, units and commandability for each object."""
        objects = list(objects)
        specs = []
        for t, i in objects:
            props = ["object-name", "description"]
            if t in ANALOG:
                props.append("units")
            if t in MAYBE_COMMANDABLE:
                props.append("priority-array")
            if t in MULTISTATE:
                props.append("state-text")
            if t in BINARY:
                props += ["active-text", "inactive-text"]
            specs.append((t, i, props))
        # names, descriptions and priority arrays are bulky: ask for fewer objects per request
        data = await self._rpm_batched(specs, "read point names", size=max(1, int(self.cfg["poller"]["rpm_batch"]) // 3))
        metas = []
        for t, i in objects:
            p = data.get((t, i), {})

            def good(key):
                v = p.get(key)
                return None if v is None or isinstance(v, BacnetError) else v

            name = good("object-name")
            extra: dict[str, Any] = {}
            if good("state-text") is not None:
                extra["state_text"] = [str(s) for s in good("state-text")]
            if good("active-text") is not None:
                extra["active_text"] = str(good("active-text"))
            if good("inactive-text") is not None:
                extra["inactive_text"] = str(good("inactive-text"))
            metas.append(
                ObjectMeta(
                    object_type=t,
                    instance=i,
                    name=str(name) if name is not None else short_id(t, i),
                    description=str(good("description") or ""),
                    units=str(good("units") or "") if t in ANALOG else "",
                    commandable=t in ALWAYS_COMMANDABLE or good("priority-array") is not None,
                    extra=extra,
                )
            )
        return metas

    # ---------------------------------------------------------------- reads
    async def read_present_values(self, objects: Iterable[tuple[str, int]]) -> list[Reading]:
        objects = list(objects)
        specs = [(t, i, ["present-value", "status-flags"]) for t, i in objects]
        data = await self._rpm_batched(specs, "read present values")
        out = []
        for t, i in objects:
            p = data.get((t, i), {})
            pv = p.get("present-value")
            sf = p.get("status-flags")
            if pv is None or isinstance(pv, BacnetError):
                msg = pv.message if isinstance(pv, BacnetError) else "no value returned"
                out.append(Reading(t, i, None, None, "", error=msg))
                continue
            value, text = _py_value(t, pv)
            out.append(Reading(t, i, value, text, "" if isinstance(sf, BacnetError) else _status_text(sf)))
        return out

    async def read_one(self, object_type: str, instance: int) -> Reading:
        return (await self.read_present_values([(object_type, instance)]))[0]

    async def read_priority_array(self, object_type: str, instance: int) -> list[Any]:
        """The 16 priority slots (index 0 = priority 1); None means empty."""
        raw = await self._call(
            self._app.read_property(self._addr, self._oid(object_type, instance), "priority-array"),
            f"read the priority array of {short_id(object_type, instance)}",
        )
        if raw is None or isinstance(raw, str):
            raise BacnetError("not_commandable", "The object has no priority array.")
        return [_slot_value(s) for s in raw]

    async def read_command_states(self, objects: list[tuple[str, int]]) -> dict:
        """Priority array, relinquish default and out-of-service for many objects (ReadPropertyMultiple).

        {(type, inst): {"priority_array": [16 slots] | None, "relinquish_default": v, "out_of_service": bool|None}}
        """
        specs = [(t, i, ["priority-array", "relinquish-default", "out-of-service"]) for t, i in objects]
        size = max(1, int(self.cfg["poller"]["rpm_batch"]) // 3)
        data = await self._rpm_batched(specs, "read priority arrays", size=size)
        out: dict = {}
        for t, i in objects:
            p = data.get((t, i), {})
            pa = p.get("priority-array")
            rd = p.get("relinquish-default")
            oos = p.get("out-of-service")
            slots = None
            if pa is not None and not isinstance(pa, (BacnetError, str)):
                try:
                    slots = [_slot_value(x) for x in pa]
                except TypeError:
                    slots = None
            rdv = None
            if rd is not None and not isinstance(rd, BacnetError):
                num, text = _py_value(t, rd)
                rdv = num if num is not None else text
            oosv = None
            if oos is not None and not isinstance(oos, BacnetError):
                oosv = str(oos).lower() in ("1", "true")
            out[(t, i)] = {"priority_array": slots, "relinquish_default": rdv, "out_of_service": oosv}
        return out

    async def read_clock_detail(self) -> dict:
        """The device's local date/time, UTC offset and DST flag (whatever it answers)."""
        if self.device_instance is None:
            await self.identify()
        props = ["local-date", "local-time", "utc-offset", "daylight-savings-status"]
        data = await self._rpm_adaptive([("device", int(self.device_instance), props)], "read the device clock")
        p = data.get(("device", int(self.device_instance)), {})
        out: dict[str, Any] = {}
        d, t = p.get("local-date"), p.get("local-time")
        if d is not None and t is not None and not isinstance(d, BacnetError) and not isinstance(t, BacnetError):

            class _DT:
                date, time = d, t

            out["stamp"] = _stamp(_DT)
        uo = p.get("utc-offset")
        if uo is not None and not isinstance(uo, BacnetError):
            out["utc_offset_min"] = int(uo)
        ds = p.get("daylight-savings-status")
        if ds is not None and not isinstance(ds, BacnetError):
            out["dst"] = str(ds).lower() in ("1", "true")
        return out

    async def read_name(self, object_type: str, instance: int) -> str:
        raw = await self._call(
            self._app.read_property(self._addr, self._oid(object_type, instance), "object-name"),
            f"read the name of {short_id(object_type, instance)}",
        )
        return str(raw)

    async def read_relinquish_default(self, object_type: str, instance: int) -> Any:
        try:
            raw = await self._call(
                self._app.read_property(
                    self._addr, self._oid(object_type, instance), "relinquish-default"
                ),
                "read relinquish default",
            )
        except BacnetError as exc:
            if exc.kind == "timeout":
                raise
            return None
        return _py_value(object_type, raw)[0]

    async def read_event_state(self, object_type: str, instance: int) -> str | None:
        """The object's event-state (normal, offnormal, high-limit, fault ...), None if unreadable."""
        try:
            raw = await self._call(
                self._app.read_property(self._addr, self._oid(object_type, instance), "event-state"),
                f"read the event state of {short_id(object_type, instance)}",
            )
        except BacnetError as exc:
            if exc.kind == "timeout":
                raise
            return None
        return str(raw) if raw is not None else None

    # ------------------------------------------------------------ schedules
    async def _read_prop(self, oid, prop: str, what: str, index: int | None = None):
        if index is None:
            return await self._call(self._app.read_property(self._addr, oid, prop), what)
        return await self._call(self._app.read_property(self._addr, oid, prop, index), what)

    async def read_weekly(self, instance: int) -> list[list[dict]]:
        """weekly-schedule as 7 lists of {time, type, value}, Monday first.

        Read whole first; a station that cannot fit it in one unsegmented reply is
        asked one day at a time (array index 1-7).
        """
        oid = self._oid("schedule", instance)
        what = f"read the weekly schedule of schedule:{instance}"
        try:
            raw = await self._read_prop(oid, "weekly-schedule", what)
            days = list(raw)
        except BacnetError as exc:
            if exc.kind in ("timeout", "unknown_property", "unknown_object"):
                raise
            days = [await self._read_prop(oid, "weekly-schedule", what, i) for i in range(1, 8)]
        if len(days) != 7:
            raise BacnetError("bad_schedule", f"schedule:{instance} returned {len(days)} days instead of 7.")
        return [[{"time": _time_text(tv.time), **_atomic_json(tv.value)} for tv in (d.daySchedule or [])] for d in days]

    async def read_schedule(self, instance: int) -> dict:
        """Name, description, present value, default, weekly part and what it controls."""
        oid = self._oid("schedule", instance)
        tag = f"schedule:{instance}"
        out: dict[str, Any] = {"instance": instance}
        out["name"] = str(await self._read_prop(oid, "object-name", f"read the name of {tag}"))
        for prop, key in (("description", "description"), ("present-value", "present_value"),
                          ("schedule-default", "schedule_default"), ("exception-schedule", "exceptions"),
                          ("list-of-object-property-references", "refs")):
            try:
                raw = await self._read_prop(oid, prop, f"read {prop} of {tag}")
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise
                out[key] = None
                continue
            if key == "description":
                out[key] = str(raw or "")
            elif key in ("present_value", "schedule_default"):
                out[key] = _atomic_json(raw)
            elif key == "exceptions":
                raw_list = list(raw or [])
                out[key] = len(raw_list)
                try:
                    out["exception_list"] = [_special_event_json(ev) for ev in raw_list]
                except Exception as exc:  # noqa: BLE001 - an odd entry must not hide the rest of the schedule
                    out["exception_list"] = None
                    out["exception_error"] = f"{exc.__class__.__name__}: {exc}"
            else:
                refs = []
                for r in list(raw or []):
                    try:
                        o = r.objectIdentifier
                        refs.append(f"{o[0]}:{int(o[1])}")
                    except Exception:  # noqa: BLE001 - odd reference shapes are skipped, not fatal
                        continue
                out[key] = refs
        out["weekly"] = await self.read_weekly(instance)
        return out

    async def read_calendar(self, instance: int) -> dict:
        """A Calendar object: its name, its dates and whether today is one of them."""
        oid, tag = self._oid("calendar", instance), f"calendar:{instance}"
        out: dict[str, Any] = {"instance": instance, "name": str(await self._read_prop(oid, "object-name", f"read the name of {tag}"))}
        out["dates"] = [_calendar_entry_json(ce) for ce in await self._read_prop(oid, "date-list", f"read the dates of {tag}") or []]
        try:
            out["active"] = bool(int(await self._read_prop(oid, "present-value", f"read {tag}")))
        except BacnetError as exc:
            if exc.kind == "timeout":
                raise
            out["active"] = None
        return out

    async def write_weekly_day(self, instance: int, day: int, entries: list[dict]) -> None:
        """Replace one day (0 = Monday) of weekly-schedule, writing the other six back exactly as read."""
        from bacpypes3.basetypes import DailySchedule, TimeValue
        from bacpypes3.constructeddata import ArrayOf
        from bacpypes3.primitivedata import Time

        if not 0 <= day <= 6:
            raise BacnetError("bad_schedule", "Day must be 0 (Monday) to 6 (Sunday).")
        oid = self._oid("schedule", instance)
        what = f"write the weekly schedule of schedule:{instance}"
        try:
            days = list(await self._read_prop(oid, "weekly-schedule", what))
        except BacnetError as exc:
            if exc.kind in ("timeout", "unknown_property", "unknown_object"):
                raise
            days = [await self._read_prop(oid, "weekly-schedule", what, i) for i in range(1, 8)]
        if len(days) != 7:
            raise BacnetError("bad_schedule", f"schedule:{instance} returned {len(days)} days instead of 7.")
        days[day] = DailySchedule(daySchedule=[TimeValue(time=Time(_time_wire(e["time"])), value=_atomic_wire(e))
                                               for e in entries])
        result = await self._call(
            self._app.write_property(self._addr, oid, "weekly-schedule", ArrayOf(DailySchedule)(days)), what)
        if result is not None:
            raise _classify(Exception(str(result)), what)

    async def _read_exceptions_raw(self, instance: int) -> list:
        oid = self._oid("schedule", instance)
        what = f"read the exception schedule of schedule:{instance}"
        try:
            return list(await self._read_prop(oid, "exception-schedule", what) or [])
        except BacnetError as exc:
            if exc.kind in ("timeout", "unknown_property", "unknown_object"):
                raise
            count = int(await self._read_prop(oid, "exception-schedule", what, 0))
            return [await self._read_prop(oid, "exception-schedule", what, i) for i in range(1, count + 1)]

    async def read_exceptions(self, instance: int) -> list[dict]:
        return [_special_event_json(ev) for ev in await self._read_exceptions_raw(instance)]

    async def edit_exceptions(self, instance: int, action: str, index: int | None, entry: dict | None,
                              base: list[dict]) -> None:
        """Add one exception at the end, or remove the one at index. The rest go back exactly as read.

        The list is read once; that same read is compared with base (what the preview showed) and
        is the list that gets changed, so an edit made in between can never shift the index.
        """
        from bacpypes3.basetypes import SpecialEvent
        from bacpypes3.constructeddata import ArrayOf

        from . import schedules as sched

        raw = await self._read_exceptions_raw(instance)
        if not sched.same_exceptions([_special_event_json(ev) for ev in raw], base):
            raise BacnetError("refused", "The station's exceptions changed after the preview. Nothing was written; "
                              "propose the change again.")
        if action == "add":
            raw.append(_special_event_wire(entry or {}))
        elif action == "remove":
            if index is None or not 0 <= int(index) < len(raw):
                raise BacnetError("refused", f"There is no exception number {index}.")
            raw.pop(int(index))
        else:
            raise BacnetError("refused", f"Unknown exception action {action!r}.")
        what = f"write the exception schedule of schedule:{instance}"
        result = await self._call(
            self._app.write_property(self._addr, self._oid("schedule", instance), "exception-schedule",
                                     ArrayOf(SpecialEvent)(raw)), what)
        if result is not None:
            raise _classify(Exception(str(result)), what)

    async def write_weekly(self, instance: int, weekly: list[list[dict]]) -> None:
        """Write the whole weekly-schedule (7 days, Monday first)."""
        from bacpypes3.basetypes import DailySchedule, TimeValue
        from bacpypes3.constructeddata import ArrayOf
        from bacpypes3.primitivedata import Time

        if len(weekly) != 7:
            raise BacnetError("bad_schedule", "A weekly schedule needs exactly 7 days.")
        days = []
        for day in weekly:
            entries = [TimeValue(time=Time(_time_wire(e["time"])), value=_atomic_wire(e)) for e in day]
            days.append(DailySchedule(daySchedule=entries))
        what = f"write the weekly schedule of schedule:{instance}"
        result = await self._call(
            self._app.write_property(self._addr, self._oid("schedule", instance), "weekly-schedule",
                                     ArrayOf(DailySchedule)(days)),
            what,
        )
        if result is not None:
            raise _classify(Exception(str(result)), what)

    # ------------------------------------------------------- station history
    # ------------------------------------------------------------ control details (sequence evidence)
    LOOP_PROPS = ["object-name", "description", "present-value", "output-units", "manipulated-variable-reference",
                  "controlled-variable-reference", "controlled-variable-value", "controlled-variable-units",
                  "setpoint-reference", "setpoint", "action", "proportional-constant", "integral-constant",
                  "derivative-constant", "bias", "maximum-output", "minimum-output", "out-of-service"]
    LIMIT_PROPS = ["high-limit", "low-limit", "deadband", "limit-enable", "event-enable", "time-delay",
                   "notification-class", "alarm-value"]

    @staticmethod
    def _plain(value: Any) -> Any:
        """A property value as JSON-friendly data (numbers, text, lists), or None for an error."""
        from bacpypes3.primitivedata import Enumerated

        if value is None or isinstance(value, BacnetError):
            return None
        if isinstance(value, Enumerated):
            return clean_text(value)
        if isinstance(value, bool | str):
            return value
        if isinstance(value, int | float):
            return float(f"{value:.6g}") if isinstance(value, float) else value
        try:
            return float(f"{float(value):.6g}")
        except (TypeError, ValueError):
            pass
        if isinstance(value, list | tuple):
            return [BacnetClient._plain(v) for v in value]
        return clean_text(value)

    @staticmethod
    def _ref(value: Any) -> dict | None:
        """An ObjectPropertyReference (or a SetpointReference wrapping one) as {type, instance, property, device}."""
        if value is None or isinstance(value, BacnetError):
            return None
        inner = getattr(value, "setpointReference", None)
        if inner is not None or (hasattr(value, "setpointReference") and inner is None):
            value = inner
            if value is None:
                return None
        try:
            oid = value.objectIdentifier
            out = {"type": str(oid[0]), "instance": int(oid[1]),
                   "property": str(getattr(value, "propertyIdentifier", "present-value"))}
            dev = getattr(value, "deviceIdentifier", None)
            if dev is not None:
                out["device"] = int(dev[1])
            return out
        except Exception:
            return None

    async def read_loops(self) -> list[dict]:
        """Every BACnet Loop object the station exports: what it controls, its setpoint and output, its action
        and gains. Each one is a PID loop stated by the controller itself, the strongest evidence of a sequence."""
        loops = [i for t, i in await self.object_list_all() if t == "loop"]
        if not loops:
            return []
        data = await self._rpm_batched([("loop", i, list(self.LOOP_PROPS)) for i in loops], "read loop details",
                                       size=max(1, int(self.cfg["poller"]["rpm_batch"]) // 6))
        out = []
        for i in loops:
            p = data.get(("loop", i), {})
            item = {"instance": i}
            for prop in self.LOOP_PROPS:
                v = p.get(prop)
                if prop.endswith("-reference"):
                    item[prop.replace("-", "_")] = self._ref(v)
                else:
                    item[prop.replace("-", "_")] = self._plain(v)
            out.append(item)
        return out

    async def read_limits(self, objects: Iterable[tuple[str, int]]) -> dict[tuple[str, int], dict]:
        """Intrinsic alarm settings (high/low limit, deadband, which limits are enabled, delay, alarm value) for
        each object. Objects without intrinsic reporting just return nothing."""
        objs = [(t, int(i)) for t, i in objects]
        if not objs:
            return {}
        data = await self._rpm_batched([(t, i, list(self.LIMIT_PROPS)) for t, i in objs], "read alarm limits",
                                       size=max(1, int(self.cfg["poller"]["rpm_batch"]) // 4))
        out: dict = {}
        for key in objs:
            p = data.get(key, {})
            item = {prop.replace("-", "_"): self._plain(p.get(prop)) for prop in self.LIMIT_PROPS}
            if any(v is not None for v in item.values()):
                out[key] = item
        return out

    async def trend_logs(self) -> list[int]:
        """Instances of the Trend Log objects (exported station histories)."""
        return [i for t, i in await self.object_list_all() if t == "trend-log"]

    async def read_trendlog_meta(self, instances: Iterable[int]) -> list[TrendLogMeta]:
        """Name, size and source of each trend log."""
        instances = [int(i) for i in instances]
        props = ["object-name", "description", "enable", "record-count", "total-record-count",
                 "buffer-size", "log-interval", "log-device-object-property"]
        specs = [("trend-log", i, list(props)) for i in instances]
        data = await self._rpm_batched(specs, "read history details",
                                       size=max(1, int(self.cfg["poller"]["rpm_batch"]) // 5))
        out = []
        for i in instances:
            p = data.get(("trend-log", i), {})

            def good(key):
                v = p.get(key)
                return None if v is None or isinstance(v, BacnetError) else v

            def number(key):
                try:
                    return int(good(key))
                except (TypeError, ValueError):
                    return None

            ref: dict = {}
            ldop = good("log-device-object-property")
            try:
                oid = ldop.objectIdentifier
                if str(oid[0]) in OBJ_SHORT and str(ldop.propertyIdentifier) == "present-value":
                    dev = getattr(ldop, "deviceIdentifier", None)
                    ref = {"type": str(oid[0]), "instance": int(oid[1]),
                           "device": int(dev[1]) if dev is not None else None}
            except Exception:
                ref = {}
            interval = number("log-interval")  # hundredths of a second; 0 = logs on change
            enable = good("enable")
            out.append(TrendLogMeta(
                instance=i,
                name=str(good("object-name")) if good("object-name") is not None else f"TL:{i}",
                description=str(good("description") or ""),
                enabled=None if enable is None else bool(int(enable)),
                record_count=number("record-count"),
                total_record_count=number("total-record-count"),
                buffer_size=number("buffer-size"),
                log_interval_s=None if interval is None else interval / 100.0,
                ref=ref,
            ))
        return out

    async def read_log_page(self, instance: int, after: tuple | None, count: int, position: int = 1) -> LogPage:
        """Up to `count` records from a trend log buffer, oldest first.

        after=None reads by position, starting at `position` (1 = the oldest
        record still in the buffer). Otherwise `after` is a station-local stamp
        and the page holds the records newer than it (ReadRange by time). Both
        forms work on every Niagara history export; sequence numbers do not, so
        they are not used. The station sends as many records as fit in one reply
        and says whether more are waiting.
        """
        from bacpypes3.apdu import Range, ReadRangeACK, ReadRangeRequest
        from bacpypes3.basetypes import DateTime, LogRecord, RangeByPosition, RangeByTime
        from bacpypes3.constructeddata import ListOf
        from bacpypes3.primitivedata import Date, Time

        what = f"read history records from TL:{int(instance)}"
        if after is None:
            rng = Range(byPosition=RangeByPosition(referenceIndex=max(1, int(position)), count=int(count)))
        else:
            y, mo, d, h, mi, s, hs = after
            weekday = _dt.date(y, mo, d).isoweekday()
            rng = Range(byTime=RangeByTime(
                referenceTime=DateTime(date=Date((y - 1900, mo, d, weekday)), time=Time((h, mi, s, hs))),
                count=int(count),
            ))
        req = ReadRangeRequest(
            objectIdentifier=self._oid("trend-log", instance),
            propertyIdentifier="log-buffer",
            destination=self._addr,
        )
        req.range = rng
        resp = await self._call(self._app.request(req), what)
        if not isinstance(resp, ReadRangeACK):
            raise _classify(Exception(str(resp)), what)
        sent = int(resp.itemCount or 0)
        try:
            items = list(resp.itemData.cast_out(ListOf(LogRecord))) if sent else []
        except Exception as exc:
            raise BacnetError("decode", f"Could not decode the records returned for {what}: {exc}") from None
        records = []
        skipped = 0
        last_stamp = None
        for item in items:
            last_stamp = _stamp(item.timestamp) or last_stamp
            rec = _log_record(item)
            if rec is None or rec[0] is None:
                skipped += 1
            else:
                records.append(rec)
        flags = [int(b) for b in resp.resultFlags] + [0, 0, 0]
        first_seq = getattr(resp, "firstSequenceNumber", None)
        return LogPage(
            records=records,
            count=sent,
            first_item=bool(flags[0]),
            last_item=bool(flags[1]),
            more_items=bool(flags[2]),
            first_sequence=None if first_seq is None else int(first_seq),
            skipped=skipped,
            last_stamp=last_stamp,
        )

    async def read_log_adaptive(self, instance: int, after: tuple | None, count: int,
                                position: int = 1) -> tuple[LogPage, int]:
        """read_log_page, asking for fewer records when the station refuses the size.

        Returns (page, count that worked). A timeout is never retried here.
        """
        count = max(1, int(count))
        while True:
            try:
                return await self.read_log_page(instance, after, count, position), count
            except BacnetError as exc:
                if exc.kind == "timeout" or count == 1:
                    raise
                count = max(1, count // 2)

    async def read_device_clock(self) -> tuple | None:
        """The station's local date and time as a stamp, None if it will not say."""
        if self.device_instance is None:
            return None
        try:
            data = await self._rpm([("device", self.device_instance, ["local-date", "local-time"])],
                                   "read the station clock")
        except BacnetError as exc:
            if exc.kind == "timeout":
                raise
            return None
        p = data.get(("device", int(self.device_instance)), {})
        d, t = p.get("local-date"), p.get("local-time")
        if d is None or t is None or isinstance(d, BacnetError) or isinstance(t, BacnetError):
            return None

        class _DT:
            date, time = d, t

        return _stamp(_DT)

    # --------------------------------------------------------------- writes
    async def write_priority(self, object_type: str, instance: int, value: Any, priority: int) -> None:
        """Write present-value at a priority. value=None relinquishes the slot."""
        from bacpypes3.primitivedata import Null

        if not isinstance(priority, int) or not (MIN_WRITE_PRIORITY <= priority <= 16):
            raise BacnetError(
                "priority_refused",
                f"Priority {priority!r} refused. This client only writes priorities "
                f"{MIN_WRITE_PRIORITY}-16; 1-7 are reserved for life safety and critical control.",
            )
        if value is None:
            wire: Any = Null(())
        elif object_type in ANALOG:
            wire = float(value)
        elif object_type in BINARY:
            wire = "active" if int(value) else "inactive"
        elif object_type in MULTISTATE:
            wire = int(value)
        else:
            raise BacnetError("unsupported", f"Writes to {object_type} are not supported.")
        what = f"write {short_id(object_type, instance)} at priority {priority}"
        result = await self._call(
            self._app.write_property(
                self._addr, self._oid(object_type, instance), "present-value", wire, None, priority
            ),
            what,
        )
        if result is not None:
            # bacpypes3 returns error PDUs or marker strings instead of raising in a few paths
            raise _classify(Exception(str(result)), what)


# --------------------------------------------------------------------- CLI
async def _find(client: BacnetClient, ref: str) -> ObjectMeta:
    objs = await client.object_list()
    metas = await client.read_meta(objs)
    for m in metas:
        if m.name.lower() == ref.lower() or short_id(m.object_type, m.instance).lower() == ref.lower():
            return m
    raise BacnetError("unknown_object", f"No exported object named {ref!r}. Try: niagara-mcp-bacnet list")


def _fmt_pa(pa: list[Any]) -> str:
    active = [f"{i + 1}={v}" for i, v in enumerate(pa) if v is not None]
    return ", ".join(active) if active else "all 16 slots empty"


async def _cli(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    port = 47810
    if "--port" in args:
        idx = args.index("--port")
        port = int(args[idx + 1])
        del args[idx : idx + 2]
    cfg = load_config()
    prio = cfg.write_priority
    client = BacnetClient(cfg, local_port=port)
    try:
        await client.start()
        print(f"Local {client.local_address}  ->  JACE {client.jace_address}")
        if cmd == "whois":
            inst = await client.identify()
            print(f"JACE answered: device instance {inst}")
        elif cmd == "list":
            metas = await client.read_meta(await client.object_list())
            for m in metas:
                flag = "cmd" if m.commandable else "   "
                print(f"{short_id(m.object_type, m.instance):>8}  {flag}  {m.name:<32} {m.units:<26} {m.description}")
            print(f"{len(metas)} objects")
        elif cmd == "read":
            m = await _find(client, args[0])
            r = await client.read_one(m.object_type, m.instance)
            print(f"{m.name} = {r.value_text or r.value} {m.units}  flags=[{r.status_flags}]")
        elif cmd == "pa":
            m = await _find(client, args[0])
            print(f"{m.name}: {_fmt_pa(await client.read_priority_array(m.object_type, m.instance))}")
        elif cmd == "histories":
            logs = await client.read_trendlog_meta(await client.trend_logs())
            for t in logs:
                every = "on change" if not t.log_interval_s else f"every {t.log_interval_s:g} s"
                source = short_id(t.ref["type"], t.ref["instance"]) if t.ref else "-"
                print(f"{'TL:' + str(t.instance):>8}  {t.name:<40} {t.record_count if t.record_count is not None else '?':>7} records  "
                      f"{every:<14} logs {source}")
            print(f"{len(logs)} histories exported")
        elif cmd == "history":
            logs = await client.read_trendlog_meta(await client.trend_logs())
            ref = args[0].lower()
            hit = [t for t in logs if t.name.lower() == ref or f"tl:{t.instance}" == ref
                   or t.name.lower().rsplit("/", 1)[-1] == ref]
            if not hit:
                raise BacnetError("unknown_object", f"No exported history named {args[0]!r}. Try: niagara-mcp-bacnet histories")
            want = max(1, int(args[1]) if len(args) > 1 else 10)
            total = hit[0].record_count or 0
            position = max(1, total - want + 1)
            records: list[tuple] = []
            while len(records) < want:
                page, _ = await client.read_log_adaptive(hit[0].instance, None, want - len(records), position)
                if not page.count:
                    break
                records += page.records
                position += page.count
                if page.last_item:
                    break
            print(f"{hit[0].name}: {total} records on the station; newest {len(records)} (station local time)")
            for stamp, value, flags, kind in records:
                y, mo, d, h, mi, s, hs = stamp
                shown = value if kind == "value" else f"({kind})"
                print(f"  {y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}  {shown}  {flags}")
        elif cmd in ("write", "release"):
            m = await _find(client, args[0])
            entry = cfg.allow_entry(m.name)
            if entry is None:
                print(f"REFUSED: {m.name} is not in writes.allowlist in config.yaml")
                return 2
            value = None
            if cmd == "write":
                value = float(args[1])
                lo, hi = entry.get("min"), entry.get("max")
                if lo is not None and not (float(lo) <= value <= float(hi)):
                    print(f"REFUSED: {value} is outside the allowed range {lo} to {hi}")
                    return 2
            await client.write_priority(m.object_type, m.instance, value, prio)
            r = await client.read_one(m.object_type, m.instance)
            pa = await client.read_priority_array(m.object_type, m.instance)
            print(f"{'Wrote ' + str(value) if cmd == 'write' else 'Released'} at priority {prio}")
            print(f"Read back: {m.name} = {r.value_text or r.value}   priority array: {_fmt_pa(pa)}")
        else:
            print(f"Unknown command {cmd!r}\n{__doc__}")
            return 2
        return 0
    except BacnetError as exc:
        print(f"ERROR ({exc.kind}): {exc.message}")
        return 1
    finally:
        await client.stop()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING)
    return asyncio.run(_cli(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    sys.exit(main())

"""Points-list importers: what the engineering tool says the controller should have.

Formats every bolt-on can use:
  ede    BACnet EDE (Engineering Data Exchange, B.I.G.-EU), the ';' separated export many
         engineering tools write (keyname; device obj.-instance; object-name; object-type; ...)
  csv    any CSV/TSV points list with a header row naming the object name, type and instance
  xlsx   the same as an Excel sheet (first sheet with a usable header row)

Vendor modules may register more parsers with register(); each returns ImportResult.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

MAX_BYTES = 20_000_000
ALLOWED_SUFFIXES = {".csv", ".txt", ".tsv", ".ede", ".xlsx", ".xlsm"}

# BACnet object-type enumeration (ASHRAE 135 clause 21), names as bacpypes3 spells them
OBJECT_TYPES = {
    0: "analog-input", 1: "analog-output", 2: "analog-value", 3: "binary-input", 4: "binary-output",
    5: "binary-value", 6: "calendar", 8: "device", 10: "file", 13: "multi-state-input",
    14: "multi-state-output", 15: "notification-class", 17: "schedule", 19: "multi-state-value",
    20: "trend-log", 40: "characterstring-value", 45: "integer-value", 46: "large-analog-value",
    47: "octetstring-value", 48: "positive-integer-value",
}
try:  # the full table from bacpypes3 when it is installed
    from bacpypes3.primitivedata import ObjectType as _OT

    for _k, _v in _OT._enum_map.items():  # type: ignore[attr-defined]
        if isinstance(_v, int) and "-" in _k:
            OBJECT_TYPES[_v] = _k
except Exception:  # pragma: no cover
    pass
# the point types the poller stores; only these are compared with the station
POINT_TYPES = {"analog-input", "analog-output", "analog-value", "binary-input", "binary-output", "binary-value",
               "multi-state-input", "multi-state-output", "multi-state-value"}
SHORT = {"AI": "analog-input", "AO": "analog-output", "AV": "analog-value", "BI": "binary-input",
         "BO": "binary-output", "BV": "binary-value", "MI": "multi-state-input", "MSI": "multi-state-input",
         "MO": "multi-state-output", "MSO": "multi-state-output", "MV": "multi-state-value",
         "MSV": "multi-state-value", "SCH": "schedule", "SCHED": "schedule", "CAL": "calendar", "TL": "trend-log",
         "TLOG": "trend-log", "NC": "notification-class", "DEV": "device", "IV": "integer-value",
         "PIV": "positive-integer-value", "CSV": "characterstring-value", "LAV": "large-analog-value"}


@dataclass
class ImportedPoint:
    name: str
    object_type: str | None
    instance: int | None
    device_instance: int | None = None
    description: str = ""
    units: str = ""
    settable: bool | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class ImportResult:
    format: str
    points: list[ImportedPoint]
    warnings: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


_PARSERS: dict[str, tuple[str, Callable[[Path], ImportResult]]] = {}


def register(name: str, description: str, fn: Callable[[Path], ImportResult]) -> None:
    _PARSERS[name] = (description, fn)


def formats() -> dict[str, str]:
    return {k: v[0] for k, v in _PARSERS.items()}


# ------------------------------------------------------------------ helpers
def object_type(text) -> str | None:
    """'AV', 'analogValue', 'Analog Value', '2', 'analog-value' -> 'analog-value'."""
    if text is None:
        return None
    s = str(text).strip()
    if not s:
        return None
    if s.isdigit():
        return OBJECT_TYPES.get(int(s))
    up = re.sub(r"[^A-Za-z]", "", s).upper()
    if up in SHORT:
        return SHORT[up]
    low = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", s).lower()
    low = re.sub(r"[\s_]+", "-", low)
    low = {"character-string-value": "characterstring-value", "octet-string-value": "octetstring-value"}.get(low, low)
    if low in OBJECT_TYPES.values():
        return low
    return None


def parse_object_id(text) -> tuple[str | None, int | None]:
    """'AV:12', 'AV12', 'analog-value,12', 'analogValue 12' -> ('analog-value', 12)."""
    s = str(text or "").strip()
    m = re.match(r"^([A-Za-z][A-Za-z\- _]*?)[\s:,_\-]*(\d+)$", s)
    if not m:
        return None, None
    return object_type(m.group(1)), int(m.group(2))


_UNIT_NAMES: dict[int, str] | None = None


def unit_name(code) -> str:
    """BACnet engineering-units number -> name (via bacpypes3's enumeration), else the text as given."""
    global _UNIT_NAMES
    s = str(code or "").strip()
    if not s.isdigit():
        return s
    if _UNIT_NAMES is None:
        _UNIT_NAMES = {}
        try:
            from bacpypes3.basetypes import EngineeringUnits

            for k, v in EngineeringUnits._enum_map.items():  # type: ignore[attr-defined]
                # each code appears as 'degrees-celsius' and 'degreesCelsius'; keep the hyphenated form
                if isinstance(v, int) and (v not in _UNIT_NAMES or "-" in k):
                    _UNIT_NAMES[v] = k
        except Exception:  # pragma: no cover - bacpypes3 internals differ
            pass
    return _UNIT_NAMES.get(int(s), s)


def _to_int(v) -> int | None:
    s = str(v if v is not None else "").strip()
    if re.fullmatch(r"\d+(\.0+)?", s):
        return int(float(s))
    return None


def _truthy(v) -> bool | None:
    s = str(v if v is not None else "").strip().lower()
    if s in ("y", "yes", "true", "1", "x", "w", "rw", "settable", "commandable"):
        return True
    if s in ("n", "no", "false", "0", "r", "ro"):
        return False
    return None


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Excel's "Unicode Text" saves UTF-16
        return raw.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _sniff_delim(text: str) -> str:
    sample = "\n".join(text.splitlines()[:40])
    counts = {d: sample.count(d) for d in (";", ",", "\t", "|")}
    return max(counts, key=counts.get)


# ------------------------------------------------------------------ EDE
EDE_COLUMNS = ["keyname", "device obj.-instance", "object-name", "object-type", "object-instance", "description",
               "present-value-default", "min-present-value", "max-present-value", "settable", "supports cov",
               "hi-limit", "low-limit", "state-text-reference", "unit-code", "vendor-specific-address",
               "notification-class"]


def looks_like_ede(text: str) -> bool:
    head = text[:4000].lower()
    return "engineering-data-exchange" in head or ("project_name" in head and "object-name" in head) or \
        bool(re.search(r"device obj\.?-instance", head))


def parse_ede(path: Path) -> ImportResult:
    text = _read_text(path)
    delim = ";" if text.count(";") >= text.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    meta: dict = {}
    cols: list[str] | None = None
    out: list[ImportedPoint] = []
    warns: list[str] = []
    for n, row in enumerate(rows, 1):
        if not row or not any(c.strip() for c in row):
            continue
        first = row[0].strip()
        low = [c.strip().lower().lstrip("#").strip() for c in row]
        if first.upper() in ("PROJECT_NAME", "VERSION_OF_REFERENCEFILE", "TIMESTAMP_OF_LAST_CHANGE",
                             "AUTHOR_OF_LAST_CHANGE", "VERSION_OF_LAYOUT") and len(row) > 1:
            meta[first.lower()] = row[1].strip()
            continue
        if "object-name" in low and "object-type" in low:
            cols = low
            continue
        if first.startswith("#"):
            continue
        if cols is None:
            cols = EDE_COLUMNS  # some writers leave the header out
        rec = {cols[i]: row[i].strip() for i in range(min(len(cols), len(row)))}
        otype = object_type(rec.get("object-type"))
        inst = _to_int(rec.get("object-instance"))
        name = rec.get("object-name") or rec.get("keyname") or ""
        if not name or (otype is None and inst is None):
            warns.append(f"line {n}: skipped (no object name, type or instance)")
            continue
        if otype == "device":
            continue
        extra = {k: v for k, v in rec.items() if v and k in ("keyname", "present-value-default", "min-present-value",
                                                              "max-present-value", "hi-limit", "low-limit",
                                                              "state-text-reference", "vendor-specific-address",
                                                              "notification-class", "supports cov")}
        out.append(ImportedPoint(name=name, object_type=otype, instance=inst,
                                 device_instance=_to_int(rec.get("device obj.-instance")),
                                 description=rec.get("description", ""), units=unit_name(rec.get("unit-code")),
                                 settable=_truthy(rec.get("settable")), extra=extra))
    if not out:
        warns.append("no objects found; is this an EDE data file (not the state-text or unit file)?")
    return ImportResult("ede", out, warns, meta)


# ------------------------------------------------------------------ CSV / Excel
ALIASES = {
    "name": ("object name", "object-name", "objectname", "point name", "pointname", "bacnet name", "name",
             "point", "tag", "tag name"),
    "type": ("object type", "object-type", "objecttype", "obj type", "bacnet type", "type", "point type"),
    "instance": ("object instance", "object-instance", "objectinstance", "instance", "inst", "bacnet instance",
                 "instance number", "obj inst"),
    "id": ("object id", "objectid", "object identifier", "bacnet object", "bacnet id", "object", "address",
           "bacnet address"),
    "device": ("device instance", "device obj.-instance", "device id", "deviceid", "device", "controller instance",
               "device object instance"),
    "description": ("description", "desc", "point description", "comment"),
    "units": ("units", "unit", "eng units", "engineering units", "unit-code", "uom"),
    "settable": ("settable", "commandable", "writable", "writeable", "r/w", "access"),
    "io": ("i/o", "io", "io type", "i/o type", "signal", "terminal", "channel", "hardware"),
    "equip": ("equipment", "equip", "unit tag", "system", "controller", "device name"),
}


def _map_header(row: list[str]) -> dict[str, int]:
    norm = [re.sub(r"\s+", " ", str(c or "").strip().lower().replace("_", " ")) for c in row]
    found: dict[str, int] = {}
    for key, names in ALIASES.items():
        for want in names:
            if want in norm and norm.index(want) not in found.values():
                found[key] = norm.index(want)
                break
    return found


def _rows_to_points(rows: list[list], fmt: str) -> ImportResult:
    header_at, cols = None, {}
    for i, row in enumerate(rows[:30]):
        m = _map_header([str(c) if c is not None else "" for c in row])
        if "name" in m and ("type" in m or "instance" in m or "id" in m):
            header_at, cols = i, m
            break
    if header_at is None:
        return ImportResult(fmt, [], ["no header row found: need columns for the object name and its type and "
                                      "instance (or a combined object id such as AV:12)"])
    out: list[ImportedPoint] = []
    warns: list[str] = []
    for n, row in enumerate(rows[header_at + 1:], header_at + 2):
        cell = lambda k: (str(row[cols[k]]).strip() if k in cols and cols[k] < len(row) and row[cols[k]] is not None else "")  # noqa: E731
        name = cell("name")
        if not name:
            continue
        otype = object_type(cell("type")) if "type" in cols else None
        inst = _to_int(cell("instance")) if "instance" in cols else None
        if (otype is None or inst is None) and "id" in cols:
            t2, i2 = parse_object_id(cell("id"))
            otype, inst = otype or t2, inst if inst is not None else i2
        if otype is None and inst is None and "type" in cols:
            t2, i2 = parse_object_id(cell("type"))
            otype, inst = t2, i2
        if otype is None and inst is None:
            warns.append(f"row {n} ({name}): no object type or instance")
        extra = {k: cell(k) for k in ("io", "equip") if cell(k)}
        out.append(ImportedPoint(name=name, object_type=otype, instance=inst, device_instance=_to_int(cell("device")),
                                 description=cell("description"), units=unit_name(cell("units")),
                                 settable=_truthy(cell("settable")), extra=extra))
    return ImportResult(fmt, out, warns[:50] + ([f"... {len(warns) - 50} more"] if len(warns) > 50 else []))


def parse_csv(path: Path) -> ImportResult:
    text = _read_text(path)
    rows = list(csv.reader(io.StringIO(text), delimiter=_sniff_delim(text)))
    return _rows_to_points(rows, "csv")


def parse_xlsx(path: Path) -> ImportResult:
    try:
        import openpyxl
    except ImportError:
        return ImportResult("xlsx", [], ["openpyxl is not installed: run setup again, or save the sheet as CSV"])
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        best: ImportResult | None = None
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            res = _rows_to_points(rows, "xlsx")
            if res.points:
                res.meta["sheet"] = ws.title
                return res
            best = best or res
        return best or ImportResult("xlsx", [], ["the workbook has no sheets"])
    finally:
        wb.close()


register("ede", "BACnet EDE (Engineering Data Exchange) ';' file", parse_ede)
register("csv", "CSV/TSV points list with a header row", parse_csv)
register("xlsx", "Excel points list (first sheet with a usable header row)", parse_xlsx)


def load(path: str | Path, fmt: str = "auto") -> ImportResult:
    p = Path(path).expanduser()
    if not p.is_file():
        raise ValueError(f"No such file: {p}")
    if p.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError(f"{p.name}: points lists are read from {', '.join(sorted(ALLOWED_SUFFIXES))} files")
    if p.stat().st_size > MAX_BYTES:
        raise ValueError(f"{p.name} is larger than {MAX_BYTES // 1_000_000} MB")
    if fmt == "auto":
        suffix = p.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            fmt = "xlsx"
        elif suffix == ".ede" or looks_like_ede(_read_text(p)):
            fmt = "ede"
        else:
            fmt = "csv"
    if fmt not in _PARSERS:
        raise ValueError(f"Unknown format {fmt!r}. Formats: {', '.join(_PARSERS)}")
    try:
        return _PARSERS[fmt][1](p)
    except ValueError:
        raise
    except Exception as exc:  # a corrupt or renamed workbook, an odd CSV dialect
        raise ValueError(f"{p.name} could not be read as {fmt}: {exc.__class__.__name__}: {exc}") from None


# ------------------------------------------------------------------ compare
def compare(expected: list[dict], station: list[dict], limit: int = 50) -> dict:
    """Engineering points list vs what the station exports.

    Rows are dicts with name, object_type, instance, units and (station) commandable /
    (expected) settable. Matched on object type + instance first, then on name.
    """
    skipped = [e for e in expected if e.get("object_type") and e["object_type"] not in POINT_TYPES]
    expected = [e for e in expected if not (e.get("object_type") and e["object_type"] not in POINT_TYPES)]
    by_id = {(s["object_type"], s["instance"]): s for s in station}
    by_name = {str(s["name"]).lower(): s for s in station}
    used: set[int] = set()
    missing, renamed, units_differ, not_commandable = [], [], [], []
    matched = 0
    for e in expected:
        s = None
        if e.get("object_type") and e.get("instance") is not None:
            s = by_id.get((e["object_type"], e["instance"]))
        how = "object"
        if s is None:
            s = by_name.get(str(e["name"]).lower())
            how = "name"
        if s is None or id(s) in used:
            missing.append(_label(e))
            continue
        used.add(id(s))
        matched += 1
        if how == "object" and str(s["name"]) != str(e["name"]):
            renamed.append({"expected": e["name"], "station": s["name"], "object": _oid(s)})
        if how == "name" and e.get("object_type") and (s["object_type"], s["instance"]) != (e["object_type"], e.get("instance")):
            renamed.append({"expected": _label(e), "station": _label(s), "note": "same name, different object"})
        eu, su = _unit_key(e.get("units")), _unit_key(s.get("units"))
        if eu and su and eu != su:
            units_differ.append({"point": s["name"], "expected": e.get("units"), "station": s.get("units")})
        if e.get("settable") and not s.get("commandable"):
            not_commandable.append(s["name"])
    extra = [_label(s) for s in station if id(s) not in used]

    def cap(items: list) -> list:
        return items[:limit] + ([f"... {len(items) - limit} more"] if len(items) > limit else [])

    return {
        "expected": len(expected), "station": len(station), "matched": matched,
        "missing_on_station": cap(missing), "not_in_list": cap(extra), "renamed": cap(renamed),
        "units_differ": cap(units_differ), "settable_but_not_commandable": cap(not_commandable),
        "counts": {"missing_on_station": len(missing), "not_in_list": len(extra), "renamed": len(renamed),
                   "units_differ": len(units_differ), "settable_but_not_commandable": len(not_commandable)},
        **({"not_compared": {"count": len(skipped), "why": "schedules, calendars, trend logs and other non-point "
                                                          "objects are not polled, so they are not compared"}}
           if skipped else {}),
    }


def _oid(r: dict) -> str:
    t = r.get("object_type")
    short = {v: k for k, v in SHORT.items() if len(k) <= 3}.get(t, t or "?")
    return f"{short}:{r.get('instance') if r.get('instance') is not None else '?'}"


def _label(r: dict) -> str:
    return f"{r['name']} ({_oid(r)})"


def _unit_key(u) -> str:
    s = str(u or "").strip().lower()
    if s in ("", "no-units", "none", "n/a", "-"):
        return ""
    aliases = {"°c": "degrees-celsius", "degc": "degrees-celsius", "deg c": "degrees-celsius", "c": "degrees-celsius",
               "°f": "degrees-fahrenheit", "degf": "degrees-fahrenheit", "deg f": "degrees-fahrenheit",
               "f": "degrees-fahrenheit", "%": "percent", "pct": "percent", "%rh": "percent-relative-humidity",
               "pa": "pascals", "in wc": "inches-of-water", "inwc": "inches-of-water", "cfm": "cubic-feet-per-minute",
               "l/s": "liters-per-second", "kw": "kilowatts", "kwh": "kilowatt-hours", "ppm": "parts-per-million"}
    return aliases.get(s, s)

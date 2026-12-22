"""Automatic Haystack 4 tagging of BACnet points.

Over BACnet the station only sends object name, description, units and object
type, so tags are worked out from those:

    tokenize -> expand abbreviations -> interpret -> group into equipment
             -> merge with imported Niagara tags -> score -> accept or queue for review

Haystack tags are the master record. Brick classes are derived from them
(see brick.py). Precedence is manual approvals, then Niagara tags, then rules.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from . import db

# --------------------------------------------------------------- vocabulary
# token -> concept atoms. Site-specific additions live in the abbrev table.
ABBREV_SEED: dict[str, list[str]] = {
    # air streams
    "sa": ["discharge", "air"], "da": ["discharge", "air"], "sat": ["discharge", "air", "temp"],
    "dat": ["discharge", "air", "temp"], "ra": ["return", "air"], "rat": ["return", "air", "temp"],
    "ma": ["mixed", "air"], "mat": ["mixed", "air", "temp"], "oa": ["outside", "air"],
    "oat": ["outside", "air", "temp"], "ea": ["exhaust", "air"], "eat": ["exhaust", "air", "temp"],
    "zn": ["zone"], "z": ["zone"], "znt": ["zone", "air", "temp"], "zt": ["zone", "air", "temp"],
    "rm": ["zone"], "rmt": ["zone", "air", "temp"], "room": ["zone"], "space": ["zone"], "spc": ["zone"],
    "supply": ["supply"], "discharge": ["discharge"], "return": ["return"], "mixed": ["mixed"],
    "outside": ["outside"], "outdoor": ["outside"], "exhaust": ["exhaust"], "zone": ["zone"],
    "air": ["air"], "duct": ["discharge", "air"],
    "dsp": ["discharge", "air", "pressure"], "sasp": ["discharge", "air", "pressure"],
    "bsp": ["zone", "air", "pressure"],
    # water
    "chw": ["chilled", "water"], "chws": ["chilled", "water", "leaving"],
    "chwr": ["chilled", "water", "entering"], "chwst": ["chilled", "water", "leaving", "temp"],
    "chwrt": ["chilled", "water", "entering", "temp"],
    "hw": ["hot", "water"], "hhw": ["hot", "water"], "hws": ["hot", "water", "leaving"],
    "hwr": ["hot", "water", "entering"], "hwst": ["hot", "water", "leaving", "temp"],
    "hwrt": ["hot", "water", "entering", "temp"],
    "cw": ["condenser", "water"], "cws": ["condenser", "water", "leaving"],
    "cwr": ["condenser", "water", "entering"], "dhw": ["domestic", "hot", "water"],
    "chilled": ["chilled"], "hot": ["hot"], "condenser": ["condenser"], "water": ["water"],
    "leaving": ["leaving"], "entering": ["entering"], "lwt": ["water", "leaving", "temp"],
    "ewt": ["water", "entering", "temp"],
    # quantities
    "t": ["temp"], "temp": ["temp"], "tmp": ["temp"], "temperature": ["temp"],
    "press": ["pressure"], "pres": ["pressure"], "pressure": ["pressure"], "static": ["pressure"],
    "dp": ["delta", "pressure"], "differential": ["delta"], "diff": ["delta"],
    "rh": ["humidity"], "hum": ["humidity"], "humidity": ["humidity"],
    "carbondioxide": ["co2"], "flow": ["flow"], "flw": ["flow"], "airflow": ["air", "flow"],
    "cfm": ["air", "flow"], "af": ["air", "flow"], "spd": ["speed"], "speed": ["speed"],
    "vfd": ["speed"], "hz": ["freq"], "freq": ["freq"], "frequency": ["freq"],
    "kw": ["power"], "power": ["power"], "kwh": ["energy"], "energy": ["energy"],
    "amps": ["current"], "amp": ["current"], "current": ["current"], "volt": ["volt"], "volts": ["volt"],
    "voltage": ["volt"], "pos": ["position"], "position": ["position"],
    # devices
    "sf": ["discharge", "fan"], "saf": ["discharge", "fan"], "rf": ["return", "fan"],
    "raf": ["return", "fan"], "ef": ["exhaust", "fan"], "fan": ["fan"],
    "dmpr": ["damper"], "dpr": ["damper"], "dmp": ["damper"], "damper": ["damper"],
    "oad": ["outside", "damper"], "rad": ["return", "damper"], "ead": ["exhaust", "damper"],
    "mad": ["mixed", "damper"],
    "vlv": ["valve"], "valve": ["valve"], "vlve": ["valve"],
    "ccv": ["chilled", "water", "valve"], "hcv": ["hot", "water", "valve"],
    "clgvlv": ["chilled", "water", "valve"], "htgvlv": ["hot", "water", "valve"],
    "pmp": ["pump"], "pump": ["pump"], "hwp": ["hot", "water", "pump"],
    "chwp": ["chilled", "water", "pump"], "cwp": ["condenser", "water", "pump"],
    "filter": ["filter"], "fltr": ["filter"], "fil": ["filter"], "coil": ["coil"],
    "clg": ["cool"], "cool": ["cool"], "cooling": ["cool"],
    "htg": ["heat"], "heat": ["heat"], "heating": ["heat"],
    # functions and states
    "sp": ["sp"], "stpt": ["sp"], "setpt": ["sp"], "setpoint": ["sp"], "spt": ["sp"], "set": ["sp"],
    "cmd": ["cmd"], "command": ["cmd"], "ss": ["run", "cmd"], "start": ["run"], "stop": ["run"],
    "ena": ["enable"], "enable": ["enable"], "enbl": ["enable"], "en": ["enable"],
    "sts": ["status"], "status": ["status"], "stat": ["status"], "st": ["status"],
    "fbk": ["status"], "feedback": ["status"], "proof": ["status"],
    "run": ["run"], "running": ["run"],
    "alm": ["alarm"], "alarm": ["alarm"], "fault": ["alarm"], "flt": ["alarm"], "fail": ["alarm"],
    "occ": ["occupied"], "occupied": ["occupied"], "occupancy": ["occupied"], "unocc": ["unoccupied"],
    "min": ["min"], "max": ["max"], "eff": ["effective"], "effective": ["effective"],
    "avg": ["avg"], "average": ["avg"],
    # electrical metering
    "kva": ["power", "apparent"], "va": ["power", "apparent"], "kvar": ["power", "reactive"],
    "var": ["power", "reactive"], "mw": ["power"], "mwh": ["energy"], "wh": ["energy"],
    "kvah": ["energy", "apparent"], "kvarh": ["energy", "reactive"], "kv": ["volt"],
    "pf": ["pf"], "powerfactor": ["pf"], "factor": ["factor"], "demand": ["demand"], "dmd": ["demand"],
    "active": ["active"], "real": ["active"], "reactive": ["reactive"], "apparent": ["apparent"],
    "imported": ["import"], "import": ["import"], "delivered": ["import"], "consumed": ["import"],
    "exported": ["export"], "export": ["export"], "received": ["export"], "generated": ["export"],
    "net": ["net"], "sum": ["total"], "total": ["total"], "tot": ["total"],
    "ac": ["ac"], "dc": ["dc"], "elec": ["elec"], "electric": ["elec"], "electrical": ["elec"],
    "line": ["line"], "mains": ["line"],
}

# words that carry no meaning in a point name
STOPWORDS = {"to", "of", "the", "and", "for"}

# name prefix -> equipment kind
EQUIP_PREFIX: dict[str, str] = {
    "ahu": "ahu", "ah": "ahu", "rtu": "rtu", "mau": "mau", "mua": "mau", "vav": "vav",
    "fcu": "fcu", "fc": "fcu", "blr": "boiler", "boiler": "boiler", "chlr": "chiller",
    "chiller": "chiller", "ch": "chiller", "ct": "coolingTower", "hwp": "hwPump",
    "chwp": "chwPump", "cwp": "cwPump", "pmp": "pump", "pump": "pump", "ef": "exhaustFan",
    "sf": "supplyFan", "rf": "returnFan", "hx": "heatExchanger", "uh": "unitHeater",
    "cuh": "unitHeater", "hrv": "hrv", "erv": "hrv", "fpb": "vav",
    "pm": "elecMeter", "mtr": "elecMeter", "meter": "elecMeter", "em": "elecMeter", "pqm": "elecMeter",
}

# kind -> label, Haystack markers, fallback Brick class
EQUIP_DEFS: dict[str, dict] = {
    "ahu": {"label": "AHU", "tags": ["ahu"], "brick": "AHU"},
    "rtu": {"label": "RTU", "tags": ["ahu", "rtu"], "brick": "RTU"},
    "mau": {"label": "MAU", "tags": ["ahu", "mau"], "brick": "MAU"},
    "vav": {"label": "VAV", "tags": ["vav"], "brick": "VAV"},
    "fcu": {"label": "FCU", "tags": ["fcu"], "brick": "FCU"},
    "boiler": {"label": "BLR", "tags": ["boiler", "hot", "water"], "brick": "Boiler"},
    "chiller": {"label": "CH", "tags": ["chiller"], "brick": "Chiller"},
    "coolingTower": {"label": "CT", "tags": ["coolingTower"], "brick": "Cooling_Tower"},
    "hwPump": {"label": "HWP", "tags": ["pump", "motor", "hot", "water"], "brick": "Hot_Water_Pump"},
    "chwPump": {"label": "CHWP", "tags": ["pump", "motor", "chilled", "water"], "brick": "Chilled_Water_Pump"},
    "cwPump": {"label": "CWP", "tags": ["pump", "motor", "condenser", "water"], "brick": "Condenser_Water_Pump"},
    "pump": {"label": "P", "tags": ["pump", "motor"], "brick": "Pump"},
    "exhaustFan": {"label": "EF", "tags": ["fan", "motor", "exhaust"], "brick": "Exhaust_Fan"},
    "supplyFan": {"label": "SF", "tags": ["fan", "motor", "discharge"], "brick": "Supply_Fan"},
    "returnFan": {"label": "RF", "tags": ["fan", "motor", "return"], "brick": "Return_Fan"},
    "heatExchanger": {"label": "HX", "tags": ["heatExchanger"], "brick": "Heat_Exchanger"},
    "unitHeater": {"label": "UH", "tags": ["unitHeater"], "brick": "Unit_Heater"},
    "hrv": {"label": "HRV", "tags": ["ahu", "heatRecovery"], "brick": "AHU"},  # Brick 1.5 has no HRV class
    "elecMeter": {"label": "PM", "tags": ["elec", "meter"], "brick": "Electrical_Meter"},
}

# BACnet engineering units -> (symbol, quantity)
UNITS: dict[str, tuple[str, str]] = {
    "degrees-celsius": ("°C", "temp"), "degrees-fahrenheit": ("°F", "temp"),
    "degrees-kelvin": ("K", "temp"), "delta-degrees-kelvin": ("ΔK", "temp"),
    "delta-degrees-fahrenheit": ("Δ°F", "temp"),
    "pascals": ("Pa", "pressure"), "kilopascals": ("kPa", "pressure"),
    "hectopascals": ("hPa", "pressure"), "millibars": ("mbar", "pressure"), "bars": ("bar", "pressure"),
    "pounds-force-per-square-inch": ("psi", "pressure"), "inches-of-water": ("inH₂O", "pressure"),
    "percent": ("%", "percent"), "percent-relative-humidity": ("%RH", "humidity"),
    "liters-per-second": ("L/s", "flow"), "liters-per-minute": ("L/min", "flow"),
    "cubic-feet-per-minute": ("cfm", "flow"), "cubic-meters-per-hour": ("m³/h", "flow"),
    "cubic-meters-per-second": ("m³/s", "flow"), "us-gallons-per-minute": ("gpm", "flow"),
    "parts-per-million": ("ppm", "co2"), "kilowatts": ("kW", "power"), "watts": ("W", "power"),
    "kilowatt-hours": ("kWh", "energy"), "amperes": ("A", "current"), "volts": ("V", "volt"),
    "hertz": ("Hz", "freq"), "revolutions-per-minute": ("rpm", "speed"), "no-units": ("", ""),
    "megawatts": ("MW", "power"), "kilovolt-amperes": ("kVA", "power"), "volt-amperes": ("VA", "power"),
    "megavolt-amperes": ("MVA", "power"), "kilovolt-amperes-reactive": ("kvar", "power"),
    "volt-amperes-reactive": ("var", "power"), "megawatt-hours": ("MWh", "energy"), "watt-hours": ("Wh", "energy"),
    "kilovolt-ampere-hours": ("kVAh", "energy"), "kilovolt-ampere-hours-reactive": ("kvarh", "energy"),
    "kilovolts": ("kV", "volt"), "millivolts": ("mV", "volt"), "milliamperes": ("mA", "current"),
    "power-factor": ("PF", "pf"),
}

FUNCTIONS = ("sensor", "cmd", "sp")
QUANTITIES = ("temp", "pressure", "humidity", "flow", "co2", "speed", "pf", "power", "energy", "current", "volt", "freq")
# quantities that describe the electrical supply itself, with no air stream or water loop behind them
ELEC = ("pf", "power", "energy", "current", "volt", "freq")
STREAMS = ("discharge", "return", "mixed", "outside", "exhaust", "zone")
WATER_KINDS = ("chilled", "hot", "condenser", "domestic")
SIDES = ("leaving", "entering")
DEVICES = ("fan", "damper", "valve", "pump", "filter")
# tags that are mutually exclusive within their group; used to spot conflicts
DIMENSIONS: dict[str, tuple[str, ...]] = {
    "function": FUNCTIONS, "air stream": STREAMS, "water type": WATER_KINDS,
    "water side": SIDES, "quantity": QUANTITIES, "device": DEVICES,
}
# value tags and bookkeeping tags that say nothing about what the point is
NON_SEMANTIC = {"point", "cur", "his", "writable", "kind", "unit", "dis", "navName", "bacnetCur",
                "equipRef", "siteRef", "id", "curVal", "curStatus", "tz", "axSlotPath", "axType",
                "actions", "precision", "enum", "minVal", "maxVal", "hisInterpolate"}


NIAGARA_SLOT_RE = re.compile(r"^Drivers\.[^.]+\.([^.]+)\.points\.(.+)$")


def unit_symbol(units: str) -> str:
    return UNITS.get(units or "", (units or "", ""))[0]


def unit_quantity(units: str) -> str:
    return UNITS.get(units or "", ("", ""))[1]


# ---------------------------------------------------------------- tokenizing
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def tokenize(text: str) -> list[str]:
    """Split on _ - . space / and camelCase: 'AHU1_SatSp' -> ['AHU','1','Sat','Sp']."""
    text = re.sub(r"(?i)co2", " carbondioxide ", text or "")
    out: list[str] = []
    for part in re.split(r"[\s_\-./:\\,()]+", text):
        out.extend(_CAMEL.findall(part))
    return out


def norm_key(text: str) -> str:
    """Comparison key for equipment names: 'AHU-01', 'ahu_1', 'AHU1' -> 'AHU-1'."""
    parts = []
    for tok in tokenize(text):
        parts.append(str(int(tok)) if tok.isdigit() else tok.upper())
    return "-".join(parts)


def load_abbrev(conn: sqlite3.Connection | None) -> dict[str, list[str]]:
    table = dict(ABBREV_SEED)
    if conn is not None:
        for row in conn.execute("SELECT token, expansion FROM abbrev"):
            table[row["token"].lower()] = row["expansion"].split()
    return table


def split_equip(tokens: list[str]) -> tuple[dict | None, list[str]]:
    """Leading 'AHU','1' or 'VAV','2','01' -> equipment, plus the remaining tokens."""
    if not tokens:
        return None, tokens
    kind = EQUIP_PREFIX.get(tokens[0].lower())
    if kind is None:
        return None, tokens
    nums = []
    idx = 1
    while idx < len(tokens) and tokens[idx].isdigit():
        nums.append(tokens[idx])
        idx += 1
    if not nums:
        return None, tokens
    label = EQUIP_DEFS[kind]["label"]
    return {"id": f"{label}-{'-'.join(nums)}", "kind": kind, "dis": f"{label}-{'-'.join(nums)}"}, tokens[idx:]


# whole-token shorthand for a phase reference
_PHASE_WORDS = {
    "ln": "L-N", "lln": "L-N", "vln": "L-N", "ll": "L-L", "vll": "L-L",
    "van": "L1-N", "vbn": "L2-N", "vcn": "L3-N", "vab": "L1-L2", "vbc": "L2-L3", "vca": "L3-L1",
    "ia": "L1", "ib": "L2", "ic": "L3",
}


def parse_phase(tokens: list[str]) -> tuple[str | None, list[str]]:
    """Pull the phase reference out of a name: (phase, the tokens that are left).

    'L1 to N' -> 'L1-N', 'L1 to L2' -> 'L1-L2', 'CH2' or 'Phase B' -> 'L2',
    'L to N' -> 'L-N' (as in an average across the phases). A meter channel
    CH1-CH3 is read as the phase with the same number.
    """
    legs: list[str] = []
    rest: list[str] = []
    used: list[int] = []
    i = 0
    while i < len(tokens):
        low = tokens[i].lower()
        nxt = tokens[i + 1].lower() if i + 1 < len(tokens) else ""
        leg = None
        step = 1
        if low in _PHASE_WORDS and not legs:
            leg = _PHASE_WORDS[low]
        elif low in ("l", "ch") and nxt in ("1", "2", "3"):
            leg, step = f"L{nxt}", 2
        elif low in ("phase", "ph") and nxt in ("a", "b", "c", "1", "2", "3"):
            leg, step = "L" + {"a": "1", "b": "2", "c": "3"}.get(nxt, nxt), 2
        elif low in ("l", "n") and len(legs) < 2 and (legs or nxt in ("to", "n", "l")):
            leg = low.upper()
        if leg is not None and len(legs) < 2:
            legs.append(leg)
            used.extend(range(i, i + step))
            i += step
            continue
        rest.append(tokens[i])
        i += 1
    if not legs:
        return None, tokens
    # the 'to' between two legs belongs to the phase reference
    rest = [t for idx, t in enumerate(tokens) if idx not in used and not (t.lower() == "to" and used[0] < idx < used[-1])]
    if len(legs) == 1:
        return legs[0], rest
    if "-" in legs[0] or "-" in legs[1]:
        return legs[0], rest
    return f"{legs[0]}-{legs[1]}", rest


def match_equip_rule(rules: list[dict] | None, name: str) -> tuple[dict | None, str]:
    """Equipment from a tagging.equip_rules pattern: (equipment, the name without the matched part).

    For stations whose point names carry the equipment somewhere other than a
    leading 'AHU1_' style prefix. In id and name, \\1 stands for the pattern's
    first group.
    """
    for rule in rules or []:
        try:
            m = re.search(rule["pattern"], name or "")
        except (re.error, KeyError, TypeError):
            continue
        if not m:
            continue
        try:
            equip_id = m.expand(str(rule["id"])).strip().upper()
            dis = m.expand(str(rule.get("name") or rule["id"])).strip()
        except (re.error, KeyError, IndexError):
            continue
        if not equip_id:
            continue
        kind = rule.get("kind")
        equip = {"id": equip_id, "kind": kind if kind in EQUIP_DEFS else None, "dis": dis or equip_id}
        left = (name[: m.start()] + " " + name[m.end():]).strip()
        # a pattern that matches the whole name picks the equipment but leaves the name to be read
        return equip, left or name
    return None, name


def expand(tokens: list[str], abbrev: dict[str, list[str]]) -> tuple[set[str], list[str]]:
    """Tokens -> concept atoms, plus the tokens nothing was known about."""
    atoms: set[str] = set()
    unknown: list[str] = []
    for idx, tok in enumerate(tokens):
        low = tok.lower()
        if low in abbrev:
            atoms.update(abbrev[low])
        elif low == "s" and idx == len(tokens) - 1 and idx > 0:
            atoms.add("status")  # trailing _S, as in SF_S
        elif low == "c" and idx == len(tokens) - 1 and idx > 0:
            atoms.add("cmd")
        elif not tok.isdigit() and low not in STOPWORDS:
            unknown.append(tok)
    return atoms, unknown


# -------------------------------------------------------------- interpreting
@dataclass
class Proposal:
    tags: dict[str, Any] = field(default_factory=dict)
    equip: dict | None = None
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)
    # reasons that send the point to review even when the name reads cleanly (a no-units export of a metered quantity)
    hold: list[str] = field(default_factory=list)

    def markers(self) -> set[str]:
        return {k for k, v in self.tags.items() if v is True}


def _dims(atoms: set[str]) -> dict[str, Any]:
    water = "water" in atoms or any(k in atoms for k in ("chilled", "condenser", "domestic"))
    d: dict[str, Any] = {"notes": []}
    streams = [s for s in STREAMS if s in atoms]
    if "supply" in atoms and not water and "discharge" not in streams:
        streams.insert(0, "discharge")
    if water and "return" in streams:
        streams.remove("return")
    d["stream"] = streams[0] if streams else None
    if len(streams) > 1 and not (set(streams) <= {"zone", streams[0]}):
        d["notes"].append(f"name mentions more than one air stream ({', '.join(streams)})")
    kinds = [k for k in WATER_KINDS if k in atoms]
    if "domestic" in kinds and "hot" in kinds:
        kinds.remove("hot")
    d["water"] = kinds[0] if (kinds and water) else None
    side = None
    if "leaving" in atoms or (water and "supply" in atoms):
        side = "leaving"
    elif "entering" in atoms or (water and "return" in atoms):
        side = "entering"
    d["side"] = side
    quantities = [q for q in QUANTITIES if q in atoms]
    if "power" in atoms and "factor" in atoms:
        quantities.insert(0, "pf")
    d["quantity"] = quantities[0] if quantities else None
    devices = [x for x in DEVICES if x in atoms]
    d["device"] = devices[0] if devices else None
    d["func"] = "sp" if "sp" in atoms else "cmd" if "cmd" in atoms else "sensor" if "status" in atoms else None
    return d


def infer(point: Any, abbrev: dict[str, list[str]], equip_rules: list[dict] | None = None) -> Proposal:
    """Rule-based Haystack tags for one point from its name, description, units and type."""
    otype = point["object_type"]
    analog = otype.startswith("analog")
    binary = otype.startswith("binary")
    is_input = otype.endswith("input")
    is_output = otype.endswith("output")
    commandable = bool(point["commandable"])
    units = point["units"] or ""
    uq = unit_quantity(units)

    # A Niagara export can name objects by their slot path ("Drivers.BacnetNetwork.PS3HD-R-D-N.points.Current CH1 A",
    # seen on a real 4.14 station): read the point name after "points." and take the device as the equipment.
    full_name = point["name"] or ""
    slot = NIAGARA_SLOT_RE.match(full_name)
    point_name = slot.group(2) if slot else full_name
    equip, name = match_equip_rule(equip_rules, point_name)
    if equip is None:
        equip, rest = split_equip(tokenize(point_name))
        if equip is None and slot:
            equip = {"id": slot.group(1).upper(), "kind": None, "dis": slot.group(1)}
    else:
        rest = tokenize(name)
    # a phase reference only means something next to an electrical quantity
    phase = None
    if set(expand(rest, abbrev)[0]) & set(ELEC) or unit_quantity(units) in ELEC:
        phase, rest = parse_phase(rest)
    name_atoms, unknown = expand(rest, abbrev)
    # a temperature in the description ("below 2 °C") is not the _C of a command
    desc = re.sub(r"[°º]\s*[CFK]\b", " ", point["description"] or "")
    desc_atoms, _ = expand(tokenize(desc), abbrev)
    unknown = [u for u in unknown if not (u.lower() == "factor" and "power" in name_atoms)]
    nd, dd = _dims(name_atoms), _dims(desc_atoms)
    p = Proposal(equip=equip)
    notes = p.notes
    if slot:
        notes.append(f"the object name is a Niagara slot path; read it as '{point_name}' on device '{slot.group(1)}' "
                     "(set short Object Names in the export table to avoid this)")
    notes += nd["notes"]

    # name wins; the description fills gaps and is checked for agreement
    agree = 0
    merged: dict[str, Any] = {}
    for key in ("stream", "water", "side", "quantity", "device", "func"):
        a, b = nd[key], dd[key]
        merged[key] = a or b
        if a and b:
            if a == b:
                agree += 1
            else:
                notes.append(f"name says {a} but description says {b}")
    atoms = name_atoms | desc_atoms
    kind = equip["kind"] if equip else None
    stream, water, side = merged["stream"], merged["water"], merged["side"]
    quantity, device, func = merged["quantity"], merged["device"], merged["func"]
    score = 0.0

    # 'SP' next to pressure units and nothing else usually means static pressure
    if func == "sp" and quantity is None and uq == "pressure" and is_input:
        quantity, func = "pressure", None
        notes.append("read 'SP' as static pressure because the point is a pressure input")

    # The name gives a quantity that has units but the export sent none (a real 4.14 station exported kWh and Hz
    # meter points as no-units): flag it rather than guess the unit.
    if analog and units in ("", "no-units") and quantity in ("energy", "freq", "power", "current", "volt", "temp",
                                                              "pressure", "flow"):
        msg = (f"the name reads as {quantity} but the BACnet export has no units: set the units on the point's "
               "facets or export descriptor in Workbench")
        notes.append(msg)
        p.hold.append(msg)

    # quantity from units when the text did not say
    quantity_from_units = False
    if quantity is None and uq in QUANTITIES and device not in ("valve", "damper"):
        quantity, quantity_from_units = uq, True

    # function
    func_explicit = func is not None
    # a meter's electrical readings are measurements whatever object type the station exports them as
    meter_reading = kind == "elecMeter" and quantity in ELEC and not commandable
    if func is None:
        if is_input:
            func = "sensor"
        elif is_output:
            func = "cmd"
        elif commandable:
            func = "sp" if (analog and quantity in ("temp", "pressure", "humidity", "flow", "co2")) else "cmd"
        else:
            func = "sensor"
            if not is_input and not meter_reading:
                notes.append("value object that is not commandable, assumed to be a sensor")
    score += 0.3 if func_explicit else (0.25 if (is_input or is_output or commandable or meter_reading) else 0.15)

    # equipment context fills in what short names leave out
    equip_water = {"boiler": "hot", "hwPump": "hot", "chiller": "chilled", "chwPump": "chilled",
                   "cwPump": "condenser", "coolingTower": "condenser"}.get(kind or "")
    if quantity in ("flow",) and stream is None and water is None and kind in ("vav", "ahu", "rtu", "mau", "fcu"):
        stream = "discharge"
    if side and water is None and equip_water:
        water = equip_water
    own_device = {"hwPump": "pump", "chwPump": "pump", "cwPump": "pump", "pump": "pump",
                  "exhaustFan": "fan", "supplyFan": "fan", "returnFan": "fan"}.get(kind or "")

    tags: dict[str, Any] = {"point": True}
    subject = False
    if device == "filter":
        tags.update({"filter": True, "air": True, "pressure": True, "delta": True})
        quantity, subject = "pressure", True
        func = "sensor" if not func_explicit else func
    elif device in ("fan", "pump") or (own_device and quantity is None and device is None):
        dev = device or own_device
        if device:  # a fan or pump that is part of bigger equipment
            tags[dev] = True
            if dev == "fan" and stream and stream != "zone":
                tags[stream] = True
            if dev == "pump" and water:
                tags.update({water: True, "water": True})
        state = None
        if quantity in ("speed", "freq") or (analog and uq == "percent"):
            state = "speed"
        elif "enable" in atoms:
            state = "enable"
        elif "alarm" in atoms:
            state = "alarm"
        elif binary or "run" in atoms:
            state = "run"
        if state:
            tags[state] = True
            subject = True
        else:
            notes.append(f"could not tell what this {dev} point does")
        quantity = "speed" if state == "speed" else None
    elif device in ("valve", "damper"):
        tags[device] = True
        if device == "valve":
            if water:
                tags.update({water: True, "water": True})
            elif "heat" in atoms:
                tags.update({"hot": True, "water": True})
            elif "cool" in atoms:
                tags.update({"chilled": True, "water": True})
        if device == "damper" and stream and stream != "zone":
            tags[stream] = True
        subject, quantity = True, None
    elif quantity:
        tags[quantity] = True
        if "delta" in atoms and quantity == "pressure":
            tags["delta"] = True
        if water:
            tags.update({water: True, "water": True})
            if side:
                tags[side] = True
            subject = True
        elif stream:
            tags.update({stream: True, "air": True})
            subject = True
        elif "air" in atoms:
            tags["air"] = True
            notes.append("air quantity with no stream (discharge, return, zone...)")
        elif quantity in ELEC:
            # an electrical measurement: its subject is the supply being metered
            tags["elec"] = True
            if "dc" in atoms:
                tags["dc"] = True
            elif phase or "ac" in atoms or quantity in ("freq", "pf") or kind == "elecMeter":
                tags["ac"] = True
            if quantity in ("power", "energy"):
                shape = next((m for m in ("reactive", "apparent") if m in atoms), "active")
                tags[shape] = True
                for direction in ("import", "export", "net"):
                    if direction in atoms:
                        tags[direction] = True
                        break
            for extra in ("demand", "avg", "total"):
                if extra in atoms:
                    tags[extra] = True
            if phase:
                tags["phase"] = phase
            subject = True
        else:
            notes.append(f"{quantity} of what? no air stream or water loop in the name")
        if not subject and quantity == "speed" and equip:
            subject = True  # speed of the equipment itself
    else:
        for state in ("enable", "run", "alarm", "occupied"):
            if state in atoms:
                tags[state] = True
                subject = True
                break
        else:
            if "status" in atoms and (binary or otype.startswith("multi")):
                tags["run"] = True
                subject = True
            elif binary and func == "cmd" and equip and not unknown:
                tags["run"] = True
                subject = True
        if tags.get("alarm") or tags.get("occupied"):
            func = func if func_explicit else ("sensor" if not (is_output or commandable) else func)

    tags[func] = True
    if subject:
        score += 0.3
    if quantity:
        score += 0.15 if quantity_from_units else 0.25
    elif subject:
        score += 0.25  # device or state points carry their meaning in the subject
    if equip:
        score += 0.15
    else:
        notes.append("no equipment prefix in the name, so no equipRef")
    score += 0.1 * min(agree, 1)
    if unknown:
        notes.append(f"unrecognised name parts: {', '.join(unknown)}")
        score -= 0.1 * len(unknown)
    if quantity and uq and uq != quantity and not (uq == "percent" and quantity in ("speed", "humidity", "pf")):
        notes.append(f"units are {unit_symbol(units)} but the name reads as {quantity}")
        score = min(score, 0.4)
    if any("but description says" in n or "more than one air stream" in n for n in notes):
        score = min(score, 0.5)
    if len(tags) <= 2:
        notes.append("nothing in the name says what this point measures or controls")
        score = min(score, 0.3)

    # value tags
    tags["kind"] = "Number" if analog else "Bool" if binary else "Str"
    if analog and unit_symbol(units):
        tags["unit"] = unit_symbol(units)
    p.tags = tags
    p.confidence = round(max(0.0, min(1.0, score)), 2)
    return p


# ----------------------------------------------------------------- merging
def merge_tags(rule: dict[str, Any], niagara: dict[str, Any]) -> tuple[dict, dict, list[str]]:
    """Niagara tags win; rules fill only what Niagara left untagged.

    Returns (tags, per-tag source, conflicts).
    """
    tags: dict[str, Any] = {}
    src: dict[str, str] = {}
    conflicts: list[str] = []
    n_markers = {k for k, v in niagara.items() if v is True}
    for k, v in niagara.items():
        if k in ("id", "curVal", "curStatus", "axSlotPath", "axType", "actions"):
            continue
        tags[k] = v
        src[k] = "niagara"
    for dim, members in DIMENSIONS.items():
        n_has = [m for m in members if m in n_markers]
        r_has = [m for m in members if rule.get(m) is True]
        if n_has and r_has and set(n_has) != set(r_has):
            conflicts.append(f"{dim}: Niagara says {'/'.join(n_has)}, rules say {'/'.join(r_has)}")
    blocked = {m for dim, members in DIMENSIONS.items() if any(x in n_markers for x in members) for m in members}
    for k, v in rule.items():
        if k in tags or k in blocked:
            continue
        tags[k] = v
        src[k] = "rule"
    return tags, src, conflicts


def ensure_equip(conn: sqlite3.Connection, cfg, equip: dict, source: str = "rule") -> str:
    """Create the equip record if needed and return its id."""
    existing = {norm_key(r["id"]): r["id"] for r in conn.execute("SELECT id FROM equips")}
    key = norm_key(equip["id"])
    if key in existing:
        return existing[key]
    definition = EQUIP_DEFS.get(equip.get("kind") or "", {"tags": [], "brick": None})
    tags = {"equip": True, **{t: True for t in definition["tags"]}}
    ts = db.now()
    conn.execute(
        "INSERT INTO equips(id, site_id, dis, kind, tags, brick_class, source, created_ts, updated_ts) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (equip["id"], cfg["site"]["id"], equip.get("dis") or equip["id"], equip.get("kind"),
         db.jd(tags), definition["brick"], source, ts, ts),
    )
    return equip["id"]


def _exclusion(cfg, name: str, extra: list[dict] | None = None) -> str | None:
    for rule in list(cfg["tagging"].get("exclude") or []) + list(extra or []):
        try:
            if re.search(rule["pattern"], name):
                return rule.get("reason") or "excluded by pattern"
        except re.error:
            continue
    return None


def run(conn: sqlite3.Connection, cfg, point_ids: list[int] | None = None, force: bool = False) -> dict:
    """Tag new or changed points. Manual approvals are never overwritten.

    force=True re-runs the rules on everything except approved and manually
    excluded points (use after adding abbreviations or importing Niagara tags).
    """
    from . import quality

    from . import vendors

    row = conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
    extras = vendors.tagging_extras(cfg, db.jl(row["value"]) if row else {})
    # vendor tokens add to the vocabulary; a detected product line may re-read a built-in token (IRM 'Hw' is a
    # hardware input, not hot water); the site's own abbreviations always win
    site = {r["token"].lower(): r["expansion"].split() for r in conn.execute("SELECT token, expansion FROM abbrev")}
    abbrev = {**extras["abbrev"], **load_abbrev(None), **extras["abbrev_override"], **site}
    equip_rules = list(cfg["tagging"].get("equip_rules") or []) + extras["equip_rules"]
    threshold = float(cfg["tagging"].get("auto_accept_confidence", 0.85))
    where = "present=1"
    params: list[Any] = []
    if point_ids is not None:
        where += f" AND id IN ({','.join('?' * len(point_ids))})"
        params += list(point_ids)
    if force:
        where += " AND tag_status != 'approved'"
    else:
        where += " AND tag_status = 'untagged'"
    rows = conn.execute(f"SELECT * FROM points WHERE {where}", params).fetchall()
    summary = {"processed": 0, "auto": 0, "review": 0, "excluded": 0}
    touched: list[int] = []
    with db.transaction(conn):
        for point in rows:
            src_now = db.jl(point["tag_src"])
            if point["tag_status"] == "excluded" and src_now.get("_exclude") == "manual":
                continue
            summary["processed"] += 1
            reason = _exclusion(cfg, point["name"], extras["exclude"])
            if reason:
                conn.execute(
                    "UPDATE points SET tag_status='excluded', exclude_reason=?, tags='{}', tag_src=?, "
                    "proposed=NULL, review_reason=NULL, equip_id=NULL, brick_class=NULL WHERE id=?",
                    (reason, db.jd({"_exclude": "rule"}), point["id"]),
                )
                summary["excluded"] += 1
                continue
            hint = extras["name_hints"].get(vendors.hint_key(point["name"]))
            if hint:
                # a built-in application name the vendor documents: read it as the plain description says
                proposal = infer({**dict(point), "name": hint[0]}, abbrev, equip_rules)
                proposal.notes.insert(0, f"known application point ({hint[1]}): read as '{hint[0]}'")
            else:
                proposal = infer(point, abbrev, equip_rules)
            nrow = conn.execute("SELECT tags FROM niagara_tags WHERE point_id=?", (point["id"],)).fetchone()
            niagara = db.jl(nrow["tags"]) if nrow else {}
            tags, src, conflicts = merge_tags(proposal.tags, niagara)
            notes = list(proposal.notes) + conflicts
            equip = proposal.equip
            confidence = proposal.confidence
            hold = list(proposal.hold)
            if niagara:
                n_markers = {k for k, v in niagara.items() if v is True} - NON_SEMANTIC
                if len(n_markers) >= 3 and not conflicts:
                    confidence = max(confidence, 0.9)  # a tagged station is trusted over name rules
                    notes = [n for n in notes if "unrecognised" not in n and "nothing in the name" not in n]
                    hold = []  # the station's own tags say what the point is
                ref = niagara.get("equipRef")
                if isinstance(ref, str) and ref:
                    kind_guess = split_equip(tokenize(ref))[0]
                    equip = kind_guess or {"id": norm_key(ref), "kind": None, "dis": ref}
            tags["dis"] = point["name"]
            tags["bacnetCur"] = db.short_id(point["object_type"], point["instance"]).replace(":", "")
            tags["cur"] = True
            if point["commandable"]:
                tags["writable"] = True
            for k in ("dis", "bacnetCur", "cur", "writable"):
                if k in tags:
                    src.setdefault(k, "rule")
            equip_id = None
            if equip and not conflicts and confidence >= threshold:
                equip_id = ensure_equip(conn, cfg, equip, "niagara" if niagara.get("equipRef") else "rule")
            candidate = dict(point)
            candidate.update({"tags": db.jd(tags), "equip_id": equip_id})
            failures = quality.structural_failures(candidate, tags, equip_id or (equip or {}).get("id"))
            if confidence >= threshold and not conflicts and not failures and equip_id and not hold:
                conn.execute(
                    "UPDATE points SET tags=?, tag_src=?, equip_id=?, tag_status='auto', tag_confidence=?, "
                    "proposed=NULL, review_reason=NULL, exclude_reason=NULL WHERE id=?",
                    (db.jd(tags), db.jd(src), equip_id, confidence, point["id"]),
                )
                summary["auto"] += 1
            else:
                reasons = notes + failures
                if not reasons:
                    reasons = [f"confidence {confidence:.2f} is below the auto-accept threshold {threshold:.2f}"]
                proposed = {"tags": tags, "src": src, "equip": equip, "confidence": confidence}
                conn.execute(
                    "UPDATE points SET tag_status='review', tag_confidence=?, proposed=?, review_reason=?, "
                    "tags='{}', tag_src='{}', equip_id=NULL, brick_class=NULL, exclude_reason=NULL WHERE id=?",
                    (confidence, db.jd(proposed), "; ".join(dict.fromkeys(reasons)), point["id"]),
                )
                summary["review"] += 1
            touched.append(point["id"])
    if touched:
        try:
            from . import brick

            summary["brick"] = brick.derive(conn, cfg)
        except Exception as exc:  # Brick is derived data; tagging still stands without it
            summary["brick"] = {"error": f"{exc.__class__.__name__}: {exc}"}
    return summary

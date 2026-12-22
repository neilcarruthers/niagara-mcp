"""Utility summaries (electricity, thermal, gas, water, steam) from the stored point history.

Finds the site's utility meters and works out, for a window: total use, use
per local day, use outside occupied hours, peak demand or flow, baseload and
cost. Meters are counters (cumulative kWh, kBTU, m³, therms, kg) or rates
(kW, kBTU/h, m³/h, kg/h). They can be exported points or station histories
that have no exported point.

Every meter is normalised to its commodity's unit:

    electricity  kWh,   rate kW
    thermal      kBTU,  rate kBTU/h (MBH); heating or cooling where it can tell
    gas          m³,    rate m³/h; therms are kept as therms (energy)
    water        m³,    rate m³/h
    steam        kg,    rate kg/h

Everything here reads the database only: no network, no writes. Readings are
deadband/heartbeat compressed, so each series is treated as a step function.

* Counters: consumption is the sum of the increments between consecutive
  samples. A drop is a counter reset or rollover: the reading after it is
  counted as a fresh count from 0. A single increment far above the window's
  typical rate (spike_factor x the median) is a glitch and is left out. Each
  increment is spread evenly over its interval when it is split into days,
  occupied / after-hours time and hours.
* Rates: the step function is integrated. A value holds until the next
  sample but for at most stale_min after it, so no use is invented across an
  outage; that time counts as no data.

Day boundaries and occupied hours are local time in the site's time zone.
Totals are kept per commodity (heating and cooling apart) and never added
across commodities.
"""

from __future__ import annotations

import bisect
import itertools
import re
import sqlite3
import statistics
from datetime import date, datetime, time, timedelta
from typing import Any

from . import db, pointhistory

DEFAULTS: dict[str, Any] = {
    "occupied_days": [0, 1, 2, 3, 4],  # Monday = 0
    "occupied_start": "07:00",
    "occupied_end": "18:00",
    "rate_per_kwh": None,
    "currency": "CAD",
    "baseload_percentile": 10,
    # a stored value (or a counter interval) is trusted for at most this long;
    # the poller writes a heartbeat row about every 15 min, so a longer gap means it was down
    "stale_min": 60,
    # a single counter increment implying more than this many times the window's median rate is a glitch
    "spike_factor": 10.0,
    # water and gas use is bursty (a few busy minutes against a near-zero median), so they get more headroom
    "spike_factor_water": 50.0,
    "spike_factor_gas": 50.0,
    "rate_per_kbtu": None,
    "rate_per_kbtu_heating": None,
    "rate_per_kbtu_cooling": None,
    "rate_per_m3_gas": None,
    "rate_per_therm": None,
    "rate_per_m3_water": None,
    "rate_per_kg_steam": None,
    # heating value of the gas, to show therms as approximate m³ and m³ as approximate therms (None = don't)
    "gas_kbtu_per_m3": None,
    # output units: "metric" (m³, kg) or "us" (gas in CCF / CFH, water in US gal / gpm, steam in lb / lb/h,
    # cooling also in ton-hours / tons). Calculations are the same; only the reported units change.
    "units": "metric",
    # prices in US units, used in "us" mode when set (else the metric rate is converted)
    "rate_per_ccf_gas": None,
    "rate_per_kgal_water": None,
    "rate_per_klb_steam": None,
}

COMMODITIES = ("electricity", "thermal", "gas", "water", "steam")
KBTU_PER_KWH = 3.41214
KBTU_PER_GJ = 947.817
KBTU_PER_THERM = 100.0
M3_PER_FT3 = 0.0283168
M3_PER_USGAL = 0.00378541
M3_PER_IMPGAL = 0.00454609
KG_PER_LB = 0.453592

# BACnet engineering units (as the poller stores them) -> (family, measure, scale to the family's base unit).
# Families: elec (kWh / kW), thermal (kBTU / kBTU/h), volume (m³ / m³/h), therm (therms), mass (kg / kg/h).
UNITS: dict[str, tuple[str, str, float]] = {
    "kilowatt-hours": ("elec", "counter", 1.0), "watt-hours": ("elec", "counter", 0.001),
    "megawatt-hours": ("elec", "counter", 1000.0),
    "kilowatts": ("elec", "rate", 1.0), "watts": ("elec", "rate", 0.001), "megawatts": ("elec", "rate", 1000.0),
    "btus": ("thermal", "counter", 0.001), "kilo-btus": ("thermal", "counter", 1.0), "mega-btus": ("thermal", "counter", 1000.0),
    "ton-hours": ("thermal", "counter", 12.0),
    "joules": ("thermal", "counter", KBTU_PER_GJ / 1e9), "kilojoules": ("thermal", "counter", KBTU_PER_GJ / 1e6),
    "megajoules": ("thermal", "counter", KBTU_PER_GJ / 1e3),
    "btus-per-hour": ("thermal", "rate", 0.001), "btus-per-minute": ("thermal", "rate", 0.06),
    "kilo-btus-per-hour": ("thermal", "rate", 1.0), "kilo-btus-per-minute": ("thermal", "rate", 60.0),
    "mega-btus-per-hour": ("thermal", "rate", 1000.0), "tons-refrigeration": ("thermal", "rate", 12.0),
    "joules-per-hour": ("thermal", "rate", KBTU_PER_GJ / 1e9), "kilojoules-per-hour": ("thermal", "rate", KBTU_PER_GJ / 1e6),
    "megajoules-per-hour": ("thermal", "rate", KBTU_PER_GJ / 1e3),
    "kilojoules-per-second": ("thermal", "rate", KBTU_PER_KWH),
    "therms": ("therm", "counter", 1.0),
    "cubic-meters": ("volume", "counter", 1.0), "cubic-feet": ("volume", "counter", M3_PER_FT3),
    "liters": ("volume", "counter", 0.001), "milliliters": ("volume", "counter", 1e-6),
    "us-gallons": ("volume", "counter", M3_PER_USGAL), "imperial-gallons": ("volume", "counter", M3_PER_IMPGAL),
    "millions-of-us-gallons": ("volume", "counter", M3_PER_USGAL * 1e6),
    "millions-of-imperial-gallons": ("volume", "counter", M3_PER_IMPGAL * 1e6),
    "cubic-meters-per-hour": ("volume", "rate", 1.0), "cubic-meters-per-minute": ("volume", "rate", 60.0),
    "cubic-meters-per-second": ("volume", "rate", 3600.0), "cubic-meters-per-day": ("volume", "rate", 1 / 24),
    "cubic-feet-per-hour": ("volume", "rate", M3_PER_FT3), "cubic-feet-per-minute": ("volume", "rate", M3_PER_FT3 * 60),
    "cubic-feet-per-second": ("volume", "rate", M3_PER_FT3 * 3600), "cubic-feet-per-day": ("volume", "rate", M3_PER_FT3 / 24),
    "liters-per-hour": ("volume", "rate", 0.001), "liters-per-minute": ("volume", "rate", 0.06),
    "liters-per-second": ("volume", "rate", 3.6),
    "us-gallons-per-minute": ("volume", "rate", M3_PER_USGAL * 60), "us-gallons-per-hour": ("volume", "rate", M3_PER_USGAL),
    "imperial-gallons-per-minute": ("volume", "rate", M3_PER_IMPGAL * 60),
    "kilograms": ("mass", "counter", 1.0), "pounds-mass": ("mass", "counter", KG_PER_LB),
    "kilograms-per-hour": ("mass", "rate", 1.0), "kilograms-per-minute": ("mass", "rate", 60.0),
    "kilograms-per-second": ("mass", "rate", 3600.0),
    "pounds-mass-per-hour": ("mass", "rate", KG_PER_LB), "pounds-mass-per-minute": ("mass", "rate", KG_PER_LB * 60),
    "pounds-mass-per-second": ("mass", "rate", KG_PER_LB * 3600),
}
ENERGY_UNITS = {u: v[2] for u, v in UNITS.items() if v[:2] == ("elec", "counter")}
POWER_UNITS = {u: v[2] for u, v in UNITS.items() if v[:2] == ("elec", "rate")}
TAG_UNITS = {"kWh": ("energy", 1.0), "Wh": ("energy", 0.001), "MWh": ("energy", 1000.0),
             "kW": ("power", 1.0), "W": ("power", 0.001), "MW": ("power", 1000.0)}

# unit words in a name (for points with no units and for station histories):
# (pattern, family, measure, scale, label). Checked in order on the name with separators as spaces,
# both as written ('chw tonhrs') and with camelCase split ('chw ton hrs').
NAME_UNITS: list[tuple[re.Pattern, str, str, float, str]] = [
    (re.compile(p), fam, meas, scale, label) for p, fam, meas, scale, label in [
        (r" mmbtus? ", "thermal", "counter", 1000.0, "MMBTU"),
        (r" (k|m)btu ?(h|hr|ph) | mbh ", "thermal", "rate", 1.0, "kBTU/h"),
        (r" (k|m)btus? ", "thermal", "counter", 1.0, "kBTU"),
        (r" ton ?h(ou)?r?s? | tonhrs? ", "thermal", "counter", 12.0, "ton-hours"),
        (r" tons? ", "thermal", "rate", 12.0, "tons"),
        (r" gj ", "thermal", "counter", KBTU_PER_GJ, "GJ"),
        (r" (therms?|thm) ", "therm", "counter", 1.0, "therms"),
        (r" (m3|m³) ?(h|hr|ph) ", "volume", "rate", 1.0, "m³/h"),
        (r" (m3|m³) ", "volume", "counter", 1.0, "m³"),
        (r" s?cfh ", "volume", "rate", M3_PER_FT3, "ft³/h"),
        (r" s?cfm ", "volume", "rate", M3_PER_FT3 * 60, "ft³/min"),
        (r" (ccf|hcf) ", "volume", "counter", M3_PER_FT3 * 100, "CCF"),
        (r" mcf ", "volume", "counter", M3_PER_FT3 * 1000, "MCF"),
        (r" (ft3|cf|cuft|cu ft) ", "volume", "counter", M3_PER_FT3, "ft³"),
        (r" gpm ", "volume", "rate", M3_PER_USGAL * 60, "US gpm"),
        (r" (lps|l s) ", "volume", "rate", 3.6, "L/s"),
        (r" (gal|gals|gallons?|usg) ", "volume", "counter", M3_PER_USGAL, "US gal"),
        (r" (litres?|liters?|ltrs?) ", "volume", "counter", 0.001, "L"),
        (r" (pph|lbh|lbhr|lbshr|lbs? ?(h|hr)|lbs? per h(ou)?r) ", "mass", "rate", KG_PER_LB, "lb/h"),
        (r" (lbs?|pounds?) ", "mass", "counter", KG_PER_LB, "lb"),
        (r" (kgh|kghr|kg ?(h|hr)) ", "mass", "rate", 1.0, "kg/h"),
        (r" kgs? ", "mass", "counter", 1.0, "kg"),
    ]
]

# base units per (commodity, measure)
BASE = {("electricity", "counter"): "kWh", ("electricity", "rate"): "kW", ("thermal", "counter"): "kBTU",
        ("thermal", "rate"): "kBTU/h", ("gas", "counter"): "m³", ("gas", "rate"): "m³/h", ("water", "counter"): "m³",
        ("water", "rate"): "m³/h", ("steam", "counter"): "kg", ("steam", "rate"): "kg/h"}
COUNTER_KIND = {"electricity": "energy", "thermal": "energy", "gas": "volume", "water": "volume", "steam": "mass"}

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# never a utility meter: setpoints, commands, limits, temperatures, positions, electrical quality values
EXCLUDE_WORDS = {"peak", "max", "min", "limit", "sp", "setpoint", "stpt", "target", "cmd", "temp", "tmp", "t", "dt",
                 "delta", "pressure", "press", "humidity", "rh", "valve", "vlv", "damper", "dmpr", "pos", "position",
                 "alarm", "alm", "sts", "status", "pf", "volt", "volts", "amp", "amps", "freq", "hz", "factor",
                 "kva", "kvah", "kvar", "kvarh", "reactive", "apparent", "rssi"}
EXCLUDE_MARKERS = {"sp", "cmd", "temp", "pressure", "humidity", "valve", "damper", "position", "delta", "alarm"}
ENERGY_WORDS = {"energy", "consumption", "usage"}
POWER_WORDS = {"power", "demand"}
METER_WORDS = {"meter", "mtr", "elecmeter"}
COOL_WORDS = {"chilled", "chw", "cooling", "cool", "clg", "tons", "ton", "tonhrs", "tonhr"}
HEAT_WORDS = {"hot", "hw", "hhw", "heating", "heat", "htg"}
THERMAL_WORDS = {"btu", "btus", "kbtu", "mbtu", "mmbtu", "mbh", "thermal", "tonhrs", "tonhr", "gj", "tons"}
LOOP_WORDS = COOL_WORDS | HEAT_WORDS | {"condenser", "cdw", "cnd", "glycol", "loop"}
LOOP_MARKERS = {"chilled", "hot", "heat", "cool", "condenser"}
DEVICE_WORDS = {"pump", "pmp", "fan", "motor", "chiller", "chlr", "compressor", "comp", "ahu", "rtu", "vav", "fcu", "vfd",
                "chwp", "hwp", "cwp", "boiler", "blr", "tower"}
DEVICE_MARKERS = {"pump", "fan", "motor", "chiller", "compressor", "ahu", "rtu", "vav", "fcu", "coolingTower", "boiler"}
GAS_WORDS = {"gas", "ng", "natgas", "naturalgas"}
DOMESTIC_WORDS = {"domestic", "dcw", "dhw", "city", "potable", "makeup", "irrigation", "wm"}
STEAM_WORDS = {"steam", "stm"}
AIR_WORDS = {"air", "sa", "ra", "oa", "ea", "airflow"}
# words dropped from a name to get the meter it belongs to ('Main_kW' and 'Main_kWh' -> 'main')
STEM_DROP = {"kw", "kwh", "wh", "mw", "mwh", "power", "energy", "demand", "consumption", "usage", "total", "tot",
             "btu", "kbtu", "mbtu", "mbh", "tons", "ton", "tonhrs", "tonhr", "hrs", "gj", "flow", "rate", "vol", "volume",
             "m3", "gal", "gals", "gpm", "cfh", "cfm", "lbs", "lb", "lbh", "pph", "kg", "kgh", "therms", "therm",
             "totalizer", "meter", "mtr"}


# ---------------------------------------------------------------- helpers
def markers(tags: dict[str, Any]) -> set[str]:
    return {k for k, v in tags.items() if v is True}


def _settings(settings: dict | None) -> dict:
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in (settings or {}).items() if v is not None})
    merged["currency"] = str(merged["currency"]).strip().upper()
    return merged


def _us(s: dict) -> bool:
    return str(s.get("units") or "metric").strip().lower() == "us"


# "us" output units: commodity -> (unit, rate unit, units per metric unit, rate units per metric unit per hour).
# Water rates are per minute (gpm); everything else stays per hour.
US_UNITS: dict[str, tuple[str, str, float, float]] = {
    "gas": ("CCF", "CFH", 1 / (M3_PER_FT3 * 100), 1 / M3_PER_FT3),
    "water": ("US gal", "gpm (US gal/min)", 1 / M3_PER_USGAL, 1 / M3_PER_USGAL / 60),
    "steam": ("lb", "lb/h", 1 / KG_PER_LB, 1 / KG_PER_LB),
}
# US price keys: commodity -> (key, output units the price is per, metric fallback key)
US_RATES = {"gas": ("rate_per_ccf_gas", 1.0, "rate_per_m3_gas"), "water": ("rate_per_kgal_water", 1000.0, "rate_per_m3_water"),
            "steam": ("rate_per_klb_steam", 1000.0, "rate_per_kg_steam")}


def _output_meter(meter: dict, s: dict) -> dict:
    """The meter as summary() reports it: in "us" mode gas / water / steam are rescaled to US units.
    The series is scaled to the output counter unit (rates to that unit per hour); rate_k turns a per-hour
    figure into the output rate unit (1/60 for gpm)."""
    if not _us(s) or meter["commodity"] not in US_UNITS or meter["unit"] == "therms":
        return meter
    unit, rate_unit, fc, fr = US_UNITS[meter["commodity"]]
    return {**meter, "unit": unit, "rate_unit": rate_unit, "scale": meter["scale"] * fc, "rate_k": fr / fc, "metric_k": 1 / fc}


def _words(text: str) -> tuple[set[str], set[str]]:
    """(raw words, raw + camelCase-split words), lower case. 'Elec_Meter_kWh' -> raw {elec, meter, kwh}.
    Unit words are only trusted from the raw split, so 'kWh' never yields a lone 'w'."""
    raw = [w for w in re.split(r"[^A-Za-z0-9]+|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])", text or "") if w]
    camel = [p for w in raw for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+", w)]
    low = {w.lower() for w in raw}
    return low, low | {w.lower() for w in camel}


def _forms(text: str) -> tuple[str, str]:
    """The text lower-cased with separators as single spaces, as written and with camelCase split."""
    raw = " " + re.sub(r"[^a-z0-9³]+", " ", (text or "").lower()).strip() + " "
    camel = re.sub(r"(?<=[a-z])(?=[A-Z][a-z])", " ", text or "")
    camel = " " + re.sub(r"[^a-z0-9³]+", " ", camel.lower()).strip() + " "
    return raw, camel


def _name_unit(text: str) -> tuple[str, str, float, str] | None:
    raw, camel = _forms(text)
    for pat, fam, meas, scale, label in NAME_UNITS:
        if pat.search(raw) or pat.search(camel):
            return fam, meas, scale, label
    return None


def _elec_name_unit(raw: set[str]) -> tuple[str, float] | None:
    """Electrical unit words in a name: ('energy' | 'power', scale)."""
    if raw & {"kwh", "kwhr"}:
        return "energy", 1.0
    if "mwh" in raw:
        return "energy", 1000.0
    if "wh" in raw:
        return "energy", 0.001
    if "kw" in raw:
        return "power", 1.0
    if "mw" in raw:
        return "power", 1000.0
    return None


def _service(every: set[str], m: set[str], units: str, label: str) -> str | None:
    cool = bool(every & COOL_WORDS or m & {"chilled", "cool", "cooling"} or units in ("ton-hours", "tons-refrigeration")
                or label in ("ton-hours", "tons"))
    heat = bool(every & HEAT_WORDS or m & {"hot", "heat", "heating"})
    if cool and not heat:
        return "cooling"
    if heat and not cool:
        return "heating"
    return None


def classify(name: str, description: str = "", units: str = "", tags: dict | None = None, *,
             object_type: str = "analog-input", history: bool = False) -> dict | None:
    """What utility a point or history measures: {commodity, service, measure, kind, scale, units, assumed}
    or None. scale converts the stored value to the commodity's base unit (BASE)."""
    tags = tags or {}
    m = markers(tags)
    raw, every = _words(f"{name} {description}")
    name_raw, _ = _words(name)
    if str(object_type) == "analog-output" or m & EXCLUDE_MARKERS or every & EXCLUDE_WORDS:
        return None
    thermal_strong = bool(every & THERMAL_WORDS)
    loop = bool(every & LOOP_WORDS or m & LOOP_MARKERS)
    device = bool(every & DEVICE_WORDS or m & DEVICE_MARKERS)
    thermal_ctx = thermal_strong or (loop and not device and "elec" not in m)
    assumed = False
    label = ""
    fam = meas = None
    scale = 1.0
    if units:
        if units not in UNITS:
            return None  # some other quantity (kVA, amps, °C, %...)
        fam, meas, scale = UNITS[units]
        label = units
    else:
        found = _name_unit(f"{name} {description}")
        elec = _elec_name_unit(raw)
        if found is not None:
            fam, meas, scale, label = found
        elif elec is not None and (history or "elec" in m or thermal_ctx):
            fam, meas, scale = "elec", "counter" if elec[0] == "energy" else "rate", elec[1]
            label = {"energy": "kWh", "power": "kW"}[elec[0]] if elec[1] == 1.0 else ""
        elif "elec" in m and m & {"energy", "power"} and not m & {"reactive", "apparent"}:
            unit_tag = tags.get("unit")
            kind, scale = TAG_UNITS.get(unit_tag, ("energy" if "energy" in m else "power", 1.0))
            fam, meas = "elec", "counter" if kind == "energy" else "rate"
            label, assumed = (unit_tag or ("kWh" if kind == "energy" else "kW")), unit_tag not in TAG_UNITS
        elif thermal_ctx and (m & {"energy", "power"} or every & (ENERGY_WORDS | POWER_WORDS | METER_WORDS)
                              or thermal_strong) and not every & (GAS_WORDS | STEAM_WORDS | DOMESTIC_WORDS):
            rate = bool(m & {"power"} or every & POWER_WORDS)
            fam, meas, scale, assumed = "thermal", "rate" if rate else "counter", 1.0, True
            label = "kBTU/h" if rate else "kBTU"
        elif history and not every & (GAS_WORDS | STEAM_WORDS | DOMESTIC_WORDS | {"water"}):
            if every & ENERGY_WORDS or every & METER_WORDS:
                fam, meas, label = "elec", "counter", "kWh"
            elif every & POWER_WORDS:
                fam, meas, label = "elec", "rate", "kW"
            else:
                return None
        else:
            return None  # gas, water or steam with no unit stated: m³, ft³ and therms differ too much to guess

    commodity: str | None = None
    if fam == "elec":
        commodity = "thermal" if thermal_ctx else "electricity"
        if commodity == "thermal":
            scale *= KBTU_PER_KWH
    elif fam == "thermal":
        commodity = "thermal"
    elif fam == "therm":
        commodity = "gas"
    elif fam == "volume":
        if every & GAS_WORDS or "gas" in m:
            commodity = "gas"
        elif every & DOMESTIC_WORDS or "domestic" in m:
            commodity = "water"
        elif loop or every & AIR_WORDS or m & {"air"}:
            return None  # HVAC loop or air flow, not a utility meter
        elif "water" in name_raw or "water" in every:
            commodity = "water"
        elif meas == "counter" and label in ("liters", "us-gallons", "imperial-gallons", "US gal", "L", "milliliters"):
            commodity = "water"
        else:
            return None
    elif fam == "mass":
        if every & STEAM_WORDS or "steam" in m:
            commodity = "steam"
        else:
            return None
    if commodity is None:
        return None
    service = _service(every, m, units, label) if commodity == "thermal" else None
    therm = fam == "therm"
    if therm:
        kind, unit, rate_unit = "energy", "therms", "therms/h"
    else:
        kind = COUNTER_KIND[commodity] if meas == "counter" else ("power" if commodity == "electricity" else "rate")
        unit, rate_unit = BASE[(commodity, "counter")], BASE[(commodity, "rate")]
    return {"commodity": commodity, "service": service, "measure": meas, "kind": kind, "scale": scale,
            "units": units or label or (unit if meas == "counter" else rate_unit), "unit": unit, "rate_unit": rate_unit,
            "assumed": assumed}


def _history_kind(name: str, description: str) -> tuple[str, float] | None:
    """(kind, scale to kW / kWh) for an unlinked history that is an electrical meter, else None."""
    c = classify(name, description, history=True)
    if c is None or c["commodity"] != "electricity":
        return None
    return c["kind"], c["scale"]


def _stem(name: str) -> str:
    return " ".join(w.lower() for w in re.split(r"[^A-Za-z0-9]+", name or "") if w and w.lower() not in STEM_DROP)


def _parse_hhmm(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(text))
    if not m or int(m.group(1)) > 24 or int(m.group(2)) > 59 or (int(m.group(1)) == 24 and int(m.group(2))):
        raise ValueError(f"Occupied time {text!r} is not HH:MM.")
    return int(m.group(1)), int(m.group(2))


def _percentile(values: list[float], pct: float) -> float | None:
    """Linear interpolation between closest ranks (as numpy's default)."""
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * max(0.0, min(100.0, float(pct))) / 100.0
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def _r(x: float | None, nd: int = 3) -> float | None:
    return None if x is None else round(x + 0.0, nd)


def _fmt_h(seconds: float) -> str:
    h = seconds / 3600
    if h < 2:
        return f"{seconds / 60:.0f} min"
    return f"{h:.1f} h" if h < 48 else f"{h / 24:.1f} days"


def _when(iso_text: str | None) -> str:
    if not iso_text:
        return ""
    return datetime.fromisoformat(iso_text).strftime("%a %b %d %H:%M")


def _group_key(meter: dict) -> str:
    """Totals group: commodity, thermal split by service, therm-metered gas apart from m³."""
    c = meter["commodity"]
    if c == "thermal":
        return f"thermal_{meter['service']}" if meter.get("service") else "thermal"
    if c == "gas" and meter["unit"] == "therms":
        return "gas_therms"
    return c


GROUP_ORDER = ("electricity", "thermal_heating", "thermal_cooling", "thermal", "gas", "gas_therms", "water", "steam")
GROUP_LABEL = {"electricity": "Electricity", "thermal_heating": "Heating (thermal)", "thermal_cooling": "Cooling (thermal)",
               "thermal": "Thermal", "gas": "Natural gas", "gas_therms": "Natural gas (therms)", "water": "Water",
               "steam": "Steam"}


def _rate_key(s: dict, meter: dict) -> str | None:
    """The settings key that prices this meter's unit, or None."""
    price = _price(s, meter)
    return None if price is None else price[0]


def _price(s: dict, meter: dict) -> tuple[str, float, float, str | None] | None:
    """(key shown, rate as shown, rate per output unit, metric key it was converted from) or None."""
    g = _group_key(meter)
    if _us(s) and meter["commodity"] in US_UNITS and meter["unit"] != "therms":  # US output units
        key, per, metric = US_RATES[meter["commodity"]]
        if s.get(key) is not None:
            return key, float(s[key]), float(s[key]) / per, None
        if s.get(metric) is not None:
            per_unit = float(s[metric]) / US_UNITS[meter["commodity"]][2]
            return key, round(per_unit * per, 6), per_unit, metric
        return None
    keys = {"electricity": ["rate_per_kwh"], "thermal_heating": ["rate_per_kbtu_heating", "rate_per_kbtu"],
            "thermal_cooling": ["rate_per_kbtu_cooling", "rate_per_kbtu"], "thermal": ["rate_per_kbtu"],
            "gas": ["rate_per_m3_gas"], "gas_therms": ["rate_per_therm"], "water": ["rate_per_m3_water"],
            "steam": ["rate_per_kg_steam"]}[g]
    key = next((k for k in keys if s.get(k) is not None), None)
    return None if key is None else (key, float(s[key]), float(s[key]), None)


def _cost(s: dict, key: str | None, total: float, after: float) -> dict | None:
    if key is None:
        return None
    rate = float(s[key])
    return {"currency": s["currency"], key: rate, "total": round(total * rate, 2), "after_hours": round(after * rate, 2)}


def _meter_cost(s: dict, meter: dict, total: float, after: float) -> dict | None:
    price = _price(s, meter)
    if price is None:
        return None
    key, shown, per_unit, source = price
    cost = {"currency": s["currency"], key: shown, "total": round(total * per_unit, 2), "after_hours": round(after * per_unit, 2)}
    if source:
        cost["converted_from"] = source
    return cost


# --------------------------------------------------------------- calendar
class Calendar:
    """Local days of the window and the occupied spans in each, as epoch seconds."""

    def __init__(self, s: dict, tz, start: float, end: float):
        self.tz = tz
        sh, sm = _parse_hhmm(s["occupied_start"])
        eh, em = _parse_hhmm(s["occupied_end"])
        occ_days = {int(d) for d in s["occupied_days"]}
        first = datetime.fromtimestamp(start, tz).date()
        last = datetime.fromtimestamp(end, tz).date()
        self.days: list[tuple[date, float, float, list[tuple[float, float]]]] = []
        d = first
        while d <= last:
            d0 = self._epoch(d, 0, 0)
            d1 = self._epoch(d + timedelta(days=1), 0, 0)
            occ: list[tuple[float, float]] = []
            if d.weekday() in occ_days:
                a, b = self._epoch(d, sh, sm), self._epoch(d, eh, em)
                if (sh, sm) < (eh, em):
                    occ.append((a, b))
                elif (sh, sm) > (eh, em):  # an overnight shift: the morning end, then the evening start
                    occ += [(d0, b), (a, d1)]
            if d1 > start and d0 < end:
                self.days.append((d, d0, d1, occ))
            d += timedelta(days=1)
        self.starts = [x[1] for x in self.days]

    def _epoch(self, d: date, h: int, m: int) -> float:
        if h == 24:
            d, h = d + timedelta(days=1), 0
        return datetime.combine(d, time(h, m), tzinfo=self.tz).timestamp()

    def day_index(self, t: float) -> int:
        return bisect.bisect_right(self.starts, t) - 1

    def split(self, a: float, b: float):
        """Yield (day index, seconds, occupied seconds) for the span [a, b)."""
        i = max(0, self.day_index(a))
        while i < len(self.days) and self.days[i][1] < b:
            _, d0, d1, occ = self.days[i]
            lo, hi = max(a, d0), min(b, d1)
            if hi > lo:
                occ_s = sum(max(0.0, min(hi, ob) - max(lo, oa)) for oa, ob in occ)
                yield i, hi - lo, occ_s
            i += 1

    def describe(self, s: dict) -> str:
        days = sorted({int(d) for d in s["occupied_days"]})
        if not days:
            return "never occupied"
        runs = []
        for _, grp in itertools.groupby(enumerate(days), key=lambda x: x[1] - x[0]):
            g = [d for _, d in grp]
            runs.append(DAY_NAMES[g[0]] if len(g) == 1 else f"{DAY_NAMES[g[0]]}-{DAY_NAMES[g[-1]]}")
        return f"{', '.join(runs)} {s['occupied_start']}-{s['occupied_end']}"


# ----------------------------------------------------------------- meters
def find_meters(conn: sqlite3.Connection) -> list[dict]:
    """Utility meters: counters and rates from exported points, plus unlinked station histories named like a meter.

    Each is {source: point|history, id, name, commodity, service, measure: counter|rate, kind, units, unit,
    rate_unit, equip_id, scale, assumed, log_id}. kind is energy|power for electricity (as before) and
    energy|volume|mass|rate for the others. scale converts the stored value to unit (counters) or rate_unit
    (rates). units is what the meter reports in; assumed is True when no units were stated and they were
    guessed from the name or tags. log_id is a point's linked station history (used when the point has no
    readings in a window), or the history itself.
    """
    out: list[dict] = []
    links: dict[int, int] = {}
    for r in conn.execute("SELECT id, point_id FROM trendlogs WHERE point_id IS NOT NULL AND present=1 ORDER BY id"):
        links.setdefault(int(r["point_id"]), int(r["id"]))
    sql = ("SELECT id, object_type, name, description, units, equip_id, tags FROM points "
           "WHERE present=1 AND tag_status != 'excluded' AND object_type LIKE 'analog%' ORDER BY name, id")
    for r in conn.execute(sql):
        c = classify(r["name"], r["description"] or "", r["units"] or "", db.jl(r["tags"]), object_type=r["object_type"])
        if c is None:
            continue
        out.append({"source": "point", "id": int(r["id"]), "name": r["name"], **c, "equip_id": r["equip_id"],
                    "log_id": links.get(int(r["id"]))})
    for r in conn.execute("SELECT id, name, description FROM trendlogs WHERE point_id IS NULL AND present=1 ORDER BY name, id"):
        c = classify(r["name"], r["description"] or "", history=True)
        if c is None:
            continue
        out.append({"source": "history", "id": int(r["id"]), "name": r["name"], **c, "equip_id": None,
                    "log_id": int(r["id"])})
    return out


def _rows(conn: sqlite3.Connection, meter: dict, start: float, end: float, use_history: bool) -> list[tuple[float, float]]:
    """Sorted (ts, value) samples: the last one before the window, those in it, and the first one after it."""
    if use_history:
        table, key, ident = "station_history", "log_id", meter["log_id"]
    else:
        table, key, ident = "readings", "point_id", meter["id"]
    q = f"SELECT ts, value FROM {table} WHERE {key}=? AND value IS NOT NULL AND "
    rows: list[tuple[float, float]] = []
    before = conn.execute(q + "ts<? ORDER BY ts DESC LIMIT 1", (ident, start)).fetchone()
    if before:
        rows.append((float(before["ts"]), float(before["value"])))
    rows += [(float(r["ts"]), float(r["value"])) for r in conn.execute(q + "ts>=? AND ts<=? ORDER BY ts", (ident, start, end))]
    after = conn.execute(q + "ts>? ORDER BY ts LIMIT 1", (ident, end)).fetchone()
    if not use_history:
        cur = conn.execute("SELECT value, ts FROM current WHERE point_id=?", (ident,)).fetchone()
        if cur and cur["ts"] is not None and cur["value"] is not None:
            cts = float(cur["ts"])
            if (not rows or cts > rows[-1][0]) and cts <= end:
                rows.append((cts, float(cur["value"])))
    if after:
        rows.append((float(after["ts"]), float(after["value"])))
    scale = float(meter["scale"])
    return [(t, v * scale) for t, v in rows]


def _counter_segments(rows: list[tuple[float, float]], s: dict, meter: dict, tz,
                      notes: list[str]) -> list[tuple[float, float, float, bool]]:
    """(a, b, amount, covered) spans from a cumulative counter."""
    stale_s = float(s["stale_min"]) * 60.0
    unit, rate_unit = meter["unit"], meter["rate_unit"]
    typical = "demand" if meter["commodity"] in ("electricity", "thermal") else "flow"
    factor = float(s.get(f"spike_factor_{meter['commodity']}") or s["spike_factor"])
    spans = []  # [a, b, inc, kind]
    for (t0, v0), (t1, v1) in itertools.pairwise(rows):
        if t1 <= t0:
            continue
        if v1 >= v0:
            spans.append([t0, t1, v1 - v0, "up"])
        elif v0 - v1 <= max(0.001, abs(v0) * 1e-7):
            spans.append([t0, t1, 0.0, "up"])  # rounding jitter, not a reset
        else:
            spans.append([t0, t1, max(0.0, v1), "reset"])
    rates = [inc / (b - a) * 3600.0 for a, b, inc, k in spans if k == "up" and inc > 0]
    median = statistics.median(rates) if rates else 0.0
    limit = factor * median
    out: list[tuple[float, float, float, bool]] = []
    resets: list[float] = []
    bad_resets: list[float] = []
    spikes: list[tuple[float, float]] = []
    for a, b, inc, kind in spans:
        rate = inc / (b - a) * 3600.0
        if median > 0 and rate > limit:
            if kind == "reset":
                bad_resets.append(b)
            else:
                spikes.append((b, inc))
            out.append((a, b, 0.0, False))  # left out, and counted as no data
            continue
        if kind == "reset":
            resets.append(b)
        out.append((a, b, inc, (b - a) <= stale_s + 1.0))
    when = lambda t: datetime.fromtimestamp(t, tz).strftime("%a %b %d %H:%M")  # noqa: E731
    if resets:
        notes.append(f"Counter reset or rollover detected {len(resets)} time{'s' if len(resets) != 1 else ''} "
                     f"(first {when(resets[0])}); the reading after each reset was counted as new consumption from 0.")
    if bad_resets:
        notes.append(f"The counter dropped {len(bad_resets)} time{'s' if len(bad_resets) != 1 else ''} to a reading too high "
                     f"to be a fresh count (first {when(bad_resets[0])}); those intervals were left out.")
    if spikes:
        notes.append(f"Ignored {len(spikes)} counter jump{'s' if len(spikes) != 1 else ''} of more than "
                     f"{factor:g}x the typical {typical} of {median * meter.get('rate_k', 1.0):.1f} {rate_unit} (first {when(spikes[0][0])}, "
                     f"{spikes[0][1]:,.1f} {unit}); likely a meter glitch or replacement.")
    return out


def _rate_segments(rows: list[tuple[float, float]], s: dict, end: float) -> list[tuple[float, float, float, bool]]:
    """Spans from a rate step series (rate per hour), each value held at most stale_min."""
    stale_s = float(s["stale_min"]) * 60.0
    out: list[tuple[float, float, float, bool]] = []
    for i, (t, v) in enumerate(rows):
        nxt = rows[i + 1][0] if i + 1 < len(rows) else end
        b = min(nxt, t + stale_s, end)
        if b > t:
            out.append((t, b, v * (b - t) / 3600.0, True))
    return out


# ----------------------------------------------------------------- one meter
LEGACY = ("total_kwh", "occupied_kwh", "after_hours_kwh", "peak_kw", "baseload_kw")


def _meter_summary(conn: sqlite3.Connection, meter: dict, s: dict, cal: Calendar, start: float, end: float) -> dict:
    tz = cal.tz
    notes: list[str] = []
    out = {k: meter[k] for k in ("source", "id", "name", "kind", "units", "equip_id", "commodity", "service", "measure",
                                 "unit", "rate_unit")}
    out.update({k: None for k in LEGACY})
    out.update({"total": None, "occupied": None, "after_hours": None, "after_hours_pct": None, "peak_rate": None,
                "peak_ts": None, "peak_at": None, "baseload_rate": None, "cost": None, "data_coverage_pct": 0.0,
                "days": [], "notes": notes})
    elec = meter["commodity"] == "electricity"
    rk = meter.get("rate_k", 1.0)
    if meter.get("assumed"):
        notes.append(f"No units are configured on this {'point' if meter['source'] == 'point' else 'history'}; "
                     f"assumed {meter['units']}.")
    use_history = meter["source"] == "history"
    rows = _rows(conn, meter, start, end, use_history)
    inside = [r for r in rows if start <= r[0] <= end]
    if meter["source"] == "point" and meter.get("log_id"):
        if not inside:
            hist = _rows(conn, meter, start, end, True)
            if any(start <= t <= end for t, _ in hist):
                rows, inside, use_history = hist, [r for r in hist if start <= r[0] <= end], True
                notes.append("No polled readings in the window; used the station history linked to this point.")
        else:
            merged, from_station = pointhistory.point_rows(conn, meter["id"], start, end)
            if from_station:
                have = {t for t, _ in merged}
                scale = float(meter["scale"])
                rows = sorted([(t, float(v) * scale) for t, v in merged if v is not None] + [r for r in rows if r[0] not in have])
                inside = [r for r in rows if start <= r[0] <= end]
                notes.append("Used the station history linked to this point where the poller has no samples.")

    peaks: list[tuple[float, float]] = []  # (ts, rate) candidate peak samples (rate meters)
    if meter["measure"] == "counter":
        segs = _counter_segments(rows, s, meter, tz, notes)
    else:
        segs = _rate_segments([r for r in rows if r[0] <= end], s, end)
        stale_s = float(s["stale_min"]) * 60.0
        pre = [r for r in rows if r[0] < start]
        if pre and start - pre[-1][0] <= stale_s:
            peaks.append((start, pre[-1][1]))
        peaks += inside

    # clip to the window
    clipped: list[tuple[float, float, float, bool]] = []
    for a, b, amt, cov in segs:
        lo, hi = max(a, start), min(b, end)
        if hi > lo:
            clipped.append((lo, hi, amt * (hi - lo) / (b - a), cov))

    # hour bins (epoch hours, as readings_hourly): [covered amount, covered seconds]
    hours: dict[int, list[float]] = {}
    for a, b, amt, cov in clipped:
        if not cov:
            continue
        h = int(a // 3600) * 3600
        while h < b:
            lo, hi = max(a, h), min(b, h + 3600)
            if hi > lo:
                bin_ = hours.setdefault(h, [0.0, 0.0])
                bin_[0] += amt * (hi - lo) / (b - a)
                bin_[1] += hi - lo
            h += 3600

    # rate points: hours with no raw readings at all fall back to the stored hourly rollup
    if meter["measure"] == "rate" and not use_history:
        rolled = 0
        for r in conn.execute("SELECT hour_ts, vavg, vmax FROM readings_hourly WHERE point_id=? AND hour_ts>? AND hour_ts<? "
                              "AND n>0 AND vavg IS NOT NULL ORDER BY hour_ts", (meter["id"], start - 3600, end)):
            h = int(r["hour_ts"])
            if hours.get(h, [0.0, 0.0])[1] > 0:
                continue
            lo, hi = max(float(h), start), min(h + 3600.0, end)
            if hi <= lo:
                continue
            rate = float(r["vavg"]) * float(meter["scale"])
            clipped.append((lo, hi, rate * (hi - lo) / 3600.0, True))
            hours[h] = [rate * (hi - lo) / 3600.0, hi - lo]
            if r["vmax"] is not None:
                peaks.append((max(float(h), start), float(r["vmax"]) * float(meter["scale"])))
            rolled += 1
        if rolled:
            notes.append(f"{rolled} hour{'s' if rolled != 1 else ''} with no raw readings (purged or never polled) "
                         f"came from the stored hourly averages.")

    covered = sum(b - a for a, b, _, cov in clipped if cov)
    out["data_coverage_pct"] = _r(min(100.0, covered / (end - start) * 100.0), 1)
    if not clipped or (not any(cov for *_, cov in clipped) and not any(k for _, _, k, _ in clipped)):
        notes.append("No data in the window.")
        return out

    # days and occupied / after-hours
    days = [{"amt": 0.0, "occ": 0.0, "cov": 0.0, "peak": None, "peak_ts": None} for _ in cal.days]
    occupied = 0.0
    total = 0.0
    for a, b, amt, cov in clipped:
        rate = amt / (b - a)
        total += amt
        for i, secs, occ_s in cal.split(a, b):
            days[i]["amt"] += rate * secs
            days[i]["occ"] += rate * occ_s
            if cov:
                days[i]["cov"] += secs
            occupied += rate * occ_s

    # hourly average rate, peak and baseload
    hourly: list[tuple[int, float]] = []
    for h, (e, cov_s) in sorted(hours.items()):
        span = min(h + 3600.0, end) - max(float(h), start)
        if span >= 900 and cov_s >= 0.5 * span:
            hourly.append((h, e / cov_s * 3600.0))
    if meter["measure"] == "counter":
        peaks = [(float(h), v) for h, v in hourly]
    for t, v in peaks:
        i = cal.day_index(t)
        if 0 <= i < len(days) and (days[i]["peak"] is None or v > days[i]["peak"]):
            days[i]["peak"], days[i]["peak_ts"] = v, t
    if peaks:
        pt, pk = max(peaks, key=lambda x: (x[1], -x[0]))
        out.update(peak_rate=_r(pk * rk), peak_ts=pt, peak_at=db.iso(pt, tz))
    base = _percentile([v for _, v in hourly], s["baseload_percentile"])
    out["baseload_rate"] = _r(None if base is None else base * rk)

    after = total - occupied
    out.update(total=_r(total), occupied=_r(occupied), after_hours=_r(after),
               after_hours_pct=_r(after / total * 100.0, 1) if total > 0 else None,
               cost=_meter_cost(s, meter, total, after))
    for (d, d0, d1, _), x in zip(cal.days, days, strict=True):
        day = {"date": d.isoformat(), "total": _r(x["amt"]), "occupied": _r(x["occ"]), "after_hours": _r(x["amt"] - x["occ"]),
               "peak_rate": _r(None if x["peak"] is None else x["peak"] * rk), "peak_at": db.iso(x["peak_ts"], tz) if x["peak_ts"] is not None else None,
               "coverage_pct": _r(x["cov"] / (min(d1, end) - max(d0, start)) * 100.0, 1),
               "partial": d0 < start or d1 > end}
        if elec:
            day.update(kwh=day["total"], occupied_kwh=day["occupied"], after_hours_kwh=day["after_hours"], peak_kw=day["peak_rate"])
        out["days"].append(day)
    if elec:
        out.update(total_kwh=out["total"], occupied_kwh=out["occupied"], after_hours_kwh=out["after_hours"],
                   peak_kw=out["peak_rate"], baseload_kw=out["baseload_rate"])
    if meter["commodity"] == "thermal":
        if _us(s):
            out["total_kwh_equiv"] = _r(total / KBTU_PER_KWH)
            if meter["service"] == "cooling":
                out.update(total_ton_hours=_r(total / 12.0), peak_tons=_r(None if out["peak_rate"] is None else pk / 12.0),
                           baseload_tons=_r(None if base is None else base / 12.0))
        else:
            out.update(total_kwh_equiv=_r(total / KBTU_PER_KWH), total_gj=_r(total / KBTU_PER_GJ))
    hv = s.get("gas_kbtu_per_m3")
    if meter["commodity"] == "gas" and hv:
        if meter["unit"] == "therms" and _us(s):
            out["approx_ccf"] = _r(total * KBTU_PER_THERM / float(hv) * US_UNITS["gas"][2])
        elif meter["unit"] == "therms":
            out["approx_m3"] = _r(total * KBTU_PER_THERM / float(hv))
        else:
            out["approx_therms"] = _r(total * meter.get("metric_k", 1.0) * float(hv) / KBTU_PER_THERM)

    # gaps
    gaps = _gaps(clipped, start, end)
    if gaps:
        lost = sum(b - a for a, b in gaps)
        longest = max(gaps, key=lambda g: g[1] - g[0])
        spread = any(k > 0 and not c for _, _, k, c in clipped)
        what = ("the meter's count across a gap was spread evenly over it" if spread
                else ("no energy is counted for that time" if meter["commodity"] in ("electricity", "thermal")
                      else "no use is counted for that time"))
        notes.append(f"{len(gaps)} gap{'s' if len(gaps) != 1 else ''} in the data totalling {_fmt_h(lost)} "
                     f"(longest {_fmt_h(longest[1] - longest[0])}, from {_when(db.iso(longest[0], tz))}); {what}.")
    return out


def _gaps(clipped: list[tuple[float, float, float, bool]], start: float, end: float) -> list[tuple[float, float]]:
    """Uncovered spans of the window, merged; spans under a minute are ignored."""
    cov = sorted((a, b) for a, b, _, c in clipped if c)
    gaps: list[tuple[float, float]] = []
    t = start
    for a, b in cov:
        if a > t:
            gaps.append((t, a))
        t = max(t, b)
    if t < end:
        gaps.append((t, end))
    return [g for g in gaps if g[1] - g[0] >= 60.0]


# -------------------------------------------------------------------- API
def summary(conn: sqlite3.Connection, settings: dict, start_ts: float, end_ts: float, tz, *, meter: str | None = None,
            commodity: str | None = None) -> dict:
    """Utility use per meter over [start_ts, end_ts], with day boundaries and occupied hours in tz.

    settings is the cfg["energy"] dict; missing keys take the defaults. tz is a tzinfo (or an IANA
    name). meter limits the result to meters with that name or on that equip id (case-insensitive).
    commodity limits it to electricity, thermal (or heating / cooling), gas, water or steam.

    totals keeps the electricity figures at its top level (kwh, after_hours_kwh, cost, meters...) as
    before, and has every commodity under totals["by_commodity"]; it is None when no meter has data.
    """
    if isinstance(tz, str):
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(tz)
    s = _settings(settings)
    start, end = float(start_ts), float(end_ts)
    notes: list[str] = []
    result: dict = {"window": {"start_ts": start, "end_ts": end, "start": db.iso(start, tz), "end": db.iso(end, tz),
                               "tz": str(getattr(tz, "key", tz)), "hours": _r(max(0.0, end - start) / 3600.0, 2)},
                    "meters": [], "totals": None, "notes": notes}
    if end <= start:
        notes.append("The window is empty (end is not after start).")
        return result
    cal = Calendar(s, tz, start, end)
    result["window"]["occupied"] = cal.describe(s)
    meters = find_meters(conn)
    if commodity:
        key = commodity.strip().lower()
        if key in ("heating", "cooling"):
            meters = [m for m in meters if m["commodity"] == "thermal" and m["service"] == key]
        elif key in COMMODITIES:
            meters = [m for m in meters if m["commodity"] == key]
        else:
            notes.append(f"Unknown commodity {commodity!r}; use one of {', '.join(COMMODITIES)}, heating or cooling.")
            meters = []
        if key in COMMODITIES + ("heating", "cooling") and not meters:
            notes.append(f"No {key} meters found.")
    if meter:
        key = meter.strip().lower()
        picked = [m for m in meters if m["name"].lower() == key or (m["equip_id"] or "").lower() == key]
        if not picked:
            names = ", ".join(m["name"] for m in meters) or "none found"
            notes.append(f"No meter is named {meter!r} or belongs to equip {meter!r}. Meters: {names}.")
        meters = picked
    elif not meters and not commodity:
        notes.append("No utility meters found: no kW / kWh, BTU, gas, water or steam points and no station history named "
                     "like a meter.")
    if _us(s):
        result["window"]["units"] = "us"
    elif str(s.get("units") or "metric").strip().lower() != "metric":
        notes.append(f"Unknown units {s['units']!r}; showing metric. Use \"metric\" or \"us\".")
    result["meters"] = [_meter_summary(conn, _output_meter(m, s), s, cal, start, end) for m in meters]
    result["totals"] = _totals(result["meters"], s, notes)
    return result


def _totals(meters: list[dict], s: dict, notes: list[str]) -> dict | None:
    for m in meters:
        m.setdefault("commodity", "electricity")
        m.setdefault("service", None)
        m.setdefault("unit", "kWh")
        m.setdefault("rate_unit", "kW")
        m.setdefault("measure", "counter" if m.get("kind") == "energy" else "rate")
        if m.get("total") is None and m.get("total_kwh") is not None:  # a legacy-shaped meter dict
            m["total"], m["after_hours"] = m["total_kwh"], m["after_hours_kwh"]
        m["in_totals"] = False
    with_data = [m for m in meters if m.get("total") is not None]
    counters = [m for m in with_data if m["measure"] == "counter"]
    counted: list[dict] = []
    for m in with_data:
        if m["measure"] == "rate":
            twin = next((e for e in counters if e["commodity"] == m["commodity"] and e["service"] == m["service"]
                         and ((m["equip_id"] and e["equip_id"] == m["equip_id"])
                              or (e["equip_id"] == m["equip_id"] and _stem(e["name"]) == _stem(m["name"])))), None)
            if twin is not None:
                where = f"on the same equipment ({m['equip_id']})" if m["equip_id"] else "for the same meter"
                elec = m["commodity"] == "electricity"
                which = "totals" if elec else f"{GROUP_LABEL[_group_key(m)].lower()} totals"
                what = "energy" if m["commodity"] in ("electricity", "thermal") else m["commodity"]
                notes.append(f"{m['name']} ({m['rate_unit']}) is left out of the {which}: {twin['name']} "
                             f"({twin['unit']} counter) {where} already counts that {what}.")
                continue
        m["in_totals"] = True
        counted.append(m)
    if not counted:
        return None
    hv = s.get("gas_kbtu_per_m3")
    us = _us(s)
    gas_unit = US_UNITS["gas"][0] if us else "m³"
    groups: dict[str, list[tuple[dict, float]]] = {}
    for m in counted:
        g = _group_key(m)
        if g == "gas_therms" and hv:  # therms -> approximate m³ (or CCF)
            groups.setdefault("gas", []).append((m, KBTU_PER_THERM / float(hv) * (US_UNITS["gas"][2] if us else 1.0)))
        else:
            groups.setdefault(g, []).append((m, 1.0))
    by: dict[str, dict] = {}
    for g in GROUP_ORDER:
        members = groups.get(g)
        if not members:
            continue
        first = members[0][0]
        total = sum(m["total"] * f for m, f in members)
        after = sum(m["after_hours"] * f for m, f in members)
        # the group's cost is the sum of its meters' costs, so the report adds up to the cent
        prices = [_price(s, m) for m, _ in members]
        keys = {p[0] if p else None for p in prices}
        cost = None
        if None not in keys and all(m.get("cost") for m, _ in members):
            cost = {"currency": s["currency"]}
            if len(keys) == 1 and len({p[1] for p in prices}) == 1:
                cost[prices[0][0]] = prices[0][1]
                if prices[0][3]:
                    cost["converted_from"] = prices[0][3]
            cost.update(total=round(sum(m["cost"]["total"] for m, _ in members), 2),
                        after_hours=round(sum(m["cost"]["after_hours"] for m, _ in members), 2))
        elif len(keys) == 1 and None not in keys:  # legacy-shaped meter dicts carry no cost of their own
            cost = _cost(s, keys.pop(), total, after)
        unit = gas_unit if g == "gas" else first["unit"]
        grp = {"commodity": first["commodity"], "service": first["service"] if first["commodity"] == "thermal" else None,
               "unit": unit, "total": _r(total), "occupied": _r(total - after), "after_hours": _r(after),
               "after_hours_pct": _r(after / total * 100.0, 1) if total > 0 else None, "cost": cost,
               "meters": [m["name"] for m, _ in members]}
        if first["commodity"] == "thermal" and us:
            grp["kwh_equiv"] = _r(total / KBTU_PER_KWH)
            if g == "thermal_cooling":
                grp["ton_hours"] = _r(total / 12.0)
        elif first["commodity"] == "thermal":
            grp.update(kwh_equiv=_r(total / KBTU_PER_KWH), gj=_r(total / KBTU_PER_GJ))
        if any(f != 1.0 for _, f in members):
            grp["approximate"] = True
            notes.append(f"Gas metered in therms is added to the {gas_unit} total at {float(hv):g} kBTU per m³ (approximate).")
        by[g] = grp
        if len(members) > 1:
            label = "The totals" if g == "electricity" else f"The {GROUP_LABEL[g].lower()} totals"
            what = "energy" if first["commodity"] in ("electricity", "thermal") else "use"
            notes.append(f"{label} add {len(members)} meters together; if one is a sub-meter of another, "
                         f"its {what} is counted twice.")
    e = by.get("electricity")
    legacy = {"kwh": e["total"] if e else None, "occupied_kwh": e["occupied"] if e else None,
              "after_hours_kwh": e["after_hours"] if e else None, "after_hours_pct": e["after_hours_pct"] if e else None,
              "cost": e["cost"] if e else None, "meters": e["meters"] if e else []}
    return {**legacy, "by_commodity": by}


# ---------------------------------------------------------------- summary
def _num(x: float, unit: str) -> str:
    """Small volumes (water in m³) need two decimals to mean anything."""
    return f"{x:,.2f}" if abs(x) < 100 and unit.split("/")[0] in ("m³", "therms", "CCF") else f"{x:,.1f}"


def _qty(x: float | None, unit: str) -> str:
    if x is None:
        return "-"
    if unit == "US gal" and abs(x) >= 100_000:
        return f"{x / 1000:,.1f} kgal"
    return f"{_num(x, unit)} {unit}"


def _money(cost: dict | None, key: str = "total") -> str:
    if not cost:
        return "-"
    cur = str(cost["currency"])
    return f"${cost[key]:,.2f} {cur}" if cur in ("CAD", "USD") else f"{cost[key]:,.2f} {cur}"


def _extra(m: dict) -> str:
    """Other views of a total: kWh-equivalent and GJ for thermal, approximate m³ / therms for gas."""
    th = m.get("total_ton_hours", m.get("ton_hours"))
    if th is not None:
        return f" ({th:,.1f} ton-hours, {m.get('total_kwh_equiv', m.get('kwh_equiv')):,.1f} kWh eq)"
    if m.get("total_kwh_equiv") is not None and m.get("total_gj") is None:
        return f" ({m['total_kwh_equiv']:,.1f} kWh eq)"
    if m.get("kwh_equiv") is not None and m.get("gj") is None:
        return f" ({m['kwh_equiv']:,.1f} kWh eq)"
    if m.get("total_kwh_equiv") is not None:
        return f" ({m['total_kwh_equiv']:,.1f} kWh eq, {m['total_gj']:,.2f} GJ)"
    if m.get("kwh_equiv") is not None:
        return f" ({m['kwh_equiv']:,.1f} kWh eq, {m['gj']:,.2f} GJ)"
    if m.get("approx_ccf") is not None:
        return f" (about {m['approx_ccf']:,.1f} CCF)"
    if m.get("approx_m3") is not None:
        return f" (about {m['approx_m3']:,.1f} m³)"
    if m.get("approx_therms") is not None:
        return f" (about {m['approx_therms']:,.1f} therms)"
    return ""


def summarize(result: dict) -> str:
    """A short Markdown summary of a summary() result, grouped by commodity."""
    w = result.get("window", {})
    lines = [f"**Energy window:** {_when(w.get('start'))} to {_when(w.get('end'))} ({w.get('tz')})"]
    if w.get("occupied"):
        lines.append(f"Occupied hours: {w['occupied']}. Anything outside those hours counts as after hours.")
    lines.append("")
    meters = result.get("meters", [])
    by = (result.get("totals") or {}).get("by_commodity", {})
    if not meters:
        lines.append("No meter data to show.")
    short = (w.get("hours") or 0) <= 14 * 24
    grouped: dict[str, list[dict]] = {}
    for m in meters:
        grouped.setdefault(_group_key(m) if m.get("commodity") else "electricity", []).append(m)
    for g in GROUP_ORDER:
        if g not in grouped:
            continue
        ms = grouped[g]
        unit, rate_unit = ms[0].get("unit", "kWh"), ms[0].get("rate_unit", "kW")
        flow = ms[0].get("commodity", "electricity") in ("gas", "water", "steam")
        lines += [f"## {GROUP_LABEL[g]}: {unit}, {'flow' if flow else 'demand'} in {rate_unit}", ""]
        tot = by.get(g)
        if tot and len(tot["meters"]) > 1:
            cost = f", cost {_money(tot['cost'])} ({_money(tot['cost'], 'after_hours')} after hours)" if tot.get("cost") else ""
            pct = "" if tot["after_hours_pct"] is None else f" ({tot['after_hours_pct']:g}%)"
            approx = "about " if tot.get("approximate") else ""
            lines += [f"**Total ({', '.join(tot['meters'])}):** {approx}{_qty(tot['total'], tot['unit'])}{_extra(tot)}, of which "
                      f"{_qty(tot['after_hours'], tot['unit'])}{pct} after hours{cost}.", ""]
        for m in ms:
            _meter_md(m, lines, short, flow)
    lines += [f"- {n}" for n in result.get("notes", [])]
    if any(m.get("baseload_rate", m.get("baseload_kw")) is not None for m in meters):
        lines += ["", "Baseload is the low end of the hourly average demand or flow: the load that never switches off."]
    return "\n".join(lines).rstrip() + "\n"


def _meter_md(m: dict, lines: list[str], short: bool, flow: bool) -> None:
    unit, rate_unit = m.get("unit", "kWh"), m.get("rate_unit", "kW")
    counter = m.get("measure", "counter" if m.get("kind") == "energy" else "rate") == "counter"
    what = f"{unit} counter" if counter else (f"{rate_unit} demand" if not flow else f"{rate_unit} flow")
    same = ("kilowatt-hours", "kilowatts", "kilo-btus", "kilo-btus-per-hour", "cubic-meters", "cubic-meters-per-hour",
            "kilograms", "kilograms-per-hour", "therms")
    if m.get("units") and m["units"] not in (unit, rate_unit) + same:
        what += f", read in {m['units']}"
    src = ", station history" if m["source"] == "history" else ""
    equip = f", {m['equip_id']}" if m["equip_id"] else ""
    total = m.get("total", m.get("total_kwh"))
    left_out = " - not in the totals" if total is not None and not m.get("in_totals", True) else ""
    lines.append(f"### {m['name']} ({what}{equip}{src}){left_out}")
    if total is None:
        lines.append("")
        lines += [f"- {n}" for n in m["notes"]]
        lines.append("")
        return
    after, pct = m.get("after_hours", m.get("after_hours_kwh")), m["after_hours_pct"]
    pct = "" if pct is None else f" ({pct:g}%)"
    peak_v, base_v = m.get("peak_rate", m.get("peak_kw")), m.get("baseload_rate", m.get("baseload_kw"))
    peak = "-" if peak_v is None else f"{_qty(peak_v, rate_unit)} {_when(m['peak_at'])}"
    base = _qty(base_v, rate_unit)
    head = "Peak flow" if flow else "Peak demand"
    lines += ["", f"| Total | After hours | {head} | Baseload | Cost | Data |", "|---|---|---|---|---|---|",
              f"| {_qty(total, unit)}{_extra(m)} | {_qty(after, unit)}{pct} | {peak} | {base} | {_money(m['cost'])} | "
              f"{m['data_coverage_pct']:g}% |", ""]
    if short and m["days"]:
        div, day_unit = (1000.0, "kgal") if unit == "US gal" and abs(total) >= 100_000 else (1.0, unit)
        lines += [f"| Day | {day_unit} | Occupied | After hours | Peak {rate_unit} |", "|---|---|---|---|---|"]
        for d in m["days"]:
            day = datetime.fromisoformat(d["date"]).strftime("%a %b %d") + (" (part)" if d["partial"] else "")
            pv = d.get("peak_rate", d.get("peak_kw"))
            pk = "-" if pv is None else _num(pv, rate_unit)
            tv, ov = d.get("total", d.get("kwh")), d.get("occupied", d.get("occupied_kwh"))
            av = d.get("after_hours", d.get("after_hours_kwh"))
            lines.append(f"| {day} | {_num(tv / div, day_unit)} | {_num(ov / div, day_unit)} | {_num(av / div, day_unit)} | {pk} |")
        lines.append("")
    lines += [f"- {n}" for n in m["notes"]]
    if m["notes"]:
        lines.append("")

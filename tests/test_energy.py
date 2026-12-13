"""Checks for the energy summaries in energy.py, on synthetic meter history.

    python tests/test_energy.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
os.chdir(ROOT)

from niagara_mcp import db  # noqa: E402
from niagara_mcp import energy  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


TZ = ZoneInfo("America/Winnipeg")


def local(y, mo, d, h=0, mi=0) -> float:
    return datetime(y, mo, d, h, mi, tzinfo=TZ).timestamp()


# Friday 2027-01-15 00:00 to Monday 2027-01-18 00:00, Winnipeg local time: one workday and a weekend.
# (Offsets are never hard-coded: current tzdata may have Manitoba on UTC-5 all year from 2027.)
T0 = local(2027, 1, 15)
T1 = local(2027, 1, 18)
H = 3600.0
Q = 900.0  # 15 min

conn = db.connect(Path(tempfile.mkdtemp(prefix="niagara_energy_")) / "t.db")
db.init(conn, None)
_next_id = [0]


def point(name, equip, tags, units="", otype="analog-input", status="auto", present=1) -> int:
    _next_id[0] += 1
    pid = _next_id[0]
    conn.execute(
        "INSERT INTO points(id, object_type, instance, name, units, equip_id, tags, tag_status, present) VALUES (?,?,?,?,?,?,?,?,?)",
        (pid, otype, pid, name, units, equip, db.jd({**{t: True for t in tags}, "point": True}), status, present),
    )
    if equip:
        conn.execute("INSERT OR IGNORE INTO equips(id, dis) VALUES (?,?)", (equip, equip))
    return pid


def occupied(t: float) -> bool:
    dt = datetime.fromtimestamp(t, TZ)
    return dt.weekday() < 5 and 7 <= dt.hour < 18


def load_kw(t: float, occ_kw: float, after_kw: float) -> float:
    return occ_kw if occupied(t) else after_kw


# ---- Main_kWh: a counter read every 15 min; 50 kW occupied, 10 kW after hours.
#      The counter resets to 0 just after the Sat 11:45 reading, and jumps by 5000 kWh (a glitch) at Sun 12:00.
main_kwh = point("Main_kWh", "PM-1", ["elec", "energy", "sensor"], "kilowatt-hours")
RESET_AT = local(2027, 1, 16, 12)
SPIKE_AT = local(2027, 1, 17, 12)
rows = []
counter = 100_000.0
t = T0 - Q
while t <= T1 + Q:
    if t > T0 - Q:
        counter += load_kw(t - Q, 50, 10) * Q / H
    if t == RESET_AT:
        counter = load_kw(t - Q, 50, 10) * Q / H  # reset during the last interval: only its own consumption shows
    if t == SPIKE_AT:
        counter += 5000.0
    rows.append((main_kwh, t, counter))
    t += Q
conn.executemany("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)", rows)

# ---- Main_kW on the same meter: 40 kW occupied, 5 kW after hours, one 15 min peak of 60 kW on Fri 10:00,
#      and no readings from Sat 02:00 (held for 60 min) to Sat 05:00
main_kw = point("Main_kW", "PM-1", ["elec", "power", "sensor"], "kilowatts")
PEAK_AT = local(2027, 1, 15, 10)
GAP = (local(2027, 1, 16, 2), local(2027, 1, 16, 5))
rows = []
t = T0
while t < T1:
    if not (GAP[0] < t < GAP[1]):
        rows.append((main_kw, t, 60.0 if t == PEAK_AT else load_kw(t, 40, 5)))
    t += Q
conn.executemany("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)", rows)

# ---- RTU1_Pwr in watts: 3000 W constant (3 kW) on its own equip
rtu = point("RTU1_Pwr", "RTU-1", ["elec", "power", "sensor"], "watts")
conn.executemany("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)",
                 [(rtu, T0 + k * Q, 3000.0) for k in range(int((T1 - T0) / Q))])

# ---- station history of a meter with no exported point: hourly counter records at 20 kW,
#      the Sat 00:00 record missing (a 2 h interval straddling midnight)
conn.execute("INSERT INTO trendlogs(id, instance, name, description, point_id, present) VALUES (1, 1, 'Elec_Meter_kWh', '', NULL, 1)")
rows = []
t = T0 - H
v = 5000.0
while t <= T1 + H:
    if t != local(2027, 1, 16):
        rows.append((1, t, v))
    v += 20.0
    t += H
conn.executemany("INSERT INTO station_history(log_id, ts, value) VALUES (?,?,?)", rows)

# ---- not meters (or not listed separately)
point("Main_kVA", "PM-1", ["elec", "power", "apparent", "sensor"], "kilovolt-amperes")
point("Old_kW", "PM-2", ["elec", "power", "sensor"], "kilowatts", present=0)
point("Sys_kW", "PM-3", ["elec", "power", "sensor"], "kilowatts", status="excluded")
point("Demand_Limit", "PM-1", ["elec", "power", "sp"], "kilowatts", otype="analog-value")
point("AHU1_SAT", "AHU-1", ["sensor", "temp", "air", "discharge"], "degrees-celsius")
conn.execute("INSERT INTO trendlogs(id, instance, name, point_id, present) VALUES (2, 2, 'Main_kWh_Hist', ?, 1)", (main_kwh,))
conn.execute("INSERT INTO trendlogs(id, instance, name, point_id, present) VALUES (3, 3, 'AHU1_SAT_Hist', NULL, 1)")
conn.execute("INSERT INTO trendlogs(id, instance, name, description, point_id, present) "
             "VALUES (4, 4, 'Bldg_Gas_Meter', 'Gas meter', NULL, 1)")
# a power point with no units, tagged kW by the tagger; history only as hourly rollups, the week before
untagged = point("PM4_Demand", "PM-4", ["elec", "power", "sensor"], "")
WEEK0 = T0 - 7 * 86400
conn.executemany("INSERT INTO readings_hourly(point_id, hour_ts, vmin, vavg, vmax, n) VALUES (?,?,?,?,?,?)",
                 [(untagged, int(WEEK0 + k * H), 6.0, 7.0, 9.0 if k == 5 else 8.0, 4) for k in range(24)])

print("Finding meters")
meters = energy.find_meters(conn)
by = {m["name"]: m for m in meters}
check(set(by) == {"Main_kWh", "Main_kW", "RTU1_Pwr", "Elec_Meter_kWh", "PM4_Demand"}, "the five meters are found", str(sorted(by)))
check(by["Main_kWh"]["kind"] == "energy" and by["Main_kW"]["kind"] == "power", "kWh is energy, kW is power")
check(by["RTU1_Pwr"]["scale"] == 0.001, "watts are converted to kW")
check(by["Elec_Meter_kWh"]["source"] == "history" and by["Elec_Meter_kWh"]["kind"] == "energy" and by["Elec_Meter_kWh"]["id"] == 1,
      "an unlinked history named like a meter is an energy source", str(by.get("Elec_Meter_kWh")))
check(by["PM4_Demand"]["kind"] == "power", "a point with no units but power + elec tags is a power meter")
check(by["Main_kWh"]["log_id"] == 2, "a linked history is attached to its point, not listed separately")
check(energy._history_kind("Main electrical meter", "") == ("energy", 1.0), "'Main electrical meter' is an energy history")
check(energy._history_kind("Site_MWh", "") == ("energy", 1000.0), "MWh histories are scaled to kWh")
check(energy._history_kind("AHU1_SAT_Hist", "") is None and energy._history_kind("Bldg_Gas_Meter", "Gas meter") is None,
      "temperature and gas histories are not electrical meters")
check(energy._history_kind("Peak_Demand_kW", "") is None, "a peak demand register is not integrated")

S = {"rate_per_kwh": 0.10}
res = energy.summary(conn, S, T0, T1, TZ)
M = {m["name"]: m for m in res["meters"]}

print("Result shape")
check(set(res) == {"window", "meters", "totals", "notes"}, "summary returns window, meters, totals and notes")
check(res["window"]["start_ts"] == T0 and res["window"]["tz"] == "America/Winnipeg" and res["window"]["hours"] == 72,
      "window echoes the times and the zone", str(res["window"]))
check(res["window"]["occupied"] == "Mon-Fri 07:00-18:00", "the occupied schedule is described", res["window"].get("occupied", ""))

print("kWh counter")
k = M["Main_kWh"]
# Fri: 11 h x 50 + 13 h x 10 = 680; Sat: 240; Sun: 240 less the 2.5 kWh interval lost with the glitch
check(k["total_kwh"] == 1157.5, "total over the reset, less the glitch interval", str(k["total_kwh"]))
check(k["after_hours_kwh"] == 607.5 and k["occupied_kwh"] == 550, "after-hours / occupied split", f"{k['after_hours_kwh']} {k['occupied_kwh']}")
check(k["after_hours_pct"] == 52.5, "after-hours percent", str(k["after_hours_pct"]))
days = {d["date"]: d for d in k["days"]}
check(list(days) == ["2027-01-15", "2027-01-16", "2027-01-17"], "three local days", str(list(days)))
check(days["2027-01-15"]["kwh"] == 680 and days["2027-01-15"]["occupied_kwh"] == 550 and days["2027-01-15"]["after_hours_kwh"] == 130,
      "Friday split at local midnight (UTC days would differ)", str(days["2027-01-15"]))
check(days["2027-01-16"]["kwh"] == 240 and days["2027-01-16"]["occupied_kwh"] == 0, "Saturday is all after hours", str(days["2027-01-16"]))
check(days["2027-01-17"]["kwh"] == 237.5, "Sunday loses only the glitch interval", str(days["2027-01-17"]))
check(not any(d["partial"] for d in k["days"]), "whole days are not partial")
check(k["peak_kw"] == 50 and k["peak_at"] == db.iso(local(2027, 1, 15, 7), TZ), "peak is the first 50 kW hour", f"{k['peak_kw']} {k['peak_at']}")
check(days["2027-01-16"]["peak_kw"] == 10, "Saturday peak is 10 kW", str(days["2027-01-16"]["peak_kw"]))
check(k["baseload_kw"] == 10, "baseload is the after-hours 10 kW", str(k["baseload_kw"]))
check(k["cost"] == {"currency": "CAD", "rate_per_kwh": 0.1, "total": 115.75, "after_hours": 60.75}, "cost at $0.10/kWh", str(k["cost"]))
check(any("reset" in n for n in k["notes"]), "the counter reset is noted", str(k["notes"]))
check(any("Ignored 1 counter jump" in n for n in k["notes"]), "the glitch is noted", str(k["notes"]))
check(k["data_coverage_pct"] == 99.7, "the glitch interval counts as no data (71.75 of 72 h)", str(k["data_coverage_pct"]))

print("kW meter")
p = M["Main_kW"]
# Fri: 11 x 40 + 13 x 5 + 5 (60 kW for 15 min) = 510; Sat: 24 x 5 less 2 h of gap = 110; Sun: 120
check(p["total_kwh"] == 740, "integrated kWh, value held 60 min into the gap", str(p["total_kwh"]))
pd = {d["date"]: d for d in p["days"]}
check(pd["2027-01-15"]["kwh"] == 510 and pd["2027-01-16"]["kwh"] == 110 and pd["2027-01-17"]["kwh"] == 120,
      "per-day kWh", str([d["kwh"] for d in p["days"]]))
check(p["peak_kw"] == 60 and p["peak_at"] == db.iso(PEAK_AT, TZ), "peak is the 60 kW sample", f"{p['peak_kw']} {p['peak_at']}")
check(p["data_coverage_pct"] == 97.2, "two hours without data", str(p["data_coverage_pct"]))
check(p["baseload_kw"] == 5, "baseload 5 kW", str(p["baseload_kw"]))
check(any("1 gap" in n and "2.0 h" in n for n in p["notes"]), "the gap is noted", str(p["notes"]))
check(p["after_hours_kwh"] == 65 + 110 + 120, "kW meter after hours", str(p["after_hours_kwh"]))

print("Watts meter and station history")
r = M["RTU1_Pwr"]
check(r["total_kwh"] == 216 and r["peak_kw"] == 3 and r["after_hours_kwh"] == 183, "3000 W for 72 h is 216 kWh", str(r["total_kwh"]))
h = M["Elec_Meter_kWh"]
hd = {d["date"]: d for d in h["days"]}
check(h["total_kwh"] == 1440 and h["after_hours_kwh"] == 1220, "history total and after hours", f"{h['total_kwh']} {h['after_hours_kwh']}")
check(hd["2027-01-15"]["kwh"] == 480 and hd["2027-01-16"]["kwh"] == 480,
      "the 2 h interval over midnight is split evenly between the days", str([d["kwh"] for d in h["days"]]))
check(h["data_coverage_pct"] == 97.2 and any("spread evenly" in n for n in h["notes"]),
      "the missing record is a gap whose energy is spread", f"{h['data_coverage_pct']} {h['notes']}")

print("Totals and double counting")
tot = res["totals"]
check(sorted(tot["meters"]) == ["Elec_Meter_kWh", "Main_kWh", "RTU1_Pwr"], "totals use the kWh counter, not the kW meter on PM-1", str(tot["meters"]))
check(not M["Main_kW"]["in_totals"] and M["Main_kWh"]["in_totals"], "in_totals flags")
check(tot["kwh"] == 1157.5 + 1440 + 216 and tot["after_hours_kwh"] == 607.5 + 1220 + 183, "total kWh and after hours", str(tot))
check(tot["cost"]["total"] == 281.35, "total cost", str(tot["cost"]))
check(any("Main_kW (kW) is left out" in n for n in res["notes"]), "the double counting rule is explained", str(res["notes"]))
check(any("sub-meter" in n for n in res["notes"]), "a note warns that sub-meters would count twice")
check(M["PM4_Demand"]["total_kwh"] is None and "No data in the window." in M["PM4_Demand"]["notes"],
      "a meter with no data in the window says so", str(M["PM4_Demand"]))
pair = energy._totals([{"name": "Main_kW", "kind": "power", "equip_id": None, "total_kwh": 5.0, "after_hours_kwh": 1.0},
                       {"name": "Main_kWh", "kind": "energy", "equip_id": None, "total_kwh": 6.0, "after_hours_kwh": 2.0}],
                      energy._settings({}), [])
check(pair["meters"] == ["Main_kWh"], "with no equip, a kW and kWh of the same name stem are one meter", str(pair))

print("Meter filter, partial days and windows")
one = energy.summary(conn, S, T0, T1, TZ, meter="main_kwh")
check([m["name"] for m in one["meters"]] == ["Main_kWh"] and one["totals"]["kwh"] == 1157.5, "filter by name, case-insensitive")
pm1 = energy.summary(conn, S, T0, T1, TZ, meter="pm-1")
check(sorted(m["name"] for m in pm1["meters"]) == ["Main_kW", "Main_kWh"] and pm1["totals"]["meters"] == ["Main_kWh"],
      "filter by equip keeps both PM-1 meters and totals the kWh one")
kw_only = energy.summary(conn, S, T0, T1, TZ, meter="Main_kW")
check(kw_only["totals"]["kwh"] == 740, "a kW meter on its own is totalled")
none = energy.summary(conn, S, T0, T1, TZ, meter="nope")
check(none["meters"] == [] and none["totals"] is None and "No meter is named" in none["notes"][0], "an unknown meter gives a note")
half = energy.summary(conn, S, local(2027, 1, 15, 12), local(2027, 1, 16, 12), TZ, meter="Main_kWh")
hdays = half["meters"][0]["days"]
check([d["partial"] for d in hdays] == [True, True] and [d["kwh"] for d in hdays] == [360, 120],
      "noon to noon: two partial days, 6 h x 50 + 6 h x 10 and 12 h x 10", str(hdays))
empty = energy.summary(conn, S, T1, T0, TZ)
check(empty["meters"] == [] and empty["totals"] is None and empty["notes"], "an empty window returns a note, not an error")
later = energy.summary(conn, S, T1 + 7 * 86400, T1 + 8 * 86400, TZ, meter="Main_kWh")
check(later["meters"][0]["total_kwh"] is None and later["totals"] is None, "a window with no data has no figures")
old = energy.summary(conn, {}, WEEK0, WEEK0 + 86400, TZ, meter="PM4_Demand")
o = old["meters"][0]
check(o["total_kwh"] == 168 and o["peak_kw"] == 9 and o["data_coverage_pct"] == 100 and o["cost"] is None,
      "hourly rollups stand in when raw readings are gone", str(o))
check(any("hourly averages" in n for n in o["notes"]), "the rollup fallback is noted", str(o["notes"]))

print("Daylight saving and occupied settings")
CHI = ZoneInfo("America/Chicago")  # still springs forward on 2027-03-14
conn.execute("INSERT INTO trendlogs(id, instance, name, point_id, present) VALUES (5, 5, 'DST_Meter_kWh', NULL, 1)")
D0 = datetime(2027, 3, 13, tzinfo=CHI).timestamp()
conn.executemany("INSERT INTO station_history(log_id, ts, value) VALUES (?,?,?)",
                 [(5, D0 + k * H, 10.0 * k) for k in range(80)])
dst = energy.summary(conn, {}, D0, datetime(2027, 3, 16, tzinfo=CHI).timestamp(), CHI, meter="DST_Meter_kWh")
dd = {d["date"]: d["kwh"] for d in dst["meters"][0]["days"]}
check(dd.get("2027-03-14") == 230 and dd.get("2027-03-13") == 240, "the spring-forward day has 23 hours", str(dd))
weekend = energy.summary(conn, {"occupied_days": [5, 6], "occupied_start": "00:00", "occupied_end": "24:00"}, T0, T1, TZ,
                         meter="Main_kWh")
check(weekend["meters"][0]["after_hours_kwh"] == 680, "settings change which days are occupied", str(weekend["meters"][0]["after_hours_kwh"]))

print("Markdown summary")
md = energy.summarize(res)
check("| Total | After hours | Peak demand | Baseload | Cost | Data |" in md and "### Main_kWh" in md, "a table per meter", md[:400])
check("| Day | kWh | Occupied | After hours | Peak kW |" in md and "Fri Jan 15" in md, "a per-day table for a short window")
check("1,157.5 kWh" in md and "$115.75 CAD" in md, "figures are formatted", md)
check("### Main_kW (kW demand, PM-1) - not in the totals" in md, "a meter left out of the totals is marked")
long = energy.summary(conn, {}, T0 - 20 * 86400, T1, TZ, meter="Main_kWh")
check("| Day |" not in energy.summarize(long), "no per-day table over 14 days")
check("window is empty" in energy.summarize(empty), "an empty window still summarizes")

# =================================================================== other utilities
# A second database, so the electricity checks above stay exactly as they were.
conn2 = db.connect(Path(tempfile.mkdtemp(prefix="niagara_utility_")) / "t.db")
db.init(conn2, None)
_uid = [0]


def upoint(name, equip, tags, units="", otype="analog-input") -> int:
    _uid[0] += 1
    conn2.execute(
        "INSERT INTO points(id, object_type, instance, name, units, equip_id, tags, tag_status, present) VALUES (?,?,?,?,?,?,?,?,1)",
        (_uid[0], otype, _uid[0], name, units, equip, db.jd({**{t: True for t in tags}, "point": True}), "auto"),
    )
    return _uid[0]


def counter_rows(pid, occ, after, start=100_000.0, reset_at=None, step=Q):
    """A counter read every step from T0 - step to T1 + step, rising at occ / after units per hour."""
    rows, v, t = [], start, T0 - step
    while t <= T1 + step:
        if t > T0 - step:
            v += load_kw(t - step, occ, after) * step / H
        if t == reset_at:
            v = load_kw(t - step, occ, after) * step / H
        rows.append((pid, t, v))
        t += step
    conn2.executemany("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)", rows)


def rate_rows(pid, occ, after):
    conn2.executemany("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)",
                      [(pid, T0 + k * Q, load_kw(T0 + k * Q, occ, after)) for k in range(int((T1 - T0) / Q))])


# chilled water BTU meter: ton-hour counter and tons rate on one equip; 100 tons occupied, 20 after hours
chw_th = upoint("CHW_TonHrs", "BTU-1", ["sensor"], "ton-hours")
counter_rows(chw_th, 100, 20)
chw_t = upoint("CHW_Tons", "BTU-1", ["sensor"], "tons-refrigeration")
rate_rows(chw_t, 100, 20)
# heating hot water kBTU counter, 500 MBH occupied / 200 after hours, reset at Sat 12:00
hw = upoint("HW_kBTU", "BTU-2", ["sensor"], "kilo-btus")
counter_rows(hw, 500, 200, reset_at=RESET_AT)
# gas: an m³ counter (10 / 2 m³/h) and a therm history (1 therm/h)
gas = upoint("Gas_Meter", "GM-1", ["sensor"], "cubic-meters")
counter_rows(gas, 10, 2, start=5000.0)
conn2.execute("INSERT INTO trendlogs(id, instance, name, point_id, present) VALUES (1, 1, 'Boiler_Gas_Therms', NULL, 1)")
conn2.executemany("INSERT INTO station_history(log_id, ts, value) VALUES (?,?,?)",
                  [(1, T0 - H + k * H, 300.0 + k) for k in range(75)])
# domestic water in US gallons: 600 gal/h (10 gpm) occupied, 60 gal/h after hours
dcw = upoint("DCW_Meter", "WM-1", ["sensor"], "us-gallons")
counter_rows(dcw, 600, 60, start=1000.0)
# steam flow, 1000 lb/h occupied / 200 lb/h after hours
stm = upoint("Steam_Flow", "STM-1", ["sensor", "flow"], "pounds-mass-per-hour")
rate_rows(stm, 1000, 200)
# electricity, 10 kW constant
el = upoint("Main_kWh", "PM-1", ["elec", "energy", "sensor"], "kilowatt-hours")
counter_rows(el, 10, 10)
# not meters: a supply temperature, a loop flow, a valve, an air flow, a gas meter with no units
upoint("CHWS_T", "CH-1", ["sensor", "temp", "chilled", "water", "leaving"], "degrees-celsius")
loop = upoint("CHW_Loop_Flow", "CHWP-1", ["sensor", "flow", "chilled", "water"], "us-gallons-per-minute")
rate_rows(loop, 500, 500)
upoint("HW_Vlv", "AHU-1", ["cmd", "hot", "water", "valve"], "percent", otype="analog-output")
upoint("AHU1_SA_CFM", "AHU-1", ["sensor", "air", "flow", "discharge"], "cubic-feet-per-minute")
upoint("Bldg_Gas_Meter", "GM-2", ["sensor"], "")

print("Utilities: finding meters")
um = {m["name"]: m for m in energy.find_meters(conn2)}
check(set(um) == {"CHW_TonHrs", "CHW_Tons", "HW_kBTU", "Gas_Meter", "Boiler_Gas_Therms", "DCW_Meter", "Steam_Flow", "Main_kWh"},
      "the utility meters are found and the temperature, loop flow, valve, air flow and unit-less gas are not", str(sorted(um)))
check((um["CHW_TonHrs"]["commodity"], um["CHW_TonHrs"]["service"], um["CHW_TonHrs"]["measure"], um["CHW_TonHrs"]["scale"])
      == ("thermal", "cooling", "counter", 12.0), "ton-hours are a cooling kBTU counter x 12", str(um["CHW_TonHrs"]))
check(um["CHW_Tons"]["measure"] == "rate" and um["CHW_Tons"]["rate_unit"] == "kBTU/h" and um["CHW_Tons"]["scale"] == 12.0,
      "tons are a kBTU/h rate x 12")
check(um["HW_kBTU"]["service"] == "heating" and um["HW_kBTU"]["unit"] == "kBTU", "HW kBTU is heating")
check(um["Gas_Meter"]["commodity"] == "gas" and um["Gas_Meter"]["kind"] == "volume" and um["Gas_Meter"]["unit"] == "m³", "gas m³ counter")
check(um["Boiler_Gas_Therms"]["commodity"] == "gas" and um["Boiler_Gas_Therms"]["unit"] == "therms" and
      um["Boiler_Gas_Therms"]["source"] == "history", "a therm history is gas, kept in therms")
check(um["DCW_Meter"]["commodity"] == "water" and abs(um["DCW_Meter"]["scale"] - 0.00378541) < 1e-12, "US gallons to m³")
check(um["Steam_Flow"]["commodity"] == "steam" and um["Steam_Flow"]["rate_unit"] == "kg/h" and um["Steam_Flow"]["scale"] == 0.453592,
      "lb/h to kg/h")
check(um["Main_kWh"]["commodity"] == "electricity" and um["Main_kWh"]["kind"] == "energy", "electricity keeps kind energy")
cl = energy.classify
c = cl("CHW_kWh", units="kilowatt-hours", tags={"chilled": True, "water": True, "energy": True, "sensor": True})
check(c and c["commodity"] == "thermal" and c["service"] == "cooling" and c["scale"] == 3.41214, "a CHW kWh point is thermal", str(c))
c = cl("CHWP1_kW", units="kilowatts", tags={"chilled": True, "water": True, "pump": True, "power": True})
check(c and c["commodity"] == "electricity", "a chilled water pump's kW is electricity", str(c))
c = cl("BTU_Meter_Energy", tags={"elec": True, "energy": True, "active": True, "sensor": True})
check(c and c["commodity"] == "thermal" and c["assumed"] and c["unit"] == "kBTU", "a BTU meter tagged elec is thermal (kBTU assumed)", str(c))
check(cl("HW_MBH")["measure"] == "rate" and cl("HW_MBH")["service"] == "heating", "MBH in a name is a heating rate")
check(cl("Plant_GJ", history=True)["scale"] == 947.817, "GJ to kBTU")
check(cl("Water_m3", history=True)["commodity"] == "water" and cl("Gas_m3", history=True)["commodity"] == "gas", "m3 names")
check(cl("Steam_lbs", history=True)["kind"] == "mass" and cl("Gas_CFH", history=True)["measure"] == "rate", "lbs and CFH names")
check(cl("DCW_Flow", units="liters-per-second")["scale"] == 3.6, "L/s to m³/h for domestic water")
check(cl("Imp_Water_Total", units="imperial-gallons")["scale"] == 0.00454609, "imperial gallons to m³")
check(cl("CW_Supply_Flow", units="cubic-feet-per-minute", tags={"air": True}) is None, "an air flow is not a gas meter")
check(cl("CHW_Delta_T", units="delta-degrees-fahrenheit") is None and cl("CHWS_Temp", units="degrees-fahrenheit") is None,
      "temperatures and delta-T are not meters")

RATES = {"rate_per_kwh": 0.1, "rate_per_kbtu_cooling": 0.01, "rate_per_kbtu": 0.02, "rate_per_m3_gas": 0.30,
         "rate_per_therm": 1.0, "rate_per_m3_water": 2.5, "rate_per_kg_steam": 0.05}
u = energy.summary(conn2, RATES, T0, T1, TZ)
U = {m["name"]: m for m in u["meters"]}
by_c = u["totals"]["by_commodity"]

print("Utilities: conversions and figures")
th = U["CHW_TonHrs"]
# ton-hours: Fri 11 x 100 + 13 x 20 = 1360, Sat and Sun 480 each -> 2320 ton-h = 27,840 kBTU
check(th["total"] == 27840 and th["after_hours"] == 14640 and th["unit"] == "kBTU", "cooling counter total in kBTU", str(th["total"]))
check([d["total"] for d in th["days"]] == [16320, 5760, 5760], "cooling per day", str([d["total"] for d in th["days"]]))
check(th["peak_rate"] == 1200 and th["baseload_rate"] == 240, "peak 100 tons = 1200 kBTU/h, baseload 240", f"{th['peak_rate']} {th['baseload_rate']}")
check(th["total_kwh_equiv"] == round(27840 / 3.41214, 3) and th["total_gj"] == round(27840 / 947.817, 3), "kWh-equivalent and GJ")
check(th["total_kwh"] is None and th["cost"] == {"currency": "CAD", "rate_per_kbtu_cooling": 0.01, "total": 278.4, "after_hours": 146.4},
      "cooling cost uses the cooling rate; no electricity figures", str(th["cost"]))
check(U["CHW_Tons"]["total"] == 27840 and U["CHW_Tons"]["peak_rate"] == 1200, "the tons rate integrates to the same kBTU")
hwm = U["HW_kBTU"]
check(hwm["total"] == 17700 and hwm["after_hours"] == 12200, "heating total over a reset", str(hwm["total"]))
check([d["total"] for d in hwm["days"]] == [8100, 4800, 4800] and any("reset" in n for n in hwm["notes"]), "heating per day and reset note")
check(hwm["cost"]["rate_per_kbtu"] == 0.02 and hwm["cost"]["total"] == 354.0, "heating falls back to rate_per_kbtu", str(hwm["cost"]))
g = U["Gas_Meter"]
check(g["total"] == 232 and g["after_hours"] == 122 and g["cost"]["total"] == 69.6 and "approx_therms" not in g,
      "gas m³ total and cost", str(g["total"]))
tm = U["Boiler_Gas_Therms"]
check(tm["total"] == 72 and tm["unit"] == "therms" and tm["cost"]["total"] == 72.0 and "approx_m3" not in tm,
      "therms stay therms without a heating value", str(tm))
w = U["DCW_Meter"]
check(w["total"] == round(10260 * 0.00378541, 3) and w["days"][0]["total"] == round(7380 * 0.00378541, 3),
      "water in m³ from US gallons", f"{w['total']} {w['days'][0]['total']}")
check(w["peak_rate"] == round(600 * 0.00378541, 3) and w["cost"]["total"] == round(10260 * 0.00378541 * 2.5, 2), "water peak flow and cost")
st = U["Steam_Flow"]
check(st["total"] == round(23200 * 0.453592, 3) and st["peak_rate"] == 453.592 and st["peak_at"] == db.iso(local(2027, 1, 15, 7), TZ),
      "steam in kg from lb/h", f"{st['total']} {st['peak_rate']} {st['peak_at']}")
check(st["baseload_rate"] == round(200 * 0.453592, 3) and st["cost"]["total"] == round(23200 * 0.453592 * 0.05, 2), "steam baseload and cost")
check(U["Main_kWh"]["total_kwh"] == 720 and U["Main_kWh"]["total"] == 720, "electricity has both the old and the new fields")

print("Utilities: totals per commodity")
check(list(by_c) == ["electricity", "thermal_heating", "thermal_cooling", "gas", "gas_therms", "water", "steam"],
      "one total per commodity, heating and cooling apart, therms apart from m³", str(list(by_c)))
check(u["totals"]["kwh"] == 720 and u["totals"]["meters"] == ["Main_kWh"], "the top-level totals are electricity only")
check(by_c["thermal_cooling"]["meters"] == ["CHW_TonHrs"] and by_c["thermal_cooling"]["total"] == 27840,
      "the tons rate on BTU-1 is left out of the cooling total")
check(any("CHW_Tons (kBTU/h) is left out of the cooling (thermal) totals" in n for n in u["notes"]), "and that is explained", str(u["notes"]))
check(by_c["thermal_heating"]["total"] == 17700 and by_c["thermal_heating"]["kwh_equiv"] == round(17700 / 3.41214, 3)
      and by_c["thermal_heating"]["unit"] == "kBTU", "heating total with kWh-equivalent")
check(by_c["gas"]["total"] == 232 and by_c["gas_therms"]["total"] == 72 and by_c["gas"]["unit"] == "m³", "gas m³ and therms are not added")
check(by_c["water"]["cost"]["total"] == w["cost"]["total"] and by_c["steam"]["unit"] == "kg", "water and steam totals")
check(not any("sub-meter" in n for n in u["notes"]), "no group adds more than one meter here")
hv = energy.summary(conn2, {"gas_kbtu_per_m3": 36.6}, T0, T1, TZ, commodity="gas")
check(hv["meters"][1]["approx_m3"] == round(7200 / 36.6, 3) or hv["meters"][0].get("approx_m3") == round(7200 / 36.6, 3),
      "with a heating value, therms also show as approximate m³", str([m.get("approx_m3") for m in hv["meters"]]))
gt = hv["totals"]["by_commodity"]
check(list(gt) == ["gas"] and gt["gas"]["total"] == round(232 + 7200 / 36.6, 3) and gt["gas"]["approximate"],
      "and the gas total adds them as approximate m³", str(gt))
check(any(m.get("approx_therms") == round(232 * 36.6 / 100, 3) for m in hv["meters"]), "and m³ show as approximate therms")
check(hv["totals"]["kwh"] is None and hv["totals"]["meters"] == [], "no electricity in a gas-only result")

print("Utilities: filters and summary")
check(sorted(m["name"] for m in energy.summary(conn2, {}, T0, T1, TZ, commodity="cooling")["meters"]) == ["CHW_TonHrs", "CHW_Tons"],
      "commodity=cooling")
check([m["name"] for m in energy.summary(conn2, {}, T0, T1, TZ, commodity="heating")["meters"]] == ["HW_kBTU"], "commodity=heating")
check([m["name"] for m in energy.summary(conn2, {}, T0, T1, TZ, commodity="Water")["meters"]] == ["DCW_Meter"], "commodity=water")
check([m["name"] for m in energy.summary(conn2, {}, T0, T1, TZ, commodity="thermal", meter="btu-1")["meters"]] == ["CHW_TonHrs", "CHW_Tons"],
      "commodity and meter filters combine")
bad = energy.summary(conn2, {}, T0, T1, TZ, commodity="propane")
check(bad["meters"] == [] and bad["totals"] is None and "Unknown commodity" in bad["notes"][0], "an unknown commodity gives a note")
umd = energy.summarize(u)
check("## Cooling (thermal): kBTU, demand in kBTU/h" in umd and "## Water: m³, flow in m³/h" in umd and "## Electricity" in umd,
      "the summary is grouped by commodity with units", umd[:600])
check("| Day | kBTU | Occupied | After hours | Peak kBTU/h |" in umd and "| Total | After hours | Peak flow |" in umd,
      "per-day tables and flow columns in the commodity's units")
check("kWh eq" in umd and "read in ton-hours" in umd and "$278.40 CAD" in umd, "thermal equivalents, source units and costs are shown")
check(umd.index("## Electricity") < umd.index("## Heating") < umd.index("## Cooling") < umd.index("## Natural gas") < umd.index("## Water")
      < umd.index("## Steam"), "commodities in a fixed order")

print("US units and currency")


def near(a, b, tol=0.01) -> bool:
    return a is not None and abs(a - b) <= tol


US_RATES = {"units": "us", "currency": "usd", "rate_per_ccf_gas": 1.20, "rate_per_kgal_water": 10.0, "rate_per_klb_steam": 25.0,
            "rate_per_therm": 1.0, "rate_per_kbtu": 0.02, "rate_per_kbtu_cooling": 0.01, "rate_per_kwh": 0.1}
us = energy.summary(conn2, US_RATES, T0, T1, TZ)
US = {m["name"]: m for m in us["meters"]}
usby = us["totals"]["by_commodity"]
check(us["window"].get("units") == "us" and "units" not in u["window"], "the window says us units (metric results do not change)")
g = US["Gas_Meter"]
check(g["unit"] == "CCF" and g["rate_unit"] == "CFH" and near(g["total"], 232 * 0.353147) and near(g["peak_rate"], 10 * 35.3147),
      "gas in CCF, flow in CFH (1 m³ = 0.353147 CCF = 35.3147 ft³)", f"{g['total']} {g['peak_rate']}")
check(near(g["days"][0]["total"], 136 * 0.353147) and near(g["baseload_rate"], 2 * 35.3147), "gas per day and baseload")
check(g["cost"] == {"currency": "USD", "rate_per_ccf_gas": 1.2, "total": round(g["total"] * 1.2, 2),
                    "after_hours": round(g["after_hours"] * 1.2, 2)}, "gas cost from rate_per_ccf_gas", str(g["cost"]))
w = US["DCW_Meter"]
check(w["unit"] == "US gal" and w["rate_unit"] == "gpm (US gal/min)" and near(w["total"], 10260, 0.001)
      and near(w["days"][0]["total"], 7380, 0.001), "water in US gallons", f"{w['total']} {w['days'][0]['total']}")
check(near(w["peak_rate"], 10, 0.001) and near(w["baseload_rate"], 1, 0.001), "water flow in gpm (per minute)",
      f"{w['peak_rate']} {w['baseload_rate']}")
check(w["cost"]["rate_per_kgal_water"] == 10.0 and w["cost"]["total"] == 102.6, "water cost per 1000 US gal", str(w["cost"]))
st = US["Steam_Flow"]
check(st["unit"] == "lb" and st["rate_unit"] == "lb/h" and near(st["total"], 23200, 0.001) and near(st["peak_rate"], 1000, 0.001)
      and near(st["baseload_rate"], 200, 0.001), "steam in lb and lb/h", f"{st['total']} {st['peak_rate']}")
check(st["cost"]["total"] == 580.0 and st["cost"]["rate_per_klb_steam"] == 25.0, "steam cost per 1000 lb", str(st["cost"]))
th = US["CHW_TonHrs"]
check(th["unit"] == "kBTU" and th["total"] == 27840 and th["total_ton_hours"] == 2320 and th["peak_tons"] == 100
      and th["baseload_tons"] == 20, "cooling stays kBTU and adds ton-hours / tons (1 ton-hour = 12 kBTU)", str(th))
check("total_gj" not in th and th["total_kwh_equiv"] == round(27840 / 3.41214, 3), "no GJ in us mode; kWh equivalent kept")
check("total_gj" not in US["HW_kBTU"] and "total_ton_hours" not in US["HW_kBTU"] and US["HW_kBTU"]["cost"]["total"] == 354.0,
      "heating has no ton-hours and the same kBTU cost")
check(US["Boiler_Gas_Therms"]["unit"] == "therms" and US["Boiler_Gas_Therms"]["total"] == 72, "therm meters stay in therms")
check(US["Main_kWh"]["total_kwh"] == 720 and US["Main_kWh"]["cost"]["total"] == 72.0, "electricity is unchanged")
check(usby["gas"]["unit"] == "CCF" and usby["water"]["unit"] == "US gal" and usby["steam"]["unit"] == "lb"
      and usby["thermal_cooling"]["ton_hours"] == 2320 and "gj" not in usby["thermal_cooling"], "group units follow the mode",
      str({k: v["unit"] for k, v in usby.items()}))
check(usby["water"]["cost"]["total"] == 102.6 and usby["water"]["cost"]["rate_per_kgal_water"] == 10.0, "group cost in US rates")

fb = energy.summary(conn2, {"units": "US", "rate_per_m3_gas": 0.30, "rate_per_m3_water": 2.5, "rate_per_kg_steam": 0.05}, T0, T1, TZ)
FB = {m["name"]: m for m in fb["meters"]}
check(FB["Gas_Meter"]["cost"]["total"] == 69.6 and FB["Gas_Meter"]["cost"]["converted_from"] == "rate_per_m3_gas"
      and near(FB["Gas_Meter"]["cost"]["rate_per_ccf_gas"], 0.30 * 2.83168, 1e-6), "metric gas rate converted to per CCF",
      str(FB["Gas_Meter"]["cost"]))
check(FB["DCW_Meter"]["cost"]["total"] == round(10260 * 0.00378541 * 2.5, 2)
      and near(FB["DCW_Meter"]["cost"]["rate_per_kgal_water"], 2.5 * 3.78541, 1e-6), "metric water rate converted to per kgal",
      str(FB["DCW_Meter"]["cost"]))
check(FB["Steam_Flow"]["cost"]["total"] == round(23200 * 0.453592 * 0.05, 2)
      and near(FB["Steam_Flow"]["cost"]["rate_per_klb_steam"], 0.05 * 453.592, 1e-6), "metric steam rate converted to per klb",
      str(FB["Steam_Flow"]["cost"]))
check(fb["totals"]["by_commodity"]["gas"]["cost"]["converted_from"] == "rate_per_m3_gas", "group cost says it was converted")
hvus = energy.summary(conn2, {"units": "us", "gas_kbtu_per_m3": 36.6}, T0, T1, TZ, commodity="gas")
HV = {m["name"]: m for m in hvus["meters"]}
check(near(HV["Boiler_Gas_Therms"]["approx_ccf"], 7200 / 36.6 * 0.353147) and "approx_m3" not in HV["Boiler_Gas_Therms"],
      "therms show as approximate CCF", str(HV["Boiler_Gas_Therms"].get("approx_ccf")))
check(near(HV["Gas_Meter"]["approx_therms"], 232 * 0.366, 0.001), "CCF meters still show approximate therms", str(HV["Gas_Meter"]))
check(hvus["totals"]["by_commodity"]["gas"]["unit"] == "CCF"
      and near(hvus["totals"]["by_commodity"]["gas"]["total"], (232 + 7200 / 36.6) * 0.353147), "and the gas total is in CCF")
usmd = energy.summarize(us)
check("## Natural gas: CCF, flow in CFH" in usmd and "## Water: US gal, flow in gpm (US gal/min)" in usmd
      and "## Steam: lb, flow in lb/h" in usmd, "summary headings in US units", usmd[:300])
check("| Day | US gal | Occupied | After hours | Peak gpm (US gal/min) |" in usmd and "2,320.0 ton-hours" in usmd and "GJ" not in usmd,
      "US day tables and ton-hours")
check("$102.60 USD" in usmd and "$580.00 USD" in usmd, "USD amounts", usmd)
eur = energy.summarize(energy.summary(conn2, {"units": "us", "currency": "eur", "rate_per_klb_steam": 25.0}, T0, T1, TZ, commodity="steam"))
check("580.00 EUR" in eur and "$580.00" not in eur, "other currencies show the code only", eur)
check(energy._qty(250_000.0, "US gal") == "250.0 kgal" and energy._qty(99_000.0, "US gal") == "99,000.0 US gal",
      "large gallon totals read in kgal")
odd = energy.summary(conn2, {"units": "imperial"}, T0, T1, TZ, commodity="water")
check(any("Unknown units" in n for n in odd["notes"]) and odd["meters"][0]["unit"] == "m³", "unknown units fall back to metric")

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)

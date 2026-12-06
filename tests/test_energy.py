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
os.chdir(ROOT)

import db  # noqa: E402
import energy  # noqa: E402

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

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)

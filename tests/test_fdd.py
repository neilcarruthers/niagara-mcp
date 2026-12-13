"""Checks for the fault detection rules in fdd.py, on synthetic history.

    python tests/test_fdd.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
os.chdir(ROOT)

from niagara_mcp import db  # noqa: E402
from niagara_mcp import fdd  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


T0 = 1_800_000_000.0          # window start (epoch s)
HOURS = 8
T1 = T0 + HOURS * 3600         # window end
HEARTBEAT = 15 * 60

conn = db.connect(Path(tempfile.mkdtemp(prefix="niagara_fdd_")) / "t.db")
db.init(conn, None)
_next_id = [0]


def point(name, otype, equip, tags, units="", status="auto", present=1) -> int:
    _next_id[0] += 1
    pid = _next_id[0]
    conn.execute(
        "INSERT INTO points(id, object_type, instance, name, units, equip_id, tags, tag_status, present) VALUES (?,?,?,?,?,?,?,?,?)",
        (pid, otype, pid, name, units, equip, db.jd({**{t: True for t in tags}, "point": True}), status, present),
    )
    conn.execute("INSERT OR IGNORE INTO equips(id, dis) VALUES (?,?)", (equip, equip))
    return pid


def history(pid: int, changes: list[tuple[float, float]], *, start: float = 0.0, end: float = HOURS * 3600) -> None:
    """Store a step series like the poller does: a row at every change (offsets in seconds from T0)
    and a heartbeat row at least every 15 min, from `start` to `end`."""
    changes = sorted(changes)
    rows: list[tuple[float, float]] = []
    value = changes[0][1]
    t = start
    i = 0
    while t <= end:
        if i < len(changes) and changes[i][0] <= t:
            value = changes[i][1]
            rows.append((changes[i][0], value))
            i += 1
            continue
        if not rows or t - rows[-1][0] >= HEARTBEAT:
            rows.append((t, value))
        nxt = min(t + HEARTBEAT, changes[i][0] if i < len(changes) else end + 1)
        t = max(nxt, t + 1)
    conn.executemany("INSERT INTO readings(point_id, ts, value, status_flags) VALUES (?,?,?,'')",
                     [(pid, T0 + ts, v, ) for ts, v in rows])


def m(minutes: float) -> float:
    return minutes * 60.0


A = "analog-input"
AO = "analog-output"
BO, BI = "binary-output", "binary-input"

# ---- AHU-1: heating + cooling overlap for 30 min
hw1 = point("AHU1_HW_Vlv", AO, "AHU-1", ["cmd", "hot", "water", "valve"], "percent")
chw1 = point("AHU1_CHW_Vlv", AO, "AHU-1", ["cmd", "chilled", "water", "valve"], "percent")
history(hw1, [(0, 0), (m(60), 50), (m(120), 0)])
history(chw1, [(0, 0), (m(90), 40), (m(150), 0)])

# ---- AHU-2: heating only (cooling closed); AHU-3: a 10 min overlap, under the 15 min minimum
hw2 = point("AHU2_HW_Vlv", AO, "AHU-2", ["cmd", "hot", "water", "valve"], "percent")
chw2 = point("AHU2_CHW_Vlv", AO, "AHU-2", ["cmd", "chilled", "water", "valve"], "percent")
history(hw2, [(0, 60)])
history(chw2, [(0, 0), (m(200), 5)])  # 5% is under the 10% open threshold
hw3 = point("AHU3_HW_Vlv", AO, "AHU-3", ["cmd", "hot", "water", "valve"], "percent")
chw3 = point("AHU3_CHW_Vlv", AO, "AHU-3", ["cmd", "chilled", "water", "valve"], "percent")
history(hw3, [(0, 0), (m(100), 50), (m(110), 0)])
history(chw3, [(0, 0), (m(100), 50), (m(110), 0)])

# ---- AHU-1 supply fan: status lost for 60 min while commanded on; return fan follows (30 s delay)
sfc = point("AHU1_SF_Cmd", BO, "AHU-1", ["cmd", "fan", "run", "discharge"])
sfs = point("AHU1_SF_Sts", BI, "AHU-1", ["sensor", "fan", "run", "discharge"])
rfc = point("AHU1_RF_Cmd", BO, "AHU-1", ["cmd", "fan", "run", "return"])
rfs = point("AHU1_RF_Sts", BI, "AHU-1", ["sensor", "fan", "run", "return"])
history(sfc, [(0, 0), (m(30), 1), (m(400), 0)])
history(sfs, [(0, 0), (m(30) + 30, 1), (m(200), 0), (m(260), 1), (m(400) + 30, 0)])
history(rfc, [(0, 0), (m(30), 1), (m(400), 0)])
history(rfs, [(0, 0), (m(30) + 30, 1), (m(400) + 30, 0)])

# ---- AHU-2 supply fan: starts twice an hour, status follows 30 s later (no fault)
sf2c = point("AHU2_SF_Cmd", BO, "AHU-2", ["cmd", "fan", "run"])
sf2s = point("AHU2_SF_Sts", BI, "AHU-2", ["sensor", "fan", "run"])
cyc = [(m(k * 30), 1.0) for k in range(HOURS * 2)] + [(m(k * 30 + 20), 0.0) for k in range(HOURS * 2)]
history(sf2c, cyc)
history(sf2s, [(t + 30, v) for t, v in cyc] + [(0, 0)])

# ---- RTU-2 compressor: 3 min on / 4 min off -> about 8.6 starts per hour
comp = point("RTU2_Comp_Sts", BI, "RTU-2", ["sensor", "run"])
comp_changes = []
for k in range(int(HOURS * 60 / 7)):
    comp_changes += [(m(k * 7), 1.0), (m(k * 7 + 3), 0.0)]
history(comp, comp_changes)

# ---- flatline: SAT stuck all window; RAT varies; SAT_SP is constant but a setpoint;
#      zone temp is stuck for only the last 3 h
sat = point("AHU1_SAT", A, "AHU-1", ["sensor", "temp", "air", "discharge"], "degrees-celsius")
rat = point("AHU1_RAT", A, "AHU-1", ["sensor", "temp", "air", "return"], "degrees-celsius")
satsp = point("AHU1_SAT_SP", "analog-value", "AHU-1", ["sp", "temp", "air", "discharge"], "degrees-celsius")
znt = point("VAV1_ZNT", A, "VAV-1", ["sensor", "temp", "air", "zone"], "degrees-celsius")
history(sat, [(0, 13.0)])
history(rat, [(m(k * 20), 21.0 + (k % 5) * 0.3) for k in range(HOURS * 3)])
history(satsp, [(0, 13.0)])
history(znt, [(m(k * 20), 21.0 + (k % 3) * 0.4) for k in range(15)] + [(m(300), 22.0)])

# ---- out of range: OAT in °F reads 300 °F for 30 min; RTU OAT in °F is a normal 70 °F;
#      humidity 105% for 20 min; a damper at 120% for 30 min; a damper at 100.005% (tolerance)
oat = point("AHU1_OAT", A, "AHU-1", ["sensor", "temp", "air", "outside"], "degrees-fahrenheit")
history(oat, [(0, 20.0), (m(100), 300.0), (m(130), 21.0), (m(300), 22.5)])
oat2 = point("RTU2_OAT", A, "RTU-2", ["sensor", "temp", "air", "outside"], "degrees-fahrenheit")
history(oat2, [(0, 70.0), (m(240), 71.5)])
rh = point("AHU1_RA_RH", A, "AHU-1", ["sensor", "humidity", "air", "return"], "percent-relative-humidity")
history(rh, [(0, 40.0), (m(50), 105.0), (m(70), 41.0)])
dmp = point("VAV1_Dmpr", AO, "VAV-1", ["cmd", "damper"], "percent")
history(dmp, [(0, 30.0), (m(10), 120.0), (m(40), 35.0)])
dmp2 = point("VAV2_Dmpr", AO, "VAV-2", ["cmd", "damper"], "percent")
history(dmp2, [(0, 100.005), (m(60), 50.0)])
hwst = point("BLR1_HWS_T", A, "BLR-1", ["sensor", "temp", "hot", "water"], "degrees-celsius")
history(hwst, [(0, 82.0), (m(200), 100.0), (m(300), 85.0)])

# ---- skipped: an excluded point and a removed point, both wildly out of range; a sensor with no data
excl = point("Sys_CPU_Temp", A, "AHU-1", ["sensor", "temp"], "degrees-celsius", status="excluded")
history(excl, [(0, 500.0)])
gone = point("AHU1_Old_T", A, "AHU-1", ["sensor", "temp"], "degrees-celsius", present=0)
history(gone, [(0, 500.0)])
mat = point("AHU1_MAT", A, "AHU-1", ["sensor", "temp", "air", "mixed"], "degrees-celsius")

# ---- current newer than the last stored row extends a series
cur_pt = point("RTU2_ZNT", A, "RTU-2", ["sensor", "temp", "air", "zone"], "degrees-celsius")
history(cur_pt, [(0, 22.0), (m(60), 22.4)], end=m(120))
conn.execute("INSERT INTO current(point_id, value, ts) VALUES (?,?,?)", (cur_pt, 23.0, T0 + m(150)))

settings = {"window_hours": HOURS}  # everything else from the defaults
res = fdd.run(conn, settings, T0, T1)
F = res["findings"]


def found(rule: str, name: str) -> list[dict]:
    return [f for f in F if f["rule"] == rule and name in f["points"]]


print("Result shape")
check(set(res) == {"window", "findings", "checked", "notes"}, "run returns window, findings, checked and notes")
check(res["window"] == {"start_ts": T0, "end_ts": T1}, "window echoes the times")
check(set(res["checked"]) == set(fdd.RULES), "checked has a count for every rule", str(res["checked"]))
keys = {"rule", "severity", "equip", "points", "message", "evidence", "first_ts", "last_ts", "duration_min"}
check(all(set(f) == keys for f in F), "every finding has the documented fields")
order = [(fdd.SEVERITY_ORDER[f["severity"]], -f["duration_min"]) for f in F]
check(order == sorted(order), "findings are sorted by severity then duration")

print("Simultaneous heating and cooling")
shc = found("simultaneous_heating_cooling", "AHU1_HW_Vlv")
check(len(shc) == 1 and shc[0]["equip"] == "AHU-1" and shc[0]["severity"] == "high", "AHU-1 overlap is found", str(shc))
check(shc and shc[0]["duration_min"] == 30 and shc[0]["first_ts"] == T0 + m(90) and shc[0]["last_ts"] == T0 + m(115),
      "overlap lasts 30 min from 01:30", str(shc and shc[0]))
check(shc and shc[0]["evidence"]["peak_heating"] == 50 and shc[0]["evidence"]["peak_cooling"] == 40, "peaks are in the evidence")
check(not [f for f in F if f["rule"] == "simultaneous_heating_cooling" and f["equip"] in ("AHU-2", "AHU-3")],
      "heating only, a 5% cooling valve and a 10 min overlap are not reported")
check(res["checked"]["simultaneous_heating_cooling"] == 3, "three equips have both valve kinds", str(res["checked"]))

print("Command / status mismatch")
csm = found("command_status_mismatch", "AHU1_SF_Cmd")
check(len(csm) == 1 and csm[0]["points"] == ["AHU1_SF_Cmd", "AHU1_SF_Sts"], "supply fan cmd pairs with supply fan status", str(csm))
check(csm and csm[0]["duration_min"] == 60 and csm[0]["evidence"]["cmd_on_status_off_min"] == 60
      and csm[0]["evidence"]["cmd_off_status_on_min"] == 0, "60 min commanded on with status off", str(csm and csm[0]))
check(not found("command_status_mismatch", "AHU1_RF_Cmd"), "return fan that follows within 30 s is not reported")
check(not found("command_status_mismatch", "AHU2_SF_Cmd"), "a cycling fan whose status follows 30 s later is not reported")
check(res["checked"]["command_status_mismatch"] == 3, "three cmd/status pairs were checked", str(res["checked"]))
pairs = fdd._pair_run_points([
    {"id": 1, "object_type": BO, "name": "X_Cmd", "m": {"cmd", "run"}},
    {"id": 2, "object_type": BI, "name": "X_Sts", "m": {"sensor", "run"}},
])
check(len(pairs) == 1, "one cmd and one status with no device tag still pair")
pairs = fdd._pair_run_points([
    {"id": 1, "object_type": BO, "name": "P1_Cmd", "m": {"cmd", "run", "pump"}},
    {"id": 2, "object_type": BI, "name": "F1_Sts", "m": {"sensor", "run", "fan"}},
    {"id": 3, "object_type": BI, "name": "C1_Sts", "m": {"sensor", "run"}},
])
check(pairs == [], "a pump command is not paired with a fan status")

print("Short cycling")
sc = found("short_cycling", "RTU2_Comp_Sts")
check(len(sc) == 1 and sc[0]["severity"] == "medium", "compressor short cycling is found", str(sc))
check(sc and sc[0]["evidence"]["starts"] == 67 and sc[0]["evidence"]["starts_per_hour"] == 8.38,
      "67 starts in 8 h (the one at the window start has no prior off), 8.38 per hour", str(sc and sc[0]["evidence"]))
check(not found("short_cycling", "AHU2_SF_Cmd") and not found("short_cycling", "AHU2_SF_Sts"),
      "a fan starting twice an hour is not reported")
check(res["checked"]["short_cycling"] == 7, "every binary run point was checked", str(res["checked"]))

print("Flatline sensors")
fl = found("flatline_sensor", "AHU1_SAT")
check(len(fl) == 1 and fl[0]["evidence"]["value"] == 13.0 and fl[0]["duration_min"] >= 6 * 60, "stuck SAT is found", str(fl))
check(not found("flatline_sensor", "AHU1_RAT"), "a varying sensor is not reported")
check(not found("flatline_sensor", "AHU1_SAT_SP"), "a constant setpoint is not a sensor")
check(not found("flatline_sensor", "VAV1_ZNT"), "3 h unchanged is under the 6 h threshold")
short = fdd.run(conn, {"flatline_hours": 2}, T0 + m(300), T1)
check(any(f["rule"] == "flatline_sensor" and f["points"] == ["VAV1_ZNT"] for f in short["findings"]),
      "the zone temp is reported with a 2 h threshold over its flat spell")

print("Out of range")
oor = found("out_of_range", "AHU1_OAT")
check(len(oor) == 1 and oor[0]["duration_min"] == 30 and abs(oor[0]["evidence"]["worst"] - 148.89) < 0.01,
      "300 °F (148.9 °C) for 30 min is reported in °C", str(oor))
check(oor and "°F" in oor[0]["message"], "the message also gives the reading in °F", str(oor and oor[0]["message"]))
check(not found("out_of_range", "RTU2_OAT"), "70 °F is converted and in range")
hum = found("out_of_range", "AHU1_RA_RH")
check(len(hum) == 1 and hum[0]["duration_min"] == 20, "humidity at 105% for 20 min is reported", str(hum))
dm = found("out_of_range", "VAV1_Dmpr")
check(len(dm) == 1 and dm[0]["evidence"]["kind"] == "command", "a damper command at 120% is reported", str(dm))
check(not found("out_of_range", "VAV2_Dmpr"), "100.005% is within the tolerance")
check(not found("out_of_range", "BLR1_HWS_T"), "100 °C hot water is in range")

print("Skipped points and notes")
names = {n for f in F for n in f["points"]}
check("Sys_CPU_Temp" not in names and "AHU1_Old_T" not in names, "excluded and removed points are skipped")
check(any("1 point had no data" in n for n in res["notes"]), "one note counts the point with no data", str(res["notes"]))
check("AHU1_MAT" not in names, "the point with no data has no finding")

print("Step series, current and staleness")
ctx = fdd.Context(conn, fdd._settings({}), T0, T1)
ser = ctx.series(cur_pt)
check(ser.at(T0 + m(140)) == 22.4 and ser.at(T0 + m(150)) == 23.0, "current adds a value newer than the stored rows")
check(ser.at(T0 + m(150) + m(61)) is None, "a value is not trusted more than an hour after its last row")
check(ctx.series(hw1).at(T0 + m(60)) == 50 and ctx.series(hw1).at(T0 + m(60) - 1) == 0, "a value holds until the next row")

print("Equip filter and summary")
r2 = fdd.run(conn, settings, T0, T1, equip="ahu-2")
check(r2["findings"] == [] and r2["checked"]["command_status_mismatch"] == 1, "equip filter is case-insensitive", str(r2["checked"]))
r3 = fdd.run(conn, settings, T0, T1, equip="RTU-2")
check([f["rule"] for f in r3["findings"]] == ["short_cycling"], "RTU-2 alone shows only short cycling", str(r3["findings"]))
md = fdd.summarize(res)
check("| Severity | Rule |" in md and "AHU1_SF_Sts" in md, "summary has a findings table")
md2 = fdd.summarize(r2)
check("No faults found" in md2 and "Checked:" in md2, "a clean run says no faults and what was checked", md2)
empty = fdd.run(conn, settings, T1, T0)
check(empty["findings"] == [] and empty["notes"], "an empty window returns a note, not an error")

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)

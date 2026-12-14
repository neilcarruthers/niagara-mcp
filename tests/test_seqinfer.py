"""Checks for sequence inference (seqinfer.py) on a synthetic site whose sequences are known.

Two weeks of 5-minute history for an air handler, a VAV box, a heat pump, a fan coil, a two-boiler
hot water plant and a chilled water plant, each run by a written sequence. The checks confirm the
inferred statements recover that sequence (thresholds, resets, schedules, interlocks, rotation).

    python tests/test_seqinfer.py
"""

from __future__ import annotations

import math
import os
import random
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)
os.chdir(ROOT)

from niagara_mcp import cx, db, seqinfer  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


UTC = timezone.utc
T0 = datetime(2026, 11, 2, tzinfo=UTC).timestamp()   # a Monday
assert datetime.fromtimestamp(T0, UTC).weekday() == 0
DAYS = 14
STEP = 300
N = DAYS * 86400 // STEP
rnd = random.Random(7)

conn = db.connect(Path(tempfile.mkdtemp(prefix="niagara_seq_")) / "t.db")
db.init(conn, None)
cx.init(conn)
_ids = [0]
SERIES: dict[int, list[float]] = {}


def point(name, otype, equip, units="", kind=None, tags=(), commandable=0) -> int:
    _ids[0] += 1
    pid = _ids[0]
    conn.execute("INSERT INTO points(id, object_type, instance, name, units, equip_id, tags, tag_status, present, "
                 "commandable) VALUES (?,?,?,?,?,?,?,?,1,?)",
                 (pid, otype, pid, name, units, equip, db.jd({**{t: True for t in tags}, "point": True}), "auto",
                  commandable))
    conn.execute("INSERT OR IGNORE INTO equips(id, dis, kind) VALUES (?,?,?)", (equip, equip, kind))
    SERIES[pid] = []
    return pid


def hour(i: int) -> tuple[int, float]:
    dt = datetime.fromtimestamp(T0 + i * STEP, UTC)
    return dt.weekday(), dt.hour + dt.minute / 60


def oat_at(i: int) -> float:
    day = i * STEP / 86400
    wd, h = hour(i)
    return -5 + 30 * day / DAYS + 4 * math.sin((h - 9) / 24 * 2 * math.pi)


def lin(x, xa, ya, xb, yb):
    if x <= xa:
        return ya
    if x >= xb:
        return yb
    return ya + (yb - ya) * (x - xa) / (xb - xa)


def occupied(i):
    wd, h = hour(i)
    return wd < 5 and 7 <= h < 18


A, AO, AV, BO, BI, BV = "analog-input", "analog-output", "analog-value", "binary-output", "binary-input", "binary-value"
# ---- points
OAT = point("OAT", A, "Site", "degrees-celsius")
AHU = "AHU-1"
a_occ = point("AHU1 OCC", BV, AHU, kind="ahu")
a_cmd = point("AHU1 SF C", BO, AHU, commandable=1)
a_sts = point("AHU1 SF S", BI, AHU)
a_spd = point("AHU1 SF VFD", AO, AHU, "percent")
a_dsp = point("AHU1 DSP", A, AHU, "pascals")
a_dspsp = point("AHU1 DSP SP", AV, AHU, "pascals")
a_sat = point("AHU1 SAT", A, AHU, "degrees-celsius")
a_satsp = point("AHU1 SAT SP", AV, AHU, "degrees-celsius")
a_oad = point("AHU1 OAD", AO, AHU, "percent")
a_clg = point("AHU1 CLG VLV", AO, AHU, "percent", commandable=1)
a_htg = point("AHU1 HTG VLV", AO, AHU, "percent", commandable=1)
VAV = "VAV-101"
v_occ = point("VAV101 OCC", BV, VAV, kind="vav")
v_zt = point("VAV101 ZN T", A, VAV, "degrees-celsius")
v_hsp = point("VAV101 HTG SP", AV, VAV, "degrees-celsius", commandable=1)
v_csp = point("VAV101 CLG SP", AV, VAV, "degrees-celsius", commandable=1)
v_flow = point("VAV101 FLOW", A, VAV, "liters-per-second")
v_fsp = point("VAV101 FLOW SP", AV, VAV, "liters-per-second")
v_fmin = point("VAV101 FLOW MIN", AV, VAV, "liters-per-second")
v_fmax = point("VAV101 FLOW MAX", AV, VAV, "liters-per-second")
v_rh = point("VAV101 RH VLV", AO, VAV, "percent")
HP = "HP-1"
h_fan = point("HP1 FAN C", BO, HP)
h_comp = point("HP1 COMP", BO, HP)
h_rv = point("HP1 RV", BO, HP)
h_zt = point("HP1 ZN T", A, HP, "degrees-celsius")
h_hsp = point("HP1 HTG SP", AV, HP, "degrees-celsius")
h_csp = point("HP1 CLG SP", AV, HP, "degrees-celsius")
FCU = "FCU-1"
f_fan = point("FCU1 FAN C", BO, FCU, kind="fcu")
f_htg = point("FCU1 HTG VLV", AO, FCU, "percent")
f_clg = point("FCU1 CLG VLV", AO, FCU, "percent")
f_zt = point("FCU1 ZN T", A, FCU, "degrees-celsius")
f_hsp = point("FCU1 HTG SP", AV, FCU, "degrees-celsius")
f_csp = point("FCU1 CLG SP", AV, FCU, "degrees-celsius")
BP = "Boiler Plant"
b1 = point("BLR1 EN", BO, BP)
b2 = point("BLR2 EN", BO, BP)
hws = point("HWS T", A, BP, "degrees-celsius")
hwssp = point("HWS SP", AV, BP, "degrees-celsius")
hwr = point("HWR T", A, BP, "degrees-celsius")
p1 = point("HWP1 C", BO, BP)
p2 = point("HWP2 C", BO, BP)
CP = "Chiller Plant"
c1 = point("CH1 EN", BO, CP, kind="chiller")
chws = point("CHWS T", A, CP, "degrees-celsius")
chwssp = point("CHWS SP", AV, CP, "degrees-celsius")
cp1 = point("CHWP1 C", BO, CP, kind=None)

# ---- simulate the written sequences
plant_on = False
chiller_on = False
prev_cmd = 0
rh_on = False
hp_mode = 0      # -1 cooling, 0 off, 1 heating
f_mode = 0
for i in range(N):
    oat = oat_at(i)
    wd, h = hour(i)
    occ = occupied(i)
    day = int(i * STEP // 86400)
    SERIES[OAT].append(round(oat + rnd.gauss(0, 0.2), 2))
    # AHU-1: fan on occupied; status 5 min behind; DAT SP reset 16 @ OAT<=10 to 13 @ OAT>=21
    SERIES[a_occ].append(1.0 if occ else 0.0)
    SERIES[a_cmd].append(1.0 if occ else 0.0)
    SERIES[a_sts].append(float(prev_cmd))
    prev_cmd = 1 if occ else 0
    run = SERIES[a_sts][-1] > 0.5
    SERIES[a_spd].append(round(40 + 40 * min(1, abs(oat - 15) / 15), 1) if occ else 0.0)
    SERIES[a_dspsp].append(250.0)
    SERIES[a_dsp].append(round(250 + rnd.gauss(0, 6), 1) if run else round(abs(rnd.gauss(0, 2)), 1))
    sp = lin(oat, 10, 16, 21, 13)
    SERIES[a_satsp].append(round(sp, 2))
    SERIES[a_sat].append(round(sp + rnd.gauss(0, 0.3), 2) if run else round(20 + rnd.gauss(0, 0.3), 2))
    SERIES[a_oad].append((60.0 if 8 < oat < 18 else 20.0) if occ else 0.0)
    SERIES[a_clg].append(round(min(100, 30 + (oat - 16) * 6), 1) if occ and run and oat > 16 else 0.0)
    SERIES[a_htg].append(round(min(100, 20 + (5 - oat) * 6), 1) if occ and run and oat < 5 else 0.0)
    # VAV-101
    hsp, csp = (21.0, 24.0) if occ else (16.0, 28.0)
    zt = 22.5 + 2.6 * math.sin(i * STEP / 10800 * 2 * math.pi) + rnd.gauss(0, 0.1)
    if not occ:
        zt -= 3
    if zt < hsp - 0.5:
        rh_on = True
    elif zt > hsp + 0.5:
        rh_on = False
    SERIES[v_occ].append(1.0 if occ else 0.0)
    SERIES[v_zt].append(round(zt, 2))
    SERIES[v_hsp].append(hsp)
    SERIES[v_csp].append(csp)
    fsp = 200.0 if rh_on else (100 + min(400, max(0, (zt - csp) * 300)) if zt > csp else 100.0)
    SERIES[v_fsp].append(round(fsp, 1))
    SERIES[v_flow].append(round(fsp + rnd.gauss(0, 5), 1))
    SERIES[v_fmin].append(100.0)
    SERIES[v_fmax].append(500.0)
    SERIES[v_rh].append(round(min(100, 30 + (hsp - zt) * 40), 1) if rh_on else 0.0)
    # HP-1: heat below HSP-0.5 (off at +0.5), cool above CSP+0.5 (off at -0.5); RV energised in heating
    hz = 22.5 + 3.5 * math.sin(i * STEP / 14400 * 2 * math.pi + 1) + rnd.gauss(0, 0.1)
    if hp_mode == 0:
        hp_mode = 1 if hz < hsp - 0.5 else -1 if hz > csp + 0.5 else 0
    elif hp_mode == 1 and hz > hsp + 0.5 or hp_mode == -1 and hz < csp - 0.5:
        hp_mode = 0
    SERIES[h_zt].append(round(hz, 2))
    SERIES[h_hsp].append(hsp)
    SERIES[h_csp].append(csp)
    SERIES[h_comp].append(1.0 if hp_mode else 0.0)
    SERIES[h_rv].append(1.0 if hp_mode == 1 else 0.0)
    SERIES[h_fan].append(1.0 if occ or hp_mode else 0.0)
    # FCU-1: same idea with valves
    fz = 22.5 + 3.0 * math.sin(i * STEP / 12600 * 2 * math.pi + 2) + rnd.gauss(0, 0.1)
    if f_mode == 0:
        f_mode = 1 if fz < hsp - 1 else -1 if fz > csp + 1 else 0
    elif f_mode == 1 and fz > hsp or f_mode == -1 and fz < csp:
        f_mode = 0
    SERIES[f_zt].append(round(fz, 2))
    SERIES[f_hsp].append(hsp)
    SERIES[f_csp].append(csp)
    SERIES[f_htg].append(60.0 if f_mode == 1 else 0.0)
    SERIES[f_clg].append(60.0 if f_mode == -1 else 0.0)
    SERIES[f_fan].append(1.0 if occ or f_mode else 0.0)
    # Boiler plant: enable below 14 OAT, off above 16; HWS SP 80 @ -5 to 50 @ 15; lead boiler alternates
    # daily; second boiler below 0; lead pump swaps weekly; boilers start 5 min after the pump
    if oat < 14:
        en = True
    elif oat > 16:
        en = False
    else:
        en = plant_on
    was = plant_on
    plant_on = en
    lead_b = b1 if day % 2 == 0 else b2
    lag_b = b2 if lead_b == b1 else b1
    fire = en and was
    SERIES[lead_b].append(1.0 if fire else 0.0)
    SERIES[lag_b].append(1.0 if fire and oat < 0 else 0.0)
    pump = p1 if day < 7 else p2
    SERIES[pump].append(1.0 if en else 0.0)
    SERIES[p2 if pump == p1 else p1].append(0.0)
    hsp_w = lin(oat, -5, 80, 15, 50)
    SERIES[hwssp].append(round(hsp_w, 2))
    SERIES[hws].append(round(hsp_w + rnd.gauss(0, 0.6), 2) if fire else round(35 + rnd.gauss(0, 0.5), 2))
    SERIES[hwr].append(round(SERIES[hws][-1] - (11 if fire else 1) + rnd.gauss(0, 0.4), 2))
    # Chiller plant: enable above 19 OAT, off below 17; CHWS SP fixed 7
    if oat > 19:
        chiller_on = True
    elif oat < 17:
        chiller_on = False
    SERIES[c1].append(1.0 if chiller_on else 0.0)
    SERIES[cp1].append(1.0 if chiller_on else 0.0)
    SERIES[chwssp].append(7.0)
    SERIES[chws].append(round(7 + rnd.gauss(0, 0.2), 2) if chiller_on else round(14 + rnd.gauss(0, 0.3), 2))

rows = []
for pid, vals in SERIES.items():
    last = None
    last_t = None
    for i, v in enumerate(vals):
        t = T0 + i * STEP
        if v != last or t - last_t >= 900:
            rows.append((pid, t, v))
            last, last_t = v, t
conn.executemany("INSERT INTO readings(point_id, ts, value, status_flags) VALUES (?,?,?,'')", rows)
# configuration the controller states: a Loop object and alarm limits
conn.execute("INSERT INTO control_meta(kind, ref, data, ts) VALUES ('loop','1',?,?)", (db.jd({
    "instance": 1, "object_name": "AHU1 SAT Loop", "action": "reverse",
    "controlled_variable_reference": {"type": "analog-input", "instance": a_sat, "property": "present-value"},
    "manipulated_variable_reference": {"type": "analog-output", "instance": a_htg, "property": "present-value"},
    "setpoint_reference": {"type": "analog-value", "instance": a_satsp, "property": "present-value"},
    "proportional_constant": 4.0, "integral_constant": 0.2, "minimum_output": 0.0, "maximum_output": 100.0}), T0))
conn.execute("INSERT INTO control_meta(kind, ref, data, ts) VALUES ('limits',?,?,?)",
             (str(a_sat), db.jd({"high_limit": 30.0, "low_limit": 4.0, "deadband": 1.0, "limit_enable": [True, True],
                                 "time_delay": 300}), T0))
conn.execute("INSERT INTO command_state(point_id, priority_array, relinquish_default, ts) VALUES (?,?,?,?)",
             (a_clg, db.jd([None] * 15 + [{"type": "real", "value": 0.0}]), db.jd(0), T0))
conn.commit()

T1 = T0 + DAYS * 86400
res = seqinfer.infer(conn, {}, T0, T1, tz=UTC)
by_eq = {e["equip"]: e for e in res["equipment"]}


def texts(eq: str) -> list[str]:
    return [s["text"] for s in by_eq.get(eq, {}).get("statements", [])]


def stmt(eq: str, pattern: str) -> dict | None:
    for s in by_eq.get(eq, {}).get("statements", []):
        if re.search(pattern, s["text"], re.I):
            return s
    return None


def near(val, want, tol) -> bool:
    return val is not None and abs(float(val) - want) <= tol


print("grouping")
check(set(by_eq) >= {"AHU-1", "VAV-101", "HP-1", "FCU-1", "Hot water plant", "Chilled water plant"},
      "all six groups found", str(sorted(by_eq)))
check(by_eq.get("AHU-1", {}).get("kind") == "ahu", "AHU-1 is an air handler")
check(by_eq.get("HP-1", {}).get("kind") == "heatPump", "HP-1 is a heat pump (from its reversing valve)")
check(by_eq.get("FCU-1", {}).get("kind") == "fcu", "FCU-1 is a fan coil")

print("air handler")
s = stmt("AHU-1", r"runs on a schedule")
check(bool(s) and "Mon-Fri 07:00-18:00" in s["text"], "fan schedule Mon-Fri 07:00-18:00", s and s["text"])
check(bool(stmt("AHU-1", r"runs when AHU1 OCC is occupied")), "fan follows occupancy")
s = stmt("AHU-1", r"AHU1 SF S proves AHU1 SF C")
check(bool(s) and near(s["evidence"].get("lag_s"), 300, 1), "status proves command 300 s later", s and str(s["evidence"]))
check(bool(stmt("AHU-1", r"static pressure setpoint is fixed at 250")), "static pressure setpoint fixed at 250 Pa")
check(bool(stmt("AHU-1", r"holds duct static pressure")), "fan speed holds static pressure")
s = stmt("AHU-1", r"discharge air setpoint is reset from outside air")
ev = s["evidence"] if s else {}
check(bool(s) and near(ev.get("y_a"), 16, 0.3) and near(ev.get("y_b"), 13, 0.3) and near(ev.get("x_a"), 10, 1.5)
      and near(ev.get("x_b"), 21, 1.5), "DAT reset 16 @ 10 to 13 @ 21", str(ev))
s = stmt("AHU-1", r"minimum of about")
check(bool(s) and "20" in s["text"], "outside air damper minimum 20 %", s and s["text"])
s = stmt("AHU-1", r"economizer opens beyond minimum only when outside air is below")
check(bool(s) and near(s["evidence"]["threshold"], 18, 1.0), "economizer high limit about 18", s and str(s["evidence"]))
check(bool(stmt("AHU-1", r"Cooling \(AHU1 CLG VLV\) only runs with the supply fan")), "cooling interlocked to the fan")
s = stmt("AHU-1", r"Cooling runs only with outside air above")
check(bool(s) and near(s["evidence"]["threshold"], 16, 1.0), "cooling above about 16 OAT", s and str(s["evidence"]))
s = stmt("AHU-1", r"Heating runs only with outside air below")
check(bool(s) and near(s["evidence"]["threshold"], 5, 1.0), "heating below about 5 OAT", s and str(s["evidence"]))
check(bool(stmt("AHU-1", r"never run together")), "no simultaneous heating and cooling")
s = stmt("AHU-1", r"PID loop 'AHU1 SAT Loop'")
check(bool(s) and s["status"] == "confirmed" and "AHU1 HTG VLV" in s["text"] and "AHU1 SAT SP" in s["text"],
      "Loop object stated as confirmed", s and s["text"])
s = stmt("AHU-1", r"AHU1 SAT alarms at")
check(bool(s) and s["status"] == "confirmed" and "30" in s["text"] and "4" in s["text"], "alarm limits confirmed",
      s and s["text"])
check(bool(stmt("AHU-1", r"AHU1 CLG VLV is currently commanded by the station's own logic")), "priority 16 reported")

print("VAV box")
s = stmt("VAV-101", r"Occupied hours")
check(bool(s) and "Mon-Fri 07:00-18:00" in s["text"], "occupied hours", s and s["text"])
check(bool(stmt("VAV-101", r"configured minimum 100")), "min/max airflow confirmed")
check(bool(stmt("VAV-101", r"holds VAV101 FLOW at VAV101 FLOW SP")), "airflow tracks setpoint")
s = stmt("VAV-101", r"Reheat .* comes on when the zone falls about")
check(bool(s) and near(s["evidence"]["threshold"], -0.5, 0.4), "reheat about 0.5 below heating setpoint",
      s and str(s["evidence"]))
check(bool(stmt("VAV-101", r"During reheat the airflow setpoint is about 200")), "heating minimum airflow 200")
check(bool(stmt("VAV-101", r"Cooling airflow rises above minimum")), "cooling airflow rises above setpoint")

print("heat pump and fan coil")
s = stmt("HP-1", r"Heating starts when the zone is about")
check(bool(s) and near(s["evidence"]["start_at"], -0.5, 0.4), "heat pump heats about 0.5 below", s and str(s["evidence"]))
s = stmt("HP-1", r"Cooling starts when the zone is about")
check(bool(s) and near(s["evidence"]["start_at"], 0.5, 0.4), "heat pump cools about 0.5 above", s and str(s["evidence"]))
check(bool(stmt("HP-1", r"reversing valve")), "reversing valve described")
check(bool(stmt("HP-1", r"Heating only runs with the fan on")), "heat pump heating interlocked to fan")
s = stmt("FCU-1", r"Heating starts when")
check(bool(s) and near(s["evidence"]["start_at"], -1, 0.4), "fan coil heats about 1 below", s and str(s["evidence"]))
check(bool(stmt("FCU-1", r"Cooling starts when")), "fan coil cooling found")

print("hot water plant")
s = stmt("Hot water plant", r"plant is enabled when outside air is below")
check(bool(s) and near(s["evidence"]["threshold"], 15, 1.5) and near(s["evidence"]["on_at"], 14, 0.8)
      and near(s["evidence"]["off_at"], 16, 0.8), "enable below 14, off above 16", s and str(s["evidence"]))
s = stmt("Hot water plant", r"supply water setpoint is reset from outside air")
ev = s["evidence"] if s else {}
check(bool(s) and near(ev.get("y_a"), 80, 1.5) and near(ev.get("y_b"), 50, 1.5), "HWS reset 80 to 50", str(ev))
check(bool(stmt("Hot water plant", r"Lead boiler rotates")), "lead boiler rotates")
s = stmt("Hot water plant", r"second boiler stages on")
check(bool(s) and near(s["evidence"]["threshold"], 0, 1.5), "second boiler below about 0", s and str(s["evidence"]))
check(bool(stmt("Hot water plant", r"only run with a pump running")), "boilers interlocked to the pump")
check(bool(stmt("Hot water plant", r"one at a time")), "pumps lead/standby")
check(bool(stmt("Hot water plant", r"delta-T")), "loop delta-T reported")

print("chilled water plant")
s = stmt("Chilled water plant", r"enabled when outside air is above")
check(bool(s) and near(s["evidence"]["threshold"], 18, 1.5), "chiller enable above about 18", s and str(s["evidence"]))
check(bool(stmt("Chilled water plant", r"setpoint is fixed at 7")), "CHWS setpoint fixed at 7")

print("outputs")
md = seqinfer.to_markdown(res, "Test site", UTC)
check("## AHU-1 (Air handler)" in md and "**[Confirmed]**" in md and "**[Observed," in md, "markdown draft")
plan = seqinfer.to_test_plan(res, "AHU-1")
ok = False
try:
    cx.validate_plan(conn, {"writes": {"allowlist": [], "priority": 8}}, plan)
    ok = len(plan["steps"]) >= 5 and all(st["mode"] == "passive" for st in plan["steps"])
except Exception as exc:  # noqa: BLE001
    print("   ", exc)
check(ok, "AHU test plan validates (passive only)", plan and str(len(plan["steps"])))
for eq in ("VAV-101", "Hot water plant"):
    p = seqinfer.to_test_plan(res, eq)
    try:
        cx.validate_plan(conn, {"writes": {"allowlist": [], "priority": 8}}, p)
        check(True, f"{eq} test plan validates")
    except Exception as exc:  # noqa: BLE001
        check(False, f"{eq} test plan validates", str(exc))
if plan:
    sid = cx.save_plan(conn, {"writes": {"allowlist": [], "priority": 8}}, plan)
    results = [cx.evaluate_passive(conn, st, T0, T1) for st in cx.get_plan(conn, sid)["steps"]]
    statuses = [r.get("status") for r in results]
    check(all(s_ == "pass" for s_ in statuses), "AHU plan passes against the same history", str(statuses))
conn.execute("INSERT INTO current(point_id, value, ts) VALUES (?,?,?)", (v_zt, 22.0, T1))
act = seqinfer.active_suggestions(res, conn, "VAV-101")
check(any("VAV101 HTG SP" in a["title"] for a in act) and all(a["setup"] for a in act), "active check suggested")
check(not seqinfer.active_suggestions(res, conn, "AHU-1"), "no active suggestions for air handlers yet")
summary = seqinfer.summarize(res)
check(all(x["observed"] >= 2 for x in summary), "every group has observed statements",
      str([(x["equip"], x["observed"]) for x in summary]))

print("missing data")
res2 = seqinfer.infer(conn, {}, T1 + 86400, T1 + 2 * 86400, tz=UTC)
eq2 = {e["equip"]: e for e in res2["equipment"]}
check(bool(eq2) and all(e["counts"]["observed"] == 0 for e in eq2.values()), "no history -> nothing observed")
check(any(e["no_data_points"] for e in eq2.values()), "points without history listed")

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("all seqinfer checks passed")

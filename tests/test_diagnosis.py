"""Offline checks of the unit fault rules, alarm grouping, station health and the comfort report, against the virtual
JACE's building: every bench fault must be found, and a healthy building must stay quiet in any weather.

    python tests/test_diagnosis.py
"""

from __future__ import annotations

import sys

import bench_db as bench

from niagara_mcp import comfort, fdd, health, report, rootcause

FAILS: list[str] = []
DAY = 86400


def check(ok, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail[:900]}]" if detail and not ok else ""), flush=True)
    if not ok:
        FAILS.append(name)


def look(**k):
    conn, cfg, _st = bench.build(days=1.5, **k)
    r = fdd.run(conn, dict(cfg["fdd"]), bench.END - 1.5 * DAY, bench.END)
    return conn, cfg, r, rootcause.group(conn, rootcause.active_rows(conn), bench.END)


def rules(r) -> set:
    return {(f["rule"], f["equip"]) for f in r["findings"]}


print("A healthy building")
for offset in (-12, 0, 12, 22, 33):
    conn, cfg, r, groups = look(offset=offset)
    check(not r["findings"] and not groups and all(r["checked"][x] for x in fdd.UNIT_RULES),
          f"no findings and no alarms with the weather shifted {offset:+d} °C", str(r["findings"]) + str(groups))
check(health.assess(conn, cfg, bench.END) == [], "no station warnings")
c = comfort.report(conn, cfg, bench.END - 1.5 * DAY, bench.END, bench.TZ)
vavs = [z for z in c["zones"] if z["equip"].startswith("VAV")]
ahu = next(x for x in c["runtime"] if x["point"] == "AHU1_SF_Sts")
check(len(vavs) == 6 and all(z["in_band_pct"] > 80 for z in vavs), "comfort: six VAV zones, mostly in band in summer", str(c["zones"]))
check(16 < ahu["run_hours"] < 18 and ahu["starts"] == 2 and ahu["after_hours"] < 0.5, "runtime: the AHU ran its two occupied days", str(ahu))
check(not any(x["point"] == "RTU2_Comp1_Cmd" for x in c["runtime"]), "a command is left out when its status is there")

print("Faults")
for fault, want in (("AHU1:hw_valve_leak", ("leaking_valve", "AHU-1")), ("AHU1:oat_bad", ("mixed_air_mismatch", "AHU-1")),
                    ("VAV1_03:damper_stuck", ("airflow_off_setpoint", "VAV-1-03")), ("AHU1:fan_fail", ("command_status_mismatch", "AHU-1"))):
    _, _, r, groups = look(faults=[fault])
    check(rules(r) == {want}, f"{fault}: found, and nothing else is", str(r["findings"]))
check(groups[0]["equip"] == "AHU-1" and groups[0]["alarms"] == 6, "a failed AHU fan explains the six cold zones", str(groups))
_, _, r, groups = look(faults=["AHU1:sat_frozen"])
check(rules(r) == {("flatline_sensor", "AHU-1")} and any("left out" in n for n in r["notes"]),
      "a stuck supply air sensor is reported once, not as seven leaking valves", str(r))
conn, cfg, r, groups = look(faults=["HWP1:pump_fail"])
check({("command_status_mismatch", "HWP-1"), ("off_setpoint", "AHU-1"), ("off_setpoint", "Hot water plant")} <= rules(r),
      "a failed pump: mismatch, cold water and a coil that cannot keep up", str(r["findings"]))
check(len(groups) == 1 and groups[0]["equip"] == "HWP-1" and groups[0]["alarms"] >= 6, "and one likely cause for all its alarms", str(groups))
md = report.build(conn, cfg, 1.5, bench.END)
check("Likely causes" in md and "## Comfort and runtime" in md and "Section skipped" not in md, "the building report has both", md)
_, _, r, groups = look(faults=["AHU1:freeze_trip"])
check(len(groups) == 1 and "AHU1_Freeze_Alm" in groups[0]["cause"], "a freezestat trip leads its group", str(groups))
_, _, r, groups = look(faults=["VAV1_05:sensor_open"])
check(len(groups) == 1 and groups[0]["kind"] == "unexplained" and groups[0]["alarms"] == 1, "one open sensor is one problem, not two alarms", str(groups))
conn, cfg, r, groups = look(faults=["JACE:cpu_high"])
for ago in range(0, 1800, 300):
    conn.execute("INSERT INTO readings(point_id, ts, value) SELECT point_id, ?, value FROM current WHERE value IS NOT NULL", (bench.END - ago - 1,))
w = {x["what"]: x["level"] for x in health.assess(conn, cfg, bench.END)}
check(w.get("heap") == "critical" and "cpu" in w and "memory" in w, "CPU, heap and memory warnings", str(w))

conn.execute("DELETE FROM readings")
w = {x["what"] for x in health.assess(conn, cfg, bench.END)}
check(not w & {"cpu", "heap"}, "one high sample just after the poller starts is not a CPU or heap warning", str(w))

print("Lost controllers")
for lost, kind, what in ((["VAV1_04"], "controller_lost", "a controller"), ([f"VAV1_0{i}" for i in range(2, 7)] + ["FCU1"], "network_lost", "a trunk")):
    conn, cfg, _st = bench.build(days=0.3, lost=[*lost, "RTU2"] if kind == "network_lost" else lost)
    # trouble that was there for a month: a sensor on the VAV, or a whole other controller
    conn.execute("UPDATE alarms SET start_ts=start_ts-30*86400 WHERE point_id IN (SELECT id FROM points WHERE name=? OR name LIKE ?)",
                 ("VAV1_04_ZNT" if kind == "controller_lost" else "", "RTU2%"))
    groups = rootcause.group(conn, rootcause.active_rows(conn), bench.END)
    check(groups[0]["kind"] == kind and groups[0]["start_ts"] > bench.END - 3600, f"{what} lost today is seen beside a fault from last month", str(groups))
_, _, r, groups = look(lost=["VAV1_04"])
check(len(groups) == 1 and groups[0]["kind"] == "controller_lost" and groups[0]["alarms"] == 9, "one lost VAV is one group of nine points", str(groups))
_, _, r, groups = look(lost=[f"VAV1_0{i}" for i in range(1, 7)] + ["FCU1"])
check(len(groups) == 1 and groups[0]["kind"] == "network_lost", "a whole trunk is one group", str(groups))

print("Thresholds and units")
conn, cfg, _, _ = look(faults=["AHU1:hw_valve_leak"])
r = fdd.run(conn, {**dict(cfg["fdd"]), "leak_dt_c": 30.0}, bench.END - DAY, bench.END)
check(not r["findings"], "the leak limit is configurable")
conn.execute("UPDATE points SET units='degrees-fahrenheit' WHERE units='degrees-celsius'")
conn.execute("UPDATE station_history SET value=value*1.8+32 WHERE log_id IN (SELECT id FROM points WHERE units='degrees-fahrenheit')")
conn.execute("UPDATE current SET value=value*1.8+32 WHERE point_id IN (SELECT id FROM points WHERE units='degrees-fahrenheit')")
r = fdd.run(conn, dict(cfg["fdd"]), bench.END - DAY, bench.END)
check(rules(r) == {("leaking_valve", "AHU-1")}, "a °F site gives the same result", str(r["findings"]))

print("\nALL PASSED" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)

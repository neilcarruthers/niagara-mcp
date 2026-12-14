"""End-to-end checks for the multi-station features, against two simulated controllers.

    jace  sim_jace.py --extras   a JACE with planted faults, alarms, schedules and a proving fan
    vav   sim_jace.py --generic  a plain BACnet VAV controller

Each gets its own poller and database (config.multi.yaml). A real MCP client drives
server.py over stdio and walks: stations, alarms, schedules (read, confirmed edit,
refusals, change-under-the-preview), per-station overrides and audit, fault detection,
commissioning, the 223P export and the building report.

    python tests/e2e_features.py
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
CONFIGS = ROOT / "niagara_mcp" / "configs"
os.chdir(ROOT)
os.environ["NIAGARA_MCP_CONFIG"] = str(CONFIGS / "config.multi.yaml")
if os.name != "nt":
    os.environ["TZ"] = "America/Edmonton"

from niagara_mcp import db  # noqa: E402
from niagara_mcp.config import load_stations  # noqa: E402

PY = sys.executable
RESULTS: list[tuple[bool, str, str]] = []
T0 = time.time()


def check(ok: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def start(script: str, tag: str, *args: str) -> subprocess.Popen:
    log = open(ROOT / "logs" / f"e2e_features_{tag}.log", "w")
    return subprocess.Popen([PY, script, *args], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=os.environ.copy())


def stop(proc: subprocess.Popen | None) -> None:
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


async def call(client, tool: str, **args):
    r = await client.call_tool(tool, args)
    text = r.content[0].text if r.content else ""
    if r.is_error:
        return False, text
    data = getattr(r, "structured_content", None)
    if data is None:
        data = json.loads(text)
    if isinstance(data, dict) and set(data) == {"result"}:
        data = data["result"]
    return True, data


def wait_for(predicate, timeout: float, step: float = 0.5) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(step)
    return False


async def sleep_until(seconds_after_start: float) -> None:
    left = T0 + seconds_after_start - time.time()
    if left > 0:
        await asyncio.sleep(left)


async def bacnet_edit_monday(cfg) -> None:
    """Change Occ_Sched_AHU1 behind the MCP server's back, as someone in Workbench would."""
    from niagara_mcp.bacnet_client import BacnetClient

    async with BacnetClient(cfg, local_port=47870) as c:
        await c.identify()
        weekly = await c.read_weekly(1)
        weekly[0] = [{"time": "05:00", "type": "enumerated", "value": 1}, {"time": "19:00", "type": "enumerated", "value": 0}]
        await c.write_weekly(1, weekly)


async def main() -> int:
    from mcp import Client, StdioServerParameters

    stations = load_stations()
    (ROOT / "logs").mkdir(exist_ok=True)
    for cfg in stations.values():
        for suffix in ("", "-wal", "-shm"):
            Path(str(cfg.db_path) + suffix).unlink(missing_ok=True)
        cfg.audit_log_path.unlink(missing_ok=True)
    jace, vav = stations["jace"], stations["vav"]

    procs = [
        start("sim_jace.py", "sim_jace", "--quiet", "--extras", "--port", "47852", "--instance", "1101"),
        start("sim_jace.py", "sim_vav", "--quiet", "--generic", "--port", "47853", "--instance", "2001"),
    ]
    time.sleep(3)
    procs += [start("poller.py", "poller_jace", "--station", "jace"), start("poller.py", "poller_vav", "--station", "vav")]
    cj, cv = db.connect(jace.db_path), db.connect(vav.db_path)
    db.init(cj, jace)
    db.init(cv, vav)
    try:
        print("Stations and pollers")
        check(wait_for(lambda: cj.execute("SELECT COUNT(*) AS n FROM current").fetchone()["n"] >= 56, 60),
              "jace poller discovered and polled 56 points")
        check(wait_for(lambda: cv.execute("SELECT COUNT(*) AS n FROM current").fetchone()["n"] >= 4, 60),
              "vav poller discovered and polled 4 points, into its own database")
        check(wait_for(lambda: cj.execute("SELECT COUNT(*) AS n FROM schedules").fetchone()["n"] == 3, 30),
              "jace poller read 3 BACnet schedules")
        check(wait_for(lambda: cj.execute("SELECT COUNT(*) AS n FROM points WHERE tag_status='untagged'").fetchone()["n"] == 0, 60),
              "tagger ran on the jace points")

        params = StdioServerParameters(command=PY, args=["server.py"], env=os.environ.copy(), cwd=str(ROOT))
        async with Client(params) as c:
            tools = await c.list_tools()
            tl = tools.tools if hasattr(tools, "tools") else tools
            names = {t.name for t in tl}
            check({"list_stations", "list_alarms", "list_schedules", "get_schedule", "propose_schedule_change",
                   "confirm_schedule_change", "building_report"} <= names, f"new tools listed ({len(names)} total)")
            lp = next(t for t in tl if t.name == "list_points")
            check("station" in json.dumps(lp.input_schema), "every tool takes an optional station argument")

            ok, d = await call(c, "list_stations")
            st = {s["station"]: s for s in d["stations"]} if ok else {}
            check(ok and set(st) == {"jace", "vav"} and st["jace"]["kind"] == "niagara" and st["vav"]["kind"] == "bacnet"
                  and st["jace"]["default"] and st["vav"]["poller_running"], "list_stations shows both stations", str(d)[:400])
            ok, d = await call(c, "read_point", point="VAV3_ZNT", station="vav")
            check(ok and d["station"] == "vav" and d["site"] == "Simulated VAV controller",
                  "answers name the station and site they came from", str(d)[:200])
            ok, d = await call(c, "list_points", station="vav")
            check(ok and d["count"] == 4 and {p["name"] for p in d["points"]} >= {"VAV3_ZNT", "VAV3_ZNT_SP"},
                  "list_points station=vav reads the VAV controller's database", str(d)[:200])
            ok, d = await call(c, "list_points")
            check(ok and d["count"] == 56, "without a station the default (jace) is used", str(d)[:100])
            ok, d = await call(c, "get_station_health", station="vav")
            check(ok and d["kind"] == "bacnet" and "cpu_pct" not in d and d["poller"]["running"],
                  "plain BACnet controller: health reports communications only", str(d)[:300])
            ok, d = await call(c, "get_station_health", station="jace")
            check(ok and "cpu_pct" in d, "JACE station still reports CPU and heap", str(d)[:200])
            nv = (d.get("device") or {}).get("niagara") or {} if ok else {}
            check(nv.get("version") == "4.14.0.162" and nv.get("major") == 4 and "4.15" in nv.get("note", ""),
                  "station health reports the Niagara version and what it means", str(d.get("device"))[:300])
            ok, d = await call(c, "get_station_health", station="vav")
            check(ok and d["device"]["vendor"] == "Simulated Controls" and "niagara" not in d["device"],
                  "a plain BACnet controller reports its vendor and software, with no Niagara version", str(d)[:300])
            ok, d = await call(c, "list_stations")
            check(ok and {s["station"]: s["software"] for s in d["stations"]} == {"jace": "4.14.0.162", "vav": "2.3.1"},
                  "list_stations shows each station's software version", str(d)[:300])
            ok, d = await call(c, "list_points", station="nowhere")
            check(not ok and "No station named" in d and "jace" in d, "unknown station gives a clean error", d)

            print("Alarms")
            ok, d = await call(c, "list_alarms")
            act = {(a["point"], a["kind"]) for a in d["alarms"]} if ok else set()
            check(ok and ("RTU2_Filter_DP", "in-alarm") in act and ("RTU2_OAT", "fault") in act,
                  "active alarms include the filter DP high limit and the faulted outside air sensor", str(d)[:400])
            fdp = next((a for a in d["alarms"] if a["point"] == "RTU2_Filter_DP"), {}) if ok else {}
            check(fdp.get("event_state") == "high-limit" and fdp.get("equip") == "RTU-2",
                  "alarm carries its event state and equipment", str(fdp))
            ok, d = await call(c, "list_alarms", station="vav")
            check(ok and d["count"] == 0, "the VAV station has no alarms of the JACE's", str(d)[:200])
            await sleep_until(45)
            ok, d = await call(c, "list_alarms", active_only=False, since="-1h", point="RTU2_ZNT")
            znt = d["alarms"] if ok else []
            check(ok and len(znt) >= 1 and not znt[0]["active"] and znt[0]["cleared"] and znt[0]["duration"],
                  "a cleared alarm shows when it started, cleared and how long it lasted", str(d)[:400])

            print("Schedules")
            ok, d = await call(c, "list_schedules")
            sc = {s["schedule"]: s for s in d["schedules"]} if ok else {}
            check(ok and set(sc) == {"Occ_Sched_AHU1", "Occ_Sched_Lobby", "ZN_SP_Sched"}
                  and sc["Occ_Sched_AHU1"]["editable"] and not sc["Occ_Sched_Lobby"]["editable"],
                  "list_schedules shows the three schedules and which may be edited", str(d)[:400])
            ok, d = await call(c, "get_schedule", schedule="Occ_Sched_AHU1")
            check(ok and "07:00" in d["weekly"]["Monday"] and "18:00" in d["weekly"]["Monday"]
                  and d["weekly"]["Saturday"].startswith("no changes"), "get_schedule shows the weekly program", str(d)[:400])
            ok, d = await call(c, "propose_schedule_change", schedule="Occ_Sched_AHU1", day="Monday",
                               periods=[{"time": "06:00", "value": "on"}], reason="e2e")
            check(not ok and "Say which one with the station argument" in d,
                  "a write tool without a station is refused when there are several", d)
            ok, d = await call(c, "propose_schedule_change", station="jace", schedule="Occ_Sched_Lobby", day="Monday",
                               periods=[{"time": "06:00", "value": "on"}], reason="e2e")
            check(not ok and "writes.schedules" in d, "a schedule not in writes.schedules is refused", d)
            ok, d = await call(c, "propose_schedule_change", station="jace", schedule="ZN_SP_Sched", day="Tuesday",
                               periods=[{"time": "07:30", "value": 25}], reason="e2e")
            check(not ok and "not one of the values allowed" in d, "a value outside the schedule's allowed list is refused", d)
            ok, d = await call(c, "propose_schedule_change", station="jace", schedule="Occ_Sched_AHU1", day="mon",
                               periods=[{"time": "6:30", "value": "occupied"}, {"time": "5:00 pm", "value": "off"}],
                               reason="e2e earlier start")
            check(ok and d["preview"]["before"].startswith("07:00") and d["preview"]["after"] == "06:30 -> 1, 17:00 -> 0"
                  and d["token"], "propose_schedule_change previews the day before and after", str(d)[:400])
            token = d["token"] if ok else ""
            ok, live = await call(c, "get_schedule", schedule="Occ_Sched_AHU1", live=True)
            check(ok and "07:00" in live["weekly"]["Monday"], "nothing is written before confirming", str(live)[:200])
            ok, d = await call(c, "confirm_schedule_change", station="jace", token=token)
            check(ok and d["status"].startswith("WRITTEN") and d["after"] == "06:30 -> 1, 17:00 -> 0",
                  "confirm_schedule_change writes and reads back", str(d)[:400])
            ok, live = await call(c, "get_schedule", schedule="Occ_Sched_AHU1", live=True)
            check(ok and "06:30" in live["weekly"]["Monday"] and "07:00" in live["weekly"]["Tuesday"],
                  "only Monday changed on the station", str(live)[:300])
            ok, d = await call(c, "confirm_schedule_change", station="jace", token=token)
            check(not ok and "already used" in d, "a schedule token works once", d)
            ok, d = await call(c, "propose_schedule_change", station="jace", schedule="Occ_Sched_AHU1", day="Monday",
                               periods=[{"time": "07:00", "value": "on"}, {"time": "18:00", "value": "off"}], reason="e2e revert")
            token2 = d["token"] if ok else ""
            await bacnet_edit_monday(jace)
            ok, d = await call(c, "confirm_schedule_change", station="jace", token=token2)
            check(not ok and "changed on the station after the preview" in d,
                  "a schedule edited on the station after the preview is not overwritten", d)
            ok, live = await call(c, "get_schedule", schedule="Occ_Sched_AHU1", live=True)
            check(ok and "05:00" in live["weekly"]["Monday"], "the station's own edit is left in place", str(live)[:200])
            ok, d = await call(c, "get_audit_log", limit=20)
            ev = [(e["event"], e["result"]) for e in d["entries"]] if ok else []
            check(ok and ("schedule_change", "ok") in ev and ("schedule_refused", "not in writes.schedules") in ev,
                  "schedule changes and refusals are in the audit log", str(ev)[:400])

            print("Schedule exceptions")
            ok, d = await call(c, "get_schedule", schedule="Occ_Sched_AHU1")
            ex = d.get("exceptions") if ok else None
            check(ok and ex and ex[0]["when"] == "every year on 12-25" and ex[0]["priority"] == 10,
                  "get_schedule lists the holiday exceptions", str(d)[:400])
            ok, d = await call(c, "propose_schedule_exception", station="jace", schedule="Occ_Sched_AHU1", action="add",
                               date="2026-12-24", end_date="2027-01-02", periods=[{"time": "00:00", "value": "off"}],
                               priority=12, reason="e2e holiday closure")
            check(ok and d["preview"]["exception"] == "2026-12-24 to 2027-01-02 (priority 12): 00:00 -> 0" and d["token"],
                  "propose_schedule_exception previews a holiday closure", str(d)[:400])
            ok, d = await call(c, "confirm_schedule_exception", station="jace", token=d.get("token", ""))
            check(ok and len(d["exceptions_now"]) == 2 and d["exceptions_now"][1].startswith("2026-12-24 to 2027-01-02"),
                  "confirm_schedule_exception adds it and reads it back", str(d)[:400])
            ok, d = await call(c, "get_schedule", schedule="Occ_Sched_AHU1", live=True)
            check(ok and len(d["exceptions"]) == 2 and d["exceptions"][0]["when"] == "every year on 12-25",
                  "the existing Christmas exception is untouched", str(d.get("exceptions"))[:300])
            ok, d = await call(c, "propose_schedule_exception", station="jace", schedule="Occ_Sched_AHU1", action="remove",
                               index=1, reason="e2e reopen")
            token = d.get("token", "") if ok else ""
            ok2, d2 = await call(c, "propose_schedule_exception", station="jace", schedule="Occ_Sched_Lobby",
                                 action="add", date="2026-12-25", periods=[{"time": "00:00", "value": "off"}], reason="e2e")
            check(not ok2 and "writes.schedules" in d2, "exceptions on a schedule outside the allowlist are refused", d2)
            ok, d = await call(c, "confirm_schedule_exception", station="jace", token=token)
            check(ok and len(d["exceptions_now"]) == 1, "removing an exception by its number", str(d)[:300])
            ok, d = await call(c, "propose_schedule_exception", station="jace", schedule="Occ_Sched_AHU1", action="add",
                               date="*-12-25", periods=[{"time": "00:00", "value": "off"}], priority=10, reason="dup")
            check(not ok and "already on the schedule" in d, "a duplicate exception is refused", d)

            print("Per-station overrides")
            ok, d = await call(c, "propose_override", point="VAV3_ZNT_SP", value=23, reason="e2e vav", station="vav")
            check(ok and d["preview"]["current_value"] == 22.0, "propose_override on the VAV station", str(d)[:300])
            ok, d2 = await call(c, "confirm_override", token=d.get("token", "") if ok else "", station="jace")
            check(not ok, "a token from one station is not accepted by another", str(d2)[:200])
            ok, d = await call(c, "propose_override", point="VAV3_ZNT_SP", value=23, reason="e2e vav", station="vav")
            ok, d = await call(c, "confirm_override", token=d["token"], station="vav")
            check(ok and d["present_value_now"] == 23.0, "confirm_override writes to the VAV controller", str(d)[:300])
            ok, d = await call(c, "release_override", point="VAV3_ZNT_SP", reason="e2e vav done", station="vav")
            check(ok and d["present_value_now"] == 22.0, "release on the VAV controller", str(d)[:300])
            ok, d = await call(c, "get_audit_log", limit=50)
            check(ok and not any(e.get("object") == "VAV3_ZNT_SP" for e in d["entries"]),
                  "the JACE's audit log does not hold the VAV station's writes")
            check(vav.audit_log_path.exists() and "VAV3_ZNT_SP" in vav.audit_log_path.read_text(),
                  "the VAV station has its own audit log file")

            print("Building report")
            ok, d = await call(c, "building_report", days=1)
            md = d.get("markdown", "") if ok else ""
            check(ok and "## Alarms" in md and "RTU2_Filter_DP" in md and "## Overrides and schedule changes" in md
                  and "schedule_change" in md and "## Tagging" in md and Path(d["saved_to"]).exists(),
                  "building_report covers alarms, changes and tagging and is saved", str(d)[:300])
            ok, d = await call(c, "building_report", days=1, station="vav", save=False)
            check(ok and "BACnet controller" in d["markdown"] and d["saved_to"] is None,
                  "report for the plain BACnet station", str(d)[:300])

            for extra in EXTRA_CHECKS:
                await extra(c, cj)
    finally:
        for p in reversed(procs):
            stop(p)
        cj.close()
        cv.close()

    passed = sum(1 for ok, *_ in RESULTS if ok)
    print(f"\n{passed} of {len(RESULTS)} checks passed")
    return 0 if passed == len(RESULTS) else 1


async def check_faults(c, cj) -> None:
    print("Fault detection")
    await sleep_until(80)  # let the stuck sensor stay stuck for over a minute of polls and heartbeats
    ok, d = await call(c, "run_fault_checks", since="-5m")
    rules = {(f["rule"], tuple(f["points"])) for f in d["findings"]} if ok else set()
    rule_names = {r for r, _ in rules}
    check(ok and (("simultaneous_heating_cooling", ("RTU2_HW_Vlv", "RTU2_CHW_Vlv")) in rules
                  or ("simultaneous_heating_cooling", ("RTU2_CHW_Vlv", "RTU2_HW_Vlv")) in rules),
          "heating and cooling valves open together on RTU-2", str(sorted(rules))[:500])
    check(any(r == "command_status_mismatch" and "RTU2_SF_Sts" in p for r, p in rules),
          "RTU-2 supply fan commanded on but never proving", str(sorted(rules))[:300])
    check(any(r == "short_cycling" and "RTU2_Comp_Sts" in p for r, p in rules), "compressor short cycling")
    check(any(r == "flatline_sensor" and "RTU2_SAT" in p for r, p in rules), "stuck supply air sensor")
    check(any(r == "out_of_range" and "RTU2_OAT" in p for r, p in rules), "250 °C outside air reading")
    check(not any("AHU1_SF" in " ".join(p) or "EF1" in " ".join(p) for r, p in rules if r == "command_status_mismatch"),
          "fans whose status follows the command are not flagged", str(sorted(rules))[:400])
    check(ok and all(f["from"] and f["message"] for f in d["findings"]) and {"short_cycling", "out_of_range"} <= rule_names,
          "findings carry times and a plain message")
    ok, d = await call(c, "run_fault_checks", since="-5m", equip="EF-1")
    check(ok and d["count"] == 0, "filtering to healthy equipment finds nothing", str(d)[:300])


CX_PLAN = {
    "title": "RTU-2 and EF-1 functional test",
    "equip": "RTU-2",
    "source": "Sequence of operations, section 2.3 (test copy)",
    "steps": [
        {"id": "S1", "title": "Supply air temperature control", "mode": "passive",
         "soo_ref": "The supply air temperature shall be maintained at setpoint.",
         "expect": [{"point": "RTU2_SAT", "op": "approx", "ref_point": "RTU2_SAT_SP", "tolerance": 1}]},
        {"id": "S2", "title": "Supply fan proves", "mode": "passive",
         "soo_ref": "Fan status shall prove within 30 seconds of the start command.",
         "expect": [{"point": "RTU2_SF_Sts", "op": "follows", "ref_point": "RTU2_SF_Cmd"}]},
        {"id": "S3", "title": "AHU-1 supply air temperature while running", "mode": "passive",
         "soo_ref": "When the supply fan is proven, maintain supply air temperature at setpoint.",
         "expect": [{"point": "AHU1_SAT", "op": "approx", "ref_point": "AHU1_SAT_SP", "tolerance": 1.5,
                     "when": {"point": "AHU1_SF_Sts", "op": "==", "value": "on"}}]},
        {"id": "S4", "title": "Exhaust fan start/stop", "mode": "active",
         "soo_ref": "On a start command the exhaust fan shall start and prove.",
         "setup": [{"point": "EF1_Cmd", "value": "on"}], "settle_s": 1,
         "expect": [{"point": "EF1_Sts", "op": "==", "value": "on", "within_s": 15}]},
        {"id": "S5", "title": "Supply air reset response", "mode": "active",
         "soo_ref": "Lowering the supply air setpoint shall drive supply air temperature down.",
         "setup": [{"point": "RTU2_SAT_SP", "value": 12}], "settle_s": 1,
         "expect": [{"point": "RTU2_SAT", "op": "approx", "ref_point": "RTU2_SAT_SP", "tolerance": 1, "within_s": 6}]},
    ],
}


async def check_cx(c, cj) -> None:
    print("Commissioning")
    bad = json.loads(json.dumps(CX_PLAN))
    bad["steps"][3]["setup"] = [{"point": "AHU1_SF_Cmd", "value": "off"}]
    ok, d = await call(c, "cx_save_plan", plan=bad)
    check(not ok and "AHU1_SF_Cmd" in d, "a plan that would override a point outside the allowlist is refused", d[:300])
    ok, d = await call(c, "cx_save_plan", plan=CX_PLAN)
    check(ok and d["active_steps"] == ["S4", "S5"] and len(d["passive_steps"]) == 3, "cx_save_plan stores the plan", str(d))
    pid = d.get("plan_id") if ok else 0
    ok, d = await call(c, "cx_run_passive", plan_id=pid, since="-10m")
    res = {r["step_id"]: r["status"] for r in d.get("results", [])} if ok else {}
    check(res == {"S1": "fail", "S2": "fail", "S3": "pass"},
          "passive steps: stuck SAT and unproven fan fail, AHU-1 SAT while running passes", str(res))
    ok, d = await call(c, "cx_propose_test", station="jace", plan_id=pid, step="S4")
    check(ok and d["writes"][0]["point"] == "EF1_Cmd" and d["token"] and "nothing has been written" in d["status"],
          "cx_propose_test previews the writes", str(d)[:400])
    token = d.get("token", "") if ok else ""
    ok, pa = await call(c, "get_priority_array", point="EF1_Cmd")
    check(ok and pa["active_slots"] == {}, "nothing is written before confirming", str(pa)[:200])
    ok, d = await call(c, "cx_confirm_test", station="jace", token=token)
    check(ok and d["status"] == "pass" and all(r.get("ok") for r in d["releases"]),
          "active test: exhaust fan proves after its start command, and the override is released", str(d)[:600])
    ok, d = await call(c, "cx_confirm_test", station="jace", token=token)
    check(not ok and "already used" in d, "a commissioning token works once", d)
    ok, d = await call(c, "cx_propose_test", station="jace", plan_id=pid, step="S5")
    ok, d = await call(c, "cx_confirm_test", station="jace", token=d["token"])
    check(ok and d["status"] == "fail" and all(r.get("ok") for r in d["releases"]),
          "active test: stuck supply air sensor fails the reset test, override released", str(d)[:600])
    ok, d = await call(c, "list_active_overrides")
    check(ok and not d.get("overrides"), "no test overrides are left in place", str(d)[:300])
    ok, pa = await call(c, "get_priority_array", point="RTU2_SAT_SP")
    check(ok and pa["active_slots"] == {} and pa["present_value"] == 13.0, "the setpoint is back to its own value", str(pa)[:200])
    ok, d = await call(c, "cx_report", plan_id=pid)
    md = d.get("markdown", "") if ok else ""
    check(ok and "Deficiencies" in md and "S2" in md and "S5" in md and "Supply fan proves" in md
          and Path(d["saved_to"]).exists(), "cx_report lists results and deficiencies and is saved", md[:300])


async def check_seq(c, cj) -> None:
    print("Sequence inference")
    ok, d = await call(c, "read_control_details", station="jace")
    check(ok and d.get("loops") == 1 and d.get("points_with_limits", 0) >= 1,
          "read_control_details reads the Loop object and the filter's alarm limits", str(d)[:300])
    ok, d = await call(c, "infer_sequence", station="jace", equip="RTU-2", since="-10m")
    md = d.get("markdown", "") if ok else ""
    check(ok and "RTU2_SAT_Loop" in md and "RTU2_HW_Vlv" in md and "reverse acting" in md and "[Confirmed]" in md,
          "infer_sequence states the Loop object as confirmed", md[:600])
    check("RTU2_Filter_DP alarms at high limit 250" in md, "the filter alarm limit is stated", md[:600])
    check(ok and d.get("saved_to") and Path(d["saved_to"]).exists(), "the draft is saved under reports", str(d)[:200])
    ok, d = await call(c, "infer_sequence", station="jace", equip="RTU-2", since="-10m", include_active=True,
                       build_test_plan=True)
    check(not ok and "active_checks" in str(d), "active checks are refused unless switched on", str(d)[:200])


async def check_s223(c, cj) -> None:
    print("ASHRAE 223P export")
    ok, d = await call(c, "export_model", format="s223")
    s = d.get("s223", {}) if ok else {}
    ttl = Path(s.get("file", "")) if s.get("file") else None
    text = ttl.read_text(encoding="utf-8") if ttl and ttl.exists() else ""
    check(ok and s.get("equipment", 0) >= 7 and s.get("properties", 0) >= 40 and text,
          "export_model format=s223 writes a 223P model for the station", str(s)[:300])
    check("s223:AirHandlingUnit" in text and "s223:BACnetExternalReference" in text and "device,1101" in text
          and "analog-input,40" in text, "the model carries equipment classes and BACnet references", text[:200])


async def check_energy(c, cj) -> None:
    print("Energy")
    ok, d = await call(c, "energy_summary", since="-3d")
    meters = {m["name"]: m for m in d.get("meters", [])} if ok else {}
    check(ok and {"Main_kW", "Main_kWh", "Elec_Meter_kWh"} <= set(meters), "meters found: kW and kWh points and a station history",
          str(list(meters))[:300])
    h = meters.get("Elec_Meter_kWh", {})
    check(h.get("total_kwh", 0) > 0 and h.get("days") and h.get("baseload_kw") is not None,
          "the station's meter history gives daily kWh and baseload", str(h)[:300])
    kw = meters.get("Main_kW", {})
    check(kw.get("peak_kw") and 70 <= kw["peak_kw"] <= 100 and kw.get("total_kwh", 0) > 0,
          "the kW point gives a peak and energy", str(kw)[:300])
    check(ok and not meters.get("Main_kW", {}).get("in_totals", True) and meters.get("Main_kWh", {}).get("in_totals"),
          "a kW and kWh pair for one meter is not counted twice", str({k: v.get("in_totals") for k, v in meters.items()}))
    cool = next((m for m in meters.values() if m.get("name") == "CHW_BTU_TonHr"), {})
    check(cool.get("commodity") == "thermal" and cool.get("service") == "cooling" and cool.get("total", 0) > 0
          and cool.get("total_kwh_equiv"), "the chilled-water BTU meter reports cooling energy in kBTU and kWh",
          str(cool)[:300])
    check(meters.get("HW_BTU_kBTU", {}).get("service") == "heating" and meters.get("Gas_Meter_m3", {}).get("commodity") == "gas"
          and meters.get("DCW_Meter_m3", {}).get("commodity") == "water",
          "heating BTU, gas and domestic water meters are each recognised",
          str({k: (v.get("commodity"), v.get("service")) for k, v in meters.items()}))
    bc = (d.get("totals") or {}).get("by_commodity") or {}
    groups = {(g["commodity"], g.get("service")) for g in (bc.values() if isinstance(bc, dict) else bc)} if ok else set()
    check({("electricity", None), ("thermal", "cooling"), ("thermal", "heating"), ("gas", None), ("water", None)} <= groups,
          "totals are kept per commodity", str(groups))
    check(not any(m.get("name") in ("CHW_BTU_Tons",) and m.get("in_totals") for m in d.get("meters", [])),
          "the tons rate is not counted on top of the ton-hour counter")
    ok, d = await call(c, "energy_summary", since="-3d", commodity="cooling")
    check(ok and d.get("meters") and all(m.get("service") == "cooling" for m in d["meters"]), "commodity filter", str(d)[:200])
    from niagara_mcp import energy
    from zoneinfo import ZoneInfo

    us = energy.summary(cj, {"units": "us", "currency": "USD", "rate_per_ccf_gas": 1.25}, time.time() - 3 * 86400,
                        time.time(), ZoneInfo("America/Edmonton"))
    um = {m["name"]: m for m in us["meters"]}
    check(um.get("Gas_Meter_m3", {}).get("unit") == "CCF" and um.get("DCW_Meter_m3", {}).get("unit") == "US gal"
          and um.get("CHW_BTU_TonHr", {}).get("total_ton_hours") and "USD" in energy.summarize(us),
          "US units: gas in CCF, water in US gallons, cooling in ton-hours, costs in USD",
          str({k: v.get("unit") for k, v in um.items()}))
    ok, d = await call(c, "energy_summary", station="vav")
    check(ok and not d.get("meters") and "No utility meters" in d.get("note", ""), "a station with no meters says so", str(d)[:200])
    ok, d = await call(c, "building_report", days=1, save=False)
    check(ok and "## Energy" in d["markdown"], "the building report includes energy")


# Feature suites append async checks here: async def check_x(client, jace_conn) -> None
EXTRA_CHECKS: list = [check_faults, check_cx, check_seq, check_s223, check_energy]


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

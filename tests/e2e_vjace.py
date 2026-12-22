"""End-to-end checks against the virtual JACE: vjace.py, the poller, and server.py behind a real MCP client.

What this covers that the flat simulators cannot: a write through the station has to reach the field controller behind
it, the building has to react, controllers sit on routed networks, and faults and lost controllers show up the way they
would on site.

    python tests/e2e_vjace.py
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)
os.chdir(ROOT)
os.environ["NIAGARA_MCP_CONFIG"] = str(ROOT / "niagara_mcp" / "configs" / "config.vjace.yaml")

from niagara_mcp import db  # noqa: E402
from niagara_mcp.config import load_config  # noqa: E402

PY = sys.executable
WEB = "http://127.0.0.1:8095"
RESULTS: list[tuple[bool, str, str]] = []
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check(ok, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail[:400]}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def bench(path: str, body: dict | None = None, header: bool = True):
    req = urllib.request.Request(WEB + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-VJACE": "1"} if header else {})
    with opener.open(req, timeout=5) as r:
        return json.loads(r.read())


def start(script: str, *args: str) -> subprocess.Popen:
    log = open(ROOT / "logs" / f"e2e_vjace_{Path(script).stem}.log", "w")
    return subprocess.Popen([PY, script, *args], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=os.environ.copy())


def stop(p) -> None:
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()


async def until(fn, timeout: float, step: float = 0.5):
    end = time.time() + timeout
    while True:
        try:
            v = fn()
            if asyncio.iscoroutine(v):
                v = await v
            if v:
                return v
        except (OSError, KeyError):
            pass
        if time.time() > end:
            return None
        await asyncio.sleep(step)


async def main() -> int:
    from bacpypes3.pdu import Address
    from bacpypes3.primitivedata import ObjectIdentifier
    from mcp import Client, StdioServerParameters

    from niagara_mcp.bacnet_client import BacnetClient

    (ROOT / "logs").mkdir(exist_ok=True)
    cfg = load_config()
    for s in ("", "-wal", "-shm"):
        Path(str(cfg.db_path) + s).unlink(missing_ok=True)
    cfg.audit_log_path.unlink(missing_ok=True)
    jace = start("vjace.py", "--fast", "10", "--season", "winter", "--backfill-days", "2")
    poller = field = None
    conn = db.connect(cfg.db_path)
    db.init(conn, cfg)

    def q(sql, *p):
        return conn.execute(sql, p).fetchall()
    try:
        check(await until(lambda: bench("/api/state"), 60), "the virtual JACE starts")
        poller = start("poller.py")
        check(await until(lambda: q("SELECT COUNT(*) AS n FROM current")[0]["n"] == 128, 60), "the poller discovers and polls all 128 points")
        await until(lambda: q("SELECT COUNT(*) AS n FROM points WHERE tag_status='untagged'")[0]["n"] == 0, 60)

        # a second BACnet client that talks to the field controllers straight, through the station's router
        field = BacnetClient(cfg, local_port=47815)
        await field.start()
        await asyncio.sleep(1)

        def at(name):
            return next(p for d in bench("/api/state")["devices"] for p in d["points"] if p["name"] == name)

        async def raw(addr, oid, prop="present-value"):
            v = await asyncio.wait_for(field._app.read_property(Address(addr), ObjectIdentifier(oid), prop), 8)
            return v

        params = StdioServerParameters(command=PY, args=["server.py"], env=os.environ.copy(), cwd=str(ROOT))
        async with Client(params) as c:
            async def call(tool, **a):
                r = await c.call_tool(tool, a)
                text = r.content[0].text if r.content else ""
                try:
                    return not r.is_error, json.loads(text)
                except ValueError:
                    return not r.is_error, text

            async def override(point, value):
                ok, d = await call("propose_override", point=point, value=value, reason="e2e vjace")
                return await call("confirm_override", token=d["token"]) if ok else (ok, d)

            print("Station and networks")
            ok, d = await call("get_station_health")
            check(ok and d["device"]["model"] == "Niagara4 Station" and d["heap_max_mb"]["value"] == 371.0, "station identity and health points", str(d))
            ok, d = await call("network_scan")
            nets = {n["network"]: n for n in d.get("networks", [])} if ok else {}
            # 12 of the bench's plus this test's own second client
            check(ok and d["devices"] == 13 and nets["2001"]["macs"] == [1, 2, 3, 4, 5, 6, 7] and nets["2002"]["macs"] == [1, 4, 5, 10],
                  "network_scan finds the station and 11 controllers on two trunks through the router", str(d))
            ok, d = await call("fox_hello")
            check(ok and d.get("station name") == "VirtualJACE" and str(d.get("licence host ID")).startswith("SIMULATED"), "fox_hello reads the hello, marked simulated", str(d))
            ok, d = await call("check_clock")
            check(ok and abs(d["drift_s"]) < 3, "station clock in the site time zone", str(d))
            n = await until(lambda: q("SELECT COUNT(DISTINCT log_id) AS n FROM station_history")[0]["n"] >= 50, 60)
            check(n, "histories are copied from the station")
            bad = q("SELECT name FROM points WHERE object_type IN ('binary-value','binary-output') AND commandable=0")
            check(not bad, "every exported BV and BO shows its priority array", str([r[0] for r in bad]))

            print("Overrides reach the field controller")
            # VAV1_01_ZNT_SP is the controller's first AV; a Spyder AV has no priority array
            ok, d = await override("VAV1_01_ZNT_SP", 24)
            check(ok and d["present_value_now"] == 24.0 and d["in_control"], "setpoint override is written and read back at the station", str(d))
            got = await until(lambda: _eq(raw("2001:1", "analog-value,1"), 24.0), 15)
            check(got, "the Spyder on 2001:1 has the new setpoint")
            check(await until(lambda: at("VAV1_01_HW_Vlv")["field"] > 20, 40), "and its own loop opens the reheat valve")
            ok, d = await call("release_override", point="VAV1_01_ZNT_SP", reason="done")
            check(ok and d["present_value_now"] == 21.5, "release returns to the fallback", str(d))
            check(await until(lambda: _eq(raw("2001:1", "analog-value,1"), 21.5), 15), "and the fallback is written back to the Spyder")

            before = at("AHU1_SAT")["field"]
            ok, d = await override("AHU1_HW_Vlv", 100)
            check(ok and d["in_control"], "heating valve override accepted", str(d))
            pa = await until(lambda: _slot(raw("2002:1", "analog-output,3", "priority-array"), 8, 100.0), 15)
            check(pa, "the AHU controller holds it at priority 8")
            check(await until(lambda: at("AHU1_SAT")["field"] > before + 6, 60), "supply air warms up")
            ok, d = await call("release_override", point="AHU1_HW_Vlv", reason="done")
            check(ok, "release accepted", str(d))
            check(await until(lambda: _slot(raw("2002:1", "analog-output,3", "priority-array"), 8, None), 15), "priority 8 is empty at the controller")
            check(await until(lambda: at("AHU1_HW_Vlv")["field"] < 40, 40), "the controller's own loop has the valve again")

            print("Writes the station refuses")
            for p, v in (("MCP_Test_P10", 22), ("BLR1_Ena", 0)):
                ok, d = await override(p, v)
                check(not ok and "WRITE_ACCESS_DENIED" in str(d), f"{p} at priority 8 is refused", str(d))

            print("Someone at the controller")
            bench("/api/override", {"point": "AHU1_OA_Dmpr", "value": 77, "priority": 5, "where": "field"})
            check(await until(lambda: at("AHU1_OA_Dmpr")["v"] == 77, 15), "a hand override at the controller shows in the station's value")
            bench("/api/override", {"point": "AHU1_OA_Dmpr", "value": None, "priority": 5, "where": "field"})

            print("Schedules")
            ok, d = await call("get_schedule", schedule="Occ_Sched_AHU1")
            check(ok and "12-25" in json.dumps(d), "the Christmas exception is read", str(d))
            occ = at("AHU1_Occ_Cmd")["field"]
            from datetime import datetime
            from zoneinfo import ZoneInfo
            day = datetime.now(ZoneInfo("America/Winnipeg")).strftime("%A").lower()
            ok, d = await call("propose_schedule_change", schedule="Occ_Sched_AHU1", day=day, reason="e2e",
                               periods=[{"time": "00:00", "value": 0 if occ else 1}])
            ok2, d2 = await call("confirm_schedule_change", token=d["token"]) if ok else (False, d)
            check(ok2, "today's program is changed", str(d2))
            check(await until(lambda: at("AHU1_Occ_Cmd")["field"] == (0 if occ else 1), 15), "the station sends the new occupancy to the AHU")
            ok, d = await call("propose_schedule_change", schedule="Lobby_SP_Sched", day=day, reason="e2e", periods=[{"time": "06:00", "value": 20}])
            ok2, d2 = await call("confirm_schedule_change", token=d["token"]) if ok else (True, d)
            check(ok and not ok2 and "denied" in str(d2).lower(), "the read-only schedule refuses the write", str(d2))

            print("Faults")
            bench("/api/fault", {"id": "VAV1_05:sensor_open", "on": True})
            bench("/api/fault", {"id": "BLR1:lockout", "on": True})
            bench("/api/online", {"name": "VAV1_04", "on": False})
            check(await until(lambda: at("BLR1_Alm")["alarm"], 40), "boiler lockout goes into alarm at the station")
            check(await until(lambda: at("BLR2_Sts")["v"] == 1, 30), "the lag boiler takes over")
            check(await until(lambda: at("VAV1_04_ZNT")["fault"], 40), "points of a disconnected controller go into fault")
            await asyncio.sleep(7)
            ok, d = await call("list_alarms")
            names = {a.get("point") or a.get("name") for a in d.get("alarms", [])} if ok else set()
            check({"BLR1_Alm", "VAV1_05_ZNT", "VAV1_04_ZNT"} <= names, "list_alarms shows the lockout, the open sensor and the lost controller", str(d))
            ok, d = await call("network_scan")
            quiet = [x["address"] for x in d.get("not_answering_now", [])] if ok else []
            check(quiet == ["2001:4"], "network_scan reports 2001:4 as not answering", str(d.get("not_answering_now") if ok else d))
            bench("/api/online", {"name": "VAV1_04", "on": True})
            check(await until(lambda: not at("VAV1_04_ZNT")["fault"], 40), "it recovers when reconnected")

            print("Analysis over the station's own history (the poller has been up for about a minute)")
            await call("read_control_details")
            ok, d = await call("infer_sequence", equip="AHU1")
            md = d.get("markdown", "") if ok else str(d)
            check("AHU1_SF_Sts proves AHU1_SF_Cmd" in md and "AHU1_HW_Vlv) has no history" not in md, "infer_sequence uses it, and finds AHU-1 by the name AHU1", md)
            ok, d = await call("infer_sequence", equip="plant")
            md = d.get("markdown", "") if ok else str(d)
            check("reset from outside air: 80" in md or "follows outside air" in md, "the hot water reset is recovered from history", md[600:2500])
            ok, d = await call("run_fault_checks", since="-2d")
            check(ok and any("station's own history" in n for n in d["notes"]), "run_fault_checks uses it", str(d.get("notes") if ok else d))
            ok, d = await call("energy_summary", since="-1d")
            m = next((m for m in d["meters"] if m["name"].endswith("Active Power")), {}) if ok else {}
            check(m.get("data_coverage_pct", 0) > 95, "energy_summary covers the day", str({k: m.get(k) for k in ("total", "data_coverage_pct")}))

            print("Control details")
            ok, d = await call("read_control_details")
            check(ok and d["loops"] == 1 and d["points_with_limits"] >= 13, "the Loop object and alarm limits are read", str(d))

        print("Bench page")
        try:
            bench("/api/fault", {"id": "EF1:fan_fail", "on": True}, header=False)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check(code == 404, "a change without the bench header is not accepted", str(code))
        log = (ROOT / "logs" / "e2e_vjace_vjace.log").read_text()
        check("Traceback" not in log, "no errors in the virtual JACE's log", log[-600:])
    finally:
        if field:
            await field.stop()
        stop(poller)
        stop(jace)
        conn.close()
    failed = [r for r in RESULTS if not r[0]]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} checks passed")
    for _, name, detail in failed:
        print(f"FAILED: {name}\n        {detail[:700]}")
    return 1 if failed else 0


async def _eq(coro, want: float) -> bool:
    try:
        return abs(float(await coro) - want) < 1e-3
    except (asyncio.TimeoutError, TypeError, ValueError):
        return False


async def _slot(coro, prio: int, want: float | None) -> bool:
    slot = (await coro)[prio - 1]
    return slot._choice == "null" if want is None else slot._choice == "real" and float(slot.real) == want


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

"""End-to-end checks against the simulator's Niagara 4 export profile.

Starts `sim_jace.py --niagara` (and then `--niagara-no-export`), the poller, and server.py behind a real MCP client,
and drives the paths no other end-to-end test reaches: what a Niagara station reports about itself, multistate
objects, a write the station refuses with WRITE_ACCESS_DENIED, objects named by their slot path, and a station whose
BACnet licence exports nothing but the Device object.

The profile models the Niagara 4.15 BACnet Guide (docBacnet) and a 4.14.0.162 bench JACE; each behaviour is sourced
in the comments of niagara_mcp/sim_jace.py. It is still a simulator, not a Niagara station.

    python tests/e2e_niagara.py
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
os.environ["NIAGARA_MCP_CONFIG"] = str(CONFIGS / "config.niagara.yaml")
if os.name != "nt":
    os.environ["TZ"] = "America/Edmonton"

from niagara_mcp import db  # noqa: E402
from niagara_mcp.config import load_config  # noqa: E402

PY = sys.executable
RESULTS: list[tuple[bool, str, str]] = []
SLOT = "Drivers.BacnetNetwork.PS3HD-R-D-N.points."


def check(ok: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def start(script: str, tag: str, *args: str) -> subprocess.Popen:
    log = open(ROOT / "logs" / f"e2e_niagara_{tag}.log", "w")
    return subprocess.Popen([PY, script, *args], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=os.environ.copy())


def stop(proc: subprocess.Popen | None) -> None:
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


async def call(client, tool: str, **args):
    """Call a tool; return (ok, payload-dict-or-error-text)."""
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


def fresh_db(cfg) -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(str(cfg.db_path) + suffix).unlink(missing_ok=True)
    cfg.audit_log_path.unlink(missing_ok=True)


async def niagara_export(StdioServerParameters, Client) -> None:
    """The station as Niagara 4 exports it."""
    cfg = load_config()
    fresh_db(cfg)
    sim = start("sim_jace.py", "sim", "--niagara", "--quiet")
    time.sleep(3)
    poller = start("poller.py", "poller")
    conn = db.connect(cfg.db_path)
    db.init(conn, cfg)

    def q(sql, *p):
        return conn.execute(sql, p).fetchall()

    try:
        print("Discovery")
        check(wait_for(lambda: q("SELECT COUNT(*) AS n FROM current")[0]["n"] >= 14, 40), "poller discovered and polled the 14 exported points")
        check(wait_for(lambda: q("SELECT COUNT(*) AS n FROM points WHERE tag_status='untagged'")[0]["n"] == 0, 60),
              "tagger ran over the export")
        params = StdioServerParameters(command=PY, args=["server.py"], env=os.environ.copy(), cwd=str(ROOT))
        async with Client(params) as c:
            print("Station identity")
            ok, d = await call(c, "get_station_health")
            dev = d.get("device", {}) if ok else {}
            nv = dev.get("niagara", {})
            check(ok and dev.get("vendor") == "Tridium" and dev.get("model") == "Niagara 4 Station"
                  and dev.get("firmware") == "4.14.0.162" and dev.get("software") == "Tridium 4.14.0.162",
                  "vendor, model, firmware and application software are reported as the station sent them", str(dev))
            check(nv.get("version") == "4.14.0.162" and nv.get("major") == 4 and nv.get("minor") == 14 and "Niagara 4.14" in nv.get("note", ""),
                  "the Niagara version parses to 4.14 and the note says what that means", str(nv))
            row = q("SELECT value FROM meta WHERE key='device_info'")[0]
            info = db.jl(row["value"])
            check(info.get("vendor_id") == 36 and info.get("max_apdu") == 480 and info.get("segmentation") == "segmented-both",
                  "vendor ID 36, Max APDU 480 and segmentation both ways are read from the device object", str(info))
            check(ok and "export_warning" not in d and 5 < d["cpu_pct"]["value"] < 25 and d["heap_max_mb"]["value"] == 371.0,
                  "health points are read and no export warning is raised for a station that exports points", str(d)[:300])

            print("Multistate")
            ok, d = await call(c, "list_points", name_filter="Mode")
            by = {p["name"]: p for p in d["points"]} if ok else {}
            check(ok and by.get("MCP_Test_Mode", {}).get("object") == "MSV:1" and by["MCP_Test_Mode"].get("commandable")
                  and by["MCP_Test_Mode"]["value"] == 1 and by["MCP_Test_Mode"]["state"] == "Off"
                  and by.get("AHU1_Mode_Sts", {}).get("object") == "MSI:1" and by["AHU1_Mode_Sts"]["value"] == 2
                  and by["AHU1_Mode_Sts"]["state"] == "Heating" and not by["AHU1_Mode_Sts"].get("commandable"),
                  "list_points shows the MSV (commandable) and the MSI with their current state names", str(by)[:400])
            states = {r["name"]: db.jl(r["extra"]).get("state_text") for r in q("SELECT name, extra FROM points WHERE object_type LIKE 'multi-state%'")}
            check(states == {"MCP_Test_Mode": ["Off", "Eco", "Comfort", "Boost"], "AHU1_Mode_Sts": ["Off", "Heating", "Cooling"]},
                  "discovery stores each multistate object's State_Text (states 1..N)", str(states))
            ok, d = await call(c, "read_point", point="AHU1_Mode_Sts", live=True)
            check(ok and d["value"] == 2 and d["state"] == "Heating" and "units" not in d, "read_point live on the MSI gives the number and the state name", str(d))
            ok, d = await call(c, "propose_override", point="MCP_Test_Mode", value="Comfort", reason="e2e niagara mode by name")
            check(ok and d["preview"]["new_value"] == 3 and d["preview"]["new_state"] == "Comfort"
                  and d["preview"]["current_value"] == 1 and d["preview"]["current_state"] == "Off" and d["preview"]["write_priority"] == 8,
                  "an override by state name previews as state 3 (Comfort) at priority 8", str(d)[:400])
            token = d["token"] if ok else ""
            ok, d = await call(c, "confirm_override", token=token)
            check(ok and d["priority_8_slot"] == 3 and d["present_value_now"] == 3 and d["in_control"] and d.get("state_now") == "Comfort",
                  "confirm writes state 3 at priority 8 and reads it back", str(d))
            ok, pa = await call(c, "get_priority_array", point="MCP_Test_Mode")
            check(ok and pa["active_slots"] == {"8": 3} and pa["present_value"] == 3 and pa["active_priority"] == 8,
                  "the station's priority array holds 3 at slot 8", str(pa))
            ok, d = await call(c, "read_point", point="MCP_Test_Mode", live=True)
            check(ok and d["value"] == 3 and d["state"] == "Comfort", "read_point live shows the new state name", str(d))
            ok, d = await call(c, "propose_override", point="MCP_Test_Mode", value=4, reason="e2e niagara mode by number")
            ok2, d2 = await call(c, "confirm_override", token=d["token"]) if ok else (False, d)
            check(ok2 and d2["present_value_now"] == 4 and d2.get("state_now") == "Boost",
                  "a state number works too, replacing the previous slot 8 value", str(d2))
            sent = len(q("SELECT 1 FROM audit WHERE event='override_sending'"))
            for bad, why in ((5, "past the last state"), (0, "below state 1"), ("Turbo", "an unknown state name"), (2.5, "not a whole number")):
                ok, d = await call(c, "propose_override", point="MCP_Test_Mode", value=bad, reason="e2e out of range")
                check(not ok and "Refused:" in d and "state" in d.lower(), f"state {bad!r} ({why}) is refused at the preview", d)
            ok, d = await call(c, "propose_override", point="MCP_Test_Mode", value=3, reason="e2e valid then station changes")
            ok_tok = d["token"] if ok else ""
            # the same check is made again at confirm time, and by the poller: a state the station no longer has is not sent
            conn.execute("UPDATE points SET extra=? WHERE name='MCP_Test_Mode'", (json.dumps({"state_text": ["Off", "Eco"]}),))
            ok, d = await call(c, "confirm_override", token=ok_tok)
            check(not ok and "does not exist" in d, "confirm re-checks the state against the station's State_Text", str(d)[:200])
            conn.execute("UPDATE points SET extra=? WHERE name='MCP_Test_Mode'", (json.dumps({"state_text": ["Off", "Eco", "Comfort", "Boost"]}),))
            check(len(q("SELECT 1 FROM audit WHERE event='override_sending'")) == sent, "no refused state reached BACnet (nothing was logged as sending)")
            ok, d = await call(c, "release_override", point="MCP_Test_Mode", reason="e2e niagara done")
            check(ok and d["present_value_now"] == 1 and d["now_controlled_by"] == "relinquish default",
                  "release clears slot 8 and the point falls back to its relinquish default (state 1)", str(d))
            ok, pa = await call(c, "get_priority_array", point="MCP_Test_Mode")
            check(ok and pa["active_slots"] == {} and pa["present_value"] == 1, "priority array is empty after the release", str(pa))
            ok, d = await call(c, "propose_override", point="AHU1_Mode_Sts", value=1, reason="x")
            check(not ok and "not on the write allowlist" in d, "the multistate input is not writable from here", d)

            print("Write denied (BACnet Writable is priority 10 only)")
            ok, d = await call(c, "propose_override", point="MCP_Test_P10", value="22", reason="e2e niagara denied write")
            check(ok and d["preview"]["write_priority"] == 8 and d["preview"]["new_value"] == 22.0,
                  "the preview is allowed: the allowlist cannot know the station's BACnet Writable setting", str(d)[:300])
            token = d["token"] if ok else ""
            ok, d = await call(c, "confirm_override", token=token)
            low = d.lower() if isinstance(d, str) else ""
            check(not ok and "write_access_denied" in low and "access denied" in low and "bacnet writable" in low
                  and "bacnet` user" in low and "traceback" not in low and "nothing was changed" in low,
                  "confirming ends with a clear access-denied message naming BACnet Writable and the BACnet user", str(d))
            cmd = q("SELECT status, error_kind FROM commands WHERE kind='override' ORDER BY id DESC LIMIT 1")[0]
            check((cmd["status"], cmd["error_kind"]) == ("failed", "write_denied"), "the command ends failed with kind write_denied", str(dict(cmd)))
            check(q("SELECT COUNT(*) AS n FROM commands WHERE status IN ('pending','running')")[0]["n"] == 0, "no command is left pending or running")
            ok, a = await call(c, "get_audit_log", point="MCP_Test_P10", limit=10)
            ev = [(e["event"], e.get("result", "")) for e in a["entries"]] if ok else []
            check(("override", "failed:write_denied") in ev and ("override_sending", "sending") in ev and ("override_proposed", "awaiting confirmation") in ev,
                  "the audit log has the proposal, the attempt and the failure", str(ev))
            ok, d = await call(c, "list_active_overrides")
            check(ok and d["count"] == 0, "the denied write is not tracked as an active override", str(d))
            ok, pa = await call(c, "get_priority_array", point="MCP_Test_P10")
            check(ok and pa["active_slots"] == {} and pa["present_value"] == 20.0, "the point is unchanged on the station", str(pa))
            ok, d = await call(c, "confirm_override", token=token)
            check(not ok and "already used" in d, "the token is spent: a denied write cannot be replayed", str(d))
            ok, d = await call(c, "release_override", point="MCP_Test_P10", reason="e2e release on denied point")
            check(not ok and "access denied" in d.lower() and "bacnet writable" in d.lower(), "a release at the denied priority gets the same explanation", str(d))
            # control: the same flow on a point that lists priority 8 under BACnet Writable
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value="22", reason="e2e niagara control")
            ok2, d2 = await call(c, "confirm_override", token=d["token"]) if ok else (False, d)
            check(ok2 and d2["priority_8_slot"] == 22.0 and d2["in_control"], "a point with priority 8 under BACnet Writable is written normally", str(d2))
            await call(c, "release_override", point="MCP_Test_SP", reason="e2e done")
            # the simulator itself: priority 10 is what the P10 point accepts (proves the refusal above is about the priority)
            from niagara_mcp.bacnet_client import BacnetClient

            cl = BacnetClient(cfg, local_port=47813)
            await cl.start()
            try:
                await cl.identify()
                oid = ("analog-value", 11)
                await cl.write_priority(*oid, 23.0, 10)
                pa10 = (await cl.read_priority_array(*oid))[9]
                await cl.write_priority(*oid, None, 10)
            finally:
                await cl.stop()
            check(pa10 == 23.0, "the same point accepts a write at priority 10 (the simulated descriptor lists only 10)", str(pa10))

            print("Slot-path object names")
            ok, d = await call(c, "list_points", name_filter="PS3HD")
            names = sorted(p["name"] for p in d["points"]) if ok else []
            check(ok and d["count"] == 5 and all(n.startswith(SLOT) for n in names)
                  and SLOT + "Current CH1 A" in names and sum(p.get("equip") == "PS3HD-R-D-N" for p in d["points"]) == 3,
                  "discovery stores the full slot-path names; the three points with units are placed on equipment PS3HD-R-D-N", str(d)[:500])
            ok, d = await call(c, "read_point", point=SLOT + "Current CH1 A", live=True)
            check(ok and d["units"] == "A" and d["value"] > 0, "a point is read by its full slot-path name", str(d))
            eq = q("SELECT id, kind, dis FROM equips WHERE id='PS3HD-R-D-N'")
            check(len(eq) == 1 and eq[0]["dis"] == "PS3HD-R-D-N", "the tagger proposed the device as equipment", str([dict(r) for r in eq]))
            held = q("SELECT name, tag_status, proposed FROM points WHERE name LIKE ? AND tag_status='review'", SLOT + "%")
            check(len(held) == 2 and all(db.jl(r["proposed"]).get("equip", {}).get("id") == "PS3HD-R-D-N" for r in held),
                  "the two points held for review still carry the same equipment in their proposal", str([dict(r) for r in held])[:300])
            ok, d = await call(c, "review_tags")
            queue = {item["point"][len(SLOT):]: json.dumps(item) for item in d["queue"] if item["point"].startswith(SLOT)} if ok else {}
            check(ok and "Active Energy" in queue and "Frequency" in queue and "no units" in queue["Active Energy"] and "no units" in queue["Frequency"],
                  "the no-units energy and frequency points are flagged for review, with the units note", str(queue)[:500])
            check(ok and "Current CH1 A" not in queue and "Voltage L1-N" not in queue,
                  "the amps and volts points, which kept their units, are not flagged", str(list(queue)))
            ok, d = await call(c, "get_equip", equip="PS3HD-R-D-N")
            check(ok and d["point_count"] == 3, "get_equip returns the meter with its three resolved points", str(d)[:300])
    finally:
        stop(poller)
        stop(sim)
        conn.close()


async def licence_off(StdioServerParameters, Client) -> None:
    """The station with the BACnet licence's export attribute off: only the Device object is exported."""
    tmp = ROOT / "data" / "e2e_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    cfg_file = tmp / "config.niagara_noexport.yaml"
    text = (CONFIGS / "config.niagara.yaml").read_text(encoding="utf-8")
    for old, new in (("niagara_profile.db", "niagara_noexport.db"), ("exports_niagara_profile", "exports_niagara_noexport"),
                     ("audit.niagara_profile.log", "audit.niagara_noexport.log")):
        text = text.replace(old, new)
    cfg_file.write_text(text, encoding="utf-8")
    os.environ["NIAGARA_MCP_CONFIG"] = str(cfg_file)
    cfg = load_config()
    fresh_db(cfg)
    sim = start("sim_jace.py", "sim_noexport", "--niagara-no-export", "--quiet")
    time.sleep(3)
    poller = start("poller.py", "poller_noexport")
    conn = db.connect(cfg.db_path)
    db.init(conn, cfg)
    try:
        print("Licence off: only the Device object is exported")
        check(wait_for(lambda: conn.execute("SELECT COUNT(*) AS n FROM meta WHERE key='export_state'").fetchone()["n"] == 1, 40),
              "the poller completed a discovery against the station")
        params = StdioServerParameters(command=PY, args=["server.py"], env=os.environ.copy(), cwd=str(ROOT))
        async with Client(params) as c:
            ok, d = await call(c, "poller_status")
            warn = d.get("export_warning", "") if ok else ""
            check(ok and d["running"] and d["jace_online"] and d["points"] == 0 and "only its Device object" in warn
                  and "`export` attribute" in warn and "Server capability not licensed" in warn,
                  "poller_status says the station is online but exports only its Device object, and points at the licence's export attribute", str(d)[:500])
            ok, d = await call(c, "list_points")
            check(ok and d["count"] == 0 and "only its Device object" in d.get("export_warning", ""),
                  "list_points does not just say 0 points: it carries the explanation", str(d)[:400])
            ok, d = await call(c, "read_point", point="MCP_Test_SP")
            check(not ok and "No exported point" in d and "only its Device object" in d and "export" in d,
                  "reading a point that is not there points at the licence instead of just failing", str(d)[:400])
            ok, d = await call(c, "get_station_health")
            check(ok and d.get("device", {}).get("vendor") == "Tridium" and d.get("device", {}).get("niagara", {}).get("major") == 4
                  and "only its Device object" in d.get("export_warning", ""),
                  "get_station_health still identifies the Niagara 4 station and carries the warning", str(d)[:400])
            ok, d = await call(c, "refresh_points")
            check(ok and d["discovery"]["objects"] == 0 and "only its Device object" in d.get("export_warning", ""),
                  "refresh_points repeats the warning when the station still exports nothing", str(d)[:300])
            proc = await asyncio.to_thread(subprocess.run, [PY, "niagara_setup.py", "doctor", "--config", str(cfg_file), "--json"],
                                           cwd=ROOT, capture_output=True, text=True, env=os.environ.copy(), timeout=120)
            rc, rc_rows = proc.returncode, (json.loads(proc.stdout) if proc.stdout.strip().startswith("[") else [])
            ex = next((r for r in rc_rows if r.get("check", "").endswith("Exported points")), {})
            check(ex.get("status") == "WARN" and "only the Device object" in ex.get("detail", "") and "export" in ex.get("fix", ""),
                  "doctor warns that only the Device object is exported and names the licence attribute", f"rc={rc} {ex}")
        stop(poller)
        poller = None
    finally:
        stop(poller)
        stop(sim)
        conn.close()


async def main() -> int:
    from mcp import Client, StdioServerParameters

    (ROOT / "logs").mkdir(exist_ok=True)
    try:
        await niagara_export(StdioServerParameters, Client)
        await licence_off(StdioServerParameters, Client)
    finally:
        os.environ["NIAGARA_MCP_CONFIG"] = str(CONFIGS / "config.niagara.yaml")
    failed = [r for r in RESULTS if not r[0]]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} checks passed")
    for _, name, detail in failed:
        print(f"FAILED: {name}\n        {detail[:700]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

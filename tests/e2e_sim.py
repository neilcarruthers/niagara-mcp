"""End-to-end acceptance run against the simulated JACE.

Starts sim_jace.py and poller.py as separate processes, connects to server.py
with a real MCP client over stdio (the way Claude Desktop does), and walks the
acceptance checks. Uses config.sim.yaml and its own
database, so the real station's data is never touched.

    python tests/e2e_sim.py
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
os.environ["NIAGARA_MCP_CONFIG"] = str(CONFIGS / "config.sim.yaml")
# The simulated JACE serves its clock in the host's local time zone. Run everything in the
# sim site's zone so the station-clock check does not depend on where the tests run.
# (POSIX only: Windows reads TZ in a different format.)
if os.name != "nt":
    os.environ["TZ"] = "America/Edmonton"

from niagara_mcp import db  # noqa: E402
from niagara_mcp.config import load_config  # noqa: E402

PY = sys.executable
RESULTS: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name, detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def start(script: str, *args: str) -> subprocess.Popen:
    log = open(ROOT / "logs" / f"e2e_{Path(script).stem}.log", "w")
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


async def main() -> int:
    from mcp import Client, StdioServerParameters

    cfg = load_config()
    (ROOT / "logs").mkdir(exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        Path(str(cfg.db_path) + suffix).unlink(missing_ok=True)
    cfg.audit_log_path.unlink(missing_ok=True)

    sim = start("sim_jace.py", "--quiet")
    time.sleep(3)
    poller = start("poller.py")
    conn = db.connect(cfg.db_path)
    db.init(conn, cfg)

    def q(sql, *p):
        return conn.execute(sql, p).fetchall()

    try:
        print("Poller and discovery")
        check(wait_for(lambda: q("SELECT COUNT(*) AS n FROM current")[0]["n"] >= 37, 40), "poller discovered and polled 37 points")
        check(wait_for(lambda: q("SELECT COUNT(*) AS n FROM points WHERE tag_status='untagged'")[0]["n"] == 0
                       and q("SELECT COUNT(*) AS n FROM points WHERE brick_class IS NOT NULL")[0]["n"] >= 25, 60),
              "tagger and Brick derivation ran after discovery")

        params = StdioServerParameters(command=PY, args=["server.py"], env=os.environ.copy(), cwd=str(ROOT))
        async with Client(params) as c:
            tools = await c.list_tools()
            names = {t.name for t in (tools.tools if hasattr(tools, "tools") else tools)}
            check({"list_points", "read_point", "read_points", "get_priority_array", "get_station_health",
                   "propose_override", "confirm_override", "release_override", "get_history", "find_points",
                   "get_equip", "review_tags", "approve_tags", "export_model", "tag_coverage",
                   "import_niagara_tags", "load_drawing_extract", "review_graph", "approve_graph", "trace",
                   "get_equip_graph", "list_histories", "link_history"} <= names, f"MCP server lists all planned tools ({len(names)} total)")

            print("Read tools")
            ok, d = await call(c, "list_points")
            check(ok and d["count"] == 37 and any(p["name"] == "AHU1_SAT" for p in d["points"]),
                  "'List the points on the JACE' returns the exported objects with names", str(d)[:200])
            ok, d = await call(c, "get_station_health")
            check(ok and 5 < d["cpu_pct"]["value"] < 25 and d["heap_max_mb"]["value"] == 371.0 and "heap_used_pct" in d,
                  "'How hard is the JACE working?' returns CPU and heap from the health AVs", str(d)[:300])
            ok, d = await call(c, "read_point", point="AHU1_SAT", live=True)
            check(ok and d["units"] == "°C" and d["source"] == "live BACnet read" and d["age_s"] <= 2, "read_point live=true", str(d))
            ok, d = await call(c, "read_points", points=["AHU1_RAT", "ai:4", "Nope"])
            check(ok and len(d["values"]) == 2 and len(d["errors"]) == 1, "read_points mixes good and unknown names", str(d)[:300])
            ok, d = await call(c, "read_point", point="AHU1_SATT")
            check(not ok and "Did you mean" in d and "Traceback" not in d, "unknown point gives a clean error with suggestions", d)

            print("Overrides")
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value="22", reason="e2e test")
            check(ok and d["preview"]["new_value"] == 22.0 and d["preview"]["current_value"] == 21.0 and d["token"],
                  "'Set the test setpoint to 22' shows a preview", str(d)[:300])
            token = d["token"] if ok else ""
            ok, pa = await call(c, "get_priority_array", point="MCP_Test_SP")
            check(ok and pa["active_slots"] == {} and pa["present_value"] == 21.0, "nothing is written before confirming", str(pa))
            t0 = time.time()
            ok, d = await call(c, "confirm_override", token=token)
            took = time.time() - t0
            check(ok and d["priority_8_slot"] == 22.0 and d["present_value_now"] == 22.0 and d["in_control"],
                  "confirm writes priority 8 and reads it back", str(d))
            check(took < 5, f"override lands through the commands table within 5 s ({took:.1f} s)")
            ok, pa = await call(c, "get_priority_array", point="MCP_Test_SP")
            check(ok and pa["active_slots"] == {"8": 22.0} and pa["active_priority"] == 8, "in8 reads 22 on the station", str(pa))
            ok, d = await call(c, "confirm_override", token=token)
            check(not ok and "already used" in d, "a token cannot be replayed", str(d))
            ok, d = await call(c, "list_active_overrides")
            check(ok and d["count"] == 1 and d["overrides"][0]["point"] == "MCP_Test_SP", "active override is listed", str(d))
            ok, d = await call(c, "release_override", point="MCP_Test_SP", reason="e2e done")
            check(ok and d["present_value_now"] == 21.0 and d["now_controlled_by"] == "relinquish default",
                  "'Release it' clears in8 and the point falls back to its default", str(d))
            ok, pa = await call(c, "get_priority_array", point="MCP_Test_SP")
            check(ok and pa["active_slots"] == {}, "priority array is empty after release", str(pa))
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value=19.5, reason="numeric value type")
            check(ok and d["preview"]["new_value"] == 19.5, "a JSON number is accepted as the value", str(d)[:200])
            ok, d = await call(c, "propose_override", point="MCP_Test_Cmd", value="on", reason="e2e binary")
            ok2, d2 = await call(c, "confirm_override", token=d["token"]) if ok else (False, d)
            check(ok2 and d2["present_value_now"] == "active", "binary override (on) works", str(d2))
            await call(c, "release_override", point="MCP_Test_Cmd")

            print("Refusals")
            ok, d = await call(c, "propose_override", point="AHU1_SAT_SP", value="15", reason="x")
            check(not ok and "not on the write allowlist" in d, "non-allowlisted point is refused", str(d))
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value="40", reason="x")
            check(not ok and "outside the allowed range" in d, "40 °C on the setpoint is refused", str(d))
            ok, d = await call(c, "propose_override", point="AHU1_Misc_7", value="5", reason="x")
            check(not ok and "not commandable" in d, "allowlisted but non-commandable point is refused", str(d))
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value="22", reason="")
            check(not ok and "reason is required" in d, "a reason is required", str(d))
            ok, d = await call(c, "release_override", point="AHU1_SF_Cmd")
            check(not ok and "allowlist" in d, "release on a non-allowlisted point is refused", str(d))
            ok, d = await call(c, "confirm_override", token="not-a-token")
            check(not ok and "Unknown token" in d, "unknown token is refused", str(d))
            # expired token
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value="23", reason="expiry test")
            conn.execute("UPDATE pending_overrides SET expires_ts=? WHERE token=?", (db.now() - 1, d["token"]))
            ok, d = await call(c, "confirm_override", token=d["token"])
            check(not ok and "expired" in d, "expired token is refused", str(d))
            # the poller must refuse rogue rows written straight into the commands table
            sat_sp = q("SELECT id FROM points WHERE name='AHU1_SAT_SP'")[0]["id"]
            test_sp = q("SELECT id FROM points WHERE name='MCP_Test_SP'")[0]["id"]
            rogue = [db.enqueue_command(conn, "override", sat_sp, 30.0, 8, "rogue: not allowlisted"),
                     db.enqueue_command(conn, "override", test_sp, 99.0, 8, "rogue: out of range"),
                     db.enqueue_command(conn, "override", test_sp, 22.0, 3, "rogue: priority 3")]
            wait_for(lambda: all(db.get_command(conn, i)["status"] != "pending" for i in rogue), 10)
            st = [(db.get_command(conn, i)["status"], db.get_command(conn, i)["error_kind"]) for i in rogue]
            check(all(s == ("failed", "refused") for s in st), "poller re-checks allowlist, limits and priority itself", str(st))
            ok, d = await call(c, "read_points", points=["AHU1_SAT_SP", "MCP_Test_SP"], live=True)
            vals = {v["point"]: v["value"] for v in d["values"]}
            check(vals == {"AHU1_SAT_SP": 13.0, "MCP_Test_SP": 21.0}, "rogue commands changed nothing on the station", str(vals))
            # the allowlist is by name: if the database name no longer matches the object on the JACE, refuse
            misc = q("SELECT id FROM points WHERE name='AHU1_Misc_7'")[0]["id"]
            with db.transaction(conn):
                conn.execute("UPDATE points SET name='zz_tmp' WHERE id=?", (misc,))
                conn.execute("UPDATE points SET name='AHU1_Misc_7' WHERE id=?", (sat_sp,))  # AV:20 now claims an allowlisted name
            wrong = db.enqueue_command(conn, "override", sat_sp, 5.0, 8, "name no longer matches")
            wait_for(lambda: db.get_command(conn, wrong)["status"] != "pending", 10)
            row = db.get_command(conn, wrong)
            with db.transaction(conn):
                conn.execute("UPDATE points SET name='AHU1_SAT_SP' WHERE id=?", (sat_sp,))
                conn.execute("UPDATE points SET name='AHU1_Misc_7' WHERE id=?", (misc,))
            ok, d = await call(c, "read_point", point="AHU1_SAT_SP", live=True)
            check(row["status"] == "failed" and "is now named 'AHU1_SAT_SP'" in (row["error"] or "") and d["value"] == 13.0,
                  "a write is refused when the object's live name differs from the allowlisted name", str(dict(row))[:300])
            conn.execute("INSERT INTO commands(kind, point_id, value, priority, reason, requested_ts) VALUES ('override', ?, 22, 8, 'stale', ?)",
                         (test_sp, db.now() - 120))
            stale_id = q("SELECT MAX(id) AS i FROM commands")[0]["i"]
            wait_for(lambda: db.get_command(conn, stale_id)["status"] != "pending", 10)
            check(db.get_command(conn, stale_id)["status"] == "expired", "a stale command is expired, never executed late")

            print("Audit")
            ev = [r["event"] + ":" + (r["result"] or "") for r in q("SELECT event, result FROM audit WHERE actor='poller' ORDER BY id")]
            check(ev.count("override:ok") == 2 and ev.count("release:ok") == 2, "audit has a row for every write and release", str(ev))
            check(len(q("SELECT 1 FROM audit WHERE event='override_refused'")) >= 4, "refusals are audited too")
            check(len(q("SELECT 1 FROM audit WHERE event='override_sending'")) == 2, "each write is logged before it is sent")
            lines = cfg.audit_log_path.read_text().splitlines()
            check(sum('"event": "override"' in ln for ln in lines) >= 2, "audit.log file has the writes as well")

            print("Tagging")
            ok, d = await call(c, "find_points", tags=["discharge", "air", "temp", "sensor"], equip_kind="ahu")
            check(ok and [p["point"] for p in d["points"]] == ["AHU1_SAT"] and d["points"][0]["brick_class"] == "Supply_Air_Temperature_Sensor",
                  "find_points: discharge air temps on AHUs", str(d))
            ok, d = await call(c, "find_points", brick_class="Zone_Air_Temperature_Sensor")
            check(ok and d["count"] == 2, "find_points by Brick class", str(d))
            ok, d = await call(c, "get_equip", equip="ahu 1")
            check(ok and d["brick_class"] == "AHU" and d["point_count"] == 14, "get_equip returns the AHU with its points", str(d)[:200])
            ok, d = await call(c, "tag_coverage")
            check(ok and d["overall"] == {"tagged": 29, "excluded": 7, "review": 1, "failing": 0, "untagged": 0} and not d["complete"],
                  "tag_coverage: 36 of 37 resolved, 1 in review", str(d.get("overall")))
            ok, d = await call(c, "review_tags")
            check(ok and d["in_review"] == 1 and d["queue"][0]["point"] == "AHU1_Misc_7", "review queue holds the unrecognised point", str(d)[:300])

            # Niagara tag import with an export table for the exact join
            tmp = ROOT / "data" / "e2e_tmp"
            tmp.mkdir(parents=True, exist_ok=True)
            (tmp / "tags.csv").write_text(
                "Slot Path,Name,hs:point,hs:sensor,hs:temp,hs:air,hs:discharge,hs:return,hs:fan,hs:speed,n:type\n"
                "slot:/Drivers/BacnetNetwork/AHU1/SAT,SAT,M,M,M,M,M,,,,control:NumericPoint\n"
                "slot:/Drivers/BacnetNetwork/AHU1/RAT,RAT,M,M,M,M,M,,,,control:NumericPoint\n"
                "slot:/Drivers/BacnetNetwork/AHU1/Misc7,Misc7,M,M,,,,M,M,M,control:NumericPoint\n"
                "slot:/Drivers/BacnetNetwork/AHU1/NotExported,NotExported,M,M,M,M,,M,,,control:NumericPoint\n")
            (tmp / "export.csv").write_text(
                "Name,Object Id,Export Ord\n"
                "AHU1_SAT,analogInput:1,station:|slot:/Drivers/BacnetNetwork/AHU1/SAT\n"
                "AHU1_RAT,AI:2,station:|slot:/Drivers/BacnetNetwork/AHU1/RAT\n"
                "AHU1_Misc_7,analogValue:22,station:|slot:/Drivers/BacnetNetwork/AHU1/Misc7\n")
            ok, d = await call(c, "import_niagara_tags", file=str(tmp / "tags.csv"), export_table_file=str(tmp / "export.csv"))
            check(ok and d["matched"] == 3 and d["matched_by_export_table"] == 3 and len(d["unmatched"]) == 1,
                  "Niagara tag export imports; points join on object type and instance", str(d)[:400])
            check(ok and [x["point"] for x in d["conflicts"]] == ["AHU1_RAT"],
                  "Niagara/rule conflict goes to review, nothing silently overwritten", str(d.get("conflicts")))
            row = q("SELECT tags, tag_src, tag_status, brick_class FROM points WHERE name='AHU1_Misc_7'")[0]
            check(row["tag_status"] == "auto" and db.jl(row["tag_src"]).get("speed") == "niagara" and row["brick_class"] == "Speed_Sensor",
                  "Niagara tags resolve a point the rules could not, with provenance", str(dict(row)))
            ok, d = await call(c, "approve_tags", items=[
                {"point": "AHU1_RAT", "action": "edit", "tags": ["return", "air", "temp", "sensor"], "equip": "AHU-1"}])
            check(ok and d["results"][0].get("result") == "approved" and d["results"][0]["brick_class"] == "Return_Air_Temperature_Sensor"
                  and "still_failing" not in d["results"][0], "approve_tags edit resolves the conflict", str(d)[:400])
            ok, d = await call(c, "retag", all_unapproved=True)
            row = q("SELECT tag_status, tag_src FROM points WHERE name='AHU1_RAT'")[0]
            check(row["tag_status"] == "approved" and db.jl(row["tag_src"]).get("return") == "manual",
                  "manual approval survives a re-run of the rules")
            ok, d = await call(c, "tag_coverage")
            check(ok and d["complete"] and d["resolved_pct"] == 100.0 and d["overall"]["review"] == 0,
                  "tag_coverage reports 100% resolved, review queue empty", str(d.get("overall")))
            # sense check: an implausible live value is flagged
            znt = q("SELECT id FROM points WHERE name='VAV2_04_ZNT'")[0]["id"]
            conn.execute("UPDATE current SET value=400 WHERE point_id=?", (znt,))
            ok, d = await call(c, "tag_coverage")
            check(ok and d["overall"]["failing"] == 1 and "plausible" in str(d["unresolved"]), "a zone temp reading 400 °C is flagged", str(d.get("unresolved")))
            await call(c, "read_point", point="VAV2_04_ZNT", live=True)

            print("Exports")
            ok, d = await call(c, "export_model", format="all")
            check(ok and d["coverage"]["complete"] and "_INCOMPLETE" not in d["brick"]["file"], "exports are marked complete at 100%", str(d)[:300])
            check(ok and d["brick"].get("shacl", {}).get("valid") is True, "export_model produces a Brick .ttl that passes SHACL validation",
                  str(d.get("brick", {}).get("shacl"))[:600])
            hs = json.loads(Path(d["haystack"]["file"]).read_text(encoding="utf-8")) if ok else {"rows": []}
            sat = next((r for r in hs["rows"] if r.get("dis") == "AHU1_SAT"), {})
            check(sat.get("discharge") == "m:" and sat.get("equipRef") == "r:e.AHU-1" and sat.get("siteRef", "").startswith("r:s."),
                  "Haystack JSON has markers, equipRef and siteRef", str(sat))
            check(ok and Path(d["csv"]["file"]).read_text(encoding="utf-8-sig").count("\n") == 38, "CSV tag sheet has one row per point")

            print("Drawings to graph")
            extract = {
                "drawing_set": "Sim Controls rev A",
                "entities": [
                    {"kind": "equip", "name": "Boiler-1", "type": "boiler", "sheet": "M-601"},
                    {"kind": "loop", "name": "HW Loop", "type": "hot_water", "sheet": "M-701"},
                    {"kind": "floor", "name": "Level 2", "sheet": "A-102"},
                    {"kind": "equip", "name": "AHU-1", "type": "ahu", "sheet": "M-601", "location": "Level 2"},
                    {"kind": "part", "name": "Supply Fan", "of": "AHU-1", "type": "supply_fan", "sheet": "C-201"},
                    {"kind": "part", "name": "Heating Coil", "of": "AHU-1", "type": "hot_water_coil", "sheet": "C-201"},
                    {"kind": "equip", "name": "VAV-2-01", "type": "vav", "sheet": "M-201", "serves": "Zone 2-01"},
                    {"kind": "equip", "name": "VAV-2-04", "type": "vav", "sheet": "M-201", "serves": ["Zone 2-04"]},
                    {"kind": "controller", "name": "DDC-1", "sheet": "C-101", "attrs": {"address": "MSTP 1:4"}},
                    {"kind": "point", "name": "AHU1_SAT", "of": "AHU-1", "io_type": "AI", "controller": "DDC-1", "sheet": "C-301"},
                    {"kind": "point", "name": "AHU1-SF-Cmd", "of": "AHU-1", "part": "Supply Fan", "io_type": "BO", "sheet": "C-301"},
                    {"kind": "point", "name": "AHU1_SAT_STPT", "of": "AHU-1", "io_type": "AV", "sheet": "C-301"},
                    {"kind": "point", "name": "VAV2_04_ZNT", "of": "VAV-2-04", "io_type": "AI", "sheet": "C-302"},
                ],
                "relations": [
                    {"subject": "Boiler-1", "predicate": "feeds", "object": "HW Loop", "sheet": "M-701"},
                    {"subject": "HW Loop", "predicate": "feeds", "object": "AHU-1", "sheet": "M-701"},
                    {"subject": "AHU-1", "predicate": "feeds", "object": "VAV-2-01", "sheet": "M-301"},
                    {"subject": "VAV-2-04", "predicate": "isFedBy", "object": "AHU-1", "sheet": "M-301"},
                    {"subject": "AHU-1", "predicate": "feeds", "object": "Mystery-9", "sheet": "M-301"},
                ],
            }
            ok, d = await call(c, "load_drawing_extract", extract=extract)
            check(ok and d["points_linked"] == 3 and [u["drawing_point"] for u in d["points_unmatched"]] == ["AHU1_SAT_STPT"]
                  and d["points_unmatched"][0]["candidates"][:1] == ["AHU1_SAT_SP"] and len(d["skipped"]) == 1,
                  "points list loads with sheet refs; exact names link, near-miss goes to review", str(d)[:500])
            check(ok and set(d["equips_matched"]) == {"Boiler-1", "AHU-1", "VAV-2-01", "VAV-2-04"}, "drawing equipment matches the BACnet equips (Boiler-1 = BLR-1)", str(d.get("equips_matched")))
            ok, d = await call(c, "trace", start="Boiler-1")
            check(ok and d["count"] == 0 and "waiting for approve_graph" in d.get("note", ""), "nothing from drawings is used before approval", str(d)[:200])
            ok, d = await call(c, "review_graph")
            check(ok and len(d["unmatched_points"]) == 1 and len(d["proposed_relations"]) >= 9 and all(r["sheet"] for r in d["proposed_relations"]),
                  "review_graph lists proposed items with sheet references", str(d)[:300])
            ok, d = await call(c, "approve_graph", approve_all=True,
                               link_points=[{"entity": "point:AHU-1-SAT-STPT", "point": "AHU1_SAT_SP"}])
            check(ok and d["points_linked"] == 1 and d["still_proposed"] == {"entities": 0, "relations": 0} and not d["errors"],
                  "approve_graph accepts in bulk and links the corrected point", str(d))
            ok, d = await call(c, "trace", start="Boiler-1", direction="downstream")
            got = [n["name"] for n in d["nodes"]] if ok else []
            check(ok and got[:2] == ["HW Loop", "AHU-1"] and set(got[2:]) == {"VAV-2-01", "VAV-2-04", "Zone 2-01", "Zone 2-04"},
                  "'What's affected if Boiler-1 trips?' traces to AHU-1, both VAVs and both zones", str(got))
            zone = next((n for n in d["nodes"] if n["name"] == "Zone 2-04"), {}) if ok else {}
            ahu = next((n for n in d["nodes"] if n["name"] == "AHU-1"), {}) if ok else {}
            check(any(p["point"] == "VAV2_04_ZNT" and p["value"] is not None for p in zone.get("live", []))
                  and any(p["point"] == "AHU1_SAT" for p in ahu.get("live", [])), "trace returns live values for equipment and zones", str(zone)[:300])
            ok, d = await call(c, "trace", start="VAV-2-04", direction="upstream")
            check(ok and [n["name"] for n in d["nodes"]] == ["AHU-1", "HW Loop", "Boiler-1"], "'What feeds VAV-2-04?' traces upstream", str(d)[:300])
            ok, d = await call(c, "get_equip_graph", equip="AHU-1")
            check(ok and {p["name"] for p in d["parts"]} == {"Supply Fan", "Heating Coil"} and len(d["feeds"]) == 2
                  and d["fed_by"][0]["name"] == "HW Loop" and len(d["points"]) == 15 and d["location"][0]["name"] == "Level 2",
                  "get_equip_graph: parts, points, feeds, fed by, location", str(d)[:300])
            ok, d = await call(c, "export_model", format="brick")
            ttl = Path(d["brick"]["file"]).read_text(encoding="utf-8") if ok else ""
            check(ok and d["brick"]["drawing_relations"] >= 9 and "brick:feeds" in ttl and d["brick"]["shacl"]["valid"] is True,
                  "Brick export now carries the feeds/hasPart relations and still passes SHACL", str(d.get("brick"))[:500])

            print("History")
            time.sleep(6)
            ok, d = await call(c, "get_history", point="AHU1_DSP", start="-1h")
            check(ok and d["rollup"] == "raw" and d["samples"] >= 1 and len(d["rows"][0]) == 2, "get_history returns raw samples", str(d)[:300])

            print("Station histories")
            check(wait_for(lambda: q("SELECT COUNT(*) AS n FROM trendlogs WHERE sync_state='ok'")[0]["n"] == 4
                           and q("SELECT COUNT(*) AS n FROM station_history")[0]["n"] >= 397, 40),
                  "the poller found the 4 exported histories and copied their records",
                  str([dict(r) for r in q("SELECT name, sync_state, last_error FROM trendlogs")]))
            ok, d = await call(c, "list_histories")
            by = {h["history"]: h for h in d["histories"]} if ok else {}
            check(ok and d["count"] == 4 and by["AHU1_SAT_History"]["point"] == "AHU1_SAT"
                  and by["AHU1_SAT_History"]["linked_by"] == "the station names the point"
                  and by["/SimJACE/VAV2_01_ZNT"]["point"] == "VAV2_01_ZNT" and by["BLR1_Sts_Trend"]["point"] == "BLR1_Sts"
                  and by["Elec_Meter_kWh"]["point"] is None and by["Elec_Meter_kWh"]["records_copied"] == 60
                  and by["/SimJACE/VAV2_01_ZNT"]["records_copied"] == 97 and by["BLR1_Sts_Trend"]["sync"] == "up to date"
                  and by["AHU1_SAT_History"]["logs"] == "every 900 s" and "clock_warning" not in d,
                  "list_histories shows each history, its point and how much is copied", str(d)[:600])
            ok, d = await call(c, "get_history", point="AHU1_SAT", start="-2d")
            check(ok and d["source"].startswith("station history AHU1_SAT_History") and d["rollup"] == "raw"
                  and 185 <= d["samples"] <= 215 and "poller samples" in d.get("other_source", "") and d["units"] == "°C",
                  "a window that starts before the poller existed is answered from the station's own history", str(d)[:400])
            ok, d = await call(c, "get_history", point="AHU1_SAT", start="-10m")
            check(ok and d["source"] == "poller samples" and "station history" in d.get("other_source", ""),
                  "a recent window is answered from the poller's samples, and the other source is named", str(d)[:300])
            ok, d = await call(c, "get_history", point="AHU1_SAT", start="-2d", source="poller")
            check(ok and d["source"] == "poller samples" and d["samples"] < 60, "source='poller' forces the poller's samples", str(d)[:300])
            ok, d = await call(c, "get_history", point="Elec_Meter_kWh", start="-3d", rollup="hourly")
            check(ok and d["point"] is None and d["source"].startswith("station history Elec_Meter_kWh") and 55 <= d["hours"] <= 61
                  and d["min"] == 48200.0 and d["max"] == 48200.0 + 59 * 37,
                  "a history with no point behind it is read by its own name, rolled up by the hour", str(d)[:300])
            ok, d = await call(c, "get_history", point="VAV2_01_ZNT", start="-30h", source="station", max_rows=500)
            gaps = [r for r in d["rows"] if r[1] is None] if ok else []
            check(ok and d["samples"] == 97 and len(gaps) == 2 and any("log-interrupted" in (r[2] if len(r) > 2 else "") for r in gaps),
                  "gaps the station logged (an interrupted log, an unreadable sample) are shown as gaps", str(gaps))
            ok, d = await call(c, "get_history", point="BLR1_Sts", start="-2d", source="station")
            check(ok and {r[1] for r in d["rows"]} == {0.0, 1.0} and d["samples"] == 40, "a binary history comes back as 0 and 1", str(d)[:300])
            n0 = q("SELECT COUNT(*) AS n FROM station_history WHERE log_id=(SELECT id FROM trendlogs WHERE instance=1)")[0]["n"]
            check(wait_for(lambda: q("SELECT COUNT(*) AS n FROM station_history WHERE log_id=(SELECT id FROM trendlogs WHERE instance=1)")[0]["n"] > n0, 25),
                  "records the station logs later are copied on a following pass")
            dup = q("SELECT COUNT(*) - COUNT(DISTINCT ts) AS d FROM station_history WHERE log_id=(SELECT id FROM trendlogs WHERE instance=1)")[0]["d"]
            check(dup == 0, "no record is stored twice")
            ok, d = await call(c, "link_history", history="Elec_Meter_kWh", point="AHU1_DSP")
            ok2, d2 = await call(c, "get_history", point="AHU1_DSP", start="-3d", source="station", rollup="raw")
            check(ok and d["point"] == "AHU1_DSP" and ok2 and d2["samples"] == 60 and d2["source"].startswith("station history Elec_Meter_kWh"),
                  "link_history ties a history to a point by hand", str(d2)[:300])
            ok, d = await call(c, "link_history", history="TL:4", point="")
            ok2, d2 = await call(c, "get_history", point="AHU1_DSP", start="-3d", source="station")
            check(ok and d["point"] is None and not ok2 and "No station history is linked" in d2, "and unlinks it again", str(d2)[:200])
            ok, d = await call(c, "get_history", point="No_Such_Thing")
            check(not ok and "list_histories" in d, "an unknown name points the user to list_histories", str(d)[:200])
            ok, d = await call(c, "refresh_points")
            check(ok and d["histories"]["found"] == 4 and d["histories"]["linked"] == 3 and d["histories"]["unlinked"] == 1,
                  "refresh_points reports the exported histories too", str(d)[:300])
            ok, d = await call(c, "poller_status")
            check(ok and d["station_histories"] == 4 and d["station_history_rows"] >= 397, "poller_status counts station histories", str(d)[:300])

            print("JACE offline")
            stop(sim)
            t0 = time.time()
            ok, d = await call(c, "read_point", point="AHU1_SAT", live=True)
            took = time.time() - t0
            check(not ok and "No response from the JACE" in d and "Traceback" not in d and took < 15,
                  f"unplugging the JACE gives a clean timeout message, not a hang ({took:.1f} s)", str(d))
            ok, d = await call(c, "propose_override", point="MCP_Test_SP", value="22", reason="offline test")
            check(not ok and "No response" in d, "an override cannot be proposed while the JACE is offline", str(d))
            ok, d = await call(c, "read_point", point="AHU1_SAT")
            check(ok and d["value"] is not None, "last stored values stay readable while offline", str(d))
            check(wait_for(lambda: q("SELECT device_online FROM poller_status")[0]["device_online"] == 0, 20), "poller marks the JACE offline")
            sim = start("sim_jace.py", "--quiet")
            check(wait_for(lambda: q("SELECT device_online FROM poller_status")[0]["device_online"] == 1, 40), "poller recovers when the JACE returns")

        print("Poller without Claude Desktop")
        n0 = q("SELECT COUNT(*) AS n FROM readings")[0]["n"]
        ts0 = q("SELECT MAX(ts) AS t FROM current")[0]["t"]
        time.sleep(13)
        n1 = q("SELECT COUNT(*) AS n FROM readings")[0]["n"]
        ts1 = q("SELECT MAX(ts) AS t FROM current")[0]["t"]
        check(ts1 > ts0 and n1 > n0, f"with the MCP server closed, the poller keeps writing current and readings ({n1 - n0} new rows)")

        print("Poller stopped")
        stop(poller)
        poller = None
        time.sleep(16)
        params = StdioServerParameters(command=PY, args=["server.py"], env=os.environ.copy(), cwd=str(ROOT))
        async with Client(params) as c:
            ok, d = await call(c, "read_point", point="AHU1_SAT", live=True)
            check(not ok and "poller is not running" in d, "live read without the poller gives a clear message", str(d))
            ok, d = await call(c, "list_points", name_filter="SAT")
            check(ok and d["count"] == 2 and "warning" in d, "stored values are still served, with a warning", str(d)[:200])
    finally:
        stop(poller)
        stop(sim)
        conn.close()

    failed = [r for r in RESULTS if not r[0]]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} checks passed")
    for _, name, detail in failed:
        print(f"FAILED: {name}\n        {detail[:700]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

"""End-to-end checks for the vendor bolt-ons and the field tools, through a real MCP client.

The simulator plays a Distech ECLYPSE (vendor ID 364, model ECY-303) serving the plain VAV
points; a tiny local HTTP server plays its REST API. Walks: vendor_info, vendor_guide,
vendor_checks, override_sweep (with an override placed through the tool), snapshot and
compare, network_scan, device_inventory, check_clock, alarm_audit, export_points_list in
three formats, the EDE round trip through import_points_list / compare_points_list, and
vendor_api.

    python tests/e2e_vendors.py
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
os.chdir(ROOT)
if os.name != "nt":
    os.environ["TZ"] = "America/Edmonton"

PY = sys.executable
RESULTS: list[tuple[bool, str]] = []
TMP = Path(tempfile.mkdtemp(prefix="e2e_vendors_"))


def check(ok: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def start(script: str, tag: str, *args: str, env: dict | None = None) -> subprocess.Popen:
    (ROOT / "logs").mkdir(exist_ok=True)
    log = open(ROOT / "logs" / f"e2e_vendors_{tag}.log", "w")
    return subprocess.Popen([PY, script, *args], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                            env=env or os.environ.copy())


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


class FakeEclypse(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        want = "Basic " + base64.b64encode(b"tech:s3cret").decode()
        if self.headers.get("Authorization") != want:
            self.send_response(401)
            self.end_headers()
            return
        if self.path == "/api/rest/v1/info":
            body = {"model": "ECY-303", "firmware": "1.20"}
        elif self.path.startswith("/api/rest/v1/protocols/bacnet/local/objects/analog-value/1/properties"):
            body = {"present-value": 22.0}
        else:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)


CONFIG = """
kind: bacnet
site: {{id: sim-eclypse, name: Simulated ECLYPSE, tz: America/Edmonton}}
paths: {{db: "{db}", exports: "{exports}", audit_log: "{audit}", logs: logs, reports: "{reports}"}}
bacnet:
  local_ip: 127.0.0.1/24
  local_port: 47860
  local_device_instance: 3056201
  jace_address: 127.0.0.1:47862
  jace_device_instance: 364005
  apdu_timeout_ms: 1500
  apdu_retries: 1
poller: {{poll_interval_s: 3, heartbeat_s: 60, object_list_refresh_s: 60, command_check_s: 0.5, rpm_batch: 20}}
histories: {{enabled: false}}
writes:
  enabled: true
  priority: 8
  allowlist:
    VAV3_ZNT_SP: {{min: 15, max: 28}}
vendors:
  enabled: auto
  distech:
    api: {{url: "http://127.0.0.1:{api_port}", user_env: E2E_ECY_USER, password_env: E2E_ECY_PASS, allow_http: true}}
"""


async def main() -> int:
    from mcp import Client, StdioServerParameters

    from niagara_mcp import db
    from niagara_mcp.config import load_config

    srv = HTTPServer(("127.0.0.1", 0), FakeEclypse)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg_path = TMP / "config.yaml"
    cfg_path.write_text(CONFIG.format(db=TMP / "v.db", exports=TMP / "exports", audit=TMP / "audit.log",
                                      reports=TMP / "reports", api_port=srv.server_address[1]), encoding="utf-8")
    env = {**os.environ, "NIAGARA_MCP_CONFIG": str(cfg_path), "E2E_ECY_USER": "tech", "E2E_ECY_PASS": "s3cret"}
    cfg = load_config(cfg_path)
    procs = [start("sim_jace.py", "sim", "--quiet", "--generic", "--port", "47862", "--instance", "364005",
                   "--vendor-id", "364", "--vendor-name", "Distech Controls Inc.", "--model", "ECY-303",
                   "--firmware", "1.20.21000.1", env=env)]
    time.sleep(3)
    procs.append(start("poller.py", "poller", env=env))
    conn = db.connect(cfg.db_path)
    db.init(conn, cfg)
    try:
        end = time.time() + 60
        while time.time() < end and conn.execute("SELECT COUNT(*) AS n FROM current").fetchone()["n"] < 4:
            time.sleep(0.5)
        check(conn.execute("SELECT COUNT(*) AS n FROM current").fetchone()["n"] >= 4, "poller polled the 4 VAV points")
        end = time.time() + 30
        while time.time() < end and conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone() is None:
            time.sleep(0.5)

        params = StdioServerParameters(command=PY, args=["server.py"], env=env, cwd=str(ROOT))
        async with Client(params) as c:
            tools = await c.list_tools()
            names = {t.name for t in (tools.tools if hasattr(tools, "tools") else tools)}
            new = {"vendor_info", "vendor_checks", "vendor_guide", "import_points_list", "compare_points_list",
                   "vendor_api", "override_sweep", "network_scan", "device_inventory", "check_clock", "alarm_audit",
                   "export_points_list", "snapshot_settings", "compare_settings"}
            check(new <= names, f"vendor and field tools listed ({len(names)} tools)", str(new - names))

            print("Vendor bolt-on")
            ok, d = await call(c, "vendor_info")
            act = d.get("active", []) if ok else []
            check(ok and d["device"]["vendor_id"] == 364 and d["device"]["model"] == "ECY-303",
                  "device identity includes the BACnet vendor ID", str(d)[:300])
            check(len(act) == 1 and act[0]["id"] == "distech" and act[0]["product_line"]["name"].startswith("ECLYPSE")
                  and "364" in act[0]["matched_by"], "Distech bolt-on detected by vendor ID, ECLYPSE line", str(act)[:300])
            check(any(a["name"] == "info" for a in act[0].get("api_actions", [])) if act else False,
                  "vendor_info lists the REST actions")
            ok, d = await call(c, "vendor_guide")
            check(ok and {b["id"] for b in d["bolt_ons"]} == {"alc", "delta", "distech", "honeywell", "isma", "jci", "kmc",
                                                            "phoenix", "reliable", "schneider", "siemens", "trane"},
                  "vendor_guide lists the twelve bolt-ons", str(d)[:200])
            ok, d = await call(c, "vendor_guide", vendor="distech")
            check(ok and "Addressing and MS/TP" in d["topics"] and d["overview"], "guide topics and overview", str(d)[:200])
            ok, d = await call(c, "vendor_guide", vendor="Distech", topic="ms/tp")
            check(ok and d["topic"] == "Addressing and MS/TP" and len(d["text"]) > 100, "topic found by part of its name",
                  str(d)[:200])
            ok, d = await call(c, "vendor_guide", vendor="honeywell", topic="Identify")
            check(ok and "4194302" in json.dumps(d), "Honeywell guide carries the IRM factory instance", str(d)[:200])
            ok, d = await call(c, "vendor_guide", vendor="nosuch")
            check(not ok and "distech" in d, "unknown vendor lists the bolt-ons", d)
            ok, d = await call(c, "vendor_checks")
            check(ok and d["bolt_ons"] == ["distech"] and isinstance(d["findings"], list), "vendor_checks runs", str(d)[:300])

            print("Override sweep, snapshot and compare")
            ok, d = await call(c, "override_sweep")
            check(ok and d["summary"]["commandable_points"] == 2 and not d.get("priorities_1_to_7"),
                  "sweep reads both commandable points; nothing at priorities 1-7", str(d)[:400])
            ok, d = await call(c, "snapshot_settings", label="before swap")
            check(ok and d["points"] == 4 and d["identity"].get("vendor_id") == 364, "snapshot saved", str(d)[:300])
            ok, p = await call(c, "propose_override", point="VAV3_ZNT_SP", value=23, reason="e2e vendors")
            ok, d = await call(c, "confirm_override", token=p["token"]) if ok else (False, p)
            check(ok, "override placed through the tool", str(d)[:200])
            ok, d = await call(c, "override_sweep")
            hand = {i["point"]: i for i in d.get("in_hand", [])} if ok else {}
            item = hand.get("VAV3_ZNT_SP", {})
            check(item.get("in_control", {}).get("priority") == 8 and "this tool" in item.get("placed_by", ""),
                  "sweep shows the priority-8 override and that this tool placed it", str(item))
            check(item.get("in_control", {}).get("meaning") == "Manual operator", "priority meaning from ASHRAE 135",
                  str(item))
            ok, d = await call(c, "compare_settings", label="before swap")
            ch = {(x["point"], x["what"]) for x in d.get("values_changed", [])} if ok else set()
            check(("VAV3_ZNT_SP", "slots") in ch, "compare_settings sees the new priority slot", str(d)[:400])
            ok, d = await call(c, "release_override", point="VAV3_ZNT_SP", reason="e2e done")
            check(ok, "override released", str(d)[:200])
            ok, d = await call(c, "compare_settings", label="before swap")
            check(ok and d.get("result", "").startswith("Identical"), "after release the controller matches the snapshot",
                  str(d)[:400])
            ok, d = await call(c, "compare_settings", label="")
            check(ok and d["snapshots"][0]["label"] == "before swap", "snapshots listed", str(d)[:200])
            ok, d = await call(c, "compare_settings", label="nope")
            check(not ok and "No snapshot" in d, "unknown snapshot refused", d)

            print("Network, inventory, clock, alarms")
            ok, d = await call(c, "network_scan", target="127.0.0.1:47862", timeout_s=3)
            dev = (d.get("device_list") or [{}])[0] if ok else {}
            check(ok and dev.get("device_instance") == 364005 and dev.get("bolt_on") == "distech"
                  and dev.get("product_line", "").startswith("ECLYPSE"), "network_scan finds the device and its bolt-on",
                  str(d)[:400])
            check(dev.get("firmware") == "1.20.21000.1", "network_scan reads the device's firmware revision", str(dev))
            t0 = time.time()
            scan = asyncio.create_task(call(c, "network_scan", target="127.0.0.1:47899", timeout_s=8))
            await asyncio.sleep(1.5)
            ok, d = await call(c, "read_point", point="VAV3_ZNT", live=True)
            took = time.time() - t0
            await scan
            check(ok and took < 6.5, f"a live read is not held up by a running scan ({took:.1f} s)", str(d)[:200])
            ok, d = await call(c, "device_inventory")
            st = d.get("station", {}) if ok else {}
            check(st.get("vendor_id") == 364 and st.get("max_apdu") and st.get("segmentation"),
                  "inventory shows vendor ID, max APDU and segmentation", str(d)[:400])
            check(d.get("network_models", [{}])[0].get("model") == "ECY-303", "inventory counts network models", str(d)[:300])
            ok, d = await call(c, "check_clock")
            check(ok and abs(d.get("drift_s", 999)) < 60 and d.get("device_time"), "clock read and compared",
                  str(d)[:300])
            ok, d = await call(c, "alarm_audit", since="-1d")
            check(ok and "alarms" in d and "per_day" in d, "alarm audit runs", str(d)[:200])

            print("Points list export, import and compare")
            files = {}
            for fmt in ("csv", "xlsx", "ede"):
                ok, d = await call(c, "export_points_list", format=fmt)
                files[fmt] = d.get("saved_to") if ok else None
                check(ok and d["points"] == 4 and Path(d["saved_to"]).exists(), f"export_points_list {fmt}", str(d)[:200])
            ok, d = await call(c, "import_points_list", path=files["ede"] or "")
            check(ok and d["imported"] == 4 and d["format"] == "ede", "our own EDE export imports back", str(d)[:300])
            check(ok and d["comparison"]["missing_on_station"] == 0 and d["comparison"]["not_in_list"] == 0,
                  "EDE round trip matches the station exactly", str(d)[:300])
            ok, d = await call(c, "import_points_list", path=files["xlsx"] or "")
            check(ok and d["imported"] == 4, "our xlsx export imports back", str(d)[:300])
            lst = TMP / "spec.csv"
            lst.write_text("Object Name,Object ID,Units,Writable\nVAV3_ZNT,AI:1,degC,no\nVAV3_ZoneSP,AV:1,°C,yes\n"
                           "VAV3_Dmpr,AO:1,%,yes\nVAV3_CO2,AI:9,ppm,no\n", encoding="utf-8")
            ok, d = await call(c, "import_points_list", path=str(lst))
            ok, d = await call(c, "compare_points_list")
            check(ok and d["matched"] == 3 and d["counts"]["missing_on_station"] == 1 and "VAV3_CO2" in
                  d["missing_on_station"][0], "missing point found", str(d)[:400])
            check(any(r.get("expected") == "VAV3_ZoneSP" and r.get("station") == "VAV3_ZNT_SP" for r in d.get("renamed", [])),
                  "renamed object found", str(d.get("renamed")))
            check(d["counts"]["not_in_list"] == 1 and d["counts"]["units_differ"] == 0,
                  "extra station point found; °C/% match BACnet unit names", str(d)[:400])
            ok, d = await call(c, "import_points_list", path=str(TMP / "nope.csv"))
            check(not ok and "No such file" in d, "missing file refused", d)

            print("Vendor web API (read-only)")
            ok, d = await call(c, "vendor_api", vendor="distech")
            check(ok and {"info", "object_properties"} <= {a["name"] for a in d["actions"]}, "actions listed", str(d)[:200])
            ok, d = await call(c, "vendor_api", vendor="distech", action="info")
            check(ok and d["data"]["model"] == "ECY-303" and "note" in d, "REST info read with Basic auth", str(d)[:300])
            ok, d = await call(c, "vendor_api", vendor="distech", action="object_properties",
                               params={"object_type": "analog-value", "instance": 1})
            check(ok and d["data"]["present-value"] == 22.0, "REST object properties", str(d)[:200])
            ok, d = await call(c, "vendor_api", vendor="distech", action="object_properties",
                               params={"object_type": "../../x", "instance": 1})
            check(not ok and "not valid" in d, "path injection in a parameter refused", d)
            ok, d = await call(c, "vendor_api", vendor="distech", action="mstp_ports")
            check(not ok and "404" in d, "a path the firmware lacks gives a clear 404", d)
            ok, d = await call(c, "vendor_api", vendor="distech", action="info", params={"x": 1})
            check(not ok and "Unknown parameter" in d, "unknown parameter refused", d)
            ok, d = await call(c, "vendor_api", vendor="kmc")
            check(not ok and "no web API" in d, "bolt-on without an API says so", d)
            ok, d = await call(c, "vendor_api", vendor="metasys")
            check(ok and d["vendor"].startswith("Johnson Controls") and len(d["actions"]) == 5,
                  "the metasys alias lists the Johnson Controls REST actions", str(d)[:200])
            ok, d = await call(c, "vendor_api", vendor="metasys", action="equipment")
            check(not ok and "No API set up" in d, "Metasys API unconfigured says what to add", d)
            ok, d = await call(c, "vendor_api", vendor="phoenix", action="read_variables", params={"paths": ["A"]})
            check(not ok and "No API set up" in d, "unconfigured API says what to add", d)
    finally:
        for p in procs:
            stop(p)
        srv.shutdown()
        conn.close()
    failed = [n for ok, n in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

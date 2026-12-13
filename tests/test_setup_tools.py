"""Checks for niagara_setup.py (wizard, client registration, doctor).

    python tests/test_setup_tools.py          offline checks (no network)
    python tests/test_setup_tools.py --sim    also run the wizard and doctor against sim_jace.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
CONFIGS = ROOT / "niagara_mcp" / "configs"
os.chdir(ROOT)

from niagara_mcp import db  # noqa: E402
from niagara_mcp import niagara_setup as ns  # noqa: E402
from niagara_mcp.config import ConfigError, load_stations  # noqa: E402

FAILS: list[str] = []
PY = sys.executable


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(*a, **k)
    return rc, buf.getvalue()


def tmpdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="niagara_setup_"))


VALUES = {
    ("site", "id"): "plant-1", ("site", "name"): "Plant: North", ("site", "tz"): "America/Toronto",
    ("bacnet", "local_ip"): "10.0.0.5/24", ("bacnet", "local_port"): 47808,
    ("bacnet", "local_device_instance"): 3056002, ("bacnet", "jace_address"): "10.0.0.20",
    ("bacnet", "jace_device_instance"): 2001, ("energy", "units"): "us", ("energy", "currency"): "USD",
}


def offline_render() -> None:
    print("config template")
    text = ns.render_config((CONFIGS / "config.example.yaml").read_text(encoding="utf-8"), VALUES)
    d = tmpdir()
    (d / "c.yaml").write_text(text, encoding="utf-8")
    cfg = load_stations(d / "c.yaml")["default"]
    check(cfg["site"]["name"] == "Plant: North", "site name with a colon survives", cfg["site"]["name"])
    check(cfg["site"]["tz"] == "America/Toronto" and cfg["site"]["id"] == "plant-1", "site id and tz")
    b = cfg["bacnet"]
    check(b["jace_address"] == "10.0.0.20" and b["jace_device_instance"] == 2001, "station address and instance")
    check(b["local_ip"] == "10.0.0.5/24" and b["local_device_instance"] == 3056002, "local address and instance")
    check(cfg["energy"]["units"] == "us" and cfg["energy"]["currency"] == "USD", "units and currency")
    check("CHANGE ME" not in "\n".join(ln for ln in text.splitlines() if "jace_address:" in ln or "  tz:" in ln),
          "CHANGE ME notes dropped from filled lines")
    check(text.count("#") > 50, "comments kept")
    check("MCP_Test_SP" in cfg.allowlist, "example allowlist kept")
    try:
        ns.render_config("site:\n  id: x\n", {("site", "nope"): 1})
        check(False, "unknown key refused")
    except RuntimeError:
        check(True, "unknown key refused")
    for v, want in (("yes", '"yes"'), ("A B", '"A B"'), ("America/Winnipeg", "America/Winnipeg"), (None, "null"), (5, "5")):
        check(ns.yaml_scalar(v) == want, f"yaml scalar {v!r}", ns.yaml_scalar(v))
    check(ns.slug("Winnipeg General — Tower B") == "winnipeg-general-tower-b", "slug")


def offline_register_json() -> None:
    print("Claude Desktop registration")
    d = tmpdir()
    path = d / "Claude" / "claude_desktop_config.json"
    entry = {"command": "C:\\niagara-mcp\\.venv\\Scripts\\python.exe", "args": ["C:\\niagara-mcp\\server.py"]}
    st, msg = ns.register_json(path, "niagara-bacnet", entry)
    check(st == ns.OK and path.exists(), "creates a missing file", msg)
    check(json.loads(path.read_text())["mcpServers"]["niagara-bacnet"] == entry, "entry written, backslashes intact")
    data = {"mcpServers": {"other": {"command": "node", "args": ["x.js"]}}, "globalShortcut": "Ctrl+Space"}
    path.write_text(json.dumps(data))
    st, msg = ns.register_json(path, "niagara-bacnet", entry)
    after = json.loads(path.read_text())
    check(after["mcpServers"]["other"] == data["mcpServers"]["other"] and after["globalShortcut"] == "Ctrl+Space",
          "other servers and settings kept")
    check(len(list(path.parent.glob("*.bak-*"))) == 1, "backup taken before changing")
    st, msg = ns.register_json(path, "niagara-bacnet", entry)
    check(st == ns.OK and "Already" in msg, "second run changes nothing", msg)
    check(len(list(path.parent.glob("*.bak-*"))) == 1, "no backup when nothing changes")
    entry2 = {**entry, "env": {"NIAGARA_MCP_CONFIG": "C:\\sites\\b.yaml"}}
    st, msg = ns.register_json(path, "niagara-bacnet", entry2)
    check("Updated" in msg and json.loads(path.read_text())["mcpServers"]["niagara-bacnet"] == entry2, "entry updated", msg)
    before = path.read_text()
    st, msg = ns.register_json(path, "niagara-bacnet", entry, dry_run=True)
    check(st == ns.INFO and path.read_text() == before, "dry run writes nothing")
    path.write_text('{"mcpServers": {"a": 1},}')
    bad = path.read_text()
    st, msg = ns.register_json(path, "niagara-bacnet", entry)
    check(st == ns.FAIL and path.read_text() == bad, "invalid JSON refused and left alone", msg)
    path.write_text('{"mcpServers": []}')
    st, _ = ns.register_json(path, "niagara-bacnet", entry)
    check(st == ns.FAIL, "mcpServers that is not an object refused")
    path.write_text("")
    st, _ = ns.register_json(path, "niagara-bacnet", entry)
    check(st == ns.OK and "niagara-bacnet" in json.loads(path.read_text())["mcpServers"], "empty file is filled in")


def offline_register_toml() -> None:
    print("Codex / ChatGPT desktop registration")
    d = tmpdir()
    path = d / ".codex" / "config.toml"
    entry = {"command": "C:\\niagara-mcp\\.venv\\Scripts\\python.exe", "args": ["C:\\niagara-mcp\\server.py"]}
    st, msg = ns.register_toml(path, "niagara-bacnet", entry, "writes")
    cur = tomllib.loads(path.read_text())
    check(st == ns.OK and cur["mcp_servers"]["niagara-bacnet"]["command"] == entry["command"], "creates config.toml", msg)
    check(cur["mcp_servers"]["niagara-bacnet"]["default_tools_approval_mode"] == "writes", "approval mode set")
    path.write_text('model = "gpt-5"\n\n[mcp_servers.context7]\ncommand = "npx"\nargs = ["-y", "@upstash/context7-mcp"]\n\n'
                    '[mcp_servers."niagara-bacnet"]\ncommand = "old"\nargs = []\n\n[mcp_servers."niagara-bacnet".env]\n'
                    'X = "1"\n\n[profiles.fast]\nmodel = "o4-mini"\n')
    st, msg = ns.register_toml(path, "niagara-bacnet", {**entry, "env": {"NIAGARA_MCP_CONFIG": "C:\\b.yaml"}}, "writes")
    cur = tomllib.loads(path.read_text())
    srv = cur["mcp_servers"]["niagara-bacnet"]
    check("Updated" in msg and srv["command"] == entry["command"], "quoted old entry replaced", msg)
    check(srv.get("env") == {"NIAGARA_MCP_CONFIG": "C:\\b.yaml"}, "old env sub-table replaced, not merged", str(srv.get("env")))
    check(cur["model"] == "gpt-5" and "context7" in cur["mcp_servers"] and cur["profiles"]["fast"]["model"] == "o4-mini",
          "everything else kept")
    st, msg = ns.register_toml(path, "niagara-bacnet", {**entry, "env": {"NIAGARA_MCP_CONFIG": "C:\\b.yaml"}}, "writes")
    check("Already" in msg, "second run changes nothing", msg)
    path.write_text("[mcp_servers\n")
    st, _ = ns.register_toml(path, "niagara-bacnet", entry, "writes")
    check(st == ns.FAIL and path.read_text() == "[mcp_servers\n", "invalid TOML refused and left alone")


def offline_entry_and_snippets() -> None:
    print("server entry and snippets")
    e = ns.server_entry(ROOT / "config.yaml")
    check("env" not in e and e["args"] == [str(ROOT / "server.py")], "default config: no env")
    e = ns.server_entry(CONFIGS / "config.sim.yaml")
    check(e.get("env", {}).get("NIAGARA_MCP_CONFIG") == str((CONFIGS / "config.sim.yaml").resolve()), "other config: env set")
    s = ns.snippets("niagara-bacnet", e)
    for needle in ("codex mcp add", "claude mcp add", '"servers"', '"mcpServers"', "--env NIAGARA_MCP_CONFIG="):
        check(needle in s, f"snippet has {needle}")


def make_config(d: Path, jace: str = "127.0.0.1:47809", instance: int = 1001, port: int = 47808) -> Path:
    vals = dict(VALUES)
    vals[("bacnet", "local_ip")] = "127.0.0.1/24"
    vals[("bacnet", "jace_address")] = jace
    vals[("bacnet", "jace_device_instance")] = instance
    vals[("bacnet", "local_port")] = port
    text = ns.render_config((CONFIGS / "config.example.yaml").read_text(encoding="utf-8"), vals)
    text += f"\npaths:\n  db: {json.dumps(str(d / 't.db'))}\n  audit_log: {json.dumps(str(d / 'audit.log'))}\n" \
            f"  exports: {json.dumps(str(d / 'exports'))}\n  logs: {json.dumps(str(d / 'logs'))}\n" \
            f"  reports: {json.dumps(str(d / 'reports'))}\n"
    p = d / "c.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def doctor_rows(cfg: Path, *extra: str) -> tuple[int, list[dict]]:
    rc, out = quiet(ns.main, ["doctor", "--config", str(cfg), "--json", *extra])
    return rc, json.loads(out)


def row(rows: list[dict], name: str) -> dict:
    return next((r for r in rows if r["check"].endswith(name)), {"status": "missing", "detail": ""})


def offline_doctor() -> None:
    print("doctor (offline)")
    d = tmpdir()
    cfg_path = make_config(d)
    old_home = os.environ.get("HOME"), os.environ.get("APPDATA"), os.environ.get("XDG_CONFIG_HOME")
    home = d / "home"
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)
    os.environ["APPDATA"] = str(home / "AppData" / "Roaming")
    os.environ["XDG_CONFIG_HOME"] = str(home / ".config")
    os.environ["CODEX_HOME"] = str(home / ".codex")
    try:
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(rc == 1 and row(rows, "Poller")["status"] == "FAIL", "no poller yet: FAIL, exit 1")
        check(row(rows, "Config")["status"] == "OK", "config OK")
        check(row(rows, "Claude Desktop")["status"] == "INFO", "Claude Desktop absent is only INFO")

        cfg = load_stations(cfg_path)["default"]
        with contextlib.closing(db.connect(cfg.db_path)) as conn:
            db.init(conn, cfg)
            conn.execute("UPDATE poller_status SET pid=4242, heartbeat_ts=?, points_polled=37, device_online=1 WHERE id=1",
                         (db.now(),))
            conn.execute("INSERT INTO points(object_type, instance, name) VALUES ('analog-value', 1, 'MCP_Test_SP')")
            conn.commit()
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(row(rows, "Poller")["status"] == "OK" and "pid 4242" in row(rows, "Poller")["detail"], "fresh heartbeat: poller OK")
        al = row(rows, "Write allowlist")
        check(al["status"] == "WARN" and "MCP_Test_Cmd" in al["detail"] and "MCP_Test_SP" not in al["detail"],
              "allowlist names the station does not export", al["detail"])
        check(row(rows, "Health points")["status"] == "WARN", "missing health points warned")
        check(rc == 0, "only warnings: exit 0")
        with contextlib.closing(db.connect(cfg.db_path)) as conn:
            conn.execute("UPDATE poller_status SET heartbeat_ts=? WHERE id=1", (db.now() - 7200,))
            conn.commit()
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(row(rows, "Poller")["status"] == "FAIL" and "stopped" in row(rows, "Poller")["detail"], "stale heartbeat: FAIL")

        desk = ns.claude_desktop_paths()[0]
        desk.parent.mkdir(parents=True)
        desk.write_text(json.dumps({"mcpServers": {}}))
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(row(rows, "Claude Desktop")["status"] == "WARN", "installed but not registered: WARN")
        quiet(ns.main, ["register", "--config", str(cfg_path)])
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(row(rows, "Claude Desktop")["status"] == "OK", "after register: OK", row(rows, "Claude Desktop")["detail"])
        rc, rows = doctor_rows(make_config(tmpdir()), "--offline")
        check(row(rows, "Claude Desktop")["status"] == "WARN", "registered with another config: WARN")
        data = json.loads(desk.read_text())
        data["mcpServers"]["niagara-bacnet"]["command"] = str(d / "gone" / "python.exe")
        desk.write_text(json.dumps(data))
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(row(rows, "Claude Desktop")["status"] == "FAIL", "missing Python in the entry: FAIL")

        (cfg_path.parent / "broken.yaml").write_text("site: [unclosed\n")
        rc, rows = doctor_rows(cfg_path.parent / "broken.yaml", "--offline")
        check(rc == 1 and row(rows, "Config")["status"] == "FAIL", "YAML syntax error reported, not raised")
        rc, out = quiet(ns.main, ["register", "--client", "print"])
        check(rc == 0 and "codex mcp add" in out, "register --client print")
        rc, out = quiet(ns.main, ["register", "--client", "codex", "--config", str(cfg_path)])
        check(rc == 0 and (home / ".codex" / "config.toml").exists(), "register --client codex")
        rc, rows = doctor_rows(cfg_path, "--offline")
        check(row(rows, "Codex / ChatGPT desktop")["status"] == "OK", "doctor sees the Codex entry")
    finally:
        for k, v in zip(("HOME", "APPDATA", "XDG_CONFIG_HOME"), old_home, strict=True):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        os.environ.pop("CODEX_HOME", None)


# ---------------------------------------------------------------- simulator
def start(script: str, *args: str, env: dict | None = None) -> subprocess.Popen:
    return subprocess.Popen([PY, script, *args], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                            env=env or os.environ.copy())


def stop(proc: subprocess.Popen | None) -> None:
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()


def sim_checks() -> None:
    print("wizard and doctor against sim_jace.py")
    d = tmpdir()
    sim = start("sim_jace.py", "--quiet")
    poller = None
    try:
        time.sleep(4)
        env = {**os.environ, "HOME": str(d / "home"), "APPDATA": str(d / "home"), "XDG_CONFIG_HOME": str(d / "home" / ".config")}
        target = d / "wiz.yaml"
        out = subprocess.run([PY, "niagara_setup.py", "init", "--config", str(target), "--local-ip", "127.0.0.1",
                              "--scan", "127.0.0.1:47809", "--yes", "--no-register", "--no-doctor", "--site-name", "Sim Plant"],
                             cwd=ROOT, capture_output=True, text=True, timeout=120, env=env)
        check(out.returncode == 0, "wizard exits 0", out.stdout[-400:] + out.stderr[-400:])
        check("looks like a JACE" in out.stdout and "instance 1001" in out.stdout, "wizard finds and labels the JACE")
        try:
            cfg = load_stations(target)["default"]
            check(cfg["bacnet"]["jace_address"] == "127.0.0.1:47809" and cfg["bacnet"]["jace_device_instance"] == 1001,
                  "wizard config points at the simulator")
            check(cfg["site"]["name"] == "Sim Plant" and cfg["site"]["id"] == "sim-plant", "wizard site name and id")
        except (ConfigError, OSError) as exc:
            check(False, "wizard config loads", str(exc))
        out2 = subprocess.run([PY, "niagara_setup.py", "init", "--config", str(target), "--yes", "--no-scan",
                               "--jace", "127.0.0.1:47809", "--jace-instance", "1001", "--no-register", "--no-doctor"],
                              cwd=ROOT, capture_output=True, text=True, timeout=60, env=env)
        check("Kept the existing config" in out2.stdout, "existing config kept without --force")

        doc_dir = d / "doc"
        doc_dir.mkdir()
        cfg_path = make_config(doc_dir)
        rc, rows = doctor_rows(cfg_path)
        st = row(rows, "Station answers")
        check(st["status"] == "OK" and "instance 1001" in st["detail"] and "SimJACE" in st["detail"], "doctor reaches the station",
              st["detail"])
        check(row(rows, "Exported points")["status"] == "OK", "doctor counts exported points")
        rc, rows = doctor_rows(make_config(tmpdir(), instance=999))
        st = row(rows, "Station answers")
        check(st["status"] == "FAIL" and "1001" in st["detail"] and "jace_device_instance" in st["fix"],
              "wrong instance: says which instance answered", st["detail"])
        rc, rows = doctor_rows(make_config(tmpdir(), jace="127.0.0.1:47899"))
        check(row(rows, "Station answers")["status"] == "FAIL", "nothing at the address: FAIL")

        penv = {**os.environ, "NIAGARA_MCP_CONFIG": str(cfg_path)}
        poller = start("poller.py", env=penv)
        ok = False
        for _ in range(40):
            time.sleep(1)
            rc, rows = doctor_rows(cfg_path)
            if row(rows, "Poller")["status"] == "OK":
                ok = True
                break
        check(ok, "doctor sees the running poller", row(rows, "Poller")["detail"])
        check(row(rows, "Station answers")["status"] == "OK", "live check works while the poller holds 47808")
        check(not any(r["check"].startswith("UDP") for r in rows), "port check skipped while the poller runs")
    finally:
        stop(poller)
        stop(sim)


if __name__ == "__main__":
    offline_render()
    offline_register_json()
    offline_register_toml()
    offline_entry_and_snippets()
    offline_doctor()
    if "--sim" in sys.argv:
        sim_checks()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {', '.join(FAILS)}")
        sys.exit(1)
    print("ALL PASSED")

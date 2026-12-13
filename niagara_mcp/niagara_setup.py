"""Setup helpers: first-run wizard, AI-client registration and a health check.

    niagara-mcp-setup init        find the JACE on the network and write config.yaml
    niagara-mcp-setup register    add this server to Claude Desktop (or Codex / ChatGPT desktop)
    niagara-mcp-setup doctor      check every layer and say how to fix what is wrong

Run "niagara-mcp-setup <command> --help" for the options of each command. In a git clone the same thing
is "python niagara_setup.py <command>"; setup.bat / setup.sh run init for you the first time.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import copy
import datetime as _dt
import glob
import json
import os
import re
import shutil
import socket
import sqlite3
import sys
from pathlib import Path
from typing import Any

from . import paths

SERVER_NAME = "niagara-bacnet"
DEFAULT_LOCAL_INSTANCE = 3056001
DOCTOR_PORT = 47811  # live checks use their own UDP port, so they run while the poller holds 47808

OK, WARN, FAIL, INFO = "OK", "WARN", "FAIL", "INFO"


# ====================================================================== shared helpers
def venv_python() -> Path:
    """The git clone's own .venv Python if it has one, else the Python running this."""
    if paths.in_checkout():
        win = paths.CHECKOUT_ROOT / ".venv" / "Scripts" / "python.exe"
        nix = paths.CHECKOUT_ROOT / ".venv" / "bin" / "python"
        if win.exists():
            return win
        if nix.exists():
            return nix
    return Path(sys.executable)


def default_config_path() -> Path:
    return paths.default_config_path()


def setup_cmd(sub: str) -> str:
    """How to run a setup command: 'python niagara_setup.py x' in a git clone, 'niagara-mcp-setup x' installed."""
    return f"python niagara_setup.py {sub}" if paths.in_checkout() else f"niagara-mcp-setup {sub}"


def stamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def backup(path: Path) -> Path:
    dest = path.with_name(f"{path.name}.bak-{stamp()}")
    shutil.copy2(path, dest)
    return dest


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def ask(prompt: str, default: str = "", *, assume: bool = False) -> str:
    """input() with a default. With assume=True (--yes) the default is taken without asking."""
    if assume:
        return default
    shown = f" [{default}]" if default else ""
    try:
        reply = input(f"{prompt}{shown}: ").strip()
    except EOFError:
        reply = ""
    return reply or default


def ask_yes(prompt: str, default: bool = True, *, assume: bool = False) -> bool:
    if assume:
        return default
    reply = ask(prompt + (" (Y/n)" if default else " (y/N)"), "", assume=False).lower()
    return default if not reply else reply.startswith("y")


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40] or "site"


def local_ipv4s() -> list[str]:
    """IPv4 addresses of this machine, the one with the default route first."""
    found: list[str] = []
    with contextlib.suppress(OSError):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 47808))  # TEST-NET address: nothing is sent, it only picks a route
            found.append(s.getsockname()[0])
        finally:
            s.close()
    with contextlib.suppress(OSError):
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    out: list[str] = []
    for ip in found:
        if ip not in out and not ip.startswith("127."):
            out.append(ip)
    return out


def port_free(ip: str, port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind((ip, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


# ====================================================================== init (wizard)
NOTES = {
    ("bacnet", "local_ip"): "# this computer's address facing the station, or auto",
    ("bacnet", "jace_address"): "# found by the setup wizard (init)",
    ("energy", "currency"): "# any three-letter code (CAD, USD, ...)",
}


def render_config(template: str, values: dict[tuple[str, str], Any]) -> str:
    """Set top-level-section keys in the example config, keeping its comments.

    values maps (section, key) -> new value. Only uncommented two-space-indented keys
    directly under a top-level section are touched; "CHANGE ME" notes on them are dropped.
    """
    out: list[str] = []
    section = ""
    done: set[tuple[str, str]] = set()
    for line in template.splitlines():
        top = re.match(r"^([A-Za-z_][\w-]*):\s*(#.*)?$", line)
        if top:
            section = top.group(1)
        m = re.match(r"^(  )([A-Za-z_][\w-]*):(\s*)([^#]*?)(\s*)(#.*)?$", line)
        if m and (section, m.group(2)) in values:
            key = (section, m.group(2))
            new = values[key]
            text = yaml_scalar(new)
            comment = NOTES.get(key) or m.group(6) or ""
            comment = re.sub(r"CHANGE ME(:\s*|\s*)", "", comment).rstrip()
            if comment.strip() == "#":
                comment = ""
            body = f"  {m.group(2)}: {text}"
            if comment:
                body = body.ljust(38) + " " + comment
            out.append(body)
            done.add(key)
            continue
        out.append(line)
    missing = set(values) - done
    if missing:
        raise RuntimeError(f"config template has no line for {sorted(missing)}")
    return "\n".join(out) + "\n"


def yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if re.fullmatch(r"[A-Za-z0-9_./:-]+", text) and text.lower() not in ("yes", "no", "on", "off", "null", "true", "false"):
        return text
    return json.dumps(text)


async def scan(local_ip: str, port: int, target: str | None, timeout: float) -> list[dict]:
    """Who-Is from local_ip:port and describe every device that answers."""
    from .bacnet_client import BacnetClient
    from .config import DEFAULTS, Config, _deep_merge

    data = _deep_merge(DEFAULTS, {"bacnet": {
        "local_ip": local_ip, "local_port": port, "jace_address": target or local_ip,
        "local_device_instance": DEFAULT_LOCAL_INSTANCE + 900, "apdu_timeout_ms": 2000, "apdu_retries": 0}})
    client = BacnetClient(Config(data, paths.home() / "config.yaml"), local_port=port)
    await client.start()
    try:
        return await client.discover(target, timeout=timeout)
    finally:
        await client.stop()


def looks_like_jace(dev: dict) -> bool:
    text = " ".join(str(dev.get(k, "")) for k in ("vendor", "model", "name")).lower()
    return any(w in text for w in ("tridium", "niagara", "jace", "honeywell", "vykon", "distech", "webs"))


def cmd_init(args: argparse.Namespace) -> int:
    from zoneinfo import ZoneInfo

    from .config import ConfigError, load_stations

    yes = args.yes
    target_path = Path(args.config).resolve() if args.config else default_config_path()
    print(f"niagara-mcp setup: this writes {target_path}\n")

    if target_path.exists():
        if not (args.force or ask_yes(f"{target_path.name} already exists. Replace it (a backup is kept)?", False,
                                      assume=yes)):
            print("Kept the existing config.")
            return _after_init(args, target_path)
    # ---- this computer's address on the JACE network
    ips = local_ipv4s()
    local_ip = args.local_ip
    if not local_ip:
        if not ips:
            print("Could not find a network address on this computer. Connect it to the JACE network and run again.")
            return 1
        if len(ips) == 1 or yes:
            local_ip = ips[0]
        else:
            print("This computer has more than one network address. Which one faces the JACE?")
            for i, ip in enumerate(ips, 1):
                print(f"  {i}. {ip}")
            pick = ask("Number or address", "1")
            local_ip = ips[int(pick) - 1] if pick.isdigit() and 0 < int(pick) <= len(ips) else pick
    local_ip = local_ip.split("/")[0]
    prefix = args.prefix or 24
    print(f"Using {local_ip}/{prefix} on this computer.")

    # ---- find devices
    port = 47808
    target = args.scan
    if not port_free(local_ip, 47808):
        port = 47810
        print("\nUDP 47808 is in use on this computer (Workbench BACnet, YABE or a running poller).")
        print("Most devices answer a network-wide search on 47808 only, so close that program for the")
        print("search, or type the JACE's IP address below to ask it directly.")
        if not target and not yes:
            if ask_yes("Closed it? Search again on 47808", True):
                if port_free(local_ip, 47808):
                    port = 47808
    devices: list[dict] = []
    if not args.no_scan:
        where = target or "the whole network"
        print(f"\nSearching {where} for BACnet devices (about {args.timeout:g} s) ...")
        try:
            devices = asyncio.run(scan(local_ip, port, target, args.timeout))
        except Exception as exc:  # BacnetError and anything the stack raises
            print(f"  Search failed: {getattr(exc, 'message', exc)}")
    if devices:
        print(f"\nFound {len(devices)} device(s):")
        for i, d in enumerate(devices, 1):
            desc = " / ".join(str(d[k]) for k in ("name", "vendor", "model", "software") if d.get(k))
            star = "  <- looks like a JACE" if looks_like_jace(d) else ""
            print(f"  {i:>2}. {d['address']:<22} instance {d['device_instance']:<8} {desc}{star}")
    elif not args.no_scan:
        print("  No device answered. A JACE on another subnet does not hear the search; type its address.")

    # ---- choose the station
    chosen: dict | None = None
    if args.jace:
        addr = args.jace
        chosen = next((d for d in devices if d["address"] == addr or d["address"].split(":")[0] == addr), None)
        if chosen is None:
            chosen = {"address": addr, "device_instance": args.jace_instance}
    elif devices:
        guess = next((i for i, d in enumerate(devices, 1) if looks_like_jace(d)), 1)
        pick = ask("Which one is the station? Number, or an IP address", str(guess), assume=yes)
        if pick.isdigit() and 0 < int(pick) <= len(devices):
            chosen = devices[int(pick) - 1]
        else:
            chosen = next((d for d in devices if d["address"].split(":")[0] == pick), {"address": pick})
    else:
        if yes:
            print("No station found and none given (--jace).")
            return 1
        addr = ask("JACE IP address (add :port if it is not 47808)")
        if not addr:
            print("No address given; nothing written.")
            return 1
        chosen = {"address": addr}
    jace_addr = str(chosen["address"])
    if jace_addr.endswith(":47808"):
        jace_addr = jace_addr[: -len(":47808")]
    instance = chosen.get("device_instance") or args.jace_instance
    if instance is None:
        reply = ask("Its BACnet device instance (Workbench: Local Device > Object Id; blank to look it up)", "")
        instance = int(reply) if reply.isdigit() else None
    if instance is None and not args.no_scan:
        found = []
        with contextlib.suppress(Exception):
            found = asyncio.run(scan(local_ip, 47810 if port == 47808 else port, jace_addr, args.timeout))
        if found:
            instance = found[0]["device_instance"]
            chosen.update(found[0])
            print(f"  {jace_addr} answered as instance {instance}.")
    if instance is None:
        print("Could not learn the device instance. Find it in Workbench (Local Device > Object Id) and pass --jace-instance.")
        return 1

    # ---- our own instance must not clash with anything on the network
    taken = {int(d["device_instance"]) for d in devices}
    ours = DEFAULT_LOCAL_INSTANCE
    while ours in taken:
        ours += 1

    # ---- site
    default_name = args.site_name or (str(chosen.get("name")) if chosen.get("name") else "My Site")
    site_name = ask("Site name", default_name, assume=yes)
    site_id = slug(args.site_id or ask("Short site id", slug(site_name), assume=yes))
    tz = args.tz or ask("Station time zone (IANA name)", "America/Winnipeg", assume=yes)
    while True:
        try:
            ZoneInfo(tz)
            break
        except Exception:
            if yes:
                print(f"Unknown time zone {tz!r}.")
                return 1
            tz = ask(f"{tz!r} is not a time zone name. Try e.g. America/Toronto", "America/Winnipeg")
    units = (args.units or ask("Energy units: metric or us", "metric", assume=yes)).lower()
    if units not in ("metric", "us"):
        units = "metric"
    currency = (args.currency or ask("Currency", "USD" if units == "us" else "CAD", assume=yes)).upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        currency = "CAD"

    values = {
        ("site", "id"): site_id,
        ("site", "name"): site_name,
        ("site", "tz"): tz,
        ("bacnet", "local_ip"): f"{local_ip}/{prefix}" if args.local_ip or len(ips) > 1 else "auto",
        ("bacnet", "local_port"): 47808,
        ("bacnet", "local_device_instance"): ours,
        ("bacnet", "jace_address"): jace_addr,
        ("bacnet", "jace_device_instance"): int(instance),
        ("energy", "units"): units,
        ("energy", "currency"): currency,
    }
    template = paths.read_bundled("config.example.yaml")
    text = render_config(template, values)
    if target_path.exists():
        print(f"Backed up the old config to {backup(target_path).name}")
    write_atomic(target_path, text)
    try:
        load_stations(target_path)
    except ConfigError as exc:
        print(f"The new config does not load: {exc}")
        return 1
    print(f"\nWrote {target_path}")
    print(f"  station {jace_addr} (instance {instance}), this computer {local_ip} as instance {ours}")
    print("  Writes are limited to the test points in writes.allowlist until you add your own.")
    return _after_init(args, target_path)


def _after_init(args: argparse.Namespace, cfg_path: Path) -> int:
    yes = args.yes
    do_register = args.register if yes else (not args.no_register and ask_yes("\nAdd this server to Claude Desktop now?", True))
    if do_register and not args.no_register:
        reg = argparse.Namespace(client="claude-desktop", path=None, name=SERVER_NAME, config=str(cfg_path),
                                 dry_run=False, approval="writes")
        cmd_register(reg)
    if args.no_doctor:
        return 0
    print("\nChecking everything ...")
    doc = argparse.Namespace(config=str(cfg_path), station=None, offline=args.no_scan, json=False)
    return cmd_doctor(doc)


# ====================================================================== register
def console_script(name: str) -> Path | None:
    """The installed console script `name` next to the running Python, if there is one."""
    bindir = Path(sys.executable).parent
    for cand in (bindir / f"{name}.exe", bindir / name):
        if cand.exists():
            return cand
    return None


def server_entry(cfg_path: Path | None) -> dict:
    """The Claude Desktop entry that starts this server.

    In a git clone it is the clone's Python running its server.py (the long-standing form). When installed
    from PyPI it is the niagara-mcp command, with NIAGARA_MCP_HOME / NIAGARA_MCP_CONFIG set only if they
    were needed to find the same files again.
    """
    env: dict[str, str] = {}
    if paths.in_checkout():
        entry: dict[str, Any] = {"command": str(venv_python()), "args": [str(paths.CHECKOUT_ROOT / "server.py")]}
    else:
        script = console_script("niagara-mcp")
        entry = ({"command": str(script), "args": []} if script
                 else {"command": str(Path(sys.executable)), "args": ["-m", "niagara_mcp"]})
        if os.environ.get(paths.ENV_HOME):
            env[paths.ENV_HOME] = str(paths.home())
    if cfg_path is not None and cfg_path.resolve() != (paths.home() / "config.yaml").resolve():
        env["NIAGARA_MCP_CONFIG"] = str(cfg_path.resolve())
    if env:
        entry["env"] = env
    return entry


def claude_desktop_paths() -> list[Path]:
    """Where Claude Desktop keeps its config on this OS, existing files first."""
    home = Path.home()
    cands: list[Path] = []
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        if appdata:
            cands.append(Path(appdata) / "Claude" / "claude_desktop_config.json")
        local = os.environ.get("LOCALAPPDATA")
        if local:  # Microsoft Store (MSIX) install keeps a redirected copy
            for p in glob.glob(str(Path(local) / "Packages" / "Claude_*" / "LocalCache" / "Roaming" / "Claude")):
                cands.append(Path(p) / "claude_desktop_config.json")
    elif sys.platform == "darwin":
        cands.append(home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json")
    else:
        cands.append(Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "Claude" / "claude_desktop_config.json")
    return sorted(cands, key=lambda p: (not p.exists(), not p.parent.exists()))


def codex_config_path() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"


def register_json(path: Path, name: str, entry: dict, dry_run: bool = False) -> tuple[str, str]:
    """Add or update mcpServers[name] in a Claude Desktop style JSON file. Returns (status, message)."""
    data: dict = {}
    if path.exists():
        raw = path.read_text(encoding="utf-8").strip()
        if raw:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                return FAIL, (f"{path} is not valid JSON ({exc.msg} at line {exc.lineno}). Fix it by hand; "
                              "nothing was changed.")
        if not isinstance(data, dict):
            return FAIL, f"{path} does not hold a JSON object; nothing was changed."
    servers = data.get("mcpServers")
    if servers is not None and not isinstance(servers, dict):
        return FAIL, f"mcpServers in {path} is not an object; nothing was changed."
    servers = dict(servers or {})
    old = servers.get(name)
    if old == entry:
        return OK, f"Already registered in {path}"
    servers[name] = entry
    new = copy.deepcopy(data)
    new["mcpServers"] = servers
    if dry_run:
        return INFO, f"Would write to {path}:\n{json.dumps({'mcpServers': {name: entry}}, indent=2)}"
    note = ""
    if path.exists():
        note = f" (backup: {backup(path).name})"
    write_atomic(path, json.dumps(new, indent=2) + "\n")
    verb = "Updated" if old is not None else "Added"
    return OK, f"{verb} {name!r} in {path}{note}"


def _toml_str(s: str) -> str:
    return json.dumps(s)  # a JSON string is a valid TOML basic string


def toml_block(name: str, entry: dict, approval: str | None) -> str:
    key = name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else _toml_str(name)
    lines = [f"[mcp_servers.{key}]", f"command = {_toml_str(entry['command'])}",
             "args = [" + ", ".join(_toml_str(a) for a in entry["args"]) + "]"]
    if approval:
        lines.append(f"default_tools_approval_mode = {_toml_str(approval)}")
    if entry.get("env"):
        lines.append("")
        lines.append(f"[mcp_servers.{key}.env]")
        for k, v in entry["env"].items():
            lines.append(f"{k} = {_toml_str(v)}")
    return "\n".join(lines) + "\n"


def _strip_toml_server(text: str, name: str) -> tuple[str, bool]:
    """Remove [mcp_servers.<name>] and its sub-tables from TOML text."""
    q = re.escape(name)
    head = re.compile(rf'^\s*\[\s*mcp_servers\s*\.\s*(?:{q}|"{q}"|\'{q}\')\s*(\.[^\]]*)?\]\s*(#.*)?$')
    any_head = re.compile(r"^\s*\[")
    out: list[str] = []
    skipping = removed = False
    for line in text.splitlines():
        if any_head.match(line):
            skipping = bool(head.match(line))
            removed = removed or skipping
        if not skipping:
            out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return ("\n".join(out) + "\n") if out else "", removed


def register_toml(path: Path, name: str, entry: dict, approval: str | None, dry_run: bool = False) -> tuple[str, str]:
    import tomllib

    text = path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        current = tomllib.loads(text) if text else {}
    except tomllib.TOMLDecodeError as exc:
        return FAIL, f"{path} is not valid TOML ({exc}). Fix it by hand; nothing was changed."
    old = (current.get("mcp_servers") or {}).get(name)
    want = {"command": entry["command"], "args": entry["args"]}
    if approval:
        want["default_tools_approval_mode"] = approval
    if entry.get("env"):
        want["env"] = entry["env"]
    if old == want:
        return OK, f"Already registered in {path}"
    block = toml_block(name, entry, approval)
    if dry_run:
        return INFO, f"Would write to {path}:\n{block}"
    base, _ = _strip_toml_server(text, name)
    new = (base + "\n" if base else "") + block
    tomllib.loads(new)  # never write a file Codex cannot read
    note = f" (backup: {backup(path).name})" if path.exists() else ""
    write_atomic(path, new)
    return OK, f"{'Updated' if old else 'Added'} {name!r} in {path}{note}"


def snippets(name: str, entry: dict) -> str:
    cmd = " ".join(f'"{p}"' if " " in p else p for p in [entry["command"], *entry["args"]])
    env = "".join(f" --env {k}={v}" for k, v in (entry.get("env") or {}).items())
    vscode = {"servers": {name: {"type": "stdio", **entry}}}
    return "\n".join([
        "Claude Desktop, Cursor, Windsurf, Cline and most other clients (mcpServers JSON):",
        json.dumps({"mcpServers": {name: entry}}, indent=2),
        "",
        "VS Code (.vscode/mcp.json, or MCP: Add Server):",
        json.dumps(vscode, indent=2),
        "",
        "Claude Code:",
        f"  claude mcp add --scope user{env} {name} -- {cmd}",
        "",
        "Codex CLI, ChatGPT desktop and the Codex IDE extension (~/.codex/config.toml):",
        f"  codex mcp add{env} {name} -- {cmd}",
        "",
        "Gemini CLI (~/.gemini/settings.json) uses the same mcpServers JSON as above.",
    ])


def cmd_register(args: argparse.Namespace) -> int:
    cfg_path = Path(args.config).resolve() if args.config else default_config_path()
    entry = server_entry(cfg_path)
    name = args.name or SERVER_NAME
    client = args.client
    if client == "print":
        print(snippets(name, entry))
        return 0
    if client == "claude-desktop":
        targets = [Path(args.path)] if args.path else claude_desktop_paths()
        target = targets[0] if targets else None
        if target is None or (not target.exists() and not target.parent.exists() and not args.path):
            print("Claude Desktop does not seem to be installed for this user (no Claude settings folder).")
            print("Install it from claude.ai/download and run this again, or pass --path to the config file.")
            return 1
        status, msg = register_json(target, name, entry, args.dry_run)
    elif client == "codex":
        status, msg = register_toml(Path(args.path) if args.path else codex_config_path(), name, entry,
                                    args.approval or None, args.dry_run)
    else:
        print(f"Unknown client {client!r}")
        return 2
    print(msg)
    if status == OK and not args.dry_run and "Already" not in msg:
        if client == "claude-desktop":
            print("Quit Claude Desktop fully (system tray > Quit) and open it again to load the server.")
            print("Leave confirm_override and the other write tools on 'ask every time'.")
        else:
            print("Restart ChatGPT desktop / Codex. Read-only tools run freely; tools that change anything ask first.")
    return 0 if status in (OK, INFO) else 1


# ====================================================================== doctor
class Report:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, status: str, what: str, detail: str = "", fix: str = "") -> None:
        self.rows.append({"status": status, "check": what, "detail": detail, "fix": fix})

    @property
    def failed(self) -> bool:
        return any(r["status"] == FAIL for r in self.rows)

    def print(self) -> None:
        for r in self.rows:
            line = f"  {r['status']:<4}  {r['check']}"
            if r["detail"]:
                line += f": {r['detail']}"
            print(line)
            if r["fix"] and r["status"] in (WARN, FAIL):
                print(f"        Fix: {r['fix']}")
        n = {s: sum(r["status"] == s for r in self.rows) for s in (OK, WARN, FAIL)}
        print(f"\n{n[OK]} OK, {n[WARN]} warning(s), {n[FAIL]} problem(s)")


def _age(seconds: float) -> str:
    if seconds < 120:
        return f"{seconds:.0f} s"
    if seconds < 7200:
        return f"{seconds / 60:.0f} min"
    if seconds < 172800:
        return f"{seconds / 3600:.1f} h"
    return f"{seconds / 86400:.0f} days"


def check_environment(rep: Report) -> bool:
    v = sys.version_info
    rep.add(OK if v >= (3, 11) else FAIL, "Python", f"{v.major}.{v.minor}.{v.micro}",
            "install Python 3.11 or newer and run setup again")
    venv = paths.CHECKOUT_ROOT / ".venv"
    if paths.in_checkout() and venv.exists() and Path(sys.prefix).resolve() != venv.resolve():
        rep.add(WARN, "Python environment", f"running {sys.executable}, not the project's .venv",
                f"run doctor with {venv_python()}")
    rep.add(INFO, "Home folder", f"{paths.home()} (config, data, logs, reports; set NIAGARA_MCP_HOME to change)")
    missing = []
    for mod in ("yaml", "mcp", "bacpypes3", "BAC0"):
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    rep.add(OK if not missing else FAIL, "Packages", "all installed" if not missing else f"missing {', '.join(missing)}",
            "run setup.bat (or: .venv\\Scripts\\python.exe -m pip install -r requirements.txt), "
            "or reinstall with: pip install --upgrade niagara-mcp")
    return not missing


def check_station(rep: Report, cfg: Any, index: int, offline: bool) -> None:
    from zoneinfo import ZoneInfo

    from . import db

    label = f"[{cfg.station}] " if cfg.station != "default" else ""
    tz = cfg["site"].get("tz")
    try:
        ZoneInfo(str(tz))
        rep.add(OK, f"{label}Time zone", str(tz))
    except Exception:
        rep.add(FAIL, f"{label}Time zone", f"{tz!r} is not a time zone name", "set site.tz, e.g. America/Winnipeg")

    # ---- poller, from its own heartbeat in the database
    poll_s = float(cfg["poller"].get("poll_interval_s") or 60)
    hb_s = float(cfg["poller"].get("heartbeat_s") or 900)
    limit = max(3 * poll_s, 180.0)
    state: dict = {}
    names: set[str] = set()
    if cfg.db_path.exists():
        try:
            with contextlib.closing(sqlite3.connect(cfg.db_path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
                conn.row_factory = sqlite3.Row
                state = db.poller_state(conn)
                names = {r[0] for r in conn.execute("SELECT name FROM points WHERE present=1")}
        except sqlite3.Error as exc:
            rep.add(WARN, f"{label}Database", f"could not read {cfg.db_path.name}: {exc}")
    poller_up = False
    age = state.get("heartbeat_age_s")
    station_arg = f" {cfg.station}" if cfg.station != "default" else ""
    if paths.in_checkout():
        run_it = f"run_poller.bat{station_arg}, and install_poller_task.ps1 to keep it running after logon"
    else:
        run_it = f"run niagara-mcp-poller{' --station ' + cfg.station if station_arg else ''} (and keep it running)"
    if age is None:
        rep.add(FAIL, f"{label}Poller", "has never run against this database", run_it)
    elif age > max(limit, hb_s * 2):
        rep.add(FAIL, f"{label}Poller", f"stopped: last heartbeat {_age(age)} ago", run_it)
    else:
        poller_up = True
        online = state.get("device_online")
        detail = f"running (pid {state.get('pid')}), last poll {_age(age)} ago, {state.get('points_polled') or 0} points"
        if online == 0:
            rep.add(WARN, f"{label}Poller", detail + f"; station offline: {state.get('last_error') or 'no reply'}",
                    "check the station's power and network; the poller keeps retrying")
        else:
            rep.add(OK, f"{label}Poller", detail)

    b = cfg["bacnet"]
    ip = str(b.get("local_ip") or "auto").split("/")[0]
    port = int(b["local_port"])
    if not poller_up and ip != "auto":
        if port_free(ip, port):
            rep.add(OK, f"{label}UDP {port}", "free for the poller")
        else:
            rep.add(FAIL, f"{label}UDP {port}", f"something else holds {ip}:{port}",
                    "close Workbench's BACnet tools, YABE or another poller, or change bacnet.local_port")

    if names:
        allow = list(cfg.allowlist) + list(cfg.schedule_allowlist)
        gone = [n for n in allow if n not in names]
        if gone:
            rep.add(WARN, f"{label}Write allowlist", f"not exported by the station: {', '.join(gone)}",
                    "export them in Workbench, or remove them from writes.allowlist / writes.schedules")
        elif allow:
            rep.add(OK, f"{label}Write allowlist", f"{len(allow)} point(s), all exported")
        health = [v for v in cfg.health_names().values() if v not in names]
        if health:
            rep.add(WARN, f"{label}Health points", f"not exported: {', '.join(health)}",
                    "export them, or set them to null under health_points")

    if offline:
        return
    # ---- network and the station itself
    from .bacnet_client import OBJ_SHORT, BacnetClient, BacnetError, detect_local_ip

    if ip == "auto":
        try:
            ip = detect_local_ip(str(b["jace_address"]))
            rep.add(OK, f"{label}Route", f"{ip} reaches {b['jace_address']}")
        except BacnetError as exc:
            rep.add(FAIL, f"{label}Route", exc.message, "connect this computer to the station network")
            return
    elif not port_free(ip, 0):
        rep.add(FAIL, f"{label}Local address", f"{ip} is not an address on this computer",
                "fix bacnet.local_ip, or set it to auto")
        return

    async def live() -> None:
        client = BacnetClient(cfg, local_port=DOCTOR_PORT + index)
        try:
            await client.start()
        except BacnetError as exc:
            rep.add(FAIL, f"{label}BACnet", exc.message)
            return
        try:
            try:
                inst = await client.identify()
            except BacnetError as exc:
                fix = {"wrong_device": "fix bacnet.jace_device_instance or jace_address",
                       "timeout": "check the station is on, its BACnet network is enabled and UDP 47808 is not blocked"}
                rep.add(FAIL, f"{label}Station answers", exc.message, fix.get(exc.kind, ""))
                return
            info: dict = {}
            with contextlib.suppress(BacnetError):
                info = await client.read_device_info()
            desc = " / ".join(str(info[k]) for k in ("name", "vendor", "model", "software") if info.get(k))
            rep.add(OK, f"{label}Station answers", f"{b['jace_address']} instance {inst}" + (f" ({desc})" if desc else ""))
            try:
                everything = await client.object_list_all()
                n = len([o for o in everything if o[0] in OBJ_SHORT])
                if not any(t not in ("device", "network-port") for t, _ in everything):
                    rep.add(WARN, f"{label}Exported points", "only the Device object is exported", db.NO_EXPORT_MESSAGE)
                else:
                    rep.add(OK if n else WARN, f"{label}Exported points", f"{n} objects",
                            "add points to the BACnet export table in Workbench")
            except BacnetError as exc:
                rep.add(FAIL, f"{label}Exported points", exc.message)
        finally:
            await client.stop()

    asyncio.run(live())


def check_clients(rep: Report, cfg_path: Path) -> None:
    server = (paths.CHECKOUT_ROOT / "server.py").resolve()

    def ours(entry: Any) -> bool:
        """Does this client entry start this copy of the server?"""
        if not isinstance(entry, dict):
            return False
        args = [str(a) for a in entry.get("args") or []]
        if any(Path(a).resolve() == server for a in args):
            return True
        cmd = Path(str(entry.get("command", "")))
        return cmd.stem == "niagara-mcp" or (args[-1:] == ["niagara_mcp"] and args[:1] == ["-m"])

    found_any = False
    for path in claude_desktop_paths():
        if not path.exists():
            continue
        try:
            servers = (json.loads(path.read_text(encoding="utf-8") or "{}").get("mcpServers") or {})
        except (json.JSONDecodeError, AttributeError) as exc:
            rep.add(FAIL, "Claude Desktop", f"{path} is not valid JSON: {exc}", "fix the file by hand, then run register")
            found_any = True
            continue
        hits = [n for n, e in servers.items() if ours(e)]
        if hits:
            entry = servers[hits[0]]
            cmd_ok = Path(str(entry.get("command", ""))).exists()
            env_cfg = (entry.get("env") or {}).get("NIAGARA_MCP_CONFIG")
            same_cfg = Path(env_cfg).resolve() == cfg_path.resolve() if env_cfg else cfg_path.resolve() == (paths.home() / "config.yaml").resolve()
            if not cmd_ok:
                rep.add(FAIL, "Claude Desktop", f"{hits[0]!r} points at a Python that no longer exists",
                        setup_cmd("register"))
            elif not same_cfg:
                rep.add(WARN, "Claude Desktop", f"{hits[0]!r} uses a different config file",
                        setup_cmd("register") + " (to point it at this one)")
            else:
                rep.add(OK, "Claude Desktop", f"registered as {hits[0]!r}")
        else:
            rep.add(WARN, "Claude Desktop", "installed, but this server is not registered", setup_cmd("register"))
        found_any = True
    if not found_any:
        rep.add(INFO, "Claude Desktop", "not found on this computer (fine if you use another client)")
    codex = codex_config_path()
    if codex.exists():
        import tomllib

        with contextlib.suppress(Exception):
            servers = tomllib.loads(codex.read_text(encoding="utf-8")).get("mcp_servers") or {}
            hits = [n for n, e in servers.items() if ours(e)]
            rep.add(OK if hits else INFO, "Codex / ChatGPT desktop",
                    f"registered as {hits[0]!r}" if hits else f"installed; not registered ({setup_cmd('register --client codex')})")


def cmd_doctor(args: argparse.Namespace) -> int:
    from .config import ConfigError, load_stations

    rep = Report()
    if not args.json:
        print("niagara-mcp doctor\n")
    pkgs = check_environment(rep)
    cfg_path = Path(args.config).resolve() if args.config else default_config_path()
    stations: dict = {}
    try:
        stations = load_stations(cfg_path)
        rep.add(OK, "Config", f"{cfg_path.name}, {len(stations)} station(s)")
    except ConfigError as exc:
        rep.add(FAIL, "Config", str(exc), setup_cmd("init"))
    except Exception as exc:  # YAML syntax errors
        rep.add(FAIL, "Config", f"{cfg_path.name} could not be read: {exc}", "fix the line it names, or run init again")
    if args.station:
        if args.station not in stations:
            rep.add(FAIL, "Station", f"no station named {args.station!r}")
            stations = {}
        else:
            stations = {args.station: stations[args.station]}
    for i, cfg in enumerate(stations.values()):
        try:
            check_station(rep, cfg, i, args.offline or not pkgs)
        except Exception as exc:  # a check must never hide the others
            rep.add(FAIL, f"[{cfg.station}] check", f"stopped early: {exc}")
    check_clients(rep, cfg_path)
    if args.json:
        print(json.dumps(rep.rows, indent=2))
    else:
        rep.print()
    return 1 if rep.failed else 0


# ====================================================================== CLI
def main(argv: list[str] | None = None) -> int:
    import logging

    logging.basicConfig(level=logging.ERROR)
    try:
        return _run(argv)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130


def _run(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="niagara-mcp-setup", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("init", help="find the JACE and write config.yaml")
    i.add_argument("--config", help="config file to write (default config.yaml)")
    i.add_argument("--local-ip", help="this computer's address on the JACE network")
    i.add_argument("--prefix", type=int, help="network prefix length (default 24)")
    i.add_argument("--scan", help="ask one address instead of searching the whole network")
    i.add_argument("--no-scan", action="store_true", help="do not search; use --jace and --jace-instance")
    i.add_argument("--timeout", type=float, default=4.0, help="seconds to wait for answers (default 4)")
    i.add_argument("--jace", help="station address (ip or ip:port)")
    i.add_argument("--jace-instance", type=int, help="station device instance")
    i.add_argument("--site-name")
    i.add_argument("--site-id")
    i.add_argument("--tz", help="IANA time zone, e.g. America/Winnipeg")
    i.add_argument("--units", choices=["metric", "us"])
    i.add_argument("--currency", help="three-letter code, e.g. CAD or USD")
    i.add_argument("--yes", action="store_true", help="take every default without asking")
    i.add_argument("--force", action="store_true", help="replace an existing config (a backup is kept)")
    i.add_argument("--register", action="store_true", help="with --yes: also register with Claude Desktop")
    i.add_argument("--no-register", action="store_true", help="do not offer to register with Claude Desktop")
    i.add_argument("--no-doctor", action="store_true", help="skip the checks at the end")

    r = sub.add_parser("register", help="add this server to an AI client")
    r.add_argument("--client", choices=["claude-desktop", "codex", "print"], default="claude-desktop",
                   help="claude-desktop (default), codex (also ChatGPT desktop), or print snippets for other clients")
    r.add_argument("--path", help="client config file to edit, if not the usual place")
    r.add_argument("--name", default=SERVER_NAME, help=f"server name in the client (default {SERVER_NAME})")
    r.add_argument("--config", help="niagara-mcp config file the server should use (default config.yaml)")
    r.add_argument("--approval", default="writes", help="codex only: default_tools_approval_mode (default writes; '' to leave out)")
    r.add_argument("--dry-run", action="store_true", help="show the change without writing it")

    d = sub.add_parser("doctor", help="check every layer and say how to fix problems")
    d.add_argument("--config", help="config file (default config.yaml)")
    d.add_argument("--station", help="check one station only")
    d.add_argument("--offline", action="store_true", help="skip the network checks")
    d.add_argument("--json", action="store_true", help="print the results as JSON")

    args = p.parse_args(argv)
    if paths.in_checkout():
        os.chdir(paths.CHECKOUT_ROOT)  # as before: relative --config paths are taken from the clone's folder
    if args.cmd == "init":
        return cmd_init(args)
    if args.cmd == "register":
        return cmd_register(args)
    return cmd_doctor(args)


if __name__ == "__main__":
    sys.exit(main())

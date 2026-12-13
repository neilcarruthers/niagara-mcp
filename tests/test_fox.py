"""Fox hello (niagara_mcp/fox.py), the fox_hello tool and the vendor-name fallback.

Runs a fake Fox station on 127.0.0.1 that answers the hello the way a Niagara 4 station does
(field set as Nmap's fox-info script reads it; values invented), then checks parsing, the tool's
off-by-default guard, the stored result in device_inventory and change recording.

    python tests/test_fox.py
"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAILS: list[str] = []


def check(ok: bool, what: str, detail: str = "") -> None:
    print(("  ok    " if ok else "  FAIL  ") + what + ("" if ok else f"  ({detail})"))
    if not ok:
        FAILS.append(what)


REPLY = ("fox a 0 -1 fox hello\n{\n"
         "fox.version=s:1.0.1\nid=i:12\nhostName=s:jace-test\nhostAddress=s:127.0.0.1\n"
         "app.name=s:Station\napp.version=s:{version}\nvm.name=s:OpenJDK 64-Bit Server VM\n"
         "vm.version=s:21.0.4\nos.name=s:QNX\nos.version=s:7.1\nos.arch=s:aarch64\n"
         "station.name=s:TestStation\nlang=s:en\ntimeZone=s:America/Winnipeg;-21600000;3600000;02:00:00\n"
         "hostId=s:Qnx-TEST-0000-0000-0000\nvmUuid=s:00000000-0000-0000-0000-000000000000\n"
         "brandId=s:{brand}\nauthAgentTypeId=s:fox:FoxUsernamePasswordAuthAgent\n};;\n")


class FakeStation:
    """Answers one hello per connection; records what it was sent."""

    def __init__(self, version: str = "4.14.0.162", brand: str = "webs", fatal: bool = False):
        self.version, self.brand, self.fatal = version, brand, fatal
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.received: list[bytes] = []
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            with c:
                data = b""
                while b"};;" not in data:
                    chunk = c.recv(1024)
                    if not chunk:
                        break
                    data += chunk
                self.received.append(data)
                if self.fatal:
                    c.sendall(b"fox a 0 -1 fox hello\n{\nfatal=s:unsupported fox version\n};;\n")
                else:
                    c.sendall(REPLY.replace("{version}", self.version).replace("{brand}", self.brand).encode())


def main() -> int:
    from niagara_mcp import fox
    from niagara_mcp.vendor_names import ASHRAE_VENDOR_NAMES, vendor_label

    print("Parsing")
    fields = fox.parse_hello(REPLY.replace("{version}", "4.15.3.28").replace("{brand}", "vykon"))
    check(fields.get("app.version") == "4.15.3.28" and fields.get("brandId") == "vykon", "string fields read")
    check(fields.get("id") == 12, "integer field read as int", repr(fields.get("id")))
    s = fox.summarise(fields)
    check(s.get("time zone") == "America/Winnipeg", "time zone trimmed to the zone name", repr(s.get("time zone")))
    check(s.get("licence host ID") == "Qnx-TEST-0000-0000-0000" and s.get("station name") == "TestStation",
          "named fields labelled")
    try:
        fox.parse_hello("HTTP/1.1 400 Bad Request\r\n")
        check(False, "a non-Fox reply is rejected")
    except ValueError:
        check(True, "a non-Fox reply is rejected")

    print("\nOne hello against a fake station")
    st = FakeStation()
    res = fox.hello("127.0.0.1", st.port, tls=False, timeout=3)
    check(res["fields"].get("brandId") == "webs" and not res["tls"], "hello round trip", repr(res)[:200])
    check(len(st.received) == 1 and st.received[0] == fox.HELLO, "exactly the hello was sent, nothing else",
          repr(st.received))

    print("\nVendor names")
    check(vendor_label(91) == "Novar Corp./Trend Control Systems Ltd. (vendor id 91)", "registered name for an ID",
          vendor_label(91))
    check(vendor_label(36, "Tridium") == "Tridium", "the device's own name wins")
    check(vendor_label(9999) == "vendor id 9999", "unknown ID left as a number")
    check(ASHRAE_VENDOR_NAMES[17] == "Honeywell Inc." and ASHRAE_VENDOR_NAMES[333] == "Novar/Honeywell",
          "Honeywell IDs")

    print("\nThe fox_hello tool")
    tmp = Path(tempfile.mkdtemp(prefix="foxtest-"))
    sim = (ROOT / "niagara_mcp" / "configs" / "config.sim.yaml").read_text()
    cfg_path = tmp / "config.yaml"
    cfg_path.write_text(sim + f"\nfox:\n  enabled: true\n  port: {st.port}\n  timeout_s: 3\n"
                        f"paths:\n  db: {tmp.as_posix()}/bas.db\n  audit_log: {tmp.as_posix()}/audit.log\n"
                        f"  logs: {tmp.as_posix()}/logs\n  exports: {tmp.as_posix()}/exports\n"
                        f"  reports: {tmp.as_posix()}/reports\n")
    os.environ["NIAGARA_MCP_CONFIG"] = str(cfg_path)
    os.environ["NIAGARA_MCP_HOME"] = str(tmp)
    from niagara_mcp import db, server
    from mcp.server.mcpserver.exceptions import ToolError

    conn = server._conn()
    db.init(conn, server.CFG)
    conn.close()

    out = asyncio.run(server.fox_hello())
    check(out.get("brand (licence brandId)") == "webs" and out.get("Niagara version") == "4.14.0.162",
          "tool returns the summary", repr(out)[:300])
    inv = server.device_inventory()
    check((inv.get("fox") or {}).get("brand (licence brandId)") == "webs", "device_inventory shows the Fox result",
          repr(inv.get("fox"))[:200])
    st.version = "4.15.3.28"
    asyncio.run(server.fox_hello())
    inv = server.device_inventory()
    ch = [c for c in inv.get("changes", []) if c["field"] == "fox app.version"]
    check(bool(ch) and ch[0]["from"] == "4.14.0.162" and ch[0]["to"] == "4.15.3.28",
          "a Niagara upgrade is recorded as an identity change", repr(inv.get("changes"))[:300])

    bad = FakeStation(fatal=True)
    try:
        asyncio.run(server.fox_hello(port=bad.port))
        check(False, "a refusal is reported")
    except ToolError as exc:
        check("refused" in str(exc), "a refusal is reported", str(exc))

    server.CFG.data["fox"]["enabled"] = False
    try:
        asyncio.run(server.fox_hello())
        check(False, "off unless enabled")
    except ToolError as exc:
        check("off" in str(exc), "off unless enabled", str(exc))

    print("\n" + ("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())

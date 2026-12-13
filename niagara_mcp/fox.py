"""Niagara Fox "hello": what a station says about itself before anyone logs in.

A Niagara station listens for Fox on TCP 1911 (plain) or 4911 (TLS). The first message of every
Fox session is a hello in each direction, and the station's hello is sent before authentication.
It carries the station name, the Niagara build, the Java VM and operating system, the time zone,
the licence host ID and the OEM brand (brandId, from the licence), which the BACnet Device object
does not show: a Honeywell WEBs station and a Vykon one can both report BACnet vendor ID 36.

This module sends the same hello Nmap's fox-info script sends, reads the station's reply and
closes the socket. It never logs in, never sends a second message and writes nothing. Everything
past the hello (the component tree, alarms, histories) needs a station login, which niagara-mcp
does not do: it reads the station over BACnet.

Message format (as Nmap's fox-info script and observed station replies use it):

    fox a 1 -1 fox hello
    {
    fox.version=s:1.0
    id=i:1
    };;

The reply starts "fox a 0 -1 fox hello" and holds one key=type:value per line (s: string,
i: integer, b: boolean, o: an encoded object such as sysInfo, which is kept as text) up to "};;".
A station that refuses says so in a "fatal" key.
"""

from __future__ import annotations

import re
import socket
import ssl
import time
from typing import Any

HELLO = b"fox a 1 -1 fox hello\n{\nfox.version=s:1.0\nid=i:1\n};;\n"
PLAIN_PORT = 1911
TLS_PORT = 4911
MAX_REPLY = 64 * 1024

_LINE = re.compile(r"^([A-Za-z][\w.]*)=([a-z]):(.*)$")

# The fields worth naming, in the order a person reads them; anything else the station sends is kept as-is.
LABELS = {
    "station.name": "station name",
    "app.name": "application",
    "app.version": "Niagara version",
    "brandId": "brand (licence brandId)",
    "hostId": "licence host ID",
    "hostName": "host name",
    "hostAddress": "host address",
    "timeZone": "time zone",
    "lang": "language",
    "vm.name": "Java VM",
    "vm.version": "Java VM version",
    "os.name": "operating system",
    "os.version": "operating system version",
    "os.arch": "processor architecture",
    "fox.version": "Fox protocol version",
    "vmUuid": "VM UUID",
    "authAgentTypeId": "login scheme",
}


def parse_hello(text: str) -> dict[str, Any]:
    """The key/value pairs of a station's hello reply. Raises ValueError if it is not one."""
    if not text.startswith("fox a 0") or "{" not in text:
        raise ValueError("not a Fox hello reply" + (f": {text[:60]!r}" if text else " (empty)"))
    body = text.split("{", 1)[1].split("};;", 1)[0]
    out: dict[str, Any] = {}
    for line in body.splitlines():
        m = _LINE.match(line.strip())
        if not m:
            continue
        key, kind, value = m.group(1), m.group(2), m.group(3)
        if kind == "i":
            try:
                out[key] = int(value)
            except ValueError:
                out[key] = value
        elif kind == "b":
            out[key] = value.strip().lower() in ("true", "t", "1")
        else:
            out[key] = value
    return out


def summarise(fields: dict[str, Any]) -> dict[str, Any]:
    """Named fields first (with a readable label), the rest under 'other'."""
    named = {LABELS[k]: fields[k] for k in LABELS if k in fields}
    tz = named.get("time zone")
    if isinstance(tz, str) and ";" in tz:  # "America/Winnipeg;-21600000;3600000;..." -> the zone name
        named["time zone"] = tz.split(";", 1)[0]
    other = {k: v for k, v in fields.items() if k not in LABELS and k not in ("id",)}
    if other:
        named["other"] = other
    return named


def hello(host: str, port: int | None = None, tls: bool | None = None, timeout: float = 5.0,
          verify_tls: bool = False) -> dict[str, Any]:
    """Send one Fox hello to host:port and return what the station said.

    port defaults to 1911; tls defaults to on for 4911 and off otherwise. verify_tls is off by
    default because stations use self-signed certificates and only identification is read; nothing
    secret is sent either way.
    """
    port = int(port or PLAIN_PORT)
    if tls is None:
        tls = port == TLS_PORT
    started = time.monotonic()
    raw = socket.create_connection((host, port), timeout=timeout)
    try:
        sock: socket.socket = raw
        if tls:
            ctx = ssl.create_default_context()
            if not verify_tls:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(raw, server_hostname=host)
        sock.settimeout(timeout)
        sock.sendall(HELLO)
        buf = b""
        while b"};;" not in buf and len(buf) < MAX_REPLY:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
    finally:
        try:
            raw.close()
        except OSError:
            pass
    text = buf.decode("utf-8", errors="replace")
    fields = parse_hello(text)
    return {"host": host, "port": port, "tls": bool(tls), "ms": round((time.monotonic() - started) * 1000),
            "fields": fields, "summary": summarise(fields)}

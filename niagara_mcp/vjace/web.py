"""The bench page: a small local web page to watch the station, override points and inject faults.

It has no login. It answers only requests addressed to the host it listens on, and changes need a header that a page
on another site cannot send, so a browser tab elsewhere cannot drive it.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from .plant import FAULTS

PAGE = Path(__file__).with_name("bench.html")


def state(bench) -> dict:
    s, p = bench.station, bench.plant
    now = time.time()

    def row(pt, src=None):
        a = pt.active() if pt.commandable else None
        return {"name": pt.name, "kind": pt.kind, "v": pt.value, "units": pt.units, "desc": pt.desc, "states": pt.states,
                "at": a[0] if a else None, "alarm": pt.alarm, "fault": pt.fault, "cmd": pt.commandable,
                "bw": sorted(pt.export_at), "field": src.value if src is not None else None,
                "field_at": (src.active() or [None])[0] if src is not None and src.commandable else None}
    devices = [{"name": c.name, "address": str(s.address.get(c.name, "")), "model": f"{c.vendor} {c.model}", "instance": c.instance,
                "online": c.online, "down": s.down[c.name], "age": round(now - s.polled.get(c.name, now), 1),
                "points": [row(px.pt, px.src) for px in s.proxies.values() if px.c is c]} for c in p.controllers]
    return {"station": s.name, "time": p.local.strftime("%a %Y-%m-%d %H:%M:%S"), "oat": round(p.oat, 1), "offset": round(p.oat_offset, 1),
            "fast": bench.fast, "devices": devices,
            "own": [row(pt) for n, pt in s.points.items() if n not in s.proxies],
            "schedules": [{"name": x.objectName, "v": float(x.presentValue.get_value() if hasattr(x.presentValue, "get_value")
                                                          else x.presentValue)} for x in s.schedules.values()],
            "faults": [{"id": k, "text": v, "on": k in p.faults} for k, v in FAULTS.items()],
            "events": [{"t": time.strftime("%H:%M:%S", time.localtime(t)), "text": x} for t, x in reversed(s.events[-40:])]}


def act(bench, path: str, body: dict) -> None:
    if path == "/api/fault":
        bench.set_fault(str(body["id"]), bool(body["on"]))
    elif path == "/api/online":
        bench.set_online(str(body["name"]), bool(body["on"]))
    elif path == "/api/weather":
        bench.plant.oat_offset = max(-40.0, min(45.0, float(body["offset"])))
    elif path == "/api/fast":
        bench.fast = max(1.0, min(60.0, float(body["x"])))
    elif path == "/api/override":
        name, value = str(body["point"]), body.get("value")
        value = None if value is None else float(value)
        prio = int(body.get("priority", 8))
        if not 1 <= prio <= 16:
            raise ValueError("priority 1 to 16")
        pt = bench.station.points[name]
        if value is not None and (value != value or abs(value) > 1e6 or (pt.states and not 1 <= value <= len(pt.states))):
            raise ValueError("value out of range")
        if body.get("where") == "field":        # someone at the controller itself, behind the station's back
            src = bench.station.proxies[name].src
            if not src.commandable:
                raise ValueError(f"{name} has no priority array at the controller")
            src.command(value, prio)
        else:
            if not pt.commandable:
                raise ValueError(f"{name} is read-only")
            bench.station.command(name, value, prio)
        bench.station.event(f"Bench: {name} {'released' if value is None else f'set to {value:g}'} at {prio}"
                            f" ({'at the controller' if body.get('where') == 'field' else 'in the station'})")
    else:
        raise KeyError(path)


async def serve(bench, ip: str, port: int):
    async def handle(reader, writer):
        async def reply(code, kind, data):
            writer.write(f"HTTP/1.1 {code}\r\nContent-Type: {kind}\r\nContent-Length: {len(data)}\r\nCache-Control: no-store\r\n"
                         "X-Frame-Options: DENY\r\nConnection: close\r\n\r\n".encode() + data)
            await writer.drain()
        try:
            head = (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)).decode("latin-1").split("\r\n")
            method, path, _ = head[0].split(" ", 2)
            h = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in head[1:] if x)}
            if h.get("host") not in {f"{ip}:{port}", f"localhost:{port}"}:
                await reply("403 Forbidden", "text/plain", b"wrong host")
            elif method == "GET" and path == "/":
                await reply("200 OK", "text/html; charset=utf-8", PAGE.read_bytes())
            elif method == "GET" and path == "/api/state":
                await reply("200 OK", "application/json", json.dumps(state(bench)).encode())
            elif method == "POST" and h.get("x-vjace") == "1":
                n = int(h.get("content-length", 0))
                if n > 4096:
                    raise ValueError("too long")
                act(bench, path, json.loads(await asyncio.wait_for(reader.readexactly(n), 5)))
                await reply("200 OK", "application/json", b'{"ok":true}')
            else:
                await reply("404 Not Found", "text/plain", b"not found")
        except (ValueError, KeyError, TypeError, StopIteration) as exc:
            await reply("400 Bad Request", "application/json", json.dumps({"error": str(exc)}).encode())
        except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()
    return await asyncio.start_server(handle, ip, port)

"""Command line of the virtual bench: python -m niagara_mcp.vjace (see docs/VIRTUAL_JACE.md)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import time
from zoneinfo import ZoneInfo

from bacpypes3.pdu import Address

from . import bacnet, web
from .plant import FAULTS, Controller, Plant
from .station import Station

SEASONS = {"now": 0.0, "winter": None, "spring": None, "summer": None}


def season_offset(plant: Plant, season: str) -> float:
    """Degrees to add so today feels like the middle of the season asked for."""
    if season == "now":
        return 0.0
    plant.step(time.time(), 0.001)
    return {"winter": -15.0, "spring": 5.0, "summer": 22.0}[season] - plant.oat


class Bench:
    def __init__(self, args):
        self.args = args
        self.tz = ZoneInfo(args.tz)
        offset = args.oat_offset if args.oat_offset is not None else season_offset(Plant(self.tz), args.season)
        self.plant = Plant(self.tz, offset)
        self.station = Station(self.plant, name=args.station_name, tz_name=args.tz, slot_names=args.slot_names,
                               poll_s=args.poll, brand=args.brand)
        self.field: dict[str, object] = {}
        self.nodes: dict[str, tuple] = {}
        self.tasks: list[asyncio.Task] = []
        self.servers: list = []
        self.fast = args.fast

    async def start(self) -> None:
        a = self.args
        t0 = time.time()
        if a.fault_history:
            self.plant.faults |= {f for f in a.fault or [] if f in FAULTS}
        self.station.backfill(t0, a.backfill_days)
        ip = a.ip if "/" in a.ip else a.ip + "/24"
        host = ip.split("/")[0]
        trunks = sorted({c.net for c in self.plant.controllers if c.net})
        self.lans = bacnet.make_trunks(trunks)

        app = self.station.build(self.tz, a.instance)
        self.ip_link = await bacnet.attach_ip(app, ip, a.port, net=a.ip_network, bbmd=True)
        for net in trunks:
            bacnet.attach(app, net, 0, numbered=True)       # the JACE is MAC 0 on each trunk
        for c in self.plant.controllers:
            fapp = bacnet.build_controller(self.tz, c)
            self.field[c.name] = fapp
            if c.net:
                link = bacnet.attach(fapp, c.net, c.mac, numbered=False)
                self.nodes[c.name] = (self.lans[c.net], link.node)
                self.station.address[c.name] = Address(f"{c.net}:{c.mac}")
            else:
                link = await bacnet.attach_ip(fapp, ip, a.rtu_port)
                self.nodes[c.name] = (None, link)
                self.station.address[c.name] = Address(f"{host}:{a.rtu_port}")
        self.station.live = True
        for c in self.plant.controllers:
            self.tasks.append(asyncio.create_task(self.station.drive(c)))
        self.tasks.append(asyncio.create_task(self.clock()))
        if a.fox_port:
            try:
                self.servers.append(await self.station.fox(host, a.fox_port))
            except OSError as exc:
                print(f"Fox hello not available on TCP {a.fox_port}: {exc}", flush=True)
        if a.web_port:
            self.servers.append(await web.serve(self, a.web_ip, a.web_port))
        for f in a.fault or []:
            self.set_fault(f, True)
        s = self.station
        print(f"Virtual JACE up: {host}:{a.port}, device {a.instance}, station {s.name}\n"
              f"  {len(s.points)} points, {len(s.records)} histories ({a.backfill_days:g} days), {len(s.schedules)} schedules\n"
              f"  field controllers: " + ", ".join(f"{c.name} ({c.net}:{c.mac})" if c.net else f"{c.name} ({host}:{a.rtu_port})"
                                                   for c in self.plant.controllers)
              + (f"\n  bench page: http://{a.web_ip}:{a.web_port}" if a.web_port else ""), flush=True)

    async def clock(self) -> None:
        last = time.time()
        while True:
            await asyncio.sleep(1.0)
            now = time.time()
            wall, last = min(now - last, 30.0), now     # a laptop waking from sleep does not replay the night
            left = wall * self.fast
            while left > 0.001:
                dt = min(left, 5.0)
                self.plant.step(now, dt)
                left -= dt
            s = self.station
            s.health()
            s.logic(wall)
            s.alarms(wall)
            s.log_histories(now)
            s.refresh_exports()
            for app in self.field.values():
                for obj in app.objectIdentifier.values():
                    if hasattr(obj, "refresh"):
                        obj.refresh()

    def controller(self, name: str) -> Controller:
        return next(c for c in self.plant.controllers if c.name == name)

    def set_fault(self, fault: str, on: bool) -> None:
        if fault.startswith("offline:"):
            self.set_online(fault.split(":", 1)[1], not on)
            return
        if fault not in FAULTS:
            raise ValueError(f"unknown fault {fault!r}")
        (self.plant.faults.add if on else self.plant.faults.discard)(fault)
        if fault == "AHU1:freeze_trip" and not on:
            self.plant.ahu.frz.value, self.plant.ahu.frozen = 0.0, 0.0
        self.station.event(f"Bench: {FAULTS[fault]}: {'ON' if on else 'cleared'}")

    def set_online(self, name: str, online: bool) -> None:
        """Pull a controller off its trunk (or its Ethernet cable), or put it back. It keeps running either way."""
        c = self.controller(name)
        if c.online == online:
            return
        c.online = online
        lan, node = self.nodes[name]
        if lan is not None:
            (lan.nodes.append if online else lan.nodes.remove)(node)
        else:
            self.field[name].smap.dccEnableDisable = "enable" if online else "disable"
        self.station.event(f"Bench: {name} {'reconnected' if online else 'disconnected'}")

    async def stop(self) -> None:
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        for s in self.servers:
            s.close()
        for app in [self.station.app, *self.field.values()]:
            for adapter in app.nsap.adapters.values():
                close = getattr(adapter.clientPeer, "close", None)
                if close:
                    close()


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="niagara-mcp-vjace", description="Virtual JACE with BACnet field controllers")
    ap.add_argument("--ip", default="127.0.0.1", help="address to listen on; use this computer's LAN address (with /mask) "
                    "to reach it from another machine (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=47809, help="BACnet/IP port (default 47809; a real JACE uses 47808)")
    ap.add_argument("--rtu-port", type=int, default=47820, help="BACnet/IP port of the gym RTU controller")
    ap.add_argument("--instance", type=int, default=1001, help="the station's device instance")
    ap.add_argument("--ip-network", type=int, default=1000, help="BACnet network number of the IP side")
    ap.add_argument("--station-name", default="VirtualJACE")
    ap.add_argument("--tz", default="America/Winnipeg")
    ap.add_argument("--season", choices=list(SEASONS), default="now", help="shift the weather to a season")
    ap.add_argument("--oat-offset", type=float, help="degrees C added to the modelled weather (instead of --season)")
    ap.add_argument("--backfill-days", type=float, default=3.0, help="days of history to generate at start (default 3)")
    ap.add_argument("--fast", type=float, default=1.0, help="run the building this many times faster than the clock")
    ap.add_argument("--poll", type=float, default=5.0, help="seconds between polls of each field controller")
    ap.add_argument("--slot-names", action="store_true", help="export every point under its full slot path")
    ap.add_argument("--fault", action="append", metavar="ID", help="start with a fault on (repeatable): "
                    + ", ".join(FAULTS) + ", offline:<controller>")
    ap.add_argument("--fault-history", action="store_true", help="run the --fault faults through the generated history too")
    ap.add_argument("--brand", default="simulated", help="brandId in the Fox hello, e.g. webs or vykon")
    ap.add_argument("--fox-port", type=int, default=1911, help="0 turns the Fox hello off")
    ap.add_argument("--web-ip", default="127.0.0.1", help="bench page address; it has no login, so keep it local")
    ap.add_argument("--web-port", type=int, default=8095, help="0 turns the bench page off")
    ap.add_argument("--debug", action="store_true")
    return ap


async def run(args) -> None:
    bench = Bench(args)
    await bench.start()
    try:
        await asyncio.Event().wait()
    finally:
        await bench.stop()


def main() -> None:
    args = parser().parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.debug:
        logging.getLogger("niagara_mcp.vjace").setLevel(logging.DEBUG)
    if not 1 <= args.fast <= 60:
        raise SystemExit("--fast must be 1 to 60")
    if not 0 < args.backfill_days <= 14:
        raise SystemExit("--backfill-days must be more than 0 and at most 14")
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass

"""The virtual station: what a JACE does between the field controllers and a BACnet client like niagara-mcp.

    field controllers <--BACnet over the trunks--> driver (proxy points) --> station logic, alarms, histories, schedules
                                                                       --> export table --> BACnet/IP clients

The Niagara behaviour modelled here is limited to what the repo's README and sim_jace.py already document from the
4.15 BACnet Guide and the bench JACE. Choices made without such a source are marked ASSUMED.
"""

from __future__ import annotations

import asyncio
import logging
import time
import types
from bisect import bisect_right
from datetime import date, datetime

from bacpypes3 import object as bo
from bacpypes3.apdu import ReadRangeACK
from bacpypes3.basetypes import (CalendarEntry, DailySchedule, DateRange, DateTime, DeviceObjectPropertyReference, LogRecord,
                                 LogRecordLogDatum, ObjectPropertyReference, ResultFlags, SetpointReference, SpecialEvent,
                                 SpecialEventPeriod, TimeValue)
from bacpypes3.constructeddata import ListOf
from bacpypes3.errors import ExecutionError
from bacpypes3.local.object import Object as LocalObject
from bacpypes3.pdu import Address
from bacpypes3.primitivedata import Boolean, Date, Enumerated, Null, ObjectIdentifier, Real, Time

from ..sim_jace import NIAGARA_IDENTITY
from .bacnet import LONG, WIRE, make_device, make_object, number, wire_value
from .plant import PI, Controller, Plant, Pt, clamp

log = logging.getLogger("niagara_mcp.vjace")
OP = 8              # manual operator
LOGIC = 16          # station logic and schedules
HISTORY_MAX = 4000  # records kept per history
REPLY_RECORDS = 18  # records that fit a 480-byte reply (README)


class TrendLogObject(LocalObject, bo.TrendLogObject):
    pass


class CalendarObject(LocalObject, bo.CalendarObject):
    async def _post_init(self):
        """The stack looks for a notification class here; a Calendar object has none."""


class NotificationClassObject(LocalObject, bo.NotificationClassObject):
    pass


class LoopObject(LocalObject, bo.LoopObject):
    pass


class Proxy:
    """One proxy point: the station's copy (pt) of a field point (src)."""

    def __init__(self, c: Controller, src: Pt):
        self.c, self.src = c, src
        self.pt = Pt(src.name, src.kind, src.units, src.value, src.desc, states=src.states,
                     commandable=src.writable, writable=src.writable, export_at=src.export_at, limits=src.limits, his=src.his)
        self.sent: tuple[int, float] | None = None   # what the field controller currently holds from us
        # A setpoint has a real fallback. An output that the controller drives itself follows the controller.
        self.follows = src.kind in ("AO", "BO", "MSO") or src.commandable

    @property
    def pending(self) -> bool:
        return self.pt.commandable and self.pt.active() != self.sent

    def command(self, value: float | None, priority: int) -> None:
        before = self.pt.value
        self.pt.command(value, priority)
        if self.pt.active() is None and self.follows:
            self.pt.value = before      # wait for the next poll to say where the controller went

    def arrived(self, value: float, fault: bool) -> None:
        """A polled value. Ignored while one of our writes has not reached the controller yet."""
        self.pt.fault = fault
        if self.pending:
            return
        self.pt.value = value
        if self.follows and self.pt.commandable and self.pt.active() is None:
            self.pt.default = value


class Schedule(LocalObject, bo.ScheduleObject):
    """A Niagara schedule exported as a BACnet Schedule object. The station evaluates it, in station time."""

    _station = None
    _writable = True

    async def write_property(self, attr, value, index=None, priority=None):
        name = attr if isinstance(attr, str) and "-" not in attr else self._property_identifier_class(attr).attr
        if not self._writable or name not in ("weeklySchedule", "exceptionSchedule"):
            raise ExecutionError("property", "write-access-denied")
        await super().write_property(attr, value, index, priority)
        self._plan = None
        self._station.event(f"{self.objectName}: {'weekly program' if name == 'weeklySchedule' else 'exceptions'} changed over BACnet")
        self._station.logic(0.0)

    def plan(self):
        if getattr(self, "_plan", None) is None:
            def entries(tvs):
                out = []
                for tv in tvs or []:
                    t = [0 if x == 255 else int(x) for x in tuple(tv.time)]
                    v = tv.value.get_value() if hasattr(tv.value, "get_value") else tv.value
                    out.append((t[0] * 3600 + t[1] * 60 + t[2], None if isinstance(v, Null) or v == () else float(v)))
                return sorted(out, key=lambda e: e[0])
            exc = sorted(((int(e.eventPriority), e.period, entries(e.listOfTimeValues)) for e in self.exceptionSchedule or []),
                         key=lambda e: e[0])
            self._plan = [entries(d.daySchedule) for d in self.weeklySchedule], exc
        return self._plan

    def value_at(self, local: datetime) -> float:
        weekly, exceptions = self.plan()
        sec = local.hour * 3600 + local.minute * 60 + local.second
        for _prio, period, entries in exceptions:
            if getattr(period, "calendarReference", None) is not None:
                hit = any(_covers(ce, local.date()) for ce in self._station.calendar.dateList)
            else:
                hit = _covers(getattr(period, "calendarEntry", None), local.date())
            if hit:
                hit = [v for t, v in entries if t <= sec]
                if hit and hit[-1] is not None:
                    return hit[-1]
        hit = [v for t, v in weekly[local.weekday()] if t <= sec]
        return hit[-1] if hit and hit[-1] is not None else float(self.scheduleDefault.get_value()
                                                               if hasattr(self.scheduleDefault, "get_value") else self.scheduleDefault)


def _date_matches(pattern, d: date) -> bool:
    y, m, day, dow = (int(x) for x in tuple(pattern))
    last = (date(d.year + d.month // 12, d.month % 12 + 1, 1) - d).days == 1
    return ((y == 255 or y + 1900 == d.year)
            and (m == 255 or m == d.month or (m == 13 and d.month % 2 == 1) or (m == 14 and d.month % 2 == 0))
            and (day == 255 or day == d.day or (day == 32 and last))
            and (dow == 255 or dow == d.isoweekday()))


def _covers(ce, d: date) -> bool:
    if ce is None:
        return False
    if getattr(ce, "date", None) is not None:
        return _date_matches(ce.date, d)
    r = getattr(ce, "dateRange", None)
    if r is not None:
        def bound(x, other):
            y, m, day, _ = (int(v) for v in tuple(x))
            return other if 255 in (y, m, day) else (y + 1900, m, day)
        key = (d.year, d.month, d.day)
        return bound(r.startDate, key) <= key <= bound(r.endDate, key)
    return False


# (instance, name, kind, on, off, weekday on, weekday off, description, writable over BACnet)
SCHEDULES = [
    (1, "Occ_Sched_AHU1", "enumerated", 1, 0, "07:00", "18:00", "Office occupancy: AHU-1, VAV boxes, lobby", True),
    (2, "Occ_Sched_Gym", "enumerated", 1, 0, "08:00", "21:00", "Gym occupancy: RTU-2", True),
    # exported without write permission for the BACnet user: a write must be refused by the station
    (3, "Lobby_SP_Sched", "real", 21.0, 18.0, "06:30", "18:30", "Lobby temperature setpoint", False),
]


class Station:
    def __init__(self, plant: Plant, *, name: str, tz_name: str, slot_names: bool = False, poll_s: float = 5.0,
                 brand: str = "simulated"):
        self.plant, self.name, self.tz_name, self.slot_names, self.poll_s, self.brand = plant, name, tz_name, slot_names, poll_s, brand
        self.proxies: dict[str, Proxy] = {}
        self.points: dict[str, Pt] = {}         # every station point, proxies included
        self.down: dict[str, bool] = {c.name: False for c in plant.controllers}
        self.polled: dict[str, float] = {}
        self.address: dict[str, Address] = {}
        self.wake: dict[str, asyncio.Event] = {}
        self.events: list[tuple[float, str]] = []
        self.dp_pi = PI(0.35, 40, 25, 100)
        self.dp_pi.reset(55)
        self._alarm_for: dict[str, float] = {}
        self.app = None
        self.live = False
        self.started = time.time()

        for c in plant.controllers:
            for src in c.points.values():
                px = Proxy(c, src)
                self.proxies[src.name] = px
                self.points[src.name] = px.pt
        self._own_points()
        self.records: dict[str, list[tuple[float, str, float]]] = {p.name: [] for p in self.points.values() if p.his is not None}
        self._last_log: dict[str, float] = {}

    # ------------------------------------------------------------ points that live in the station
    def _own_points(self) -> None:
        def own(name, kind, inst, value, desc, units=None, export=(), states=None, w=False):
            p = Pt(name, kind, units or ("noUnits" if kind[0] == "A" else None), value, desc, states=states,
                   commandable=w, writable=w, export_at=frozenset(export), inst=inst)
            self.points[name] = p
            return p
        self.cpu = own("Sys_CPU_Pct", "AV", 1, 14.0, "Station CPU usage", "percent")
        self.heap = own("Sys_Heap_Used_MB", "AV", 2, 212.0, "Java heap used")
        own("Sys_Heap_Max_MB", "AV", 3, 371.0, "Java heap max")
        self.mem = own("Sys_Mem_Free_MB", "AV", 4, 388.0, "Physical memory free")
        own("MCP_Test_SP", "AV", 10, 21.0, "MCP override test setpoint", "degreesCelsius", {8}, w=True)
        own("MCP_Test_P10", "AV", 11, 20.0, "Commandable, but only priority 10 is BACnet Writable", "degreesCelsius", {10}, w=True)
        own("MCP_Test_Cmd", "BV", 1, 0, "MCP override test command", export={8}, w=True)
        own("MCP_Test_Mode", "MSV", 1, 1, "MCP override test mode", export={8}, states=["Off", "Eco", "Comfort", "Boost"], w=True)

    # ------------------------------------------------------------ commands
    def command(self, name: str, value: float | None, priority: int) -> None:
        if name in self.proxies:
            px = self.proxies[name]
            px.command(value, priority)
            if self.live and px.pending and px.c.name in self.wake:
                self.wake[px.c.name].set()
        else:
            self.points[name].command(value, priority)

    async def on_bacnet_write(self, pt: Pt, value: float | None, priority: int) -> None:
        self.command(pt.name, value, priority)
        self.event(f"BACnet client {'released' if value is None else f'wrote {value:g} to'} {pt.name} at priority {priority}")

    def event(self, text: str) -> None:
        self.events.append((time.time(), text))
        del self.events[:-200]

    def display_name(self, pt: Pt) -> str:
        px = self.proxies.get(pt.name)
        if not self.slot_names or px is None or pt.name.startswith("Drivers."):
            return pt.name
        return f"Drivers.BacnetNetwork.{px.c.name}.points.{pt.name.removeprefix(px.c.name + '_')}"

    # ------------------------------------------------------------ station logic, alarms, histories
    def logic(self, dt: float) -> None:
        """Runs once a second. Schedules, plant enables and the pump speed loop."""
        now = self.plant.now if not self.live else time.time()
        local = datetime.fromtimestamp(now, self.plant.tz)
        v = {inst: s.value_at(local) for inst, s in self.schedules.items()}
        for name in self.proxies:
            if name.endswith("_Occ_Cmd"):
                self.command(name, v[2] if name.startswith("RTU2") else v[1], LOGIC)
        self.command("FCU1_ZNT_SP", v[3], LOGIC)

        oat = self.points["AHU1_OAT"]
        if not oat.fault:
            hot = self.points["HW_Plant_Ena"].pa[LOGIC - 1]
            self.command("HW_Plant_Ena", 1 if oat.value < (18.0 if hot else 16.0) else 0, LOGIC)
            cold = self.points["CHW_Plant_Ena"].pa[LOGIC - 1]
            self.command("CHW_Plant_Ena", 1 if v[1] and oat.value > (14.0 if cold else 16.0) else 0, LOGIC)

        if self.points["HWP1_Sts"].value > 0:
            if dt > 0 and not self.points["HW_DP"].fault:
                out = self.dp_pi.run(self.points["HW_DP_SP"].value - self.points["HW_DP"].value, dt)
                self.command("HWP1_Spd", round(out, 1), LOGIC)
        else:
            self.dp_pi.reset(55)
            self.command("HWP1_Spd", 55.0 if self.points["HWP1_Cmd"].value > 0 else 0.0, LOGIC)
        self.calendar.presentValue = Boolean(any(_covers(ce, local.date()) for ce in self.calendar.dateList))
        for inst, s in self.schedules.items():
            s.presentValue = Real(v[inst]) if SCHEDULES[inst - 1][2] == "real" else Enumerated(int(v[inst]))

    def health(self) -> None:
        n, high = self.plant.noise, "JACE:cpu_high" in self.plant.faults
        down = sum(self.down.values())
        self.cpu.value = round((95 + 3 * n(30)) if high else 14 + 4 * n(30) + 2 * down, 1)
        self.heap.value = round((362 + 4 * n(31)) if high else 212 + 14 * n(31), 1)
        self.mem.value = round((41 + 3 * n(32)) if high else 388 + 5 * n(32), 1)

    def alarms(self, dt: float) -> None:
        for p in self.points.values():
            if p.limits is None:
                continue
            lo, hi = p.limits
            band = 1.0 if p.alarm else 0.0   # deadband
            if p.kind[0] == "A":
                bad = (lo is not None and p.value < lo + band) or (hi is not None and p.value > hi - band)
            else:
                bad = p.value == hi
            if p.fault or (p.name == "HW_HWS_T" and not self.points["HW_Plant_Ena"].value):
                bad = False     # the low hot water alarm is inhibited while the plant is off
            held = self._alarm_for[p.name] = self._alarm_for.get(p.name, 0.0) + dt if bad else 0.0
            alarm = bad and (p.alarm or held >= 10)
            if alarm != p.alarm:
                p.alarm = alarm
                if self.live:
                    self.event(f"{p.name} {'in alarm at' if alarm else 'back to normal at'} {p.value:g}")

    def log_histories(self, now: float) -> None:
        for name, rows in self.records.items():
            p = self.points[name]
            if p.his:
                slot = int(now // p.his)
                if self._last_log.get(name) == slot:
                    continue
                self._last_log[name] = slot
                ts = slot * p.his + 0.004   # finer than the hundredths BACnet carries, like a real station's clock
            else:
                if rows and rows[-1][2] == p.value:
                    continue
                ts = now
            if rows and ts <= rows[-1][0]:
                continue
            rows.append((ts, "null" if p.fault else "real" if p.kind[0] == "A" else "enum", p.value))
            if len(rows) > HISTORY_MAX:
                del rows[: len(rows) - HISTORY_MAX]

    def backfill(self, end: float, days: float, dt: float = 10.0) -> None:
        """Run the building and the station through the recent past, so histories hold real operation."""
        self._make_schedules()
        t = end - days * 86400
        self.plant.now = t
        while t < end:
            t += dt
            self.plant.step(t, dt)
            for px in self.proxies.values():
                px.arrived(px.src.value, px.src.fault)
            self.logic(dt)
            for px in self.proxies.values():
                if px.pending:
                    self._deliver_direct(px)
            self.log_histories(t)

    @staticmethod
    def _deliver_direct(px: Proxy) -> None:
        want = px.pt.active()
        if px.sent and px.src.commandable and (want is None or want[0] != px.sent[0]):
            px.src.command(None, px.sent[0])
        if want:
            px.src.command(want[1], want[0])
        px.sent = want

    # ------------------------------------------------------------ driver: BACnet to the field controllers
    async def drive(self, c: Controller) -> None:
        """Poll one controller for ever, and write to it when the station has something new."""
        wake = self.wake[c.name] = asyncio.Event()
        addr = self.address[c.name]
        mine = [px for px in self.proxies.values() if px.c is c]
        batch = max(3, (c.max_apdu if c.max_apdu < 480 else 480) // 32)
        fails = 0
        while True:
            wake.clear()
            try:
                for px in mine:
                    if px.pending:
                        await self._deliver(addr, px)
                for i in range(0, len(mine), batch):
                    part = mine[i:i + batch]
                    by_id = {(WIRE[px.src.kind], px.src.inst): px for px in part}
                    got: dict = {}
                    params = []
                    for key in by_id:
                        params += [ObjectIdentifier(f"{key[0]},{key[1]}"), ["present-value", "status-flags"]]
                    reply = await asyncio.wait_for(self.app.read_property_multiple(addr, params), 8)
                    for oid, prop, _i, val in reply:
                        got.setdefault((str(oid[0]), int(oid[1])), {})[str(prop)] = val
                    for key, props in got.items():
                        px = by_id[key]
                        px.arrived(number(px.src.kind, props["present-value"]), bool(int(props["status-flags"][1])))
                fails = 0
                self.polled[c.name] = time.time()
                if self.down[c.name]:
                    self.down[c.name] = False
                    self.event(f"{c.name} is back online")
                    for px in mine:
                        px.sent = None      # it may have restarted: send our values again
                    wake.set()
            except asyncio.CancelledError:
                raise
            except BaseException as exc:  # noqa: BLE001 - bacpypes3 raises PDUs that are not Exceptions
                if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                    raise
                fails += 1
                log.debug("%s: %r", c.name, exc)
                if fails >= 2 and not self.down[c.name]:
                    self.down[c.name] = True
                    self.event(f"{c.name} is down: no answer ({exc or exc.__class__.__name__})")
                if self.down[c.name]:
                    for px in mine:
                        px.pt.fault = True  # ASSUMED: a {down} proxy exports with the BACnet fault flag set
            try:
                await asyncio.wait_for(wake.wait(), self.poll_s)
            except asyncio.TimeoutError:
                pass

    async def _deliver(self, addr: Address, px: Proxy) -> None:
        """ASSUMED: the value goes out at the priority of the station's active level, and the level it replaces is
        released, so the field controller's priority array mirrors who is in control at the station."""
        want, oid = px.pt.active(), ObjectIdentifier(f"{WIRE[px.src.kind]},{px.src.inst}")

        async def write(value, prio):
            r = await asyncio.wait_for(self.app.write_property(addr, oid, "present-value", value, None, prio), 8)
            if r is not None:
                raise RuntimeError(str(r))
        if want:
            await write(wire_value(px.src, want[1]), want[0])
        if px.src.commandable:
            if px.sent and (want is None or want[0] != px.sent[0]):
                await write(Null(()), px.sent[0])
        elif want is None:
            await write(wire_value(px.src, px.pt.default), LOGIC)   # no array to release: put the fallback back
        px.sent = want

    # ------------------------------------------------------------ export table
    def _make_schedules(self) -> None:
        self.schedules: dict[int, Schedule] = {}
        # a Niagara CalendarSchedule exports as a Calendar object; the gym schedule refers to it
        self.calendar = CalendarObject(
            objectIdentifier=("calendar", 1), objectName="Holidays", description="Statutory holidays and shutdown", presentValue=False,
            dateList=[CalendarEntry(date=Date((255, m, d, 255))) for m, d in ((1, 1), (7, 1), (12, 25), (12, 26))]
            + [CalendarEntry(dateRange=DateRange(startDate=Date((127, 7, 5, 255)), endDate=Date((127, 7, 9, 255))))])
        for inst, name, kind, on, off, t_on, t_off, desc, writable in SCHEDULES:
            def wire(v, kind=kind):
                return Real(float(v)) if kind == "real" else Enumerated(int(v))
            day = DailySchedule(daySchedule=[TimeValue(time=Time(f"{t_on}:00"), value=wire(on)),
                                             TimeValue(time=Time(f"{t_off}:00"), value=wire(off))])
            exc = []
            if inst == 1:   # closed on Christmas Day
                exc = [SpecialEvent(period=SpecialEventPeriod(calendarEntry=CalendarEntry(date=Date((255, 12, 25, 255)))),
                                    listOfTimeValues=[TimeValue(time=Time("00:00:00"), value=wire(off))], eventPriority=10)]
            if inst == 2:   # closed on every date in the Holidays calendar
                exc = [SpecialEvent(period=SpecialEventPeriod(calendarReference=ObjectIdentifier("calendar,1")),
                                    listOfTimeValues=[TimeValue(time=Time("00:00:00"), value=wire(off))], eventPriority=12)]
            anyday = Date((255, 255, 255, 255))
            s = Schedule(objectIdentifier=("schedule", inst), objectName=name, description=desc, presentValue=wire(off),
                         scheduleDefault=wire(off), effectivePeriod=DateRange(startDate=anyday, endDate=anyday),
                         weeklySchedule=[day] * 5 + [DailySchedule(daySchedule=[])] * 2, exceptionSchedule=exc,
                         listOfObjectPropertyReferences=[], priorityForWriting=16, statusFlags=[0, 0, 0, 0],
                         reliability="noFaultDetected", outOfService=False)
            s._station, s._writable, s._plan = self, writable, None
            self.schedules[inst] = s

    def build(self, tz, instance: int):
        """The station's BACnet server: Local Device, exported points, histories, schedules and the loop."""
        i = NIAGARA_IDENTITY
        self.app = app = make_device(
            tz, instance, self.name, vendor_id=i["vendor_id"], vendor=i["vendor_name"], model=i["model"],
            firmware=i["firmware"], software=i["software"], max_apdu=i["max_apdu"], segmentation="segmentedBoth", revision=16,
            description="SIMULATED Niagara station (niagara-mcp virtual bench)", location="Virtual bench")
        # the alarm class the exported alarm limits point at. It has no recipients: the station sends no notifications
        app.add_object(NotificationClassObject(objectIdentifier=("notificationClass", 1), objectName="defaultAlarmClass",
                                               description="", notificationClass=1, priority=[255, 255, 255],
                                               ackRequired=[0, 0, 0], recipientList=[]))
        counters: dict[str, int] = {}
        for p in self.points.values():
            if not p.inst:
                counters[p.kind] = counters.get(p.kind, 100) + 1
                p.inst = counters[p.kind]
        order = sorted(self.points.values(), key=lambda p: (list(LONG).index(p.kind), p.inst))
        for p in order:
            app.add_object(make_object(p, name=self.display_name(p), on_write=self.on_bacnet_write, allowed=p.export_at))
        self._export_histories(tz)
        app.add_object(self.calendar)
        for s in self.schedules.values():
            app.add_object(s)

        def ref(name):
            p = self.points[name]
            return ObjectPropertyReference(objectIdentifier=(LONG[p.kind], p.inst), propertyIdentifier="presentValue")
        self.loop = LoopObject(
            objectIdentifier=("loop", 1), objectName="HW_DP_Loop", description="Hot water pump speed from loop pressure",
            presentValue=55.0, statusFlags=[0, 0, 0, 0], eventState="normal", outOfService=False, outputUnits="percent",
            manipulatedVariableReference=ref("HWP1_Spd"), controlledVariableReference=ref("HW_DP"),
            controlledVariableValue=0.0, controlledVariableUnits="kilopascals",
            setpointReference=SetpointReference(setpointReference=ref("HW_DP_SP")), setpoint=60.0, action="reverse",
            proportionalConstant=self.dp_pi.kp, integralConstant=round(60 / self.dp_pi.ti, 3), derivativeConstant=0.0, bias=0.0,
            maximumOutput=100.0, minimumOutput=25.0, priorityForWriting=16)
        app.add_object(self.loop)
        return app

    def _export_histories(self, tz) -> None:
        from .. import trendlog

        self.logs: dict[str, TrendLogObject] = {}
        by_inst: dict[int, str] = {}
        for n, name in enumerate(self.records, 1):
            p = self.points[name]
            leaf = name.rsplit(".points.", 1)
            label = f"PM1 {leaf[1]}" if len(leaf) == 2 else name
            self.logs[name] = TrendLogObject(
                objectIdentifier=("trendLog", n), objectName=f"/{self.name}/{label}", description="", enable=True,
                recordCount=0, totalRecordCount=0, bufferSize=HISTORY_MAX, logInterval=int(p.his * 100), stopWhenFull=False,
                statusFlags=[0, 0, 0, 0], eventState="normal",
                logDeviceObjectProperty=DeviceObjectPropertyReference(
                    objectIdentifier=(LONG[p.kind], p.inst), propertyIdentifier="presentValue"))
            by_inst[n] = name
            self.app.add_object(self.logs[name])

        def record(ts, kind, value) -> LogRecord:
            y, mo, d, h, mi, sec, hs = trendlog.from_epoch(ts, tz)
            stamp = DateTime(date=Date((y - 1900, mo, d, date(y, mo, d).isoweekday())), time=Time((h, mi, sec, hs)))
            datum = (LogRecordLogDatum(realValue=float(value)) if kind == "real" else
                     LogRecordLogDatum(enumeratedValue=int(value)) if kind == "enum" else LogRecordLogDatum(nullValue=()))
            return LogRecord(timestamp=stamp, logDatum=datum)

        async def do_ReadRangeRequest(app, apdu) -> None:
            oid = apdu.objectIdentifier
            name = by_inst.get(int(oid[1])) if str(oid[0]) == "trend-log" else None
            if name is None:
                raise ExecutionError("object", "unknown-object")
            if str(apdu.propertyIdentifier) != "log-buffer":
                raise ExecutionError("property", "unknown-property")
            rows, r = self.records[name], apdu.range
            if r is not None and r.byPosition is not None:
                first, count = int(r.byPosition.referenceIndex) - 1, int(r.byPosition.count)
            elif r is not None and r.byTime is not None:
                d, t = r.byTime.referenceTime.date, r.byTime.referenceTime.time
                at = trendlog.to_epoch((d[0] + 1900, d[1], d[2], t[0], t[1], t[2], t[3]), tz)
                first, count = bisect_right([row[0] for row in rows], at), int(r.byTime.count)
            else:   # a Niagara history export does not read by sequence number
                raise ExecutionError("services", "service-request-denied")
            if count <= 0:
                raise ExecutionError("services", "parameter-out-of-range")
            wanted = rows[max(0, first): max(0, first) + count]
            chunk = wanted[:REPLY_RECORDS]
            resp = ReadRangeACK(context=apdu)
            resp.objectIdentifier, resp.propertyIdentifier = oid, apdu.propertyIdentifier
            resp.resultFlags = ResultFlags([int(bool(chunk) and chunk[0] is rows[0]), int(bool(chunk) and chunk[-1] is rows[-1]),
                                            int(len(wanted) > len(chunk))])
            resp.itemCount = len(chunk)
            resp.itemData = ListOf(LogRecord)([record(*row) for row in chunk])
            await app.response(resp)

        self.app.do_ReadRangeRequest = types.MethodType(do_ReadRangeRequest, self.app)

    def refresh_exports(self) -> None:
        """Push values into the BACnet objects once a second, which is also what drives COV notifications."""
        for obj in self.app.objectIdentifier.values():
            if hasattr(obj, "refresh"):
                obj.refresh()
        for name, tl in self.logs.items():
            n = len(self.records[name])
            if tl.recordCount != n:
                tl.recordCount = tl.totalRecordCount = n
        self.loop.presentValue = float(clamp(self.points["HWP1_Spd"].value, 0, 100))
        self.loop.controlledVariableValue = float(self.points["HW_DP"].value)
        self.loop.setpoint = float(self.points["HW_DP_SP"].value)

    # ------------------------------------------------------------ Fox hello
    async def fox(self, ip: str, port: int):
        """Answers the one pre-login Fox hello that niagara-mcp's fox_hello sends. Nothing past the hello exists."""
        off = datetime.now(self.plant.tz)
        std = int((off.utcoffset() - off.dst()).total_seconds() * 1000)
        reply = ("fox a 0 -1 fox hello\n{\nfox.version=s:1.0.1\nid=i:1\n"
                 f"hostName=s:vjace\nhostAddress=s:{ip}\napp.name=s:Station\napp.version=s:{NIAGARA_IDENTITY['firmware']}\n"
                 "vm.name=s:none (simulated station)\nvm.version=s:0\nos.name=s:simulated\nos.version=s:0\n"
                 f"station.name=s:{self.name}\nlang=s:en\ntimeZone=s:{self.tz_name};{std};3600000\n"
                 f"hostId=s:SIMULATED-0000-0000-0000\nbrandId=s:{self.brand}\n}};;\n").encode()

        async def handle(reader, writer):
            try:
                data = await asyncio.wait_for(reader.readuntil(b"};;"), 5)
                if data.startswith(b"fox a 1") and b"fox hello" in data:
                    writer.write(reply)
                    await writer.drain()
            except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, OSError):
                pass
            finally:
                writer.close()
        return await asyncio.start_server(handle, ip, port)

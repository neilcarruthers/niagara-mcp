"""BACnet side of the virtual bench: Pts as BACnet objects, controllers as devices, trunks as routed networks."""

from __future__ import annotations

import asyncio
import datetime as _dt

from bacpypes3.app import Application
from bacpypes3.basetypes import BinaryPV, EngineeringUnits, EventState, PriorityArray, PriorityValue, Reliability, StatusFlags
from bacpypes3.errors import ExecutionError
from bacpypes3.ipv4.link import BBMDLinkLayer, NormalLinkLayer
from bacpypes3.local.cov import COVIncrementCriteria, GenericCriteria
from bacpypes3.local.device import DeviceObject
from bacpypes3.local.object import Object as LocalObject
from bacpypes3 import object as bo
from bacpypes3.pdu import IPv4Address, LocalStation
from bacpypes3.primitivedata import Boolean, CharacterString, Date, Integer, Null, Real, Time, Unsigned
from bacpypes3.vlan import VirtualNetwork
from bacpypes3.vlan.link import VirtualLinkLayer

from .plant import Controller, Pt

LONG = {"AI": "analogInput", "AO": "analogOutput", "AV": "analogValue", "BI": "binaryInput", "BO": "binaryOutput",
        "BV": "binaryValue", "MSI": "multiStateInput", "MSO": "multiStateOutput", "MSV": "multiStateValue"}
WIRE = {k: "".join("-" + c.lower() if c.isupper() else c for c in v) for k, v in LONG.items()}


def wire_value(pt: Pt, v: float):
    """A Pt number as the BACnet primitive that point type carries."""
    if pt.kind[0] == "A":
        return Real(float(v))
    return BinaryPV(1 if v else 0) if pt.kind[0] == "B" else Unsigned(int(v))


def number(kind: str, raw) -> float:
    if kind[0] == "B":
        return 1.0 if str(raw) in ("active", "1") else 0.0
    return float(f"{float(raw):.7g}")


class PtObject(LocalObject):
    """Mixin: a BACnet object that shows a Pt. The Pt is the truth; refresh() copies it here before every read."""

    # bacpypes3 types a binary object's array as optional BinaryPVs, which drops PriorityValues; use the standard type
    priorityArray: PriorityArray

    _pt = None            # the Pt shown (no annotation: bacpypes3 reads those as BACnet properties)
    _on_write = None      # async callback(pt, value or None, priority) used by the station's exports
    _allowed = None       # station exports: priorities listed under BACnet Writable

    def refresh(self) -> None:
        pt = self._pt
        pv = wire_value(pt, pt.value)
        if self.presentValue != pv:
            self.presentValue = pv
        flags = StatusFlags([int(pt.alarm), int(pt.fault), 0, int(pt.oos)])
        if self.statusFlags != flags:
            self.statusFlags = flags
            ev = "fault" if pt.fault else "normal"
            if pt.alarm and not pt.fault:
                if pt.kind[0] == "A" and pt.limits:
                    ev = "highLimit" if pt.limits[1] is not None and pt.value > pt.limits[1] else "lowLimit"
                else:
                    ev = "offnormal"
            self.eventState = EventState(ev)
            self.reliability = Reliability("unreliableOther" if pt.fault else "noFaultDetected")
        if pt.commandable:
            now = tuple(pt.pa)
            if now != getattr(self, "_shown_pa", None):
                self._shown_pa = now
                self.priorityArray = PriorityArray([
                    PriorityValue(null=()) if v is None else PriorityValue(wire_value(pt, v))
                    for v in now])
            rd = wire_value(pt, pt.default)
            if self.relinquishDefault != rd:
                self.relinquishDefault = rd

    async def read_property(self, attr, index=None):
        self.refresh()
        return await super().read_property(attr, index)

    async def write_property(self, attr, value, index=None, priority=None):
        name = attr if isinstance(attr, str) and "-" not in attr else self._property_identifier_class(attr).attr
        pt = self._pt
        if name != "presentValue":
            raise ExecutionError("property", "write-access-denied")
        prio = priority or 16
        if self._allowed is not None:
            # what a Niagara export descriptor does: only the priorities under BACnet Writable
            if prio not in self._allowed:
                raise ExecutionError("property", "write-access-denied")
        elif not pt.writable or prio == 6:
            raise ExecutionError("property", "write-access-denied")
        v = None if value is None or isinstance(value, Null) or value == () else number(pt.kind, value)
        if v is None and not pt.commandable:
            raise ExecutionError("property", "invalid-data-type")
        if v is not None and pt.states and not 1 <= v <= len(pt.states):
            raise ExecutionError("property", "value-out-of-range")
        if self._on_write is not None:
            await self._on_write(pt, v, prio)
        else:
            pt.command(v, prio)
        self.refresh()


def _classes() -> dict:
    out = {}
    for kind, long in LONG.items():
        base = getattr(bo, long[0].upper() + long[1:] + "Object")
        crit = COVIncrementCriteria if kind[0] == "A" else GenericCriteria
        ns = {"_cov_criteria": crit, "__module__": __name__, "_vendor_id": 999}
        out[kind] = type(f"Pt{kind}", (PtObject, base), ns)
    return out


CLASSES = _classes()


def make_object(pt: Pt, *, name: str | None = None, inst: int | None = None, description: str | None = None,
                on_write=None, allowed=None):
    kw = dict(objectIdentifier=(LONG[pt.kind], inst or pt.inst), objectName=name or pt.name,
              description=pt.desc if description is None else description,
              presentValue=wire_value(pt, pt.value), statusFlags=[0, 0, 0, 0], eventState="normal", outOfService=False,
              reliability="noFaultDetected")
    if pt.kind[0] == "A":
        kw.update(units=EngineeringUnits(pt.units), covIncrement=0.1)
    if pt.kind in ("BI", "BO"):
        kw["polarity"] = "normal"
    if pt.states:
        kw.update(numberOfStates=len(pt.states), stateText=[CharacterString(s) for s in pt.states])
    if pt.limits and on_write is not None:   # the station's alarm extensions, as the export shows them
        if pt.kind[0] == "A":
            lo, hi = pt.limits
            kw.update(lowLimit=float(lo if lo is not None else 0), highLimit=float(hi if hi is not None else 0), deadband=1.0,
                      limitEnable=[int(lo is not None), int(hi is not None)], timeDelay=10, eventEnable=[1, 1, 1],
                      notificationClass=1)
        elif pt.kind == "BI":
            kw.update(alarmValue="active", timeDelay=10, eventEnable=[1, 1, 1], notificationClass=1)
    obj = CLASSES[pt.kind](**kw)
    obj._pt, obj._allowed = pt, allowed
    if on_write is not None:
        obj._on_write = on_write
    obj.refresh()
    return obj


class LocalClockDevice(DeviceObject):
    """A device whose clock runs in the site's time zone, whatever this computer is set to."""

    _tz = None

    def _now(self) -> _dt.datetime:
        return _dt.datetime.now(self._tz)

    @property
    def localDate(self):
        n = self._now()
        return Date((n.year - 1900, n.month, n.day, n.isoweekday()))

    @localDate.setter
    def localDate(self, value):
        pass

    @property
    def localTime(self):
        n = self._now()
        return Time((n.hour, n.minute, n.second, n.microsecond // 10000))

    @localTime.setter
    def localTime(self, value):
        pass

    @property
    def utcOffset(self):
        n = self._now()
        return Integer(-int((n.utcoffset() - (n.dst() or _dt.timedelta())).total_seconds() // 60))

    @utcOffset.setter
    def utcOffset(self, value):
        pass

    @property
    def daylightSavingsStatus(self):
        return Boolean(bool(self._now().dst()))

    @daylightSavingsStatus.setter
    def daylightSavingsStatus(self, value):
        pass


def make_device(tz, instance: int, name: str, *, vendor_id: int, vendor: str, model: str, firmware: str, software: str,
                max_apdu: int, segmentation: str, revision: int, description: str, location: str = "") -> Application:
    dev = LocalClockDevice(
        objectIdentifier=("device", instance), objectName=name, vendorIdentifier=vendor_id, vendorName=vendor,
        modelName=model, firmwareRevision=firmware, applicationSoftwareVersion=software, description=description,
        location=location, maxApduLengthAccepted=max_apdu, segmentationSupported=segmentation, protocolRevision=revision,
        databaseRevision=1, apduTimeout=1500, apduSegmentTimeout=1500, numberOfApduRetries=1)
    dev._tz = tz
    app = Application.from_object_list([dev])
    return app


def trunk_name(net: int) -> str:
    return f"mstp-{net}"


def make_trunks(nets) -> dict[int, VirtualNetwork]:
    for n in nets:
        VirtualNetwork._networks.pop(trunk_name(n), None)  # so a second bench in the same process starts clean
    return {n: VirtualNetwork(trunk_name(n)) for n in nets}


def attach(app: Application, net: int, mac: int, numbered: bool) -> VirtualLinkLayer:
    """Put a device on a trunk. A router names the network it is bound to; a field controller does not know it."""
    addr = LocalStation(mac)
    link = VirtualLinkLayer(addr, trunk_name(net))
    app.nsap.bind(link, net=net if numbered else None, address=addr)
    return link


async def attach_ip(app: Application, ip: str, port: int, *, net: int | None = None, bbmd: bool = False):
    addr = IPv4Address(f"{ip}:{port}")
    if bbmd:
        link = BBMDLinkLayer(addr)
        # the BBMD needs its own entry in the table to forward broadcasts to registered foreign devices
        link.add_peer(addr)
    else:
        link = NormalLinkLayer(addr)
    app.nsap.bind(link, net=net, address=addr)
    try:
        await asyncio.wait_for(link.server._local_transport_ready.wait(), 5)
    except asyncio.TimeoutError:
        raise SystemExit(f"Cannot open UDP {ip}:{port}. Another BACnet program may hold it, or that address is not on "
                         "this computer.") from None
    return link


def build_controller(tz, c: Controller) -> Application:
    app = make_device(tz, c.instance, c.name, vendor_id=c.vendor_id, vendor=c.vendor, model=c.model, firmware=c.firmware,
                      software=c.firmware, max_apdu=c.max_apdu, segmentation=c.segmentation, revision=14,
                      description="SIMULATED field controller (niagara-mcp virtual bench)")
    for pt in c.points.values():
        app.add_object(make_object(pt, name=pt.name.rsplit(".", 1)[-1]))
    return app

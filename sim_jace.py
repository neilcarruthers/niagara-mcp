"""Simulated JACE: a BACnet/IP device that looks like a small Niagara export table.

Use it to try the whole stack with no station attached:

    python sim_jace.py                      (listens on 127.0.0.1:47809, device 1001)
    set NIAGARA_MCP_CONFIG=config.sim.yaml  (PowerShell: $env:NIAGARA_MCP_CONFIG="config.sim.yaml")
    python poller.py

It serves health AVs, the two MCP test points, one AHU, two VAVs and a boiler
with a pump. Values drift so history and deadbands have something to record.
It also exports four station histories as Trend Log objects, the way a Niagara
Export Table does, so history copying can be tried too.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import random
import time

# (name, type, instance, units, start value, description, commandable, drift)
POINTS = [
    # JACE health
    ("Sys_CPU_Pct", "AV", 1, "percent", 14.0, "Station CPU usage", False, 4.0),
    ("Sys_Heap_Used_MB", "AV", 2, "noUnits", 212.0, "Java heap used", False, 6.0),
    ("Sys_Heap_Max_MB", "AV", 3, "noUnits", 371.0, "Java heap max", False, 0.0),
    ("Sys_Mem_Free_MB", "AV", 4, "noUnits", 388.0, "Physical memory free", False, 5.0),
    # override test points
    ("MCP_Test_SP", "AV", 10, "degreesCelsius", 21.0, "MCP override test setpoint", True, 0.0),
    ("MCP_Test_Cmd", "BV", 1, None, 0, "MCP override test command", True, 0.0),
    # AHU-1
    ("AHU1_SAT", "AI", 1, "degreesCelsius", 13.2, "Supply air temperature", False, 0.3),
    ("AHU1_RAT", "AI", 2, "degreesCelsius", 22.4, "Return air temperature", False, 0.2),
    ("AHU1_MAT", "AI", 3, "degreesCelsius", 16.8, "Mixed air temperature", False, 0.3),
    ("AHU1_OAT", "AI", 4, "degreesCelsius", -8.5, "Outside air temperature", False, 0.2),
    ("AHU1_DSP", "AI", 5, "pascals", 248.0, "Duct static pressure", False, 6.0),
    ("AHU1_SAT_SP", "AV", 20, "degreesCelsius", 13.0, "Supply air temperature setpoint", True, 0.0),
    ("AHU1_DSP_SP", "AV", 21, "pascals", 250.0, "Duct static pressure setpoint", True, 0.0),
    ("AHU1_SF_Cmd", "BO", 1, None, 1, "Supply fan start/stop", True, 0.0),
    ("AHU1_SF_Sts", "BI", 1, None, 1, "Supply fan status", False, 0.0),
    ("AHU1_SF_Spd", "AO", 1, "percent", 72.0, "Supply fan VFD speed", True, 2.0),
    ("AHU1_CHW_Vlv", "AO", 2, "percent", 0.0, "Chilled water valve", True, 0.0),
    ("AHU1_HW_Vlv", "AO", 3, "percent", 38.0, "Hot water valve", True, 3.0),
    ("AHU1_OA_Dmpr", "AO", 4, "percent", 20.0, "Outside air damper", True, 0.0),
    ("AHU1_Filter_DP", "AI", 6, "pascals", 92.0, "Filter differential pressure", False, 2.0),
    ("AHU1_Misc_7", "AV", 22, "noUnits", 3.0, "", False, 0.0),
    # VAV-2-01
    ("VAV2_01_ZNT", "AI", 10, "degreesCelsius", 21.6, "Zone temperature", False, 0.15),
    ("VAV2_01_ZNT_SP", "AV", 30, "degreesCelsius", 21.5, "Zone temperature setpoint", True, 0.0),
    ("VAV2_01_Flow", "AI", 11, "litersPerSecond", 182.0, "Airflow", False, 8.0),
    ("VAV2_01_Dmpr", "AO", 10, "percent", 44.0, "Damper position command", True, 3.0),
    # VAV-2-04
    ("VAV2_04_ZNT", "AI", 12, "degreesCelsius", 22.3, "Zone temperature", False, 0.15),
    ("VAV2_04_ZNT_SP", "AV", 31, "degreesCelsius", 22.0, "Zone temperature setpoint", True, 0.0),
    ("VAV2_04_Flow", "AI", 13, "litersPerSecond", 240.0, "Airflow", False, 8.0),
    ("VAV2_04_Dmpr", "AO", 11, "percent", 61.0, "Damper position command", True, 3.0),
    # Boiler plant
    ("BLR1_Ena", "BO", 2, None, 1, "Boiler enable", True, 0.0),
    ("BLR1_Sts", "BI", 2, None, 1, "Boiler status", False, 0.0),
    ("BLR1_HWS_T", "AI", 20, "degreesCelsius", 71.5, "Hot water supply temperature", False, 0.4),
    ("BLR1_HWR_T", "AI", 21, "degreesCelsius", 60.2, "Hot water return temperature", False, 0.4),
    ("BLR1_HWS_SP", "AV", 40, "degreesCelsius", 72.0, "Hot water supply setpoint", True, 0.0),
    ("HWP1_Cmd", "BO", 3, None, 1, "Hot water pump start/stop", True, 0.0),
    ("HWP1_Sts", "BI", 3, None, 1, "Hot water pump status", False, 0.0),
    # spare
    ("Spare_AI_3", "AI", 30, "noUnits", 0.0, "Spare", False, 0.0),
]


# Station histories, as Trend Log objects.
# (instance, object name, logged point or None, description, kind, records, seconds between records)
HISTORIES = [
    # the station names the point it logs
    (1, "AHU1_SAT_History", ("AI", 1), "Supply air temperature", "real", 200, 900),
    # Niagara's default object name is the history's path; matched to its point by name
    (2, "/SimJACE/VAV2_01_ZNT", None, "", "real", 96, 900),
    # a binary history logged on change
    (3, "BLR1_Sts_Trend", None, "Boiler status", "binary", 40, 2220),
    # a history with no exported point behind it; it also refuses large requests
    (4, "Elec_Meter_kWh", None, "Main electrical meter", "counter", 60, 3600),
]
REPLY_RECORDS = 12  # records that "fit" in one reply
SMALL_REQUESTS_ONLY = {4: 8}  # history instance -> largest count it accepts


def build_histories(now: float) -> dict[int, list[tuple[float, str, object]]]:
    """Records per history as (epoch seconds, kind, value), oldest first.

    Times sit on the interval's wall-clock boundaries, so a restarted simulator
    serves the same records. The extra 4 ms copies a station whose own clock is
    finer than the hundredths of a second BACnet carries.
    """
    out = {}
    for inst, _name, _ref, _desc, kind, count, step in HISTORIES:
        base = int(now // step) * step
        rows: list[tuple[float, str, object]] = []
        for k in range(count):
            ts = base - (count - 1 - k) * step + 0.004
            if kind == "real":
                rows.append((ts, "real", round(13.0 + 2.0 * math.sin(k / 9.0) + (inst - 1) * 8.5, 2)))
            elif kind == "binary":
                rows.append((ts, "enum", k % 2))
            else:
                rows.append((ts, "unsigned", 48200 + k * 37))
        if inst == 2:
            rows[50] = (rows[50][0], "null", None)  # a sample the station could not read
            rows.insert(31, (rows[30][0] + 450, "status", "log-interrupted"))
        out[inst] = rows
    return out


def install_histories(app, tz, store: dict) -> dict:
    """Add the Trend Log objects and a ReadRange service that serves their buffers."""
    import types

    from BAC0.core.devices.local.object import TrendLogObject
    from bacpypes3.apdu import ReadRangeACK
    from bacpypes3.basetypes import DateTime, DeviceObjectPropertyReference, LogRecord, LogRecordLogDatum, LogStatus
    from bacpypes3.basetypes import ResultFlags
    from bacpypes3.constructeddata import ListOf
    from bacpypes3.errors import ExecutionError
    from bacpypes3.primitivedata import Date, ObjectIdentifier, Time

    import trendlog

    long = {"AI": "analog-input", "AV": "analog-value", "BI": "binary-input"}
    objects = {}
    for inst, name, ref, desc, _kind, _count, step in HISTORIES:
        kwargs = dict(
            objectIdentifier=("trendLog", inst), objectName=name, description=desc, enable=True,
            recordCount=len(store[inst]), totalRecordCount=len(store[inst]), bufferSize=5000,
            logInterval=step * 100, stopWhenFull=False, statusFlags=[0, 0, 0, 0], eventState="normal",
        )
        if ref:
            kwargs["logDeviceObjectProperty"] = DeviceObjectPropertyReference(
                objectIdentifier=ObjectIdentifier(f"{long[ref[0]]},{ref[1]}"), propertyIdentifier="presentValue")
        objects[inst] = TrendLogObject(**kwargs)
        app.add_object(objects[inst])

    def record(ts: float, kind: str, value) -> LogRecord:
        y, mo, d, h, mi, sec, hs = trendlog.from_epoch(ts, tz)
        weekday = __import__("datetime").date(y, mo, d).isoweekday()
        stamp = DateTime(date=Date((y - 1900, mo, d, weekday)), time=Time((h, mi, sec, hs)))
        if kind == "real":
            datum = LogRecordLogDatum(realValue=float(value))
        elif kind == "enum":
            datum = LogRecordLogDatum(enumeratedValue=int(value))
        elif kind == "unsigned":
            datum = LogRecordLogDatum(unsignedValue=int(value))
        elif kind == "status":
            datum = LogRecordLogDatum(logStatus=LogStatus([0, 0, 1]))
        else:
            datum = LogRecordLogDatum(nullValue=())
        return LogRecord(timestamp=stamp, logDatum=datum)

    async def do_ReadRangeRequest(self, apdu) -> None:
        objid = apdu.objectIdentifier
        inst = int(objid[1])
        if str(objid[0]) != "trend-log" or inst not in store:
            raise ExecutionError("object", "unknown-object")
        if str(apdu.propertyIdentifier) != "log-buffer":
            raise ExecutionError("property", "unknown-property")
        rows = store[inst]
        r = apdu.range
        if r is not None and r.byPosition is not None:
            first, count = int(r.byPosition.referenceIndex) - 1, int(r.byPosition.count)
        elif r is not None and r.byTime is not None:
            d, t = r.byTime.referenceTime.date, r.byTime.referenceTime.time
            ref = trendlog.to_epoch((d[0] + 1900, d[1], d[2], t[0], t[1], t[2], t[3]), tz)
            first = next((i for i, row in enumerate(rows) if row[0] > ref), len(rows))
            count = int(r.byTime.count)
        else:
            # by sequence number: a standard Niagara history export does not offer it
            raise ExecutionError("services", "service-request-denied")
        if count <= 0 or count > SMALL_REQUESTS_ONLY.get(inst, 10**6):
            raise ExecutionError("services", "parameter-out-of-range")
        wanted = rows[max(0, first): max(0, first) + count] if first < len(rows) else []
        chunk = wanted[:REPLY_RECORDS]
        resp = ReadRangeACK(context=apdu)
        resp.objectIdentifier = objid
        resp.propertyIdentifier = apdu.propertyIdentifier
        resp.resultFlags = ResultFlags([
            1 if chunk and chunk[0] is rows[0] else 0,
            1 if chunk and chunk[-1] is rows[-1] else 0,
            1 if len(wanted) > len(chunk) else 0,
        ])
        resp.itemCount = len(chunk)
        resp.itemData = ListOf(LogRecord)([record(*row) for row in chunk])
        await self.response(resp)

    app.do_ReadRangeRequest = types.MethodType(do_ReadRangeRequest, app)
    return objects


def build_objects():
    from bacpypes3.basetypes import EngineeringUnits
    from bacpypes3.local.analog import AnalogInputObject, AnalogOutputObject, AnalogValueObject
    from bacpypes3.local.binary import BinaryInputObject, BinaryOutputObject, BinaryValueObject
    from bacpypes3.local.cmd import Commandable

    class CmdAV(Commandable, AnalogValueObject):
        pass

    class CmdBV(Commandable, BinaryValueObject):
        pass

    plain = {"AI": AnalogInputObject, "AV": AnalogValueObject, "BI": BinaryInputObject, "BV": BinaryValueObject}
    # bacpypes3 output objects are commandable already
    cmd = {"AV": CmdAV, "AO": AnalogOutputObject, "BV": CmdBV, "BO": BinaryOutputObject}
    long = {
        "AI": "analogInput", "AO": "analogOutput", "AV": "analogValue",
        "BI": "binaryInput", "BO": "binaryOutput", "BV": "binaryValue",
    }
    objects = []
    for name, typ, inst, units, start, desc, commandable, drift in POINTS:
        analog = typ.startswith("A")
        pv = float(start) if analog else ("active" if start else "inactive")
        kwargs = dict(
            objectIdentifier=(long[typ], inst),
            objectName=name,
            presentValue=pv,
            description=desc,
            statusFlags=[0, 0, 0, 0],
            eventState="normal",
            outOfService=False,
        )
        if analog:
            kwargs["units"] = EngineeringUnits(units)
        if typ in ("BI", "BO"):
            kwargs["polarity"] = "normal"
        if commandable:
            kwargs["relinquishDefault"] = pv
            obj = cmd[typ](**kwargs)
        else:
            obj = plain[typ](**kwargs)
        objects.append((obj, start, drift, analog, commandable))
    return objects


async def main() -> None:
    ap = argparse.ArgumentParser(description="Simulated JACE (BACnet/IP)")
    ap.add_argument("--ip", default="127.0.0.1/24")
    ap.add_argument("--port", type=int, default=47809)
    ap.add_argument("--instance", type=int, default=1001)
    ap.add_argument("--tz", default="America/Edmonton", help="the simulated station's time zone")
    ap.add_argument("--no-histories", action="store_true", help="export no Trend Log objects")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    import BAC0

    BAC0.log_level("silence" if args.quiet else "error", log_this=False)
    bacnet = BAC0.start(ip=args.ip, port=args.port, deviceId=args.instance, localObjName="SimJACE", ping=False)
    app = bacnet.this_application.app
    objects = build_objects()
    for obj, *_ in objects:
        app.add_object(obj)
    store: dict = {}
    logs: dict = {}
    if not args.no_histories:
        from zoneinfo import ZoneInfo

        store = build_histories(time.time())
        logs = install_histories(app, ZoneInfo(args.tz), store)
    print(f"Simulated JACE up: {args.ip.split('/')[0]}:{args.port}, device {args.instance}, {len(objects)} points, "
          f"{len(logs)} histories", flush=True)

    sat = next(obj for obj, *_ in objects if obj.objectName == "AHU1_SAT")
    t0 = time.time()
    tick = 0
    try:
        while True:
            await asyncio.sleep(2)
            tick += 1
            phase = (time.time() - t0) / 90.0
            for obj, start, drift, analog, commandable in objects:
                if not analog or not drift or commandable:
                    continue
                wave = math.sin(phase + hash(obj.objectName) % 7) * drift
                obj.presentValue = round(float(start) + wave + random.uniform(-drift, drift) * 0.15, 2)
            if logs and tick % 3 == 0:
                # the supply air history keeps logging, so there is always something new to copy
                store[1].append((time.time(), "real", float(sat.presentValue)))
                logs[1].recordCount = logs[1].totalRecordCount = len(store[1])
    finally:
        await bacnet._disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

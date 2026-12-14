"""Simulated JACE: a BACnet/IP device that looks like a small Niagara export table.

Use it to try the whole stack with no station attached:

    niagara-mcp-sim                      (listens on 127.0.0.1:47809, device 1001)
    set NIAGARA_MCP_CONFIG=config.sim.yaml  (PowerShell: $env:NIAGARA_MCP_CONFIG="config.sim.yaml")
    niagara-mcp-poller

It serves health AVs, the two MCP test points, one AHU, two VAVs and a boiler
with a pump. Values drift so history and deadbands have something to record.
It also exports four station histories as Trend Log objects, the way a Niagara
Export Table does, so history copying can be tried too.

    --extras    also serve a rooftop unit with planted faults (stuck sensor, heating
                and cooling together, fan that never proves, short-cycling
                compressor, out-of-range sensor), points in alarm, an exhaust fan
                whose status follows its command (for commissioning tests) and
                three BACnet Schedule objects
    --generic   be a plain BACnet controller instead of a JACE: one VAV box, no
                health points and no histories (for multi-station tests)
    --niagara   behave like a Niagara 4 BACnet export instead of a generic JACE stand-in: the
                station's own identity strings, multistate exports, points that refuse writes at
                the wrong priority, slot-path object names. Sources are in the NIAGARA_* comments.
    --niagara-no-export
                --niagara with the BACnet licence's export attribute off: the station exports
                only its Device object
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


# --extras: equipment with planted faults, alarms and a fan that proves (commissioning).
EXTRA_POINTS = [
    ("RTU2_SAT", "AI", 40, "degreesCelsius", 18.0, "Supply air temperature", False, 0.0),  # stuck: never changes
    ("RTU2_SAT_SP", "AV", 50, "degreesCelsius", 13.0, "Supply air temperature setpoint", True, 0.0),
    ("RTU2_HW_Vlv", "AO", 20, "percent", 45.0, "Heating valve", True, 0.0),
    ("RTU2_CHW_Vlv", "AO", 21, "percent", 40.0, "Cooling valve", True, 0.0),  # open with the heating valve
    ("RTU2_SF_Cmd", "BO", 10, None, 1, "Supply fan start/stop", True, 0.0),
    ("RTU2_SF_Sts", "BI", 10, None, 0, "Supply fan status", False, 0.0),     # never proves
    ("RTU2_Comp_Sts", "BI", 11, None, 0, "Compressor status", False, 0.0),   # short-cycles
    ("RTU2_Filter_DP", "AI", 41, "pascals", 310.0, "Filter differential pressure", False, 1.0),  # in alarm
    ("RTU2_OAT", "AI", 42, "degreesCelsius", 250.0, "Outside air temperature", False, 0.0),  # out of range
    ("RTU2_ZNT", "AI", 43, "degreesCelsius", 22.0, "Zone temperature", False, 0.1),  # alarm that clears
    ("EF1_Cmd", "BO", 12, None, 0, "Exhaust fan start/stop", True, 0.0),
    ("EF1_Sts", "BI", 12, None, 0, "Exhaust fan status", False, 0.0),        # follows EF1_Cmd after 2 s
    ("Main_kW", "AI", 44, "kilowatts", 85.0, "Main electrical demand", False, 8.0),
    ("Main_kWh", "AI", 45, "kilowattHours", 152340.0, "Main electrical energy", False, 0.0),  # counts up
    # utility meters: a chilled-water BTU meter (tons and ton-hours), a heating-water BTU meter,
    # gas and domestic water totalizers. They count up; the loop flow and supply temperature are not meters.
    ("CHW_BTU_Tons", "AI", 46, "tonsRefrigeration", 42.0, "Chilled water BTU meter load", False, 4.0),
    ("CHW_BTU_TonHr", "AI", 47, "tonHours", 88210.0, "Chilled water BTU meter energy", False, 0.0),
    ("HW_BTU_kBTU", "AI", 48, "kiloBtus", 5120400.0, "Heating water BTU meter energy", False, 0.0),
    ("Gas_Meter_m3", "AI", 49, "cubicMeters", 31877.0, "Natural gas meter", False, 0.0),
    ("DCW_Meter_m3", "AI", 50, "cubicMeters", 9421.0, "Domestic cold water meter", False, 0.0),
]
# totalizers that count up every tick: name -> amount added per 2 s
TOTALIZERS = {"HW_BTU_kBTU": 0.9, "Gas_Meter_m3": 0.004, "DCW_Meter_m3": 0.0012}
ALARM_ALWAYS = {"RTU2_Filter_DP"}
ALARM_WINDOW = {"RTU2_ZNT": (8.0, 30.0)}  # in alarm from 8 s to 30 s after start
FAULT_ALWAYS = {"RTU2_OAT"}

# Exceptions on Occ_Sched_AHU1: closed every Christmas Day (priority 10)
SCHEDULE_EXCEPTIONS = {1: [("*-12-25", 10, [("00:00", 0)])]}

# (instance, name, values: (type, on, off), weekday on/off times, description)
SCHEDULES = [
    (1, "Occ_Sched_AHU1", ("enumerated", 1, 0), ("07:00", "18:00"), "AHU-1 occupancy"),
    (2, "Occ_Sched_Lobby", ("enumerated", 1, 0), ("06:00", "22:00"), "Lobby lighting occupancy"),
    (3, "ZN_SP_Sched", ("real", 21.0, 18.0), ("07:30", "17:30"), "Zone setpoint schedule"),
]

# --generic: a plain BACnet VAV controller
GENERIC_POINTS = [
    ("VAV3_ZNT", "AI", 1, "degreesCelsius", 22.8, "Zone temperature", False, 0.15),
    ("VAV3_ZNT_SP", "AV", 1, "degreesCelsius", 22.0, "Zone temperature setpoint", True, 0.0),
    ("VAV3_Flow", "AI", 2, "litersPerSecond", 140.0, "Airflow", False, 6.0),
    ("VAV3_Dmpr", "AO", 1, "percent", 35.0, "Damper position command", True, 2.0),
]


# --niagara: what a Niagara 4 station's BACnet export looks like, as far as it is documented or was seen.
# Each entry below says where the behaviour comes from. This is a model, not a recording: nobody has captured
# a Niagara 4 station's device object on the wire yet (see the README, "What has been tested").
#
# Identity. Vendor 36, Vendor_Name "Tridium", Max APDU 480 and segmentation both ways are what a NiagaraAX
# station sent in a public plugfest capture (plugfest-tridium-1.pcap: Model_Name "NiagaraAX Station",
# Firmware_Revision "3.6.38", Application_Software_Version "Tridium 3.6.38"). Niagara 4 stations, as public
# internet-scan banners show them (Shodan bacnet banners, several N4 releases 4.3 to 4.14): Vendor_Name "Tridium",
# Model_Name "Niagara4 Station" (no space), Firmware_Revision the dotted build, Application_Software_Version
# "Tridium <build>", Description "Local BACnet Device object". The build "4.14.0.162" is the bench JACE's.
# Max APDU 480 is from the AX capture; an N4 station's Max APDU has not been seen.
NIAGARA_IDENTITY = {
    "vendor_id": 36,
    "vendor_name": "Tridium",
    "model": "Niagara4 Station",
    "firmware": "4.14.0.162",
    "software": "Tridium 4.14.0.162",
    "max_apdu": 480,
}

# Writes. Niagara's BACnet Guide (4.15, topic "Configuring exported objects for write") says a point accepts a
# BACnet write only if the descriptor lists that priority under BACnet Writable (and the BACnet user may write the
# point's category); bench JACE 4.14 answered WRITE_ACCESS_DENIED otherwise. So a commandable point carries the
# set of priorities it accepts, and a write (or a release) at any other priority is refused.
# (name, type, instance, units, start, description, writable priorities, extra)
#   extra: state text for multistate objects, or None
NIAGARA_SLOT = "Drivers.BacnetNetwork.PS3HD-R-D-N.points."
NIAGARA_POINTS = [
    # the two test points, exported with the Prioritized descriptors and BACnet Writable = 8 (README, Station prep)
    ("MCP_Test_SP", "AV", 10, "degreesCelsius", 21.0, "MCP override test setpoint", {8}, None),
    ("MCP_Test_Cmd", "BV", 1, None, 0, "MCP override test command", {8}, None),
    # a commandable AV exported with BACnet Writable = 10 only: the usual "someone wrote 8 in the guide, the
    # descriptor says 10" mistake. A priority-8 write is denied; a priority-10 write would work.
    ("MCP_Test_P10", "AV", 11, "degreesCelsius", 20.0, "Commandable, but only priority 10 is BACnet Writable", {10}, None),
    # Multistate. Guide, topic "Types of objects to export": an EnumPoint/EnumWritable exports as MSI/MSV only if its
    # range starts at 1 and is contiguous; BACnet state numbers are therefore 1..N and State_Text has N entries.
    # The writable one is an EnumWritable exported with the Multi-State Value Prioritized descriptor.
    ("MCP_Test_Mode", "MSV", 1, None, 1, "Mode command (EnumWritable)", {8}, ["Off", "Eco", "Comfort", "Boost"]),
    ("AHU1_Mode_Sts", "MSI", 1, None, 2, "Operating mode (EnumPoint)", set(), ["Off", "Heating", "Cooling"]),
    # Object Name defaults to the full component path (guide, every descriptor topic: path under Config, '.'
    # delimited); the bench JACE exported exactly such names. The meter's kWh and Hz points came out as no-units
    # on the bench JACE (the facets carried the units, the export did not), the amps and volts kept theirs.
    (NIAGARA_SLOT + "Current CH1 A", "AI", 101, "amperes", 12.4, "", set(), None),
    (NIAGARA_SLOT + "Voltage L1-N", "AI", 102, "volts", 121.3, "", set(), None),
    (NIAGARA_SLOT + "Active Power", "AI", 103, "kilowatts", 3.2, "", set(), None),
    (NIAGARA_SLOT + "Active Energy", "AI", 104, "noUnits", 48210.5, "", set(), None),
    (NIAGARA_SLOT + "Frequency", "AI", 105, "noUnits", 60.0, "", set(), None),
]
# the health points are exported with short names, as the README's station prep asks
NIAGARA_HEALTH = [p for p in POINTS if p[0].startswith("Sys_")]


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

    from . import trendlog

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


def build_schedules(app) -> list:
    """BACnet Schedule objects (weekdays on/off, weekends empty) that write to nothing."""
    from bacpypes3.basetypes import CalendarEntry, DailySchedule, DateRange, SpecialEvent, SpecialEventPeriod, TimeValue
    from bacpypes3.local.schedule import ScheduleObject
    from bacpypes3.primitivedata import Date, Enumerated, Real, Time

    out = []
    for inst, name, (kind, on, off), (t_on, t_off), desc in SCHEDULES:
        def wire(v, kind=kind):
            return Real(v) if kind == "real" else Enumerated(v)

        weekday = DailySchedule(daySchedule=[TimeValue(time=Time(f"{t_on}:00"), value=wire(on)),
                                             TimeValue(time=Time(f"{t_off}:00"), value=wire(off))])
        weekly = [weekday] * 5 + [DailySchedule(daySchedule=[]), DailySchedule(daySchedule=[])]
        exceptions = []
        for when, prio, program in SCHEDULE_EXCEPTIONS.get(inst, []):
            y, m, d = when.split("-")
            date = Date((255 if y == "*" else int(y) - 1900, int(m), int(d), 255))
            exceptions.append(SpecialEvent(
                period=SpecialEventPeriod(calendarEntry=CalendarEntry(date=date)),
                listOfTimeValues=[TimeValue(time=Time(f"{tm}:00"), value=wire(v)) for tm, v in program],
                eventPriority=prio))
        obj = ScheduleObject(
            objectIdentifier=("schedule", inst), objectName=name, description=desc,
            presentValue=wire(off), scheduleDefault=wire(off),
            effectivePeriod=DateRange(startDate=Date((255, 255, 255, 255)), endDate=Date((255, 255, 255, 255))),
            weeklySchedule=weekly, exceptionSchedule=exceptions, listOfObjectPropertyReferences=[], priorityForWriting=16,
            statusFlags=[0, 0, 0, 0], reliability="noFaultDetected", outOfService=False,
        )
        app.add_object(obj)
        out.append(obj)
    return out


def build_objects(points=None):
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
    for name, typ, inst, units, start, desc, commandable, drift in (points or POINTS):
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


def build_control_objects():
    """--extras: a Loop object (RTU2's discharge air loop on the heating valve) and intrinsic alarm limits on
    the filter pressure, for read_control_details and infer_sequence."""
    from bacpypes3.basetypes import ObjectPropertyReference, SetpointReference
    from bacpypes3.local.object import Object as _Object
    from bacpypes3.object import LoopObject as _LoopObject

    class LoopObject(_Object, _LoopObject):
        pass

    def ref(otype, inst):
        return ObjectPropertyReference(objectIdentifier=(otype, inst), propertyIdentifier="presentValue")

    loop = LoopObject(
        objectIdentifier=("loop", 1), objectName="RTU2_SAT_Loop", description="Discharge air temperature loop",
        presentValue=45.0, statusFlags=[0, 0, 0, 0], eventState="normal", outOfService=False,
        outputUnits="percent", manipulatedVariableReference=ref("analogOutput", 20),
        controlledVariableReference=ref("analogInput", 40), controlledVariableValue=18.0,
        controlledVariableUnits="degreesCelsius", setpointReference=SetpointReference(setpointReference=ref("analogValue", 50)),
        setpoint=13.0, action="reverse", proportionalConstant=4.0, integralConstant=0.2, derivativeConstant=0.0,
        bias=0.0, maximumOutput=100.0, minimumOutput=0.0, priorityForWriting=16)
    return [loop]


def build_niagara_objects():
    """The --niagara export: points that accept BACnet writes only at their BACnet Writable priorities, multistate
    exports, and slot-path object names. Returns the same (object, start, drift, analog, commandable) rows as
    build_objects()."""
    from bacpypes3.basetypes import EngineeringUnits
    from bacpypes3.errors import ExecutionError
    from bacpypes3.local.analog import AnalogInputObject, AnalogValueObject
    from bacpypes3.local.binary import BinaryValueObject
    from bacpypes3.local.cmd import Commandable
    from bacpypes3.local.multistate import MultiStateInputObject, MultiStateValueObject
    from bacpypes3.primitivedata import CharacterString

    writable_at: dict[str, frozenset] = {}  # object identifier -> priorities its descriptor lists under BACnet Writable

    class WritableAt:
        """Refuses present-value writes (and releases) at priorities the descriptor's BACnet Writable lacks."""

        async def write_property(self, attr, value, index=None, priority=None):
            allowed = writable_at.get(str(self.objectIdentifier), frozenset())
            if str(attr).replace("-", "").lower() == "presentvalue" and (priority or 16) not in allowed:
                # WRITE_ACCESS_DENIED is an Error-Class PROPERTY code in the standard; that is what bench JACE 4.14 returned
                raise ExecutionError("property", "write-access-denied")
            await super().write_property(attr, value, index, priority)

    class NAV(WritableAt, Commandable, AnalogValueObject):
        pass

    class NBV(WritableAt, Commandable, BinaryValueObject):
        pass

    class NMSV(WritableAt, Commandable, MultiStateValueObject):
        pass

    long = {"AI": "analogInput", "AV": "analogValue", "BV": "binaryValue", "MSV": "multiStateValue", "MSI": "multiStateInput"}
    objects = []
    for name, typ, inst, units, start, desc, writable, states in NIAGARA_POINTS:
        kwargs = dict(objectIdentifier=(long[typ], inst), objectName=name, description=desc,
                      statusFlags=[0, 0, 0, 0], eventState="normal", outOfService=False)
        analog = typ in ("AI", "AV")
        if analog:
            kwargs.update(presentValue=float(start), units=EngineeringUnits(units))
        elif typ == "BV":
            kwargs["presentValue"] = "active" if start else "inactive"
        else:
            kwargs.update(presentValue=int(start), numberOfStates=len(states),
                          stateText=[CharacterString(t) for t in states])
        if typ in ("AV", "BV", "MSV"):
            kwargs["relinquishDefault"] = kwargs["presentValue"]
            cls = {"AV": NAV, "BV": NBV, "MSV": NMSV}[typ]
            obj = cls(**kwargs)
            writable_at[str(obj.objectIdentifier)] = frozenset(writable)
        else:
            obj = (AnalogInputObject if typ == "AI" else MultiStateInputObject)(**kwargs)
        objects.append((obj, start, 0.5 if name.endswith("Current CH1 A") else 0.0, analog, typ in ("AV", "BV", "MSV")))
    return objects


async def _serve() -> None:
    ap = argparse.ArgumentParser(description="Simulated JACE (BACnet/IP)")
    ap.add_argument("--ip", default="127.0.0.1/24")
    ap.add_argument("--port", type=int, default=47809)
    ap.add_argument("--instance", type=int, default=1001)
    ap.add_argument("--tz", default="America/Edmonton", help="the simulated station's time zone")
    ap.add_argument("--no-histories", action="store_true", help="export no Trend Log objects")
    ap.add_argument("--extras", action="store_true", help="add faults, alarms, a proving fan and schedules")
    ap.add_argument("--generic", action="store_true", help="a plain BACnet VAV controller, not a JACE")
    ap.add_argument("--niagara", action="store_true",
                    help="behave like a Niagara 4 export: its identity, multistate, write denial, slot-path names")
    ap.add_argument("--niagara-no-export", action="store_true",
                    help="--niagara with the BACnet licence's export attribute off: only the Device object is exported")
    ap.add_argument("--vendor-id", type=int, help="BACnet vendor identifier to report (vendor bolt-on tests)")
    ap.add_argument("--vendor-name", help="vendor-name to report")
    ap.add_argument("--model", help="model-name to report")
    ap.add_argument("--firmware", help="firmware-revision and application-software-version to report")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    args.niagara = args.niagara or args.niagara_no_export

    import BAC0

    BAC0.log_level("silence" if args.quiet else "error", log_this=False)
    bacnet = BAC0.start(ip=args.ip, port=args.port, deviceId=args.instance,
                        localObjName="SimVAV" if args.generic else "SimJACE", ping=False)
    app = bacnet.this_application.app
    dev = app.device_object
    if args.generic:
        dev.vendorName, dev.modelName = "Simulated Controls", "SimVAV-100"
        dev.applicationSoftwareVersion = dev.firmwareRevision = "2.3.1"
    else:
        dev.vendorName, dev.modelName = "Tridium (simulated)", "SimJACE"
        dev.applicationSoftwareVersion = dev.firmwareRevision = "4.14.0.162"
    if args.niagara:
        ident = NIAGARA_IDENTITY
        dev.vendorIdentifier, dev.vendorName, dev.modelName = ident["vendor_id"], ident["vendor_name"], ident["model"]
        dev.firmwareRevision, dev.applicationSoftwareVersion = ident["firmware"], ident["software"]
        dev.maxApduLengthAccepted = ident["max_apdu"]
        dev.segmentationSupported = "segmentedBoth"
    if args.vendor_id is not None:
        dev.vendorIdentifier = args.vendor_id
    if args.vendor_name:
        dev.vendorName = args.vendor_name
    if args.model:
        dev.modelName = args.model
    if args.firmware:
        dev.applicationSoftwareVersion = dev.firmwareRevision = args.firmware
    if args.generic:
        points = GENERIC_POINTS
    else:
        points = POINTS + (EXTRA_POINTS if args.extras else [])
    if args.niagara_no_export:
        # Guide, topic "Limits imposed by the BACnet licenses": with the licence's export attribute false only
        # the Device object is exported (every descriptor is in fault, "Server capability not licensed").
        objects = []
        for extra_obj in [o for o in app.objectIdentifier.values() if o is not dev]:  # BAC0's Network Port object
            app.delete_object(extra_obj)
    elif args.niagara:
        objects = build_objects(NIAGARA_HEALTH) + build_niagara_objects()
    else:
        objects = build_objects(points)
    for obj, *_ in objects:
        app.add_object(obj)
    if args.extras and not args.generic and not args.niagara:
        for obj in build_control_objects():
            app.add_object(obj)
        fdp = next((o for o, *_ in objects if o.objectName == "RTU2_Filter_DP"), None)
        if fdp is not None:
            fdp.highLimit = 250.0
            fdp.lowLimit = 0.0
            fdp.deadband = 10.0
            fdp.limitEnable = [1, 1]
            fdp.timeDelay = 60
    schedules = build_schedules(app) if args.extras and not args.generic else []
    by_name = {obj.objectName: obj for obj, *_ in objects}
    store: dict = {}
    logs: dict = {}
    if not args.no_histories and not args.generic and not args.niagara:
        from zoneinfo import ZoneInfo

        store = build_histories(time.time())
        logs = install_histories(app, ZoneInfo(args.tz), store)
    print(f"Simulated {'controller' if args.generic else 'Niagara station' if args.niagara else 'JACE'} up: {args.ip.split('/')[0]}:{args.port}, "
          f"device {args.instance}, {len(objects)} points, {len(logs)} histories, {len(schedules)} schedules", flush=True)

    sat = by_name.get("AHU1_SAT")
    from bacpypes3.basetypes import EventState, StatusFlags

    def set_alarm(obj, on: bool, kind: str = "in-alarm") -> None:
        bit = 0 if kind == "in-alarm" else 1
        flags = [0, 0, 0, 0]
        flags[bit] = 1 if on else 0
        obj.statusFlags = StatusFlags(flags)
        obj.eventState = EventState("highLimit" if on and kind == "in-alarm" else "fault" if on else "normal")
        if kind == "fault":
            obj.reliability = "overRange" if on else "noFaultDetected"

    for name in ALARM_ALWAYS:
        if name in by_name:
            set_alarm(by_name[name], True)
    for name in FAULT_ALWAYS:
        if name in by_name:
            set_alarm(by_name[name], True, "fault")
    ef_changed: list[float] = []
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
            if args.extras and not args.generic:
                elapsed = time.time() - t0
                for name, (a, b) in ALARM_WINDOW.items():
                    set_alarm(by_name[name], a <= elapsed < b)
                comp = by_name["RTU2_Comp_Sts"]
                comp.presentValue = "inactive" if str(comp.presentValue) == "active" else "active"
                # the exhaust fan proves about 2 s after its command changes
                kw, kwh = by_name["Main_kW"], by_name["Main_kWh"]
                kwh.presentValue = round(float(kwh.presentValue) + float(kw.presentValue) * 2.0 / 3600.0, 3)
                tons, tonhr = by_name["CHW_BTU_Tons"], by_name["CHW_BTU_TonHr"]
                tonhr.presentValue = round(float(tonhr.presentValue) + float(tons.presentValue) * 2.0 / 3600.0, 4)
                for name, step in TOTALIZERS.items():
                    by_name[name].presentValue = round(float(by_name[name].presentValue) + step, 4)
                cmd, sts = by_name["EF1_Cmd"], by_name["EF1_Sts"]
                if str(cmd.presentValue) != str(sts.presentValue):
                    ef_changed.append(time.time())
                    if time.time() - ef_changed[0] >= 2:
                        sts.presentValue = cmd.presentValue
                        ef_changed.clear()
                else:
                    ef_changed.clear()
            if logs and sat is not None and tick % 3 == 0:
                # the supply air history keeps logging, so there is always something new to copy
                store[1].append((time.time(), "real", float(sat.presentValue)))
                logs[1].recordCount = logs[1].totalRecordCount = len(store[1])
    finally:
        await bacnet._disconnect()


def main() -> None:
    try:
        asyncio.run(_serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

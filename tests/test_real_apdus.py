"""Checks of niagara-mcp's BACnet encoding and decoding against REAL captured traffic.

    python tests/test_real_apdus.py

The APDUs in tests/fixtures/real_apdus.json come from the public BACnet captures at kargs.net/captures (Steve
Karg's collection; plugfest and bench traffic from other vendors' devices, not from Niagara stations). Each fixture
names its capture file and frame number. Nothing here needs tshark, a network or a simulator.

Two kinds of check:

* DECODE: a real reply is fed to the same niagara-mcp method that would have received it from a station
  (`read_schedule`, `read_log_page`, `read_present_values`, `read_priority_array` ...). Only the socket is replaced:
  the bytes go through bacpypes3's own APDU decoding and then through niagara-mcp's conversion code.
  Several real replies are ReadPropertyMultiple answers; the schedule ones are re-wrapped as the ReadProperty-ACKs
  niagara-mcp asks for, with the property value bytes untouched.
* ENCODE: the request niagara-mcp builds for the same operation is encoded and compared with the request in the
  capture, byte for byte where the values match and tag for tag where they cannot.

Where niagara-mcp has no code (AcknowledgeAlarm, GetEventInformation, event notifications) nothing can be checked
against it; two library-level checks show the pinned bacpypes3 decodes the real GetEventInformation exchange.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)

from bacpypes3.app import Application  # noqa: E402
from bacpypes3.apdu import (  # noqa: E402
    APCISequence,
    APDU,
    ErrorRejectAbortNack,
    ReadPropertyACK,
    ReadPropertyRequest,
    ReadRangeRequest,
    SimpleAckPDU,
)
from bacpypes3.pdu import PDU  # noqa: E402
from bacpypes3.primitivedata import ClosingTag, OpeningTag, TagClass, TagList  # noqa: E402
from bacpypes3.service.object import ReadWritePropertyMultipleServices, ReadWritePropertyServices  # noqa: E402
from bacpypes3.vendor import get_vendor_info  # noqa: E402

from niagara_mcp import schedules as sched  # noqa: E402
from niagara_mcp import trendlog  # noqa: E402
from niagara_mcp.bacnet_client import BacnetClient, BacnetError, _classify, _status_text  # noqa: E402

FAILS: list[str] = []
FIXTURES = {f["id"]: f for f in json.loads((ROOT / "tests" / "fixtures" / "real_apdus.json").read_text("utf-8"))}


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


# ----------------------------------------------------------------------------- helpers
def raw(fid: str) -> bytes:
    return bytes.fromhex(FIXTURES[fid]["hex"])


def decoded(fid: str):
    """A fixture through bacpypes3's APDU decoding, as the stack would hand it to the application."""
    apdu = APDU.decode(PDU(raw(fid)))
    return APCISequence.decode(apdu) if apdu.apduType in (0, 3, 5) else apdu


def body(request) -> bytes:
    """The service data of a request niagara-mcp built (everything after the APDU header)."""
    request.apduInvokeID = 0
    return bytes(request.encode().pduData)


def real_body(fid: str) -> bytes:
    """The service data of a captured unsegmented confirmed request: the header is 4 bytes."""
    data = raw(fid)
    assert data[0] >> 4 == 0 and not data[0] & 0x08, f"{fid} is not an unsegmented confirmed request"
    return data[4:]


def tags(data: bytes) -> list[tuple]:
    """BACnet tags of an encoded value as (class, number, kind): the shape without the values."""
    out, i = [], 0
    while i < len(data):
        b = data[i]
        number, ctx, lvt = b >> 4, (b >> 3) & 1, b & 7
        i += 1
        if number == 15:
            number, i = data[i], i + 1
        if ctx and lvt == 6:
            out.append((1, number, "open"))
        elif ctx and lvt == 7:
            out.append((1, number, "close"))
        else:
            length = lvt
            if lvt == 5:
                length, i = data[i], i + 1
            if not ctx and number == 1:
                length = 0  # an application Boolean carries its value in the tag
            out.append((ctx, number, "value"))
            i += length
    return out


class ReplayApp(ReadWritePropertyServices, ReadWritePropertyMultipleServices):
    """bacpypes3's own request builders and reply decoders with the network taken out.

    `handler(request)` returns the reply to hand back; a reply that is an Error, Reject or Abort is raised, which is
    what bacpypes3's Application does to the awaiting caller (the future's exception is the PDU).
    """

    parse_object_identifier = Application.parse_object_identifier
    parse_property_reference = Application.parse_property_reference

    def __init__(self, handler):
        self.handler = handler
        self.sent: list = []

    async def get_vendor_info(self, **_kw):
        return get_vendor_info(0)

    async def request(self, apdu):
        self.sent.append(apdu)
        reply = self.handler(apdu)
        if isinstance(reply, ErrorRejectAbortNack):
            raise reply
        return reply


def client(app: ReplayApp) -> BacnetClient:
    c = BacnetClient.__new__(BacnetClient)
    c.cfg = {"bacnet": {"apdu_timeout_ms": 3000, "apdu_retries": 1}, "poller": {"rpm_batch": 15}}
    c._app, c._addr, c.device_instance, c._rpm_off_until, c.jace_address = app, "10.0.0.1", 1, 0.0, "10.0.0.1"
    return c


def rpm_elements(fid: str) -> dict:
    """{(type, instance): {property: ReadAccessResultElementChoice}} of a captured RPM-ACK."""
    out: dict = {}
    for spec in decoded(fid).listOfReadAccessResults:
        key = (str(spec.objectIdentifier[0]), int(spec.objectIdentifier[1]))
        for el in spec.listOfResults:
            out.setdefault(key, {})[(str(el.propertyIdentifier), el.propertyArrayIndex)] = el.readResult
    return out


def rewrap(value, context: int = 3):
    """The tag list of an RPM property value (wrapped in [4]) as the [3] value of a ReadProperty-ACK."""
    inner = list(value.tagList)
    return TagList([OpeningTag(context)] + inner[1:-1] + [ClosingTag(context)])


def rp_reply_from_rpm(fids, missing="unknown-property"):
    """A handler answering ReadProperty requests out of captured RPM-ACKs (property value bytes unchanged)."""
    tables: dict = {}
    for fid in ([fids] if isinstance(fids, str) else fids):
        for key, props in rpm_elements(fid).items():
            tables.setdefault(key, {}).update(props)

    def handler(req):
        key = (str(req.objectIdentifier[0]), int(req.objectIdentifier[1]))
        result = tables.get(key, {}).get((str(req.propertyIdentifier), req.propertyArrayIndex))
        if result is None or getattr(result, "propertyValue", None) is None:
            err = decoded("err_rpm_unknown_property")  # a real property/unknown-property Error
            return err
        return ReadPropertyACK(objectIdentifier=req.objectIdentifier, propertyIdentifier=req.propertyIdentifier,
                               propertyArrayIndex=req.propertyArrayIndex,
                               propertyValue=rewrap(result.propertyValue))

    return handler


def run(coro):
    return asyncio.run(coro)


# ============================================================================ SCHEDULES: decode
print("Schedules: real exception and weekly data through read_schedule")
retail_app = ReplayApp(rp_reply_from_rpm("sched_rpm_retail"))
retail = run(client(retail_app).read_schedule(7187))
check(retail["name"] == "Retail.Sched" and retail["refs"] == ["binary-value:7148"], "Retail.Sched: name and reference",
      f"{retail['name']} {retail['refs']}")
mon_fri = [{"time": "07:00", "type": "enumerated", "value": 1}, {"time": "22:00", "type": "enumerated", "value": 0}]
sun = [{"time": "08:00", "type": "enumerated", "value": 1}, {"time": "19:00", "type": "enumerated", "value": 0}]
check(retail["weekly"] == [mon_fri] * 6 + [sun], "weekly part: six days 07:00-22:00, Sunday 08:00-19:00 (enumerated)",
      str(retail["weekly"])[:200])
check(retail["exceptions"] == 23 and len(retail["exception_list"]) == 23, "all 23 exceptions decoded",
      f"{retail['exceptions']} {len(retail['exception_list'] or [])}")
first, second, last = retail["exception_list"][0], retail["exception_list"][1], retail["exception_list"][-1]
check(first["kind"] == "date" and first["date"] == "2012-11-18 (sun)" and first["priority"] == 10
      and [(p["time"], p["value"]) for p in first["periods"]] == [("08:00", 1), ("21:00", 0)],
      "exception 0: Sunday 2012-11-18, priority 10, 08:00 on / 21:00 off", str(first))
check(second["kind"] == "date_range" and second["start"] == "2012-11-19 (mon)" and second["end"] == "2012-11-20 (tue)"
      and [(p["time"], p["value"]) for p in second["periods"]] == [("08:45", 1), ("21:15", 0)],
      "exception 1: date range Nov 19-20 with quarter-hour times", str(second))
check(last["kind"] == "date_range" and last["end"] == "2013-01-01 (tue)" and last["periods"][0]["time"] == "09:45",
      "exception 22: range ending 2013-01-01", str(last))
check(retail["present_value"] == {"type": "null", "value": None} and retail["schedule_default"] == {"type": "null", "value": None},
      "present-value and schedule-default sent as Null read as null", f"{retail['present_value']} {retail['schedule_default']}")
check(retail["description"] == "", "empty description stays empty")

ext = run(client(ReplayApp(rp_reply_from_rpm("sched_rpm_exterior"))).read_schedule(7188))
check(ext["name"] == "Exterior.Sched" and ext["exceptions"] == 10 and len(ext["exception_list"]) == 10
      and ext["exception_list"][0]["date"] == "2012-11-22 (thu)", "Exterior.Sched: 10 exceptions", str(ext["exceptions"]))

bug_app = ReplayApp(rp_reply_from_rpm("sched_rpm_weekly_bug"))
bug = client(bug_app)
weekly_a = run(bug.read_weekly(2796204))
check(weekly_a[0] == [{"time": "10:00", "type": "enumerated", "value": 1}, {"time": "11:00", "type": "enumerated", "value": 0}]
      and weekly_a[1:] == [[]] * 6, "read_weekly: Monday 10:00-11:00, six empty days")
exc_a = run(bug.read_exceptions(2796204))
check(len(exc_a) == 3 and exc_a[0]["kind"] == "date_range" and exc_a[0]["start"] == "2010-12-24"
      and exc_a[1] == {"priority": 6, "kind": "date", "date": "2011-05-01",
                       "periods": [{"time": "00:00", "type": "enumerated", "value": 0}]},
      "read_exceptions: range, then a single date at priority 6", str(exc_a)[:300])
exc_b = run(bug.read_exceptions(2796203))
yearly = exc_b[1]
check(yearly["date"] == "*-12-24" and yearly["priority"] == 6
      and [p["time"] for p in yearly["periods"]] == ["00:00", "23:59"], "a wildcard-year date reads as *-12-24",
      str(yearly))
check(sched.describe_when(yearly) == "every year on 12-24", "...and is described as yearly")

empty = run(client(ReplayApp(rp_reply_from_rpm("sched_rpm_empty"))).read_schedule(88))
check(empty["weekly"] == [[]] * 7 and empty["exceptions"] == 0 and empty["exception_list"] == [] and empty["name"] == "123",
      "an empty schedule reads as 7 empty days and no exceptions", str(empty))

check(_classify(decoded("err_rpm_unknown_property"), "x").kind == "unknown_property",
      "real unknown-property Error is classified unknown_property")
check(_classify(decoded("err_wp_unknown_object"), "x").kind == "unknown_object",
      "real unknown-object Error is classified unknown_object")

# an Abort(segmentation-not-supported) to the whole-array read: the client asks one day at a time
retail_rp = rp_reply_from_rpm("sched_rpm_retail")
weekly_value = rpm_elements("sched_rpm_retail")[("schedule", 7187)][("weekly-schedule", None)].propertyValue
day_tags: list[list] = []
cur: list = []
depth = 0
for t in list(weekly_value.tagList)[1:-1]:
    cur.append(t)
    if t.tag_class == TagClass.opening:
        depth += 1
    elif t.tag_class == TagClass.closing:
        depth -= 1
        if depth == 0:
            day_tags.append(cur)
            cur = []
calls: list = []


def abort_then_days(req):
    calls.append(req.propertyArrayIndex)
    if req.propertyArrayIndex is None:
        return decoded("abort_seg_not_supported")
    return ReadPropertyACK(objectIdentifier=req.objectIdentifier, propertyIdentifier=req.propertyIdentifier,
                           propertyArrayIndex=req.propertyArrayIndex,
                           propertyValue=TagList([OpeningTag(3)] + day_tags[req.propertyArrayIndex - 1] + [ClosingTag(3)]))


per_day = run(client(ReplayApp(abort_then_days)).read_weekly(7187))
check(len(day_tags) == 7 and calls == [None, 1, 2, 3, 4, 5, 6, 7] and per_day == retail["weekly"],
      "real Abort on the whole read -> seven indexed reads give the same week", str(calls))

# ============================================================================ SCHEDULES: odd times
print("Schedules: a real exception whose time has hundredths = 255")
odd = run(client(ReplayApp(rp_reply_from_rpm("sched_rpm_time_ff"))).read_exceptions(88))
check(len(odd) == 1 and odd[0]["periods"][0]["type"] == "real" and odd[0]["periods"][0]["value"] == 21.4
      and odd[0]["priority"] == 8 and odd[0]["date"] == "2014-01-01", "value 21.4 (real), priority 8, 2014-01-01", str(odd))
check(odd[0]["periods"][0]["time"] == "00:00", "an unspecified (255) hundredths field reads as 00:00, not '00:00:00.255'",
      odd[0]["periods"][0]["time"])
check(sched.same_day(odd[0]["periods"], [{"time": "00:00", "type": "real", "value": 21.4}]),
      "...so it compares equal to the same entry written with hundredths 0")

# ============================================================================ SCHEDULES: exception dates with a weekday
print("Schedules: dates that carry a weekday compare equal to the plain date")
plain = {"kind": "date", "date": "2012-11-18", "priority": 10, "periods": first["periods"]}
check(sched.same_exception(plain, first), "2012-11-18 equals 2012-11-18 (sun) (a device may fill in the weekday)")
rng_plain = {"kind": "date_range", "start": "2012-11-19", "end": "2012-11-20", "priority": 10, "periods": second["periods"]}
check(sched.same_exception(rng_plain, second), "date ranges too")
check(not sched.same_exception({**plain, "date": "2012-11-19"}, first), "a different date still differs")
check(not sched.same_exception({"kind": "date", "date": "*-*-* (mon)", "priority": 10, "periods": first["periods"]},
                               {"kind": "date", "date": "*-*-* (tue)", "priority": 10, "periods": first["periods"]}),
      "a weekday-only pattern keeps its weekday")

# ============================================================================ SCHEDULES: encode
print("Schedules: what niagara-mcp writes against what real testers wrote")
mon = [{"time": "08:00", "type": "enumerated", "value": 1}, {"time": "17:00", "type": "enumerated", "value": 0}]
for fid in ("wp_weekly_whole", "wp_weekly_whole_b"):
    app = ReplayApp(lambda req: SimpleAckPDU())
    run(client(app).write_weekly(42, [mon] + [[]] * 6))
    mine = body(app.sent[0])
    check(mine == real_body(fid), f"write_weekly bytes equal the real whole-array write ({FIXTURES[fid]['source']})",
          f"{mine.hex()} != {real_body(fid).hex()}")
real_idx = real_body("wp_weekly_index1")
day_value = real_idx[real_idx.index(b"\x29\x01\x3e") + 3:-1]  # the DailySchedule between 3e and 3f
check(day_value in body(app.sent[0]), "a day encodes exactly as the real per-index write encodes it (frame 1)",
      day_value.hex())
check(tags(real_body("wp_weekly_whole")) == tags(body(app.sent[0])), "same tag structure as the real write")
real_req = decoded("wp_weekly_whole")
check(str(real_req.propertyIdentifier) == "weekly-schedule" and real_req.propertyArrayIndex is None
      and real_req.priority is None, "real whole-array write: no array index, no priority (as niagara-mcp sends)")
check(real_req.propertyValue is not None and sum(1 for t in real_req.propertyValue.tagList if t.tag_class == TagClass.opening and t.tag_number == 0) == 7,
      "the real array is 7 DailySchedule elements (context tag [0] opened seven times)")

# write_weekly_day: reads the week, replaces one day, writes the whole array back; the other days are the real bytes
week_value_ack = rp_reply_from_rpm("sched_rpm_retail")
written: list = []


def read_then_write(req):
    if isinstance(req, ReadPropertyRequest):
        return week_value_ack(req)
    written.append(req)
    return SimpleAckPDU()


run(client(ReplayApp(read_then_write)).write_weekly_day(7187, 2, [{"time": "06:30", "type": "enumerated", "value": 1}]))
real_days = [bytes(TagList(d).encode().pduData) for d in day_tags]
mine = body(written[0])
wed_new = bytes.fromhex("0eb4061e00009101" "0f")  # DailySchedule: Time 06:30:00.00, Enumerated 1
sent_week = mine[mine.index(b"\x19\x7b\x3e") + 3:-1]
check(len(written) == 1 and sent_week == b"".join(real_days[:2]) + wed_new + b"".join(real_days[3:]),
      "write_weekly_day sends the whole array: six days as the exact bytes read from the real device, Wednesday new",
      sent_week.hex()[:120])

# exception write: new entry is the real element encoding (weekday byte aside), existing ones are the real bytes
real_exc_value = rpm_elements("sched_rpm_retail")[("schedule", 7187)][("exception-schedule", None)].propertyValue
real_exc = bytes(TagList(list(real_exc_value.tagList)[1:-1]).encode().pduData)
real_el0 = bytes.fromhex("0e0c700b12070f2eb4080000009101b41500000091002f390a")  # exception 0 as it is in the capture
real_el1 = bytes.fromhex("0e1ea4700b1301a4700b14021f0f2eb4082d00009101b4150f000091002f390a")
check(real_exc.startswith(real_el0 + real_el1), "(fixture check: the real exception list starts with those two elements)")
exc_written: list = []


def exc_handler(req):
    if isinstance(req, ReadPropertyRequest):
        return rp_reply_from_rpm("sched_rpm_retail")(req)
    exc_written.append(req)
    return SimpleAckPDU()


new_date = {"kind": "date", "date": "2012-11-18", "priority": 10,
            "periods": [{"time": "08:00", "type": "enumerated", "value": 1}, {"time": "21:00", "type": "enumerated", "value": 0}]}
new_range = {"kind": "date_range", "start": "2012-11-19", "end": "2012-11-20", "priority": 10,
             "periods": [{"time": "08:45", "type": "enumerated", "value": 1}, {"time": "21:15", "type": "enumerated", "value": 0}]}
run(client(ReplayApp(exc_handler)).edit_exceptions(7187, "add", None, new_date, retail["exception_list"]))
run(client(ReplayApp(exc_handler)).edit_exceptions(7187, "add", None, new_range, retail["exception_list"]))
sent_a, sent_b = (body(r) for r in exc_written)
val_a, val_b = sent_a[sent_a.index(b"\x19\x26\x3e") + 3:-1], sent_b[sent_b.index(b"\x19\x26\x3e") + 3:-1]
check(val_a.startswith(real_exc) and val_b.startswith(real_exc),
      "edit_exceptions writes the 23 existing exceptions back as the exact bytes read from the real device")
added_a, added_b = val_a[len(real_exc):], val_b[len(real_exc):]
check(added_a == real_el0.replace(b"\x70\x0b\x12\x07", b"\x70\x0b\x12\xff"),
      "a new single-date exception equals the real element byte for byte (weekday byte 07 written as ff)", added_a.hex())
check(added_b == real_el1.replace(b"\x13\x01", b"\x13\xff").replace(b"\x14\x02", b"\x14\xff"),
      "a new date-range exception equals the real element (weekday bytes ff)", added_b.hex())
check(tags(added_a) == tags(real_el0) and tags(added_b) == tags(real_el1), "same tag structure as the real elements")

# ============================================================================ TREND LOGS
print("Trend logs: real ReadRange replies through read_log_page")


def log_page(reply_id: str, instance: int, after=None, position: int = 1, count: int = 300):
    app = ReplayApp(lambda req: decoded(reply_id))
    page = run(client(app).read_log_page(instance, after, count, position))
    return page, app.sent[0]


page, _ = log_page("rr_ack_status_records", 102)
check(page.count == 7 and len(page.records) == 6 and page.skipped == 1, "7 records sent: 6 kept, 1 time change skipped",
      f"{page.count} {len(page.records)} {page.skipped}")
check(page.first_item and page.last_item and not page.more_items, "first-item and last-item set, more-items clear")
check(page.records[0] == ((2011, 10, 13, 17, 58, 4, 0), None, "log:enabled", "status"), "record 0: log status, all clear", str(page.records[0]))
check(page.records[1] == ((2011, 10, 13, 17, 58, 4, 0), None, "failure", "failure"), "record 1: failure at the same second")
check(page.records[2][2] == "log:log-interrupted" and page.records[4][2] == "log:log-interrupted", "log-interrupted status read")
check(page.last_stamp == (2011, 10, 13, 18, 33, 35, 0), "last_stamp is the skipped time-change record's stamp", str(page.last_stamp))
from zoneinfo import ZoneInfo  # noqa: E402

rows, newest = trendlog.convert_page(page.records, ZoneInfo("America/Toronto"), None)
check(len(rows) == 6 and rows[0][0] == 1318543084.0 and newest == rows[-1][0] and rows[2][0] > rows[1][0],
      "convert_page: 17:58:04 Toronto time is 21:58:04 UTC, six rows in order", str(rows[:1]))

page, _ = log_page("rr_ack_42_values", 3)
check(page.count == 42 and len(page.records) == 42 and page.skipped == 0, "42 real-value records, all kept")
check(page.last_item and not page.first_item and not page.more_items, "only last-item set")
check(all(r[1] == 24.0 and r[2] == "" and r[3] == "value" for r in page.records), "every value 24.0, no status flags")
check(page.records[0][0] == (2007, 12, 22, 8, 38, 11, 0) and page.records[-1][0] == (2007, 12, 22, 9, 19, 11, 0)
      and all(b[0][4] - a[0][4] in (1, -59) for a, b in zip(page.records, page.records[1:], strict=False)),
      "stamps run one minute apart from 08:38:11 to 09:19:11")

page, _ = log_page("rr_ack_status_flags", 2)
check(page.count == 1 and page.records == [((2011, 9, 28, 9, 20, 0, 0), 0.0, "in-alarm,fault", "value")],
      "status flags in-alarm + fault come out as 'in-alarm,fault'", str(page.records))
check(page.first_sequence == 860 and page.last_item and not page.first_item, "first-sequence-number 860 read")

page, _ = log_page("rr_ack_six", 2)
check(page.count == 6 and len(page.records) + page.skipped == 6 and page.first_sequence == 625 and page.last_item,
      "6 records, first-sequence-number 625", f"{page.count} {len(page.records)} {page.skipped} {page.first_sequence}")
check(all(r[0] is not None and r[3] in ("value", "null", "status", "failure") for r in page.records),
      "every kept record has a stamp and a known kind", str(page.records[:2]))
print("  NOTE  no captured trend-log reply has more-items set, so that flag has not been checked against real bytes")

print("Trend logs: the requests niagara-mcp builds against the real ones")
rq = decoded("rr_req_position")
rng = rq.range.byPosition
app = ReplayApp(lambda req: decoded("rr_ack_status_records"))
run(client(app).read_log_page(int(rq.objectIdentifier[1]), None, int(rng.count), int(rng.referenceIndex)))
check(body(app.sent[0]) == real_body("rr_req_position"), "ReadRange by position: byte-identical to the real request",
      f"{body(app.sent[0]).hex()} {real_body('rr_req_position').hex()}")
for fid, reply in (("rr_req_time_a", "rr_ack_status_flags"), ("rr_req_time_b", "rr_ack_six")):
    rq = decoded(fid)
    bt = rq.range.byTime
    d, t = bt.referenceTime.date, bt.referenceTime.time
    after = (int(d[0]) + 1900, int(d[1]), int(d[2]), int(t[0]), int(t[1]), int(t[2]), int(t[3]))
    app = ReplayApp(lambda req, reply=reply: decoded(reply))
    run(client(app).read_log_page(int(rq.objectIdentifier[1]), after, int(bt.count)))
    check(body(app.sent[0]) == real_body(fid), f"ReadRange by time: byte-identical to the real request ({FIXTURES[fid]['source']})",
          f"{body(app.sent[0]).hex()} {real_body(fid).hex()}")
check(isinstance(decoded("rr_req_time_a"), ReadRangeRequest), "(the real requests decode as ReadRange)")

# ============================================================================ WRITES
print("Writes: present-value writes against real WriteProperty requests")


def our_write(object_type: str, instance: int, value, priority: int) -> bytes:
    app = ReplayApp(lambda req: SimpleAckPDU())
    run(client(app).write_priority(object_type, instance, value, priority))
    return body(app.sent[0])


cases = [
    ("wp_av_real_p10", "analog-value", 100.0, 10),
    ("wp_av_null_p10", "analog-value", None, 10),
    ("wp_av_real_p16", "analog-value", 0.0, 16),
    ("wp_ao_real_p8", "analog-output", 44.0, 8),
    ("wp_bv_enum_p8", "binary-value", 1, 8),
    ("wp_bv_null_p8", "binary-value", None, 8),
    ("wp_bv_enum_p16", "binary-value", 0, 16),
]
for fid, otype, value, prio in cases:
    real = decoded(fid)
    same_target = str(real.objectIdentifier[0]) == otype and str(real.propertyIdentifier) == "present-value"
    mine = our_write(otype, int(real.objectIdentifier[1]), value, prio)
    check(same_target and real.priority == prio and mine == real_body(fid),
          f"{otype} {'release' if value is None else value} @{prio}: byte-identical ({FIXTURES[fid]['source']})",
          f"{mine.hex()} != {real_body(fid).hex()}")

app = ReplayApp(lambda req: SimpleAckPDU())
refused = None
try:
    run(client(app).write_priority("analog-output", 19, 1.0, 1))
except BacnetError as exc:
    refused = exc.kind
check(refused == "priority_refused" and not app.sent, "priority 1 (as a real tester sent it) is refused before anything is sent")
ack_result = run(client(ReplayApp(lambda req: decoded("wp_ack"))).write_priority("analog-value", 0, 100.0, 10))
check(ack_result is None, "a real SimpleACK ends the write with no error")


def write_error(fid: str) -> str:
    try:
        run(client(ReplayApp(lambda req: decoded(fid))).write_priority("analog-output", 1, 20.0, 10))
    except BacnetError as exc:
        return exc.kind
    return "no error"


check(write_error("err_write_denied") == "write_denied", "real write-access-denied Error -> write_denied")
check(write_error("err_write_out_of_range") == "out_of_range", "real value-out-of-range Error -> out_of_range")

# ============================================================================ PRIORITY ARRAYS
print("Priority arrays: real ReadProperty-ACKs and RPM-ACKs")


def expected_slots(fid: str) -> list:
    """Slots read straight off the bytes (no bacpypes3): 00 = Null, 91 nn = Enumerated, 44 xxxxxxxx = Real."""
    import struct

    data = raw(fid)
    i, end = data.index(b"\x3e") + 1, len(data) - 1
    slots = []
    while i < end:
        if data[i] == 0x00:
            slots.append(None)
            i += 1
        elif data[i] == 0x91:
            slots.append(data[i + 1])
            i += 2
        elif data[i] == 0x44:
            slots.append(round(struct.unpack(">f", data[i + 1:i + 5])[0], 4))
            i += 5
        else:
            raise AssertionError(f"unexpected tag {data[i]:02x}")
    return slots


for fid, otype, inst in (("pa_ack_ao", "analog-output", 1), ("pa_ack_bo_all_null", "binary-output", 1),
                         ("pa_ack_bo_active", "binary-output", 104), ("pa_ack_av_p16", "analog-output", 101)):
    want = expected_slots(fid)
    got = run(client(ReplayApp(lambda req, fid=fid: decoded(fid))).read_priority_array(otype, inst))
    check(len(got) == 16 and got == want, f"{FIXTURES[fid]['source']}: 16 slots read as {[s for s in want if s is not None] or 'all empty'}",
          f"{got} != {want}")
check(expected_slots("pa_ack_av_p16")[15] == 100.0 and expected_slots("pa_ack_av_p16")[:15] == [None] * 15,
      "(fixture check: Real 100.0 sits in slot 16)")

for fid, otype, inst in (("rpm_ao_sauter", "analog-output", 1), ("rpm_av_all_types", "analog-value", 1)):
    states = run(client(ReplayApp(lambda req, fid=fid: decoded(fid))).read_command_states([(otype, inst)]))[(otype, inst)]
    slots = states["priority_array"]
    check(slots is not None and len(slots) == 16, f"read_command_states: {FIXTURES[fid]['source']} has a 16-slot priority array",
          str(states))
    check(states["relinquish_default"] is not None and states["out_of_service"] in (None, True, False),
          f"...with relinquish-default {states['relinquish_default']} and out-of-service {states['out_of_service']}")

# ============================================================================ OBJECT READS: status, event state, metadata
print("Status flags, event state and present values from real RPM-ACKs")
fault = run(client(ReplayApp(lambda req: decoded("rpm_ai_fault"))).read_present_values([("analog-input", 1)]))[0]
check(fault.error is None and set(fault.status_flags.split(",")) == {"in-alarm", "fault"} and isinstance(fault.value, float),
      "in-alarm + fault status flags read as 'in-alarm,fault' (the poller opens both alarm kinds from this)",
      f"{fault.status_flags!r} {fault.value}")
oos = run(client(ReplayApp(lambda req: decoded("rpm_ai_oos"))).read_present_values([("analog-input", 1)]))
check(len(oos) == 1 and oos[0].status_flags == "out-of-service", "out-of-service status flag read",
      f"{[o.status_flags for o in oos]}")
ev = run(client(ReplayApp(rp_reply_from_rpm("rpm_ai_fault"))).read_event_state("analog-input", 1))
check(ev == "fault", "read_event_state on the same object: 'fault'", str(ev))
check(_status_text(None) == "" and _status_text("<none>") == "", "(no flags at all read as empty)")

meta_bo = run(client(ReplayApp(lambda req: decoded("rpm_bo_sauter"))).read_meta([("binary-output", 1)]))[0]
check(meta_bo.commandable and meta_bo.name not in ("", "binary-output:1") and "active_text" in meta_bo.extra,
      "read_meta on a real binary-output: name, commandable from its priority array, active/inactive text",
      f"{meta_bo}")
meta_ao = run(client(ReplayApp(lambda req: decoded("rpm_ao_sauter"))).read_meta([("analog-output", 1)]))[0]
check(meta_ao.commandable and meta_ao.units != "", "read_meta on a real analog-output: units and commandable",
      f"{meta_ao}")

# ============================================================================ EVENTS (library only)
print("Events: niagara-mcp has no AcknowledgeAlarm, GetEventInformation or event-notification code")
print("  NOTE  nothing to check against niagara-mcp here: its alarms come from status flags and event-state (above)")
gei = decoded("gei_ack")
check(type(gei).__name__ == "GetEventInformationACK" and len(gei.listOfEventSummaries) == 6 and not gei.moreEvents
      and str(gei.listOfEventSummaries[0].eventState) == "offnormal",
      "library only: bacpypes3 0.1.1 decodes the real GetEventInformation-ACK",
      f"{type(gei).__name__} {len(getattr(gei, 'listOfEventSummaries', []) or [])}")
check(type(decoded("gei_req")).__name__ == "GetEventInformationRequest", "library only: ...and the real request")

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)

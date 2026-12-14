"""Fast checks that need no network and no simulator.

    python tests/unit_checks.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
CONFIGS = ROOT / "niagara_mcp" / "configs"
os.chdir(ROOT)

import yaml  # noqa: E402

from niagara_mcp import db  # noqa: E402
from niagara_mcp import niagara_import  # noqa: E402
from niagara_mcp import overrides  # noqa: E402
from niagara_mcp import tagger  # noqa: E402
from niagara_mcp.bacnet_client import BacnetClient, BacnetError, Reading  # noqa: E402
from niagara_mcp.config import ConfigError, load_config  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def temp_config(heartbeat_s: int | None = None, **writes) -> Path:
    d = Path(tempfile.mkdtemp(prefix="niagara_mcp_"))
    data = yaml.safe_load((CONFIGS / "config.sim.yaml").read_text())
    data["paths"] = {"db": str(d / "t.db"), "exports": str(d / "exports"), "audit_log": str(d / "audit.log"), "logs": str(d / "logs")}
    data["writes"].update(writes)
    if heartbeat_s:
        data["poller"]["heartbeat_s"] = heartbeat_s
    (d / "config.yaml").write_text(yaml.safe_dump(data))
    return d / "config.yaml"


def pt(name, otype, units="", desc="", commandable=False):
    return {"name": name, "object_type": otype, "units": units, "description": desc, "commandable": int(commandable)}


def markers(name, otype, units="", desc="", commandable=False):
    p = tagger.infer(pt(name, otype, units, desc, commandable), tagger.load_abbrev(None))
    hidden = {"point"}
    return " ".join(sorted(m for m in p.markers() if m not in hidden)), p


print("Tokenizer and names")
check(tagger.tokenize("AHU1_SatSp") == ["AHU", "1", "Sat", "Sp"], "camelCase and digits split")
check(tagger.tokenize("VAV2-01.ZN-T") == ["VAV", "2", "01", "ZN", "T"], "separators split")
check("carbondioxide" in tagger.tokenize("AHU1_RA_CO2"), "CO2 is kept as one token")
check(tagger.norm_key("ahu_01") == tagger.norm_key("AHU-1") == "AHU-1", "equipment names normalise")
check(db.parse_object_ref("AV:10") == db.parse_object_ref("analogValue:10") == db.parse_object_ref("analog-value,10")
      == db.parse_object_ref("av10") == ("analog-value", 10), "object references parse in every common spelling")
check(db.parse_object_ref("multiStateValue:3") == ("multi-state-value", 3) and db.parse_object_ref("AHU1_SAT") is None, "multistate parses; names are not object refs")

print("Tagging rules")
CASES = [
    ("AHU1_SAT", "analog-input", "degrees-celsius", "", False, "air discharge sensor temp"),
    ("AHU1_SAT_SP", "analog-value", "degrees-celsius", "", True, "air discharge sp temp"),
    ("RTU3_RAT", "analog-input", "degrees-celsius", "", False, "air return sensor temp"),
    ("AHU2_MA_Temp", "analog-input", "degrees-celsius", "", False, "air mixed sensor temp"),
    ("AHU1_OA_RH", "analog-input", "percent-relative-humidity", "", False, "air humidity outside sensor"),
    ("AHU1_RA_CO2", "analog-input", "parts-per-million", "", False, "air co2 return sensor"),
    ("AHU1_DSP", "analog-input", "pascals", "", False, "air discharge pressure sensor"),
    ("AHU1_SF_SS", "binary-output", "", "", True, "cmd discharge fan run"),
    ("AHU1_SF_S", "binary-input", "", "", False, "discharge fan run sensor"),
    ("AHU1_SF_VFD", "analog-output", "percent", "", True, "cmd discharge fan speed"),
    ("AHU1_RF_Sts", "binary-input", "", "", False, "fan return run sensor"),
    ("AHU1_CCV", "analog-output", "percent", "", True, "chilled cmd valve water"),
    ("AHU1_Htg_Vlv", "analog-output", "percent", "", True, "cmd hot valve water"),
    ("AHU1_OAD", "analog-output", "percent", "", True, "cmd damper outside"),
    ("VAV3_12_ZN_T", "analog-input", "degrees-celsius", "", False, "air sensor temp zone"),
    ("VAV3_12_Flow_SP", "analog-value", "liters-per-second", "", True, "air discharge flow sp"),
    ("CH1_CHWS_T", "analog-input", "degrees-celsius", "", False, "chilled leaving sensor temp water"),
    ("CH1_CHWR_T", "analog-input", "degrees-celsius", "", False, "chilled entering sensor temp water"),
    ("BLR2_Ena", "binary-output", "", "", True, "cmd enable"),
    ("CHWP2_Cmd", "binary-output", "", "", True, "cmd run"),
    ("EF4_Sts", "binary-input", "", "", False, "run sensor"),
    ("SupplyAirTemp", "analog-input", "degrees-celsius", "", False, "air discharge sensor temp"),
]
for name, otype, units, desc, cmd, expected in CASES:
    got, prop = markers(name, otype, units, desc, cmd)
    check(got == expected, f"{name} -> {expected}", f"got '{got}' notes={prop.notes}")
_, p = markers("AHU1_SAT", "analog-input", "degrees-celsius")
check(p.equip == {"id": "AHU-1", "kind": "ahu", "dis": "AHU-1"} and p.confidence >= 0.85, "equipment grouped by prefix, auto-accept confidence")
_, p = markers("VAV3_12_ZN_T", "analog-input", "degrees-celsius")
check(p.equip["id"] == "VAV-3-12" and p.equip["kind"] == "vav", "multi-number equipment prefix")
_, p = markers("SupplyAirTemp", "analog-input", "degrees-celsius")
check(p.equip is None and any("no equipment prefix" in n for n in p.notes), "no prefix means no equip, flagged")
_, p = markers("AHU1_SAT", "analog-input", "pascals")
check(p.confidence <= 0.4 and any("units are Pa" in n for n in p.notes), "units that contradict the name drop confidence")
_, p = markers("AHU1_SAT", "analog-input", "degrees-celsius", "Return air temperature")
check(p.confidence <= 0.5 and any("description says return" in n for n in p.notes), "name/description disagreement is flagged")
_, p = markers("AHU1_XYZ_7", "analog-value", "no-units")
check(p.confidence < 0.5, "unrecognised names go to review")
t, s, c = tagger.merge_tags({"point": True, "return": True, "air": True, "temp": True, "sensor": True},
                            {"point": True, "discharge": True, "sensor": True})
check(t.get("discharge") and "return" not in t and s["discharge"] == "niagara" and s["temp"] == "rule" and len(c) == 1,
      "Niagara tags win, rules fill gaps, conflicts are reported", str((t, s, c)))

print("Electrical metering")
METER_RULES = [
    {"pattern": r"(?i)\s*(?:element\s*|\s)([A-H])$", "id": r"PM-\1", "name": r"Power Meter Element \1", "kind": "elecMeter"},
    {"pattern": r"(?i)^line frequency$", "id": "PM-A", "name": "Power Meter Element A", "kind": "elecMeter"},
]


def meter(name, units="no-units", rules=METER_RULES):
    p = tagger.infer(pt(name, "analog-value", units), tagger.load_abbrev(None), rules)
    return " ".join(sorted(m for m in p.markers() if m != "point")), p


m, p = meter("Voltage L1 to N A", "volts")
check(m == "ac elec sensor volt" and p.tags["phase"] == "L1-N" and p.equip["id"] == "PM-A" and p.confidence >= 0.85, "phase-to-neutral voltage", f"{m} {p.tags.get('phase')} {p.equip} {p.confidence}")
m, p = meter("Voltage L3 to L1 A", "volts")
check(p.tags["phase"] == "L3-L1" and "to" not in " ".join(p.notes), "phase-to-phase voltage", str(p.tags))
m, p = meter("AC Voltage L to L Avg Element A", "volts")
check(m == "ac avg elec sensor volt" and p.tags["phase"] == "L-L" and p.equip["dis"] == "Power Meter Element A", "an average across the phases keeps avg and L-L", f"{m} {p.tags.get('phase')}")
m, p = meter("CurrentAvgElementA", "amperes")
check(m == "ac avg current elec sensor" and p.equip["id"] == "PM-A" and "phase" not in p.tags, "an equipment rule also reads a camelCase name", f"{m} {p.equip}")
m, p = meter("Current CH2 A", "amperes")
check(m == "ac current elec sensor" and p.tags["phase"] == "L2" and p.tags["unit"] == "A", "a meter channel is read as the phase with the same number", f"{m} {p.tags.get('phase')}")
m, p = meter("Power Sum Element A", "kilowatts")
check(m == "ac active elec power sensor total" and p.confidence >= 0.85 and not p.notes, "total active power", f"{m} {p.notes}")
m, p = meter("Imported Energy CH3 A")
check(m == "ac active elec energy import sensor" and p.tags["phase"] == "L3" and p.confidence >= 0.85, "imported energy per phase, even with no units", f"{m} {p.confidence}")
m, p = meter("Line Frequency")
check(m == "ac elec freq sensor" and p.equip["id"] == "PM-A" and p.confidence >= 0.85, "a rule that matches the whole name still lets the name be read", f"{m} {p.equip} {p.confidence} {p.notes}")
m, p = meter("PM2_kVAR_Total", "kilovolt-amperes-reactive", rules=None)
check(m == "ac elec power reactive sensor total" and p.equip == {"id": "PM-2", "kind": "elecMeter", "dis": "PM-2"}, "a PM prefix makes a meter without any rule; kVAR is reactive power", f"{m} {p.equip}")
m, p = meter("MTR1_Power_Factor", "power-factor", rules=None)
check(m == "ac elec pf sensor" and not p.notes, "power factor is its own quantity, not power", f"{m} {p.notes}")
m, p = meter("PM1_kW_Demand", "kilowatts", rules=None)
check(m == "ac active demand elec power sensor", "demand", m)
m, p = markers("AHU1_SF_Amps", "analog-input", "amperes")
check("fan" in m and "phase" not in p.tags, "a fan motor's amps stay a fan point", m)
m, p = markers("AHU1_SAT", "analog-input", "degrees-celsius")
check(m == "air discharge sensor temp" and p.equip["id"] == "AHU-1", "HVAC names read as before", m)
check(tagger.parse_phase(["Speed", "L", "1"]) == ("L1", ["Speed"]) and tagger.parse_phase(["VLN", "Avg"]) == ("L-N", ["Avg"])
      and tagger.parse_phase(["Phase", "B", "Current"]) == ("L2", ["Current"]) and tagger.parse_phase(["Zone", "Temp"]) == (None, ["Zone", "Temp"]),
      "phase references in their common spellings")
check(tagger.match_equip_rule(METER_RULES, "Fan Speed")[0] is None and tagger.match_equip_rule(METER_RULES, "Fan Speed B")[0]["id"] == "PM-B"
      and tagger.match_equip_rule([{"pattern": "(", "id": "X"}], "anything")[0] is None,
      "equipment rules need their separator, and a broken pattern is skipped")
try:
    from niagara_mcp import brick as _brick

    got = [_brick.fallback_class(meter(n, u)[1].tags, "elecMeter") for n, u in
           (("Voltage L1 to N A", "volts"), ("Current CH1 A", "amperes"), ("Power CH1 A", "kilowatts"),
            ("Imported Energy CH1 A", "no-units"), ("Line Frequency", "no-units"))]
    check(got == ["Voltage_Sensor", "Current_Sensor", "Active_Power_Sensor", "Electric_Energy_Sensor", "Frequency_Sensor"],
          "meter points get specific Brick classes", str(got))
except ImportError:
    print("  SKIP  brickschema not installed")

print("Write safety")
cfg = load_config(temp_config())
P = {"name": "MCP_Test_SP", "object_type": "analog-value", "units": "degrees-celsius", "present": 1, "commandable": 1}
B = {"name": "MCP_Test_Cmd", "object_type": "binary-value", "units": "", "present": 1, "commandable": 1}
check(overrides.coerce_value(P, "22.5", {"min": 15, "max": 28}) == 22.5, "numeric string accepted in range")
for bad in ("40", "14.9", "nan", "abc", None):
    try:
        overrides.coerce_value(P, bad, {"min": 15, "max": 28})
        check(False, f"value {bad!r} refused")
    except overrides.OverrideRefused:
        check(True, f"value {bad!r} refused")
try:
    overrides.coerce_value(P, "22", {})
    check(False, "analog without limits refused")
except overrides.OverrideRefused:
    check(True, "analog without limits refused")
check(overrides.coerce_value(B, "On", {}) == 1.0 and overrides.coerce_value(B, False, {}) == 0.0, "binary accepts on/off/true/false")
check(overrides.values_match("analog-value", 22.1, 22.100000381) and not overrides.values_match("analog-value", 22.1, 22.2), "read-back compare tolerates 32-bit floats only")
check(overrides.active_priority([None] * 7 + [22.0] + [None] * 8) == 8 and overrides.active_priority([None] * 16) is None, "active priority found")
try:
    load_config(temp_config(priority=5))
    check(False, "config with priority 5 rejected")
except ConfigError:
    check(True, "config with priority 5 rejected")
try:
    overrides.check_allowed(load_config(temp_config(enabled=False)), P)
    check(False, "writes.enabled=false blocks everything")
except overrides.OverrideRefused:
    check(True, "writes.enabled=false blocks everything")
client = BacnetClient(cfg)
for prio in (1, 3, 7, 17):
    try:
        asyncio.run(client.write_priority("analog-value", 10, 22.0, prio))
        check(False, f"client refuses to write priority {prio}")
    except BacnetError as exc:
        check(exc.kind == "priority_refused", f"client refuses to write priority {prio}")

print("Request sizing")


class _FakeClient(BacnetClient):
    """Stands in for a JACE whose replies only fit three objects per request."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.sizes: list[int] = []

    async def _rpm(self, specs, what):
        self.sizes.append(len(specs))
        if len(specs) > 3:
            raise BacnetError("device_error", "abort: buffer-overflow")
        return {(t, i): {p: 1.0 for p in props} for t, i, props in specs}


fake = _FakeClient(cfg)
specs = [("analog-input", n, ["present-value", "status-flags"]) for n in range(20)]
got = asyncio.run(fake._rpm_batched(specs, "test"))
check(len(got) == 20 and max(s for s in fake.sizes if s <= 3) == 3 and fake.sizes[0] == 20,
      "an oversized ReadPropertyMultiple is split until the reply fits", str(fake.sizes))

print("History storage")
from niagara_mcp.poller import Poller  # noqa: E402

cfgp = load_config(temp_config(heartbeat_s=900))
poller = Poller(cfgp)
conn = poller.conn
conn.execute("INSERT INTO points(id, object_type, instance, name, units) VALUES (1,'analog-input',1,'T','degrees-celsius')")
conn.execute("INSERT INTO points(id, object_type, instance, name) VALUES (2,'binary-input',1,'B')")
point = conn.execute("SELECT * FROM points WHERE id=1").fetchone()
bpoint = conn.execute("SELECT * FROM points WHERE id=2").fetchone()
t0 = (int(db.now() // 3600) - 3) * 3600.0  # start of an hour, three hours back


def rec(p, value, ts, flags=""):
    poller._record(p, Reading(p["object_type"], p["instance"], value, None, flags), ts)


rec(point, 20.0, t0)            # first value: stored
rec(point, 20.1, t0 + 60)       # inside the 0.2 deadband: not stored
rec(point, 20.15, t0 + 120)     # still inside: not stored
rec(point, 20.5, t0 + 180)      # past the deadband: stored
rec(point, 20.5, t0 + 240, "fault")  # status flags changed: stored
rec(point, 20.5, t0 + 300, "fault")  # nothing new: not stored
rec(point, 20.5, t0 + 1800)     # flags cleared: stored
rec(point, 20.55, t0 + 1800 + 901)   # inside the deadband, but the 900 s heartbeat is due: stored
n = conn.execute("SELECT COUNT(*) AS n FROM readings WHERE point_id=1").fetchone()["n"]
check(n == 5, "deadband, status change and heartbeat decide what is stored", f"{n} rows")
rec(bpoint, 0.0, t0)
rec(bpoint, 0.0, t0 + 30)
rec(bpoint, 1.0, t0 + 45)
check(conn.execute("SELECT COUNT(*) AS n FROM readings WHERE point_id=2").fetchone()["n"] == 2, "binary points store every change")
check(conn.execute("SELECT value FROM current WHERE point_id=1").fetchone()["value"] == 20.55, "current always holds the latest value")

conn.execute("DELETE FROM readings")
conn.execute("INSERT INTO readings(point_id, ts, value) VALUES (1, ?, 10.0)", (t0,))
conn.execute("INSERT INTO readings(point_id, ts, value) VALUES (1, ?, 20.0)", (t0 + 2700,))  # 45 min in
poller.rollup()
h = conn.execute("SELECT * FROM readings_hourly WHERE point_id=1 ORDER BY hour_ts").fetchall()
check(len(h) == 3 and abs(h[0]["vavg"] - 12.5) < 1e-6 and h[0]["vmin"] == 10.0 and h[0]["vmax"] == 20.0,
      "hourly average is time-weighted (10 for 45 min, 20 for 15 min = 12.5)", str([dict(r) for r in h]))
check(abs(h[1]["vavg"] - 20.0) < 1e-6 and h[1]["n"] == 0, "an hour with no new samples carries the last value forward")
conn.execute("INSERT INTO readings(point_id, ts, value) VALUES (1, ?, 5.0)", (db.now() - 200 * 86400,))
purged = poller.purge()
left = conn.execute("SELECT COUNT(*) AS n FROM readings WHERE point_id=1").fetchone()["n"]
check(purged == 1 and left == 2, "purge drops raw rows past 90 days and keeps the rest", f"purged={purged} left={left}")
conn.close()

print("Station history: times and names")
from niagara_mcp import trendlog  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402
from datetime import datetime as _dtm, timezone as _utc  # noqa: E402

# A zone and dates whose rules are settled history: Denver, 2025 (clocks went back on 2 November).
TZ = ZoneInfo("America/Denver")
winter = trendlog.to_epoch((2025, 12, 3, 10, 15, 0, 0), TZ)
check(winter == _dtm(2025, 12, 3, 17, 15, tzinfo=_utc.utc).timestamp(), "station local time converts with the site time zone (MST = UTC-7)")
check(trendlog.from_epoch(winter + 0.257, TZ) == (2025, 12, 3, 10, 15, 0, 25) and
      trendlog.parse_stamp(trendlog.stamp_text((2025, 12, 3, 10, 15, 0, 25))) == (2025, 12, 3, 10, 15, 0, 25),
      "epoch -> stamp -> text -> stamp round-trips to the hundredth")
first_pass = trendlog.to_epoch((2025, 11, 2, 1, 30, 0, 0), TZ)
check(trendlog.to_epoch((2025, 11, 2, 1, 15, 0, 0), TZ, after=first_pass) - trendlog.to_epoch((2025, 11, 2, 1, 15, 0, 0), TZ) == 3600,
      "a stamp that would run backwards in the repeated autumn hour is taken as the second pass")
fall = [((2025, 11, 2, 1, m, 0, 0), float(i), "", "value") for i, m in enumerate((30, 45))] + \
       [((2025, 11, 2, 1, m, 0, 0), float(i + 2), "", "value") for i, m in enumerate((0, 15, 30))]
rows, newest = trendlog.convert_page(fall, TZ, None)
gaps = [round(b[0] - a[0]) for a, b in zip(rows, rows[1:], strict=False)]
check(len(rows) == 5 and gaps == [900, 900, 900, 900], "records across the clock change stay 15 minutes apart", str(gaps))
rows, newest = trendlog.convert_page([((2025, 12, 3, 10, 15, 0, 0), 1.0, "", "value"), ((2025, 12, 3, 10, 30, 0, 0), 2.0, "", "value"),
                                      (None, 3.0, "", "value")], TZ, winter)
check(len(rows) == 1 and rows[0][1] == 2.0 and newest == winter + 900, "the boundary record a station repeats is not stored twice")
check(trendlog.base_name("/MyStation/RTU1_SpaceTemp_History") == "RTU1_SpaceTemp" and trendlog.base_name("Log") == "Log",
      "history names lose their path and a _History style ending")
PTS = [(1, "RTU1_SpaceTemp"), (2, "RTU2_SpaceTemp"), (3, "RTU1_SupplyTemp"), (4, "Boiler_Status")]
check(trendlog.match_point("/MyStation/RTU1_SpaceTemp", PTS) == (1, "name") and
      trendlog.match_point("rtu2-spacetemp_Trend", PTS) == (2, "name"), "a history is matched to its point by name")
check(trendlog.match_point("/MyStation/SupplyTemp", PTS) == (3, "name-partial") and
      trendlog.match_point("/MyStation/SpaceTemp", PTS) is None and trendlog.match_point("/MyStation/Temp", PTS) is None,
      "a partial name links only when exactly one point fits")
hrs = trendlog.hourly([(3600 * 10 + 900, 20.0), (3600 * 10 + 2700, 30.0), (3600 * 12 + 1800, 40.0)], 3600 * 10, 3600 * 13, carry=10.0)
check([h[0] for h in hrs] == [36000, 39600, 43200] and abs(hrs[0][2] - 20.0) < 1e-9 and hrs[1][1:4] == [30.0, 30.0, 30.0]
      and abs(hrs[2][2] - 35.0) < 1e-9 and hrs[0][1] == 10.0 and hrs[0][3] == 30.0,
      "hourly rollup of station history is time-weighted and carries the last value forward", str(hrs))

from niagara_mcp.bacnet_client import LogPage, _log_record, _stamp  # noqa: E402
from bacpypes3.basetypes import DateTime, LogRecord, LogRecordLogDatum, LogStatus  # noqa: E402
from bacpypes3.primitivedata import Date, Time  # noqa: E402


def _rec(datum, when=(126, 12, 3, 4), at=(10, 15, 0, 0)):
    return LogRecord(timestamp=DateTime(date=Date(when), time=Time(at)), logDatum=datum)


check(_log_record(_rec(LogRecordLogDatum(realValue=21.3))) == ((2026, 12, 3, 10, 15, 0, 0), 21.3, "", "value"), "a real record decodes without float noise",
      str(_log_record(_rec(LogRecordLogDatum(realValue=21.3)))))
check(_log_record(_rec(LogRecordLogDatum(enumeratedValue=1)))[1:] == (1.0, "", "value") and
      _log_record(_rec(LogRecordLogDatum(unsignedValue=48200)))[1] == 48200.0 and
      _log_record(_rec(LogRecordLogDatum(booleanValue=True)))[1] == 1.0, "binary, counter and boolean records decode to numbers")
check(_log_record(_rec(LogRecordLogDatum(nullValue=())))[1:] == (None, "", "null") and
      _log_record(_rec(LogRecordLogDatum(logStatus=LogStatus([0, 0, 1]))))[1:] == (None, "log:log-interrupted", "status") and
      _log_record(_rec(LogRecordLogDatum(realValue=float("nan"))))[1:] == (None, "not-a-number", "null"),
      "null, log-status and not-a-number records are kept as gaps, not values")
check(_log_record(_rec(LogRecordLogDatum(timeChange=30.0))) is None and _stamp(DateTime(date=Date((255, 255, 255, 255)), time=Time((255, 255, 255, 255)))) is None,
      "time-change records and wildcard timestamps are skipped")

print("Station history: copying")
cfgh = load_config(temp_config())
ph = Poller(cfgh)
NOW = int(db.now() // 900) * 900
STATION = [(NOW - (99 - k) * 900 + 0.004, 10.0 + k) for k in range(100)]  # the station's clock is finer than BACnet's
CALLS = {"n": 0, "counts": []}
REPLY = {"cap": 7, "max_count": 10**6}


async def fake_page(instance, after, count, position=1):
    CALLS["n"] += 1
    CALLS["counts"].append(count)
    if count > REPLY["max_count"]:
        raise BacnetError("device_error", "too many records asked for")
    if after is None:
        want = STATION[position - 1: position - 1 + count]
    else:
        ref = trendlog.to_epoch(after, TZ)
        want = [r for r in STATION if r[0] > ref][:count]
    chunk = want[: REPLY["cap"]]
    recs = [(trendlog.from_epoch(ts, TZ), v, "", "value") for ts, v in chunk]
    return LogPage(records=recs, count=len(chunk), first_item=bool(chunk) and chunk[0] is STATION[0],
                   last_item=bool(chunk) and chunk[-1] is STATION[-1], more_items=len(want) > len(chunk),
                   last_stamp=recs[-1][0] if recs else None)


ph.client.read_log_page = fake_page
ph.conn.execute("INSERT INTO trendlogs(instance, name, present) VALUES (1, 'T1', 1)")


def hrow():
    return ph.conn.execute("SELECT * FROM trendlogs WHERE instance=1").fetchone()


def hcount():
    return ph.conn.execute("SELECT COUNT(*) AS n, COUNT(DISTINCT ts) AS d FROM station_history").fetchone()


used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 6))
# 7 records fit in a reply; every reply after the first starts with the record already held
check(state == "catching_up" and used == 6 and stored == 37 and hcount()["n"] == 37, "a copy stops at its request limit and says there is more", f"{used} {stored} {state}")
used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 50))
check(state == "ok" and stored == 63 and hcount()["n"] == 100 and hcount()["d"] == 100 and used <= 12,
      "the next pass picks up where it stopped and every record is stored once", f"{used} {stored} {state} {dict(hcount())}")
first = ph.conn.execute("SELECT MIN(ts) AS a, MAX(ts) AS b FROM station_history").fetchone()
check(first["a"] == NOW - 99 * 900 and first["b"] == NOW, "stored times are the station's times, to the hundredth")
used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 50))
check(used == 1 and stored == 0 and state == "ok", "an up-to-date history costs one request per pass", f"{used} {stored}")
STATION.append((NOW + 900.004, 999.0))
used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 50))
check(stored == 1 and hrow()["last_local"] == trendlog.stamp_text(trendlog.from_epoch(NOW + 900, TZ)), "a new record on the station is copied on the next pass")

ph.conn.execute("DELETE FROM station_history")
ph.conn.execute("UPDATE trendlogs SET last_local=NULL, last_ts=NULL")
REPLY["max_count"] = 5
CALLS["counts"].clear()
used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 60))
check(state == "ok" and stored == 101 and CALLS["counts"][:3] == [18, 9, 4] and set(CALLS["counts"][3:]) == {4},
      "a station that refuses large requests is asked for fewer records, and that size is remembered", str(CALLS["counts"][:6]))
REPLY["max_count"] = 10**6

ph.conn.execute("DELETE FROM station_history")
ph.conn.execute("UPDATE trendlogs SET last_local=NULL, last_ts=NULL")
ph._log_count.clear()
cfgh.data["histories"]["backfill_days"] = 0.25  # 6 hours = 24 quarter-hour records, plus the one added above
used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 60))
check(state == "ok" and 24 <= stored <= 26, "backfill_days limits how far back the first copy reaches", str(stored))
cfgh.data["histories"]["backfill_days"] = 0


async def replay_page(instance, after, count, position=1):
    """A station stuck replaying the same old records, as in the repeated autumn hour."""
    CALLS["n"] += 1
    recs = [(trendlog.from_epoch(NOW - 5 * 900 + k * 60, TZ), 1.0, "", "value") for k in range(count)]
    return LogPage(records=recs, count=count, first_item=False, last_item=False, more_items=True, last_stamp=recs[-1][0])


ph.client.read_log_page = replay_page
CALLS["n"] = 0
before = hcount()["n"]
used, stored, state = asyncio.run(ph._sync_history(hrow(), TZ, 500))
check(used <= 5 and stored == 0 and state == "error" and hcount()["n"] == before and "already stored" in (hrow()["last_error"] or ""),
      "a station that keeps replaying old records cannot trap the copy in a loop", f"{used} {stored} {state}")


async def dead_page(instance, after, count, position=1):
    raise BacnetError("timeout", "No response from the JACE")


ph.client.read_log_page = dead_page
try:
    asyncio.run(ph._sync_history(hrow(), TZ, 5))
    check(False, "a timeout during a copy is raised to the poller")
except BacnetError as exc:
    check(exc.kind == "timeout" and hrow()["sync_state"] == "error", "a timeout during a copy is raised to the poller and recorded")

# discovery: linking, and a different history appearing at the same instance number
from niagara_mcp.bacnet_client import TrendLogMeta  # noqa: E402

ph.conn.execute("INSERT INTO points(object_type, instance, name) VALUES ('analog-input', 7, 'RTU1_SpaceTemp')")
ph.conn.execute("INSERT INTO points(object_type, instance, name) VALUES ('analog-input', 8, 'RTU1_SupplyTemp')")
META = [TrendLogMeta(1, "/MyStation/RTU1_SpaceTemp", record_count=101, log_interval_s=900.0),
        TrendLogMeta(2, "SAT_Log", ref={"type": "analog-input", "instance": 8, "device": None})]


async def fake_meta(instances):
    return [m for m in META if m.instance in instances]


async def fake_clock():
    return trendlog.from_epoch(db.now() + 3600, trendlog.site_tz(cfgh))  # a station running an hour fast


ph.client.read_trendlog_meta = fake_meta
ph.client.read_device_clock = fake_clock
res = asyncio.run(ph._discover_histories([1, 2], 1000))
links = {r["instance"]: (r["point_id"], r["link_src"]) for r in ph.conn.execute("SELECT * FROM trendlogs")}
kept = hcount()["n"]
check(res["added"] == 1 and res["renamed"] == 1 and kept == 0 and hrow()["last_local"] is None,
      "a different history at the same instance number drops the old copy and starts again", f"{res} kept={kept}")
check(links[1][1] == "name" and links[2][1] == "reference" and res["linked"] == 2, "histories are linked by the station's reference or by name", str(links))
skew = float(ph.conn.execute("SELECT value FROM meta WHERE key='station_clock_skew_s'").fetchone()["value"])
check(3590 < skew < 3610, "the gap between the station clock and this laptop is recorded", str(skew))
ph.conn.execute("UPDATE trendlogs SET point_id=NULL, link_src='manual' WHERE instance=1")
asyncio.run(ph._discover_histories([1, 2], 1000))
check(ph.conn.execute("SELECT point_id, link_src FROM trendlogs WHERE instance=1").fetchone()["link_src"] == "manual"
      and ph.conn.execute("SELECT point_id FROM trendlogs WHERE instance=1").fetchone()["point_id"] is None,
      "a link set by hand survives the next discovery")
res = asyncio.run(ph._discover_histories([2], 1000))
check(res["removed"] == 1 and ph.conn.execute("SELECT present FROM trendlogs WHERE instance=1").fetchone()["present"] == 0,
      "a history that is no longer exported is kept but marked absent")
ph.conn.close()

print("Deadbands")
cfgd = load_config(temp_config())
pd_ = Poller(cfgd)
row = lambda units, tags="{}", otype="analog-value": {"deadband": None, "object_type": otype, "units": units, "tags": tags}
check(pd_._deadband(row("kilowatts")) == 0.05 and pd_._deadband(row("amperes")) == 0.1 and pd_._deadband(row("degrees-celsius")) == 0.2,
      "electrical units have their own deadbands")
check(pd_._deadband(row("no-units", '{"freq": true, "elec": true}')) == 0.01 and pd_._deadband(row("", '{"energy": true}')) == 0.1
      and pd_._deadband(row("no-units")) == 0.5 and pd_._deadband(row("no-units", otype="binary-value")) == 0.0,
      "a point sent with no unit takes the deadband of what it is tagged as measuring")
pd_.conn.close()

print("Niagara import parsing")
recs = niagara_import.parse_tags_csv("ord;name;tags\nstation:|slot:/Drivers/A/SAT;SAT;hs:point, hs:sensor hs:temp;n:name=foo\n")
check(recs[0]["tags"] == {"point": True, "sensor": True, "temp": True} and recs[0]["name"] == "SAT", "semicolon CSV with one tags column", str(recs))
recs = niagara_import.parse_tags_csv("Slot Path,hs:point,hs:sensor,hs:equipRef,n:type\nslot:/a/b,M,✓,r:abc AHU-1,x\n")
check(recs[0]["tags"] == {"point": True, "sensor": True, "equipRef": "AHU-1"}, "one column per tag, refs keep their display name", str(recs))
m = niagara_import.parse_export_table_csv("Name\tObject Type\tInstance\tPoint Ord\nX\tAnalog Value\t7\tstation:|slot:/Drivers/A/My$20Pt\n")
check(m == {"/drivers/a/my pt": ("analog-value", 7)}, "export table with separate type and instance columns, $20 unescaped", str(m))
recs = niagara_import.parse_nhaystack({"rows": [{"id": "r:x", "navName": "SAT", "axSlotPath": "slot:/Drivers/A/SAT",
                                               "point": "m:", "sensor": "m:", "curVal": "n:12.3 °C", "equipRef": "r:C.AHU1 AHU-1"}]})
check(recs[0]["ord"] == "slot:/Drivers/A/SAT" and recs[0]["tags"] == {"point": True, "sensor": True, "equipRef": "AHU-1"}, "nHaystack grid parses", str(recs))

print("Brick table")
try:
    from niagara_mcp import brick

    missing = brick.validate_table()
    check(not missing, "every built-in Brick class exists in the Brick ontology", str(missing))
except ImportError:
    print("  SKIP  brickschema not installed")

# ---- Real device strings (public BACnet captures: 2011 plugfest, ITI ICS-Security-Tools) ----
print("\nReal device strings from public captures")
from niagara_mcp.bacnet_client import clean_text  # noqa: E402
from niagara_mcp import vendors as _vendors  # noqa: E402
check(clean_text("V3.40\x00") == "V3.40" and clean_text("1403\x00") == "1403", "NUL padding stripped (Delta eZ)")
check(clean_text(" 4.0 ") == "4.0", "spaces stripped")
_real = [
    ({"vendor_id": 8, "model": "DNT-CHM221", "software": "4.0", "firmware": "9927"}, "delta", "bacstat"),
    ({"vendor_id": 8, "model": "eZ-V304AF", "software": "V3.40", "firmware": "1403"}, "delta", None),
    ({"vendor_id": 5, "vendor": "JCI", "model": "MS-NAE4510-2", "firmware": "5.1.0.4400"}, "jci", "metasys_engine"),
    ({"vendor_id": 24}, "alc", None),
    ({"vendor_id": 24, "vendor": "AutomatedLogic", "model": "LGE"}, "alc", None),
    ({"vendor_id": 2, "vendor": "Trane", "model": "UC400", "firmware": "1.00.042", "software": "5.00.009"}, "trane", "uc400"),
    ({"vendor_id": 2, "vendor": "Trane", "model": "Tracer SC"}, "trane", "sc"),
    ({"vendor_id": 8, "model": "DSC-1616E", "firmware": "15604", "software": "V3.40"}, "delta", "dsc"),
    ({"vendor_id": 8, "model": "DNT-T103", "firmware": "3319", "software": "4.0"}, "delta", "bacstat"),
    # Reliable (TestRun4 capture), TAC (plugfest EPICS), PICS strings of other vendors
    ({"vendor_id": 35, "vendor": "Reliable Controls Corporation", "model": "MACH-ProSys",
      "firmware": "7.06.14765|01,01|--,--|--,--|--,--|--,--|--,--|--,--|--,--"}, "reliable", "prosys"),
    ({"vendor_id": 35, "vendor": "Reliable Controls Corporation", "model": "MACH2", "firmware": "6.43 "}, "reliable", None),
    ({"vendor_id": 10, "vendor": "TAC", "model": "b3810", "firmware": "Bootloader 4.400032",
      "software": "Firmware 4.400032"}, "schneider", "b3"),
    ({"vendor_id": 10, "vendor": "TAC", "model": "Continuum Cyberstation"}, "schneider", None),
    ({"vendor": "Johnson Controls\u00ae", "model": "FX-PCA2513-0"}, "jci", "fx_pc"),  # PICS spelling, no vendor ID
    ({"vendor": "JCI", "model": "MS-NAE4510-2"}, "jci", "metasys_engine"),  # NAE's name on the wire, no vendor ID
    ({"vendor": "Global Control 5 S.A.", "model": "iSMA-B-AAC20"}, "isma", "aac20"),  # BTL-30607 company name
    ({"vendor": "Delta Controls", "model": "DSC-1616E"}, "delta", "dsc"),
    ({"vendor": "AutomatedLogic", "model": "LGE"}, "alc", None),
    ({"vendor": "Distech Controls Inc.", "model": "ECYA1000 24 SVS"}, "distech", None),
    ({"vendor_id": 7, "model": "PXC24.2-UCM.A", "firmware": "3.2.2"}, "siemens", None),
]
_tr = _vendors.registry()["trane"]
check(not _tr.compat_findings({"vendor_id": 2, "model": "Tracer SC", "firmware": "4.4.44_SCNbuild-Tracer SC-DEVELOPMENT",
                               "software": "6.2.1"}),
      "SC+ 6.2.1 with a build string in Firmware_Revision raises no version warning")
check(len(_tr.compat_findings({"vendor_id": 2, "model": "Tracer SC", "firmware": "2.6.30_HwVer12A-hydra",
                               "software": "v3.00.0558 (release)"})) == 2,
      "legacy Tracer SC v3.00 (real strings) is still flagged as older than SC+ 5.8 / 6.0")
# version strings as real devices print them: the parser must pick the release, not a build or a prefix
from niagara_mcp.vendors.base import version_tuple as _vt  # noqa: E402
for _txt, _want in (("7.06.14765|01,01|--,--|--,--|--,--|--,--|--,--|--,--|--,--", (7, 6, 14765)),  # Reliable composite
                    ("6.43 ", (6, 43)),
                    ("Firmware 4.400032", (4, 400032)),  # TAC b3 Application_Software_Version
                    ("Bootloader 4.400032", (4, 400032)),  # TAC b3 Firmware_Revision
                    ("FW=02.20.121.18-55", (2, 20, 121, 18)),  # Siemens PXC4/5, "-NN" suffix dropped
                    ("02.20.172.27", (2, 20, 172, 27)),
                    ("FW=V6", (6,)),  # Desigo PX PICS
                    ("FW=01.21.31.110;WPC=1.4.130;SVS300.1:SBC=13.21;", (1, 21, 31, 110)),
                    ("1.00 (build 05)", (1, 0)),  # Honeywell Spyder Micro
                    ("Tridium 3.6.38", (3, 6, 38)),
                    ("6.00a-069", (6, 0)),  # Carrier Open BTL software version
                    ("1.14.17053.1", (1, 14, 17053, 1))):  # Distech ECLYPSE
    check(_vt(_txt) == _want, f"version_tuple({_txt!r})", str(_vt(_txt)))
_rl, _sc, _sm = (_vendors.registry()[k] for k in ("reliable", "schneider", "siemens"))
_pros = {"vendor_id": 35, "model": "MACH-ProSys", "firmware": "7.06.14765|01,01|--,--|--,--|--,--|--,--|--,--|--,--|--,--"}
check([f.check for f in _rl.compat_findings(_pros)] == ["compat_host_mpa_alarms"],
      "Reliable composite firmware 7.06 is below the 7.50 host rule and not mistaken for v8",
      str([f.check for f in _rl.compat_findings(_pros)]))
check(not _rl.compat_findings({**_pros, "firmware": "7.50.14000|01,01"}), "Reliable 7.50 build 14000 is not below 7.50")
check(not _sc.compat_findings({"vendor_id": 10, "model": "b3810", "firmware": "Bootloader 4.400032",
                               "software": "Firmware 4.400032"}),
      "TAC b3810 prefixed version strings raise no EBO version rule")
_pxc = {"vendor_id": 7, "model": "PXC5.E003"}
check("compat_pxc457_dcc_import" in {f.check for f in _sm.compat_findings({**_pxc, "firmware": "FW=02.20.121.18-55"})},
      "Siemens PXC5 'FW=02.20.121.18-55' reads as 2.20.121 (below 2.20.172)")
check(not _sm.compat_findings({**_pxc, "firmware": "02.20.172.27"}), "Siemens PXC5 02.20.172.27 passes the Desigo CC import rule")
check("compat_pxc_compact_btl" in {f.check for f in _sm.compat_findings({"vendor_id": 7, "model": "PXC24.2-UCM.A",
                                                                        "firmware": "2.9"})},
      "Siemens model string PXC24.2-UCM.A reaches the Compact rules")
check(next(l for l in _rl.product_lines if l.key == "prosys").model_status == "VERIFIED"
      and next(l for l in _sc.product_lines if l.key == "b3").model_status == "VERIFIED",
      "prosys and b3 model matches are marked VERIFIED (real strings seen)")
for _info, _vid, _line in _real:
    _hits = _vendors.detect(_info)
    _ok = bool(_hits) and _hits[0]["id"] == _vid and (_line is None or (_hits[0]["line"] and _hits[0]["line"].key == _line))
    check(_ok, f"real device {_info.get('model') or _info['vendor_id']} -> {_vid}/{_line}", str(_hits[:1]))

# ---- A device that aborts every ReadPropertyMultiple (Alerton/JACE capture) ----
print("\nRPM refused: fall back to single reads and remember it")
import asyncio as _aio  # noqa: E402
from niagara_mcp.bacnet_client import BacnetClient, BacnetError  # noqa: E402

class _FakeApp:
    def __init__(self):
        self.reads = 0
    async def read_property(self, addr, oid, prop):
        self.reads += 1
        return 21.5

async def _rpm_refused():
    c = BacnetClient.__new__(BacnetClient)
    c.jace_address, c._addr, c._rpm_off_until, c.cfg = "10.0.0.9", None, 0.0, {"poller": {"rpm_batch": 15}}
    c._app = _FakeApp()
    calls = {"rpm": 0}
    async def _rpm(chunk, what):
        calls["rpm"] += 1
        raise BacnetError("device_error", "abort: 70")
    async def _call(coro, what, budget=None):
        return await coro
    c._rpm, c._oid, c._call = _rpm, (lambda t, i: (t, i)), _call
    specs = [("analog-value", n, ["present-value", "status-flags"]) for n in range(1, 9)]
    first = await c._rpm_batched(specs, "read present values")
    rpm_first = calls["rpm"]
    second = await c._rpm_batched(specs, "read present values")
    return first, second, rpm_first, calls["rpm"]

_first, _second, _rpm1, _rpm2 = _aio.run(_rpm_refused())
check(len(_first) == 8 and _first[("analog-value", 1)]["present-value"] == 21.5, "values come back through single reads")
check(_rpm2 == _rpm1, "after a minimal RPM is refused, the next poll skips RPM", f"rpm calls {_rpm1} then {_rpm2}")
check(len(_second) == 8, "second poll still returns every point")

# ---- Names and units as a real 4.14 station exported them (bench JACE, Dec 2026) ----
print("\nReal station export quirks")
from niagara_mcp import tagger as _tg  # noqa: E402
_slot = _tg.infer({"object_type": "analog-input", "name": "Drivers.BacnetNetwork.PS3HD-R-D-N.points.Current CH1 A",
                   "description": "", "units": "amperes", "commandable": 0}, {})
check(_slot.equip and _slot.equip["id"] == "PS3HD-R-D-N" and _slot.tags.get("current") is True,
      "slot-path name: device becomes the equipment, point read as current", str(_slot.equip))
_nu = _tg.infer({"object_type": "analog-value", "name": "Imported Energy Sum Element A", "description": "",
                 "units": "no-units", "commandable": 0}, _tg.load_abbrev(None))
check(any("no units" in n for n in _nu.notes), "energy point exported as no-units is flagged", "; ".join(_nu.notes))
check(_nu.hold and any("no units" in n for n in _nu.hold), "...and held for review even though the name reads cleanly", str(_nu.hold))

print("\nMultistate writes (state names and range)")
import json as _json  # noqa: E402

_ms = {"name": "Mode", "object_type": "multi-state-value", "units": "", "present": 1, "commandable": 1,
       "extra": _json.dumps({"state_text": ["Off", "Eco", "Comfort", "Boost"]})}
check(overrides.coerce_value(_ms, "comfort", {}) == 3.0 and overrides.coerce_value(_ms, 4, {}) == 4.0
      and overrides.coerce_value(_ms, "2", {}) == 2.0, "a state name (any case), number or numeric string is accepted")
for _bad in (5, 0, 2.5, "Turbo"):
    try:
        overrides.coerce_value(_ms, _bad, {})
        check(False, f"multistate value {_bad!r} refused")
    except overrides.OverrideRefused:
        check(True, f"multistate value {_bad!r} refused")
check(overrides.coerce_value({**_ms, "extra": "{}"}, 7, {}) == 7.0, "with no State_Text known, a whole number is passed on")
check(overrides.state_name(_ms, 3) == "Comfort" and overrides.state_name(_ms, 9) is None and overrides.state_name(P, 3) is None,
      "state_name maps a state number to its text")

# ---- Model_Name strings from internet-scan banners (Shodan product facet, Dec 2026) ----
print("\nModel names seen in internet-scan banners")
for _vid, _m, _vend, _line in [(8, "DSC_1616E", "delta", "dsc"), (8, "DSC_R2424E", "delta", "dsc"), (8, "eBMGR-TCH", "delta", "entelibus"),
                               (8, "eZ-V304AF", "delta", "ezv"), (8, "DSC1616E", "delta", "dsc"), (8, "DSC_1616E-MOD1", "delta", "dsc"),
                               (8, "DSM_RTR-ENO", "delta", "dsm_rtr"), (8, "eBMGR-TCH-MOD1", "delta", "entelibus"), (8, "Red5-PLUS-1146", "delta", "red5"), (35, "MACH-ProWebCom", "reliable", "proweb"),
                               (7, "PXC4.E16", "siemens", "pxc_new"), (7, "PXC100-E.D / HW=V3.00", "siemens", "desigo_px"),
                               (7, "Siemens BACnet Field Panel", "siemens", "apogee_pxc"), (2, "TES Workstation", "trane", "sc"),
                               (364, "ECY-S1000 Rev 1.0A", "distech", "eclypse"), (24, "LGR25", "alc", "me_lgr"),
                               (28, "BAC-5051E", "kmc", "router"), (17, "PEC BACnet", "honeywell", "pec"), (17, "SpyderRelays", "honeywell", "spyder"), (8, "eZNT-Wi-T304CHM", "delta", "eznt"), (7, "PXC64-U + PXA30-W2 / HW=V2.00", "siemens", "desigo_px"), (7, "PXA40-W2", "siemens", "desigo_px"), (7, "Insight", "siemens", "desigo_cc"), (10, "AS", "schneider", "as"), (2, "Symbio 400-500", "trane", "symbio400_500"), (17, "Spyder", "honeywell", "spyder"), (8, "Red5-EDGE-634", "delta", "red5"), (8, "O3-DIN-SRC", "delta", "o3din"), (8, "eBMGR-2", "delta", "entelibus"), (17, "Spyder", "honeywell", "spyder"), (17, "Stryker", "honeywell", "stryker"), (17, "Niagara4 Station", "honeywell", "supervisor"), (17, "WEB-EAGLEN026ND", "honeywell", "ciper"), (17, "CIPer Model 30", "honeywell", "ciper"), (17, "BACnet Direct", "honeywell", "ebi"), (826, "iSMA-B-8I-IP", "isma", "io"), (10, "AS-P", "schneider", "as"),
                               (5, "MS-NAE5510-3", "jci", "metasys_engine"),
                               # Carrier-branded (Vendor_Name "Carrier Corporation", ALC BOOT/MAIN firmware)
                               (16, "XT-RB", "alc", "carrier_ivu"), (16, "TV-ISO-E2", "alc", "carrier_ivu"),
                               (16, "iVu Open Router", "alc", "carrier_ivu"), (16, "i-Vu CCN Router", "alc", "carrier_ivu"),
                               (16, "PSM-IO", "alc", "carrier_ivu"), (16, "iVu-Exp", "alc", "carrier_ivu")]:
    _h = _vendors.detect({"vendor_id": _vid, "model": _m})
    check(bool(_h) and _h[0]["id"] == _vend and _h[0]["line"] is not None and _h[0]["line"].key == _line,
          f"{_m!r} -> {_vend}/{_line}", str(_h[:1]))

# ---- A plain Tridium station must not be taken for a rebranded Honeywell one ----
from niagara_mcp import vendors as _v  # noqa: E402
_h = [d["id"] for d in _v.detect({"vendor_id": 36, "vendor": "Tridium", "model": "Niagara4 Station"})]
check("honeywell" not in _h, "vendor 36 'Niagara4 Station' is not claimed by the Honeywell bolt-on", str(_h))

# ---- Tracer SC / SC+ version fields as internet-scan banners show them ----
print("\nTracer SC+ version strings seen in internet-scan banners")
from niagara_mcp.vendors import trane as _trane  # noqa: E402
from niagara_mcp.vendors.base import compat_hits as _ch  # noqa: E402
for _m, _fw, _sw, _want in [("Tracer SC+", "R24.V5", "v6.40.2415 (release)", set()),
                            ("Tracer SC+", "4.4.44_Zeus-DEV1.0.0", "v5.10.1311 (release)", {"sc_comm34_sw", "sc_bacnet_sc_sw"}),  # 5.10 = 5.1
                            ("Tracer SC+", "4.4.44_SCNbuild", "v5.50.1525 (release)", {"sc_comm34_sw", "sc_bacnet_sc_sw"}),
                            ("Tracer SC+", "R15.V2", "v5.80.1821 (release)", {"sc_comm34_sw"}),
                            ("Tracer SC", "2.6.30_HwVer12AB-hydra", "v4.40.1230 (release)", {"sc_comm34_sw", "sc_bacnet_sc_sw"})]:
    _ids = {f.check[len("compat_"):] for f in _ch(_trane.PROFILE.compat, {"vendor_id": 2, "model": _m, "firmware": _fw, "software": _sw})
            if f.check.startswith("compat_sc_")}
    check(_ids == _want, f"{_m} fw {_fw!r} sw {_sw!r} -> {sorted(_want)}", str(sorted(_ids)))

# ---- Niagara station identity as public scan banners show it (Shodan BACnet banners, N4 4.3 to 4.14; AX; OEM) ----
print("\nNiagara identity strings seen on real stations")
import os as _os  # noqa: E402
from pathlib import Path as _Path  # noqa: E402
# server.py loads a config when imported; give it the shipped simulator one if none is set
_os.environ.setdefault("NIAGARA_MCP_CONFIG", str(_Path(__file__).resolve().parents[1] / "niagara_mcp" / "configs" / "config.sim.yaml"))
from niagara_mcp.server import _niagara_version as _nv  # noqa: E402
for _fw, _sw, _want in [("4.14.0.162", "Tridium 4.14.0.162", (4, 14)), ("4.3.58.22.5", "Tridium 4.3.58.18", (4, 3)),
                        ("4.4.92.2", "Distech Controls 4.6.18213.1", (4, 4)),
                        ("3.8.208", "1.5.20170510.1 - BACnet: Tridium 3.8.41.32", (3, 8)),
                        ("3.8.111", "Tridium 3.8.111", (3, 8))]:
    _r = _nv({"firmware": _fw, "software": _sw})
    check(_r and (_r["major"], _r["minor"]) == _want, f"Niagara version from {_fw!r} / {_sw!r} -> {_want}", str(_r))

# Delta enteliBUS CVE-2019-9569 rule: V3 build numbers in Firmware_Revision; V4 "-2" models excluded
from niagara_mcp.vendors import delta as _delta  # noqa: E402
_dr = lambda m, fw: [f.check for f in _ch(_delta.PROFILE.compat, {"model": m, "firmware": fw})]  # noqa: E731
check("compat_entelibus_cve_2019_9569" in _dr("eBMGR-TCH", "571848") or any("entelibus_cve" in k for k in _dr("eBMGR-TCH", "571848")),
      "enteliBUS build 571848 flagged for CVE-2019-9569", str(_dr("eBMGR-TCH", "571848")))
check(not any("entelibus_cve" in k for k in _dr("eBMGR-TCH", "804872")), "enteliBUS build 804872 not flagged")
check(not any("entelibus_cve" in k for k in _dr("eBMGR-2", "8.0.0.EBUS.1.387")), "V4 eBMGR-2 not flagged")
_ds = lambda m, sw: [f.check for f in _ch(_delta.PROFILE.compat, {"model": m, "software": sw})]  # noqa: E731
check(any("v4_secb0015" in k for k in _ds("Red5-PLUS-1146", "4.19.0.266 (4180-001)")), "Red5 4.19 flagged for SecB0015")
check(not any("v4_secb0015" in k for k in _ds("Red5-PLUS-1146", "4.21.0.322 (4210-001)")), "Red5 4.21.0.322 not flagged")
check(any("secb0016_419" in k for k in _ds("Red5-PLUS-606", "4.19.0.266 (4180-001)")), "Red5-PLUS 4.19.0.266 flagged for SecB0016")
check(not any("secb0016" in k for k in _ds("Red5-EDGE-634", "4.19.0.266")), "Red5-EDGE not in SecB0016")
check(any("o3_secb0015" in k for k in _ds("O3-EDGE-02", "4.19.0.100")) and not any("v4_secb0015" in k for k in _ds("O3-EDGE-02", "4.19.0.100")),
      "O3 uses the O3 SecB0015 path")

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)

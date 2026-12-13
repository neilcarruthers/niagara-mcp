"""Offline checks for multi-station config loading and the weekly-schedule helpers.

    python tests/test_stations_schedules.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests

from niagara_mcp import config  # noqa: E402
from niagara_mcp import schedules as sched  # noqa: E402

RESULTS: list[bool] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    RESULTS.append(bool(ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))


def write(text: str) -> Path:
    d = Path(tempfile.mkdtemp())
    p = d / "config.yaml"
    p.write_text(textwrap.dedent(text), encoding="utf-8")
    return p


def raises(fn, needle: str) -> bool:
    try:
        fn()
    except config.ConfigError as exc:
        return needle in str(exc)
    return False


print("Config: one station (original layout)")
p = write("""
    site: {id: office, name: Office, tz: America/Winnipeg}
    bacnet: {jace_address: 192.168.1.140}
""")
st = config.load_stations(p)
cfg = st["default"]
check(list(st) == ["default"] and cfg.station == "default" and cfg.kind == "niagara", "a file without stations: is one station")
check(cfg.db_path == p.parent / "data/bas.db" and cfg.audit_log_path == p.parent / "audit.log",
      "single station keeps data/bas.db and audit.log")
check(config.station_names(p) == ["default"], "station_names of a one-station file")
check(config.load_config(p).station == "default", "load_config with no station name")

print("Config: several stations")
p = write("""
    site: {tz: America/Winnipeg}
    bacnet: {local_port: 47808}
    writes: {priority: 9}
    stations:
      office:
        bacnet: {jace_address: 192.168.1.140}
        writes: {allowlist: {Office_SP: {min: 1, max: 5}}}
      plant:
        kind: bacnet
        site: {name: Central Plant}
        bacnet: {device_address: 192.168.1.60, device_instance: 2001}
        writes: {schedules: {Occ_Sched: {}}}
""")
st = config.load_stations(p)
o, pl = st["office"], st["plant"]
check(list(st) == ["office", "plant"], "stations in file order")
check(o.db_path.name == "office.db" and pl.db_path.name == "plant.db" and o.audit_log_path.name == "audit.office.log",
      "each station gets its own database and audit log")
check(o["bacnet"]["local_port"] == 47808 and pl["bacnet"]["local_port"] == 47809, "local UDP ports are assigned per station")
check(pl.kind == "bacnet" and not pl.is_niagara and pl.health_names() == {}, "kind: bacnet has no Niagara health points")
check(o.health_names() != {}, "a JACE station keeps its health points")
check(pl["bacnet"]["jace_address"] == "192.168.1.60" and pl["bacnet"]["jace_device_instance"] == 2001,
      "device_address / device_instance are accepted for non-JACE controllers")
check(pl["site"]["name"] == "Central Plant" and pl["site"]["tz"] == "America/Winnipeg" and o["site"]["name"] == "office",
      "site settings merge over the shared ones; name defaults to the station name")
check("Office_SP" in o.allowlist and pl.allowlist == {} and pl.schedule_allowlist == {"Occ_Sched": {}}
      and o.schedule_allowlist == {}, "write allowlists stay with their own station")
check(o.write_priority == 9 and pl.write_priority == 9, "shared settings such as the write priority reach every station")
check(o["bacnet"]["local_device_instance"] != pl["bacnet"]["local_device_instance"],
      "each station's poller gets its own BACnet device instance")
check(raises(lambda: config.load_stations(write("""
    writes: {allowlist: {Shared_SP: {min: 1, max: 5}}}
    stations:
      a: {bacnet: {jace_address: 10.0.0.1}}
""")), "Put it under each station"), "a top-level allowlist in a multi-station file is refused")
check(raises(lambda: config.load_stations(write("""
    stations:
      a: {bacnet: {jace_address: 10.0.0.1}}
      b: {bacnet: {adress: 10.0.0.2}}
""")), "stations.b: set bacnet.jace_address"), "a station without its own address is refused (no silent default)")
check(raises(lambda: config.load_stations(write("""
    stations:
      a: {bacnet: {jace_address: 10.0.0.1, jace_device_instance: 5}}
      b: {bacnet: {jace_address: 10.0.0.1, jace_device_instance: 5}}
""")), "same controller"), "two stations pointing at one controller are refused")
check(o.reports_dir.parts[-2:] == ("reports", "office"), "reports go to reports/<station>")
check(config.load_config(p, "plant").station == "plant" and config.load_config(p).station == "office",
      "load_config by name, defaulting to the first station")
check(raises(lambda: config.load_config(p, "nope"), "No station named"), "unknown station name is refused")

check(raises(lambda: config.load_stations(write("""
    stations:
      a: {bacnet: {jace_address: 10.0.0.1, local_port: 47808}}
      b: {bacnet: {jace_address: 10.0.0.2, local_port: 47808}}
""")), "local UDP port"), "two stations on one local port are refused")
check(raises(lambda: config.load_stations(write("""
    stations:
      a: {bacnet: {jace_address: 10.0.0.1}, paths: {db: data/x.db}}
      b: {bacnet: {jace_address: 10.0.0.2}, paths: {db: data/x.db}}
""")), "share paths.db"), "two stations sharing a database are refused")
check(raises(lambda: config.load_stations(write("""
    stations:
      a: {kind: modbus, bacnet: {jace_address: 10.0.0.1}}
""")), "kind must be"), "unknown station kind is refused")
check(raises(lambda: config.load_stations(write("""
    stations:
      "bad name": {bacnet: {jace_address: 10.0.0.1}}
""")), "Station name"), "station names are restricted to safe characters")
check(raises(lambda: config.load_stations(write("""
    bacnet: {jace_address: 10.0.0.1}
    writes: {priority: 5}
""")), "Priorities 1-7"), "the priority floor still holds")

us = config.load_config(write("""
    bacnet: {jace_address: 10.0.0.1}
    energy: {units: us, currency: USD, rate_per_ccf_gas: 1.2}
"""))
check(us["energy"]["units"] == "us" and us["energy"]["currency"] == "USD" and us["energy"]["rate_per_kwh"] is None,
      "US units and USD currency are accepted, other energy defaults kept")
check(raises(lambda: config.load_config(write("""
    bacnet: {jace_address: 10.0.0.1}
    energy: {units: imperial}
""")), "metric or us"), "an unknown unit system is refused")
check(raises(lambda: config.load_config(write("""
    bacnet: {jace_address: 10.0.0.1}
    energy: {currency: dollars}
""")), "three-letter"), "a currency that is not a three-letter code is refused")

print("Schedules: parsing")
check(sched.parse_day("Mon") == 0 and sched.parse_day("sunday") == 6 and sched.parse_day(2) == 2, "day names and numbers")
check([sched.parse_time(x) for x in ("7:00", "0730", "5 pm", "12:15 am", "18:00:30")] ==
      ["07:00", "07:30", "17:00", "00:15", "18:00:30"], "24-hour, compact and am/pm times")
for bad in ("25:00", "7:61", "13 pm", "noon"):
    try:
        sched.parse_time(bad)
        check(False, f"bad time {bad!r} refused")
    except sched.ScheduleError:
        check(True, f"bad time {bad!r} refused")

weekly = [[{"time": "07:00", "type": "enumerated", "value": 1}, {"time": "18:00", "type": "enumerated", "value": 0}]] * 5 + [[], []]
default = {"type": "enumerated", "value": 0}
check(sched.value_type(weekly, default) == "enumerated" and sched.value_type([[]] * 7, {"type": "real", "value": 18}) == "real",
      "value type from entries, else the default")
day = sched.build_day([{"time": "17:00", "value": "off"}, {"time": "6:30", "value": "occupied"}], "enumerated", None, 6)
check(day == [{"time": "06:30", "type": "enumerated", "value": 1}, {"time": "17:00", "type": "enumerated", "value": 0}],
      "entries are typed, coerced and sorted", str(day))
check(sched.build_day([{"time": "8:00", "value": "default"}], "real", None, 6)[0]["type"] == "null",
      "'default' hands back to the schedule default")


def refused(fn, needle: str) -> bool:
    try:
        fn()
    except sched.ScheduleError as exc:
        return needle in str(exc)
    return False


LIM = {"min": 15, "max": 26}
check(refused(lambda: sched.build_day([{"time": "8:00", "value": "x"}], "real", LIM, 6), "not a number"), "text in a numeric schedule refused")
check(refused(lambda: sched.build_day([{"time": "8:00", "value": 21}], "real", None, 6), "needs values or min and max"),
      "a numeric schedule with no limits in config cannot be edited")
check(refused(lambda: sched.build_day([{"time": "8:00", "value": 40}], "real", LIM, 6), "outside the limits"),
      "a value outside min/max is refused")
check(sched.build_day([{"time": "8:00", "value": "21.5"}], "real", LIM, 6)[0]["value"] == 21.5, "a value inside min/max is accepted")
for bad in ("nan", "inf", float("nan"), 1e9):
    check(refused(lambda bad=bad: sched.build_day([{"time": "8:00", "value": bad}], "real", LIM, 6), ""),
          f"real value {bad!r} refused")
for bad in ("inf", "nan", 99999):
    check(refused(lambda bad=bad: sched.build_day([{"time": "8:00", "value": bad}], "enumerated", None, 6), ""),
          f"state value {bad!r} refused cleanly")
check(refused(lambda: sched.build_day([{"time": "8:00", "value": 25}], "real", [18, 21], 6), "not one of the values"),
      "values outside the allowed list refused")
check(not refused(lambda: sched.build_day([{"time": "8:00", "value": "21"}], "real", [18, 21], 6), "x"),
      "allowed numeric value accepted as text")
check(refused(lambda: sched.build_day([{"time": f"{h}:00", "value": 1} for h in range(7)], "enumerated", None, 6), "At most 6"),
      "too many entries in a day refused")
check(refused(lambda: sched.build_day([{"time": "8:00", "value": 1}, {"time": "08:00", "value": 0}], "enumerated", None, 6), "Two entries"),
      "duplicate times refused")
check(refused(lambda: sched.build_day([{"time": "8:00", "value": 1.5}], "enumerated", None, 6), "whole number"),
      "fractions in a state schedule refused")
check(refused(lambda: sched.coerce(1, None), "no entries or default"), "an empty untyped schedule cannot be typed safely")

print("Schedules: comparing and describing")
check(sched.same_week(weekly, [list(d) for d in weekly]), "identical weeks compare equal")
moved = [list(d) for d in weekly]
moved[2] = [{"time": "07:00:00", "type": "enumerated", "value": 1}, {"time": "18:00", "type": "enumerated", "value": 0}]
check(sched.same_week(weekly, moved), "07:00 and 07:00:00 are the same time")
moved[2] = [{"time": "07:00", "type": "enumerated", "value": 1}]
check(not sched.same_week(weekly, moved), "a removed entry is a difference")
check(sched.describe_day(weekly[0]) == "07:00 -> 1, 18:00 -> 0" and sched.describe_day([]).startswith("no changes"),
      "days described in plain text")
check(sched.value_at(weekly, default, 0, "12:00")["value"] == 1 and sched.value_at(weekly, default, 0, "06:00") == default
      and sched.value_at(weekly, default, 5, "12:00") == default, "value at a time falls back to the default")

check(raises(lambda: config.load_stations(write("""
    stations:
      a: {bacnet: {jace_address: 10.0.0.1, local_ip: auto, local_port: 47808}}
      b: {bacnet: {jace_address: 10.0.0.2, local_ip: 10.0.0.50/24, local_port: 47808}}
""")), "local UDP port"), "local_ip auto and an explicit address on the same port clash")
check(raises(lambda: config.load_stations(write("""
    stations:
      a: {bacnet: {jace_address: 10.0.0.1}, paths: {db: data/x.db}}
      b: {bacnet: {jace_address: 10.0.0.2}, paths: {db: data/../data/x.db}}
""")), "share paths.db"), "two spellings of the same database path are caught")

print("Schedules: exceptions")
check(sched.parse_date("2026-12-25") == "2026-12-25" and sched.parse_date("Dec 25, 2026") == "2026-12-25"
      and sched.parse_date("*-12-25") == "*-12-25" and sched.parse_date("*-02-29") == "*-02-29", "exception dates")
check(refused(lambda: sched.parse_date("2026-13-01"), "Could not read") and refused(lambda: sched.parse_date("*-02-30"), "not a valid"),
      "bad exception dates refused")
OFF = [{"time": "00:00", "value": "off"}]
e1 = sched.build_exception("2026-12-25", "", OFF, 10, "enumerated", None, 6)
check(e1 == {"kind": "date", "date": "2026-12-25", "priority": 10,
             "periods": [{"time": "00:00", "type": "enumerated", "value": 0}]}, "single-day exception", str(e1))
e2 = sched.build_exception("2026-12-24", "2027-01-02", OFF, 12, "enumerated", None, 6)
check(e2["kind"] == "date_range" and e2["start"] == "2026-12-24" and e2["end"] == "2027-01-02", "date-range exception")
check(refused(lambda: sched.build_exception("2027-01-02", "2026-12-24", OFF, 10, "enumerated", None, 6), "before the start"),
      "a range that ends before it starts is refused")
check(refused(lambda: sched.build_exception("*-12-24", "2026-12-26", OFF, 10, "enumerated", None, 6), "full dates"),
      "a yearly date cannot start a range")
check(refused(lambda: sched.build_exception("2026-12-25", "", OFF, 0, "enumerated", None, 6), "1 (highest)")
      and refused(lambda: sched.build_exception("2026-12-25", "", OFF, 17, "enumerated", None, 6), "1 (highest)"),
      "exception priority must be 1-16")
check(refused(lambda: sched.build_exception("2026-12-25", "", [{"time": "0:00", "value": 30}], 10, "real",
                                            {"min": 15, "max": 26}, 6), "outside the limits"),
      "exception values obey the schedule's limits")
check(sched.same_exceptions([e1, e2], [dict(e1), dict(e2)]) and not sched.same_exceptions([e1], [e2]), "exception lists compare")
check(sched.describe_exception(e2) == "2026-12-24 to 2027-01-02 (priority 12): 00:00 -> 0"
      and sched.describe_when({"kind": "date", "date": "*-12-25"}) == "every year on 12-25", "exceptions described in plain text")

check(refused(lambda: sched.parse_date("2155-12-25"), "between 1990 and 2150") and refused(lambda: sched.parse_date("1899-01-01"), "between"),
      "years BACnet cannot carry are refused (2155 would read as any year)")
check(refused(lambda: sched.build_exception("2026-12-25", "", [], 10, "enumerated", None, 6), "at least one time"),
      "an exception with no program is refused")
check(refused(lambda: sched.build_exception("2026-12-25", "", OFF, True, "enumerated", None, 6), "whole number")
      and refused(lambda: sched.build_exception("2026-12-25", "", OFF, 10.5, "enumerated", None, 6), "whole number"),
      "exception priority must be a real whole number")
check(not sched.same_day([{"time": "07:00", "type": "real", "value": 1}], [{"time": "07:00", "type": "enumerated", "value": 1}])
      and not sched.same_day([{"time": "07:00:00.50", "type": "enumerated", "value": 1}], [{"time": "07:00", "type": "enumerated", "value": 1}]),
      "value types and hundredths of a second are compared")
from niagara_mcp import bacnet_client as bc  # noqa: E402
from bacpypes3.primitivedata import Date as _D  # noqa: E402

check(bc._date_text(_D((255, 255, 255, 1))) == "*-*-* (mon)" and bc._date_text(_D((126, 12, 25, 255))) == "2026-12-25"
      and bc._date_text(_D((255, 13, 32, 255))) == "*-odd-last", "BACnet dates rendered with wildcards and day of week")
try:
    bc._date_wire("2155-12-25")
    check(False, "a year that would wrap is never written")
except bc.BacnetError:
    check(True, "a year that would wrap is never written")

print("Alarms: flapping")
from niagara_mcp import poller as poller_mod  # noqa: E402

pdir = Path(tempfile.mkdtemp())
pc = config.load_config(write(f"""
    bacnet: {{jace_address: 10.0.0.1}}
    paths: {{db: {pdir}/a.db, audit_log: {pdir}/audit.log, logs: {pdir}/logs}}
"""))
pl = poller_mod.Poller(pc)
pl.conn.execute("INSERT INTO points(id, object_type, instance, name) VALUES (1, 'analog-input', 1, 'AHU1_SAT')")
pt = pl.conn.execute("SELECT * FROM points WHERE id=1").fetchone()


class R:
    def __init__(self, flags):
        self.status_flags, self.value, self.error = flags, 20.0, None


for ts, flags in ((1000, "in-alarm"), (1010, ""), (1030, "in-alarm"), (1040, ""), (1060, "in-alarm"), (1100, ""),
                  (1500, "in-alarm")):
    pl._track_alarms(pt, R(flags), ts)
rows = pl.conn.execute("SELECT start_ts, end_ts, flaps FROM alarms ORDER BY id").fetchall()
check([tuple(r) for r in rows] == [(1000, 1100, 2), (1500, None, 0)],
      "an alarm that comes back within the flap window is one alarm with a flap count", str([tuple(r) for r in rows]))
pl.conn.execute("INSERT INTO points(id, object_type, instance, name) VALUES (2, 'binary-input', 2, 'EF1_Sts')")
pt2 = pl.conn.execute("SELECT * FROM points WHERE id=2").fetchone()
t0 = 5000
for k in range(30):  # chatters every 30 s for 15 min: capped at 20 flaps per row
    pl._track_alarms(pt2, R("in-alarm"), t0 + k * 30)
    pl._track_alarms(pt2, R(""), t0 + k * 30 + 10)
rows = pl.conn.execute("SELECT flaps FROM alarms WHERE point_id=2 ORDER BY id").fetchall()
check([r["flaps"] for r in rows] == [20, 8], "a flap chain is capped, so long chatter still shows as new alarms",
      str([r["flaps"] for r in rows]))
pl.conn.close()

passed = sum(RESULTS)
print(f"\n{passed} of {len(RESULTS)} checks passed")
print("ALL PASSED" if passed == len(RESULTS) else "SOME CHECKS FAILED")
sys.exit(0 if passed == len(RESULTS) else 1)

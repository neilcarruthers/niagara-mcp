"""Offline checks for multi-station config loading and the weekly-schedule helpers.

    python tests/test_stations_schedules.py
"""

from __future__ import annotations

import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import schedules as sched  # noqa: E402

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

passed = sum(RESULTS)
print(f"\n{passed} of {len(RESULTS)} checks passed")
print("ALL PASSED" if passed == len(RESULTS) else "SOME CHECKS FAILED")
sys.exit(0 if passed == len(RESULTS) else 1)

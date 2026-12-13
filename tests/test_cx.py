"""Checks for the commissioning module (cx.py). No network, no simulator.

    python tests/test_cx.py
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
os.chdir(ROOT)

from niagara_mcp import config  # noqa: E402
from niagara_mcp import cx  # noqa: E402
from niagara_mcp import db  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def raises(fn, *words) -> tuple[bool, str]:
    try:
        fn()
    except ValueError as exc:
        msg = str(exc)
        return all(w in msg for w in words), msg
    return False, "no error raised"


# ----------------------------------------------------------------- fixtures
tmp = Path(tempfile.mkdtemp(prefix="niagara_cx_"))
conn = db.connect(tmp / "cx.db")
db.init(conn)
cx.init(conn)
cx.init(conn)  # idempotent

POINTS = [
    # name, object_type, instance, units, commandable
    ("EF1_Cmd", "binary-output", 1, "", 1),
    ("EF1_Sts", "binary-input", 1, "", 0),
    ("AHU1_SF_Sts", "binary-input", 2, "", 0),
    ("AHU1_SAT", "analog-input", 1, "degrees-celsius", 0),
    ("AHU1_SAT_SP", "analog-value", 1, "degrees-celsius", 1),
    ("AHU2_SAT", "analog-input", 2, "degrees-celsius", 0),
    ("Boiler_Cmd", "binary-output", 3, "", 1),
    ("Lonely_Temp", "analog-input", 3, "degrees-celsius", 0),
]
IDS = {}
T0 = db.now() - 7200  # two-hour window ending now
for name, otype, inst, units, cmd in POINTS:
    cur = conn.execute(
        "INSERT INTO points(object_type, instance, name, units, commandable, present, first_seen, last_seen) "
        "VALUES (?,?,?,?,?,1,?,?)", (otype, inst, name, units, cmd, T0, T0))
    IDS[name] = cur.lastrowid


def reading(name, ts, value):
    conn.execute("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)", (IDS[name], ts, value))


def current(name, value, ts=None):
    conn.execute("INSERT OR REPLACE INTO current(point_id, value, ts) VALUES (?,?,?)", (IDS[name], value, ts or db.now()))


# History: fan on for the first hour, off for the second. While on, AHU1_SAT tracks the
# setpoint (13 +/- 0.3); once off it drifts to 20. AHU2_SAT sits 2 degrees off setpoint all along.
for i in range(0, 7200, 300):
    t = T0 + i
    on = i < 3600
    reading("AHU1_SF_Sts", t, 1.0 if on else 0.0)
    reading("AHU1_SAT_SP", t, 13.0)
    reading("AHU1_SAT", t, (13.0 + (0.3 if (i // 300) % 2 else -0.3)) if on else 20.0)
    reading("AHU2_SAT", t, 15.0)
    reading("EF1_Cmd", t, 0.0)
    reading("EF1_Sts", t, 0.0)
current("AHU1_SF_Sts", 0.0)
current("AHU1_SAT_SP", 13.0)
current("AHU1_SAT", 20.0)
current("AHU2_SAT", 15.0)
current("EF1_Cmd", 0.0)
current("EF1_Sts", 0.0)

CFG = config.Config(
    config._deep_merge(config.DEFAULTS, {"writes": {"allowlist": {"EF1_Cmd": {}, "AHU1_SAT_SP": {"min": 10, "max": 18}}}}),
    tmp / "config.yaml")

# ---------------------------------------------------------------- validation
print("Plan validation")
GOOD = {
    "title": "AHU-1 / EF-1 functional test",
    "equip": "AHU-1",
    "source": "Supply fan runs in occupied mode. SAT is maintained at setpoint. EF-1 status proves the command.",
    "steps": [
        {"id": "S1", "title": "SAT at setpoint while fan runs", "soo_ref": "SAT is maintained at setpoint",
         "expect": [{"point": "ahu1_sat", "op": "approx", "ref_point": "AHU1_SAT_SP", "tolerance": 0.5,
                     "when": {"point": "AHU1_SF_Sts", "op": "==", "value": "on"}}]},
        {"id": "S2", "title": "EF-1 status follows command", "soo_ref": "EF-1 status proves the command",
         "mode": "active", "settle_s": 0, "setup": [{"point": "EF1_Cmd", "value": "on"}],
         "expect": [{"point": "EF1_Sts", "op": "follows", "ref_point": "EF1_Cmd", "within_s": 20},
                    {"point": "EF1_Sts", "op": "==", "value": "active", "within_s": 20}]},
    ],
}
norm = cx.validate_plan(conn, CFG, GOOD)
check(norm["steps"][0]["expect"][0]["point"] == "AHU1_SAT", "point names are made canonical")
check(norm["steps"][0]["settle_s"] == 10 and norm["steps"][0]["mode"] == "passive", "defaults filled (settle_s 10, passive)")
check(norm["steps"][1]["setup"][0]["value"] == 1.0, "setup value coerced (on -> 1)")
check(norm["steps"][1]["expect"][1]["value"] == 1.0 and norm["steps"][1]["expect"][1]["within_s"] == 20,
      "expectation value normalised (active -> 1), within_s kept")
check(norm["steps"][1]["expect"][0].get("within_s") == 20, "follows keeps within_s")


def plan_with(step):
    return {"title": "t", "steps": [step]}


ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SATT", "op": ">", "value": 10}, {"point": "Nope_Pt", "op": "<", "value": 1}]})),
    "Unknown points", "AHU1_SATT", "Nope_Pt")
check(ok, "unknown points are all listed in one error", msg)
check("AHU1_SAT" in msg, "unknown point error suggests a close match", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"mode": "active", "setup": [{"point": "Boiler_Cmd", "value": "on"}],
     "expect": [{"point": "EF1_Sts", "op": "==", "value": "on"}]})), "allowlist", "Boiler_Cmd")
check(ok, "setup on a point not on the allowlist is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"mode": "active", "setup": [{"point": "AHU1_SAT_SP", "value": 25}],
     "expect": [{"point": "AHU1_SAT", "op": "<", "value": 30}]})), "outside the allowed range")
check(ok, "setup value outside allowlist limits is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"mode": "passive", "setup": [{"point": "EF1_Cmd", "value": "on"}],
     "expect": [{"point": "EF1_Sts", "op": "==", "value": "on"}]})), "passive", "never write")
check(ok, "setup on a passive step is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "EF1_Sts", "op": "follows"}]})), "ref_point")
check(ok, "follows without ref_point is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SAT", "op": "between", "value": 12}]})), "value2")
check(ok, "between without value2 is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SAT", "op": "about", "value": 12}]})), "op")
check(ok, "unknown op is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with(
    {"settle_s": 5000, "expect": [{"point": "AHU1_SAT", "op": ">", "value": 12}]})), "settle_s")
check(ok, "settle_s above 900 is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, {"title": "t", "steps": [
    {"id": "A", "expect": [{"point": "AHU1_SAT", "op": ">", "value": 1}]},
    {"id": "A", "expect": [{"point": "AHU1_SAT", "op": ">", "value": 1}]}]}), "twice")
check(ok, "duplicate step ids are refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, plan_with({"expect": []})), "at least one expectation")
check(ok, "a step without expectations is refused", msg)
ok, msg = raises(lambda: cx.validate_plan(conn, CFG, {"title": "t", "steps": [
    {"expect": [{"point": "AHU1_SAT", "op": ">", "value": 1}]}] * 3}, max_steps=2), "at most 2")
check(ok, "max_steps is enforced", msg)

print("Plan storage")
pid = cx.save_plan(conn, CFG, GOOD)
plan = cx.get_plan(conn, pid)
check(plan["id"] == pid and len(plan["steps"]) == 2 and plan["equip"] == "AHU-1", "plan saved and read back")
upd = dict(GOOD, id=pid, title="AHU-1 / EF-1 functional test rev B")
check(cx.save_plan(conn, CFG, upd) == pid and cx.get_plan(conn, pid)["title"].endswith("rev B"), "save with id updates in place")
check(len(cx.list_plans(conn)) == 1 and cx.list_plans(conn)[0]["not_run"] == 2, "list_plans shows the plan, nothing run yet")
ok, msg = raises(lambda: cx.save_plan(conn, CFG, dict(GOOD, id=999)), "999")
check(ok, "update of a missing plan id is refused", msg)
prev = cx.describe_writes(conn, CFG, plan["steps"][1])
check(prev == [{"point": "EF1_Cmd", "value": "active", "current_value": "inactive", "current_as_of_ts": prev[0].get(
    "current_as_of_ts"), "write_priority": 8}], "describe_writes previews value and current value", str(prev))

# ------------------------------------------------------------------- passive
print("Passive checks")
S1 = plan["steps"][0]
r = cx.evaluate_passive(conn, S1, T0, db.now())
c = r["checks"][0]
check(r["status"] == "pass", "SAT approx SAT_SP while fan on: pass", str(c.get("message")))
check(c["observed"]["condition_false_s"] >= 3000 and c["observed"]["fraction_true"] == 1.0,
      "'when' excludes the fan-off hour", str(c["observed"]))
no_when = cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SAT", "op": "approx", "ref_point": "AHU1_SAT_SP"}]}))["steps"][0]
r = cx.evaluate_passive(conn, no_when, T0, db.now())
check(r["status"] == "fail" and 0.4 < r["checks"][0]["observed"]["fraction_true"] < 0.6,
      "same check without 'when' fails (holds ~50%)", str(r["checks"][0]["observed"]))
ahu2 = cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU2_SAT", "op": "approx", "ref_point": "AHU1_SAT_SP", "tolerance": 1.0,
                 "when": {"point": "AHU1_SF_Sts", "op": "==", "value": "on"}}]}))["steps"][0]
r = cx.evaluate_passive(conn, ahu2, T0, db.now())
check(r["status"] == "fail" and r["checks"][0]["observed"]["fraction_true"] == 0.0,
      "SAT 2 degrees off setpoint fails with 'when' and ref_point", str(r["checks"][0]))
between = cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SAT", "op": "between", "value": 12, "value2": 21}]}))["steps"][0]
check(cx.evaluate_passive(conn, between, T0, db.now())["status"] == "pass", "between passes over the window")
hold = cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SAT", "op": ">", "value": 19, "hold_s": 1800}]}))["steps"][0]
r = cx.evaluate_passive(conn, hold, T0, db.now())
check(r["status"] == "pass", "hold_s: true continuously for the last hour >= 30 min", str(r["checks"][0]["message"]))
hold2 = cx.validate_plan(conn, CFG, plan_with(
    {"expect": [{"point": "AHU1_SAT", "op": ">", "value": 19, "hold_s": 5400}]}))["steps"][0]
check(cx.evaluate_passive(conn, hold2, T0, db.now())["status"] == "fail", "hold_s: 90 min not met -> fail")
lonely = cx.validate_plan(conn, CFG, plan_with({"expect": [{"point": "Lonely_Temp", "op": ">", "value": 1}]}))["steps"][0]
r = cx.evaluate_passive(conn, lonely, T0, db.now())
check(r["status"] == "skipped" and "no data" in r["checks"][0]["message"], "no data -> skipped with reason", str(r))
nt = db.now()
r = cx.evaluate_passive(conn, S1, nt, nt)
check(r["status"] == "skipped" and "condition not met" in r["checks"][0]["message"],
      "now mode: fan off now -> skipped, condition not met", str(r["checks"][0]))
now_step = cx.validate_plan(conn, CFG, plan_with({"expect": [{"point": "AHU1_SAT", "op": ">=", "value": 20}]}))["steps"][0]
check(cx.evaluate_passive(conn, now_step, nt, nt)["status"] == "pass", "now mode uses current values")
pre_gap = cx.evaluate_passive(conn, no_when, T0 - 86400, T0 - 3600)
check(pre_gap["status"] == "skipped", "window before any data -> skipped")

# -------------------------------------------------------------------- active
print("Active tests")


class FakeBMS:
    """Virtual-time plant: EF1_Sts follows EF1_Cmd after `delay` s (never if delay is None)."""

    def __init__(self, delay: float | None = 2.0, fail_override: str | None = None, read_raises_after: int | None = None):
        self.t = 1000.0
        self.delay = delay
        self.values = {"EF1_Cmd": 0.0, "EF1_Sts": 0.0, "AHU1_SAT_SP": 13.0, "AHU1_SAT": 13.2}
        self.cmd_ts: float | None = None
        self.overridden: list[str] = []
        self.calls: list[tuple] = []
        self.fail_override = fail_override
        self.read_raises_after = read_raises_after
        self.reads = 0

    def clock(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.t += s

    async def override(self, point, value, reason):
        self.calls.append(("override", point, value))
        if point == self.fail_override:
            raise RuntimeError(f"Refused: {point} write failed")
        self.values[point] = float(value)
        self.overridden.append(point)
        if point == "EF1_Cmd":
            self.cmd_ts = self.t
        return {"status": "WRITTEN and read back", "point": point}

    async def release(self, point, reason):
        self.calls.append(("release", point))
        self.overridden.remove(point)
        if point == "EF1_Cmd":
            self.values[point] = 0.0
        return {"status": "RELEASED and read back", "point": point}

    async def read(self, point):
        self.reads += 1
        if self.read_raises_after is not None and self.reads > self.read_raises_after:
            raise ConnectionError("JACE stopped answering")
        self.t += 0.1
        if point == "EF1_Sts":
            follows = self.delay is not None and self.cmd_ts is not None and self.t - self.cmd_ts >= self.delay
            return {"value": self.values["EF1_Cmd"] if follows else 0.0}
        return {"value": self.values[point]}


def io(fake):
    return {"override": fake.override, "release": fake.release, "read": fake.read, "sleep": fake.sleep, "clock": fake.clock}


S2 = plan["steps"][1]
fake = FakeBMS(delay=2.0)
res = asyncio.run(cx.run_active_step(S2, **io(fake)))
check(res["status"] == "pass", "status follows command after 2 s: pass", str(res.get("checks")))
t2p = res["checks"][0]["time_to_pass_s"]
check(t2p is not None and 2.0 <= t2p <= 4.5, "time_to_pass_s reports the delay", str(t2p))
check(res["setup"][0]["before"] == 0.0 and res["setup"][0]["applied"], "before-value recorded, override applied")
check(fake.overridden == [] and len(res["releases"]) == 1 and res["releases"][0]["point"] == "EF1_Cmd"
      and res["releases"][0]["ok"] and res["releases"][0]["attempts"] == 1, "override released afterwards", str(res["releases"]))

fake = FakeBMS(delay=None)
res = asyncio.run(cx.run_active_step(S2, **io(fake), kinds=cx.point_kinds(conn, S2)))
check(res["checks"][1]["description"] == "EF1_Sts == on" and "EF1_Sts = off, EF1_Cmd = on" in res["checks"][0]["message"],
      "kinds give on/off wording in active results", str(res["checks"]))
check(res["status"] == "fail" and all(c["status"] == "fail" for c in res["checks"]), "status never follows: fail")
check("not true within 20 s" in res["checks"][0]["message"], "fail message gives the wait and last values",
      res["checks"][0]["message"])
check(fake.overridden == [] and len(res["releases"]) == 1 and res["releases"][0]["ok"], "released after a fail")
check(18 <= res["duration_s"] <= 30, "fail waits within_s, not longer", str(res["duration_s"]))

two = cx.validate_plan(conn, CFG, plan_with(
    {"id": "S9", "mode": "active", "settle_s": 5,
     "setup": [{"point": "AHU1_SAT_SP", "value": 16}, {"point": "EF1_Cmd", "value": "on"}],
     "expect": [{"point": "EF1_Sts", "op": "==", "value": "on", "within_s": 10}]}))["steps"][0]
fake = FakeBMS(fail_override="EF1_Cmd")
res = asyncio.run(cx.run_active_step(two, **io(fake)))
check(res["status"] == "error" and "EF1_Cmd" in res["error"], "second override fails: error", str(res.get("error")))
check(fake.overridden == [] and [r["point"] for r in res["releases"]] == ["EF1_Cmd", "AHU1_SAT_SP"],
      "a failed override is released too (it may have landed), then the earlier one, in reverse order")

fake = FakeBMS(delay=None, read_raises_after=4)
res = asyncio.run(cx.run_active_step(two, **io(fake)))
check(res["status"] == "error", "reads failing mid-step: error", str(res.get("checks")))
rel = [c for c in fake.calls if c[0] == "release"]
check(fake.overridden == [] and rel == [("release", "EF1_Cmd"), ("release", "AHU1_SAT_SP")],
      "all overrides released in reverse order after read errors", str(rel))


class Boom(FakeBMS):
    async def sleep(self, s):
        raise RuntimeError("event loop trouble")


fake = Boom()
res = asyncio.run(cx.run_active_step(two, **io(fake)))
check(res["status"] == "error" and "event loop trouble" in res["error"] and fake.overridden == []
      and len(res["releases"]) == 2, "exception mid-step still releases every override", str(res))


async def cancelled_run():
    fake = FakeBMS(delay=None)
    started = asyncio.Event()

    async def real_sleep(s):
        fake.t += s
        started.set()
        await asyncio.sleep(10)

    kw = io(fake)
    kw["sleep"] = real_sleep
    task = asyncio.create_task(cx.run_active_step(two, **kw))
    await started.wait()
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        return fake, True
    return fake, False


fake, was_cancelled = asyncio.run(cancelled_run())
check(was_cancelled and fake.overridden == [] and len([c for c in fake.calls if c[0] == "release"]) == 2,
      "cancellation still releases every override, then re-raises")


class BadRelease(FakeBMS):
    async def release(self, point, reason):
        raise ConnectionError("no answer")


res = asyncio.run(cx.run_active_step(S2, **io(BadRelease(delay=2.0))))
check(res["status"] == "error" and res.get("unreleased") == ["EF1_Cmd"] and "release it manually" in res["warning"],
      "a failed release turns the result into an error with a warning")

# -------------------------------------------------------------------- report
print("Results and report")
ok_active = asyncio.run(cx.run_active_step(S2, **io(FakeBMS(delay=None))))
cx.record_result(conn, pid, "S2", "active", ok_active)
cx.record_result(conn, pid, "S1", "passive", cx.evaluate_passive(conn, S1, T0, db.now()))
cx.record_result(conn, pid, "S2", "active", asyncio.run(cx.run_active_step(S2, **io(FakeBMS(delay=None)))))
try:
    cx.record_result(conn, pid, "S1", "passive", {"status": "maybe"})
    check(False, "record_result refuses an unknown status")
except ValueError:
    check(True, "record_result refuses an unknown status")
cx.save_plan(conn, CFG, dict(GOOD, id=pid, title="AHU-1 / EF-1 functional test rev B", steps=GOOD["steps"] + [
    {"id": "S3", "title": "Lonely sensor reads", "expect": [{"point": "Lonely_Temp", "op": ">", "value": 0}]}]))
rep = cx.report_markdown(conn, pid, "Test Site")
for want, name in [
    ("# Commissioning report: AHU-1 / EF-1 functional test rev B", "report title"),
    ("**Equipment:** AHU-1", "report equipment"),
    ("| 1 | 1 | 0 | 0 | 1 |", "summary counts pass/fail/error/skipped/not run"),
    ("| S1 | SAT at setpoint while fan runs | SAT is maintained at setpoint | passive | PASS", "step table row"),
    ("## Deficiencies", "deficiencies section"),
    ("expected EF1_Sts follows EF1_Cmd; observed EF1_Sts = off, EF1_Cmd = on", "deficiency shows expected vs observed"),
    ("S3 Lonely sensor reads (passive): not run", "not-tested list"),
    ("priority 8", "note on priority-8 overrides"),
    ("EF1_Sts == on: fail", "evidence uses on/off for binary points"),
    ("No test overrides were left in place", "release note"),
]:
    check(want in rep, name, rep if name == "report title" else want)
lp = cx.list_plans(conn)[0]
check(lp["results"]["pass"] == 1 and lp["results"]["fail"] == 1 and lp["not_run"] == 1, "list_plans counts latest results", str(lp))

print()
conn.close()
if FAILS:
    print(f"{len(FAILS)} FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("ALL PASSED")

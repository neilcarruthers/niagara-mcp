"""Offline checks of pointhistory: the poller's samples and the station's copied history as one series.

    python tests/test_pointhistory.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from niagara_mcp import cx, db, energy, fdd, tagger  # noqa: E402
from niagara_mcp.pointhistory import point_rows  # noqa: E402

FAILS: list[str] = []
T0 = 1_800_000_000.0
H = 3600.0
conn = db.connect(Path(tempfile.mkdtemp(prefix="niagara_ph_")) / "t.db")
db.init(conn, None)


def check(ok, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def point(pid: int, name: str, otype: str, tags=(), units="") -> None:
    conn.execute("INSERT INTO points(id, object_type, instance, name, units, equip_id, tags, tag_status, present) "
                 "VALUES (?,?,?,?,?,'AHU-1',?,'auto',1)", (pid, otype, pid, name, units, db.jd({t: True for t in ("point", *tags)})))


def log(pid: int, interval: float, recs, synced: float, state: str = "ok") -> None:
    conn.execute("INSERT INTO trendlogs(id, instance, name, point_id, present, enabled, log_interval_s, last_sync_ts, sync_state) "
                 "VALUES (?,?,?,?,1,1,?,?,?)", (pid, pid, f"/S/{pid}", pid, interval, synced, state))
    conn.executemany("INSERT INTO station_history(log_id, ts, value) VALUES (?,?,?)", [(pid, T0 + t, v) for t, v in recs])


def polled(pid: int, recs) -> None:
    conn.executemany("INSERT INTO readings(point_id, ts, value) VALUES (?,?,?)", [(pid, T0 + t, v) for t, v in recs])


def at(pid: int, t: float, start=0.0, end=24 * H):
    c = fdd.Context(conn, fdd._settings({}), T0 + start, T0 + end)
    return c.series(pid).at(T0 + t)


print("Interval history")
point(1, "AHU1_SAT", "analog-input", ("discharge", "air", "temp", "sensor"), "degrees-celsius")
log(1, 900, [(i * 900.0, 10 + i / 10) for i in range(80)], T0 + 20 * H)        # 0 h to 19.75 h
polled(1, [(12 * H + i * 300, 50.0) for i in range(24)])                       # 12 h to 13.9 h
check(at(1, 6 * H) == 12.4, "before the poller started, the station's record is used", str(at(1, 6 * H)))
check(at(1, 13 * H) == 50.0, "where both exist, the poller's sample wins")
check(at(1, 18 * H) == 17.2, "a poller outage is filled from the station", str(at(1, 18 * H)))
check(at(1, 23 * H) is None, "nothing is invented after the last record")
rows, n = point_rows(conn, 1, T0 + 12.1 * H, T0 + 13.5 * H)
check(n == 0 and all(v == 50.0 for _, v in rows), "a window the poller covers uses the poller only", str(rows[:3]))

print("Change-of-value history")
point(2, "AHU1_SF_Sts", "binary-input", ("discharge", "fan", "run", "sensor"))
log(2, 0, [(-30 * H, 1.0), (8 * H, 0.0)], T0 + 20 * H)
check(at(2, 1 * H) == 1.0, "a value set long before the window still holds", str(at(2, 1 * H)))
check(at(2, 7.9 * H) == 1.0 and at(2, 8.1 * H) == 0.0, "it holds up to the next change")
check(at(2, 19 * H) == 0.0, "the last value holds while the copy is known to be complete")
check(at(2, 23 * H) is None, "but not past the last copy")
log(3, 0, [(0, 1.0)], T0 + 20 * H, "error")
point(3, "AHU1_X", "binary-input")
check(at(3, 5 * H) is None, "a history that failed to copy is not held forward")

print("Gaps and nulls")
point(4, "AHU1_RAT", "analog-input", (), "degrees-celsius")
log(4, 900, [(0, 20.0), (900, 21.0), (6 * H, 22.0)], T0 + 20 * H)
check(at(4, 3 * H) is None, "missing interval records are a gap, not a held value")
point(5, "AHU1_MAT", "analog-input", (), "degrees-celsius")
log(5, 0, [(0, 20.0), (2 * H, None)], T0 + 20 * H)
check(at(5, 1 * H) == 20.0 and at(5, 3 * H) is None, "an unreadable record ends the value before it")

print("The tools that use it")
point(6, "AHU1_SF_Cmd", "binary-output", ("discharge", "fan", "run", "cmd"))
log(6, 0, [(0, 1.0)], T0 + 20 * H)
r = fdd.run(conn, {}, T0, T0 + 20 * H, equip="ahu1")
check([f["rule"] for f in r["findings"]] == ["command_status_mismatch"], "a fan fault seen only by the station is found, with the equipment named loosely", str(r))
check(any("station's own history" in n for n in r["notes"]), "and the result says station history was used", str(r["notes"]))
ts, vals = cx._series(conn, "AHU1_SF_Sts", T0, T0 + 20 * H)
check(cx._value_at((ts, vals), T0 + 5 * H, 1800) == 1.0, "commissioning checks see it")

point(7, "PM1_kWh", "analog-input", ("elec", "energy", "active", "sensor"), "kilowatt-hours")
log(7, 3600, [(i * H, 100.0 + i * 10) for i in range(21)], T0 + 20 * H)
polled(7, [(20 * H + 60, 300.2), (20 * H + 120, 300.4)])                       # the poller has only just started
from zoneinfo import ZoneInfo  # noqa: E402

e = energy.summary(conn, {}, T0, T0 + 20 * H + 120, tz=ZoneInfo("UTC")) if hasattr(energy, "summary") else None
if e is not None:
    m = next(x for x in e["meters"] if x["name"] == "PM1_kWh")
    check(m["total"] is not None and abs(m["total"] - 200.4) < 1.0 and m["data_coverage_pct"] > 95,
          "energy uses the station's meter history when the poller has just started", str({k: m[k] for k in ("total", "data_coverage_pct", "notes")}))

point(8, "AHU1_Comp_Sts", "binary-input", ("run", "sensor"))
log(8, 0, [(i * 300.0, float(i % 2)) for i in range(4 * 12 + 1)], T0 + 4 * H)  # 6 starts an hour for 4 h, then no data
r = fdd.run(conn, {"max_starts_per_hour": 5}, T0, T0 + 20 * H, equip="AHU-1")
f = [x for x in r["findings"] if x["rule"] == "short_cycling"]
check(f and 4.5 < f[0]["evidence"]["starts_per_hour"] < 6.5, "starts per hour are per hour of data, not of window", str(f))

print("Sequence inference")
from niagara_mcp import seqinfer  # noqa: E402

d = seqinfer.Data(conn, {**seqinfer.DEFAULTS}, T0, T0 + 20 * H, ZoneInfo("UTC"))
occ = seqinfer.occupancy(d, d.ctx.samples({"id": 2}) and [None if v is None else v > 0.5 for v in d.ctx.samples({"id": 2})])
text = seqinfer._days_text(occ)
check("Mon-Thu not seen (no data)" in text and "Sun not seen (no data)" in text,  # T0 is a Friday
      "days outside the data are not reported as off", text)
x = [float(i % 10) for i in range(200)]
check(seqinfer.threshold(x, [i % 20 != 0 for i in range(200)], {**seqinfer.DEFAULTS, "min_on_samples": 5}) is None,
      "no lockout is claimed when outside air does not explain it")

print("Tagger")
p = {"name": "AHU1_Freeze_Alm", "object_type": "binary-input", "units": "", "description": "Freezestat, mixed air below 2 °C", "commandable": 0}
tags = tagger.infer(p, tagger.load_abbrev(None)).tags
check("cmd" not in tags and tags.get("sensor"), "a °C in the description does not make a point a command", str(tags))

print("\nALL PASSED" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)

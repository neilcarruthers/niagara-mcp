"""Offline checks of overrides whose write the station never confirmed: they must still be tracked and released on time.

    python tests/test_timed_release.py
"""

from __future__ import annotations

import asyncio
import sys

import bench_db as bench

from niagara_mcp import db
from niagara_mcp.bacnet_client import BacnetError, Reading
from niagara_mcp.poller import Poller

FAILS: list[str] = []


def check(ok, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail[:900]}]" if detail and not ok else ""), flush=True)
    if not ok:
        FAILS.append(name)


class Fake:
    """One analog value with a priority array. lose: the write lands but its answer is lost; drop: neither happens."""

    def __init__(self, name):
        self.name, self.pa, self.mode = name, [None] * 16, ""

    async def read_name(self, t, i):
        return self.name

    async def read_one(self, t, i):
        if self.mode == "deaf" and any(x is not None for x in self.pa):
            raise BacnetError("timeout", "No response from the JACE")
        return Reading(t, i, next((x for x in self.pa if x is not None), 13.0), None, "")

    async def read_priority_array(self, t, i):
        return list(self.pa)

    async def read_relinquish_default(self, t, i):
        return 13.0

    async def write_priority(self, t, i, value, prio):
        if self.mode == "refuse":
            raise BacnetError("write_refused", "Write access denied")
        if self.mode != "drop":
            self.pa[prio - 1] = value
        if self.mode in ("lose", "drop"):
            raise BacnetError("timeout", "No response from the JACE")


async def main() -> None:
    conn, cfg, _st = bench.build(days=0.3)
    poller = Poller(cfg)
    pid = conn.execute("SELECT id FROM points WHERE name='AHU1_SAT_SP'").fetchone()["id"]
    dev = poller.client = Fake("AHU1_SAT_SP")

    async def override(value, minutes=30):
        db.enqueue_command(conn, "override", pid, value, 8, "test", {"release_after_s": minutes * 60})
        await poller.run_commands()
        return conn.execute("SELECT * FROM active_overrides").fetchall()

    async def expire():
        conn.execute("UPDATE active_overrides SET release_ts=1")
        await poller.run_commands()

    for mode, what in (("lose", "the station's answer to the write is lost"), ("deaf", "the read-back fails")):
        dev.mode = mode
        rows = await override(18.0)
        check(dev.pa[7] == 18.0 and len(rows) == 1 and rows[0]["release_ts"] and "not confirmed" in rows[0]["reason"],
              f"{what}: the override is tracked", str([dict(r) for r in rows]))
        dev.mode = ""
        await expire()
        check(dev.pa[7] is None and not conn.execute("SELECT 1 FROM active_overrides").fetchone(), "and released on time", str(dev.pa))
        dev.pa = [None] * 16
        conn.execute("DELETE FROM active_overrides")

    await override(18.0)
    dev.mode = "drop"
    await override(16.0)
    dev.mode = ""
    await expire()
    check(dev.pa[7] is None, "a replacement that never arrived: the first override is still ours to release", str(dev.pa))

    dev.pa = [None] * 16
    conn.execute("DELETE FROM active_overrides")
    dev.mode = "refuse"
    check(not await override(18.0), "a write the station refuses is not tracked")


asyncio.run(main())
print("\nALL PASSED" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)

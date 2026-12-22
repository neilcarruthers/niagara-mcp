"""Always-on poller: the only process that talks BACnet.

It keeps data/bas.db live (current values, history, hourly rollups), discovers
new points in the JACE export table, copies the station's own histories (exported
as BACnet Trend Logs) into the database, and executes the read/override/release
requests the MCP server leaves in the commands table.

    niagara-mcp-poller            run until stopped (Ctrl+C)
    niagara-mcp-poller --once     one discovery + one poll, then exit (smoke test)
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import logging.handlers
import os
import sys
import time
from typing import Any

from . import db
from . import overrides
from . import schedules as sched
from . import trendlog
from .bacnet_client import OBJ_SHORT, BacnetClient, BacnetError, ObjectMeta
from .config import Config, load_config

log = logging.getLogger("niagara_mcp.poller")

# A command older than this is never executed. It stops an override that was
# confirmed while the poller was down from landing minutes or hours later.
COMMAND_MAX_AGE_S = 30.0
SLOW_COMMANDS = ("pa_sweep", "network_scan", "read_device")  # run beside the queue, taking the BACnet lock per batch


def _meta_hash(m: ObjectMeta) -> str:
    raw = "|".join([m.object_type, m.name, m.description, m.units, str(int(m.commandable))])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


class Poller:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.conn = db.connect(cfg.db_path)
        db.init(self.conn, cfg)
        self.client = BacnetClient(cfg)
        self.io_lock = asyncio.Lock()  # one BACnet exchange at a time: gentle on the JACE
        self._slow_task: asyncio.Task | None = None
        self.online = False
        self.last_stored: dict[int, tuple[float | None, float, str]] = {}
        self._stop = asyncio.Event()
        self._discover_now = asyncio.Event()
        self._sync_now = asyncio.Event()
        self._log_count: dict[int, int] = {}  # records per request that each history accepts
        self._release_retry: dict[int, float] = {}  # the override (its command id) -> when to try its release again
        self.alarms_on = bool(self.cfg["alarms"].get("enabled", True))
        self.flap_window_s = float(self.cfg["alarms"].get("flap_window_s") or 120)
        # (point_id, kind) -> alarms.id of each alarm still open
        self.open_alarms: dict[tuple[int, str], int] = {
            (r["point_id"], r["kind"]): r["id"]
            for r in self.conn.execute("SELECT id, point_id, kind FROM alarms WHERE end_ts IS NULL")
        }
        self._new_alarms: list[tuple[int, str, int]] = []  # (alarms.id, object_type, instance) awaiting event-state

    # -------------------------------------------------------------- status
    def _status(self, **fields: Any) -> None:
        fields["heartbeat_ts"] = db.now()
        cols = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE poller_status SET {cols} WHERE id=1", tuple(fields.values()))

    def _set_online(self, online: bool, error: str | None = None) -> None:
        if online != self.online:
            log.info("JACE is %s", "online" if online else f"OFFLINE ({error})")
        self.online = online
        self._status(device_online=int(online), last_error=None if online else error)

    # ----------------------------------------------------------- discovery
    async def discover(self) -> dict:
        """Sync the points table with the JACE export table."""
        async with self.io_lock:
            instance = await self.client.identify()
            everything = await self.client.object_list_all()
        objects = [(t, i) for t, i in everything if t in OBJ_SHORT]
        # nothing but the Device object (and the Network Port some stacks add): a licence without BACnet export
        only_device = not any(t not in ("device", "network-port") for t, _ in everything)
        was = self.conn.execute("SELECT value FROM meta WHERE key='export_state'").fetchone()
        if only_device != bool(was and db.jl(was["value"]).get("only_device")):  # log on a change, not every pass
            (log.warning if only_device else log.info)(
                "%s", db.NO_EXPORT_MESSAGE if only_device else "The station exports objects again.")
        self.conn.execute("INSERT INTO meta(key, value) VALUES ('export_state', ?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (db.jd({"only_device": only_device, "objects": len(everything)}),))
        log_instances = [i for t, i in everything if t == "trend-log"]
        schedule_instances = [i for t, i in everything if t == "schedule"]
        calendar_instances = [i for t, i in everything if t == "calendar"]
        metas: list[ObjectMeta] = []
        for chunk in db.chunks(objects, int(self.cfg["poller"]["rpm_batch"])):
            async with self.io_lock:
                metas.extend(await self.client.read_meta(chunk))
        ts = db.now()
        added = changed = 0
        seen: set[tuple[str, int]] = set()
        with db.transaction(self.conn):
            for m in metas:
                seen.add((m.object_type, m.instance))
                h = _meta_hash(m)
                row = self.conn.execute(
                    "SELECT id, meta_hash, tag_status FROM points WHERE object_type=? AND instance=?",
                    (m.object_type, m.instance),
                ).fetchone()
                if row is None:
                    self.conn.execute(
                        "INSERT INTO points(object_type, instance, name, description, units, commandable, "
                        "extra, present, first_seen, last_seen, meta_hash) VALUES (?,?,?,?,?,?,?,1,?,?,?)",
                        (m.object_type, m.instance, m.name, m.description, m.units,
                         int(m.commandable), db.jd(m.extra), ts, ts, h),
                    )
                    added += 1
                elif row["meta_hash"] != h:
                    # name/description/units changed in the export table: tags need another look
                    if row["tag_status"] == "approved":
                        self.conn.execute(
                            "UPDATE points SET tag_status='review', review_reason=? WHERE id=?",
                            ("BACnet name, description or units changed since these tags were approved", row["id"]),
                        )
                    elif row["tag_status"] != "excluded":
                        self.conn.execute("UPDATE points SET tag_status='untagged' WHERE id=?", (row["id"],))
                    self.conn.execute(
                        "UPDATE points SET name=?, description=?, units=?, commandable=?, extra=?, "
                        "present=1, last_seen=?, meta_hash=? WHERE id=?",
                        (m.name, m.description, m.units, int(m.commandable), db.jd(m.extra), ts, h, row["id"]),
                    )
                    changed += 1
                else:
                    self.conn.execute("UPDATE points SET present=1, last_seen=? WHERE id=?", (ts, row["id"]))
            gone = 0
            for row in self.conn.execute("SELECT id, object_type, instance FROM points WHERE present=1").fetchall():
                if (row["object_type"], row["instance"]) not in seen:
                    self.conn.execute("UPDATE points SET present=0 WHERE id=?", (row["id"],))
                    gone += 1
        # a point that left the export table cannot clear its alarm: close it at removal
        removed = self.conn.execute(
            "SELECT a.id, a.point_id, a.kind FROM alarms a JOIN points p ON p.id=a.point_id "
            "WHERE a.end_ts IS NULL AND p.present=0").fetchall()
        for r in removed:
            self.conn.execute("UPDATE alarms SET end_ts=? WHERE id=?", (ts, r["id"]))
            self.open_alarms.pop((r["point_id"], r["kind"]), None)
        identity_known = True
        try:  # best effort: a controller that ignores these reads must still be polled
            async with self.io_lock:
                info = await self.client.read_device_info()
            info["read_ts"] = ts
            prev = self.conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
            old = db.jl(prev["value"]) if prev else {}
            for field in ("vendor", "vendor_id", "model", "firmware", "software", "database_revision", "name"):
                if old and field in old and field in info and str(old.get(field)) != str(info.get(field)):
                    self.conn.execute("INSERT INTO device_changes(ts, field, old, new) VALUES (?,?,?,?)",
                                      (ts, field, None if old.get(field) is None else str(old.get(field)),
                                       str(info.get(field))))
                    log.info("Station %s changed: %s -> %s", field, old.get(field), info.get(field))
            self.conn.execute("INSERT INTO meta(key, value) VALUES ('device_info', ?) "
                              "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (db.jd(info),))
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not read the device information: %s", getattr(exc, "message", exc))
            identity_known = self.conn.execute("SELECT 1 FROM meta WHERE key='device_info'").fetchone() is not None
        self._status(last_discovery_ts=ts, device_instance=instance)
        self._set_online(True)
        summary = {"objects": len(metas), "added": added, "changed": changed, "removed": gone}
        if only_device:
            summary["warning"] = db.NO_EXPORT_MESSAGE
        if added or changed or gone:
            log.info("Discovery: %s", summary)
        if self.cfg["schedules"].get("enabled", True):
            try:
                summary["schedules"] = await self._discover_schedules(schedule_instances)
                await self._discover_calendars(calendar_instances)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise
                log.warning("Could not read the schedules: %s", exc.message)
                summary["schedules"] = {"error": exc.message}
        if self.cfg["histories"].get("enabled") and not identity_known \
                and self.cfg["histories"].get("skip_trend_logs", "auto") == "auto":
            # which controller this is has never been read: do not enumerate trend logs blind (see skip_trend_logs)
            summary["histories"] = {"skipped": "the controller's identity could not be read; trend logs are "
                                               "left until it can (or set histories.skip_trend_logs: false)"}
        elif self.cfg["histories"].get("enabled") and self._vendor_quirk("skip_trend_logs"):
            summary["histories"] = {"skipped": "the vendor bolt-on says reading this controller's trend logs can "
                                               "overload it (vendors: skip_trend_logs)"}
        elif self.cfg["histories"].get("enabled"):
            try:
                summary["histories"] = await self._discover_histories(log_instances, instance)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise
                log.warning("Could not read the exported histories: %s", exc.message)
                summary["histories"] = {"error": exc.message}
        try:
            # in a worker thread with its own connection: deriving Brick classes takes a
            # few seconds and must not hold up override or release commands
            tagged = await asyncio.to_thread(self._run_tagger)
            if tagged.get("processed"):
                log.info("Tagger: %s", {k: v for k, v in tagged.items() if k != "brick"})
            summary["tagger"] = {k: v for k, v in tagged.items() if k != "brick"}
        except Exception:  # tagging must never take the poller down
            log.exception("Tagger failed")
        return summary

    # ------------------------------------------------------------ schedules
    def _store_schedule(self, data: dict, ts: float) -> int:
        row = self.conn.execute("SELECT id FROM schedules WHERE instance=?", (data["instance"],)).fetchone()
        exc_list = data.get("exception_list")
        values = (data["name"], data.get("description") or "", db.jd(data.get("present_value")),
                  db.jd(data.get("schedule_default")), db.jd(data["weekly"]), data.get("exceptions"),
                  db.jd(data.get("refs") or []), ts, None if exc_list is None else db.jd(exc_list))
        if row is None:
            cur = self.conn.execute(
                "INSERT INTO schedules(name, description, present_value, schedule_default, weekly, exceptions, "
                "refs, read_ts, exception_list, instance, present, error) VALUES (?,?,?,?,?,?,?,?,?,?,1,NULL)",
                (*values, data["instance"]))
            return int(cur.lastrowid)
        self.conn.execute(
            "UPDATE schedules SET name=?, description=?, present_value=?, schedule_default=?, weekly=?, "
            "exceptions=?, refs=?, read_ts=?, exception_list=?, present=1, error=NULL WHERE id=?", (*values, row["id"]))
        return int(row["id"])

    async def _discover_schedules(self, instances: list[int]) -> dict:
        """Read every Schedule object in the export table into the schedules table."""
        found = errors = 0
        for inst in instances:
            try:
                async with self.io_lock:
                    data = await self.client.read_schedule(inst)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise
                errors += 1
                self.conn.execute(
                    "INSERT INTO schedules(instance, name, present, error, read_ts) VALUES (?,?,1,?,?) "
                    "ON CONFLICT(instance) DO UPDATE SET error=excluded.error, read_ts=excluded.read_ts, present=1",
                    (inst, f"schedule:{inst}", exc.message, db.now()))
                continue
            with db.transaction(self.conn):
                self._store_schedule(data, db.now())
            found += 1
        if instances:
            placeholders = ",".join("?" * len(instances))
            self.conn.execute(f"UPDATE schedules SET present=0 WHERE instance NOT IN ({placeholders})", tuple(instances))
        else:
            self.conn.execute("UPDATE schedules SET present=0")
        return {"schedules": found, "errors": errors}

    async def _discover_calendars(self, instances: list[int]) -> None:
        """Calendar objects: the dates that schedule exceptions refer to."""
        found = {}
        for inst in instances:
            try:
                async with self.io_lock:
                    found[str(inst)] = {**await self.client.read_calendar(inst), "read_ts": db.now()}
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise
                found[str(inst)] = {"instance": inst, "name": f"calendar:{inst}", "error": exc.message}
        self.conn.execute("INSERT INTO meta(key, value) VALUES ('calendars', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (db.jd(found),))

    async def _schedule_command(self, cmd) -> dict:
        payload = db.jl(cmd["payload"])
        row = self.conn.execute("SELECT * FROM schedules WHERE id=?", (payload.get("schedule_id"),)).fetchone()
        if row is None:
            raise BacnetError("unknown_object", "That schedule is not in the database; run refresh_points.")
        inst = int(row["instance"])
        if cmd["kind"] == "read_schedule":
            async with self.io_lock:
                data = await self.client.read_schedule(inst)
            with db.transaction(self.conn):
                self._store_schedule(data, db.now())
            return data

        # ---- writes: every rule is re-checked here, whatever the server decided
        if not self.cfg["writes"].get("enabled", True):
            raise BacnetError("refused", "Writes are turned off in config.yaml (writes.enabled).")
        if row["name"] not in self.cfg.schedule_allowlist:
            raise BacnetError("refused", f"{row['name']} is not in writes.schedules in config.yaml.")
        if cmd["kind"] == "exception_write":
            return await self._exception_write(cmd, row, payload)
        day = int(payload["day"])
        base = payload["base_weekly"]
        if not (0 <= day <= 6) or len(base) != 7:
            raise BacnetError("refused", "Malformed schedule change.")
        entry = self.cfg.schedule_allowlist.get(row["name"]) or {}
        # Rebuild the day from the request with the same rules the server used, against the
        # schedule's own value type, so a row written straight into the database is refused too.
        try:
            periods = sched.build_day(
                [{"time": p.get("time"), "value": None if p.get("type") == "null" else p.get("value")}
                 for p in payload["periods"]],
                sched.value_type(base, db.jl(row["schedule_default"], None)), entry,
                int(self.cfg["writes"].get("max_periods_per_day", 6)))
        except (sched.ScheduleError, AttributeError, TypeError) as exc:
            raise BacnetError("refused", f"Schedule change refused: {exc}") from None
        if not sched.same_day(periods, payload["periods"]):
            raise BacnetError("refused", "Schedule change refused: the entries do not match the schedule's own types.")
        async with self.io_lock:
            live_name = await self.client.read_name("schedule", inst)
            if live_name != row["name"]:
                raise BacnetError("refused", f"schedule:{inst} is now named {live_name!r}, not {row['name']!r}. "
                                  "Run refresh_points and propose the change again.")
            live = await self.client.read_weekly(inst)
            if not sched.same_week(live, base):
                raise BacnetError("refused", f"{row['name']} was changed on the station after the preview was made. "
                                  "Nothing was written; propose the change again from the current schedule.")
            new_week = [list(d) for d in live]
            new_week[day] = periods
            db.audit(self.conn, "schedule_sending", actor="poller", obj=row["name"],
                     old_value=sched.describe_day(live[day]), new_value=sched.describe_day(periods),
                     reason=cmd["reason"], result="sending",
                     detail={"command_id": cmd["id"], "day": sched.DAYS[day]}, log_path=self.cfg.audit_log_path)
            try:
                # only this day is re-encoded; the other six go back exactly as the station sent them
                await self.client.write_weekly_day(inst, day, periods)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise BacnetError("unconfirmed", f"The station did not acknowledge the write to {row['name']}, so "
                                      "it may or may not have taken effect. Check it with get_schedule before "
                                      "trying again.") from None
                raise
            try:
                after = await self.client.read_schedule(inst)
            except BacnetError as exc:
                raise BacnetError("unconfirmed", f"{row['name']} was written, but reading it back failed ({exc.message}). "
                                  "Check it with get_schedule before trying again.") from None
        ok = sched.same_week(after["weekly"], new_week)
        with db.transaction(self.conn):
            self._store_schedule(after, db.now())
            db.audit(self.conn, "schedule_change", actor="poller", obj=row["name"],
                     old_value=sched.describe_day(live[day]), new_value=sched.describe_day(after["weekly"][day]),
                     reason=cmd["reason"], result="ok" if ok else "readback_mismatch",
                     detail={"command_id": cmd["id"], "day": sched.DAYS[day], "requested": periods},
                     log_path=self.cfg.audit_log_path)
        if not ok:
            raise BacnetError("readback_mismatch", f"The station accepted the write, but {row['name']} reads back "
                              f"{sched.describe_day(after['weekly'][day])} for {sched.DAYS[day].capitalize()}. "
                              "Treat this as failed and check the schedule in Workbench.")
        return {"written": True, "schedule": row["name"], "day": sched.DAYS[day],
                "before": live[day], "after": after["weekly"][day], "present_value": after.get("present_value")}

    async def _exception_write(self, cmd, row, payload: dict) -> dict:
        """Add a date / date-range exception, or remove one, after re-checking everything."""
        inst = int(row["instance"])
        action, base = payload.get("action"), payload.get("base_exceptions")
        if action not in ("add", "remove") or not isinstance(base, list):
            raise BacnetError("refused", "Malformed exception change.")
        entry = payload.get("entry") or {}
        index = payload.get("index")
        if action == "add":
            if len(base) >= sched.MAX_EXCEPTIONS:
                raise BacnetError("refused", f"{row['name']} already has {len(base)} exceptions.")
            allow = self.cfg.schedule_allowlist.get(row["name"]) or {}
            try:  # rebuilt with the same rules the server used, so a row written straight into the database is refused
                rebuilt = sched.build_exception(
                    entry.get("date") if entry.get("kind") == "date" else entry.get("start"),
                    entry.get("end") if entry.get("kind") == "date_range" else None,
                    [{"time": p.get("time"), "value": None if p.get("type") == "null" else p.get("value")}
                     for p in entry.get("periods") or []],
                    entry.get("priority"),
                    sched.value_type(db.jl(row["weekly"], []), db.jl(row["schedule_default"], None)), allow,
                    int(self.cfg["writes"].get("max_periods_per_day", 6)))
            except (sched.ScheduleError, AttributeError, TypeError, ValueError) as exc:
                raise BacnetError("refused", f"Exception refused: {exc}") from None
            if not sched.same_exception(rebuilt, entry):
                raise BacnetError("refused", "Exception refused: the entry does not match the schedule's own types.")
            expected = base + [rebuilt]
        else:
            rebuilt = None
            if not isinstance(index, int) or not 0 <= index < len(base):
                raise BacnetError("refused", f"There is no exception number {index}.")
            if not sched.same_exception(base[index], entry):
                raise BacnetError("refused", "Malformed exception change.")
            expected = base[:index] + base[index + 1:]
        async with self.io_lock:
            live_name = await self.client.read_name("schedule", inst)
            if live_name != row["name"]:
                raise BacnetError("refused", f"schedule:{inst} is now named {live_name!r}, not {row['name']!r}. "
                                  "Run refresh_points and propose the change again.")
            live = await self.client.read_exceptions(inst)
            if not sched.same_exceptions(live, base):
                raise BacnetError("refused", f"{row['name']}'s exceptions were changed on the station after the "
                                  "preview. Nothing was written; propose the change again.")
            what = sched.describe_exception(entry)
            db.audit(self.conn, "exception_sending", actor="poller", obj=row["name"],
                     old_value=what if action == "remove" else None, new_value=what if action == "add" else None,
                     reason=cmd["reason"], result="sending", detail={"command_id": cmd["id"], "action": action},
                     log_path=self.cfg.audit_log_path)
            try:
                await self.client.edit_exceptions(inst, action, index, rebuilt if action == "add" else None, base)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    raise BacnetError("unconfirmed", f"The station did not acknowledge the change to {row['name']}, so "
                                      "it may or may not have taken effect. Check get_schedule before trying again.") from None
                raise
            try:
                after = await self.client.read_schedule(inst)
            except BacnetError as exc:
                raise BacnetError("unconfirmed", f"{row['name']} was written, but reading it back failed ({exc.message}). "
                                  "Check it with get_schedule before trying again.") from None
        after_list = after.get("exception_list")
        if after_list is None:
            raise BacnetError("unconfirmed", f"{row['name']} was written, but its exceptions could not be read back. "
                              "Check it with get_schedule before trying again.")
        ok = sched.same_exceptions(after_list, expected)
        with db.transaction(self.conn):
            self._store_schedule(after, db.now())
            db.audit(self.conn, "exception_change", actor="poller", obj=row["name"],
                     old_value=what if action == "remove" else None, new_value=what if action == "add" else None,
                     reason=cmd["reason"], result="ok" if ok else "readback_mismatch",
                     detail={"command_id": cmd["id"], "action": action}, log_path=self.cfg.audit_log_path)
        if not ok:
            raise BacnetError("readback_mismatch", f"The station accepted the change, but {row['name']}'s exceptions "
                              "do not read back as expected. Treat this as failed and check them in Workbench.")
        return {"written": True, "schedule": row["name"], "action": action, "exception": entry,
                "exceptions_now": after.get("exception_list"), "present_value": after.get("present_value")}

    async def _discover_histories(self, instances: list[int], device_instance: int) -> dict:
        """Sync the trendlogs table with the Trend Log objects the JACE exports."""
        metas = []
        for chunk in db.chunks(instances, 6):
            async with self.io_lock:
                metas.extend(await self.client.read_trendlog_meta(chunk))
        ts = db.now()
        added = renamed = 0
        seen: set[int] = set()
        with db.transaction(self.conn):
            for m in metas:
                seen.add(m.instance)
                fields = (m.name, m.description, db.jd(m.ref), None if m.enabled is None else int(m.enabled),
                          m.record_count, m.total_record_count, m.buffer_size, m.log_interval_s, ts)
                row = self.conn.execute("SELECT id, name FROM trendlogs WHERE instance=?", (m.instance,)).fetchone()
                if row is None:
                    self.conn.execute(
                        "INSERT INTO trendlogs(name, description, ref, enabled, record_count, total_record_count, "
                        "buffer_size, log_interval_s, last_seen, instance, first_seen, present) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,1)", fields + (m.instance, ts))
                    added += 1
                    continue
                if row["name"] != m.name:
                    # A different history may now sit at this instance number. The stored
                    # records are a copy of the station's, so drop them and read again.
                    self.conn.execute("DELETE FROM station_history WHERE log_id=?", (row["id"],))
                    self.conn.execute(
                        "UPDATE trendlogs SET last_local=NULL, last_ts=NULL, sync_state=NULL, last_error=NULL "
                        "WHERE id=?", (row["id"],))
                    renamed += 1
                self.conn.execute(
                    "UPDATE trendlogs SET name=?, description=?, ref=?, enabled=?, record_count=?, "
                    "total_record_count=?, buffer_size=?, log_interval_s=?, last_seen=?, present=1 WHERE id=?",
                    fields + (row["id"],))
            gone = 0
            for row in self.conn.execute("SELECT id, instance FROM trendlogs WHERE present=1").fetchall():
                if row["instance"] not in seen:
                    self.conn.execute("UPDATE trendlogs SET present=0 WHERE id=?", (row["id"],))
                    gone += 1
            links = trendlog.link_all(self.conn, device_instance)
        out = {"found": len(metas), "added": added, "renamed": renamed, "removed": gone, **links}
        if added or renamed or gone:
            log.info("Station histories: %s", out)
            self._sync_now.set()
        # History timestamps come from the station clock: note how far it is from this laptop's.
        try:
            async with self.io_lock:
                stamp = await self.client.read_device_clock()
            station_ts = trendlog.to_epoch(stamp, trendlog.site_tz(self.cfg)) if stamp else None
            if station_ts is not None:
                self.conn.execute(
                    "INSERT INTO meta(key, value) VALUES ('station_clock_skew_s', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(round(station_ts - db.now(), 1) + 0.0),))
        except BacnetError as exc:
            if exc.kind == "timeout":
                raise
        return out

    def _run_tagger(self) -> dict:
        from . import tagger

        conn = db.connect(self.cfg.db_path)
        try:
            return tagger.run(conn, self.cfg)
        finally:
            conn.close()

    # ---------------------------------------------------------------- poll
    def _load_last_stored(self) -> None:
        rows = self.conn.execute(
            "SELECT r.point_id, r.value, r.ts, r.status_flags FROM readings r "
            "JOIN (SELECT point_id, MAX(ts) AS ts FROM readings GROUP BY point_id) m "
            "ON m.point_id = r.point_id AND m.ts = r.ts"
        ).fetchall()
        self.last_stored = {r["point_id"]: (r["value"], r["ts"], r["status_flags"] or "") for r in rows}

    def _deadband(self, point) -> float:
        if point["deadband"] is not None:
            return float(point["deadband"])
        if not point["object_type"].startswith("analog"):
            return 0.0
        table = self.cfg["poller"]["deadband"]
        units = point["units"] or ""
        if units in table:
            return float(table[units])
        if units in ("", "no-units"):
            # the station sent no unit: go by what the point is tagged as measuring
            tags = db.jl(point["tags"])
            for marker, unit in (("freq", "hertz"), ("pf", "power-factor"), ("energy", "kilowatt-hours"),
                                 ("power", "kilowatts"), ("current", "amperes"), ("volt", "volts")):
                if tags.get(marker) is True and unit in table:
                    return float(table[unit])
        return float(table.get("default", 0.5))

    def _track_alarms(self, point, reading, ts: float) -> None:
        """Open or close alarm rows from the in-alarm and fault status flags."""
        flags = set((reading.status_flags or "").split(","))
        pid = point["id"]
        for kind in ("in-alarm", "fault"):
            key = (pid, kind)
            if kind in flags and key not in self.open_alarms:
                last = self.conn.execute(
                    "SELECT id, end_ts FROM alarms WHERE point_id=? AND kind=? ORDER BY start_ts DESC LIMIT 1",
                    (pid, kind)).fetchone()
                if (last is not None and last["end_ts"] is not None and ts - last["end_ts"] <= self.flap_window_s
                        and self._flap_chain_ok(last["id"], ts)):
                    # back within the flap window: one alarm that flickered, not a new one
                    self.conn.execute("UPDATE alarms SET end_ts=NULL, end_value=NULL, flaps=flaps+1 WHERE id=?",
                                      (last["id"],))
                    self.open_alarms[key] = int(last["id"])
                    continue
                cur = self.conn.execute(
                    "INSERT INTO alarms(point_id, kind, start_ts, start_value) VALUES (?,?,?,?)",
                    (pid, kind, ts, reading.value))
                self.open_alarms[key] = int(cur.lastrowid)
                self._new_alarms.append((int(cur.lastrowid), point["object_type"], point["instance"]))
                log.info("Alarm: %s %s (value %s)", point["name"], kind, reading.value)
            elif kind not in flags and key in self.open_alarms:
                aid = self.open_alarms.pop(key)
                self.conn.execute("UPDATE alarms SET end_ts=?, end_value=? WHERE id=?", (ts, reading.value, aid))
                log.debug("Alarm cleared: %s %s", point["name"], kind)

    # a flapping alarm stays one row for at most this many flaps or this long, so a point that chatters
    # all week still shows up as new alarms in reports
    MAX_FLAPS = 20
    MAX_FLAP_SPAN_S = 3600.0

    def _flap_chain_ok(self, alarm_id: int, ts: float) -> bool:
        r = self.conn.execute("SELECT start_ts, flaps FROM alarms WHERE id=?", (alarm_id,)).fetchone()
        return r is not None and r["flaps"] < self.MAX_FLAPS and ts - r["start_ts"] <= self.MAX_FLAP_SPAN_S

    def _reload_alarm_cache(self) -> None:
        self.open_alarms = {
            (r["point_id"], r["kind"]): r["id"]
            for r in self.conn.execute("SELECT id, point_id, kind FROM alarms WHERE end_ts IS NULL")
        }
        live = set(self.open_alarms.values())
        self._new_alarms = [a for a in self._new_alarms if a[0] in live]

    async def _read_new_alarm_states(self) -> None:
        """Note each new alarm's event-state (high-limit, offnormal ...), best effort."""
        pending, self._new_alarms = self._new_alarms[:20], self._new_alarms[20:]
        for alarm_id, t, i in pending:
            try:
                async with self.io_lock:
                    state = await self.client.read_event_state(t, i)
            except BacnetError:
                return
            if state:
                self.conn.execute("UPDATE alarms SET event_state=? WHERE id=?", (state, alarm_id))

    def _record(self, point, reading, ts: float) -> None:
        pid = point["id"]
        if self.alarms_on and not reading.error:
            self._track_alarms(point, reading, ts)
        self.conn.execute(
            "INSERT INTO current(point_id, value, value_text, status_flags, ts, error) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(point_id) DO UPDATE SET value=excluded.value, value_text=excluded.value_text, "
            "status_flags=excluded.status_flags, ts=excluded.ts, error=excluded.error",
            (pid, reading.value, reading.value_text, reading.status_flags, ts, reading.error),
        )
        if reading.error or reading.value is None:
            return
        last = self.last_stored.get(pid)
        store = last is None
        if not store:
            last_value, last_ts, last_flags = last
            store = (
                last_value is None
                or abs(reading.value - last_value) > self._deadband(point)
                or (point["object_type"].startswith(("binary", "multi")) and reading.value != last_value)
                or reading.status_flags != last_flags
                or (ts - last_ts) >= float(self.cfg["poller"]["heartbeat_s"])
            )
        if store:
            self.conn.execute(
                "INSERT INTO readings(point_id, ts, value, status_flags) VALUES (?,?,?,?)",
                (pid, ts, reading.value, reading.status_flags),
            )
            self.last_stored[pid] = (reading.value, ts, reading.status_flags)

    async def poll_once(self) -> int:
        points = self.conn.execute("SELECT * FROM points WHERE present=1 ORDER BY id").fetchall()
        if not points:
            return 0
        started = time.monotonic()
        by_key = {(p["object_type"], p["instance"]): p for p in points}
        count = 0
        for chunk in db.chunks(list(by_key), int(self.cfg["poller"]["rpm_batch"])):
            async with self.io_lock:
                readings = await self.client.read_present_values(chunk)
            ts = db.now()
            try:
                with db.transaction(self.conn):
                    for r in readings:
                        self._record(by_key[(r.object_type, r.instance)], r, ts)
                        count += 1
            except Exception:
                self._reload_alarm_cache()  # the rollback undid alarm rows the cache already holds
                raise
        if self._new_alarms:
            await self._read_new_alarm_states()
        elapsed_ms = (time.monotonic() - started) * 1000.0
        self._status(last_poll_ts=db.now(), last_poll_ms=round(elapsed_ms, 1), points_polled=count)
        self._set_online(True)
        return count

    # ------------------------------------------------------ station history
    async def _sync_history(self, hist, tz, limit: int) -> tuple[int, int, str]:
        """Copy the records of one trend log that are newer than what is stored.

        Returns (requests used, records stored, state). state is 'ok' when the copy
        has reached the newest record, 'catching_up' when the request limit stopped
        it first, 'error' when the station would not hand the records over.
        """
        h = self.cfg["histories"]
        count = self._log_count.get(hist["id"], max(1, int(h["records_per_request"])))
        last_ts = hist["last_ts"]
        ref = trendlog.parse_stamp(hist["last_local"])
        if ref is None and float(h.get("backfill_days") or 0) > 0:
            ref = trendlog.from_epoch(db.now() - float(h["backfill_days"]) * 86400.0, tz)
        requests = stored = stuck = 0
        state, error = "catching_up", None
        try:
            while requests < limit:
                requests += 1
                async with self.io_lock:
                    # asks for fewer records if the station refuses the size, and remembers what worked
                    page, count = await self.client.read_log_adaptive(hist["instance"], ref, count)
                self._log_count[hist["id"]] = count
                rows, newest = trendlog.convert_page(page.records, tz, last_ts)
                if rows:
                    ref = max(rows, key=lambda r: r[0])[4]
                    with db.transaction(self.conn):
                        for ts, value, flags, kind, _stamp in rows:
                            verb = "REPLACE" if kind == "value" else "IGNORE"
                            self.conn.execute(
                                f"INSERT OR {verb} INTO station_history(log_id, ts, value, flags) VALUES (?,?,?,?)",
                                (hist["id"], ts, value, flags or None))
                        self.conn.execute("UPDATE trendlogs SET last_local=?, last_ts=? WHERE id=?",
                                          (trendlog.stamp_text(ref), newest, hist["id"]))
                    last_ts = newest
                    stored += len(rows)
                    stuck = 0
                    if page.last_item or (page.count < count and not page.more_items):
                        state = "ok"
                        break
                    continue
                # nothing new on this page
                if not (page.more_items or (page.count >= count and not page.last_item)):
                    state = "ok"
                    break
                # A full page with nothing to store. Either it held only records that are
                # not kept (time changes), or the station is replaying the hour that repeats
                # when clocks go back. Step forward so the copy cannot loop.
                stuck += 1
                tail = page.last_stamp
                if tail is not None and (ref is None or tail > ref):
                    ref = tail
                elif ref is not None and stuck <= 3:
                    ref = trendlog.add_hours_floor(ref)
                    log.warning("History %s: stepped past %s to get beyond repeated records", hist["name"],
                                trendlog.stamp_text(ref))
                else:
                    state, error = "error", "The station keeps returning records that are already stored."
                    break
                self.conn.execute("UPDATE trendlogs SET last_local=? WHERE id=?", (trendlog.stamp_text(ref), hist["id"]))
        except BacnetError as exc:
            state, error = "error", exc.message
            if exc.kind == "timeout":
                self.conn.execute("UPDATE trendlogs SET last_sync_ts=?, sync_state=?, last_error=? WHERE id=?",
                                  (db.now(), state, error, hist["id"]))
                raise
        self.conn.execute("UPDATE trendlogs SET last_sync_ts=?, sync_state=?, last_error=? WHERE id=?",
                          (db.now(), state, error, hist["id"]))
        return requests, stored, state

    def _vendor_quirk(self, key: str):
        """A quirk from the station's active vendor bolt-ons (product line first), or None."""
        try:
            from . import vendors

            row = self.conn.execute("SELECT value FROM meta WHERE key='device_info'").fetchone()
            info = db.jl(row["value"]) if row else {}
            if key == "skip_trend_logs":
                forced = (self.cfg["histories"] or {}).get("skip_trend_logs")
                if isinstance(forced, bool):  # histories.skip_trend_logs: true / false in config.yaml overrides
                    return forced
            for prof, line, _ in vendors.active(self.cfg, info):
                q = prof.line_quirks(line)
                if key in q:
                    return q[key]
        except Exception:  # noqa: BLE001 - a bolt-on problem must never stop polling
            log.debug("vendor quirk lookup failed", exc_info=True)
        return None

    async def sync_histories(self, max_requests: int | None = None) -> dict:
        """One pass over every exported history, oldest-synced first."""
        if self._vendor_quirk("skip_trend_logs"):
            if not getattr(self, "_skip_logged", False):
                self._skip_logged = True
                log.info("Trend logs are not read on this controller (histories.skip_trend_logs / vendor bolt-on).")
            return {"histories": 0, "requests": 0, "new_records": 0, "catching_up": False, "errors": 0, "skipped": True}
        budget = int(max_requests or self.cfg["histories"]["max_requests_per_pass"])
        tz = trendlog.site_tz(self.cfg)
        logs = self.conn.execute(
            "SELECT * FROM trendlogs WHERE present=1 ORDER BY COALESCE(last_sync_ts, 0), id").fetchall()
        out = {"histories": len(logs), "requests": 0, "new_records": 0, "catching_up": 0, "errors": 0}
        if not logs:
            return out
        each = max(5, budget // len(logs))
        for hist in logs:
            left = budget - out["requests"]
            if left <= 0:
                out["catching_up"] += 1  # not reached this pass
                continue
            used, stored, state = await self._sync_history(hist, tz, min(each, left))
            out["requests"] += used
            out["new_records"] += stored
            out["catching_up"] += state == "catching_up"
            out["errors"] += state == "error"
        return out

    # ------------------------------------------------------------ commands
    async def _snapshot(self, point) -> dict:
        """Present value, status flags and priority array, read live."""
        t, i = point["object_type"], point["instance"]
        reading = await self.client.read_one(t, i)
        if reading.error:
            raise BacnetError("device_error", f"Could not read {point['name']}: {reading.error}")
        snap: dict[str, Any] = {
            "value": reading.value,
            "value_text": reading.value_text,
            "status_flags": reading.status_flags,
            "priority_array": None,
            "active_priority": None,
            "relinquish_default": None,
        }
        if point["commandable"]:
            pa = await self.client.read_priority_array(t, i)
            snap["priority_array"] = pa
            snap["active_priority"] = overrides.active_priority(pa)
            snap["relinquish_default"] = await self.client.read_relinquish_default(t, i)
        ts = db.now()
        with db.transaction(self.conn):
            self._record(point, reading, ts)
        snap["ts"] = ts
        return snap

    async def _pa_sweep(self) -> dict:
        """Read priority array, relinquish default and out-of-service for every commandable point."""
        rows = self.conn.execute(
            "SELECT id, object_type, instance FROM points WHERE present=1 AND commandable=1").fetchall()
        objs = [(r["object_type"], int(r["instance"])) for r in rows]
        states: dict = {}
        for start in range(0, len(objs), 30):  # release the lock between batches so polling and writes go on
            async with self.io_lock:
                states.update(await self.client.read_command_states(objs[start:start + 30]))
        ts = db.now()
        with db.transaction(self.conn):
            for r in rows:
                st = states.get((r["object_type"], int(r["instance"])))
                if st is None:
                    continue
                self.conn.execute(
                    "INSERT INTO command_state(point_id, priority_array, relinquish_default, out_of_service, ts) "
                    "VALUES (?,?,?,?,?) ON CONFLICT(point_id) DO UPDATE SET priority_array=excluded.priority_array, "
                    "relinquish_default=excluded.relinquish_default, out_of_service=excluded.out_of_service, ts=excluded.ts",
                    (r["id"], db.jd(st["priority_array"]), db.jd(st["relinquish_default"]),
                     None if st["out_of_service"] is None else int(st["out_of_service"]), ts))
        return {"points": len(rows), "read": len(states), "ts": ts}

    async def _control_meta(self, payload: dict) -> dict:
        """Read the station's Loop objects and the intrinsic alarm settings of its points (read-only), for
        sequence inference. payload: {"point_ids": [...]} limits the alarm-settings read to those points."""
        ids = payload.get("point_ids")
        sql = "SELECT id, object_type, instance FROM points WHERE present=1"
        args: tuple = ()
        if ids:
            ids = [int(i) for i in ids][:2000]
            sql += f" AND id IN ({','.join('?' * len(ids))})"
            args = tuple(ids)
        rows = self.conn.execute(sql, args).fetchall()
        async with self.io_lock:
            loops = await self.client.read_loops()
        limits: dict = {}
        objs = [(r["object_type"], r["instance"]) for r in rows]
        for start in range(0, len(objs), 60):  # in slices, so polling is not held off for long
            async with self.io_lock:
                limits.update(await self.client.read_limits(objs[start:start + 60]))
        ts = db.now()
        by_obj = {(r["object_type"], r["instance"]): r["id"] for r in rows}
        self.conn.execute("DELETE FROM control_meta WHERE kind='loop'")
        for lp in loops:
            self.conn.execute("INSERT OR REPLACE INTO control_meta(kind, ref, data, ts) VALUES ('loop',?,?,?)",
                              (str(lp["instance"]), db.jd(lp), ts))
        for key, item in limits.items():
            self.conn.execute("INSERT OR REPLACE INTO control_meta(kind, ref, data, ts) VALUES ('limits',?,?,?)",
                              (str(by_obj[key]), db.jd(item), ts))
        self.conn.commit()
        return {"loops": len(loops), "points_with_limits": len(limits), "points_checked": len(objs), "ts": ts}

    async def _read_device(self, opts: dict) -> dict:
        """Read one controller directly, at its own address: identity, points, values and priority arrays. Nothing is stored."""
        dev = self.client.at(str(opts["address"]))
        limit = max(1, min(int(opts.get("max_points") or 300), 1000))
        size = max(1, min(int(self.cfg["poller"]["rpm_batch"]), 8))   # field controllers have small replies
        try:
            async with self.io_lock:
                info = await dev.read_device_info()
                everything = await dev.object_list()
            objects = everything[:limit]
            points = []
            for chunk in db.chunks(objects, size):
                async with self.io_lock:   # let polling and writes in between batches
                    metas = await dev.read_meta(chunk)
                    values = {(r.object_type, r.instance): r for r in await dev.read_present_values(chunk)}
                    states = await dev.read_command_states([(m.object_type, m.instance) for m in metas if m.commandable])
                for m in metas:
                    r = values.get((m.object_type, m.instance))
                    pa = (states.get((m.object_type, m.instance)) or {}).get("priority_array") if m.commandable else None
                    points.append({"name": m.name, "object_type": m.object_type, "instance": m.instance, "description": m.description,
                                   "units": m.units, "commandable": m.commandable, "extra": m.extra,
                                   "value": r.value if r else None, "status_flags": r.status_flags if r else "",
                                   "slots": {str(i + 1): v for i, v in enumerate(pa or []) if v is not None} if m.commandable else None})
        except BacnetError as exc:
            # the wording of these errors is about the station; this is not the station, and its trouble is not the station's
            kind = "device_timeout" if exc.kind == "timeout" else exc.kind
            raise BacnetError(kind, exc.message.replace("the JACE", f"the controller at {opts['address']}")
                              .replace("The JACE", f"The controller at {opts['address']}")) from None
        return {"device": info, "objects": len(everything), "points": points, "ts": db.now()}

    async def _network_scan(self, opts: dict) -> dict:
        """Who-Is across the network; remember every device that answers and which went quiet."""
        timeout = max(2.0, min(float(opts.get("timeout_s") or 5), 30.0))
        known = {(r["address"], r["device_instance"]) for r in self.conn.execute(
            "SELECT address, device_instance FROM network_devices WHERE name IS NOT NULL AND firmware IS NOT NULL")}
        # describing a device costs up to five reads; cap it per scan so polling is not held up for long
        # on a big site (the rest are described on the next scan)
        found = await self.client.discover(opts.get("target") or None, timeout=timeout, known=known, max_details=30,
                                           lock=self.io_lock)
        ts = db.now()
        seen = set()
        with db.transaction(self.conn):
            for d in found:
                key = (d["address"], int(d["device_instance"]))
                seen.add(key)
                self.conn.execute(
                    "INSERT INTO network_devices(address, device_instance, vendor_id, name, vendor, model, software, "
                    "firmware, first_seen, last_seen, seen, missed) VALUES (?,?,?,?,?,?,?,?,?,?,1,0) "
                    "ON CONFLICT(address, device_instance) DO UPDATE SET vendor_id=excluded.vendor_id, "
                    "name=COALESCE(NULLIF(excluded.name, ''), name, excluded.name), vendor=COALESCE(excluded.vendor, vendor), "
                    "model=COALESCE(excluded.model, model), software=COALESCE(excluded.software, software), "
                    "firmware=COALESCE(NULLIF(excluded.firmware, ''), firmware, excluded.firmware), "
                    "last_seen=excluded.last_seen, seen=seen+1, missed=0",
                    (d["address"], int(d["device_instance"]), d.get("vendor_id"), d.get("name"), d.get("vendor"),
                     d.get("model"), d.get("software"), d.get("firmware"), ts, ts))
            if not opts.get("target"):
                for r in self.conn.execute("SELECT address, device_instance FROM network_devices").fetchall():
                    if (r["address"], r["device_instance"]) not in seen:
                        self.conn.execute("UPDATE network_devices SET missed=missed+1 WHERE address=? AND "
                                          "device_instance=?", (r["address"], r["device_instance"]))
                # forget devices gone for 10 scans in a row (re-addressed or removed)
                self.conn.execute("DELETE FROM network_devices WHERE missed >= 10")
            self.conn.execute("INSERT INTO meta(key, value) VALUES ('last_network_scan', ?) ON CONFLICT(key) DO "
                              "UPDATE SET value=excluded.value",
                              (db.jd({"ts": ts, "answered": len(found), "target": opts.get("target")}),))
        return {"answered": len(found), "ts": ts}

    async def _execute(self, cmd) -> dict:
        kind = cmd["kind"]
        if kind == "discover":
            return await self.discover()
        if kind in ("read_schedule", "schedule_write", "exception_write"):
            return await self._schedule_command(cmd)
        if kind == "pa_sweep":
            return await self._pa_sweep()  # takes the BACnet lock per batch
        if kind == "network_scan":
            return await self._network_scan(db.jl(cmd["payload"]) or {})
        if kind == "read_device":
            return await self._read_device(db.jl(cmd["payload"]) or {})
        if kind == "control_meta":
            return await self._control_meta(db.jl(cmd["payload"]) or {})
        if kind == "device_clock":
            async with self.io_lock:
                clock = await self.client.read_clock_detail()
            return {**clock, "laptop_utc_ts": db.now()}
        point = self.conn.execute("SELECT * FROM points WHERE id=?", (cmd["point_id"],)).fetchone()
        if point is None:
            raise BacnetError("unknown_object", "That point is not in the database.")
        if kind in ("read", "priority_array"):
            async with self.io_lock:
                return await self._snapshot(point)
        if kind not in ("override", "release"):
            raise BacnetError("unsupported", f"Unknown command kind {kind!r}.")

        # ---- writes: every rule is re-checked here, whatever the server decided
        prio = self.cfg.write_priority
        try:
            entry = overrides.check_allowed(self.cfg, point)
            if cmd["priority"] != prio:
                raise overrides.OverrideRefused(
                    f"Command asked for priority {cmd['priority']}; only priority {prio} is written."
                )
            value = None
            if kind == "override":
                value = overrides.coerce_value(point, cmd["value"], entry)
        except overrides.OverrideRefused as exc:
            raise BacnetError("refused", str(exc)) from None

        t, i = point["object_type"], point["instance"]
        async with self.io_lock:
            # The allowlist is by name, and names here date from the last discovery.
            # Confirm the object still carries that name before writing to it.
            live_name = await self.client.read_name(t, i)
            if live_name != point["name"]:
                raise BacnetError(
                    "refused",
                    f"{db.short_id(t, i)} is now named {live_name!r} on the JACE, not {point['name']!r}. "
                    "The export table changed; run refresh_points and try again.",
                )
            before = await self._snapshot(point)
            timed = db.jl(cmd["payload"]) if cmd["payload"] else {}
            if kind == "release" and "auto_value" in timed:
                held = before["priority_array"][prio - 1] if before["priority_array"] else None
                ours = [timed["auto_value"], *timed.get("auto_also", [])]
                if held is None or not any(overrides.values_match(t, held, v) for v in ours):
                    # someone else has written this level since: what is there now is theirs, not ours to clear
                    with db.transaction(self.conn):
                        self.conn.execute("DELETE FROM active_overrides WHERE point_id=?", (point["id"],))
                        db.audit(self.conn, "release", actor="poller", obj=point["name"], old_value=held, priority=prio,
                                 reason=cmd["reason"], result="skipped: the level no longer holds this server's value",
                                 detail={"command_id": cmd["id"], "ours": timed["auto_value"]}, log_path=self.cfg.audit_log_path)
                    return {"written": False, "skipped": True, "slot_value": held}
            # record the attempt first, so a crash mid-write still leaves a trace
            db.audit(self.conn, f"{kind}_sending", actor="poller", obj=point["name"], old_value=before["value"],
                     new_value=value, priority=prio, reason=cmd["reason"], result="sending",
                     detail={"command_id": cmd["id"]}, log_path=self.cfg.audit_log_path)
            try:
                await self.client.write_priority(t, i, value, prio)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    if kind == "override":
                        self._track_unconfirmed(point, value, prio, cmd, timed)
                    raise BacnetError(
                        "unconfirmed",
                        f"The JACE did not acknowledge the write to {point['name']}, so it may or may not "
                        "have taken effect. Check the point with get_priority_array before trying again.",
                    ) from None
                raise
            try:
                after = await self._snapshot(point)
            except BacnetError:
                if kind == "override":
                    self._track_unconfirmed(point, value, prio, cmd, timed)
                raise
        slot = after["priority_array"][prio - 1] if after["priority_array"] else None
        slot_ok = overrides.values_match(t, slot, value)
        in_control = after["active_priority"] == prio if kind == "override" else None
        result = {
            "written": slot_ok,
            "priority": prio,
            "requested_value": value,
            "old_value": before["value"],
            "new_value": after["value"],
            "slot_value": slot,
            "active_priority": after["active_priority"],
            "in_control": in_control,
            "status_flags": after["status_flags"],
            "relinquish_default": after["relinquish_default"],
            "priority_array": after["priority_array"],
        }
        with db.transaction(self.conn):
            if kind == "override" and slot_ok:
                self.conn.execute(
                    "INSERT OR REPLACE INTO active_overrides(point_id, value, priority, reason, set_ts, command_id, release_ts) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (point["id"], value, prio, cmd["reason"], db.now(), cmd["id"],
                     db.now() + float(timed["release_after_s"]) if timed.get("release_after_s") else None),
                )
            if kind == "release" and slot_ok:
                self.conn.execute("DELETE FROM active_overrides WHERE point_id=?", (point["id"],))
            db.audit(
                self.conn,
                kind,
                actor="poller",
                obj=point["name"],
                old_value=before["value"],
                new_value=after["value"],
                priority=prio,
                reason=cmd["reason"],
                result="ok" if slot_ok else "readback_mismatch",
                detail={"command_id": cmd["id"], "requested": value, "slot_value": slot,
                        "active_priority": after["active_priority"]},
                log_path=self.cfg.audit_log_path,
            )
        if not slot_ok:
            raise BacnetError(
                "readback_mismatch",
                f"The JACE accepted the write, but priority {prio} of {point['name']} reads back "
                f"{slot!r} instead of {value!r}. Treat this as failed and check the point in Workbench.",
            )
        return result

    def _track_unconfirmed(self, point, value, prio: int, cmd, timed: dict) -> None:
        """The write may have landed. Track it as if it did, so it is listed and its time limit still applies: the
        automatic release looks at what the level holds first, so it does no harm if the write never arrived."""
        was = self.conn.execute("SELECT value FROM active_overrides WHERE point_id=?", (point["id"],)).fetchone()
        after_s = timed.get("release_after_s")
        with db.transaction(self.conn):
            if was is not None:     # then the level may still hold the earlier override, which is ours too
                self.conn.execute("UPDATE commands SET payload=? WHERE id=?", (db.jd({**timed, "replaced": was["value"]}), cmd["id"]))
            self.conn.execute(
                "INSERT OR REPLACE INTO active_overrides(point_id, value, priority, reason, set_ts, command_id, release_ts) "
                "VALUES (?,?,?,?,?,?,?)", (point["id"], value, prio, f"{cmd['reason']} (write not confirmed)", db.now(), cmd["id"],
                                           db.now() + float(after_s) if after_s else None))

    def _queue_due_releases(self) -> None:
        """Overrides whose time is up. A release that fails is tried again every five minutes until it works."""
        now = db.now()
        for o in self.conn.execute("SELECT * FROM active_overrides WHERE release_ts IS NOT NULL AND release_ts<=?", (now,)).fetchall():
            if now < self._release_retry.get(o["command_id"], 0.0):
                continue
            if self.conn.execute("SELECT 1 FROM commands WHERE point_id=? AND kind IN ('override','release') AND "
                                 "status IN ('pending','running')", (o["point_id"],)).fetchone():
                continue
            self._release_retry[o["command_id"]] = now + 300.0
            placed = self.conn.execute("SELECT payload FROM commands WHERE id=?", (o["command_id"],)).fetchone()
            replaced = (db.jl(placed["payload"]) or {}).get("replaced") if placed and placed["payload"] else None
            db.enqueue_command(self.conn, "release", o["point_id"], None, o["priority"], "time limit reached",
                               {"auto_value": o["value"], **({"auto_also": [replaced]} if replaced is not None else {})})

    async def run_commands(self) -> int:
        self._queue_due_releases()
        rows = self.conn.execute("SELECT * FROM commands WHERE status='pending' ORDER BY id").fetchall()
        done = 0
        for cmd in rows:
            age = db.now() - cmd["requested_ts"]
            # a release is always safe to carry out late; letting it expire could leave an override in place
            if age > COMMAND_MAX_AGE_S and cmd["kind"] != "release":
                self.conn.execute(
                    "UPDATE commands SET status='expired', completed_ts=?, error_kind='expired', error=? WHERE id=?",
                    (db.now(), f"Not executed: the request was {age:.0f} s old when the poller saw it.", cmd["id"]),
                )
                if cmd["kind"] in ("override", "release", "schedule_write", "exception_write"):
                    db.audit(self.conn, cmd["kind"], actor="poller", priority=cmd["priority"],
                             reason=cmd["reason"], result="expired",
                             detail={"command_id": cmd["id"], "age_s": round(age, 1)},
                             log_path=self.cfg.audit_log_path)
                continue
            if cmd["kind"] in SLOW_COMMANDS:
                # sweeps and scans run beside the queue, so an override or release is never stuck behind one
                if self._slow_task is not None and not self._slow_task.done():
                    continue  # one at a time; it waits (and expires if the first takes too long)
                self.conn.execute("UPDATE commands SET status='running', started_ts=? WHERE id=?", (db.now(), cmd["id"]))
                self._slow_task = asyncio.create_task(self._run_one(cmd, started=True))
                done += 1
                continue
            await self._run_one(cmd)
            done += 1
        return done


    async def _run_one(self, cmd, started: bool = False) -> None:
        if not started:
            self.conn.execute("UPDATE commands SET status='running', started_ts=? WHERE id=?", (db.now(), cmd["id"]))
        try:
            result = await self._execute(cmd)
            self.conn.execute(
                "UPDATE commands SET status='done', completed_ts=?, result=? WHERE id=?",
                (db.now(), db.jd(result), cmd["id"]),
            )
            self._set_online(True)
        except BacnetError as exc:
            if exc.kind in ("timeout", "unconfirmed"):
                self._set_online(False, exc.message)
            self.conn.execute(
                "UPDATE commands SET status='failed', completed_ts=?, error_kind=?, error=? WHERE id=?",
                (db.now(), exc.kind, exc.message, cmd["id"]),
            )
            if cmd["kind"] in ("schedule_write", "exception_write") and exc.kind != "readback_mismatch":
                sid = db.jl(cmd["payload"]).get("schedule_id")
                srow = self.conn.execute("SELECT name FROM schedules WHERE id=?", (sid,)).fetchone()
                db.audit(self.conn, "exception_change" if cmd["kind"] == "exception_write" else "schedule_change", actor="poller", obj=srow["name"] if srow else None,
                         reason=cmd["reason"], result=f"failed:{exc.kind}",
                         detail={"command_id": cmd["id"], "error": exc.message},
                         log_path=self.cfg.audit_log_path)
            if cmd["kind"] in ("override", "release") and exc.kind != "readback_mismatch":
                name = self.conn.execute("SELECT name FROM points WHERE id=?", (cmd["point_id"],)).fetchone()
                db.audit(self.conn, cmd["kind"], actor="poller", obj=name["name"] if name else None,
                         new_value=cmd["value"], priority=cmd["priority"], reason=cmd["reason"],
                         result=f"failed:{exc.kind}", detail={"command_id": cmd["id"], "error": exc.message},
                         log_path=self.cfg.audit_log_path)
        except Exception as exc:  # never leave a command stuck in 'running'
            log.exception("Command %s crashed", cmd["id"])
            self.conn.execute(
                "UPDATE commands SET status='failed', completed_ts=?, error_kind='internal', error=? WHERE id=?",
                (db.now(), f"Poller error: {exc.__class__.__name__}", cmd["id"]),
            )

    # --------------------------------------------------------- maintenance
    def rollup(self) -> int:
        """Time-weighted hourly min/avg/max for every completed hour not yet rolled up."""
        row = self.conn.execute("SELECT value FROM meta WHERE key='rolled_through'").fetchone()
        current_hour = int(db.now() // 3600) * 3600
        if row:
            start = int(row["value"])
        else:
            first = self.conn.execute("SELECT MIN(ts) AS t FROM readings").fetchone()["t"]
            if first is None:
                return 0
            start = int(first // 3600) * 3600
        written = 0
        hour = start
        while hour < current_hour:
            end = hour + 3600
            pids = [r["point_id"] for r in self.conn.execute(
                "SELECT DISTINCT point_id FROM readings WHERE ts < ?", (end,))]
            with db.transaction(self.conn):
                for pid in pids:
                    prev = self.conn.execute(
                        "SELECT value FROM readings WHERE point_id=? AND ts < ? ORDER BY ts DESC LIMIT 1",
                        (pid, hour),
                    ).fetchone()
                    rows = self.conn.execute(
                        "SELECT ts, value FROM readings WHERE point_id=? AND ts >= ? AND ts < ? ORDER BY ts",
                        (pid, hour, end),
                    ).fetchall()
                    samples = [(hour, prev["value"])] if prev and prev["value"] is not None else []
                    samples += [(r["ts"], r["value"]) for r in rows if r["value"] is not None]
                    if not samples:
                        continue
                    area = 0.0
                    for idx, (ts, value) in enumerate(samples):
                        nxt = samples[idx + 1][0] if idx + 1 < len(samples) else end
                        area += value * (nxt - ts)
                    span = end - samples[0][0]
                    values = [v for _, v in samples]
                    self.conn.execute(
                        "INSERT OR REPLACE INTO readings_hourly(point_id, hour_ts, vmin, vavg, vmax, n) "
                        "VALUES (?,?,?,?,?,?)",
                        (pid, hour, min(values), area / span if span > 0 else values[-1], max(values), len(rows)),
                    )
                    written += 1
                self.conn.execute(
                    "INSERT INTO meta(key, value) VALUES ('rolled_through', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(end),))
            hour = end
        return written

    def purge(self) -> int:
        """Drop raw readings past retention, keeping each point's latest row."""
        days = float(self.cfg["poller"]["retention_days"])
        cutoff = db.now() - days * 86400.0
        row = self.conn.execute("SELECT value FROM meta WHERE key='rolled_through'").fetchone()
        if row:
            cutoff = min(cutoff, float(row["value"]))  # never purge hours that have no rollup yet
        cur = self.conn.execute(
            "DELETE FROM readings WHERE ts < ? AND ts < "
            "(SELECT MAX(r2.ts) FROM readings r2 WHERE r2.point_id = readings.point_id)", (cutoff,))
        keep_days = float(self.cfg["histories"].get("retention_days") or 0)
        if keep_days > 0:
            self.conn.execute("DELETE FROM station_history WHERE ts < ?", (db.now() - keep_days * 86400.0,))
        self.conn.execute("DELETE FROM pending_overrides WHERE expires_ts < ?", (db.now() - 3600,))
        self.conn.execute("DELETE FROM pending_schedule_changes WHERE expires_ts < ?", (db.now() - 3600,))
        self.conn.execute("DELETE FROM pending_exception_changes WHERE expires_ts < ?", (db.now() - 3600,))
        alarm_days = float(self.cfg["alarms"].get("retention_days") or 0)
        if alarm_days > 0:
            self.conn.execute("DELETE FROM alarms WHERE end_ts IS NOT NULL AND end_ts < ?",
                              (db.now() - alarm_days * 86400.0,))
        self.conn.execute("DELETE FROM commands WHERE completed_ts < ?", (db.now() - 30 * 86400,))
        return cur.rowcount

    # ---------------------------------------------------------------- loops
    async def _command_loop(self) -> None:
        interval = float(self.cfg["poller"]["command_check_s"])
        while not self._stop.is_set():
            try:
                self._status()
                await self.run_commands()
            except Exception:
                log.exception("Command loop error")
            await asyncio.sleep(interval)

    async def _poll_loop(self) -> None:
        interval = float(self.cfg["poller"]["poll_interval_s"])
        refresh = float(self.cfg["poller"]["object_list_refresh_s"])
        last_discovery = 0.0
        while not self._stop.is_set():
            tick = time.monotonic()
            try:
                if self._discover_now.is_set() or (tick - last_discovery) >= refresh or not self.online:
                    self._discover_now.clear()
                    await self.discover()
                    last_discovery = time.monotonic()
                await self.poll_once()
            except BacnetError as exc:
                self._set_online(False, exc.message)
                if exc.kind != "timeout":
                    log.warning("Poll failed: %s", exc.message)
            except Exception:
                log.exception("Poll loop error")
            await asyncio.sleep(max(1.0, interval - (time.monotonic() - tick)))

    async def _history_loop(self) -> None:
        h = self.cfg["histories"]
        interval = float(h["sync_interval_s"])
        wait = 5.0  # first pass soon after start-up, once discovery has run
        backlog = False
        while not self._stop.is_set():
            # a new history starts copying straight after the discovery that found it
            try:
                await asyncio.wait_for(self._sync_now.wait(), timeout=wait)
            except asyncio.TimeoutError:
                pass
            self._sync_now.clear()
            if not self.online:
                wait = 5.0
                continue
            was_backlog, backlog = backlog, False
            try:
                result = await self.sync_histories()
                backlog = bool(result["catching_up"])
                if result["new_records"] >= 100 or (was_backlog and not backlog):
                    log.info("Station histories: %s", result)
            except BacnetError as exc:
                if exc.kind == "timeout":
                    self._set_online(False, exc.message)
                else:
                    log.warning("History sync failed: %s", exc.message)
            except Exception:
                log.exception("History loop error")
            wait = 2.0 if backlog else interval

    async def _notify_loop(self) -> None:
        from . import notify

        await asyncio.sleep(20.0)   # let the first poll land, so the baseline is the real picture
        while not self._stop.is_set():
            try:
                did = await asyncio.to_thread(notify.tick, self.cfg)
                if did and did != "waiting to retry":
                    (log.warning if "could not send" in did else log.info)("Notifications: %s", did)
            except Exception:
                log.exception("Notification error")
            await asyncio.sleep(30.0)

    async def _maintenance_loop(self) -> None:
        last_purge = 0.0
        last_sync = time.monotonic()
        while not self._stop.is_set():
            try:
                rolled = self.rollup()
                if rolled:
                    log.info("Rolled up %d point-hours", rolled)
                if time.monotonic() - last_purge > 86400 or last_purge == 0.0:
                    purged = self.purge()
                    last_purge = time.monotonic()
                    if purged:
                        log.info("Purged %d raw readings past retention", purged)
                    self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                hours = float(self.cfg["nhaystack"].get("resync_hours") or 0)
                if hours > 0 and self.cfg["nhaystack"].get("url") and time.monotonic() - last_sync > hours * 3600:
                    last_sync = time.monotonic()
                    from . import niagara_import

                    report = await asyncio.to_thread(niagara_import.import_from_url, self.cfg, None)
                    log.info("nHaystack re-sync: %s", {k: report.get(k) for k in ("matched", "unmatched", "conflicts")})
            except Exception:
                log.exception("Maintenance error")
            await asyncio.sleep(600)

    async def run(self, once: bool = False) -> int:
        try:
            await self.client.start()
        except BacnetError as exc:
            log.error("%s", exc.message)
            self._status(last_error=exc.message, device_online=0)
            return 2
        self._status(
            pid=os.getpid(), started_ts=db.now(), local_address=self.client.local_address,
            jace_address=self.client.jace_address, device_online=0, last_error=None,
        )
        self._load_last_stored()
        log.info("Poller up (station %s, %s): local %s -> %s, database %s", self.cfg.station, self.cfg.kind,
                 self.client.local_address, self.client.jace_address, self.cfg.db_path)
        try:
            if once:
                try:
                    summary = await self.discover()
                    count = await self.poll_once()
                    await self.run_commands()
                    print(f"OK: {summary['objects']} objects discovered, {count} values polled.")
                    if self.cfg["histories"].get("enabled"):
                        hist = await self.sync_histories()
                        print(f"OK: {hist['histories']} station histories, {hist['new_records']} records copied"
                              + (" (more to copy; the running poller carries on)" if hist["catching_up"] else "")
                              + (f", {hist['errors']} with errors" if hist["errors"] else "") + ".")
                    return 0
                except BacnetError as exc:
                    self._set_online(False, exc.message)
                    print(f"FAILED ({exc.kind}): {exc.message}")
                    return 1
            tasks = [
                asyncio.create_task(self._command_loop()),
                asyncio.create_task(self._poll_loop()),
                asyncio.create_task(self._maintenance_loop()),
            ]
            if self.cfg["histories"].get("enabled"):
                tasks.append(asyncio.create_task(self._history_loop()))
            if (self.cfg.data.get("notify") or {}).get("enabled"):
                tasks.append(asyncio.create_task(self._notify_loop()))
            await self._stop.wait()
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            return 0
        finally:
            await self.client.stop()
            self._status(device_online=0, last_error="poller stopped", pid=None)
            self.conn.close()

    def stop(self) -> None:
        self._stop.set()


def _setup_logging(cfg: Config) -> None:
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger("niagara_mcp")
    root.setLevel(logging.INFO)
    name = "poller.log" if cfg.station == "default" else f"poller_{cfg.station}.log"
    fh = logging.handlers.RotatingFileHandler(cfg.logs_dir / name, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    root.addHandler(sh)


def main() -> int:
    # pythonw.exe (used by the scheduled task) has no console: give prints somewhere to go
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    ap = argparse.ArgumentParser(description="niagara-mcp BACnet poller")
    ap.add_argument("--once", action="store_true", help="one discovery and one poll, then exit")
    ap.add_argument("--config", help="path to config.yaml (default: config.yaml in the niagara-mcp home folder)")
    ap.add_argument("--station", help="which station in config.yaml to poll (default: the first). "
                    "Run one poller per station.")
    args = ap.parse_args()
    cfg = load_config(args.config, args.station)
    _setup_logging(cfg)
    poller = Poller(cfg)
    try:
        return asyncio.run(poller.run(once=args.once))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())

# Changelog

## 1.1.0 (2026-12)

New features. All tested against simulated controllers only; try each on a bench JACE before relying on it.

- **Several stations:** a `stations:` section in config.yaml covers several JACEs or other BACnet/IP controllers.
  - `kind: bacnet` marks a controller that is not a JACE.
  - Each station has its own poller, database, audit log, reports folder and UDP port.
  - Every tool takes an optional `station` argument.
  - New tool: `list_stations`.
- **Alarms:** tracked from each point's in-alarm and fault status flags, with event state, start, clear and duration. New tool: `list_alarms`.
- **Schedules:**
  - BACnet Schedule objects are read at each discovery (`list_schedules`, `get_schedule`).
  - Weekly programs can be edited one day at a time with a two-step confirm (`propose_schedule_change`, `confirm_schedule_change`).
  - Edits need an allowlist (`writes.schedules`) and can be limited to allowed values.
  - A change made on the station after the preview is never overwritten.
- **Fault detection:** five rules over stored history (`run_fault_checks`; thresholds under `fdd`).
  - simultaneous heating and cooling
  - command/status mismatch
  - short cycling
  - stuck sensors
  - out-of-range readings
- **Commissioning from a sequence of operations:**
  - Plans of passive and active steps (`cx_save_plan`).
  - Passive checks against history (`cx_run_passive`).
  - Active tests through confirmed, always-released overrides (`cx_propose_test`, `cx_confirm_test`).
  - A commissioning report (`cx_report`).
- **Building health report:** `building_report`, `report.py` and a weekly scheduled task (`install_report_task.ps1`).
- **ASHRAE 223P:** `export_model(format="s223")`, optionally validated against the 223P ontology.
- **Simulator:**
  - `--extras` adds planted faults, alarms, schedules and a proving fan.
  - `--generic` makes it a plain BACnet VAV controller.
  - `config.multi.yaml` describes two stations.
- **Tests:**
  - New suites: `tests/e2e_features.py`, `test_stations_schedules.py`, `test_fdd.py`, `test_cx.py` and `test_s223.py`.
  - CI runs all of them, plus 223P validation.
- **Upgrading:** the database schema moves to version 2. New tables and a new column are added automatically on first start; existing data is kept.

## 1.0.0 (2026-12)

First public release.

- MCP server (stdio) for Claude Desktop with read, history, override, tagging and drawing-graph tools.
- Always-on BACnet/IP poller with SQLite storage (WAL), deadband history, hourly rollups and retention.
- Station history copy from exported Trend Log objects.
- Two-step overrides with allowlist, limits, priority floor of 8, one-time tokens, name re-check, read-back and audit log.
- Haystack 4 tagging with derived Brick classes; Haystack JSON, Brick TTL (SHACL-validated) and CSV exports.
- Simulated JACE and an end-to-end test suite that drives it through a real MCP client.

### Prepared for publication

- Removed site data, logs, audit log, database, virtual environment and caches.
- Example config made generic; default time zone is now `UTC` (set `site.tz`).
- Cached the site time zone lookup in the server; added indexes for audit lookups by point and for command clean-up.
- End-to-end suite now runs in the simulated site's time zone, so it passes wherever the host clock is set (POSIX).
- Linux/macOS setup script, CI workflow, security and contributing guides.

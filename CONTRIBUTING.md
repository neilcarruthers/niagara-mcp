# Contributing

Thanks for helping. A few ground rules keep this safe to run against real buildings.

## Ways to help without writing code

- **Field reports.** The vendor guides mark claims that need one read of a real device. Use the "Field report" issue template.
- **Bench testing.** Run a feature that is listed as simulator-only (see "What has been tested" in the README) on a bench station and report what happened.

## Before you open a pull request

1. Install for development: `pip install -e ".[dev]"` (or `setup.bat` / `setup.sh`). The code is the `niagara_mcp` package; import it as `from niagara_mcp import db`, never with bare module names.
2. Run the offline checks: `python tests/unit_checks.py` (must end with `ALL PASSED`). CI also runs `test_paths.py`, `test_stations_schedules.py`, `test_fdd.py`, `test_cx.py`, `test_energy.py`, `test_s223.py`, `test_setup_tools.py` and `test_vendors.py`.
3. If you touched the poller, the server or `bacnet_client.py`, run the simulator suite too: `python tests/e2e_sim.py` (about two and a half minutes).
4. Lint: `ruff check .`
5. Never commit a `config.yaml`, a database, logs or an audit log from a real site.

## Rules for write-path changes

Changes to `niagara_mcp/overrides.py`, `confirm_override`, `release_override` or the poller's command handling need a test that proves the safety rule still holds: allowlist, limits, priority floor, one-time tokens, name re-check and read-back. Explain the change in the PR description.

## Style

- Python 3.11 or newer, standard library first, type hints on public functions.
- `niagara_mcp/server.py` must never print to stdout (it is the MCP transport). Log to stderr.
- Keep requests to the JACE small: one unsegmented 480-byte frame per request.
- Error messages are shown to the operator as written, so make them plain and actionable.

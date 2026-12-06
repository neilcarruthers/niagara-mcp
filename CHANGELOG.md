# Changelog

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

# Security and safety

This server can command live building equipment. Read this before pointing it at a real station.

## Use it safely

- **Test on a bench JACE first.** Start with the simulator (`sim_jace.py`), then a test station, before any occupied building.
- **Keep the write allowlist short.** Only object names under `writes.allowlist` in `config.yaml` can ever be written, and analog points need `min` and `max`. Set `writes.enabled: false` for a read-only install.
- **Priorities 1 to 7 are never written.** The floor is in code (`MIN_WRITE_PRIORITY` in `niagara_mcp/config.py`) and config cannot lower it. Life-safety and critical sequences must never depend on this tool.
- **Keep Claude Desktop's approval on.** Leave `confirm_override`, `release_override`, `confirm_schedule_change` and `cx_confirm_test` set to "ask every time".
- **Schedules and commissioning write too.** Schedule edits need `writes.schedules`. Commissioning tests override only allowlisted points, at the same priority, and always release them. A test is refused if it would clear an override that something else placed. Review a commissioning plan before running its active steps.
- **BACnet/IP has no authentication.** Run the laptop on the controls network or a VLAN you trust, never on a network exposed to the internet.
- **Secrets stay out of files.** The nHaystack password is read from the environment variable named in `nhaystack.password_env`, never from `config.yaml`.

## What not to commit

`config.yaml`, `data/` (the SQLite database holds point names, values and history), `logs/` and `audit.log` describe a real site. `.gitignore` excludes them. Check `git status` before every push.

## Reporting a problem

If you find a way to write a point or schedule outside the allowlist, write at a priority below 8, replay a token, or leave a commissioning override in place, please open a private security advisory at <https://github.com/neilcarruthers/niagara-mcp/security/advisories/new> rather than a public issue.

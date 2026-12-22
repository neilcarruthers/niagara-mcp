"""Building health report: one Markdown page per station for a period (a week by default).

It pulls together what the poller has stored: communication state, station load,
alarms, faults found by the fault-detection rules, overrides and schedule changes,
tagging coverage and commissioning results. The MCP tool building_report returns
it to Claude; run it on a schedule to get it without asking:

    niagara-mcp-report                      the first (or only) station, last 7 days
    niagara-mcp-report --station plant      one station
    niagara-mcp-report --all --days 7       every station in config.yaml

Reports are written to reports/<station>/<date>.md (paths.reports in config.yaml).
install_report_task.ps1 sets up a weekly Windows scheduled task that runs it.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import db
from . import quality
from .config import Config, load_config, load_stations


def _zone(cfg: Config):
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(cfg["site"]["tz"])
    except Exception:
        return None


def _fmt_ts(ts: float | None, tz) -> str:
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(tz).strftime("%Y-%m-%d %H:%M")


def _dur(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    s = int(seconds)
    if s < 3600:
        return f"{max(1, s // 60)} min"
    if s < 172800:
        return f"{s / 3600:.1f} h"
    return f"{s / 86400:.1f} days"


def _cell(text: Any) -> str:
    return str(text if text is not None else "-").replace("|", "/").replace("\n", " ")


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return out


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _health_section(conn, cfg: Config, start: float, end: float) -> list[str]:
    lines = ["## Communication and station load", ""]
    st = db.poller_state(conn)
    age = st.get("heartbeat_age_s")
    running = age is not None and age < 15 and st.get("pid") is not None
    lines.append(f"- Poller: {'running' if running else 'NOT running'}"
                 + (f", controller {'online' if st.get('device_online') else 'OFFLINE'}" if running else "")
                 + (f" (last error: {st['last_error']})" if st.get("last_error") else ""))
    stale = conn.execute(
        "SELECT COUNT(*) AS n FROM points p LEFT JOIN current c ON c.point_id=p.id "
        "WHERE p.present=1 AND (c.ts IS NULL OR c.ts < ?)", (end - max(180.0, 3 * float(cfg["poller"]["poll_interval_s"])),)
    ).fetchone()["n"]
    errors = conn.execute(
        "SELECT p.name, c.error FROM points p JOIN current c ON c.point_id=p.id "
        "WHERE p.present=1 AND c.error IS NOT NULL ORDER BY p.name LIMIT 10").fetchall()
    total = conn.execute("SELECT COUNT(*) AS n FROM points WHERE present=1").fetchone()["n"]
    lines.append(f"- Points: {total} exported, {stale} without a recent value"
                 + (f", {len(errors)} reading with errors ({', '.join(e['name'] for e in errors)})" if errors else ""))
    if cfg.is_niagara:
        for key, name in cfg.health_names().items():
            row = conn.execute(
                "SELECT p.id, c.value FROM points p LEFT JOIN current c ON c.point_id=p.id "
                "WHERE p.name=? COLLATE NOCASE AND p.present=1", (name,)).fetchone()
            if row is None:
                continue
            agg = conn.execute(
                "SELECT MAX(value) AS mx, AVG(value) AS av FROM readings WHERE point_id=? AND ts BETWEEN ? AND ?",
                (row["id"], start, end)).fetchone()
            label = key.replace("_", " ")
            now_v = "-" if row["value"] is None else f"{row['value']:g}"
            if agg["mx"] is not None:
                lines.append(f"- {label}: now {now_v}, average {agg['av']:.1f}, peak {agg['mx']:g}")
            else:
                lines.append(f"- {label}: now {now_v}")
        from . import health

        lines += [f"- **{w['level'].capitalize()}:** {w['message']}" for w in health.assess(conn, cfg)]
    else:
        lines.append("- Plain BACnet controller: no station CPU or memory points.")
    return lines + [""]


def _alarm_section(conn, start: float, end: float, tz) -> list[str]:
    from . import rootcause

    lines = ["## Alarms", ""]
    active = rootcause.merge(rootcause.active_rows(conn))
    # alarms overlapping the period; a flapping alarm counts once per return
    started = conn.execute(
        "SELECT COALESCE(SUM(1 + flaps), 0) AS n FROM alarms WHERE start_ts <= ? AND (end_ts IS NULL OR end_ts >= ?)",
        (end, start)).fetchone()["n"]
    noisy = conn.execute(
        "SELECT p.name, SUM(1 + a.flaps) AS n, SUM(MIN(COALESCE(a.end_ts, ?), ?) - MAX(a.start_ts, ?)) AS secs "
        "FROM alarms a JOIN points p ON p.id=a.point_id WHERE a.start_ts <= ? AND (a.end_ts IS NULL OR a.end_ts >= ?) "
        "GROUP BY a.point_id ORDER BY n DESC, secs DESC LIMIT 5", (end, end, start, end, start)).fetchall()
    lines.append(f"{len(active)} active now; {started} alarm or fault occurrences in the period (flaps included).")
    lines.append("")
    causes = [g for g in rootcause.group(conn, active, end) if g["kind"] != "unexplained"]
    if causes:
        lines += ["Likely causes, largest first:", ""] + [f"- {g['cause']}" for g in causes] + [""]
    if active:
        lines += _table(["Point", "Equipment", "Kind", "Event state", "Since", "For"],
                        [[a["name"], a["equip_id"], a["kind"], a["event_state"], _fmt_ts(a["start_ts"], tz),
                          _dur(end - a["start_ts"])] for a in active[:25]])
        lines.append("")
    if noisy:
        lines.append("Most frequent in the period:")
        lines.append("")
        lines += _table(["Point", "Times", "Total time"], [[r["name"], r["n"], _dur(r["secs"])] for r in noisy])
        lines.append("")
    return lines


def _fault_section(conn, cfg: Config, start: float, end: float) -> list[str]:
    lines = ["## Faults found by the rules", ""]
    try:
        from . import fdd
    except ImportError:
        return lines + ["Fault detection is not installed.", ""]
    try:
        result = fdd.run(conn, dict(cfg["fdd"]), start, end)
    except Exception as exc:  # a broken rule must not stop the report
        return lines + [f"Fault detection could not run: {exc.__class__.__name__}: {exc}", ""]
    return lines + [fdd.summarize(result).strip(), ""]


def _comfort_section(conn, cfg: Config, start: float, end: float, tz) -> list[str]:
    from . import comfort

    r = comfort.report(conn, cfg, start, end, tz)
    if not r["zones"] and not r["runtime"]:
        return []
    return ["## Comfort and runtime", "", comfort.summarize(r).strip(), ""]


def _energy_section(conn, cfg: Config, start: float, end: float, tz) -> list[str]:
    from . import energy

    if not energy.find_meters(conn):
        return []
    result = energy.summary(conn, dict(cfg["energy"]), start, end, tz or cfg["site"]["tz"])
    return ["## Energy", "", energy.summarize(result).strip(), ""]


def _override_section(conn, start: float, end: float, tz) -> list[str]:
    lines = ["## Overrides and schedule changes", ""]
    active = conn.execute(
        "SELECT o.*, p.name FROM active_overrides o JOIN points p ON p.id=o.point_id ORDER BY o.set_ts").fetchall()
    if active:
        lines.append(f"{len(active)} override(s) still in place:")
        lines.append("")
        lines += _table(["Point", "Value", "Priority", "Set", "Age", "Released by itself", "Reason"],
                        [[o["name"], o["value"], o["priority"], _fmt_ts(o["set_ts"], tz), _dur(end - o["set_ts"]),
                          _fmt_ts(o["release_ts"], tz) if o["release_ts"] else "no", o["reason"]] for o in active])
        lines.append("")
    else:
        lines += ["No overrides in place.", ""]
    events = conn.execute(
        "SELECT * FROM audit WHERE ts BETWEEN ? AND ? AND event IN ('override','release','schedule_change',"
        "'exception_change','cx_test') "
        "ORDER BY ts", (start, end)).fetchall()
    if events:
        lines.append(f"{len(events)} change(s) made through this tool in the period:")
        lines.append("")
        lines += _table(["When", "Event", "Point / schedule", "From", "To", "Result", "Reason"],
                        [[_fmt_ts(e["ts"], tz), e["event"], e["object"], e["old_value"], e["new_value"], e["result"],
                          e["reason"]] for e in events[-40:]])
        lines.append("")
    return lines


def _tagging_section(conn) -> list[str]:
    cov = quality.coverage(conn)
    o = cov["overall"]
    lines = ["## Tagging", "",
             f"{cov['resolved_pct']}% of {cov['total_points']} points resolved ({o['tagged']} tagged, "
             f"{o['excluded']} excluded); {o['review']} in review, {o['failing']} failing checks, "
             f"{o['untagged']} untagged."]
    if cov["unresolved"]:
        lines.append("Still to resolve: " + ", ".join(u["point"] for u in cov["unresolved"][:15])
                     + (" ..." if len(cov["unresolved"]) > 15 else ""))
    return lines + [""]


def _cx_section(conn, tz) -> list[str]:
    if not _has_table(conn, "cx_plans"):
        return []
    plans = conn.execute("SELECT id, title, equip FROM cx_plans ORDER BY id").fetchall()
    if not plans:
        return []
    lines = ["## Commissioning", ""]
    rows = []
    for p in plans:
        latest = conn.execute(
            "SELECT r.status, r.run_ts FROM cx_results r JOIN (SELECT step_id, MAX(run_ts) AS t FROM cx_results "
            "WHERE plan_id=? GROUP BY step_id) m ON m.step_id=r.step_id AND m.t=r.run_ts WHERE r.plan_id=?",
            (p["id"], p["id"])).fetchall()
        counts = {s: sum(1 for r in latest if r["status"] == s) for s in ("pass", "fail", "error")}
        last = max((r["run_ts"] for r in latest), default=None)
        rows.append([p["id"], p["title"], p["equip"], counts["pass"], counts["fail"], counts["error"], _fmt_ts(last, tz)])
    lines += _table(["Plan", "Title", "Equipment", "Pass", "Fail", "Error", "Last run"], rows)
    return lines + [""]


def build(conn: sqlite3.Connection, cfg: Config, days: float = 7.0, end: float | None = None) -> str:
    """The report as Markdown."""
    tz = _zone(cfg)
    end = end if end is not None else db.now()
    start = end - days * 86400.0
    kind = "Niagara station" if cfg.is_niagara else "BACnet controller"
    lines = [
        f"# Building health report: {cfg['site']['name']}",
        "",
        f"Station **{cfg.station}** ({kind} at {cfg['bacnet']['jace_address']}). "
        f"Period {_fmt_ts(start, tz)} to {_fmt_ts(end, tz)} ({cfg['site']['tz']}).",
        "",
    ]
    for section in (
        lambda: _health_section(conn, cfg, start, end),
        lambda: _alarm_section(conn, start, end, tz),
        lambda: _fault_section(conn, cfg, start, end),
        lambda: _comfort_section(conn, cfg, start, end, tz),
        lambda: _energy_section(conn, cfg, start, end, tz),
        lambda: _override_section(conn, start, end, tz),
        lambda: _tagging_section(conn),
        lambda: _cx_section(conn, tz),
    ):
        try:
            lines += section()
        except Exception as exc:  # one failing section must not lose the rest
            lines += [f"_Section skipped: {exc.__class__.__name__}: {exc}_", ""]
    lines.append(f"_Generated by niagara-mcp at {_fmt_ts(db.now(), tz)}._")
    return "\n".join(lines).rstrip() + "\n"


def write(cfg: Config, markdown: str, end: float | None = None) -> Path:
    """Save under paths.reports as <date>.md (a second report the same day gets a time suffix)."""
    tz = _zone(cfg)
    when = datetime.fromtimestamp(end if end is not None else db.now(), tz=timezone.utc).astimezone(tz)
    folder = cfg.reports_dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{when:%Y-%m-%d}.md"
    if path.exists():
        path = folder / f"{when:%Y-%m-%d_%H%M%S}.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def run_for(cfg: Config, days: float, save: bool = True) -> tuple[str, Path | None]:
    with closing(db.connect(cfg.db_path)) as conn:
        db.init(conn, cfg)
        md = build(conn, cfg, days)
    return md, (write(cfg, md) if save else None)


def main() -> int:
    ap = argparse.ArgumentParser(description="niagara-mcp building health report")
    ap.add_argument("--config", help="path to config.yaml (default: config.yaml in the niagara-mcp home folder)")
    ap.add_argument("--station", help="station name (default: the first)")
    ap.add_argument("--all", action="store_true", help="every station in the config")
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--print", action="store_true", help="also print the report")
    args = ap.parse_args()
    configs = list(load_stations(args.config).values()) if args.all else [load_config(args.config, args.station)]
    for cfg in configs:
        md, path = run_for(cfg, args.days)
        print(f"{cfg.station}: {path}")
        if args.print:
            print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

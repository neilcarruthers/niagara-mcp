"""Tell someone: new problems, forgotten overrides, a station that stopped answering, and the weekly report.

Off by default (notify: in config.yaml). The poller sends, so nothing depends on Claude being open. Two channels:

    email    any SMTP server, with TLS
    webhook  a Teams workflow URL ("When a Teams webhook request is received"), or any URL that takes JSON

Secrets are never in config.yaml: it names the environment variables that hold them. Problems are sent grouped by likely
cause (rootcause.py), once each, at most one message per min_interval_min. When a send fails nothing is marked as sent,
so the next one carries it. The first run only takes note of what is already wrong and sends nothing.

    niagara-mcp-notify --test       send a test message on every channel that is set up
    niagara-mcp-notify --dry-run    print what would be sent now, without sending it
"""

from __future__ import annotations

import argparse
import http.client
import json
import logging
import os
import re
import smtplib
import sqlite3
import ssl
import sys
import urllib.error
import urllib.request
from contextlib import closing
from datetime import datetime
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlsplit

from . import db

log = logging.getLogger("niagara_mcp.notify")

DEFAULTS: dict[str, Any] = {
    "enabled": False,
    "min_interval_min": 15,
    "alarm_hold_s": 120,            # an alarm must last this long before anyone is told
    "offline_after_min": 10,
    "override_reminder_h": 24,      # 0 = never
    "weekly_report": None,          # e.g. {day: 0, time: "07:00"}; Monday = 0, site time
    "email": None,                  # {host, port, from, to: [..], user_env, password_env, tls: starttls|ssl|none}
    "webhook": None,                # {url_env, format: teams|json}
}
MAX_LINES = 25
QUIET_S = 6 * 3600.0       # a load warning that clears and returns within this is the same warning
RELEASE_GRACE_S = 600.0   # an automatic release this late is worth a message


class NotifyError(Exception):
    pass


def settings(cfg) -> dict:
    return {**DEFAULTS, **{k: v for k, v in dict(cfg.data.get("notify") or {}).items() if v is not None}}


def validate(cfg) -> str | None:
    """A sentence about what is wrong with the notify: section, or None."""
    n = cfg.data.get("notify") or {}
    if not isinstance(n, dict):
        return "notify must be a mapping"
    unknown = set(n) - set(DEFAULTS)
    if unknown:
        return f"notify has unknown settings: {', '.join(sorted(unknown))}"
    if not n.get("enabled"):
        return None
    mail, hook, week = n.get("email"), n.get("webhook"), n.get("weekly_report")
    if not mail and not hook:
        return "notify is enabled but has neither email nor webhook"
    if mail:
        if not isinstance(mail, dict) or not all(mail.get(k) for k in ("host", "from", "to")):
            return "notify.email needs host, from and to"
        if "password" in mail or "user" in mail:
            return "notify.email: put the login in environment variables and name them with user_env and password_env"
        if str(mail.get("tls", "starttls")) not in ("starttls", "ssl", "none"):
            return "notify.email.tls must be starttls, ssl or none"
        if str(mail.get("tls", "starttls")) == "none" and mail.get("password_env"):
            return "notify.email: a password is only sent over TLS (tls: starttls or ssl)"
    if hook:
        if not isinstance(hook, dict) or not hook.get("url_env"):
            return "notify.webhook needs url_env, the name of the environment variable that holds the URL"
        if "url" in hook:
            return "notify.webhook: the URL is a secret; put it in an environment variable and name it with url_env"
        if str(hook.get("format", "teams")) not in ("teams", "json"):
            return "notify.webhook.format must be teams or json"
    if week is not None and (not isinstance(week, dict) or week.get("day") not in range(7)
                             or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(week.get("time", "")))):
        return 'notify.weekly_report needs day (0 = Monday to 6) and time ("07:00")'
    for key in ("min_interval_min", "alarm_hold_s", "offline_after_min", "override_reminder_h"):
        if key in n and n[key] is not None and (isinstance(n[key], bool) or not isinstance(n[key], (int, float)) or n[key] < 0):
            return f"notify.{key} must be a number, 0 or more"
    return None


# ---------------------------------------------------------------- what to say
def _state(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT value FROM meta WHERE key='notify_state'").fetchone()
    return db.jl(row["value"]) if row else None


def _save(conn: sqlite3.Connection, state: dict) -> None:
    conn.execute("INSERT INTO meta(key, value) VALUES ('notify_state', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (db.jd(state),))


def _tz(cfg):
    from .trendlog import site_tz

    return site_tz(cfg)


def collect(conn: sqlite3.Connection, cfg, state: dict | None, now: float) -> tuple[list[str], dict]:
    """(lines to send, the state to store once they are sent). state None = first run: note everything, say nothing."""
    from . import health, rootcause

    n = settings(cfg)
    first = state is None
    old = state or {}
    new = dict(old)
    lines: list[str] = []
    st = conn.execute("SELECT * FROM poller_status WHERE id=1").fetchone()
    online = bool(st and st["device_online"])

    # ---- the station itself
    if online:
        if old.get("offline_told"):
            lines.append(f"The station answers again (it was offline from {_when(old.get('offline_since'), cfg)}).")
        new.update(offline_since=None, offline_told=False)
    else:
        since = old.get("offline_since") or now
        new["offline_since"] = since
        if not old.get("offline_told") and now - since >= 60 * float(n["offline_after_min"]):
            lines.append(f"The station has not answered since {_when(since, cfg)}"
                         + (f": {st['last_error']}" if st and st["last_error"] else "."))
            new["offline_told"] = True

    # ---- alarms, by likely cause. While the station is offline nothing is known, so nothing is claimed.
    told = set(old.get("alarms") or [])
    rows = rootcause.merge(rootcause.active_rows(conn))
    live = {r["id"] for r in rows}
    if first:
        new["alarms"] = sorted(live)
    elif online:
        fresh = {r["id"]: r for r in rows if r["id"] not in told and now - r["start_ts"] >= float(n["alarm_hold_s"])}
        if fresh:
            names = {r["name"] for r in fresh.values()}
            for g in rootcause.group(conn, rows, now):
                hit = [p for p in g["points"] if p in names]
                if not hit:
                    continue
                if g["kind"] == "unexplained":
                    for r in fresh.values():
                        if r["name"] in hit:
                            v = "" if r["start_value"] is None else f", {r['start_value']:g} at the start"
                            lines.append(f"{r['name']}: {r.get('event_state') or r['kind']}{v}, since {_when(r['start_ts'], cfg)}.")
                else:
                    lines.append(f"{g['cause']} ({len(hit)} new alarm{'s' if len(hit) != 1 else ''}, "
                                 f"since {_when(min(r['start_ts'] for r in fresh.values() if r['name'] in hit), cfg)})")
        new["alarms"] = sorted((told & live) | set(fresh))

    # ---- station load
    load = {w["what"]: w for w in health.assess(conn, cfg, now)} if online else {}
    if online:
        said = {k: v for k, v in dict(old.get("health") or {}).items() if now - v["ts"] < QUIET_S}
        for what, w in load.items():
            level = said.get(what, {}).get("level")
            if not first and level not in (w["level"], "critical"):
                lines.append(w["message"])
            said[what] = {"level": "critical" if level == "critical" else w["level"], "ts": now}
        new["health"] = said

    # ---- overrides left in place
    every = float(n["override_reminder_h"]) * 3600
    seen = dict(old.get("overrides") or {})
    keep = {}
    for o in conn.execute("SELECT o.*, p.name FROM active_overrides o JOIN points p ON p.id=o.point_id ORDER BY o.set_ts"):
        key = f"{o['point_id']}:{o['set_ts']:.0f}"
        last = seen.get(key, o["set_ts"])
        if every and now - last >= every and not (o["release_ts"] and o["release_ts"] > now):
            if not first:
                lines.append(f"Override still in place: {o['name']} at {o['value']:g}, set {_when(o['set_ts'], cfg)} ({o['reason']}).")
            last = now
        keep[key] = last
        if o["release_ts"] and now - o["release_ts"] > RELEASE_GRACE_S:
            if not first and f"late:{key}" not in seen:
                lines.append(f"Override past its time limit: {o['name']} at {o['value']:g} should have been released at "
                             f"{_when(o['release_ts'], cfg)} but could not be released. Release it by hand, or look in the audit log for why.")
            keep[f"late:{key}"] = now
    new["overrides"] = keep
    return lines[:MAX_LINES] + ([f"... and {len(lines) - MAX_LINES} more."] if len(lines) > MAX_LINES else []), new


def _when(ts, cfg) -> str:
    return datetime.fromtimestamp(ts, _tz(cfg)).strftime("%b %d %H:%M") if ts else "an unknown time"


def weekly_due(cfg, state: dict | None, now: float) -> str | None:
    """The key of the weekly report to send now, or None."""
    week = settings(cfg)["weekly_report"]
    if not week or state is None:
        return None
    local = datetime.fromtimestamp(now, _tz(cfg))
    h, m = (int(x) for x in str(week["time"]).split(":"))
    key = local.strftime("%Y-%m-%d")
    due = local.weekday() == int(week["day"]) and (local.hour, local.minute) >= (h, m)
    return key if due and state.get("weekly") != key else None


# ---------------------------------------------------------------- sending
def _email(mail: dict, subject: str, text: str) -> None:
    msg = EmailMessage()
    to = mail["to"] if isinstance(mail["to"], list) else [mail["to"]]
    msg["Subject"], msg["From"], msg["To"] = subject.replace("\n", " "), str(mail["from"]), ", ".join(str(t) for t in to)
    msg.set_content(text)
    tls = str(mail.get("tls", "starttls"))
    port = int(mail.get("port") or {"starttls": 587, "ssl": 465, "none": 25}[tls])
    ctx = ssl.create_default_context()
    user = _env(mail.get("user_env")) if mail.get("user_env") else None
    server = smtplib.SMTP_SSL(mail["host"], port, timeout=20, context=ctx) if tls == "ssl" else smtplib.SMTP(mail["host"], port, timeout=20)
    with server:
        if tls == "starttls":
            server.starttls(context=ctx)
        if user:
            server.login(user, _env(mail.get("password_env")))
        server.send_message(msg)


def _env(name: str | None) -> str:
    value = os.environ.get(str(name or ""), "")
    if not value:
        raise NotifyError(f"environment variable {name} is not set where the poller runs")
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _webhook(hook: dict, subject: str, text: str, station: str) -> None:
    url = _env(hook.get("url_env"))
    try:
        parts = urlsplit(url)
    except ValueError:
        raise NotifyError("the webhook URL is not a valid address") from None
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")):
        raise NotifyError("the webhook URL must start with https://")
    if str(hook.get("format", "teams")) == "teams":
        blocks = [{"type": "TextBlock", "text": subject, "weight": "Bolder", "size": "Medium", "wrap": True}]
        blocks += [{"type": "TextBlock", "text": p, "wrap": True} for p in _paragraphs(text)]
        body: dict = {"type": "message", "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None,
            "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard", "version": "1.4",
                        "body": blocks}}]}
    else:
        body = {"station": station, "subject": subject, "text": text}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=20) as r:
            r.read(1000)
    except urllib.error.HTTPError as exc:     # never put the URL in a message or a log: it is the secret
        raise NotifyError(f"the webhook answered HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise NotifyError(f"the webhook could not be reached ({exc.reason})") from None
    except (http.client.InvalidURL, ValueError):
        raise NotifyError("the webhook URL is not a valid address") from None
    except http.client.HTTPException as exc:
        raise NotifyError(f"the webhook gave no proper answer ({type(exc).__name__})") from None


def _paragraphs(text: str, limit: int = 12000) -> list[str]:
    """Card text blocks: Teams refuses very large cards, and does not draw Markdown tables."""
    out, size = [], 0
    for p in (x.strip() for x in text.split("\n")):
        if not p or p.startswith(("|---", "_Generated")):
            continue
        if p.startswith("|"):
            p = " · ".join(c.strip() for c in p.strip("|").split("|"))
        p = f"**{p.lstrip('# ')}**" if p.startswith("#") else p
        size += len(p)
        if size > limit:
            out.append("The rest is in the saved report.")
            break
        out.append(p)
    return out


def send(cfg, subject: str, text: str) -> list[str]:
    """Send on every channel. Returns what went wrong; raises only when nothing got through."""
    n, problems, sent = settings(cfg), [], 0
    for name, conf, fn in (("email", n["email"], lambda c: _email(c, subject, text)),
                           ("webhook", n["webhook"], lambda c: _webhook(c, subject, text, cfg.station))):
        if not conf:
            continue
        try:
            fn(conf)
            sent += 1
        except (NotifyError, OSError, smtplib.SMTPException, ValueError) as exc:
            problems.append(f"{name}: {exc}")
    if not sent:
        raise NotifyError("; ".join(problems) or "no channel is set up")
    return problems


def tick(cfg, now: float | None = None) -> str:
    """One pass, called by the poller every half minute. Returns what it did, for the log."""
    now = now or db.now()
    n = settings(cfg)
    with closing(db.connect(cfg.db_path)) as conn:
        state = _state(conn)
        lines, new = collect(conn, cfg, state, now)
        week = weekly_due(cfg, state, now)
        if state is None:
            new.setdefault("last_sent", 0)
            new["weekly"] = datetime.fromtimestamp(now, _tz(cfg)).strftime("%Y-%m-%d")   # the first report is next week's
            _save(conn, new)
            return "baseline"
        if now < float(state.get("retry_after") or 0):
            return "waiting to retry"
        did = []
        site = cfg["site"]["name"]
        # when the outage began has to outlive a message that is held back or fails, for the one that says it is over
        began = state.get("offline_since") if state.get("offline_told") else new.get("offline_since")
        try:
            if lines:
                if now - float(state.get("last_sent") or 0) < 60 * float(n["min_interval_min"]):
                    lines = []      # held back, state unchanged: the next message carries them
                    new = {**state, "offline_since": began}
                else:
                    problems = send(cfg, f"{site}: {lines[0][:90]}" if len(lines) == 1 else f"{site}: {len(lines)} things need a look",
                                    "\n\n".join(lines) + f"\n\nSent by niagara-mcp for station {cfg.station}.")
                    new["last_sent"] = now
                    _save(conn, new)    # whatever happens to the report below, this has been said
                    did.append(f"sent {len(lines)} line(s)" + (f", with problems: {'; '.join(problems)}" if problems else ""))
                    db.audit(conn, "notification", actor="poller", obj=f"{len(lines)} line(s)", result="sent")
            if week:
                from . import report

                try:
                    md, _path = report.run_for(cfg, 7.0)
                except Exception as exc:  # noqa: BLE001 - it must not stop, or repeat, the other messages
                    log.exception("The weekly report could not be built")
                    raise NotifyError(f"the weekly report could not be built ({exc})") from None
                send(cfg, f"{site}: weekly building report", md)
                new["weekly"] = week
                did.append("sent the weekly report")
                db.audit(conn, "notification", actor="poller", obj="weekly report", result="sent")
            new["retry_after"], new["failures"] = 0, 0
        except NotifyError as exc:
            fails = int(state.get("failures") or 0) + 1
            kept = new if "last_sent" in new and new["last_sent"] == now else state     # the digest went, the report did not
            new = {**kept, "offline_since": new.get("offline_since") if kept is new else began, "failures": fails,
                   "retry_after": now + min(3600, 60 * 2 ** min(fails, 6))}
            did.append(f"could not send: {exc}")
        _save(conn, new)
        return "; ".join(did)


def main() -> int:
    from .config import load_stations

    ap = argparse.ArgumentParser(description="niagara-mcp notifications")
    ap.add_argument("--config", help="path to config.yaml")
    ap.add_argument("--test", action="store_true", help="send a test message on every channel")
    ap.add_argument("--dry-run", action="store_true", help="print what would be sent now")
    args = ap.parse_args()
    if not args.test and not args.dry_run:
        ap.print_help()
        return 2
    bad = 0
    for cfg in load_stations(args.config).values():
        if not settings(cfg)["enabled"]:
            print(f"{cfg.station}: notifications are off (notify.enabled)")
            continue
        if args.dry_run:
            with closing(db.connect(cfg.db_path)) as conn:
                db.init(conn, cfg)
                lines, _ = collect(conn, cfg, _state(conn), db.now())
            print(f"{cfg.station}: " + ("\n  ".join(["would send:"] + lines) if lines else "nothing to send"))
            continue
        try:
            problems = send(cfg, f"{cfg['site']['name']}: test message", "Notifications from niagara-mcp work.")
            print(f"{cfg.station}: sent" + (f", but {'; '.join(problems)}" if problems else ""))
            bad += bool(problems)
        except NotifyError as exc:
            print(f"{cfg.station}: FAILED: {exc}")
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

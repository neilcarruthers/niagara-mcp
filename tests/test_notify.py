"""Offline checks of notifications: what is said, when, and that a failed send loses nothing. Everything is sent to
servers this test starts on 127.0.0.1.

    python tests/test_notify.py
"""

from __future__ import annotations

import http.server
import json
import os
import socketserver
import sys
import threading

import bench_db as bench

from niagara_mcp import db, health, notify, report

FAILS: list[str] = []
NOW = bench.END


def check(ok, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail[:900]}]" if detail and not ok else ""), flush=True)
    if not ok:
        FAILS.append(name)


posts: list[dict] = []
mails: list[str] = []
code = [202]


class Hook(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(code[0])
        if code[0] == 302:
            self.send_header("Location", "http://127.0.0.1:1/")
        self.end_headers()

    def log_message(self, *a):
        pass


class Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        def say(x):
            self.wfile.write(x.encode() + b"\r\n")
        say("220 test")
        while line := self.rfile.readline().decode().strip():
            if line.upper() == "DATA":
                say("354 go")
                body = []
                while (x := self.rfile.readline().decode()) != ".\r\n":
                    body.append(x)
                mails.append("".join(body))
            say("221 bye" if line.upper() == "QUIT" else "250 ok")


hook = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hook)
smtp = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Smtp)
for s in (hook, smtp):
    threading.Thread(target=s.serve_forever, daemon=True).start()
os.environ["TEST_HOOK"] = f"http://127.0.0.1:{hook.server_address[1]}/secret-path"
ON = {"enabled": True, "webhook": {"url_env": "TEST_HOOK"},
      "email": {"host": "127.0.0.1", "port": smtp.server_address[1], "from": "bas@example.com", "to": ["tech@example.com"], "tls": "none"}}

print("Settings")
conn, cfg, _st = bench.build(days=0.3)
for bad, why in (({"enabled": True}, "neither"), ({"enabled": True, "email": {"host": "h"}}, "needs host"),
                 ({"enabled": True, "webhook": {"url_env": "X", "url": "https://x"}}, "secret"),
                 ({"enabled": True, "email": {**ON["email"], "password": "x"}}, "environment"),
                 ({"enabled": True, "email": {**ON["email"], "password_env": "X"}}, "TLS"), ({"enabeld": True}, "unknown"),
                 ({**ON, "weekly_report": {"day": 7, "time": "07:00"}}, "weekly_report"), ({**ON, "min_interval_min": "x"}, "number")):
    cfg.data["notify"] = bad
    check(why in (notify.validate(cfg) or ""), f"refused: {why}", str(notify.validate(cfg)))
cfg.data["notify"] = ON
check(notify.validate(cfg) is None, "a good section passes")

print("What is sent")
conn.execute("UPDATE poller_status SET device_online=1, heartbeat_ts=?", (NOW,))
pid = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM points")}


def alarm(name, start, state="high-limit", kind="in-alarm"):
    conn.execute("INSERT INTO alarms(point_id, kind, start_ts, start_value, event_state) VALUES (?,?,?,?,?)", (pid[name], kind, start, 31.0, state))


alarm("RTU2_ZNT", NOW - 9000)
check(notify.tick(cfg, NOW) == "baseline" and not posts, "the first pass notes what is already wrong and sends nothing")
check(notify.tick(cfg, NOW + 30) == "" and not posts, "nothing new, nothing sent")
alarm("VAV1_02_ZNT", NOW + 40)
check(notify.tick(cfg, NOW + 60) == "" and not posts, "a new alarm is held until it has lasted")
code[0] = 500
conn.execute("UPDATE poller_status SET device_online=1")
cfg.data["notify"] = {**ON, "email": None}
out = notify.tick(cfg, NOW + 200)
check("could not send" in out and "500" in out and "secret-path" not in out, "a failed send is reported without the URL", out)
check(notify.tick(cfg, NOW + 210) == "waiting to retry", "and not hammered")
code[0] = 202
posts.clear()
cfg.data["notify"] = ON
out = notify.tick(cfg, NOW + 400)
card = json.dumps(posts[0]) if posts else ""
check(len(posts) == 1 and "VAV1_02_ZNT" in card and "RTU2_ZNT" not in card and "AdaptiveCard" in card, "the next pass carries it, once, as a Teams card", out + card)
check(len(mails) == 1 and "VAV1_02_ZNT" in mails[0] and "To: tech@example.com" in mails[0], "and by email", str(mails))
for name in [n for n in pid if n.startswith("VAV1_04")]:
    alarm(name, NOW + 450, "fault", "fault")
    alarm(name, NOW + 450, "fault")
check(notify.tick(cfg, NOW + 700) == "" and len(posts) == 1, "a second message waits for the interval")
notify.tick(cfg, NOW + 1400)
text = json.dumps(posts[-1])
check(len(posts) == 2 and "lost the controller" in text and "9 new alarms" in text and text.count("9 new alarms") == 1, "a lost controller is one line", text)
conn.execute("UPDATE poller_status SET device_online=0, last_error='No response'")
notify.tick(cfg, NOW + 3000)
check(len(posts) == 2, "a short outage is not reported")
notify.tick(cfg, NOW + 3700)
check(len(posts) == 3 and "has not answered since" in json.dumps(posts[-1]), "a long one is", str(posts[-1])[:500])
conn.execute("UPDATE poller_status SET device_online=1, last_error=NULL")
notify.tick(cfg, NOW + 5000)
check(len(posts) == 4 and "answers again" in json.dumps(posts[-1]), "and so is the return")
conn.execute("INSERT INTO active_overrides(point_id, value, priority, reason, set_ts) VALUES (?,?,8,'testing',?)", (pid["AHU1_SAT_SP"], 15.0, NOW))
notify.tick(cfg, NOW + 86400 + 60)
check(len(posts) == 5 and "Override still in place: AHU1_SAT_SP" in json.dumps(posts[-1]), "an override left a day is mentioned", str(posts[-1])[:500])
notify.tick(cfg, NOW + 86400 + 5000)
check(len(posts) == 5, "but not every time")

print("Weekly report")
cfg.data["notify"] = {**ON, "weekly_report": {"day": 2, "time": "07:00"}}   # NOW is a Tuesday, 13:00
out = notify.tick(cfg, NOW + 86400 + 6000)
check("weekly report" in out and "Building health report" in mails[-1], "sent on its day, after its time", out)
n = len(posts)
notify.tick(cfg, NOW + 86400 + 9000)
check(len(posts) == n, "once")

def broken(*a):
    raise RuntimeError("no disk space")


real = report.run_for
report.run_for = broken
cfg.data["notify"] = {**ON, "weekly_report": {"day": 2, "time": "07:00"}}
week2 = NOW + 8 * 86400
alarm("VAV1_01_ZNT", week2 - 3000)
n = len(posts)
outs = [notify.tick(cfg, week2 + 30 * i) for i in range(4)]
check(len(posts) == n + 1 and "no disk space" in outs[0], "a report that cannot be built does not repeat the alarm message", str(outs))
report.run_for = real
cfg.data["notify"] = ON

print("Back online inside the interval")
t = NOW + 20 * 86400
notify.tick(cfg, t - 5000)     # the daily override reminder goes first
conn.execute("UPDATE poller_status SET device_online=0")
notify.tick(cfg, t)
notify.tick(cfg, t + 700)
conn.execute("UPDATE poller_status SET device_online=1")
notify.tick(cfg, t + 800)
notify.tick(cfg, t + 1700)
check("answers again" in json.dumps(posts[-1]) and "unknown time" not in json.dumps(posts[-1]), "a return that has to wait still says since when", str(posts[-1])[:500])

print("Station load")
levels = iter([True, False, True, False, True])
real_assess = health.assess
hot = [{"level": "warning", "what": "cpu", "value": 81, "limit": 80, "message": "Station CPU is around 81%"}]
n = len(posts)
for i, high in enumerate(levels):
    health.assess = lambda *a, high=high: hot if high else []
    notify.tick(cfg, t + 4000 + 1800 * i)
check(len(posts) == n + 1, "CPU hovering at the limit is one message, not one each time", f"{len(posts) - n}")
health.assess = real_assess

print("Overrides past their time limit")
conn.execute("UPDATE active_overrides SET release_ts=?", (t + 20000,))
n = len(posts)
notify.tick(cfg, t + 20300)
check(len(posts) == n, "nothing while the release may still be under way")
notify.tick(cfg, t + 21000)
notify.tick(cfg, t + 23000)
check(len(posts) == n + 1 and "could not be released" in json.dumps(posts[-1]), "a release that keeps failing is reported, once", str(posts[-1])[:500])

print("Webhook rules")
cfg.data["notify"] = {**ON, "email": None}
os.environ["TEST_HOOK"] = "https://bad host/secret-path"
try:
    notify.send(cfg, "s", "t")
    got = "sent"
except notify.NotifyError as exc:
    got = str(exc)
except Exception as exc:
    got = f"{type(exc).__name__}: {exc} (not handled)"
check("not a valid" in got and "secret-path" not in got, "a mistyped URL is refused without showing it", got)
os.environ["TEST_HOOK"] = "http://example.com/x"
cfg.data["notify"] = {**ON, "email": None}
for want, setup in (("https", None), ("302", 302)):
    if setup:
        os.environ["TEST_HOOK"] = f"http://127.0.0.1:{hook.server_address[1]}/x"
        code[0] = setup
    try:
        notify.send(cfg, "s", "t")
        got = "sent"
    except notify.NotifyError as exc:
        got = str(exc)
    check(want in got, "plain http is refused" if want == "https" else "a redirect is not followed", got)
del os.environ["TEST_HOOK"]
try:
    notify.send(cfg, "s", "t")
    got = ""
except notify.NotifyError as exc:
    got = str(exc)
check("TEST_HOOK is not set" in got, "a missing secret is named", got)
check(db.jl(conn.execute("SELECT value FROM meta WHERE key='notify_state'").fetchone()["value"]).get("alarms"), "state is kept in the database")

print("\nALL PASSED" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)

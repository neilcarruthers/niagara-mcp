"""Checks for the vendor bolt-on framework: detection, config, importers, comparison,
vendor-neutral checks, guides and the read-only HTTP client. No network beyond localhost.

    python tests/test_vendors.py
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import vendor_common  # noqa: E402
import vendors  # noqa: E402
from config import DEFAULTS, Config, ConfigError, _deep_merge, validate  # noqa: E402
from vendors import importers as vi  # noqa: E402
from vendors.base import ApiError, CheckContext, HealthPoint, HttpApi, ProductLine, VendorProfile  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def tmp() -> Path:
    return Path(tempfile.mkdtemp(prefix="vendors_"))


def cfg_with(**data) -> Config:
    return Config(_deep_merge(DEFAULTS, data), ROOT / "config.yaml")


# ------------------------------------------------------------------ registry and detection
def t_registry() -> None:
    print("registry and detection")
    reg = vendors.registry()
    check(isinstance(reg, dict), "registry loads")
    for pid, prof in reg.items():
        check(prof.id == pid and prof.name, f"{pid}: id and name")
        for pl in prof.product_lines:
            check(pl.status in ("VERIFIED", "LIKELY", "UNVERIFIED"), f"{pid}/{pl.key}: status is valid", pl.status)
        for hp in prof.health:
            check(hp.status in ("VERIFIED", "LIKELY", "UNVERIFIED"), f"{pid}/{hp.key}: health status valid")
        for a in prof.api_actions:
            check(a.status in ("VERIFIED", "LIKELY", "UNVERIFIED"), f"{pid}/{a.name}: api status valid")
        check(bool(prof.sources), f"{pid}: lists its sources")
    ids_seen: dict[int, str] = {}
    for prof in reg.values():
        for v in prof.vendor_ids:
            check(v not in ids_seen, f"vendor id {v} claimed once", f"{ids_seen.get(v)} and {prof.id}")
            ids_seen[v] = prof.id

    class Demo(VendorProfile):
        id, name = "demo", "Demo Controls"
        vendor_ids = (9999,)
        vendor_name_re = r"demo\s*controls"
        product_lines = (ProductLine("dx", "Demo DX", model_re=r"^DX-\d+", status="VERIFIED"),)
        sources = ("test",)

    d = Demo()
    s, why, line = d.match({"vendor_id": 9999, "model": "DX-100"})
    check(s >= 0.9 and line is not None and "9999" in why, "vendor id match with product line", why)
    s, why, _ = d.match({"vendor": "Demo Controls Inc."})
    check(0.8 <= s < 0.9, "vendor name match", why)
    s, why, _ = d.match({"model": "DX-7"})
    check(abs(s - 0.6) < 1e-9, "model-only match is weaker", str(s))
    s, _, _ = d.match({"vendor": "Other", "vendor_id": 5})
    check(s == 0, "no match")


def t_config() -> None:
    print("config")
    validate(cfg_with())
    check(True, "default vendors.enabled=auto is valid")
    for bad, why in (({"enabled": "nosuch"}, "unknown id"), ({"enabled": 5}, "wrong type"),
                     ({"nosuch": {}}, "unknown vendor section")):
        try:
            validate(cfg_with(vendors=bad))
            check(False, f"refused: {why}")
        except ConfigError:
            check(True, f"refused: {why}")
    ids = vendors.ids()
    if ids:
        vid = ids[0]
        try:
            validate(cfg_with(vendors={vid: {"api": {"url": "https://x", "password": "hunter2"}}}))
            check(False, "password in config.yaml refused")
        except ConfigError as exc:
            check("environment variable" in str(exc), "password in config.yaml refused", str(exc))
        try:
            validate(cfg_with(vendors={vid: {"api": {"url": "ftp://x"}}}))
            check(False, "non-http url refused")
        except ConfigError:
            check(True, "non-http url refused")
        validate(cfg_with(vendors={"enabled": [vid], vid: {"api": {"url": "https://10.0.0.5", "user_env": "U"}}}))
        check(True, "explicit list with api settings is valid")
    check(vendors.active(cfg_with(vendors={"enabled": "none"}), {"vendor_id": 1}) == [], "none: nothing active")


# ------------------------------------------------------------------ importers
EDE = """#Engineering-Data-Exchange - B.I.G.-EU
PROJECT_NAME;Test Project
VERSION_OF_REFERENCEFILE;3
TIMESTAMP_OF_LAST_CHANGE;2026-12-06
AUTHOR_OF_LAST_CHANGE;test
VERSION_OF_LAYOUT;2.3
#mandatory;mandatory;mandatory;mandatory;mandatory;optional;optional;optional;optional;optional;optional;optional;optional;optional;optional;optional
# keyname;device obj.-instance;object-name;object-type;object-instance;description;present-value-default;min-present-value;max-present-value;settable;supports COV;hi-limit;low-limit;state-text-reference;unit-code;vendor-specific-address
DEV1;1001;SimJACE;8;1001;device;;;;;;;;;;
SAT;1001;AHU1_SAT;0;1;Supply air temp;;;;N;Y;;;;62;
SATSP;1001;AHU1_SAT_SP;2;3;Supply air setpoint;13;10;20;Y;Y;;;;62;
FAN;1001;AHU1_SF_Cmd;4;1;Supply fan;;;;Y;N;;;;95;
OTHER;2002;VAV2_ZnT;0;1;Zone temp other device;;;;N;Y;;;;62;
"""


def t_ede() -> None:
    print("EDE importer")
    d = tmp()
    p = d / "export.csv"
    p.write_text(EDE, encoding="utf-8")
    res = vi.load(p)
    check(res.format == "ede", "EDE recognised from its content", res.format)
    names = [x.name for x in res.points]
    check(names == ["AHU1_SAT", "AHU1_SAT_SP", "AHU1_SF_Cmd", "VAV2_ZnT"], "objects read, device row left out", str(names))
    sat = res.points[0]
    check(sat.object_type == "analog-input" and sat.instance == 1 and sat.device_instance == 1001, "type/instance/device")
    check(sat.units == "degrees-celsius", "unit code 62 -> degrees-celsius", sat.units)
    check(res.points[1].settable is True and res.points[0].settable is False, "settable column")
    check(res.points[1].extra.get("present-value-default") == "13", "extra columns kept")
    check(res.meta.get("project_name") == "Test Project", "header metadata", str(res.meta))
    # no header line at all
    p2 = d / "bare.ede"
    p2.write_text("SAT;1001;AHU1_SAT;0;1;x;;;;N;Y;;;;62;\n", encoding="utf-8")
    res2 = vi.load(p2)
    check(res2.format == "ede" and res2.points and res2.points[0].name == "AHU1_SAT", "headerless EDE by extension")
    p3 = d / "cp.csv"
    p3.write_bytes(EDE.replace("Supply air temp", "Température d'air").encode("cp1252"))
    check(vi.load(p3).points[0].description.startswith("Temp"), "cp1252 file decodes")


def t_csv_xlsx() -> None:
    print("CSV / Excel importer")
    d = tmp()
    p = d / "points.csv"
    p.write_text("Project: X\n\nPoint Name,Object ID,Description,Units,Writable,I/O\n"
                 "AHU1_SAT,AI:1,Supply air,°C,no,UI1\nAHU1_SAT_SP,AV 3,SP,degC,yes,\nVAV_Flow,analogValue,,cfm,,\n",
                 encoding="utf-8")
    res = vi.load(p)
    check(res.format == "csv" and len(res.points) == 3, "CSV with a title row before the header", str(len(res.points)))
    check((res.points[0].object_type, res.points[0].instance) == ("analog-input", 1), "combined object id AI:1")
    check((res.points[1].object_type, res.points[1].instance) == ("analog-value", 3), "combined object id 'AV 3'")
    check(res.points[0].extra.get("io") == "UI1" and res.points[1].settable is True, "io and writable columns")
    check(any("VAV_Flow" in w for w in res.warnings), "row without an instance is warned", str(res.warnings))
    p2 = d / "semi.csv"
    p2.write_text("Object Name;Object Type;Object Instance;Device Instance\nZnT;Analog Input;7;5001\n", encoding="utf-8")
    r2 = vi.load(p2)
    check(r2.points[0].object_type == "analog-input" and r2.points[0].device_instance == 5001, "';' CSV, spelled-out type")
    p3 = d / "nohdr.csv"
    p3.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    check(not vi.load(p3).points and vi.load(p3).warnings, "no usable header: nothing, with a reason")
    try:
        import openpyxl
    except ImportError:
        check(False, "openpyxl installed (requirements.txt)")
        return
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cover"
    ws.append(["Job 123"])
    ws2 = wb.create_sheet("IO List")
    ws2.append(["Controller", "Object Name", "Object Type", "Instance", "Units"])
    ws2.append(["AHU-1", "AHU1_MAT", "AI", 4, "degrees-celsius"])
    ws2.append(["AHU-1", "AHU1_OAD", "AO", 1.0, "percent"])
    x = d / "io.xlsx"
    wb.save(x)
    rx = vi.load(x)
    check(rx.format == "xlsx" and len(rx.points) == 2 and rx.meta.get("sheet") == "IO List", "xlsx: finds the right sheet",
          f"{rx.format} {len(rx.points)} {rx.meta}")
    check(rx.points[1].instance == 1 and rx.points[0].extra.get("equip") == "AHU-1", "xlsx: float instance, equip column")
    check(vi.object_type("48") == "positive-integer-value" and vi.object_type("47") == "octetstring-value"
          and vi.object_type("CharacterStringValue") == "characterstring-value", "object-type numbers match bacpypes3")
    u16 = d / "u16.txt"
    u16.write_bytes("Object Name\tObject Type\tInstance\nZnT\tAI\t3\n".encode("utf-16"))
    r16 = vi.load(u16)
    check(r16.points and r16.points[0].name == "ZnT", "Excel 'Unicode Text' (UTF-16) export reads", str(r16.warnings))
    junk = d / "broken.xlsx"
    junk.write_bytes(b"not a zip")
    try:
        vi.load(junk)
        check(False, "corrupt workbook gives a clean error")
    except ValueError as exc:
        check("could not be read" in str(exc), "corrupt workbook gives a clean error", str(exc))
    bad = d / "x.exe"
    bad.write_text("x")
    for path, why in ((bad, "wrong file type"), (d / "missing.csv", "missing file")):
        try:
            vi.load(path, "ede" if path == bad else "auto")
            check(False, f"refused: {why}")
        except ValueError:
            check(True, f"refused: {why}")


def t_compare() -> None:
    print("points list comparison")
    expected = [
        {"name": "AHU1_SAT", "object_type": "analog-input", "instance": 1, "units": "°C", "settable": 0},
        {"name": "AHU1_SAT_SP", "object_type": "analog-value", "instance": 3, "units": "degrees-celsius", "settable": 1},
        {"name": "AHU1_SF_Cmd", "object_type": "binary-output", "instance": 1, "units": "", "settable": 1},
        {"name": "AHU1_RAT", "object_type": "analog-input", "instance": 2, "units": "degrees-celsius", "settable": 0},
        {"name": "Zone_T", "object_type": None, "instance": None, "units": "", "settable": None},
    ]
    station = [
        {"name": "AHU1_SAT", "object_type": "analog-input", "instance": 1, "units": "degrees-celsius", "commandable": 0},
        {"name": "AHU1_SATSP", "object_type": "analog-value", "instance": 3, "units": "degrees-fahrenheit", "commandable": 1},
        {"name": "AHU1_SF_Cmd", "object_type": "binary-output", "instance": 1, "units": "", "commandable": 0},
        {"name": "Zone_T", "object_type": "analog-value", "instance": 9, "units": "", "commandable": 0},
        {"name": "Extra_Pt", "object_type": "binary-value", "instance": 4, "units": "", "commandable": 0},
    ]
    r = vi.compare(expected, station)
    check(r["matched"] == 4, "matched by object, then by name", str(r["matched"]))
    check(r["counts"]["missing_on_station"] == 1 and "AHU1_RAT" in r["missing_on_station"][0], "missing point")
    check(r["counts"]["not_in_list"] == 1 and "Extra_Pt" in r["not_in_list"][0], "extra point")
    check(any(x.get("expected") == "AHU1_SAT_SP" and x.get("station") == "AHU1_SATSP" for x in r["renamed"]), "renamed")
    check(r["counts"]["units_differ"] == 1 and r["units_differ"][0]["point"] == "AHU1_SATSP", "°C = degrees-celsius; °F differs",
          json.dumps(r["units_differ"]))
    check(r["settable_but_not_commandable"] == ["AHU1_SF_Cmd"], "settable in list but not commandable")
    big = vi.compare([{"name": f"P{i}", "object_type": "analog-value", "instance": i} for i in range(120)], [])
    check(len(big["missing_on_station"]) == 51 and big["counts"]["missing_on_station"] == 120, "long lists are capped")


# ------------------------------------------------------------------ checks and tagging extras
def t_checks() -> None:
    print("vendor-neutral checks and health points")
    pts = [
        {"id": 1, "name": "AHU1_SAT", "object_type": "analog-input", "instance": 1},
        {"id": 2, "name": "AHU1_SF_Cmd", "object_type": "binary-output", "instance": 1},
        {"id": 3, "name": "AV12", "object_type": "analog-value", "instance": 12},
        {"id": 4, "name": "AHU1_SAT", "object_type": "analog-value", "instance": 5},
        {"id": 5, "name": "Sys_CPU", "object_type": "analog-value", "instance": 90},
    ]
    cur = {1: {"value": 12.0, "status_flags": "fault"}, 2: {"value": 1, "status_flags": "overridden,out-of-service"},
           3: {"value": 0, "error": "timeout"}, 5: {"value": 93.0, "status_flags": ""}}
    ctx = CheckContext(points=pts, current=cur, info={}, cfg=None)
    got = {f.check: f for f in vendor_common.run(ctx)}
    for k in ("out_of_service", "overridden_flag", "fault_flag", "read_errors", "duplicate_names", "default_names"):
        check(k in got, f"check {k}")
    check(got["fault_flag"].level == "fault" and got["fault_flag"].points == ["AHU1_SAT"], "fault names the point")

    class H(VendorProfile):
        id, name = "h", "H"
        health = (HealthPoint("cpu", "CPU load", r"^Sys_CPU", warn_above=85, status="VERIFIED"),)

    hs = vendor_common.health(H(), ctx)
    check(any(f.check == "health_cpu" and f.level == "warn" for f in hs), "health point above its limit")
    check(any(f.check == "health_points" for f in hs), "health summary listed")
    d = vendor_common.run(CheckContext(points=[], current={}, info={}, cfg=None))
    check(d == [], "no points, no findings")


def t_tagging_extras() -> None:
    print("tagging extras")

    class T(VendorProfile):
        id, name = "t", "T"
        vendor_ids = (4242,)
        abbrev = {"RmT": ["zone", "air", "temp", "sensor"]}
        equip_rules = ({"pattern": r"^VAV(\d+)\.", "id": "VAV-\\1", "kind": "vav"},)
        exclude = ({"pattern": r"^Diag_", "reason": "controller diagnostic"},)

    saved = vendors._REGISTRY
    vendors._REGISTRY = {"t": T()}
    try:
        x = vendors.tagging_extras(cfg_with(), {"vendor_id": 4242})
        check(x["abbrev"].get("rmt") == ["zone", "air", "temp", "sensor"], "abbrev lower-cased", str(x["abbrev"]))
        check(x["equip_rules"] and x["exclude"], "rules and exclusions passed on")
        check(vendors.tagging_extras(cfg_with(), {"vendor_id": 1}) == {"abbrev": {}, "abbrev_override": {}, "equip_rules": [],
                                                                       "exclude": [], "name_hints": {}},
              "no match: nothing added")
        check(vendors.tagging_extras(cfg_with(vendors={"enabled": "none"}), {"vendor_id": 4242})["abbrev"] == {},
              "disabled: nothing added")
        import tagger

        check(tagger._exclusion(cfg_with(), "Diag_CPU", x["exclude"]) == "controller diagnostic", "exclusion applies")
    finally:
        vendors._REGISTRY = saved


def t_guides() -> None:
    print("guides")
    for pid in vendors.ids():
        secs = vendors.guide_sections(pid)
        check(bool(secs), f"{pid}: guide has sections")
        for title, body in secs.items():
            check(bool(body.strip()), f"{pid}: section {title!r} not empty")
    check(vendors.guide_sections("nosuch") == {}, "missing guide is empty")


# ------------------------------------------------------------------ HTTP client
class _H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        auth = self.headers.get("Authorization", "")
        if self.path.startswith("/secure"):
            want = "Basic " + base64.b64encode(b"tech:pw").decode()
            if auth != want:
                self.send_response(401)
                self.end_headers()
                return
        if self.path.startswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", "http://198.51.100.1/steal")
            self.end_headers()
            return
        if self.path.startswith("/missing"):
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps({"path": self.path, "auth": auth[:6]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        self.send_response(500)
        self.end_headers()


def t_http() -> None:
    print("read-only HTTP client")
    srv = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        api = HttpApi(base, user="tech", password="pw", allow_http=True)
        r = api.get("/secure/points", {"q": "a b", "none": None})
        check(r["path"] == "/secure/points?q=a+b", "GET with params (None dropped)", r["path"])
        try:
            HttpApi(base, user="tech", password="bad", allow_http=True).get("/secure/x")
            check(False, "401 -> auth error")
        except ApiError as exc:
            check(exc.kind == "auth", "401 -> auth error", exc.kind)
        try:
            api.get("/missing")
            check(False, "404 -> not_found")
        except ApiError as exc:
            check(exc.kind == "not_found", "404 -> not_found")
        check(HttpApi(base, token="abc", allow_http=True).get("/x")["auth"] == "Bearer", "bearer token header")
        for kw, why in (({"user": "u", "password": "p"}, "credentials over plain http refused"),
                        ({"token": "t"}, "token over plain http refused")):
            try:
                HttpApi(base, **kw)
                check(False, why)
            except ApiError as exc:
                check(exc.kind == "config" and "https" in exc.message, why)
        try:
            HttpApi(base.replace("http://", "http://u:p@"))
            check(False, "user:password in the url refused")
        except ApiError:
            check(True, "user:password in the url refused")
        try:
            HttpApi(base, user="tech", password="pw", allow_http=True).get("/redirect")
            check(False, "redirects are not followed")
        except ApiError as exc:
            check(exc.kind == "redirect", "redirects are not followed (credentials never re-sent)", exc.kind)
        try:
            HttpApi(base).login_post("/api/rest/v1/protocols/bacnet/local/objects/write-property-multiple", {})
            check(False, "POST outside the login paths refused")
        except ApiError as exc:
            check(exc.kind == "refused", "POST outside the login paths refused")
        try:
            HttpApi(base.replace("http://", "https://"), timeout=3).get("/x")
            check(False, "TLS failure gives the certificate hint")
        except ApiError as exc:
            check(exc.kind == "tls" and "ca_file" in exc.message, "TLS failure gives the certificate hint", exc.message)
        import re as _re

        for mod in (ROOT / "vendors").glob("*.py"):
            if mod.name == "base.py":
                continue
            text = mod.read_text(encoding="utf-8")
            check(not _re.search(r"urllib\.request|urlopen|http\.client|requests\b|\.post\(|\.put\(", text),
                  f"{mod.name}: no HTTP of its own (only HttpApi)")
        check(not hasattr(api, "post") and not hasattr(api, "put"), "client offers GET only")
        try:
            HttpApi("ftp://x")
            check(False, "non-http url refused")
        except ApiError:
            check(True, "non-http url refused")
        try:
            HttpApi("http://127.0.0.1:1", timeout=2).get("/")
            check(False, "connection refused -> network error")
        except ApiError as exc:
            check(exc.kind == "network", "connection refused -> network error")
    finally:
        srv.shutdown()
    os.environ.pop("NO_SUCH_VAR_XYZ", None)
    ids = vendors.ids()
    if ids:
        prof = vendors.registry()[ids[0]]
        try:
            vendors.api_client(cfg_with(), prof)
            check(False, "no api configured -> config error")
        except ApiError as exc:
            check(exc.kind == "config", "no api configured -> config error")
        try:
            vendors.api_client(cfg_with(vendors={prof.id: {"api": {"url": base, "user_env": "NO_SUCH_VAR_XYZ"}}}), prof)
            check(False, "missing env var -> config error")
        except ApiError as exc:
            check("NO_SUCH_VAR_XYZ" in exc.message, "missing env var -> config error")


# ------------------------------------------------------------------ the six bolt-ons
def t_bolt_ons() -> None:
    print("vendor bolt-ons")
    reg = vendors.registry()
    check(set(reg) == {"distech", "honeywell", "isma", "jci", "kmc", "phoenix"}, "six bolt-ons", str(set(reg)))
    want = {"honeywell": 17, "jci": 5, "kmc": 28, "distech": 364, "isma": 826, "phoenix": 226}
    for pid, vid in want.items():
        check(vid in reg[pid].vendor_ids, f"{pid}: vendor ID {vid} (ASHRAE list)")
    check(36 not in {v for p in reg.values() for v in p.vendor_ids}, "nobody claims Tridium (36)")
    det = {
        ("honeywell", "spyder"): {"vendor": "Honeywell", "model": "PVB4024NS"},
        ("honeywell", "irm"): {"vendor_id": 17, "model": "UN-RL1644"},
        ("honeywell", "stryker"): {"vendor_id": 17, "model": "CVB4022AS-VAV1"},
        ("jci", "fx_pc"): {"vendor_id": 5, "model": "FX-PCG2611-0"},
        ("jci", "fx_supervisor"): {"vendor": "Johnson Controls", "model": "FX90"},
        ("kmc", "simplyvav"): {"vendor_id": 28, "model": "BAC-8205"},
        ("kmc", "conquest"): {"vendor_id": 28, "model": "BAC-9311CE"},
        ("kmc", "router"): {"vendor_id": 28, "model": "BAC-5051E"},
        ("distech", "ecb_vav"): {"vendor_id": 364, "model": "ECB-VAVS"},
        ("distech", "ecb"): {"vendor_id": 364, "model": "ECB-203"},
        ("isma", "fcu"): {"vendor_id": 826, "model": "iSMA-B-FCU-HH"},
        ("isma", "io"): {"vendor": "Global Control 5 Sp. z o.o.", "model": "iSMA-B-MIX38"},
        ("isma", "mac36"): {"vendor_id": 36, "vendor": "Tridium", "model": "MAC36PRO"},
        ("phoenix", "ilc_bi"): {"vendor_id": 36, "model": "ILC 2050 BI"},
    }
    for (pid, line), info in det.items():
        d = vendors.detect(info)
        got = (d[0]["id"], d[0]["line"].key if d[0]["line"] else None) if d else None
        check(got == (pid, line), f"detect {info.get('model')} -> {pid}/{line}", str(got))
    check(vendors.detect({"vendor": "Phoenix Controls", "model": "Celeris"}) == [], "Phoenix Controls is not Phoenix Contact")
    check(vendors.detect({"vendor": "Simulated Controls", "model": "FCU-100"}) == [], "a bare 'FCU' model is not iSMA")
    check(vendors.detect({"vendor_id": 36, "vendor": "Tridium", "model": "TITAN"}) == [], "a plain JACE matches no bolt-on")

    def notes(pid, devs):
        return {f.check: f for f in reg[pid].network_notes(devs)}

    n = notes("honeywell", [{"address": "2001:5", "device_instance": 4194302}, {"address": "2001:6", "device_instance": 4194302}])
    check("uncommissioned_irm" in n and len(n["uncommissioned_irm"].points) == 2, "Honeywell: factory instance 4194302")
    n = notes("jci", [{"address": "3:2", "device_instance": 1, "model": "FX-PCG2611"},
                      {"address": "3:130", "device_instance": 2, "model": "FX-PCV1630"},
                      {"address": "3:0", "device_instance": 3, "model": "FX90"},
                      {"address": "3:12", "device_instance": 4, "model": "FX-PCA2611"}])
    check(n.get("reserved_mac") and n["reserved_mac"].points == ["3:2"], "JCI: MAC 2 reserved; the FX90 at 0 is fine")
    check(n.get("dip_128") and n["dip_128"].points == ["3:130"], "JCI: MAC above 127 (DIP 128 left ON)")
    n = notes("kmc", [{"address": "10.0.0.5", "device_instance": 5051, "model": "BAC-5051E"},
                      {"address": "10.0.0.6", "device_instance": 5051, "model": "BAC-5051E"},
                      {"address": "4:1", "device_instance": 9, "model": "BAC-9001"}])
    check(n["router_default_instance"].level == "fault", "KMC: two routers at the factory instance 5051")
    check(n.get("reserved_mac") and n["reserved_mac"].points == ["4:1"], "KMC: controller at MAC 0-2")
    n = notes("distech", [{"address": "5:37", "device_instance": 364037}, {"address": "5:40", "device_instance": 364038}])
    check(n.get("instance_formula") and n["instance_formula"].points == ["5:40 (instance 364038)"],
          "Distech: instance 364000+MAC for a different MAC")
    n = notes("isma", [{"address": "6:41", "device_instance": 826169}, {"address": "6:7", "device_instance": 826009},
                       {"address": "10.0.0.9", "device_instance": 826001}, {"address": "10.0.0.10", "device_instance": 826001}])
    check(n.get("instance_formula") and n["instance_formula"].points == ["6:7 (instance 826009)"],
          "iSMA: slave-mode +128 accepted; a moved MAC is flagged")
    check(n.get("default_instance") and n["default_instance"].level == "warn", "iSMA: two devices at 826001 (warn)")

    pts = [{"id": 1, "name": "WATCHDOG", "object_type": "analog-value", "instance": 1},
           {"id": 2, "name": "UP_TIME", "object_type": "analog-value", "instance": 0}]
    ctx = CheckContext(points=pts, current={1: {"value": 30.0}, 2: {"value": 120.0}}, info={}, cfg=None)
    f = {x.check: x for x in reg["isma"].checks(ctx) + vendor_common.health(reg["isma"], ctx)}
    check("watchdog_armed" in f and "health_uptime" in f, "iSMA: armed watchdog and a recent reboot flagged", str(list(f)))
    ctx = CheckContext(points=[], current={}, info={"device_instance": 4194302}, cfg=None)
    check(any(x.check == "factory_instance" for x in reg["honeywell"].checks(ctx)), "Honeywell: station at 4194302")
    q = reg["honeywell"].line_quirks(reg["honeywell"].product_lines[0])
    check(q["max_apdu"] == 206 and q["priorities"][8], "Spyder line quirks merge with the profile's priorities")
    check(reg["jci"].quirks["priorities"][15] == "scheduling", "JCI priority table")
    check(reg["kmc"].quirks["priorities"][16].startswith("KMC Commander"), "KMC Commander priorities")


class _Pxc(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/_pxc_api/v1.2/auth/auth-token" and body.get("scope") == "variables":
            return self._json(200, {"code": "abc", "expires_in": 600})
        if self.path == "/_pxc_api/v1.2/auth/access-token" and body.get("code") == "abc" and body.get("password") == "pw":
            return self._json(200, {"access_token": "tok123"})
        return self._json(401, {"error": "invalid_grant"})

    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != "Bearer tok123":
            return self._json(401, {})
        return self._json(200, {"apiVersion": "1.2", "variables": [{"path": "Main.SAT", "value": 13.2}],
                                "query": self.path})


def t_api_actions() -> None:
    print("vendor API actions")
    srv = HTTPServer(("127.0.0.1", 0), _Pxc)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        ph = vendors.registry()["phoenix"]
        act = {a.name: a for a in ph.api_actions}["read_variables"]
        r = act.run(HttpApi(base, user="viewer", password="pw", allow_http=True), {"paths": ["Main.SAT"]})
        check(r["variables"][0]["value"] == 13.2 and "pathPrefix=Arp.Plc.Eclr%2F" in r["query"],
              "PLCnext: two-step login, then a bearer-token read", str(r))
        try:
            act.run(HttpApi(base, user="viewer", password="bad", allow_http=True), {"paths": ["Main.SAT"]})
            check(False, "PLCnext: bad password refused")
        except ApiError as exc:
            check(exc.kind == "auth", "PLCnext: bad password refused")
        for bad in ({"paths": []}, {"paths": ["a;b"]}, {"paths": ["A"], "prefix": "x?y"}):
            try:
                act.run(HttpApi(base, user="viewer", password="pw", allow_http=True), bad)
                check(False, f"PLCnext: bad params refused {bad}")
            except ApiError:
                check(True, f"PLCnext: bad params refused {bad}")
        ds = {a.name: a for a in vendors.registry()["distech"].api_actions}
        for bad in ({"object_type": "../x", "instance": 1}, {"object_type": "analog-value", "instance": "1/2"}):
            try:
                ds["object_properties"].run(HttpApi(base), bad)
                check(False, f"ECLYPSE: bad params refused {bad}")
            except ApiError as exc:
                check(exc.kind == "params", f"ECLYPSE: bad params refused {bad}")
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ field tools
def t_fieldtools() -> None:
    print("field tools")
    import fieldtools as ft

    rows = [
        {"id": 1, "name": "AHU1_SAT_SP", "object_type": "analog-value", "units": "degrees-celsius",
         "priority_array": [None] * 7 + [14.0] + [None] * 7 + [13.0], "relinquish_default": 0.0, "out_of_service": False},
        {"id": 2, "name": "EF1_Cmd", "object_type": "binary-output", "units": "",
         "priority_array": [None, 1] + [None] * 14, "relinquish_default": 0, "out_of_service": True},
        {"id": 3, "name": "VAV_Dmpr", "object_type": "analog-output", "units": "percent",
         "priority_array": [None] * 16, "relinquish_default": 0.0, "out_of_service": False},
        {"id": 4, "name": "Odd", "object_type": "analog-value", "units": "", "priority_array": None},
        {"id": 5, "name": "AHU1_Occ", "object_type": "binary-value", "units": "", "priority_array": [None] * 15 + [1],
         "relinquish_default": 0, "out_of_service": False},
        {"id": 6, "name": "Fan_Vendor", "object_type": "binary-value", "units": "", "priority_array": [None] * 9 + [1]
         + [None] * 6, "relinquish_default": 0, "out_of_service": False},
    ]
    r = ft.analyze_overrides(rows, ours={}, our_priority=8,
                             vendor_priorities={16: "schedules (Vendor)", 10: "manual writes (Vendor)"})
    s = r["summary"]
    check(s["in_hand"] == 2 and s["priorities_1_to_7"] == 1 and s["commanded_by_logic"] == 1 and s["out_of_service"] == 1,
          "sweep splits manual, priorities 1-7 and logic", str(s))
    check(r["commanded_by_logic"][0]["point"] == "AHU1_Occ" and {i["point"] for i in r["in_hand"]} ==
          {"AHU1_SAT_SP", "Fan_Vendor"}, "schedule slot is logic; the vendor's manual slot is in hand")
    check(r["priorities_1_to_7"][0]["point"] == "EF1_Cmd" and r["priorities_1_to_7"][0]["in_control"]["meaning"]
          == "Automatic life safety", "priority 2 reported with its ASHRAE meaning")
    sat = next(i for i in r["in_hand"] if i["point"] == "AHU1_SAT_SP")
    check("someone else" in sat.get("placed_by", "") and sat["slots"]["16"] == 13.0, "priority 8 not placed by this tool")
    check(r["suspect_relinquish_defaults"][0]["point"] == "AHU1_SAT_SP", "setpoint relinquishing to 0 flagged")
    check(r["no_priority_array_read"] == ["Odd"], "unread priority array listed")
    r2 = ft.analyze_overrides(rows[:1], ours={1: {"priority": 8}}, our_priority=8)
    check("this tool" in r2["in_hand"][0]["placed_by"], "our own override recognised")
    check(ft.priority_meaning(16, {16: "x"}) == "x" and ft.priority_meaning(9) .startswith("Available"), "meanings")

    devs = [{"address": a, "device_instance": i, "missed": m, "vendor": v} for a, i, m, v in (
        ("2001:3", 1, 0, "A"), ("2001:4", 2, 0, "A"), ("2001:7", 3, 2, "B"), ("2001:130", 4, 0, "B"),
        ("10.0.0.5", 1, 0, "C"), ("10.0.0.6", 9, 0, "C"))]
    n = ft.analyze_network(devs)
    net = {x["network"]: x for x in n["networks"]}
    check(net["2001"]["mac_gaps"][:3] == [5, 6, 7] and net["2001"]["highest_mac"] == 130 and "slave" in net["2001"]["note"],
          "MS/TP gaps, highest MAC, slave-only note", str(net["2001"]))
    check(n["duplicate_instances"][0]["device_instance"] == 1, "duplicate instance across networks")
    moved = ft.analyze_network([{"address": "2001:3", "device_instance": 7, "missed": 3},
                                {"address": "2001:9", "device_instance": 7, "missed": 0}])
    check("duplicate_instances" not in moved and moved["answering"] == 1, "a re-addressed device is not a duplicate")
    check(n["not_answering_now"][0]["address"] == "2001:7", "quiet device listed")
    check(net["IP"]["devices"] == 2 and "macs" not in net["IP"], "IP network has no MAC analysis")

    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("America/Winnipeg")
    winter = _dt(2026, 1, 15, 12, 0, tzinfo=tz)
    summer = _dt(2026, 7, 15, 12, 0, tzinfo=tz)

    def clk(local, shift_s=0.0, **extra):
        t = local.timestamp()
        d = _dt.fromtimestamp(t + shift_s, tz)
        return {"laptop_utc_ts": t, "stamp": (d.year, d.month, d.day, d.hour, d.minute, d.second, 0), **extra}

    a = ft.clock_audit(clk(winter, 2, utc_offset_min=360, dst=False), "America/Winnipeg")
    check(a["findings"] == ["Clock agrees with this computer."], "winter: in step, offset +360, no DST", str(a))
    a = ft.clock_audit(clk(summer, 0, utc_offset_min=360, dst=True), "America/Winnipeg")
    check(a["findings"] == ["Clock agrees with this computer."], "summer: standard offset +360 with DST flag is right", str(a))
    a = ft.clock_audit(clk(summer, 0, utc_offset_min=300, dst=True), "America/Winnipeg")
    check(any("includes daylight time" in f for f in a["findings"]), "summer: offset 300 (DST folded in) flagged")
    a = ft.clock_audit(clk(summer, 0, utc_offset_min=-360, dst=True), "America/Winnipeg")
    check(any("+" not in f and "360" in f for f in a["findings"]) and len(a["findings"]) == 1, "wrong sign flagged")
    a = ft.clock_audit(clk(summer, 3600, dst=False), "America/Winnipeg")
    check(any("one hour" in f for f in a["findings"]) and any("Daylight saving flag" in f for f in a["findings"]),
          "an hour out plus a wrong DST flag", str(a["findings"]))
    a = ft.clock_audit(clk(winter, 600), "America/Winnipeg")
    check(any("5 minutes" in f for f in a["findings"]), "10 minutes of drift")
    a = ft.clock_audit({"laptop_utc_ts": winter.timestamp(), "stamp": (2026, 2, 30, 1, 1, 1, 0)}, "America/Winnipeg")
    check("impossible" in a.get("problem", ""), "impossible date reported")
    check("problem" in ft.clock_audit({"laptop_utc_ts": winter.timestamp()}, "America/Winnipeg"), "no clock reported")

    now = 1_000_000.0
    al = [{"name": "A", "start_ts": now - 100 * i, "end_ts": now - 100 * i + 30, "kind": "in-alarm"} for i in range(1, 9)]
    al += [{"name": n, "start_ts": now - 5000, "end_ts": now - 4000, "kind": "in-alarm"} for n in "BCDEFGHIJ"]
    al += [{"name": "K", "start_ts": now - 7200, "end_ts": None, "kind": "fault"}]
    r = ft.alarm_audit(al, now - 86400, now)
    check(r["top_sources"][0] == {"point": "A", "count": 8}, "top alarm source")
    check(r["cleared_within_60s"][0]["point"] == "A" and r["still_open"][0]["open_hours"] == 2.0, "chatter and open alarms")

    pts = [{"name": "AHU1_SAT", "object_type": "analog-input", "instance": 1, "description": "SAT",
            "units": "degrees-celsius", "commandable": False},
           {"name": "AHU1_SF", "object_type": "binary-output", "instance": 2, "description": "", "units": "",
            "commandable": True},
           {"name": "Sched", "object_type": "schedule", "instance": 1}]
    d = tmp()
    (d / "x.csv").write_text(ft.points_ede(pts, 1001, "Job"), encoding="utf-8")
    back = vi.load(d / "x.csv")
    check(back.format == "ede" and [(p.name, p.object_type, p.instance, p.units, p.settable) for p in back.points] ==
          [("AHU1_SAT", "analog-input", 1, "degrees-celsius", False), ("AHU1_SF", "binary-output", 2, "", True)],
          "EDE export reads back exactly (schedule left out)", str(back.points))
    (d / "y.csv").write_text(ft.points_csv([{**p, "object": "AI:1", "equip": "", "value": 1, "tags": ""} for p in pts[:2]]),
                             encoding="utf-8")
    check(len(vi.load(d / "y.csv").points) == 2, "CSV export reads back")

    before = {"identity": {"device_instance": 1, "firmware": "1.0", "read_ts": 1},
              "points": {"A": {"object": "AV:1", "value": 21.0}, "B": {"object": "BV:1", "value": 1.0},
                         "C": {"object": "AV:2", "value": 5.0, "slots": {"8": 5.0}, "relinquish_default": 0.0}}}
    after = {"identity": {"device_instance": 1, "firmware": "1.1", "read_ts": 2},
             "points": {"A": {"object": "AV:1", "value": 21.0004}, "C": {"object": "AV:2", "value": 5.0, "slots": {},
                                                                         "relinquish_default": 0.0},
                        "D": {"object": "AV:3", "value": 1.0}}}
    r = ft.compare_snapshots(before, after)
    check(r["identity_changed"] == {"firmware": {"before": "1.0", "after": "1.1"}}, "firmware change (read time ignored)")
    check(r["missing_now"] == ["B"] and r["new_points"] == ["D"], "missing and new points")
    check([(x["point"], x["what"]) for x in r["values_changed"]] == [("C", "slots")], "tiny float noise ignored; slot change seen")
    check(ft.compare_snapshots(before, before).get("result", "").startswith("Identical"), "identical snapshots")
    check(ft.parse_address("2001:12") == ("2001", "12") and ft.parse_address("10.1.1.1:47809")[0] == "IP", "addresses")


def t_hints_compat() -> None:
    print("application name hints and compatibility rules")
    from vendors.base import CompatRule, compat_hits, version_tuple

    check(version_tuple("4.14.0.162") == (4, 14, 0, 162) and version_tuple("R1.1.0.0") == (1, 1, 0, 0)
          and version_tuple("v2") == (2,) and version_tuple("") is None, "version parsing")
    rules = (CompatRule("old", "Old firmware", model_re=r"^DX", field="firmware", max_version="2.0", status="VERIFIED"),
             CompatRule("band", "Bad range", min_version="4.10.6", max_version="4.13.2"),)
    hit = {f.check for f in compat_hits(rules, {"model": "DX-1", "firmware": "1.9.9", "software": "4.11"})}
    check(hit == {"compat_old", "compat_band"}, "both rules fire inside their ranges", str(hit))
    check(not compat_hits(rules, {"model": "DX-1", "firmware": "2.0", "software": "4.13.2"}), "upper bounds are exclusive")
    check(not compat_hits(rules, {"model": "QQ", "software": "4.10.5"}), "below the lower bound and other models: nothing")
    check(not compat_hits(rules, {"model": "DX-1"}), "no version reported: nothing")

    check(vendors.hint_key("AV115 S3 Space Temperature") == vendors.hint_key("S3_Space_Temperature") ==
          "s3 space temperature", "names fold spaces, underscores and a leading object id")
    import tagger as _tg

    ab = _tg.load_abbrev(None)
    weak = []
    for prof in vendors.registry().values():
        for line in prof.product_lines:
            for name, text in line.name_hints.items():
                cmd = any(w in text for w in (" sp", "cmd"))
                p = _tg.infer({"name": text, "object_type": "analog-value", "commandable": int(cmd),
                               "units": "", "description": ""}, ab, None)
                if p.confidence < 0.7 or any("nothing in the name" in n or "unrecognised" in n for n in p.notes):
                    weak.append(f"{prof.id}/{line.key}: {name} -> {text!r} ({p.confidence:.2f})")
    check(not weak, f"every vendor hint reads cleanly in the tagger ({sum(len(l.name_hints) for p in vendors.registry().values() for l in p.product_lines)} hints)",
          "; ".join(weak[:8]))
    real = vendors.registry()
    x_irm = vendors.tagging_extras(cfg_with(), {"vendor_id": 17, "model": "UN-RL1644"})
    x_web = vendors.tagging_extras(cfg_with(), {"vendor_id": 17, "model": "WEB-8000"})
    check(x_irm["abbrev_override"].get("hw") == [] and "hw" not in x_web["abbrev_override"],
          "IRM reads 'Hw' as hardware input; a WEBs station keeps 'hw' = hot water")
    x_fx = vendors.tagging_extras(cfg_with(), {"vendor_id": 5, "model": "FX-PCV1630"})
    check(x_fx["abbrev"].get("q") == ["co2"] and x_fx["abbrev"].get("dap"), "JCI CCT suffixes added for JCI stations")
    check(real["jci"].product_lines[0].quirks.get("segmentation") == "window 1", "FX-PC PICS limits")

    class Hinted(VendorProfile):
        id, name = "hinted", "Hinted"
        vendor_ids = (4243,)
        product_lines = (ProductLine("vav", "Demo VAV", r"^DV", name_hints={"SPACE TEMP": "zone air temp",
                                                                           "ACT COOL STPT": "zone air temp cool sp"}),)

    saved = vendors._REGISTRY
    vendors._REGISTRY = {"hinted": Hinted()}
    try:
        x = vendors.tagging_extras(cfg_with(), {"vendor_id": 4243, "model": "DV-1"})
        check(x["name_hints"].get("space temp", ("",))[0] == "zone air temp", "hints keyed by lower-case name")
        check(vendors.tagging_extras(cfg_with(), {"vendor_id": 4243, "model": "OTHER"})["name_hints"] == {},
              "hints only when the product line is detected")
        import sqlite3

        import db
        import tagger

        conn = sqlite3.connect(":memory:", isolation_level=None)
        conn.row_factory = sqlite3.Row
        cfg = cfg_with()
        db.init(conn, cfg)
        conn.execute("INSERT INTO meta(key, value) VALUES ('device_info', ?)",
                     (json.dumps({"vendor_id": 4243, "model": "DV-1"}),))
        conn.execute("INSERT INTO points(object_type, instance, name, units, commandable) VALUES "
                     "('analog-value', 1, 'SPACE TEMP', 'degrees-celsius', 0), "
                     "('analog-value', 3, 'ACT COOL STPT', 'degrees-celsius', 1)")
        tagger.run(conn, cfg)
        rows = {r["name"]: r for r in conn.execute("SELECT name, tags, review_reason, proposed FROM points")}
        def tags_of(r):
            t = json.loads(r["tags"] or "{}")
            return set(t) if t else set((json.loads(r["proposed"] or "{}")).get("tags", {}))

        t1 = tags_of(rows["SPACE TEMP"])
        check({"zone", "air", "temp", "sensor"} <= t1, "known name tagged from its hint", str(t1))
        t2 = tags_of(rows["ACT COOL STPT"])
        check("known application point" in (rows["SPACE TEMP"]["review_reason"] or "") or bool(
            json.loads(rows["SPACE TEMP"]["tags"] or "{}")), "the hint is named in the review notes")
        check({"zone", "air", "temp", "sp"} <= t2, "setpoint hint tagged", str(t2))
    finally:
        vendors._REGISTRY = saved


if __name__ == "__main__":
    t_registry()
    t_config()
    t_ede()
    t_csv_xlsx()
    t_compare()
    t_checks()
    t_tagging_extras()
    t_guides()
    t_http()
    t_bolt_ons()
    t_api_actions()
    t_fieldtools()
    t_hints_compat()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {', '.join(FAILS)}")
        sys.exit(1)
    print("ALL PASSED")

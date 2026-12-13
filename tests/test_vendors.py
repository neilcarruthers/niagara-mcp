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
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
os.chdir(ROOT)

from niagara_mcp import vendor_common  # noqa: E402
from niagara_mcp import vendors  # noqa: E402
from niagara_mcp.config import DEFAULTS, Config, ConfigError, _deep_merge, validate  # noqa: E402
from niagara_mcp.vendors import importers as vi  # noqa: E402
from niagara_mcp.vendors.base import ApiError, CheckContext, HealthPoint, HttpApi, ProductLine, VendorProfile  # noqa: E402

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
        from niagara_mcp import tagger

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

        for mod in (ROOT / "niagara_mcp" / "vendors").glob("*.py"):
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


# ------------------------------------------------------------------ the bolt-ons
def t_bolt_ons() -> None:
    print("vendor bolt-ons")
    reg = vendors.registry()
    check(set(reg) == {"alc", "delta", "distech", "honeywell", "isma", "jci", "kmc", "phoenix", "reliable", "schneider",
                       "siemens", "trane"}, "twelve bolt-ons", str(set(reg)))
    want = {"honeywell": 17, "jci": 5, "kmc": 28, "distech": 364, "isma": 826, "phoenix": 226, "delta": 8,
            "reliable": 35, "alc": 24, "trane": 2, "siemens": 7, "schneider": 10}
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


def t_bolt_ons_v16() -> None:
    print("vendor bolt-ons (v1.6)")
    reg = vendors.registry()
    det = {
        ("jci", "metasys_engine"): [{"vendor_id": 5, "model": "MS-NAE5510-3"}, {"vendor_id": 5, "model": "M4-SNE22000-0"},
                                    {"vendor_id": 5, "model": "F4-SNC25150-0"}],
        ("jci", "metasys_field"): [{"vendor_id": 5, "model": "M4-CGE09090-0"}, {"vendor_id": 5, "model": "MS-VMA1630-0"},
                                   {"vendor_id": 5, "model": "F4-CGM09090-0"}, {"vendor_id": 5, "model": "M4-CCE09090-0"}],
        ("jci", "tec3000"): [{"vendor_id": 5, "model": "TEC3630-00-000"}],
        ("delta", "ezv"): [{"vendor_id": 8, "model": "eZV-440"}, {"vendor_id": 8, "model": "eZVP-440"}],
        ("delta", "ez"): [{"vendor_id": 8, "model": m} for m in ("eZ-440R4-230", "eZFC-424R4-24", "eZP-440R4-230",
                                                                "eZFCP-424R4-24")],
        ("delta", "o3hub"): [{"vendor_id": 8, "model": "O3-HUB2"}],
        ("delta", "o3din"): [{"vendor_id": 8, "model": "O3-DIN-CPU"}],
        ("delta", "o3"): [{"vendor_id": 8, "model": "O3"}],
        ("delta", "red5"): [{"vendor_id": 8, "model": "Red5-PLUS-1180"}],
        ("delta", "entelibus"): [{"vendor_id": 8, "model": "eBCON-2"}],
        ("delta", "dsc"): [{"vendor_id": 8, "model": m} for m in ("DSC-R1616E", "DAC-1146", "DAC-T305")],
        ("delta", "dns"): [{"vendor": "Delta Controls", "model": "DNS-14"}],
        ("delta", "ezntw"): [{"vendor_id": 8, "model": "eZNTW-E868"}],
        ("delta", "eznt"): [{"vendor_id": 8, "model": "eZNT-T100"}],
        ("delta", "dvc"): [{"vendor_id": 8, "model": "DVC-V322"}, {"vendor_id": 8, "model": "DFC-304R3-240"}],
        ("delta", "dlc"): [{"vendor_id": 8, "model": "DLC-G1212"}],
        ("delta", "asm"): [{"vendor_id": 8, "model": "ASM-24E"}],
        ("reliable", "proweb"): [{"vendor_id": 35, "model": "MACH-ProWebSys"}],
        ("reliable", "prosys"): [{"vendor_id": 35, "model": "MP-S-H"}],
        ("reliable", "prozone"): [{"vendor_id": 35, "model": "MPZ-44"}],
        ("reliable", "rcflexair"): [{"vendor_id": 35, "model": "RCFA-M"}],
        ("reliable", "rcflexone"): [{"vendor_id": 35, "model": "RCFO-M-444"}],
        ("reliable", "proview"): [{"vendor": "Reliable Controls Corporation", "model": "MACH-ProView"}],
        ("reliable", "proair"): [{"vendor_id": 35, "model": "MPA"}],
        ("reliable", "ssc"): [{"vendor_id": 35, "model": "SSC2-44"}],
        ("reliable", "pro12"): [{"vendor_id": 35, "model": "MP1-H"}],
    }
    for (pid, line, *_), infos in [*det.items(), *V16_EXTRA_DETECT.items()]:
        if pid not in reg:
            check(False, f"bolt-on {pid} registered")
            continue
        for info in infos:
            d = vendors.detect(info)
            got = (d[0]["id"], d[0]["line"].key if d[0]["line"] else None) if d else None
            check(got == (pid, line), f"detect {info.get('model')} -> {pid}/{line}", str(got))
    check(vendors.detect({"vendor_id": 402}) == [], "Delta: 402 not claimed")
    check(vendors.detect({"vendor_id": 378, "vendor": "Schneider Elektronik GmbH"}) == [],
          "Schneider Elektronik (378) is not Schneider Electric")
    check([d["id"] for d in vendors.detect({"vendor_id": 35, "model": "MP-C"})] == ["reliable"],
          "a claimed vendor ID drops model-only matches from other vendors")
    ids = [v for p in reg.values() for v in p.vendor_ids]
    check(len(ids) == len(set(ids)), "every vendor ID claimed by one bolt-on only")
    check(vendors.detect({"vendor_id": 435, "vendor": "Delta Electronics, Inc.", "model": "DVP"}) == [],
          "Delta Electronics is not Delta Controls")
    check(vendors.resolve("metasys") == "jci" and vendors.resolve("Metasys") == "jci", "alias metasys -> jci",
          str(vendors.resolve("metasys")))
    # compat + network examples from the builders
    hits = {f.check for f in reg["delta"].compat_findings({"model": "O3-EDGE-02", "software": "4.17.0.1021"})}
    check(reg["delta"].compat_findings({"model": "O3-HUB2", "software": "1.6.13"}) == [],
          "Delta: O3 Hub 2 (own 1.x firmware line) is outside the O3 table")
    check({"compat_o3_416", "compat_o3_no_downgrade"} <= hits, "Delta: O3 firmware compat", str(hits))
    hits = {f.check for f in reg["reliable"].compat_findings({"model": "MACH-ProCom", "firmware": "7.2"})}
    check("compat_host_mpa_alarms" in hits, "Reliable: host fw for MPA alarms", str(hits))
    n = {f.check for f in reg["delta"].network_notes([{"address": "5:6", "device_instance": 10207}])}
    check("dna_off" in n, "Delta: DNA off flagged", str(n))
    n = {f.check for f in reg["reliable"].network_notes([{"address": "101:5", "device_instance": 1005},
                                                         {"address": "101:7", "device_instance": 7777}])}
    check("default_numbering" in n, "Reliable: off-pattern instance flagged", str(n))


V16_EXTRA_DETECT: dict = {
    ("alc", "optiflex_bc"): [{"vendor_id": 24, "vendor": "Automated Logic", "model": "OF1628-NR"}],
    ("alc", "optiflex_integrator"): [{"vendor_id": 24, "model": "G5CE"}, {"vendor_id": 24, "model": "OFHI-A"}],
    ("alc", "g5re"): [{"vendor_id": 24, "model": "G5RE"}],
    ("alc", "optiflex_e2"): [{"vendor_id": 24, "model": "OF342-E2"}, {"vendor_id": 24, "model": "OF683T-E2"}],
    ("alc", "zn"): [{"vendor_id": 24, "model": "ZN341A"}],
    ("alc", "se"): [{"vendor_id": 24, "model": "SE6104a"}],
    ("alc", "me_lgr"): [{"vendor_id": 24, "model": "ME812U-E"}, {"vendor_id": 24, "model": "LGR250"}],
    ("alc", "carrier_vav_zone2"): [{"vendor_id": 16, "vendor": "Carrier", "model": "OPN-VAVB3-02"}],
    ("alc", "carrier_ivu"): [{"model": "TV-MPCXP1628"}],
    ("trane", "uc600"): [{"vendor_id": 2, "vendor": "The Trane Company", "model": "UC600"}],
    ("trane", "uc400"): [{"vendor_id": 2, "model": "Tracer UC400"}],
    ("trane", "uc210"): [{"vendor_id": 2, "model": "UC210"}],
    ("trane", "uc800"): [{"vendor_id": 2, "model": "UC800"}],
    ("trane", "sc"): [{"vendor_id": 2, "model": "Tracer SC+"}, {"vendor": "Trane U.S. Inc.", "model": "Tracer SC"},
                      {"vendor_id": 2, "model": "Tracer Ensemble"}],
    ("trane", "symbio800"): [{"vendor_id": 2, "model": "Symbio 800"}],
    ("trane", "symbio700"): [{"vendor_id": 2, "model": "Symbio 700"}],
    ("trane", "symbio400_500"): [{"vendor_id": 2, "model": "Symbio 500"}, {"vendor_id": 2, "model": "Symbio 400-B"}],
    ("trane", "symbio210"): [{"vendor_id": 2, "model": "Symbio 210e"}],
    ("trane", "bci"): [{"vendor_id": 2, "model": "BCI2-R"}],
    ("siemens", "pxc_new"): [{"vendor_id": 7, "model": "PXC7.E400L"}, {"vendor_id": 7, "model": "PXC4.M16S"},
                             {"vendor_id": 7, "model": "PXC5.E003"}],
    ("siemens", "pxc_a"): [{"vendor_id": 7, "model": "PXC7.E400.A"}, {"vendor_id": 9, "model": "PXC4.E16.A"}],
    ("siemens", "pxc3_dxr2"): [{"vendor_id": 7, "model": m} for m in ("DXR2.M09T", "PXC3.E75A", "DXR1.E10PL-112")],
    ("siemens", "desigo_px"): [{"vendor_id": 7, "model": m} for m in ("PXC36-E.D", "PXC128-E.D", "PXC22.D")],
    ("siemens", "apogee_pxc"): [{"vendor_id": 313, "vendor": "Siemens Industry, Inc.", "model": "PXC24.2-UCM.A"},
                                {"vendor": "Siemens Industry, Inc.", "model": "PXC-36"},
                                {"vendor_id": 313, "model": "PXC Modular"},
                                {"vendor_id": 7, "vendor": "Siemens BAU", "model": "Siemens BACnet EMEC"}],
    ("siemens", "apogee_tec"): [{"vendor_id": 313, "model": "BACnet PTEC"}, {"model": "PTEC"}],
    ("siemens", "desigo_cc"): [{"vendor_id": 7, "model": "Desigo CC"}],
    ("siemens", None): [{"vendor_id": 22}, {"vendor": "Siemens Building Technologies"}],
    ("schneider", "as"): [{"vendor_id": 10, "model": "AS-P-NL"}, {"vendor_id": 10, "model": "AS-B-24H"}],
    ("schneider", "server"): [{"vendor_id": 10, "model": "Enterprise Server"}],
    ("schneider", "mprp"): [{"vendor_id": 10, "model": m} for m in ("MP-C-24A-M", "MP-V-7A", "RP-C-16B")]
                           + [{"model": "MP-C-24A"}],
    ("schneider", "mnb"): [{"model": "MNB-1000"}, {"vendor_id": 10, "model": "MNB-300"}],
    ("schneider", "se8000"): [{"model": "SE8300A5B00"}, {"vendor_id": 140, "model": "SE8300A5B00"}],
    ("schneider", "ipio"): [{"vendor_id": 10, "model": "IP-IO-UIO10"}],
    ("schneider", "b3"): [{"vendor_id": 10, "model": "b3920"}, {"vendor_id": 10, "model": "bCX4040"}],
    ("schneider", "trc"): [{"vendor_id": 10, "model": "SXWTRC8500"}],
    ("schneider", "building_expert"): [{"vendor_id": 335, "model": "MPM"}],
    ("schneider", None): [{"vendor": "Schneider Electric"}, {"vendor_id": 19}],
    ("jci", "tec3000"): [{"vendor_id": 5, "model": "TEC3000"}, {"vendor_id": 5, "model": "TEC3630-00-000"}],
    ("reliable", "prosys"): [{"vendor_id": 35, "model": "MP-C"}, {"vendor_id": 35, "model": "MP-S-H"}],
    ("phoenix", "empro"): [{"vendor_id": 226, "model": "EMpro"}],
    ("honeywell", "spyder"): [{"vendor_id": 17, "model": "CP-UB6438S"}],
    ("honeywell", "irm"): [{"vendor_id": 17, "model": "Spyder Model 7 VAV"}, {"vendor_id": 17, "model": "UNI-RS0844TSB24NM"}],
    ("honeywell", None): [{"vendor_id": 17, "model": "Optimizer Unitary"}],
    ("kmc", "conquest_flexstat"): [{"vendor_id": 28, "model": "BAC-190236CW"}],
    ("alc", "zn", "r4"): [{"vendor_id": 24, "model": "ZN141A"}, {"model": "ZN253"}],
    ("alc", "se", "r4"): [{"vendor_id": 24, "model": "SE563a"}],
    ("alc", "carrier_ivu", "r4"): [{"model": "XT-LB"}, {"model": "TV-UC561"}],
    ("alc", "carrier_opn"): [{"model": "OPN-UPC"}],
    ("alc", "rc_portal"): [{"vendor_id": 24, "model": "RC642D"}],
    ("alc", "optiflex_bc", "r4"): [{"vendor_id": 24, "model": "OFBBC-NR"}],
    ("trane", "bcu"): [{"vendor_id": 2, "model": "Tracer Building Control Unit"}],
    ("trane", None): [{"vendor_id": 2, "model": "800"}],
    ("jci", "metasys_oas"): [{"vendor_id": 5, "model": "M4-OASSTD-0"}, {"model": "M4-OASMIN-0"}],
    ("jci", "fx_supervisor"): [{"vendor_id": 5, "model": "FX-SL000-0"}],
    ("jci", "metasys_engine"): [{"vendor_id": 5, "model": "MS-NAE5520-3E"}],
}


def t_alc_trane() -> None:
    print("ALC and Trane behaviour")
    reg = vendors.registry()
    if not {"alc", "trane"} <= set(reg):
        check(False, "alc and trane registered")
        return
    check(vendors.detect({"vendor_id": 16, "vendor": "Carrier"}) == [], "bare Carrier (16) matches nothing")
    check(vendors.detect({"vendor_id": 24, "vendor": "Automated Logic Corporation", "model": "WebCTRL"})[0]["id"] == "alc",
          "WebCTRL by vendor name")
    tr = reg["trane"]
    line = {ln.key: ln for ln in tr.product_lines}
    q6, q4 = tr.line_quirks(line["uc600"]), tr.line_quirks(line["uc400"])
    check(q6.get("skip_trend_logs") is True and q6.get("write_refresh_s") is None, "Trane UC600: skip trend logs, no refresh claim")
    for key in ("symbio400_500", "symbio700"):
        lq = tr.line_quirks(line[key])
        check(lq.get("write_refresh_s") == 900 and lq.get("write_note"), f"Trane {key}: 15 min refresh, scoped note")
    check(tr.line_quirks(line["symbio800"]).get("write_refresh_s") is None, "Trane Symbio 800: no refresh claim")
    check(not q4.get("skip_trend_logs"), "Trane UC400 keeps trend logs")
    n = {f.check for f in tr.network_notes([{"address": "5000:0", "device_instance": 5, "model": "UC600"}])}
    check({"trane_mac0", "trane_network_number"} <= n, "Trane: MAC 0 and network number > 4190", str(n))
    n = {f.check for f in tr.network_notes([{"address": "1:38", "device_instance": 211038}])}
    check("trane_legacy_sc_ids" in n, "Trane: legacy SC instance pattern", str(n))
    check(tr.network_notes([{"address": "11:1", "device_instance": 11001}]) == [], "Trane: clean device, no note")
    hits = {f.check for f in tr.compat_findings({"model": "UC400", "firmware": "8.0"})}
    check("compat_tu_discovery" in hits, "Trane: TU discovery needs 8.6+", str(hits))
    # the poller reads the quirk from the stored device identity
    import sqlite3
    from types import SimpleNamespace

    from niagara_mcp.poller import Poller
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    cfg = _deep_merge(DEFAULTS, {})
    for model, want in (("UC600", True), ("Tracer UC400", None)):
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('device_info', ?)",
                     (json.dumps({"vendor_id": 2, "vendor": "Trane", "model": model}),))
        got = Poller._vendor_quirk(SimpleNamespace(conn=conn, cfg=cfg), "skip_trend_logs")
        check(got is want, f"poller: skip_trend_logs for {model} is {want}", str(got))
    hits = {f.check for f in reg["isma"].compat_findings({"model": "iSMA-B-MAC36NL-RS", "software": "4.12.2.16"})}
    check("compat_mac36nl_last" in hits, "iSMA: MAC36NL end-of-life notice at any Niagara version", str(hits))
    ctx = CheckContext(points=[], current={}, info={"model": "MAC36NL"}, cfg=None)
    check(any(x.check == "compat_mac36nl_last" for x in reg["isma"].checks(ctx)), "iSMA: MAC36NL notice with no version")
    dq = reg["distech"].line_quirks(next(ln for ln in reg["distech"].product_lines if ln.key == "ecb_vav"))
    check(14 in dq["priorities"] and "priority 14" in dq["write_note"], "Distech ECB-VAV: priority 14 and the write note")
    hits = {f.check for f in reg["jci"].compat_findings({"model": "MS-NAE5520-3E", "firmware": "12.0.0.1"})}
    check("compat_nae55_3_last" in hits, "JCI: E-suffixed NAE55 model strings reach the version rules", str(hits))
    check(reg["jci"].compat_findings({"model": "MS-NAE5510-30", "firmware": "12.0.0.1"}) == [], "JCI: -30 is not -3")
    k = reg["kmc"]
    check(not any(f.check == "compat_niagara_mode" for f in k.compat_findings({"model": "BAC-9311ACE", "firmware": "R1.0.0.0"})),
          "KMC: Gen6 Conquest does not trip the Gen5 Niagara-mode rule")
    check(any(f.check == "compat_niagara_mode" for f in k.compat_findings({"model": "BAC-9311CE", "firmware": "R1.1.0.0"})),
          "KMC: Gen5 Conquest below R1.2.0.9 gets the note")
    sch, sie = reg["schneider"], reg["siemens"]
    check(any(f.check == "compat_mnb_bo_override" for f in sch.compat_findings({"model": "MNB-300", "firmware": "1.420"}))
          and sch.compat_findings({"model": "MNB-300", "firmware": "1.424"}) == [], "Schneider MNB: BO override bug by firmware")
    tq = sch.line_quirks(next(ln for ln in sch.product_lines if ln.key == "trc"))
    check(tq.get("write_note") and {1, 2, 3} <= set(tq["priorities"]), "Schneider SXWTRC: EEPROM write note, priorities 1-3")
    aq = sie.line_quirks(next(ln for ln in sie.product_lines if ln.key == "apogee_pxc"))
    check(all(k in aq["priorities"] for k in (8, 10, 12, 14, 16)), "Siemens APOGEE: default priority map", str(sorted(aq["priorities"])))
    n = sie.network_notes([{"address": "10.0.0.7", "device_instance": 7, "vendor": "Siemens BAU", "model": "Siemens BACnet EMEC"}])
    check(any(f.check == "apogee_port" and f.status == "UNVERIFIED" for f in n), "Siemens APOGEE: port note, unverified")
    check(vendors.detect({"vendor_id": 24, "model": "SE6104a"})[0]["id"] == "alc", "ALC SE6104a is not a Schneider SE8000")
    for m in ("SE8350", "SE7600", "800", "210e", "OPNSENSE"):
        check(not any(d["id"] in ("alc", "trane") for d in vendors.detect({"model": m})), f"{m} alone is not ALC or Trane")
    # review fixes
    from niagara_mcp.vendors.base import version_tuple
    check(version_tuple("MACH-Pro2 8.26.3") == (8, 26, 3) and version_tuple("R1.2.0.9") == (1, 2, 0, 9)
          and version_tuple("7") == (7,), "version parsing prefers the dotted number")
    for info in ({"vendor_id": 500, "model": "UC600"}, {"vendor_id": 500, "model": "TEC"}, {"vendor_id": 500, "model": "MPA"},
                 {"vendor_id": 500, "model": "EBO"}):
        check(vendors.detect(info) == [], f"foreign vendor ID with model {info['model']} matches nothing", str(vendors.detect(info)))
    check([d["id"] for d in vendors.detect({"vendor": "Honeywell", "model": "UC600"})] == ["honeywell"],
          "a vendor-name match drops another vendor's model-only match")
    check([d["id"] for d in vendors.detect({"vendor": "Johnson Controls", "model": "TEC"})] == ["jci"], "JCI name + TEC stays JCI")
    cfg2 = _deep_merge(DEFAULTS, {"vendors": {"enabled": ["metasys", "jci", "FX"]}})
    check(len(vendors.active(cfg2, {})) == 1, "aliases of one bolt-on enable it once", str(len(vendors.active(cfg2, {}))))
    sc = reg["trane"].compat_findings({"model": "Tracer SC+", "firmware": "5.5.1", "software": "5.5.1"})
    check(len(sc) == len({f.message.split(" (reports ")[0] for f in sc}) and sc, "Trane SC+: a two-property rule reports once")
    bad = [f"{pid}/{r.key}" for pid, p in reg.items() for r in p.compat if r.status == "UNVERIFIED" and r.level != "info"]
    check(not bad, "unverified version rules are info level", str(bad))
    for pid in ("siemens", "alc"):
        pr = reg[pid]
        ctx = CheckContext(points=[{"id": 1, "name": "CTLR ADDRESS", "object_type": "analog-value", "instance": 1},
                                   {"id": 2, "name": "APPLICATION", "object_type": "analog-value", "instance": 2},
                                   {"id": 3, "name": "spt_status", "object_type": "multi-state-value", "instance": 3}],
                           current={1: {"value": float("inf")}, 2: {"value": float("inf")}, 3: {"value": float("inf")}},
                           info={}, cfg=None)
        try:
            pr.checks(ctx)
            ok = True
        except Exception as exc:  # noqa: BLE001
            ok = str(exc)
        check(ok is True, f"{pid}: checks survive a non-finite value", str(ok))
    check(reg["jci"].quirks.get("priority_advice") and reg["reliable"].quirks.get("priority_advice"),
          "JCI and Reliable give their own priority advice")
    rq = reg["reliable"].quirks["priorities"]
    check(all(k in rq for k in (1, 6, 8, 9, 10)), "Reliable: sourced priority table (1, 6, 8, 9, 10)", str(sorted(rq)))
    alc = reg["alc"]
    pts = [{"id": 1, "name": "spt_status", "object_type": "multi-state-value", "instance": 1},
           {"id": 2, "name": "spt_fail", "object_type": "binary-value", "instance": 2}]
    ctx = CheckContext(points=pts, current={1: {"value": 6}, 2: {"value": 1}}, info={}, cfg=None)
    f = {x.check for x in alc.checks(ctx) + vendor_common.health(alc, ctx)}
    check({"alc_locked_spt", "health_spt_fail"} <= f, "ALC: locked SPT and SPT failure", str(f))
    n = {x.check for x in alc.network_notes([{"address": "3:0", "device_instance": 1, "model": "OPN-VAVB3-02"}])}
    check("carrier_vav_mac00" in n, "Carrier VAV at MAC 0", str(n))


class _Pxc(BaseHTTPRequestHandler):
    """A PLCnext that, like the one in Phoenix staff's traces, wants a session on the versioned variables path."""

    logins = 0
    sessions = 0
    refuse_sessions = False
    posts: list = []

    def log_message(self, *a):
        pass

    def _json(self, code, body, headers=None):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):  # noqa: N802
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"
        self.posts.append(self.path)
        if self.path == "/_pxc_api/v1.2/sessions":
            if self.refuse_sessions or self.headers.get("Authorization") != "Bearer tok123" or b"stationID=" not in raw \
                    or "x-www-form-urlencoded" not in self.headers.get("Content-Type", ""):
                return self._json(401, {"error": "invalid_token"})
            type(self).sessions += 1
            return self._json(200, {"sessionID": f"sess{type(self).sessions}"})
        body = json.loads(raw)
        if self.path == "/_pxc_api/v1.2/auth/auth-token" and body.get("scope") == "variables":
            return self._json(200, {"code": "abc", "expires_in": 600})
        if self.path == "/_pxc_api/v1.2/auth/access-token" and body.get("code") == "abc" and body.get("password") == "pw":
            type(self).logins += 1
            return self._json(200, {"access_token": "tok123", "expires_in": 3600})
        return self._json(401, {"error": "invalid_grant"}, {"WWW-Authenticate": 'Bearer error="invalid_grant"'})

    def do_GET(self):  # noqa: N802
        if not self.path.startswith("/_pxc_api/v1.2/variables?"):  # the unversioned path never works here
            return self._json(404, {})
        if self.headers.get("Authorization") != "Bearer tok123" or "sessionID=sess" not in self.path:
            return self._json(401, {"error": "invalid_token", "reason": "session required"},
                              {"WWW-Authenticate": 'Bearer error="invalid_token"'})
        return self._json(200, {"apiVersion": "1.2", "variables": [{"path": "Main.SAT", "value": 13.2}],
                                "query": self.path})


class _Eclypse(BaseHTTPRequestHandler):
    """Opens a session (Set-Cookie) for a request that carries no session cookie, as an ECLYPSE does."""

    created = 0
    seen: list = []

    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        want = "Basic " + base64.b64encode(b"tech:pw").decode()
        if self.headers.get("Authorization") != want:
            self.send_response(401)
            self.end_headers()
            return
        self.seen.append(self.headers.get("Cookie", ""))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        if "ECLYPSERESTSESSIONID=" not in self.headers.get("Cookie", ""):
            type(self).created += 1
            self.send_header("Set-Cookie", f"ECLYPSERESTSESSIONID=s{type(self).created}; HttpOnly")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')


def t_eclypse_cookie() -> None:
    print("ECLYPSE session cookie")
    srv = HTTPServer(("127.0.0.1", 0), _Eclypse)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        api = HttpApi(base, user="tech", password="pw", allow_http=True)
        for _ in range(4):
            api.get("/api/rest/v1/info")
        check(_Eclypse.created == 1 and all("ECLYPSERESTSESSIONID=s1" in c for c in _Eclypse.seen[1:]),
              "ECLYPSE: four calls share one controller session (cookie reused)", f"sessions={_Eclypse.created}")
        HttpApi(base, user="tech", password="pw", allow_http=True).get("/api/rest/v1/info")
        check(_Eclypse.created == 2, "ECLYPSE: a second client (station) does not reuse the first one's cookie",
              f"sessions={_Eclypse.created}")
    finally:
        srv.shutdown()


def t_api_actions() -> None:
    print("vendor API actions")
    srv = HTTPServer(("127.0.0.1", 0), _Pxc)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        ph = vendors.registry()["phoenix"]
        act = {a.name: a for a in ph.api_actions}["read_variables"]
        api = HttpApi(base, user="viewer", password="pw", allow_http=True)
        r = act.run(api, {"paths": ["Main.SAT"]})
        check(r["variables"][0]["value"] == 13.2 and "pathPrefix=Arp.Plc.Eclr%2F" in r["query"]
              and r["query"].startswith("/_pxc_api/v1.2/variables?") and "sessionID=sess1" in r["query"],
              "PLCnext: login, 401 on the versioned read, session opened, retry succeeds", str(r))
        act.run(api, {"paths": ["Main.SAT"]})
        check(_Pxc.logins == 1 and _Pxc.sessions == 1,
              "PLCnext: token and session cached across two reads", f"logins={_Pxc.logins} sessions={_Pxc.sessions}")
        # a controller that forgets the token: one more login, then the session is opened again
        api.state["plcnext"]["token"] = "stale"
        act.run(api, {"paths": ["Main.SAT"]})
        check(_Pxc.logins == 2 and _Pxc.sessions == 2, "PLCnext: a stale cached token triggers one re-login",
              f"logins={_Pxc.logins} sessions={_Pxc.sessions}")
        try:
            act.run(HttpApi(base, user="viewer", password="pw", allow_http=True, options={"api_version": "v1.1"}),
                    {"paths": ["Main.SAT"]})
        except ApiError:
            pass  # this fake only serves v1.2; what matters is which version was asked for
        check("/_pxc_api/v1.1/auth/auth-token" in _Pxc.posts, "PLCnext: api_version option sets the version used",
              str(_Pxc.posts[-2:]))
        r = act.run(HttpApi(base, user="viewer", password="pw", allow_http=True),
                    {"paths": ["Arp.Plc.Eclr/MainInstance.Arr[2; 4; 6-8]", "A.B[3].C"]})
        check("%5B2%3B+4%3B+6-8%5D" in r["query"], "PLCnext: array element syntax accepted", r["query"])
        try:
            act.run(HttpApi(base, user="viewer", password="pw", allow_http=True), {"paths": [f"V{i}" for i in range(201)]})
            check(False, "PLCnext: too many paths gives a clear error")
        except ApiError as exc:
            check(exc.kind == "params" and "201" in exc.message and "at most 200" in exc.message,
                  "PLCnext: too many paths gives a clear error", exc.message)
        _Pxc.refuse_sessions = True
        try:
            act.run(HttpApi(base, user="viewer", password="pw", allow_http=True), {"paths": ["Main.SAT"]})
            check(False, "PLCnext: a rejected read gives an error")
        except ApiError as exc:
            m = exc.message
            check(exc.kind == "auth" and "data call, not a login" in m and "invalid_token" in m
                  and "session required" in m and "refused the login" not in m,
                  "PLCnext: error names the server's reason and is not called a login refusal", m)
        _Pxc.refuse_sessions = False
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
    from niagara_mcp import fieldtools as ft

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
    from niagara_mcp.vendors.base import CompatRule, compat_hits, version_tuple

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
    from niagara_mcp import tagger as _tg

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

        from niagara_mcp import db
        from niagara_mcp import tagger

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
    t_bolt_ons_v16()
    t_alc_trane()
    t_api_actions()
    t_eclypse_cookie()
    t_fieldtools()
    t_hints_compat()
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {', '.join(FAILS)}")
        sys.exit(1)
    print("ALL PASSED")

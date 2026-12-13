"""What a vendor bolt-on is made of.

A bolt-on is a VendorProfile subclass in vendors/<id>.py plus an optional guide in
vendors/guides/<id>.md. Everything in it is optional: a profile with only an id, a name
and a way to recognise the vendor's devices is valid.

Facts in a profile carry a status, because a wrong vendor ID or point name sends a
tech the wrong way:
  VERIFIED   seen in an official manual, datasheet, PICS or the ASHRAE vendor ID list
  LIKELY     a credible secondary source (integrator forum, distributor page)
  UNVERIFIED an inference; shown with a warning and never acted on automatically
"""

from __future__ import annotations

import http.cookiejar
import json
import re
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

STATUSES = ("VERIFIED", "LIKELY", "UNVERIFIED")


@dataclass(frozen=True)
class ProductLine:
    key: str
    name: str
    model_re: str = ""  # matched against the device's model-name (case-insensitive)
    role: str = "controller"  # supervisor | controller | io | thermostat | gateway | sensor
    niagara: bool = False  # Niagara-based (a JACE-like station)
    notes: str = ""
    status: str = "LIKELY"  # the product facts in notes
    quirks: dict = field(default_factory=dict)  # overrides the profile's quirks for this line
    # model_re is built from catalogue numbers; the model-name string a device reports is rarely published
    model_status: str = "UNVERIFIED"
    # exact object names of the line's built-in applications -> the same point described in the tagger's
    # vocabulary (e.g. "SPACE TEMP" -> "zone air temp sensor"); used for tagging only when this line is detected
    name_hints: dict = field(default_factory=dict)
    # tokens this line's naming uses differently from the built-in vocabulary (e.g. IRM's 'Hw' = hardware input,
    # not hot water); they override the built-in table, never the site's own abbreviations
    abbrev: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CompatRule:
    """A known version problem, checked against what the device reports.

    model_re picks the devices (empty: every device of the vendor); field is the device-object property
    (software or firmware); the rule fires when the reported version is >= min_version (if set) and
    < max_version (if set).
    """

    key: str
    message: str
    model_re: str = ""
    field: str = "software"
    min_version: str | None = None
    max_version: str | None = None
    fix: str = ""
    status: str = "VERIFIED"
    source: str = ""
    level: str = "warn"


def version_tuple(text: str | None) -> tuple[int, ...] | None:
    s = str(text or "")
    m = re.search(r"\d+(?:\.\d+)+", s) or re.search(r"\d+", s)  # a dotted version anywhere beats a stray digit
    return tuple(int(x) for x in m.group(0).split(".")) if m else None


def _vcmp(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    n = max(len(a), len(b))
    a2, b2 = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return (a2 > b2) - (a2 < b2)


def compat_hits(rules: tuple[CompatRule, ...], info: dict) -> list["Finding"]:
    out = []
    for r in rules:
        if r.model_re and not re.search(r.model_re, str(info.get("model") or ""), re.I):
            continue
        v = version_tuple(info.get(r.field))
        if v is None:
            continue
        if r.min_version and _vcmp(v, version_tuple(r.min_version) or ()) < 0:
            continue
        if r.max_version and _vcmp(v, version_tuple(r.max_version) or ()) >= 0:
            continue
        msg = f"{r.message} (reports {r.field} {info.get(r.field)})"
        if r.source:
            msg += f" [{r.source}]"
        out.append(Finding(r.level, f"compat_{r.key}", msg, fix=r.fix, status=r.status))
    return out


@dataclass(frozen=True)
class HealthPoint:
    """A diagnostic point the vendor's devices expose, found by object name."""

    key: str
    label: str
    pattern: str  # regex on the BACnet object name (case-insensitive)
    warn_above: float | None = None
    warn_below: float | None = None
    status: str = "LIKELY"


@dataclass
class Finding:
    level: str  # info | warn | fault
    check: str
    message: str
    points: list[str] = field(default_factory=list)
    fix: str = ""
    status: str = ""  # VERIFIED / LIKELY / UNVERIFIED for vendor-specific rules

    def as_dict(self) -> dict:
        d = {"level": self.level, "check": self.check, "message": self.message}
        if self.status:
            d["status"] = self.status
        if self.points:
            d["points"] = self.points[:25]
            if len(self.points) > 25:
                d["more_points"] = len(self.points) - 25
        if self.fix:
            d["fix"] = self.fix
        return d


class ApiError(Exception):
    def __init__(self, kind: str, message: str, *, status: int | None = None, reason: str = ""):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status  # HTTP status, when the error came from a response
        self.reason = reason  # the server's own error code (JSON error/reason/message or WWW-Authenticate error=)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: urllib would resend the Authorization header to the new host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        raise urllib.error.HTTPError(req.full_url, code, f"redirect to {newurl} refused", headers, fp)


# paths a bolt-on may POST to: logins only. Everything that reads uses GET; nothing writes.
LOGIN_PATHS = (re.compile(r"^/_pxc_api/v[\d.]+/auth/(auth-token|access-token)$"),
               re.compile(r"^/api/v6/login$"),  # Metasys Server REST API v6
               # PLCnext REST sessions. This only opens a read session (a handle that keeps the data calls from
               # timing out, with stationID and timeout in the body); it changes nothing on the controller.
               re.compile(r"^/_pxc_api/v[\d.]+/sessions$"))


def _error_detail(exc: urllib.error.HTTPError) -> tuple[str, str]:
    """(reason, text) from an HTTP error response: the server's own error code and a short readable tail."""
    parts, reason = [], ""
    www = exc.headers.get("WWW-Authenticate") if exc.headers else None
    if www:
        parts.append(f"WWW-Authenticate: {www[:300]}")
        m = re.search(r'error="?([\w-]+)', www)
        reason = m.group(1) if m else ""
    try:
        data = json.loads(exc.read(4000) or b"{}")
    except (ValueError, OSError):
        data = None
    if isinstance(data, dict):
        for key in ("error", "reason", "message"):
            if isinstance(data.get(key), str) and data[key]:
                parts.append(f"{key}: {data[key][:200]}")
                reason = reason or data[key][:60]
    return reason, ("; ".join(parts))


class HttpApi:
    """Small read-only HTTP client for vendor web APIs (stdlib only).

    GET only, plus POST to a fixed list of login paths (login_post): bolt-ons never change a
    controller through its web API. No redirects are followed. Credentials come from
    environment variables named in config.yaml, never from the file itself, and are only
    sent over https.
    """

    def __init__(self, base_url: str, *, user: str | None = None, password: str | None = None,
                 token: str | None = None, verify_tls: bool = True, ca_file: str | None = None,
                 timeout: float = 10.0, allow_http: bool = False, options: dict | None = None):
        parts = urllib.parse.urlsplit(base_url or "")
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ApiError("config", "API url must look like https://10.0.0.30")
        if parts.username or parts.password:
            raise ApiError("config", "Do not put a user or password in the API url; use user_env / password_env.")
        if parts.scheme == "http" and (user is not None or token) and not allow_http:
            raise ApiError("config", "Credentials are only sent over https. Use an https:// url for this controller.")
        self.base = base_url.rstrip("/")
        self.user, self.password, self.token = user, password, token
        self.timeout = timeout
        if self.base.startswith("https://"):
            self.ctx = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()
            if not verify_tls:
                self.ctx.check_hostname = False
                self.ctx.verify_mode = ssl.CERT_NONE
        else:
            self.ctx = None
        # Session cookies (e.g. Distech's ECLYPSERESTSESSIONID) are kept per HttpApi, i.e. per station, so one
        # controller's session is reused on its next call and never sent to another. Same TLS context as before.
        self.cookies = http.cookiejar.CookieJar()
        handlers: list = [_NoRedirect(), urllib.request.HTTPCookieProcessor(self.cookies)]
        if self.ctx is not None:
            handlers.append(urllib.request.HTTPSHandler(context=self.ctx))
        self._opener = urllib.request.build_opener(*handlers)
        self.options: dict = dict(options or {})  # the vendors.<id>.api section of config.yaml
        self.lock = threading.RLock()  # for bolt-ons that cache a login on this object
        self.state: dict = {}  # a bolt-on's cached login (tokens, session ids): never logged

    def _open(self, req: urllib.request.Request, path: str, limit: int, login: bool = False):
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                return resp.read(limit), resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 401, 403, 408):
                reason, detail = _error_detail(exc)
                tail = f" Server said: {detail}." if detail else ""
                if login and exc.code in (401, 403):
                    raise ApiError("auth", f"The controller refused the login (HTTP {exc.code}). Check the user and "
                                           f"password environment variables named in config.yaml.{tail}",
                                   status=exc.code, reason=reason) from None
                if exc.code in (401, 403):
                    raise ApiError("auth", f"The controller rejected the request to {path} (HTTP {exc.code}); this "
                                           "was a data call, not a login. The credentials, token or session was not "
                                           f"accepted for it (or the account lacks access to it).{tail}",
                                   status=exc.code, reason=reason) from None
                raise ApiError("http", f"HTTP {exc.code} from {path}.{tail}", status=exc.code, reason=reason) from None
            if exc.code == 404:
                raise ApiError("not_found", f"{path} does not exist on this controller (HTTP 404). The firmware may "
                                            "not have this API, or the path differs on this version.") from None
            if 300 <= exc.code < 400:
                raise ApiError("redirect", f"The controller answered {path} with a redirect (HTTP {exc.code}); "
                                           "redirects are not followed. Check the url (http vs https, port).") from None
            raise ApiError("http", f"HTTP {exc.code} from {path}", status=exc.code) from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, ssl.SSLError):
                raise ApiError("tls", f"TLS failed ({getattr(exc.reason, 'reason', None) or exc.reason}). Controllers "
                                      "often use a self-signed certificate: set ca_file to its certificate, or "
                                      "verify_tls: false on a trusted network.") from None
            raise ApiError("network", f"Could not reach the controller: {exc.reason}") from None
        except (TimeoutError, OSError) as exc:
            raise ApiError("network", f"Could not reach the controller: {exc}") from None

    def login_post(self, path: str, body: dict, *, form: bool = False, bearer: bool = False) -> Any:
        """POST to a login (or session) path and nowhere else. JSON body, or form-encoded with form=True;
        bearer=True adds the cached Bearer token. A reply that is not JSON comes back as its text."""
        if not any(rx.match(path) for rx in LOGIN_PATHS):
            raise ApiError("refused", f"POST to {path} refused: bolt-ons only POST to login paths.")
        headers = {"Accept": "application/json"}
        if form:
            data = urllib.parse.urlencode(body).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if bearer and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers=headers)
        raw, _ctype = self._open(req, path, 100_000, login=not bearer)
        text = (raw or b"").decode("utf-8", errors="replace").strip()
        try:
            return json.loads(text or "{}")
        except json.JSONDecodeError:
            if form:
                return text
            raise ApiError("http", f"{path} did not return JSON") from None

    def _headers(self) -> dict:
        h = {"Accept": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        elif self.user is not None:
            import base64

            raw = f"{self.user}:{self.password or ''}".encode()
            h["Authorization"] = "Basic " + base64.b64encode(raw).decode()
        return h

    def get(self, path: str, params: dict | None = None) -> Any:
        url = self.base + "/" + path.lstrip("/")
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(url, headers=self._headers(), method="GET")
        body, ctype = self._open(req, path, 8_000_000)
        text = body.decode("utf-8", errors="replace")
        if "json" in ctype or text[:1] in "[{":
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                pass
        return text


@dataclass(frozen=True)
class ApiAction:
    """One read-only thing a vendor API can be asked for."""

    name: str
    description: str
    run: Callable[[HttpApi, dict], Any]
    params: tuple[str, ...] = ()
    status: str = "LIKELY"


class VendorProfile:
    id: str = ""
    name: str = ""
    aliases: tuple[str, ...] = ()  # other names a tech may use for this bolt-on (e.g. 'metasys' for jci)
    vendor_ids: tuple[int, ...] = ()  # BACnet vendor identifiers
    vendor_name_re: str = ""  # matched against vendor-name
    product_lines: tuple[ProductLine, ...] = ()
    # advice about the vendor's BACnet behaviour: max_apdu, segmentation, rpm_batch, priorities, cov ...
    quirks: dict[str, Any] = {}
    health: tuple[HealthPoint, ...] = ()
    abbrev: dict[str, list[str]] = {}  # tagger abbreviations the vendor's default apps use
    equip_rules: tuple[dict, ...] = ()  # tagging.equip_rules entries for the vendor's naming
    exclude: tuple[dict, ...] = ()  # tagging.exclude entries (diagnostics, internal points)
    tools: dict[str, str] = {}  # engineering tool -> what it is / file types
    api_actions: tuple[ApiAction, ...] = ()
    compat: tuple[CompatRule, ...] = ()
    # Vendor IDs this vendor does not own but its products may report (36 = Tridium, for Niagara-based
    # products). A device reporting any other foreign vendor ID is not matched on its model name alone.
    model_vendor_ids: tuple[int, ...] = (36,)
    api_default_path: str = ""
    sources: tuple[str, ...] = ()
    status_note: str = ""

    # ---- detection
    def match(self, info: dict) -> tuple[float, str, ProductLine | None]:
        """How sure we are this device is ours (0-1), why, and which product line."""
        vid = info.get("vendor_id")
        vname = str(info.get("vendor") or "")
        model = str(info.get("model") or "")
        score, why = 0.0, ""
        if vid is not None and int(vid) in self.vendor_ids:
            score, why = 0.95, f"BACnet vendor ID {vid}"
        elif self.vendor_name_re and re.search(self.vendor_name_re, vname, re.I):
            score, why = 0.85, f"vendor name {vname!r}"
        line = None
        for pl in self.product_lines:
            if pl.model_re and re.search(pl.model_re, model, re.I):
                if score == 0.0 and vid is not None and int(vid) not in self.model_vendor_ids:
                    break  # another vendor's device that happens to share a model token
                line = pl
                if score == 0.0:
                    score, why = 0.6, f"model name {model!r}"
                else:
                    why += f", model {model!r}"
                break
        return score, why, line

    # ---- checks run by vendor_checks (override to add vendor-specific ones)
    def checks(self, ctx: "CheckContext") -> list[Finding]:
        return []

    def compat_findings(self, info: dict) -> list[Finding]:
        out, seen = [], set()
        for f in compat_hits(self.compat, info):  # a rule written once per version property reports once
            key = f.message.split(" (reports ")[0]
            if key not in seen:
                seen.add(key)
                out.append(f)
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        """Notes on this vendor's devices found by network_scan (address, device_instance, model ...)."""
        return []

    def line_quirks(self, line: ProductLine | None) -> dict:
        out = {**self.quirks, **(line.quirks if line else {})}
        if line and "priorities" in self.quirks and "priorities" in line.quirks:  # line entries add to the vendor's
            out["priorities"] = {**self.quirks["priorities"], **line.quirks["priorities"]}
        return out

    def describe(self, line: ProductLine | None = None) -> dict:
        out: dict[str, Any] = {"id": self.id, "name": self.name}
        if self.vendor_ids:
            out["bacnet_vendor_ids"] = list(self.vendor_ids)
        if line:
            out["product_line"] = {"name": line.name, "role": line.role, "niagara_based": line.niagara,
                                   "status": line.status, "model_match_status": line.model_status,
                                   **({"notes": line.notes} if line.notes else {})}
        q = self.line_quirks(line)
        if q:
            out["bacnet_notes"] = {k: v for k, v in q.items() if k != "priorities"}
            if q.get("priorities"):
                out["priority_use"] = {str(k): v for k, v in sorted(q["priorities"].items())}
        if self.tools:
            out["tools"] = self.tools
        if self.api_actions:
            out["api_actions"] = [{"name": a.name, "description": a.description, "params": list(a.params),
                                   "status": a.status} for a in self.api_actions]
        if self.status_note:
            out["note"] = self.status_note
        return out


@dataclass
class CheckContext:
    """What a vendor check can look at: the station's points, current values and device info."""

    points: list[dict]  # id, name, object_type, instance, units, commandable, extra
    current: dict[int, dict]  # point id -> {value, status_flags, ts, ...}
    info: dict
    cfg: Any
    product_line: ProductLine | None = None
    priority_arrays: dict[int, list] = field(default_factory=dict)

    def find(self, pattern: str) -> list[dict]:
        rx = re.compile(pattern, re.I)
        return [p for p in self.points if rx.search(p["name"] or "")]

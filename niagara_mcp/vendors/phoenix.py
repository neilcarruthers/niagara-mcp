"""Phoenix Contact building automation: Emalytics (Niagara-based), ILC 2050 BI / ILC 2250 BI
controllers on Inline I/O, CATAN, EMpro meters, and PLCnext Control (no native BACnet; read
through its REST data interface). Not Phoenix Controls (lab airflow), a different company.
Research: 2026-12, see guides/phoenix.md.
"""

from __future__ import annotations

import re
import time
from typing import Any

from .base import ApiAction, ApiError, Finding, HttpApi, ProductLine, VendorProfile

PXC = "/_pxc_api"
API_VERSION = "v1.2"  # one version for auth, sessions and data; the docs disagree on v1.1 / v1.2 (guide)
MAX_PATHS = 200  # this bolt-on's own cap per read (no limit is documented): split bigger reads into several calls
# one variable path; inside [...] the documented array syntax allows e.g. Arr[2; 4; 6-8]
_PATH_RE = re.compile(r"(?:[\w./-]|\[[\d\s;,-]{1,60}\]){1,200}")
_SESSION_TIMEOUT_MS = 300_000


def _version(api: HttpApi) -> str:
    """vendors.phoenix.api.api_version in config.yaml (e.g. v1.1) overrides the default for every PLCnext call."""
    v = str(api.options.get("api_version") or API_VERSION)
    if not re.fullmatch(r"v\d{1,2}\.\d{1,2}", v):
        raise ApiError("config", f"api_version: {v!r} is not valid; use e.g. v1.2")
    return v


def _login(api: HttpApi, ver: str) -> tuple[str, float | None]:
    """PLCnext REST login: auth-token then access-token (two POSTs to /auth only; nothing on the PLC changes).

    The Info Center documents this flow as available from firmware 2026.0 LTS; older firmware is unverified
    (2020/2021 forum traces show the same v1.2 calls). The auth code is bound to the caller's IP and short-lived.
    Returns the token and, when the controller says (expires_in), the time it runs out.
    """
    if api.user is None:
        raise ApiError("config", "PLCnext needs user_env and password_env naming a PLCnext (WBM) user's login.")

    def post(path: str, body: dict) -> dict:
        try:
            out = api.login_post(f"{PXC}/{ver}/auth/{path}", body)
        except ApiError as exc:
            if exc.kind == "auth":
                raise ApiError("auth", "PLCnext login refused. Check the user and its password. "
                                       + exc.message.partition("Server said:")[2].strip(), status=exc.status,
                               reason=exc.reason) from None
            raise
        return out if isinstance(out, dict) else {}

    code = post("auth-token", {"scope": "variables"}).get("code")
    if not code:
        raise ApiError("auth", "PLCnext did not return an authorization code.")
    out = post("access-token", {"code": code, "grant_type": "authorization_code", "username": api.user,
                                "password": api.password or ""})
    tok = out.get("access_token")
    if not tok:
        raise ApiError("auth", "PLCnext did not return an access token.")
    exp = out.get("expires_in")
    return str(tok), (time.monotonic() + float(exp) - 5 if isinstance(exp, (int, float)) and exp > 5 else None)


def _open_session(api: HttpApi, ver: str) -> tuple[str, float]:
    """POST /sessions (form body stationID, timeout in ms), as in Phoenix staff's working traces. The reply is
    read for a session id whatever its shape (JSON field or bare text), since the docs do not print it."""
    station = str(api.options.get("station_id") or "niagara-mcp")
    if not re.fullmatch(r"[\w.-]{1,40}", station):
        raise ApiError("config", "station_id: letters, digits, '.', '_' or '-' only")
    ms = int(api.options.get("session_timeout_ms") or _SESSION_TIMEOUT_MS)
    out = api.login_post(f"{PXC}/{ver}/sessions", {"stationID": station, "timeout": ms}, form=True, bearer=True)
    sid = None
    if isinstance(out, dict):
        sid = next((out[k] for k in ("sessionID", "SessionID", "sessionId", "id") if out.get(k)), None)
    elif isinstance(out, (str, int)):
        sid = str(out).strip().strip('"')
    if not sid or not re.fullmatch(r"[\w.-]{1,200}", str(sid)):
        raise ApiError("http", "PLCnext opened a session but returned no session id this bolt-on understands.")
    return str(sid), time.monotonic() + ms / 1000 - 5


def _read_variables(api: HttpApi, params: dict) -> Any:
    paths = params.get("paths")
    if isinstance(paths, str):
        paths = [p.strip() for p in paths.split(",") if p.strip()]
    if not paths or not all(isinstance(p, str) and _PATH_RE.fullmatch(p) for p in paths):
        raise ApiError("params", "paths: a list of HMI-flagged variable names, e.g. ['Main.AHU1.SAT'] "
                                 "(array elements as Arr[2; 4; 6-8])")
    if len(paths) > MAX_PATHS:
        raise ApiError("params", f"paths: {len(paths)} given, at most {MAX_PATHS} per call; split them into several "
                                 "calls.")
    prefix = str(params.get("prefix") or "Arp.Plc.Eclr/")
    if not re.fullmatch(r"[\w./-]{1,100}", prefix):
        raise ApiError("params", "prefix: e.g. 'Arp.Plc.Eclr/'")
    ver = _version(api)
    query = {"pathPrefix": prefix, "paths": ",".join(paths)}
    with api.lock:
        st = api.state.setdefault("plcnext", {})
        # Token and session are cached on the client; they are dropped when expires_in passes or on a 401.
        for key, exp in (("token", "token_exp"), ("session", "session_exp")):
            if st.get(exp) is not None and time.monotonic() >= st[exp]:
                st.pop(key, None)
        fresh = False
        for _ in range(3):  # stale cached token -> log in again -> session -> done
            if not st.get("token"):
                st["token"], st["token_exp"] = _login(api, ver)
                st.pop("session", None)
                fresh = True
            api.token = st["token"]
            try:
                q = {**query, "sessionID": st["session"]} if st.get("session") else query
                return api.get(f"{PXC}/{ver}/variables", q)
            except ApiError as exc:
                wants_session = exc.status in (401, 403) or (exc.status == 400 and "session" in exc.message.lower())
                if not wants_session:
                    raise
                if not fresh:  # maybe the cached token ran out: log in once more before blaming the session
                    st.pop("token", None)
                    continue
                try:
                    st["session"], st["session_exp"] = _open_session(api, ver)
                except ApiError as sess_exc:
                    raise ApiError(sess_exc.kind, f"{exc.message} Opening a read session to retry also failed: "
                                                  f"{sess_exc.message}", status=sess_exc.status,
                                   reason=sess_exc.reason or exc.reason) from None
        raise ApiError("auth", "PLCnext still rejected the read after logging in and opening a session.")


class Phoenix(VendorProfile):
    id = "phoenix"
    name = "Phoenix Contact (Emalytics, ILC BI, PLCnext)"
    vendor_ids = (226,)  # "Phoenix Contact GmbH & Co. KG" [VERIFIED]; not Phoenix Controls
    vendor_name_re = r"phoenix\s*contact|\bsysmik\b"
    product_lines = (
        ProductLine("ilc_bi", "ILC 2050 BI / ILC 2250 BI (Niagara 4 controller on Inline I/O)", r"\bILC\s?2[02]50\s?BI",
                    role="supervisor", niagara=True,
                    notes="Engineered in Workbench/Emalytics, not PC Worx. ILC 2050 BI / BI-L: B-BC with full COV "
                          "(BTL-31019, 4.10.4.34), MS/TP master on COM1/COM2 only at 9600, 19200, 38400, 57600, 76800 "
                          "or 115200. Inline I/O through the SysMikScaIo driver. Factory IP 192.168.1.1 on the first "
                          "Ethernet interface. USB service link: http://172.16.0.10:8080, with Telnet 23 on the same "
                          "link. ILC 2250 BI / BI-L (manual 111927 rev 02): factory IP 192.168.1.1/24 on eth0 = LAN 3/LAN 4 "
                          "(eth1 = LAN 1/LAN 2 off), platform user phoenix, web management https://<IP>:8443 "
                          "(USB: https://169.254.252.10:8443), MS/TP on COM1/COM2 only; no BTL listing. Phoenix's "
                          "Niagara add-ons do not change the BACnet Local Device, so expect Tridium's 36 and "
                          "'Niagara4 Station' unless the integrator edited them (read from the 4.15.5.22.P6 package, "
                          "not a live device). Niagara platform model names: SCA3 (2050 BI), I2250 (2250 BI), C1 (CATAN).",
                    status="VERIFIED"),
        ProductLine("catan", "CATAN C1 modular building controller", r"\bCATAN\b", status="VERIFIED",
                    notes="VERIFIED covers the product and its Niagara licence SKUs (NC4-CATAN-xxx) only. No BTL "
                          "listing found and no BACnet statement on the product page."),
        ProductLine("empro", "EMpro energy meter", r"\bEEM-MA\d|\bEMpro\b", role="sensor", status="VERIFIED",
                    notes="B-ASC energy meter (BTL-31504, firmware 2.0.0) with COV; at most 4 COV subscriptions per AI. "
                          "Ships at device instance 4194303, which must be changed; default device name is model name "
                          "+ serial number. Whether firmware before 2.0.0 speaks BACnet is not documented."),
    )
    quirks = {"note": "As Niagara stations, ILC BI controllers behave like any JACE on BACnet; APDU and segmentation "
                      "are not published."}
    tools = {
        "Niagara 4 Workbench / Emalytics + Phoenix OEM modules": "ILC 2050/2250 BI, CATAN (standard Niagara files)",
        "PLCnext Engineer": "PLCnext Control; archives .pcweax / .plcnax2, libraries .plcnlx2 (.pcwlx legacy)",
    }
    api_actions = (
        ApiAction("read_variables", "Read PLCnext variables through the REST data interface (only variables flagged "
                                    "HMI in the PLCnext Engineer project are visible). params: paths (list), prefix "
                                    "(default 'Arp.Plc.Eclr/', the documentation's example prefix, not a documented "
                                    "default). Follows the documented flow, not tested on a controller: the "
                                    "authentication flow is documented for firmware 2026.0 LTS and later, older "
                                    "firmware is unverified. Reads the versioned data path (v1.2 by default, "
                                    "api_version in config overrides) with the Bearer token; if the controller "
                                    "answers 401/403, it opens a read session (POST /sessions) and retries once with "
                                    "its sessionID. Token and session are cached between calls. Up to 200 paths.",
                  _read_variables, ("paths", "prefix"), status="LIKELY"),
    )
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "ILC 2050 BI data sheet and user manual (incl. sections 3.3 / 3.3.1 and Table 3-2); BTL-31019 (4.10.4.34)",
        "Forest Rock integrator KB (ILC 2050 BI commissioning and USB diagnostics)",
        "EMpro help (BACnet General information, Version history); BTL-31504",
        "Phoenix Contact Emalytics product pages",
        "PLCnext Info Center: REST data interface (Authentication, Variables, Request), OPC UA server",
        "PLCnext Community forum (BACnet roadmap answers 2020-2025; REST authentication threads 10440, 11269)",
    )

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        raw = [d["address"] for d in devices if int(d["device_instance"]) == 4194303]
        if not raw:
            return []
        return [Finding("warn", "empro_default_instance", "Phoenix device(s) at instance 4194303: EMpro meters ship "
                        "at this value and it must be changed (it is also BACnet's 'unset' wildcard).", raw,
                        "Give each meter a unique instance in its web page or tool.", status="VERIFIED")]


PROFILE = Phoenix()

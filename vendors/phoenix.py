"""Phoenix Contact building automation: Emalytics (Niagara-based), ILC 2050 BI / ILC 2250 BI
controllers on Inline I/O, CATAN, EMpro meters, and PLCnext Control (no native BACnet; read
through its REST data interface). Not Phoenix Controls (lab airflow), a different company.
Research: 2026-12, see guides/phoenix.md.
"""

from __future__ import annotations

import re
from typing import Any

from .base import ApiAction, ApiError, Finding, HttpApi, ProductLine, VendorProfile

PXC = "/_pxc_api"


def _plcnext_token(api: HttpApi) -> str:
    """PLCnext REST login: auth-token then access-token (two POSTs to /auth only; nothing on the PLC changes)."""
    if api.user is None:
        raise ApiError("config", "PLCnext needs user_env and password_env naming a PLCnext (WBM) user's login.")

    def post(path: str, body: dict) -> dict:
        try:
            out = api.login_post(PXC + "/v1.2/auth/" + path, body)
        except ApiError as exc:
            if exc.kind == "auth":
                raise ApiError("auth", "PLCnext login refused. Check the user and its password.") from None
            raise
        return out if isinstance(out, dict) else {}

    code = post("auth-token", {"scope": "variables"}).get("code")
    if not code:
        raise ApiError("auth", "PLCnext did not return an authorization code.")
    tok = post("access-token", {"code": code, "grant_type": "authorization_code", "username": api.user,
                                "password": api.password or ""}).get("access_token")
    if not tok:
        raise ApiError("auth", "PLCnext did not return an access token.")
    return str(tok)


def _read_variables(api: HttpApi, params: dict) -> Any:
    paths = params.get("paths")
    if isinstance(paths, str):
        paths = [p.strip() for p in paths.split(",") if p.strip()]
    if not paths or not all(isinstance(p, str) and re.fullmatch(r"[\w./\[\]-]{1,200}", p) for p in paths):
        raise ApiError("params", "paths: a list of HMI-flagged variable names, e.g. ['Main.AHU1.SAT']")
    prefix = str(params.get("prefix") or "Arp.Plc.Eclr/")
    if not re.fullmatch(r"[\w./-]{1,100}", prefix):
        raise ApiError("params", "prefix: e.g. 'Arp.Plc.Eclr/'")
    api.token = _plcnext_token(api)
    return api.get(PXC + "/api/variables", {"pathPrefix": prefix, "paths": ",".join(paths[:200])})


class Phoenix(VendorProfile):
    id = "phoenix"
    name = "Phoenix Contact (Emalytics, ILC BI, PLCnext)"
    vendor_ids = (226,)  # "Phoenix Contact GmbH & Co. KG" [VERIFIED]; not Phoenix Controls
    vendor_name_re = r"phoenix\s*contact|\bsysmik\b"
    product_lines = (
        ProductLine("ilc_bi", "ILC 2050 BI / ILC 2250 BI (Niagara 4 controller on Inline I/O)", r"\bILC\s?2[02]50\s?BI",
                    role="supervisor", niagara=True,
                    notes="Engineered in Workbench/Emalytics, not PC Worx. B-BC with full COV (BTL-31019, 4.10.4.34). "
                          "MS/TP on COM1/COM2 only. Inline I/O through the SysMikScaIo driver. USB service page "
                          "http://172.16.0.10:8080.", status="VERIFIED"),
        ProductLine("catan", "CATAN C1 modular building controller", r"\bCATAN\b", status="VERIFIED",
                    notes="No BTL listing found; Niagara licence SKUs NC4-CATAN-xxx."),
        ProductLine("empro", "EMpro energy meter", r"\bEEM-MA\d", role="sensor", status="VERIFIED",
                    notes="B-ASC energy meter (BTL-31504, firmware 2.0.0) with COV; at most 4 COV subscriptions per AI. "
                          "Ships at device instance 4194303, which must be changed."),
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
                                    "(default 'Arp.Plc.Eclr/')", _read_variables, ("paths", "prefix"), status="LIKELY"),
    )
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "ILC 2050 BI data sheet and user manual; BTL listing (4.10.4.34)",
        "Phoenix Contact Emalytics product pages",
        "PLCnext Info Center: REST data interface, OPC UA server",
        "PLCnext Community forum (BACnet roadmap answers)",
    )


    def network_notes(self, devices: list[dict]) -> list[Finding]:
        raw = [d["address"] for d in devices if int(d["device_instance"]) == 4194303]
        if not raw:
            return []
        return [Finding("warn", "empro_default_instance", "Phoenix device(s) at instance 4194303: EMpro meters ship "
                        "at this value and it must be changed (it is also BACnet's 'unset' wildcard).", raw,
                        "Give each meter a unique instance in its web page or tool.", status="VERIFIED")]


PROFILE = Phoenix()

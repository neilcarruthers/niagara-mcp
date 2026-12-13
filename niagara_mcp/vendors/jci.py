"""Johnson Controls: Facility Explorer (FX-PC field controllers configured with CCT, FX80/FX90 Niagara
supervisors) and Metasys (NAE/NCE/NIE/SNE/SNC network engines, CG/CV/CCE, FEC/FAC/VMA, IOM/XPM field
controllers, TEC3000 thermostats, and the Metasys Server REST API).
Research: 2026-12, see guides/jci.md.

The REST actions follow JCI's published v6 OpenAPI page (base /api/v6, POST /login -> accessToken, then
"Authorization: Bearer"). Paths and parameters were checked against that page (round 4), but nothing has
been run against a real server, so the actions stay LIKELY and pass the JSON through as-is. They run on
ADS/ADX/OAS servers only, never on engines.

Compat rules use field="firmware": the engine and OAS PICS print Firmware Revision = the Metasys release
(9.0, 10.0, 12.0) and Application Software Version "Not Applicable". That the Metasys "Firmware Version"
attribute is BACnet Firmware_Revision is inferred (the PICS Device tables do not list property 44).
"""

from __future__ import annotations

from dataclasses import replace

import re
from typing import Any

from .base import ApiAction, ApiError, CheckContext, CompatRule, Finding, HttpApi, ProductLine, VendorProfile

# FX lines stay first so FX detection is unchanged.
# FX-SL... are the FX Server catalogue numbers in BTL listing 31541 (FX-SL000-0 ... FX-SLUNL); whether a
# station reports them or a Niagara string as Model_Name is not known.
FX_SUPERVISOR_RE = r"\bFX\s?-?(80|90)\b|\bFX-SC\d|\bFX\s*Server\b|\bFX-SL(\d{3}|UNL)"
# Metasys network engines (F4-SNC is the FX-branded SNC; it is a Metasys engine, not a Niagara station).
ENGINE_RE = r"\b(MS-|M4-|F4-)?(NAE|NCE|NIE|SNE|SNC|LCS)\d{2,5}"
TEC_RE = r"\bTEC3\d{3}"
METASYS_LINES = ("metasys_engine", "metasys_field", "tec3000")

# TEC3000 BACnet objects, LIT-12011956 Table 3 (610-series, BTL 24345, software 1.0) [VERIFIED names], in the
# tagger's words. Not confirmed on TEC3000 Color (TEC36xx-13..16-000, BTL 30374, software 10.3).
TEC3000_HINTS = {
    "EFF-ZNT": "zone air temp", "EFF-SETPOINT": "zone air temp effective sp",
    "CLGOCC-SP": "zone air temp cool occupied sp", "HTGOCC-SP": "zone air temp heat occupied sp",
    "CLGUNOCC-SP": "zone air temp cool unocc sp", "HTGUNOCC-SP": "zone air temp heat unocc sp",
    "NET-OCC": "occupied cmd",
}

RELEASE_WARNING = ("Metasys commands clear part of the priority array: a State 0/State 1 command on a BV releases "
                   "priorities 9-15 and then writes at 16; Release All releases 3-15 (CCT 15.0), while the local "
                   "controller display's Release All releases 3-5 and 7-16, never 6. Priority 8 is the Metasys "
                   "operator-override slot. So a write at 9-15 can be wiped by a normal operator command, and a "
                   "write at 8 looks like an operator override. 11 and 13 carry JCI feature names in the REST "
                   "priority list (Demand Limiting, Load Rolling; that DLLR writes there is UNVERIFIED); 3, 4, 9, 10, "
                   "12 and 14 are titled 'Application'. Re-read after writing (VERIFIED: CCT Help 15.0 / 13.1 command "
                   "pages, Local Controller Display Guide 13.0, Metasys REST v6 priority list).")

# ---- Metasys REST API (ADS/ADX/OAS, v6)
API = "/api/v6"
GUID_RE = r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}"
LIMITS = ("JCI limits: poll at most 750 points per engine, no faster than once a minute, 20 batch calls a "
          "minute per server; a 403 can mean too many calls. Needs a Metasys user with Access Type = API "
          "(not Standard/Tenant) who has accepted the Metasys terms and conditions, and, for object and "
          "attribute reads, the M4-APIMOCMD Monitoring and Commanding licence. ADS/ADX/OAS only (not engines, "
          "not MVE sites).")


def _login(api: HttpApi) -> str:
    if api.user is None:
        raise ApiError("config", "Metasys needs user_env and password_env naming a Metasys account whose Access "
                                 "Type is API (Standard and Tenant accounts cannot use the API).")
    try:
        out = api.login_post(API + "/login", {"username": api.user, "password": api.password or ""})
    except ApiError as exc:
        if exc.kind == "auth":
            raise ApiError("auth", "Metasys login refused. Check the user, its password, that its Access Type "
                                   "is API, and that the user has accepted the Metasys terms and conditions (JCI: "
                                   "without that it cannot use the API).") from None
        if exc.kind == "not_found":
            raise ApiError("not_found", "No /api/v6/login on this host. The v6 API runs on a Metasys Server "
                                        "(JCI names v6 for Metasys 15 and 16; 14.x per its version index, support "
                                        "matrix not readable), never on engines.") from None
        raise
    tok = out.get("accessToken") if isinstance(out, dict) else None
    if not tok:
        raise ApiError("auth", "Metasys did not return an accessToken.")
    return str(tok)


def _val(value: Any, what: str, pattern: str) -> str:
    s = str(value if value is not None else "").strip()
    if not re.fullmatch(pattern, s):
        raise ApiError("params", f"{what}: {s!r} is not valid")
    return s


def _page(params: dict) -> dict:
    q: dict = {}
    if params.get("page") is not None:
        q["page"] = int(_val(params["page"], "page", r"[1-9]\d{0,5}"))
    if params.get("page_size") is not None:
        q["pageSize"] = int(_val(params["page_size"], "page_size", r"[1-9]\d{0,3}"))
        if q["pageSize"] > 1000:
            raise ApiError("params", "page_size: 1-1000")
    return q


def _get(api: HttpApi, path: str, query: dict | None = None) -> Any:
    api.token = _login(api)
    try:
        return api.get(API + path, query or None)
    except ApiError as exc:
        if exc.kind == "auth":
            raise ApiError("auth", "Metasys refused the request after login (HTTP 401/403). A 403 can also mean "
                                   "too many calls, or a missing M4-APIMOCMD licence.") from None
        raise


def _network_devices(api: HttpApi, params: dict) -> Any:
    if params.get("id"):
        return _get(api, f"/networkDevices/{_val(params['id'], 'id', GUID_RE)}/networkDevices", _page(params))
    return _get(api, "/networkDevices", _page(params))


def _object_id(api: HttpApi, params: dict) -> Any:
    fqr = _val(params.get("fqr"), "fqr", r"[^\x00-\x1f]{3,400}")
    if ":" not in fqr:
        raise ApiError("params", "fqr: a fully qualified reference such as 'adx:nae23/Programming.AV1'")
    return _get(api, "/objects/identifiers", {"fqr": fqr})


def _attribute(api: HttpApi, params: dict) -> Any:
    oid = _val(params.get("id"), "id", GUID_RE)
    attr = _val(params.get("attribute") or "presentValue", "attribute", r"[A-Za-z][A-Za-z0-9]{1,60}")
    return _get(api, f"/objects/{oid}/attributes/{attr}")


def _alarms(api: HttpApi, params: dict) -> Any:
    oid = _val(params.get("id"), "id", GUID_RE)
    nd = str(params.get("network_device") or "").strip().lower() in ("1", "true", "yes")
    kind = "networkDevices" if nd else "objects"
    return _get(api, f"/{kind}/{oid}/alarms", _page(params))


def _equipment(api: HttpApi, params: dict) -> Any:
    if params.get("id"):
        return _get(api, f"/equipment/{_val(params['id'], 'id', GUID_RE)}/points", _page(params))
    return _get(api, "/equipment", _page(params))


class JohnsonControls(VendorProfile):
    id = "jci"
    name = "Johnson Controls (Metasys, Facility Explorer)"
    aliases = ("metasys", "facility explorer", "fx", "johnson controls")
    # 5 = "Johnson Controls, Inc." (Metasys engine help: "The Johnson Controls Vendor ID is 5"),
    # 107 = "JCI Systems Integration Services" [VERIFIED]. What FX-PC devices report is not documented.
    vendor_ids = (5, 107)
    # "JCI" is what an NAE45 answered as Vendor_Name on the wire; "Johnson Controls(R)" is the PICS spelling
    vendor_name_re = r"johnson\s*controls|facility\s*explorer|\bJCI\b"
    product_lines = (
        ProductLine("fx_pc", "FX-PC field controller (PCG general, PCV VAV, PCA advanced, PCX expansion)",
                    r"\b(FX|CH)-PC[GVAX]\d{4}",
                    notes="Configured in CCT (.caf application files). MS/TP by default, N2 switchable with CCT 13+. "
                          "PCA4911 and PCV1930 are BACnet/IP and BACnet/SC. A Release Mode 10.4 CAF cannot go into "
                          "an MS/TP FX-PCG/PCV/PCA; download Main and Boot code before the CAF.",
                    status="VERIFIED",
                    quirks={"max_apdu": "writable (any value above 50); a wrong value 'can cripple the bus' on MS/TP",
                            "segmentation": "window 1", "cov": "COV, COVP and COVU",
                            "status": "VERIFIED for PCA4911/PCV1930 and PCA2513/3613 (PICS text: window size 1, "
                                      "Max_APDU writable above 50); no PICS found for FX-PCG / PCV16xx/18xx"}),
        ProductLine("fx_supervisor", "FX80 / FX90 supervisory controller or FX Server (Niagara)",
                    FX_SUPERVISOR_RE, role="supervisor", niagara=True,
                    notes="FX Workbench does not program FX-PC logic; CCT does. FX 14.15 is the FX80's last LTS release. "
                          "BTL: FX80 and FX90 are B-BC, FX Server (FX-SL...) is B-AWS, all at 14.14.3. FX 14.x follows "
                          "Niagara 4.x (14.15.5 = N4.15u5). CISA ICSA-25-219-02: FX80/FX90 on FX 14.10.10 and 14.14.1 "
                          "are affected by CVE-2025-43867, fixed in 14.10.11 and 14.14.2 (which BACnet property "
                          "carries the FX version is not documented, so there is no automatic check).",
                    status="VERIFIED"),
        ProductLine("metasys_engine", "Metasys network engine (NAE/NCE/NIE, SNE/SNC, F4-SNC, NAE85/LCS85)",
                    ENGINE_RE, role="supervisor", niagara=False,
                    notes="Not Niagara: engineered in SCT. To a BACnet client the engine is ONE gateway device: "
                          "N2, LON, field-bus and BACnet points it integrates appear as its own objects with NEW "
                          "instance numbers (match on name/description, not instance), and the integrated devices' "
                          "Device objects are not mapped. Mapped objects only appear if the engine's 'BACnet "
                          "Integrated Objects' is set to 'Include in Object List'. Routing to the MS/TP field bus "
                          "is normally not enabled (JCI: third parties 'only view mapper objects'; the Routing Mode "
                          "default is not printed), so the FEC/VMA/CG devices behind it are usually invisible. Firmware "
                          "Revision is the Metasys release (PICS: 9.0, 10.0). N2 points "
                          "(including ADF/ADI/BD data points) appear as AI/AO/BI/BO, so AI does not mean a physical "
                          "input. BTL: NAE/NCE/NIE B-BC + B-RTR (8.1); SNE/SNC B-BC + B-RTR (10.1); F4-SNC 12.0 and "
                          "NAE85 14.1.3 add B-SCHUB.",
                    status="VERIFIED", model_status="VERIFIED",
                    quirks={"segmentation": "transmit and receive, window 127 (NAE/NCE PICS v9)",
                            "max_apdu": "property 62 is writable but applies only after a reboot; the PICS prints no "
                                        "range or default, so read it live",
                            "apdu_timeout": "JCI recommends 6000 / 10000 / 20000 ms for high / medium / low "
                                            "network sensitivity",
                            "encoding": "Site BACnet Encoding Type defaults to UTF-8 (forced at 13.0); a wrong "
                                        "encoding breaks string writes and alarm acknowledgements",
                            "time_sync": "accepts BACnet TimeSync only when no SNTP server is set; wildcard times "
                                         "rejected"}),
        ProductLine("metasys_oas", "Metasys Open Application Server (OAS)", r"\bM4-OAS(STD|MIN)", role="supervisor",
                    niagara=False, status="VERIFIED",
                    notes="A Windows / SQL Server Metasys server, not an engine and not Niagara. Model strings "
                          "M4-OASSTD-0 and M4-OASMIN-0 are from its PICS (12.0): firmware 12.0, protocol revision 18, "
                          "B-BC plus B-SCHUB. It manages up to 200 BACnet/IP and BACnet/SC devices directly, MS/TP "
                          "only through a router, and up to 2 engines. It hosts the Metasys REST API.",
                    quirks={"segmentation": "window 127 (OAS PICS 13.0)"}),
        ProductLine("metasys_field", "Metasys field controller (CGM/CGE, CVM/CVE, CCE, FEC/FAC, VMA, IOM, XPM)",
                    r"\b(MS-|M4-|F4-)?(FEC|FAC|VMA|CGM|CGE|CVM|CVE|CCE|IOM|XPM)\d{3,5}", status="VERIFIED",
                    notes="Configured with CCT like FX-PC. CGE (FW 11.0.0.729) and CCE (FW 12.0.1.34) are B-AAC on "
                          "BACnet/IP and BACnet/SC; CVM is B-AAC on MS/TP only; MS-FAC2513/3613 B-AAC (12.0.1.34); "
                          "VMA16/18 B-ASC (FW 6.2). CGM is MS/TP (MAC 4-127) or N2 (1-254), set on three rotary "
                          "switches; CGE needs an engine at 9.0 or later. XPM expansion sits on the SA or FC bus. "
                          "Usually behind an engine, which normally does not route to MS/TP. BTL lists MS-FEC2511 "
                          "with FX-PCG2511 (24358) and MS-FAC2611/2612 with FX-PCA2611/2612 (24011) as one product.",
                    quirks={"max_apdu": "not in the BTL listings; FEC-generation parts are LIKELY like FX-PCA "
                                        "(writable, above 50)",
                            "segmentation": "LIKELY window 1 (as FX-PCA); not in the BTL listings and no FEC/FAC "
                                            "PICS found"}),
        ProductLine("tec3000", "TEC3000 series thermostat (TEC33xx / TEC36xx)", TEC_RE, role="thermostat",
                    status="VERIFIED", name_hints=TEC3000_HINTS,
                    notes="BACnet MS/TP or N2, field-selectable. Defaults: MAC 4, device instance 1, baud Auto, "
                          "UCS-2 encoding. After a firmware update the mode goes to Control Off. 'Map All' on an "
                          "NAE can abort; map points individually. Object instances (e.g. EFF-ZNT AV:29701) and "
                          "the name hints are from the 610-series bulletin (BTL 24345, software 1.0, B-ASC); TEC3000 "
                          "Color (TEC36xx-13..16-000, BTL 30374, software 10.3, B-AAC) is a later software generation "
                          "on which they are UNCONFIRMED. Priority arrays are not documented for TEC3000 value "
                          "objects: from an NAE the bulletin uses Change Default and says the last command 'that "
                          "does not use priority' wins, so do not expect a prioritized write to behave as on a "
                          "controller output."),
    )
    # CCT naming grammar: ZN-T, ZNT-SP, OA-H, ZN-Q, SF-C, HTG-O, SF-S (VERIFIED examples; the suffix rule is
    # inferred from them). Only tokens the built-in vocabulary does not already have.
    abbrev = {"h": ["humidity"], "q": ["co2"], "c": ["cmd"], "o": ["cmd"], "s": ["status"],
              "dap": ["discharge", "air", "pressure"], "effdat": ["effective", "discharge", "air", "temp"]}
    quirks = {
        "priorities": {1: "manual life safety", 2: "automatic life safety", 5: "critical equipment",
                       6: "minimum on/off", 7: "heavy equipment delay", 8: "operator override (CCT/Metasys)",
                       11: "user defined; Metasys API name 'demand limiting' (DLLR use UNVERIFIED, enum name only)",
                       13: "user defined; Metasys API name 'load rolling' (DLLR use UNVERIFIED, enum name only)",
                       15: "scheduling", 16: "default"},
        "priorities_status": "VERIFIED (CCT Help 15.0, Command Priority Levels; writePriorityEnumSet in the "
                             "Metasys REST API, whose member IDs 0-16 equal the BACnet priority number). 3, 4, 9, 10, "
                             "12 and 14 are 'user defined' in CCT and titled 'Application' in the REST list; they are "
                             "left out of the table because no Metasys feature is named for them",
        "metasys_release": RELEASE_WARNING,
        "priority_advice": "there is no safe 'spare' slot to suggest. Ordinary Metasys commands release ranges of "
                           "the array (Release All 3-15; a binary State 0/1 command 9-15), so an override at 9-15 "
                           "can be cleared by a normal operator command. Agree the priority with whoever runs the "
                           "Metasys site.",
        "cov_note": "CCT: on controllers with more than 100 AV objects points may not refresh; JCI's fix is "
                    "'Use COV Min Send Time' = False (VERIFIED, CCT troubleshooting). Keep COV traffic at or below "
                    "500 per minute per MS/TP network (VERIFIED, JCI MS/TP bulletin)",
        # Device-object properties printed in the NAE/NCE PICS v9 and the FX-PCA2513/3613 and PCA4911/PCV1930 PICS.
        "proprietary_properties": {
            2583: "CPU_USAGE", 2581: "MEMORY_USAGE", 2582: "OBJECT_MEMORY_USAGE", 2584: "FLASH_USAGE",
            2395: "ESTIMATED_FLASH_AVAILABLE", 651: "COV_TRANSMITS_PER_MINUTE (engine: COV_TRANSMIT_RATE)",
            650: "COV_RECEIVE_RATE (engine)", 745: "BACNET_BROADCAST_RECEIVE_RATE", 847: "JCI_STATUS", 512: "STATUS",
            32527: "ITEM_REFERENCE", 1320: "PCODE", 3929: "COV_MIN_SEND_TIME (FX-PCA, writable 10-255)",
            4513: "SAB_DEVICE_STATUS_LIST (FX-PCA)", 3653: "SUPERVISORY_DEVICE_ONLINE (FX-PCA)",
            3652: "SUPERVISOR_MAC_ADDRESS (FX-PCA)", 4400: "FC_BUS_COMMUNICATION_MODE (FX-PCA)",
            32578: "BACNET_ENCODE_TYPE (FX-PCA)", 4307: "ROUTING_MODE (FX-PCA, 0-2)",
            4302: "BACNET_INTEGRATED_OBJECTS (FX-PCA)", 787: "NEXT_AVAILABLE_OID (FX-PCA)",
            579: "SEND_I_AM_RATE (FX-PCA)", 2580: "BOARD_TEMPERATURE (engine)", 2579: "CPU_TEMPERATURE (engine)",
            647: "BATTERY_CONDITION (engine)", 3563: "BATTERY_CHARGING (engine)", 3876: "BIOS_VERSION (engine)"},
        "proprietary_properties_note": "Device-object property numbers as printed in JCI PICS (VERIFIED as published; "
                                       "not read from a device). One numbering on engines and FX-PC. Older firmware "
                                       "may answer unknown-property, so a read must tolerate errors. FEC/FAC/CG are "
                                       "LIKELY the same (shared PICS template), not confirmed. Documentation only: "
                                       "niagara-mcp does not read them.",
    }
    compat = tuple(replace(r, status="LIKELY") for r in (
        # Version read from the device's firmware revision: the engine PICS prints Firmware Revision 9.0 / 10.0
        # (= the Metasys release) and BTL lists builds such as 8.1.0.2572 and 10.1.0.1757.
        # (?!\d) rather than \b after the hardware revision so "MS-NAE5520-3E" (E suffix) still matches.
        CompatRule("nae_small_last", "NAE35/NAE45/NCE25: last supported release is 9.0.7+ (-0/-2 hardware); no "
                   "10.x. JCI's successors are the SNC and SNE", model_re=r"\b(NAE35|NAE45|NCE25)", field="firmware",
                   level="info", fix="Plan a move to SNE/SNC (NAE35 -> SNE1050/1100/2200, NAE45 -> SNE1100/2200).",
                   source="Metasys System Configuration Guide 12.0, Table 1"),
        CompatRule("nie_small_last", "NIE29/39/49 are discontinued; last release 9.0.7+", model_re=r"\bNIE[234]9",
                   field="firmware", level="info", source="Metasys System Configuration Guide 12.0, Table 1"),
        CompatRule("nae55_1", "NAE55xx-1 hardware is not supported from Metasys 10.0", model_re=r"\bNAE55\d{2}-1(?!\d)",
                   field="firmware", level="info",
                   source="LIT-1201531 R11.0; System Configuration Guide 12.0"),
        CompatRule("nae55_2_last", "NAE55xx-2 hardware stops at Metasys 11.0 (only NAE55xx-3 runs 12.0)",
                   model_re=r"\bNAE55\d{2}-2(?!\d)", field="firmware", level="info",
                   source="System Configuration Guide 12.0; Network and IT Guidance 13.0"),
        CompatRule("nae55_3_last", "NAE55xx-3 hardware stops at Metasys 12.0 (N/A at 13.0)",
                   model_re=r"\bNAE55\d{2}-3(?!\d)", field="firmware", level="info",
                   source="Network and IT Guidance 13.0"),
        CompatRule("nae85_child_12", "At 12.0 an NAE85 can only be a Site Director; JCI says not to upgrade child "
                   "NAE85s to 12.0. This one reports 12.x: check it is the Site Director. NAE85 is a supported "
                   "engine again at 13.0", model_re=r"\bNAE85", field="firmware", min_version="12.0",
                   max_version="13.0", level="info",
                   source="System Configuration Guide 12.0, Table 1 footnote; Network and IT Guidance 13.0"),
    ))  # LIKELY: which Device property holds the version is inferred, not read from a device
    tools = {
        "CCT (Controller Configuration Tool)": "FX-PC and Metasys field controllers; application files .caf "
                                               "(format not public), tool backups .bak; no documented CSV point export",
        "SCT / SCT Pro (System Configuration Tool)": "Metasys engine/server archives (SQL Server database; no "
                                                     "open export format documented); N2 points imported from PRN "
                                                     "files. SCT help: SQL Server must be on the SCT computer and "
                                                     "'Export Database' moves an archive to an older SQL Server",
        "Metasys UI / Site Management Portal / JCT": "operation, engineering (SMP Expert view), spaces/equipment",
        "FX Workbench / FX Server": "Niagara-based supervisor engineering",
        "MAP Gateway": "commissioning and monitoring for PCA/PCG/PCV (PCA4911/PCV1930 from release 4.2)",
        "FX Builder / FX Tools Express": "legacy FX controllers over N2",
        "MS-FIT100": "field inspection tool (bus health)",
    }
    api_actions = (
        ApiAction("network_devices", "Metasys Server REST v6: list network devices (engines, field devices), or "
                                     "the children of one (id). Each item carries firmwareVersion, "
                                     "productVersion and ipAddress. params: id (GUID, optional), page, page_size "
                                     "(1-1000). " + LIMITS, _network_devices, ("id", "page", "page_size"), status="LIKELY"),
        ApiAction("object_id", "Metasys Server REST v6: GUID of an object from its fully qualified reference, e.g. "
                               "'adx:nae23/Programming.AV1' (Site:Engine/Trunk.Device.Point). params: fqr. " + LIMITS,
                  _object_id, ("fqr",), status="LIKELY"),
        ApiAction("read_attribute", "Metasys Server REST v6: one attribute of an object (default presentValue). "
                                    "params: id (GUID), attribute. Counts toward the 750-points-per-engine, "
                                    "once-a-minute poll limit. " + LIMITS, _attribute, ("id", "attribute"),
                  status="LIKELY"),
        ApiAction("alarms", "Metasys Server REST v6: alarms of an object, or of a network device with "
                            "network_device=true. params: id (GUID), network_device, page, page_size. " + LIMITS,
                  _alarms, ("id", "network_device", "page", "page_size"), status="LIKELY"),
        ApiAction("equipment", "Metasys Server REST v6: list equipment, or the points of one equipment (id). "
                               "The list (GET /equipment) is deprecated from Metasys 15.0 in favour of JCI's 'Get "
                               "equipment tree' operation; it is still in v6 but may go away. The points call is not "
                               "marked deprecated. params: id (GUID, optional), page, page_size (1-1000). " + LIMITS,
                  _equipment,
                  ("id", "page", "page_size"), status="LIKELY"),
    )
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "FX-PC Series Product Bulletin LIT-12011657",
        "FX-PCA4911 / FX-PCV1930 PICS LIT-12013127",
        "CCT Help 15.0 (Command Priority Levels, Binary Value Commands, Device Information Screen, Backup Files)",
        "PCA3613 Installation Guide (setting the device address)",
        "BTL Listing 31547 FX90",
        "BACnet Controller Integration Technical Bulletin LIT-1201531 (10.1, 11.0)",
        "Metasys System Configuration Guide 12.0; Network and IT Guidance 13.0",
        "NAE/NCE PICS LIT-1201532 v9; BTL listings 30072, 30512, 30918, 31410, 31274, 31276, 31562, 24540",
        "TEC3000 Series Technical Bulletin LIT-12011956",
        "Metasys REST API v6 (jci-metasys.github.io/api-landing)",
        "Round 4: NAE/NCE PICS v9 Device table and Segmentation; FX-PCA2513/3613 and PCA4911/PCV1930 PICS Device "
        "tables; OAS PICS 12.0 / 13.0; Metasys Config Guide 12.0 and 13.0.50 (engine and server comparison)",
        "Round 4: BTL listings 24358, 24011, 30425, 31519, 30374, 24345, 31541, 31548",
        "Round 4: FAC2611 Installation Guide (N2 address above 127); Verasys BACnet MS/TP Communications",
        "Round 4: Security Administrator TB 12.0 (REST API user); SCT Installation 16.0 (SQL Server Software)",
        "Round 4: CISA ICSA-25-219-02; Tenable NNM plugins 764897-764907 (NAE model strings)",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        key = ctx.product_line.key if ctx.product_line else ""
        if key in METASYS_LINES:
            out.append(Finding("info", "metasys_release_range", RELEASE_WARNING,
                               fix="For temporary writes on a Metasys site 10, 12 or 14 avoid the two slots with a "
                                   "Metasys feature name (11, 13), but a State command or Release All still clears "
                                   "them (our suggestion, not a JCI statement). Re-read the priority array afterwards "
                                   "to see if it was released.", status="VERIFIED"))
        if key == "metasys_engine":
            out.append(Finding("info", "metasys_gateway", "This is a Metasys engine: its objects are mapped copies "
                               "of field points with new instance numbers, and MS/TP routing is normally not "
                               "enabled (JCI: third parties 'only view mapper objects'). If "
                               "mapped points are missing, set the engine's 'BACnet Integrated Objects' to 'Include "
                               "in Object List'. After a device IP change the engine needs a restart.",
                               status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        out: list[Finding] = []
        reserved, high, tec_default = [], [], []
        for d in devices:
            model = str(d.get("model") or "")
            if re.search(TEC_RE, model, re.I) and str(d.get("device_instance")) == "1":
                tec_default.append(d["address"])
            if re.search(FX_SUPERVISOR_RE, model, re.I) or re.search(ENGINE_RE, model, re.I):
                continue  # the supervisor / engine itself owns MAC 0
            net, _, mac = str(d["address"]).partition(":")
            if not (net.isdigit() and mac.isdigit()):
                continue
            m = int(mac)
            if m <= 3:
                reserved.append(d["address"])
            elif m > 127:
                high.append(d["address"])
        if reserved:
            out.append(Finding("warn", "reserved_mac", "JCI controller(s) at MS/TP MAC 0-3, which JCI reserves "
                               "(0 for the FC-bus supervisor, 1-3 for peripheral devices); field controllers use "
                               "4-127 (PCA3613 Installation Guide).", reserved, status="VERIFIED"))
        if high:
            out.append(Finding("info", "dip_128", "JCI device(s) at an MS/TP MAC above 127. JCI gives 128-254 to "
                               "subordinate (non-master) devices, and Verasys sensor-bus devices sit there, so this is "
                               "only a problem if a field controller is at that address. FX-PC controllers ship with "
                               "DIP switch 128 ON (wireless mode); JCI warns that one with 128 ON and an address of "
                               "4-127 on a wired bus can make the whole bus inoperable. (In N2 mode switch 128 ON is "
                               "how N2 addresses above 127 are set.)", high,
                               "If this is a field controller on a wired FC bus, set switch 128 OFF and the address "
                               "to 4-127, then power-cycle.", status="LIKELY"))
        if tec_default:
            out.append(Finding("warn", "tec3000_defaults", "TEC3000 thermostat(s) at device instance 1, the factory "
                               "default (factory MAC is 4). Two left at defaults collide on both MAC and instance; "
                               "a second one may not be visible at all.", tec_default,
                               "Give each TEC3000 a unique MS/TP address (4-127) and device instance.",
                               status="VERIFIED"))
        return out


PROFILE = JohnsonControls()

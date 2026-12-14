"""Siemens Smart Infrastructure: Desigo PX (PXC..D), Desigo PXC4/PXC5/PXC7 and the APOGEE-compatible
PXC.A variants, Desigo room automation (PXC3, DXR1, DXR2), APOGEE BACnet panels and PTEC/TEC terminal
controllers, Talon and the Desigo CC management platform. Research: 2026-12 (rounds 3 and 4), see
guides/siemens.md.

No read-only web API is wired up. The Desigo CC Web Service Interface (WSI) logs in with an OAuth2
password grant at /token and keeps the session alive at /heartbeat. Its help names functions (read,
subscribeValues, unsubscribeValues, executePropertyCommand) but gives no URL or verb for them, and the
API description is generated per install, so there is nothing verified to GET. The PXC4/5/7 Haystack
REST API is documented to exist only.
"""

from __future__ import annotations

import math
import re

from .base import CheckContext, CompatRule, Finding, ProductLine, VendorProfile

# APOGEE BACnet PTEC application point names (Descriptor column of app notes 140-1162, VAV app 6601, and
# 140-0944, unit conditioner app 6540) [VERIFIED names; that the Descriptor is the BACnet Object_Name is
# LIKELY]. The 6540 app shares the 6601 naming family. Only names whose meaning the notes state are mapped.
PTEC_HINTS = {
    "ROOM TEMP": "zone air temp",
    "DAY CLG STPT": "zone air temp cool occupied sp", "DAY HTG STPT": "zone air temp heat occupied sp",
    "NGT CLG STPT": "zone air temp cool sp", "NGT HTG STPT": "zone air temp heat sp",
    "DAY.NGT": "occupied cmd",
    "AIR VOLUME": "discharge air flow",
    "CLG FLOW MIN": "discharge air flow cool min sp", "CLG FLOW MAX": "discharge air flow cool max sp",
    "HTG FLOW MIN": "discharge air flow heat min sp", "HTG FLOW MAX": "discharge air flow heat max sp",
    "DMPR COMD": "damper cmd", "DMPR POS": "damper position",
}

# Desigo PX output and value blocks (AO, BO, MO, AVAL, BVAL, MVAL), Desigo V6.3 basic documentation [VERIFIED]
DESIGO_PX_PRIORITIES = {
    1: "safety, local (fire, emergency off, service switch: ValSfty/EnSfty)",
    2: "higher-level safety (smoke extraction) over BACnet via CMD_CTL",
    4: "critical / plant protection (frost, interlocks: ValCrit/EnCrit)",
    5: "higher-level critical over BACnet via CMD_CTL",
    6: "internal: minimum on/off times and switch-on/off delays; not writable externally",
    7: "local manual (manual switch, mode selector: ValSwi/EnSwi)",
    8: "operator: Desigo CC, PXM20 and web client overrides; XWP online test (EnOp/ValOp)",
    14: "program value, superposed control (CMD_CTL / PWR_CTL)",
    15: "program value, local (ValPgm/EnPgm)",
    16: "program value from other PX stations via BACnet references; schedulers (ASCHED/BSCHED/MSCHED)",
}

# APOGEE BACnet field panels (PXC Modular / Compact, firmware 3.x), default command-priority map: Application
# Guide 125-1984 Rev 3 (2013) Table 4 and ALN Field Panel User's Manual 125-3020 [VERIFIED from the manuals, not
# from a live panel]. The map can be changed per panel (System > BACnet > Priorities > Modify).
APOGEE_PRIORITIES = {
    8: "PPCL OPER (operator), panel default",
    10: "PPCL SMOKE, panel default",
    12: "PPCL EMER (emergency), panel default",
    14: "PPCL PDL (peak demand limiting), panel default",
    15: "scheduling in manual 125-3020 (the 2013 guide 125-1984 puts scheduling at 16)",
    16: "PPCL / NONE, TEC tool and (125-1984) scheduling, panel default",
}
APOGEE_PRIORITIES_STATUS = ("VERIFIED as the documented default (Siemens manuals 125-1984 and 125-3020, firmware "
                            "3.x; not read from a live panel). The map is configurable per panel (System > BACnet > "
                            "Priorities > Modify), so check the panel's own priority settings first. "
                            "RELEAS(@EMER, pt) releases only the EMER slot")

PXC_A_RE = r"\bPXC[457]\.[EM]\d+[A-Z]*\.A\b"  # PXC4.E16.A, PXC5.E24.A, PXC7.E400.A
PXC_NEW_RE = r"\bPXC[457]\.[EM]\d"  # PXC7.E400L/M/S, PXC5.E24/E003, PXC4.E16(S), PXC4.M16(S)
APOGEE_CAT_RE = r"\bPXC-?(16|24|36)\b|\bPXC\d{2}\.\d-|\bPXCM\b|\bPXC\s*(Modular|Compact)\b"  # catalogue numbers
# Model_Name "Siemens BACnet EMEC" is what manuals 125-1984 and 125-3020 print for the Device object of an APOGEE
# BACnet field panel (firmware 3.x) [manual-sourced, not a live read]. It does not say Modular or Compact.
APOGEE_EMEC_RE = r"\bBACnet\s+EMEC\b|\bBACnet\s+Field\s+Panel\b"
# Field report (HVAC-Network-Scanner, device_profiles.py, field-verified 2026-04-20): APOGEE PXC Compact (firmware
# "EPXC V3.5.2") and PXC Modular ("PXME V3.5.2") on BACnet/IP both reported Model_Name "Siemens BACnet Field Panel",
# Vendor_Name "Siemens Schweiz" or "Siemens Building Technologies". Third-party report, not our own read.
APOGEE_PXC_RE = APOGEE_CAT_RE + "|" + APOGEE_EMEC_RE
APOGEE_TEC_RE = r"\bP?TEC\b(?!\s*\d)"
# UDP port named as the BACnet/IP and Ethernet P2 default in the 2018 PXC Compact owner's manual 553-104. The 2013
# application guide 125-1984 says the BACnet/IP port is "usually 47808". The two documents are not reconciled.
APOGEE_PORT = 5033


class Siemens(VendorProfile):
    id = "siemens"
    name = "Siemens (Desigo PX / PXC4-5-7 / DXR, APOGEE, Desigo CC)"
    aliases = ("desigo", "apogee", "talon", "desigo cc", "insight")
    # ASHRAE list [VERIFIED]: 7, 9 and 22 = "Siemens Schweiz AG" (formerly Landis & Staefa Division Europe, Siemens
    # Building Technologies Inc., Cerberus AG; former names VERIFIED in the Wireshark 1.2.0 copy of the list);
    # 313 = "Siemens Industry, Inc.". Only 7 is printed in a device document: Desigo PX, PXC3, DXR2 and Desigo CC
    # PICS, and for APOGEE BACnet field panels manuals 125-1984 / 125-3020 (Vendor_Identifier 7, Vendor_Name
    # "Siemens BAU"; the APOGEE PICS print the corporate name "Siemens Industry, Inc." and no number). What PXC4/5/7
    # and PXC.A report is not documented (probably 7: UNVERIFIED), and no device document prints 9, 22 or 313, so
    # all four are claimed and the product line comes from Model_Name.
    vendor_ids = (7, 9, 22, 313)
    vendor_name_re = r"\bsiemens\b"
    product_lines = (
        ProductLine("pxc_a", "Desigo PXC4/5/7 .A (APOGEE-compatible PXC.A, runs PPCL)", PXC_A_RE,
                    notes="North American PXC4.E16.A / PXC5.E24.A / PXC7.E400.A: PPCL programs and P1 FLN on "
                          "COM1-COM3, MS/TP on COM4 (PXC7.E400.A). Priority 8 is the default write priority; only "
                          "numeric, Boolean and enumerated priority arrays. P1 unbundled subpoints: two writers at "
                          "16 = last wins, two at 1-15 = configuration error. BTL 31066 (fw 02.20.155.13 and "
                          "02.20.184.10) lists PXC7.E400.A and PXC4.E16.A as B-BC (PXC7.E400.A also B-BBMD, B-RTR, "
                          "B-SCHUB) with Command and Pulse Converter objects; PXC5.E24.A is not in that listing. "
                          "PICS A6V13495554 exists but was not readable. Desigo CC can only discover a PXC.A, not "
                          "import it from a tools file.",
                    status="VERIFIED",
                    quirks={"priorities": {8: "default write priority (PXC.A web help); PPCL OPER on APOGEE panels",
                                           10: "possibly PPCL SMOKE: the APOGEE firmware 3.x panel default, not "
                                               "confirmed for PXC.A",
                                           12: "possibly PPCL EMER: the APOGEE firmware 3.x panel default, not "
                                               "confirmed for PXC.A",
                                           14: "possibly PPCL PDL: the APOGEE firmware 3.x panel default, not "
                                               "confirmed for PXC.A",
                                           16: "possibly PPCL / NONE: the APOGEE firmware 3.x panel default, not "
                                               "confirmed for PXC.A"},
                            "priorities_status": "VERIFIED for 8 only (PXC.A web help). No PXC.A document gives the "
                                                 "BACnet slots of PPCL SMOKE, EMER, PDL and NONE; 10/12/14/16 are "
                                                 "the default map of APOGEE firmware 3.x panels (125-1984, "
                                                 "125-3020), listed here as UNVERIFIED for PXC.A so they are not "
                                                 "treated as free",
                            "segmentation": "not documented (not in BTL 31066); read it from the device"}),
        ProductLine("pxc_new", "Desigo PXC4 / PXC5 / PXC7 automation station (ABT Site)", PXC_NEW_RE,
                    notes="BTL 31062 (fw 02.20.172.27) and BTL 31202 (fw 02.21.194.15), rev 16: B-BC; PXC5/PXC7 also "
                          "B-BBMD, B-RTR and BACnet/SC hub. PXC4.E16(-2) is BACnet/IP and SC only (its RS485 is Modbus RTU / M-Bus); PXC4.M16 is "
                          "the MS/TP model. Max objects: PXC4 430 (S: 280), PXC5.E24 1200, PXC5.E003 3000 "
                          "(licensed), PXC7.E400S/M/L 1000/2000/5000. PXC5/7 can be BBMD, time master (150 min) "
                          "and life-check device (5 min poll). Desigo CC online import and dynamic objects need "
                          "firmware 2.20.172 or later.",
                    status="VERIFIED",
                    quirks={"segmentation": "not in BTL 31062 or 31202; read it from the device",
                            "cov": "DS-COV-A/B, DS-COVP-A/B, DS-COVU-B (BTL 31062)"}),
        ProductLine("pxc3_dxr2", "Desigo room automation PXC3 / DXR1 / DXR2 (TRA)", r"\bPXC3\.E\d|\bDXR[12]\.[EM]\d",
                    notes="PXC3/DXR2 PICS (MP 1.2, 2016, and SBC 13.21): vendor ID 7; DXR2.E.. = BACnet/IP, "
                          "DXR2.M.. = MS/TP (9600-115200), PXC3 room automation station; protocol rev 13. The PICS "
                          "firmware strings are composite (FW=01.21.31.110;WPC=1.4.130;SVS300.1:SBC=13.21;): only "
                          "the first dotted number is a firmware version. Engineered in ABT Site; DXR2 firmware is "
                          "signed .fmwz and the DXR2 system version must match the ABT library (LIKELY, forum "
                          "reply). DXR1 (DXR1.E.. BACnet/IP, DXR1.M.. MS/TP; one room, HVAC only, ABT Site) is a "
                          "current product per its 2026 datasheet, but no DXR1 PICS was read: the PICS facts here "
                          "are for PXC3 and DXR2.",
                    status="VERIFIED",
                    quirks={"segmentation": "transmit and receive, window 32 (both PXC3/DXR2 PICS; DXR1 not "
                                            "documented)",
                            "cov": "DS-COV-A/B, DS-COVP-A/B, DS-COVU-A/B (PXC3/DXR2 PICS)"}),
        ProductLine("desigo_px", "Desigo PX automation station (PXC..D, PX Modular/Compact; Xworks Plus)",
                    r"\bPXC\d{2,3}(-E)?\.D\b|\bPXC001\.D\b|\bPXC(64|128)-U\b|\bPXA[34]0-W\d",  # PX Modular + BACnet/IP module
                    notes="Desigo V6 PICS: BACnet 1.12. Limits per PXC..D: 1400 COV server subscriptions, "
                          "4000 BACnet objects, trend buffers 64 KB. The Device object carries proprietary "
                          "properties SysSta (system status), OoServ (RUN/STOP), MemStc (memory statistics); "
                          "their property numbers are not published. Values changed online cannot be read back "
                          "into XWP: re-enter them after a station is replaced. Object names follow the Technical "
                          "Designation Site:Level'Level'Object.Pin (max 80 characters).",
                    status="VERIFIED",
                    quirks={"segmentation": "transmit and receive, window 4 (Desigo V6.1 PICS): large RPM replies "
                                            "are slow",
                            "cov": "DS-COV-A/B, DS-COVP-A/B, DS-COVU-A/B; 1400 subscriptions per station",
                            "priorities": DESIGO_PX_PRIORITIES,
                            "priorities_status": "VERIFIED (Desigo V6.3 basic documentation, blocks AO/BO/MO/AVAL/"
                                                 "BVAL/MVAL); 3 and 9-13 are not used by Desigo; '17' is DefVal",
                            "input_override": "input blocks are overridden with OoServ and DefVal, not the "
                                              "priority array"}),
        ProductLine("apogee_tec", "APOGEE BACnet TEC / PTEC terminal equipment controller (MS/TP)", APOGEE_TEC_RE,
                    notes="Application number in AO2 APPLICATION, MS/TP MAC in AO1 CTLR ADDRESS (factory 255 in app "
                          "6601 VAV, 99 in app 6540 unit conditioner). Point numbers equal object instances. Names are "
                          "upper-case abbreviations with spaces and dots (DAY CLG STPT, HEAT.COOL).",
                    status="VERIFIED", name_hints=PTEC_HINTS,
                    quirks={"segmentation": "none: the PTEC/ATEC PICS 149-1033 says the terminal controllers cannot "
                                            "transmit or receive segmented messages",
                            "priorities": APOGEE_PRIORITIES,
                            "priorities_status": "This is the default map of the APOGEE field panel that commands "
                                                 "the TEC (manuals 125-1984 and 125-3020; configurable per panel); "
                                                 "there the TEC tool writes at 16 and the TEC application is the "
                                                 "relinquish default. That a PTEC's own priority array is used the "
                                                 "same way is UNVERIFIED"}),
        ProductLine("apogee_pxc", "APOGEE PXC Modular / PXC Compact field panel (BACnet ALN)", APOGEE_PXC_RE,
                    notes="Device object per Siemens manuals 125-1984 (2013) and 125-3020 (firmware 3.x; manuals, "
                          "not a live read): Vendor_Identifier 7, Vendor_Name 'Siemens BAU', Model_Name 'Siemens "
                          "BACnet EMEC' (it does not say Modular or Compact), Object_Name max 30 characters; the "
                          "PICS print the corporate name 'Siemens Industry, Inc.'. BACnet/IP UDP port: the 2018 "
                          "owner's manual 553-104 gives 5033 as the default, the 2013 application guide 125-1984 "
                          "says 'usually 47808'; the two are not reconciled, so try both. P2 Ethernet and BACnet/IP "
                          "panels cannot talk to each other. PXC Compact: B-BC (some MS/TP models B-AAC), BTL from "
                          "firmware 3.0, MS/TP 9600-115.2k. Changing the ALN type coldstarts the panel. PPCL "
                          "priorities OPER > SMOKE > EMER > PDL > NONE map to BACnet slots that can be changed per "
                          "panel. Desigo CC needs PXC firmware 3.5.5 or later for BACnet 3.x panels; MBC/MEC "
                          "'Power' panels look like third-party BACnet devices to it.",
                    status="VERIFIED",
                    quirks={"bacnet_ip_port": f"{APOGEE_PORT} (owner's manual 553-104, 2018) or 47808 (application "
                                              "guide 125-1984, 2013): not reconciled",
                            "max_apdu": "1497 in the Device object table of manual 125-3020 (firmware 3.x); read "
                                        "Max_APDU_Length_Accepted from the panel to confirm",
                            "segmentation": "both, Max_Segments 32 (manual 125-3020 Device object); window 32 "
                                            "(PXC Compact UEC PICS, fw 3.2.2)",
                            "cov": "DS-COV-A/B, DS-COVU-A/B",
                            "priorities": APOGEE_PRIORITIES,
                            "priorities_status": APOGEE_PRIORITIES_STATUS}),
        ProductLine("desigo_cc", "Desigo CC management platform", r"\bDesigo\s*CC\b|^Insight$", role="supervisor",
                    notes="Not Niagara. BACnet client/workstation (window 32 in the Desigo PICS). Supports Desigo PX "
                          "2.37+ over BACnet/IP. Web Service Interface: OAuth2 password grant at /token, /heartbeat, "
                          "10 min session timeout, SignalR push.",
                    status="VERIFIED", quirks={"segmentation": "window 32 (Desigo V6.1 PICS)"}),
        ProductLine("talon", "Talon (Siemens Solutions Partner channel)", r"\bTalon\b",
                    notes="Sold through independent Solutions Partners (formerly Staefa dealers); BACnet-based "
                          "since 2008, LonTalk before. The 2008 source does not mention APOGEE, so the relationship "
                          "is not documented.",
                    status="LIKELY"),
    )
    quirks = {
        "max_apdu": "not readable in any Siemens PICS (APOGEE manual 125-3020 prints 1497 for field panels): read "
                    "Max_APDU_Length_Accepted from the device",
        # Used when the product line is unknown or has no table of its own, so each entry names its family.
        "priorities": {8: "operator overrides (Desigo CC, PXM20, web); APOGEE PPCL OPER; PXC.A default write",
                       10: "APOGEE field panels: PPCL SMOKE (default map)",
                       12: "APOGEE field panels: PPCL EMER (default map)",
                       14: "APOGEE field panels: PPCL PDL (default map); Desigo PX: program value, superposed control",
                       15: "Desigo PX: local program value; APOGEE field panels: scheduling (manual 125-3020)",
                       16: "Desigo PX: BACnet references and schedulers; APOGEE field panels: PPCL / NONE"},
        "priorities_status": "VERIFIED per family (Desigo V6.3 blocks; APOGEE manuals 125-1984 and 125-3020, default "
                             "map, configurable per panel; PXC.A web help for 8). Not documented for PXC4/5/7, PXC3 "
                             "and DXR. Writing at 8 collides with Siemens operator overrides. No Siemens document "
                             "names a slot for third-party overrides",
        "apogee_bacnet_ip_port": f"APOGEE BACnet/IP panels: UDP {APOGEE_PORT} per the 2018 owner's manual, 'usually "
                                 "47808' per the 2013 application guide; scan both",
    }
    exclude = (
        {"pattern": r"^(CTLR ADDRESS|APPLICATION)$", "reason": "APOGEE PTEC/TEC address or application number"},
    )
    compat = (
        CompatRule("pxc457_dcc_import", "Desigo CC online import and dynamic BACnet objects of PXC4/5/7 need "
                   "firmware 2.20.172 or later", model_re=PXC_NEW_RE, field="firmware", max_version="2.20.172",
                   fix="Update the station firmware in ABT Site, or import offline (.s1x).", level="info",
                   source="Desigo CC help, Desigo Automation import"),
        CompatRule("pxc_compact_btl", "APOGEE PXC Compact is BTL-certified only from firmware 3.0",
                   model_re=r"\bPXC-?(16|24|36)\b|\bPXC\d{2}\.\d-|\bPXC\s*Compact\b", field="firmware", max_version="3.0", level="info",
                   source="PXC Compact for BACnet 149-206"),
        CompatRule("pxc_compact_fln_ip", "PXC-16/24 on a BACnet/IP ALN with an FLN need firmware 3.1 or later",
                   model_re=r"\bPXC-?(16|24)\b", field="firmware", max_version="3.1", level="info",
                   source="PXC Compact Owner's Manual 553-104"),
        CompatRule("pxc36_fln_ip", "PXC-36 on a BACnet/IP ALN with an FLN needs firmware 3.2 or later",
                   model_re=r"\bPXC-?36\b", field="firmware", max_version="3.2", level="info",
                   source="PXC Compact Owner's Manual 553-104"),
    )
    tools = {
        "ABT Site": "PXC4/5/7, PXC3, DXR1, DXR2 configuration and programming; projects import into Desigo CC as .s1x "
                    "(format not published)",
        "ABT Go": "mobile commissioning and I/O test",
        "Xworks Plus (XWP)": "Desigo PX CFC programming; EXP export (2.37+), EXP + ZIP (4.0+); format not published",
        "Desigo CC": "management platform; field import of SiB-X XML, CSV, SIBX, EXP, XLSX, S1X, ZIP, CFG and EDE",
        "Insight / Desigo CC APOGEE export utility": "reads an APOGEE BACnet field panel database",
        "DXR2 firmware": "signed .fmwz files (LIKELY)",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "BTL Listings 31062 and 31202 Desigo PXC7/5/4; BTL Listing 31066 APOGEE PXC7.A / PXC4.A",
        "Desigo V6.1 BACnet PICS CM110665en_11; PXC3/DXR2 PICS CM110665en_06 (MP 1.2) and SBC 13.21",
        "BACnet for APOGEE Systems Application Guide 125-1984 Rev 3 (2013); APOGEE BACnet ALN Field Panel User's "
        "Manual 125-3020 (Device object, command priorities)",
        "APOGEE PTEC/ATEC PICS 149-1033; DXR1 datasheet A6V11393933 and room automation range description",
        "Desigo V6.3 basic documentation A6V11602351 (blocks, TD/UD, limits, operating states)",
        "PXC Compact Owner's Manual 553-104; PXC Compact for BACnet 149-206; PXC Compact UEC PICS 149-837",
        "BACnet PTEC app notes 140-1162 (6601) and 140-0944 (6540)",
        "Desigo CC engineering help (WSI, priority mapping, compatibility list)",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        key = ctx.product_line.key if ctx.product_line else ""
        addr = ctx.find(r"^CTLR ADDRESS$")
        app = ctx.find(r"^APPLICATION$")
        if addr and app:
            v = (ctx.current.get(app[0]["id"]) or {}).get("value")
            num = f" {int(v)}" if isinstance(v, (int, float)) and math.isfinite(v) else ""
            msg = (f"This device carries CTLR ADDRESS and APPLICATION: it is an APOGEE BACnet PTEC/TEC running "
                   f"application{num}.")
            if key != "apogee_tec":
                msg += " Its model name did not identify it, so the PTEC point names were not applied."
            out.append(Finding("info", "ptec_fingerprint", msg, [addr[0]["name"], app[0]["name"]], status="VERIFIED"))
            a = (ctx.current.get(addr[0]["id"]) or {}).get("value")
            if isinstance(a, (int, float)) and a == 255:
                out.append(Finding("warn", "ptec_factory_address", "CTLR ADDRESS is 255, the factory value of PTEC "
                                   "application 6601: the controller has not been given its MS/TP address.",
                                   [addr[0]["name"]], "Set CTLR ADDRESS to the trunk address it should have.",
                                   status="VERIFIED"))
        if key == "desigo_px":
            out.append(Finding("info", "desigo_px_priorities", "Desigo PX uses priorities 1-2 (safety), 4-5 (plant "
                               "protection), 6 (internal min on/off, not writable), 7 (local manual), 8 (operator), "
                               "14-16 (programs, schedules). An override at 8 collides with Desigo CC / PXM20 "
                               "operator overrides; check slots 1-7 before assuming an operator override.",
                               status="VERIFIED"))
        if key == "apogee_pxc":
            out.append(Finding("info", "apogee_port", "Siemens documents disagree on the APOGEE BACnet/IP port: the "
                               f"2018 PXC Compact owner's manual gives UDP {APOGEE_PORT} as the default, the 2013 "
                               "application guide says 'usually 47808'. Every panel on the ALN must use the same "
                               "port, so panels on the other port do not answer a scan on this one.",
                               fix="Read the port from the panel's ALN / IP settings.", status="UNVERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        apogee = [d["address"] for d in devices
                  if re.search(APOGEE_PXC_RE + "|" + APOGEE_TEC_RE, str(d.get("model") or ""), re.I)
                  # "Siemens BAU" is the Device object's Vendor_Name per manuals 125-1984 / 125-3020; "Siemens
                  # Industry" is the name the APOGEE PICS print [both manual-sourced, not a live read]
                  or re.search(r"siemens\s+(industry|bau)\b", str(d.get("vendor") or ""), re.I)]
        if not apogee:
            return []
        return [Finding("info", "apogee_port", "APOGEE device(s) found. Siemens documents disagree on the BACnet/IP "
                        f"port of APOGEE field panels: the 2018 PXC Compact owner's manual gives UDP {APOGEE_PORT} as "
                        "the default, the 2013 application guide says 'usually 47808'. Panels on a port other than "
                        "the one scanned may be missing from this scan.", apogee,
                        f"If panels are missing, scan again on the other port ({APOGEE_PORT} or 47808), or check the "
                        "panels' ALN settings.", status="UNVERIFIED")]


PROFILE = Siemens()

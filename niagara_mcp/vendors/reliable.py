"""Reliable Controls (Victoria, BC): MACH-ProSys / ProWebSys / ProCom / ProWebCom, MACH-Pro1/Pro2, MACH-ProPoint
I/O, MACH-ProZone, MACH-ProAir, MACH-ProLight, MACH-ProView, RC-FLEXair / RC-FLEXone, SMART-Space Controller,
and the RC-Studio / RC-WebView / RC-RemoteAccess software. None are Niagara-based. The programming language is
Control-BASIC (not "RCL"); the legacy protocol is RCP. Research: 2026-12, see guides/reliable.md.
"""

from __future__ import annotations

import re
from collections import defaultdict

from .base import CheckContext, CompatRule, Finding, ProductLine, VendorProfile

# Built-in VAV objects (RC-FLEXair / MACH-ProAir guides) are named <device name>-<suffix>, e.g. VAV1002-FLO-SP
# [VERIFIED]. The prefix varies, so exact-name hints cannot be used; the suffix grammar goes in as abbreviations:
# FLO = flow, and CW (in -CW-CLS, "clockwise to close") is not condenser water.
VAV_ABBREV = {"flo": ["flow"], "cw": []}
VAV_NOTES = ("Built-in VAV objects are named <device name>-<suffix>: AI4 -VP velocity pressure, AI5 -DMP-POS, BI6 "
             "-DMP@END, MO7/AO7 -DMP damper command, AV4 -FLO, AV5 -FLO-SP, BV6 -FLO-CTRL (must be Yes), AV7 -FLO-DB; "
             "AV28 damper override mode, AV29 manual flow setpoint. Flow = sqrt(DP) x 4005 x box area x K.")

FACTORY_IP = "192.168.1.200"  # MACH-ProCom/ProWebCom and MACH-ProView ship with this address [VERIFIED]
PROVIEW_DEFAULT_ID = 100000  # MACH-ProView default device number [VERIFIED]


class Reliable(VendorProfile):
    id = "reliable"
    name = "Reliable Controls (MACH-Pro, RC-FLEX, RC-Studio)"
    aliases = ("reliable controls", "rc-studio", "rcstudio", "mach-pro", "rc-flex")
    vendor_ids = (35,)  # "Reliable Controls Corporation" [VERIFIED, ASHRAE list]
    vendor_name_re = r"\breliable\s*controls\b"
    product_lines = (
        ProductLine("proweb", "MACH-ProWebSys / MACH-ProWebCom (MPW-S, MPW-S-H, MPW-C)",
                    r"\bMACH-ProWeb(Sys|Com)\b|\bMPW-[SC]\b",
                    notes="B-BC (also B-OWS), firmware 8.08, BTL-30210. Onboard web server (HTTP 80, FTP 21 + passive "
                          "3000-3020); after a Clear Port Setup it needs an OS Send to restore the web server. "
                          "ProWebCom ships at 192.168.1.200.", status="VERIFIED"),
        ProductLine("prosys", "MACH-ProSys / MACH-ProCom (MP-S, MP-S-H, MP-C)", r"\bMACH-Pro(Sys|Com)\b|\bMP-[SC]\b(?!-\d)",
                    notes="B-BC, firmware 8.08, BTL-30209: B/IP x2 + BBMD, Ethernet, MS/TP 9600-76800 (2x EIA-485), "
                          "PTP, router; COV-A/B and DS-COVU-B; no segmentation BIBBs listed. Modbus RTU/TCP master "
                          "(128 slaves) and slave. Control-BASIC: 128 programs x 3200 bytes, 1024 variables. Up to 7 "
                          "MACH-ProPoint modules. ProCom: max 2040 BACnet objects, ships at 192.168.1.200, default "
                          "device 1000 x Host#.", status="VERIFIED",
                    # a MACH-ProSys answered Model_Name "MACH-ProSys" in a public capture (guide source 23); the
                    # MP-S / MP-C alternatives are still catalogue numbers
                    model_status="VERIFIED"),
        ProductLine("pro12", "MACH-Pro1 / MACH-Pro2 (MP1, MP2)", r"\bMACH-Pro[12]\b|\bMP[12]-H\b|^MP[12]$",
                    notes="B-BC, firmware 8.02, BTL-30208.", status="VERIFIED"),
        ProductLine("propoint", "MACH-ProPoint expansion I/O (MPP-IO, MPP-I, MPP-O ...)", r"\bMPP-(IO|I|O)\b", role="io",
                    notes="Up to 7 per MACH-ProSys (max 180 in / 120 out). Not documented: whether a module shows up as "
                          "its own BACnet device.", status="VERIFIED"),
        ProductLine("prozone", "MACH-ProZone (MPZ-44/48/84/88)", r"\bMACH-ProZone\b|\bMPZ-\d{2}\b",
                    notes="B-BC, firmware 8.04, BTL-30443-1. Control-BASIC 3.2 KB per program, 8.5 KB total, 128 "
                          "objects. 16 intrinsic alarms max (the 17th drops the oldest). Needs RC-Studio 2.0 Update "
                          "1.70+; OS Send needs RC-Toolkit 2.46+.", status="VERIFIED"),
        ProductLine("proair", "MACH-ProAir VAV (MPA series)", r"\bMACH-ProAir\b|\bMPA(-|\b)",
                    notes="B-BC, firmware 8.04, BTL-30444-1. Unconfigured units use their model name as device name. "
                          "Needs RC-Toolkit 2.50+, RC-Studio Update 1.76+, host MACH-Pro firmware 7.50+ for BACnet "
                          "alarms. " + VAV_NOTES, status="VERIFIED", abbrev=VAV_ABBREV),
        ProductLine("prolight", "MACH-ProLight (MPL-44U ... MPL-88GE)", r"\bMACH-ProLight\b|\bMPL-\d{2}",
                    notes="B-BC and B-LD, firmware 8.02, BTL-30365.", status="VERIFIED"),
        ProductLine("proview", "MACH-ProView / ProView LCD (MPV, MPV-R, MPV-L, MPV-OD)",
                    r"\bMACH-ProView\b|\bMPV(-(R|L|OD))*\b", role="controller",
                    notes="B-BC (LCD also B-OD), firmware 8.24 / 8.18. Default device number 100000 (Host# + 100000 "
                          "with Default System Network Numbers); networks 20 (B/IP1, UDP 47808) and 30 (B/IP2, 47809); "
                          "ships at 192.168.1.200. Default user 'longview' with a blank password; Wi-Fi SSID "
                          "MACH-ProView_Wi-Fi. Modbus on router models only; router panel files restore only to "
                          "router models.", status="VERIFIED"),
        ProductLine("rcflexair", "RC-FLEXair / RC-FLEXair-M VAV (RCFA, RCFA-M)", r"\bRC-?FLEXair\b|\bRCFA\b",
                    notes="B-BC, firmware 1.1.1 / 1.5.2 (BTL-30883 / 31314). DHCP with 169.254 link-local fallback; "
                          "MS/TP auto-baud (listens at 76800 first; Reliable recommends fixing baud in MSet). 64 "
                          "programs x 6400 bytes. Default user 'longview', blank password. " + VAV_NOTES,
                    status="VERIFIED", abbrev=VAV_ABBREV),
        ProductLine("rcflexone", "RC-FLEXone-M (RCFO-M-242/444/646/848)", r"\bRC-?FLEXone\b|\bRCFO\b",
                    notes="B-BC rev 19, firmware 1.5.3 (BTL-31342): MS/TP 9600-76800 is the only data link in the "
                          "BTL listing; DS-COV-A/B, DS-COVU-A/B. From the user guide, not BTL: two Ethernet ports with "
                          "RSTP/LLDP, DHCP with 169.254 fallback, MS/TP auto-baud. 64 programs x 6400 bytes, 512 "
                          "values.", status="VERIFIED"),
        ProductLine("ssc", "SMART-Space Controller (SSC, SSCE, SSCP, SSC2-32/44/45)", r"\bSMART-Space\b|\bSSC(E|P|2-\d{2})?\b",
                    notes="B-GEN, firmware 8.10, BTL-25167. MS/TP MAC 1-254.", status="VERIFIED"),
        ProductLine("rcstudio", "RC-Studio workstation (RC-ST3)", r"\bRC-Studio\b|\bRC-ST3\b", role="supervisor",
                    notes="B-AWS 3.6 (BTL-30170). Reliable's 'return to auto' clears every priority except 1, 6 and 10. "
                          "Reliable's FAQ: it reads and writes analog and binary values on other vendors' BACnet "
                          "controllers but cannot program or schedule them.",
                    status="VERIFIED"),
        ProductLine("rcwebview", "RC-WebView server (RC-WB3)", r"\bRC-WebView\b|\bRC-WB3\b", role="supervisor",
                    notes="B-OWS 3.13.3 (BTL-30710). 3.16.1 adds a RESTful read/write API (endpoints not public).",
                    status="VERIFIED"),
        ProductLine("rcremote", "RC-RemoteAccess (RC-RA3)", r"\bRC-RemoteAccess\b|\bRC-RA3\b", role="gateway",
                    notes="B-RTR and B-SCHUB, 3.7 (BTL-31331).", status="VERIFIED"),
    )
    quirks = {
        "priorities": {
            1: "Life safety: kept by Reliable's 'return to auto'",
            6: "Minimum on/off time: kept by Reliable's 'return to auto'",
            8: "operator override: Manual and Timed overrides from the MACH-ProView LCD and the SMART-Space "
               "Controller Hand/Off/Auto (VERIFIED); shown as Manual / Timed override. A write here shares the "
               "operator's slot: it replaces an operator override already there, a later operator override replaces "
               "it, and when a Timed override runs out the panel relinquishes priority 8 (taking a value written "
               "there since with it: expected from the documented behaviour, not device-tested). Reliable's 'return "
               "to auto' (writing 0 to piPP_Point_Status :1338) also relinquishes it",
            9: "Reliable's standard MACH-ProAir VAV program writes manual damper control here (VERIFIED); shown as "
               "'Priority override' and relinquished by 'return to auto'",
            10: "Auto, the default write priority: Control-BASIC and operator changes made in Auto mode (VERIFIED); "
                "kept by 'return to auto'. Control-BASIC can pick another priority with SET-PRIORITY",
        },
        "priority_advice": "there is no spare slot that survives: 'return to auto' relinquishes every priority "
                           "except 1, 6 and 10, and 10 is the Auto / Control-BASIC slot. Expect an override from "
                           "this tool at any other priority to be cleared when an operator returns the point to auto.",
        "priorities_status": "VERIFIED: 8 = operator Manual / Timed override (MACH-ProView LCD guide, SMART-Space "
                             "Controller manual); 9 = manual damper control in the MACH-ProAir standard VAV program "
                             "(MACH-ProAir guide); 10 = Auto default for operator-in-Auto and Control-BASIC writes "
                             "(SSC, ProView); status 3 'Priority override' = any priority other than 8 or 10; 'return "
                             "to auto' keeps 1, 6 and 10 and clears Out_Of_Service on outputs and values (RC-FLEXone / "
                             "RC-FLEXair guides). UNVERIFIED: the priority RC-Studio's own override and the RC-FLEX "
                             "HOA switch use, whether RC-Studio's button is the :1338 write, and whether MACH-Pro 8.x "
                             "exposes :1338 (documented for RC-FLEX only)",
        "max_apdu": "not published (no readable Reliable PICS): read Max_APDU_Length_Accepted (62)",
        "segmentation": "MACH-ProSys/ProCom 8.08 BTL listing shows no segmentation BIBBs: read Segmentation_Supported "
                        "(107)",
        "cov": "MACH-ProSys/ProCom: COV-A/B and DS-COVU-B; RC-FLEXone-M: DS-COV-A/B, DS-COVU-A/B",
        "multistate": "multistate values start at 1; BTL-30209 (MACH-ProSys/ProCom) lists MSO and MSV but no "
                      "Multi-State Input object type",
        "status": "VERIFIED (BTL-30209, BTL-31342, RC-FLEX user guides)",
    }
    exclude = (
        {"pattern": r"-(CW-CLS|DIAM|FLO-CAL|CAL-K|FLO-DB)$", "reason": "Reliable VAV configuration / calibration object"},
        {"pattern": r"-R?TL$", "reason": "Reliable automatic trend log"},
    )
    compat = (
        CompatRule("v8_rcp", "MACH-Pro firmware 8 only talks legacy RCP (Reliable Controls Protocol) after an MSet "
                   "setting allows it; v7 speaks RCP and BACnet", model_re=r"\bMACH-Pro|\bMP[WZAVL]?-",
                   field="firmware", min_version="8", max_version="9", level="info",
                   fix="If older RCP panels must talk to it, enable RCP in RC-Toolkit MSet.",
                   source="MACH-ProCom / ProWebCom User Manual"),
        CompatRule("host_mpa_alarms", "If this panel hosts MACH-ProAir controllers: their BACnet alarms need host "
                   "firmware 7.50 or later (a MACH-ProSys in a public capture reported 7.06.14765|... as its firmware "
                   "revision, so the leading number is what is compared; that it is on the same scale as this "
                   "7.50 is not confirmed)",
                   model_re=r"\bMACH-Pro(Sys|Com|WebSys|WebCom)\b|\bMPW?-[SC]\b", field="firmware",
                   max_version="7.50", level="info", status="LIKELY", source="MACH-ProAir User Guide"),
        CompatRule("flex_usb_rndis", "RC-FLEX firmware 1.4.1 and earlier uses RNDIS over USB (1.5+ uses NCM): the "
                   "laptop needs the matching USB network driver", model_re=r"\bRC-?FLEX|\bRCF[AO]\b",
                   field="firmware", max_version="1.5", level="info", source="RC-FLEXair User Guide"),
        CompatRule("flex_alarm_recurrence", "RC-FLEX firmware before 1.5 has no Alarm_Recurrence_Delay (:1390); before "
                   "1.5.1 no Object_Instance (:1395)", model_re=r"\bRC-?FLEX|\bRCF[AO]\b", field="firmware",
                   max_version="1.5.1", level="info", source="RC-FLEXone User Guide"),
    )
    tools = {
        "RC-Studio": "B-AWS programming and graphics (RC-GrafxSet, HTML5; .bmp/.jpg/.png backgrounds); Point Report "
                     "worksheets; CSV export columns not documented",
        "RC-Toolkit": "MSet (addressing, baud, Device ID Auto Fill), OS Send (firmware, backs up/restores the panel), "
                      "Network Diagnostics (MS/TP link speed, baud changes, UART errors), Panel File Utility",
        "Panel file": ".pan in the job's pan folder; OS Send backups in C:\\ProgramData\\Reliable Controls\\RC-Toolkit\\pan\\",
        "RC-WebView": "web front end; 3.16.1 exports Job File assets as a .zip job package and has a REST API "
                      "(endpoints not public)",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "BTL listings 30209 (MACH-ProSys/ProCom), 31342 (RC-FLEXone-M) and the Reliable BTL product list",
        "RC-FLEXone User Guide (Apr 2025); RC-FLEXair User Guide (Apr 2025)",
        "MACH-ProZone, MACH-ProAir, MACH-ProView User Guides; MACH-ProCom/ProWebCom User Manual",
        "MACH-ProSys catalog MPS-21/09/18-LD",
        "MACH-ProView LCD User Guide (Edit in View priorities); SMART-Space Controller manual (Hand/Off/Auto): "
        "https://manualmachine.com/reliablecontrols/smartspacecontroller/20425387-user-manual",
        "Reliable Controls support FAQ: https://reliablecontrols.com/support",
        "RC-WebView and RC-Studio product pages and release notes",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        if ctx.info.get("device_instance") == 0:
            out.append(Finding("warn", "device_id_zero", "Device instance 0: Reliable says not to use device ID 0 (it "
                               "causes problems with older BACnet software).", fix="Set a Device ID of 1-4194302 in "
                               "MSet.", status="VERIFIED"))
        if any(p.get("commandable") for p in ctx.points):
            out.append(Finding("info", "return_to_auto", "On Reliable controllers an operator 'return to auto' "
                               "relinquishes every priority except 1, 6 and 10 (and clears Out_Of_Service on outputs "
                               "and values), so it also clears overrides this tool wrote. Overrides at a priority "
                               "other than 8 or 10 show as 'Priority override' in Reliable tools.", status="VERIFIED"))
            if getattr(ctx.cfg, "write_priority", 8) == 8:
                # ctx.priority_arrays is not filled in by the server, so this cannot name the points whose slot 8
                # is already taken; it points at the tool that reads the arrays instead.
                out.append(Finding("info", "operator_slot_shared", "This tool writes at priority 8, the slot Reliable "
                                   "operators' Manual and Timed overrides use (MACH-ProView LCD, SMART-Space Controller "
                                   "Hand/Off/Auto). A write there replaces an operator override already in the slot, "
                                   "and when an operator's Timed override runs out the panel relinquishes priority 8, "
                                   "which would release a value written there since.",
                                   fix="Run override_sweep (or get_priority_array on the point) before overriding: a "
                                       "value already at priority 8 that this tool did not place is probably an "
                                       "operator's Manual or Timed override.", status="VERIFIED"))
        key = ctx.product_line.key if ctx.product_line else ""
        if key in ("proair", "rcflexair"):
            off = [p["name"] for p in ctx.find(r"-FLO-CTRL$")
                   if (ctx.current.get(p["id"]) or {}).get("value") in (0, 0.0, False)]
            if off:
                out.append(Finding("warn", "vav_flow_ctrl_off", "-FLO-CTRL is No: the built-in VAV flow control is "
                                   "off (it must be Yes for VAV flow control).", off, status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        out: list[Finding] = []
        zero = [d["address"] for d in devices if int(d["device_instance"]) == 0]
        if zero:
            out.append(Finding("warn", "device_id_zero", "Reliable device(s) at device ID 0, which Reliable says not to "
                               "use.", zero, "Set a Device ID of 1-4194302 in MSet.", status="VERIFIED"))
        pv = [d["address"] for d in devices if int(d["device_instance"]) == PROVIEW_DEFAULT_ID]
        if len(pv) > 1:
            out.append(Finding("warn", "proview_default_id", f"{len(pv)} devices answer as {PROVIEW_DEFAULT_ID}, the "
                               "MACH-ProView default device number: duplicate instances.", pv,
                               "Give each its own Device ID (or use Default System Network Numbers: Host# + 100000).",
                               status="VERIFIED"))
        elif pv:
            out.append(Finding("info", "proview_default_id", f"A device uses {PROVIEW_DEFAULT_ID}, the MACH-ProView "
                               "default device number; change it before adding another.", pv, status="VERIFIED"))
        ip = [d["address"] for d in devices if re.match(rf"^{re.escape(FACTORY_IP)}(:|$)", str(d["address"]))]
        if ip:
            out.append(Finding("info", "factory_ip", f"Reliable device(s) at {FACTORY_IP}, the factory IP of "
                               "MACH-ProCom/ProWebCom and MACH-ProView: two unconfigured units will clash.", ip,
                               status="VERIFIED"))
        ll = [d["address"] for d in devices if str(d["address"]).startswith("169.254.")]
        if ll:
            out.append(Finding("info", "link_local", "Reliable device(s) on a 169.254 link-local address: RC-FLEX falls "
                               "back to this when DHCP gives it nothing.", ll, "Check the DHCP server or set a static "
                               "address.", status="VERIFIED"))
        # Default numbering: Sub A network = Host# x 100 + 1, Sub B = Host# x 100 + 2 (MACH-ProCom manual), devices
        # on them 1000 x Host# + MAC and 1000 x Host# + 200 + MAC (Setup Tool / SS-L, MACH-ProAir guide). Each
        # convention is VERIFIED; no document states the two together, so reading a site against both is an
        # inference (hence LIKELY). MSet Auto Fill (Base + MAC) and the 1000 + MAC no-host fallback do not fit.
        fits, misses = defaultdict(int), defaultdict(list)
        for d in devices:
            net, _, mac = str(d["address"]).partition(":")
            if not (net.isdigit() and mac.isdigit()) or int(net) < 100 or int(net) % 100 not in (1, 2):
                continue
            host, sub = divmod(int(net), 100)
            want = 1000 * host + (200 if sub == 2 else 0) + int(mac)
            if int(d["device_instance"]) == want:
                fits[net] += 1
            else:
                misses[net].append(f"{d['address']} (instance {d['device_instance']}, default would be {want})")
        odd = [m for net, ms in misses.items() if fits.get(net) for m in ms]
        if odd:
            out.append(Finding("info", "default_numbering", "On these MS/TP networks other Reliable devices follow the "
                               "Setup Tool / SS-L numbering (network Host# x 100 + 1 or + 2; device Host# x 1000 + "
                               "MAC, + 200 on Sub B), but these do not. That is normal for controllers commissioned "
                               "with RC-Toolkit MSet (Device ID Auto Fill = Base + MAC, which does not follow the host "
                               "number) and for a subnet controller that could not reach its host when it was set up "
                               "(1000 + MAC); otherwise look for a hand-set ID or a moved or swapped controller. Each "
                               "convention is documented; matching a site against both together is an inference.",
                               odd, status="LIKELY"))
        return out


PROFILE = Reliable()

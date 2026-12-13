"""Automated Logic (ALC): OptiFlex (OF1628/OF028/OFBBC building controllers, OF342/OF141/OF683T -E2 IP
controllers, G5CE/OFHI-A integrators, G5RE BACnet/SC router), the legacy ZN, SE, RC and ME/LGR lines,
WebCTRL with EIKON / SiteBuilder / EquipmentBuilder, and Carrier i-Vu / TruVu / Open, which shares the
platform (drivers, Module Status, .equipment / .discovery workflow, bacnet:// addressing).
Research: 2026-12 (rounds 3 and 4), see guides/alc.md.

Only vendor ID 24 is claimed. Carrier's own guides call 16 "Carrier's BACnet Vendor ID", but no document
read prints the value an i-Vu/TruVu Device object returns, and 16 also covers Carrier products that are
not on this platform (VRF, ComfortVu, SystemVu), so Carrier lines are found by model name only.
Model patterns come from BTL listings, PICS and catalogue numbers; the Model_Name string a controller
really returns is not published (model_status stays UNVERIFIED). No document gives Max_APDU for any family.
"""

from __future__ import annotations

from .base import CheckContext, Finding, HealthPoint, ProductLine, VendorProfile

# Carrier VAV Zone II (OPN-VAVB1-02 / OPN-VAVB3-02) Appendix D object names [VERIFIED, Carrier 11-808-602-01],
# in the tagger's words. Scoped to that line only: ALC's own EIKON / EquipmentBuilder program names are not
# published. sa_temp (box or AHU supply?) and configuration objects are left to review.
CARRIER_VAV_HINTS = {
    "occ_cl_stpt": "zone air temp cool occupied sp", "occ_ht_stpt": "zone air temp heat occupied sp",
    "unocc_cl_stpt": "zone air temp cool sp", "unocc_ht_stpt": "zone air temp heat sp",
    "eff_cl_stpt": "zone air temp cool effective sp", "eff_ht_stpt": "zone air temp heat effective sp",
    "flow_input": "discharge air flow", "oa_temp": "outside air temp", "iaq": "zone co2",
    "space_rh": "zone air humidity", "dpr_pos": "damper position", "space_temp": "zone air temp",
    "zone_temp": "zone air temp", "system_oat": "outside air temp", "system_spt": "zone air temp",
    "system_iaq": "zone co2", "system_rh": "zone air humidity", "link_ahu_oat": "outside air temp",
    "sfan_status": "fan run status", "occ_status": "occupied status",
}

# OF1628-NR PICS (07/22/2020): which AV/BV object classes take a write, and which have a Priority_Array [VERIFIED]
SETPOINT_NOTE = ("per the OF1628-NR PICS, setpoint AVs (AVP_CS_Setpoint) and RS AVs accept a Present_Value write but "
                 "have no Priority_Array and no Relinquish_Default: a write there is a plain overwrite at no priority, "
                 "and it cannot be relinquished. PID AVs, AVS_CS_Setpoint AVs and MODULE ALARM BVs are read-only "
                 "(BV STAT is writable only while out of service), so a write that 'does not take' may simply be to a "
                 "read-only object")

LOCKED_VALUE_STATE = 6  # spt_status MSV:2003 state 6 = "Locked Value" (Carrier VAV Zone II) [VERIFIED]


class AutomatedLogic(VendorProfile):
    id = "alc"
    name = "Automated Logic (WebCTRL, OptiFlex) / Carrier i-Vu"
    aliases = ("automated logic", "webctrl", "i-vu")
    # 24 = "Automated Logic Corporation" on the ASHRAE list [VERIFIED]. 16 ("United Technologies Carrier") is not
    # claimed: Carrier guides name 16 as Carrier's vendor ID [LIKELY for i-Vu/TruVu/Open], but no Device object
    # value was found in print and 16 would also claim every other Carrier BACnet product.
    vendor_ids = (24,)
    model_vendor_ids = (36, 16)  # Carrier-branded i-Vu / Open controllers probably report 16 (not claimed)
    # Carrier-branded controllers answer Vendor_Name "Carrier Corporation" with ALC's BOOT/MAIN firmware string
    # (internet-scan banners, Dec 2026: XT-RB, TV-ISO-E2, PSM-IO, iVu Open Router). The name is not matched here, for
    # the same reason 16 is not claimed (it would take every Carrier product); they are found by model under 16 or 36.
    vendor_name_re = r"automated\s*logic|\bALC\b"
    product_lines = (
        ProductLine("carrier_vav_zone2", "Carrier VAV Zone II (OPN-VAVB1-02 / OPN-VAVB3-02, i-Vu)", r"\bOPN-VAVB[13]",
                    notes="Carrier-branded, ALC platform. Fixed banded instances: 1000s I/O values, 2000s status, "
                          "3000s setpoints, 7000s alarm BVs, 9000s configuration. MAC on Tens/Ones rotaries (factory "
                          "00, must be changed); baud on DIP 1-2. Run the airflow calibration report before any "
                          "download or calibrations are lost. spt_status (MSV:2003) state 6 'Locked Value' means an "
                          "operator lock is driving space temperature.",
                    status="VERIFIED", name_hints=CARRIER_VAV_HINTS),
        ProductLine("carrier_ivu", "Carrier i-Vu XT / TruVu (XT-RB / XT-LB, TV-MPC, TV-UC, TV-CLB-E2 / TV-CRB-E2)",
                    r"\bXT-[RL]B\b|\bTV-(MPC|UC\d|C[LR]B-E2\b|ISO-E2\b)|\bi-?Vu\b|\bPSM-IO\b",
                    notes="Shares ALC behaviour: the Carrier and ALC BACnet integration guides carry the same text "
                          "(priority 16 default, @n, COV refresh rules, drv_fwex drivers) [VERIFIED]. That a TruVu "
                          "model is the same hardware as an OptiFlex model is not stated anywhere [LIKELY]. XT-RB: "
                          "device instance = (IP network number x 100) + rotary, IP network 1600, S1 network = (IP "
                          "network + rotary) x 10, S1 MAC 0; holds up to 500 BBMD entries. XT-LB: B-BC + B-RTR + "
                          "B-BBMD, rev 14. TruVu MPC (TV-MPCXP, BTL-31453): firmware 107.10.2020, rev 15, B-BC + "
                          "B-RTR + B-BBMD. TV-UC / TV-CLB-E2 / TV-CRB-E2 are matched from catalogue numbers only.",
                    status="LIKELY"),
        ProductLine("carrier_opn", "Carrier Open series (OPN-UPC, OPN-UC / UCXP, OPN-FC, OPN-UV, OPN-APP, VVT ...)",
                    r"\bOPN-[A-Z]",
                    notes="Carrier-branded, same firmware series as the ALC ME/ZN lines: BTL-25075 lists the Open "
                          "family (UPC Open, UC Open / XP, Fan Coil Open, RTU Open, Unit Vent Open, VVT Zone / Bypass, "
                          "AppController, i-Vu Open Link / Router) as B-AAC, rev 9, firmware 6.00a-069. Autogenerated "
                          "addressing uses Carrier's vendor ID 16 as a prefix: MS/TP network 161xx (16101 without a "
                          "router) and device instance = 16101 + two-digit rotary (MAC 01 gives 1610101, RTU Open "
                          "guide). The OPN- codes are catalogue numbers; the Model_Name returned is not published.",
                    status="VERIFIED"),
        ProductLine("optiflex_e2", "OptiFlex IP-to-the-edge controller (OF342-E2, OF141-E2, OF683T-E2)",
                    r"\bOF\d{3}T?-E2\b",
                    notes="Dual Ethernet, daisy-chained with Spanning Tree; B-AAC + B-BBMD, rev 14. OF683T-E2: up to "
                          "300 third-party BACnet and 80 Modbus points. OF342-E2 ships a standard library with "
                          "Guideline 36 algorithms. Rnet sensors: 5 (OF342), 10 (OF683T).",
                    status="VERIFIED"),
        ProductLine("optiflex_integrator", "OptiFlex integrator (G5CE, OFHI-A)", r"\bG5CE\b|\bOFHI\b", role="gateway",
                    notes="G5CE: B-BC + B-RTR + B-BBMD, rev 14 (BTL-30528, firmware 103.06.2045); three rotary switches (default IP 192.168.168.x, x = switches, never 254 "
                          "with the default IP); MS/TP default 76800, autobaud only if another device is already set; "
                          "ARCNET disabled on units shipped from July 2022 (serial RT5...); service port 169.254.1.1 "
                          "(http://local.access). Up to 1,500 third-party BACnet points. OFHI-A (BTL-31319, firmware "
                          "108.04.20156): rev 19, B-BC / B-RTR / B-BBMD / B-GW, BACnet/SC hub, IPv6, DS-COVU-B; its "
                          "listing has no AI/AO/BI/BO objects (AV, BV, MSV, Loop, Program, Schedule, Trend Log ...).",
                    status="VERIFIED",
                    quirks={"download": "a download erases stored trends and outputs do not hold their state; never "
                                        "trigger one from this tool (G5CE Technical Instructions)",
                            "flash_archive": "parameter changes are archived to flash on change, every 90 s and on "
                                             "restart; wait 30 s after a change before removing power"}),
        ProductLine("g5re", "OptiFlex BACnet/SC router (G5RE)", r"\bG5RE\b", role="gateway",
                    notes="BACnet/SC hub, B-RTR + B-BBMD, rev 19 (BTL-30940, firmware 106.01.2380), IPv4 + IPv6. S1 = "
                          "ARCNET 156k or MS/TP, S2 = MS/TP (to 76800); up to 127 MS/TP or 254 ARCNET controllers per "
                          "network. A router only: its object types are BV, Device, File, Network Port and "
                          "Notification Class.",
                    status="VERIFIED"),
        ProductLine("optiflex_bc", "OptiFlex building controller (OF1628-NR, OF1628-NR-A, OF1628-A, OF028-NR, OFBBC-NR)",
                    r"\bOF(1628|028|BBC)\b",
                    notes="OF1628-NR: firmware 104.00.2182, rev 14; IP (foreign device), Ethernet, ARCNET 156k, MS/TP "
                          "9600-115200. OF1628-A: B-BC + B-RTR + B-BBMD, rev 15. OF1628-NR-A (BACnet/ARCNET, 2025 "
                          "datasheet): rev 15. OFBBC-NR (BTL-30509, firmware 103.06.2045): B-BC + B-BBMD, rev 14, MS/TP "
                          "9600-38400. Up to 999 control programs, 12,000 BACnet objects, 1,500 third-party BACnet and "
                          "200 Modbus points; 15 Rnet sensors (OF1628-A).",
                    status="VERIFIED",
                    quirks={"segmentation": "yes (OF1628-NR PICS: transmit/receive window '100 - 1')",
                            "cov": "DS-COV-A/B",
                            "write_note": SETPOINT_NOTE,
                            "write_note_status": "VERIFIED for OF1628-NR (PICS 07/22/2020, read twice); the PICS of the "
                                                 "other models on this line were not read"}),
        ProductLine("zn", "ZN zone controller (ZN141A/ZN141v+, ZN220, ZN253, ZN341A/ZN341v+, ZN551)",
                    r"\bZN(141|220|253|341|551)",
                    notes="MS/TP 9.6-76.8k or ARC156; B-AAC rev 9 (BTL-25100, tested Jan 2014: firmware 6.00a-078 on "
                          "the ZN341v+ group, 6-05-276 on ZN341A / ZN141A); CR2032 battery; up to 5 Rnet sensors.",
                    status="VERIFIED"),
        ProductLine("se", "SE line (SE563/a/sp, SE6104/a/sp, SE6166/sp)", r"\bSE(563|6104|6166)",
                    notes="ARC156 or MS/TP to 76.8k; B-AAC rev 9 (BTL-25100: firmware 6.06-016 on SE563a/sp, SE6104a/sp "
                          "and SE6166/sp, 6.00a-096 on SE563, 6.00a-078 on SE6104); CR2032 lasts up to 10,000 h.",
                    status="VERIFIED"),
        ProductLine("rc_portal", "RC642 / RC642D, Equipment Portal (EQ-PRTL), WebZONE", r"\bRC642D?\b|\bEQ-PRTL\b|\bWebZONE\b",
                    notes="Listed with the ZN and SE lines in BTL-25100: B-AAC, rev 9, firmware 6.00a-078 (tested Jan "
                          "2014). Nothing else about them was read.",
                    status="VERIFIED"),
        ProductLine("me_lgr", "ME / LGR line (ME812U, ME-LGR25, MELGR200, ME012U, LGR25/250/1000, LGR-25-32M)",
                    r"\bME(812|012)U|\bME-?LGR\d+|\bLGR(25|250|1000)\b|\bLGR-?25-32M\b",
                    notes="B-BC rev 9, firmware 6.00a-078 (BTL 25117); MS/TP to 76.8k, ARCNET 156k; routes MS/TP to "
                          "ARCNET; DS-COV-A/B.",
                    status="VERIFIED", quirks={"cov": "DS-COV-A/B"}),
    )
    quirks = {
        "priorities": {1: "manual life safety (reserved)", 2: "automatic life safety (reserved)",
                       16: "WebCTRL / i-Vu Network Output and Display microblocks writing OUT to another device's "
                           "property (the default; '@n' on the bacnet:// address changes it)"},
        "priorities_status": "VERIFIED for ALC WebCTRL (ALC BACnet Integration Guide Rev. 10/9/2015, read as two "
                             "third-party-hosted copies) and for Carrier i-Vu XT/TruVu (11-808-705-01). Scope: the "
                             "priority 16 default is for writes WebCTRL makes to OTHER devices. The priority an ALC "
                             "control program uses on its own AO/BO is not published, and an operator lock is a "
                             "microblock-level 'Lock Present Value' substitution, not documented as a priority-array "
                             "write [UNVERIFIED]. Read the Priority_Array before writing",
        "max_apdu": "not documented for any ALC family (PICS and seven BTL listings print none); read "
                    "Max_APDU_Length_Accepted from the Device object",
        "cov": "network inputs with Refresh Time >= 31 s subscribe for COV (<= 30 s poll); subscription lifetime "
               "21 min, renewed every 10 min (at once if under 11 min left); falls back to polling",
        "cov_broadcast": "a target with several subscribers broadcasts its COV notifications (a third party can join "
                         "with an unconfirmed subscription, process ID 0); controllers cap COV at 300/s",
        "cov_status": "VERIFIED for ALC and Carrier: refresh-time rule, 21-minute lifetime renewed about every 10 "
                      "min, 300 COV notifications per second (ALC BACnet Integration Guide 2015; Carrier "
                      "11-808-705-01). Carrier copy only: immediate renewal under 11 min, broadcast COV, process ID 0",
        "network_visible": "an object exists on BACnet only if its microblock has 'Network Visible' checked ('to "
                           "allow other BACnet equipment to read or change the microblock's present value', WebCTRL "
                           "Microblock Reference v8.5); the object name is the microblock reference name",
        "object_writability": "OF1628-NR PICS: Present_Value is not writable on AV (PID), AV (AVS_CS_Setpoint) and BV "
                              "(MODULE ALARM); BV (STAT) only while out of service. Priority_Array is listed on AV "
                              "(AVP_CS), AV (PAR), BV (BVP_PAR) and BV (BVP_CS_Momentary) besides AO/BO",
        "multistate": "multi-state points are MSV (no MSI/MSO objects on OF1628-NR)",
        "download": "never trigger a download from this tool: on G5CE it erases trends and outputs do not hold",
        "proprietary_properties": {661: "product-type", 662: "ram-size", 663: "upgrade-status", 664: "alc-release",
                                   665: "data-partition-version"},
        "proprietary_properties_note": "Device-object properties from the OF1628-NR PICS (data types not given); "
                                       "readable as firmware/health indicators",
    }
    health = (
        # Carrier VAV Zone II alarm BVs: 0 = Normal, 1 = Alarm [VERIFIED]
        HealthPoint("spt_fail", "Space temp sensor alarm", r"^spt_fail$", warn_above=0, status="VERIFIED"),
        HealthPoint("sat_alarm", "Supply air temp alarm", r"^sat_alarm$", warn_above=0, status="VERIFIED"),
        HealthPoint("oat_fail", "Network OAT alarm", r"^oat_fail$", warn_above=0, status="VERIFIED"),
        HealthPoint("air_linkage_fail", "Airside linkage alarm", r"^air_linkage_fail$", warn_above=0,
                    status="VERIFIED"),
        HealthPoint("zs_config_fail", "ZS/WS sensor configuration alarm", r"^zs_config_fail$", warn_above=0,
                    status="VERIFIED"),
        HealthPoint("ws_batt_alarm", "Wireless sensor battery alarm", r"^ws_batt_alarm$", warn_above=0,
                    status="VERIFIED"),
        HealthPoint("ws_sig_alarm", "Wireless sensor signal alarm", r"^ws_sig_alarm$", warn_above=0,
                    status="VERIFIED"),
        HealthPoint("filter_alarm", "Filter alarm (0 clean, 1 dirty)", r"^filter_alarm$", warn_above=0,
                    status="VERIFIED"),
    )
    tools = {
        "EIKON": "graphical microblock programming; control programs .equipment (Carrier Snap), libraries "
                 ".logicsymbol and Groovy scripts .logic-script (VERIFIED from a community README, not an ALC "
                 "document); a Groovy script can export network-visible points to CSV",
        "SiteBuilder": "system database; programs under WebCTRL x.x\\webroot\\<system>\\programs; drivers "
                       "drv_fwex_<version>.driverx",
        "EquipmentBuilder": "question-driven program generator (program, graphic, sequence, point list, schematic)",
        "BACnet Discovery (WebCTRL / i-Vu / Field Assistant)": ".discovery (XML) file for third-party addressing",
        "Controller drivers": "the ALC integration guide says to get the latest controller driver from an ALC dealer",
        "Module Status (ModStat)": "controller error/warning report from WebCTRL/i-Vu or the controller's web page; not "
                                   "a BACnet object",
        "WebCTRL add-ons": "MQTT client (v3.1.1, Sparkplug B), Trend Export (CSV, 2 years); REST/SOAP endpoints not "
                           "published; no oBIX in the Open Integrations Platform sheet (11/03/25)",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "OF1628-NR PICS (07/22/2020); BTL listings 31319 (OFHI-A), 25117 (ME/LGR), 25100 (ZN/SE/RC), 30509 "
        "(OFBBC-NR), 30528 (G5CE), 30940 (G5RE); Carrier BTL 25075 (Open family), 31453 (TruVu MPC)",
        "ALC BACnet Integration Guide Rev. 10/9/2015 (copies hosted by studylib.net and cypressenvirosystems.com)",
        "WebCTRL Microblock Reference v8.5 11-808-939-01 (partly read); Carrier RTU Open v3 guide 11-808-521-01",
        "automatic-controls GitHub READMEs (community): integration-builder-eikon-script, rest-api-addon",
        "OptiFlex G5CE Technical Instructions (6/9/2022); G5RE, OF342-E2, OF683T-E2, OF1628-A, ZN341A, SE6104 cut sheets",
        "Carrier BACnet Integration Guide for i-Vu XT/TruVu 11-808-705-01",
        "Carrier VAV Zone II Installation and Start-up Guide 11-808-602-01",
        "Carrier i-Vu XT Router (XT-RB) Installation Guide 11-808-580-01",
        "WebCTRL v9.0 cut sheet; WebCTRL Open Integrations Platform",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        out.append(Finding("info", "alc_priority16", "WebCTRL / i-Vu writes to OTHER devices' properties at priority "
                           "16 unless the bacnet:// address ends in @n (1 and 2 are reserved for life safety). That "
                           "says nothing about this controller's own outputs: the priority an ALC control program "
                           "uses on its AO/BO is not published, and an operator lock is a microblock 'Lock Present "
                           "Value' substitution that may not appear in the Priority_Array at all (not documented). "
                           "Read the Priority_Array before and after a write; if a value will not follow a write, "
                           "look for a lock in WebCTRL / i-Vu.",
                           status="VERIFIED"))
        out.append(Finding("info", "alc_network_visible", "Only microblocks with 'Network Visible' checked exist on "
                           "BACnet (the property lets other BACnet equipment read or change the present value). A "
                           "missing point (space temperature, setpoint, an Rnet sensor value) usually means "
                           "the program does not expose it: enable Network Visible in the control program and "
                           "download it from WebCTRL/i-Vu, not from here.", status="VERIFIED"))
        key = ctx.product_line.key if ctx.product_line else ""
        if key == "optiflex_bc":
            out.append(Finding("info", "alc_setpoint_overwrite", "OptiFlex building controller: " + SETPOINT_NOTE + ".",
                               fix="Note the present value before writing a setpoint, and put it back with a second "
                                   "write when done; a release does nothing on these objects.", status="VERIFIED"))
        if key == "optiflex_integrator":
            out.append(Finding("info", "alc_no_download", "G5CE/OptiFlex: a program or driver download erases stored "
                               "trends and outputs do not hold their state. Export trends first and schedule it with "
                               "the site; never trigger one from this tool.", status="VERIFIED"))
        for p in ctx.find(r"^spt_status$"):
            v = (ctx.current.get(p["id"]) or {}).get("value")
            if isinstance(v, (int, float)) and v == LOCKED_VALUE_STATE:
                out.append(Finding("warn", "alc_locked_spt", "Space temperature source is 'Locked Value': an operator "
                                   "lock in i-Vu/WebCTRL is driving the space temperature, not the sensor.", [p["name"]],
                                   "Release the lock on the point's Locks tab in i-Vu/WebCTRL.", status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        mac0 = []
        for d in devices:
            net, _, mac = str(d["address"]).partition(":")
            if net.isdigit() and mac.isdigit() and int(mac) == 0 and "OPN-VAVB" in str(d.get("model") or "").upper():
                mac0.append(d["address"])
        if not mac0:
            return []
        return [Finding("warn", "carrier_vav_mac00", "Carrier VAV Zone II controller(s) at MS/TP MAC 0, the factory "
                        "rotary setting that Carrier says must be changed.", mac0,
                        "Set a unique address on the Tens/Ones rotary switches and power-cycle.", status="VERIFIED")]


PROFILE = AutomatedLogic()

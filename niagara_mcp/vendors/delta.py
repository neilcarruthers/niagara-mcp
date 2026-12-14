"""Delta Controls (Surrey, BC): V4 platform (O3-DIN, Red5, enteliBUS-2), O3 room sensors and Sensor
Hubs, legacy V3 gear (DSC/DAC/DVC/DFC/DLC, enteliBUS eBCON/eBMGR, eZ/eZV/eZFC enteliZONE, BACstat DNT, DNS
sensors, DSM-RTR), and the enteliWEB front end. Delta Controls is owned by Delta Electronics (law-firm deal page,
2016), but vendor ID 435 is the parent group's own products, not Delta Controls controllers, so it is not claimed.
Research: 2026-12 (round 4), see guides/delta.md.

No controller PICS lists Model_Name, Firmware_Revision or Application_Software_Version. A 2011 plugfest capture
shows Delta devices do report Model_Name (DNT-CHM221, eZ-V304AF), with a build number in Firmware_Revision and the
release in Application_Software_Version; current-product strings (and so most model_re here) stay unconfirmed.
"""

from __future__ import annotations

import re
from collections import defaultdict

from .base import CheckContext, CompatRule, Finding, HealthPoint, ProductLine, VendorProfile

# eZV-440 Application Guide Ed. 2.6 [VERIFIED object names], read in the tagger's words. Names whose extraction was
# unsure (AV6 "Discharge AirTemp") and mode/demand objects are left to review.
EZV_HINTS = {
    "SpaceTemp": "zone air temp", "SpaceCO2": "zone co2", "SpaceHumidity": "zone air humidity",
    "OutdoorAirTemp": "outside air temp", "CurrentHeatingSetpoint": "zone air temp heat effective sp",
    "CurrentCoolingSetpoint": "zone air temp cool effective sp", "AirflowSetpoint": "discharge air flow sp",
    "DamperCmd": "damper cmd", "OccIndicator": "occupied status",
}
# Delta O3 KB "BACnet Objects in the O3" [VERIFIED]
O3_HINTS = {
    "Occupant Temperature": "zone air temp", "Occupant Humidity": "zone air humidity",
    "Temperature Setpoint": "zone air temp sp", "Occupancy": "zone occupied",
}
# O3-HUB Application Guide Ed. 1.9 [VERIFIED]
O3HUB_HINTS = {
    "Room Temperature": "zone air temp", "Estimate Occupant Humidity": "zone air humidity", "Occupancy": "zone occupied",
}

O3_RE = r"\bO3\b(?!-DIN)"  # O3 room sensor product line (hubs are caught first by the o3hub line)
# O3 firmware compat rules: not the O3-DIN controllers and not the Sensor Hubs. Hub 2 runs its own 1.x firmware line
# (Firmware Upgrade Guide example 1.6.13), so the O3 1.6 rule would misfire on it.
O3_FW_RE = r"\bO3\b(?![- ]?(DIN|HUB))"
# BTL-30076 model strings: eZV-440, eZVP-440, eZ-440R4-230, eZP-440R4-230, eZFC-424R4-24, eZFCP-424R4-24
EZ_RE = r"\beZ(V|FC)?P?[-_]\d{3}"
EZ_PROG_RE = r"\beZ(V|FC)?P[-_]\d{3}"  # the programmable ("P") models: the only ones with PG objects
O3_SRC = ("Delta O3 KB Software/Firmware Compatibility; version taken from Application_Software_Version, which is "
          "inferred from the O3 Edge BACnet guide, not confirmed on a device")
V4_SRC = ("Delta KBA3334; version from Application_Software_Version, which V4 controllers fill with the release "
          "(internet-scan banners: Red5-PLUS '4.19.0.266 (4180-001)', Firmware_Revision '7.14.0.Red5.1.454')")
# V4 IP-based controllers named in SecB0015 (Red5-PLUS/-EDGE/-ROOM/-V, O3-EDGE, O3-SENSE, eBMGR-2, eBCON-P)
V4_IP_NON_O3_RE = r"\b(DC)?Red5\b|\beB(CON|MGR)[-_](2|P)\b"
SECB15 = "Delta SecB0015 rev 3 (2026-10-22): CVE-2026-109618 / CVE-2026-109619"
SECB16 = "Delta SecB0016 rev 2 (2026-10-28): CVE-2026-111497 (Brotli)"
EZ_UNCONF = (". Unconfirmed: which Device property holds the eZ version (Firmware_Revision is read here) and whether "
             "it reads as 2.x or as the listing string 3.40-eZ2.1")
V4_RE = r"\beB(CON|MGR)[-_]2\b|\bO3[-_]DIN[-_](CPU|SRC)\b|\b(DC)?Red5\b"
EZ_QUIRKS = {
    "factory_objects": "800-899 belong to the factory algorithm. Programmable (P) models: a program must rewrite them "
                       "more often than every 5 s or the algorithm retakes control (eZ guides). What happens to a "
                       "one-shot BACnet write is not documented (UNVERIFIED)",
    "priority_array": "the eZ 3.40-eZ2.1 PICS lists no Priority_Array on any object, so a write to an eZ AV/BV/MV is "
                      "probably a plain Present_Value write with nothing to hold it (INFERRED; the PICS extract is "
                      "lossy and proves nothing for AO/BO)",
    "write_points": "documented network write points: MV1 remote schedule and MV801 box mode commands (eZV guide); BV4 "
                    "remote occupancy and BV2 2-pipe media (fan coil algorithm guide)",
}


class Delta(VendorProfile):
    id = "delta"
    name = "Delta Controls (O3, Red5, enteliBUS, enteliZONE, DSC/DAC)"
    aliases = ("delta controls", "enteliweb", "orcaview", "entelibus", "red5", "o3")
    # 8 = "Delta Controls" [VERIFIED, ASHRAE list]. 402 "Delta Controls Integration Products" (East Sooke BC) is on the
    # list too, but no source says which products report it, so it is not claimed. 435 is Delta Electronics (the parent
    # group, not Delta Controls controllers); 439 is ESC Automation, a BC integrator at Delta's Surrey address.
    vendor_ids = (8,)
    model_vendor_ids = (36, 402)  # 402 = Delta Controls Integration Products (which products is unknown)
    vendor_name_re = r"\bdelta\s*controls\b"
    product_lines = (
        ProductLine("o3hub", "O3 Sensor Hub (O3-HUB, O3-HUB-2xP, O3-HUB-En868/En902; Sensor Hub 2)", r"\bO3[-_]HUB",
                    role="sensor",
                    notes="Hub 1 (O3-HUB) is not a BACnet device of its own: it sits on the O3BUS (CAN) of a "
                          "controller's NET3 port and its objects appear in that controller, numbered 30s0nn, "
                          "s = rotary address 2-9 (default 2, not settable in software). Hub 2 is a BACnet/IP or "
                          "BACnet/Ethernet ceiling hub with MQTT (Mosquitto on port 1883/8883, default user/admin), "
                          "BLE and an unpublished REST API; it uses no Delta proprietary objects (no BDE, no PGs), is "
                          "set up with the O3 Setup app and runs its own 1.x firmware line, so the O3 firmware "
                          "table does not apply to it.",
                    status="VERIFIED", name_hints=O3HUB_HINTS),
        ProductLine("o3din", "O3-DIN-CPU / O3-DIN-SRC (V4 platform)", r"\bO3[-_]DIN[-_](CPU|SRC)\b",
                    notes="V4 platform, firmware 4.14 under BTL-31099 (B-BC + B-GW, rev 18, BACnet/SC). O3/O3-DIN-CPU "
                          "4.4.1 PICS: B-BC, routes 2 Ethernet + 1 B/IP + 3 MS/TP networks, segmentation window 1.",
                    status="VERIFIED", quirks={"segmentation": "Tx and Rx, window size 1 (4.4.1 PICS)"}),
        ProductLine("o3", "O3 room sensor (O3 EDGE / O3 SENSE)", O3_RE, role="sensor",
                    notes="Room sensor/controller with occupancy, light, sound, IR blaster and two universal I/O. Its "
                          "AV numbers mean different things from DNS-14 or eZ AVs: tag by model, not instance. "
                          "Firmware 4.x cannot be downgraded to 2.x.",
                    status="VERIFIED", name_hints=O3_HINTS,
                    quirks={"segmentation": "Tx and Rx, window size 1 (4.4.1 PICS)"}),
        ProductLine("red5", "Red5 (PLUS / EDGE / FIELD / MODULE, DCRed5)", r"\b(DC)?Red5\b",
                    notes="V4 platform, firmware 4.14 under BTL-31099. Red5-PLUS-1180: 2x Ethernet, NET1/NET2 "
                          "MS/TP to 76800 or LINKnet, NET3 CAN only, Modbus RTU up to 5 devices, BACnet router, BBMD "
                          "and BACnet/SC; GCL+ program size 24.4 KB, 20 MB database. Node-RED and Python modules are "
                          "marketed (no details).", status="VERIFIED"),
        ProductLine("entelibus", "enteliBUS eBCON / eBMGR / eBMGR-TCH (and -2 V4 versions)", r"\beB(CON|MGR)",
                    notes="4.1 PICS: B-BC + B-GW, MS/TP master 9600-115200, segmentation window 1. eBMGR routes 1 Eth "
                          "+ 2 B/IP + 2 MS/TP, eBCON 1 Eth + 1 B/IP + 1 MS/TP. eBCON-2/eBMGR-2 are V4 platform.",
                    status="VERIFIED", quirks={"segmentation": "Tx and Rx, window size 1 (4.1 PICS)"}),
        ProductLine("ezv", "enteliZONE eZV / eZVP (VAV: eZV-440 configurable, eZVP-440 programmable)", r"\beZVP?[-_]\d{3}|\beZ[-_]V\d{3}",  # "eZ-V304AF": older eZ VAV naming (2011 plugfest capture)
                    notes="BTL-30076: B-ASC, firmware 3.40-eZ2.1, rev 12, no COV-A. Factory VAV application in "
                          "objects 800-899. On the programmable eZVP a program may override them but must rewrite "
                          "them more often than every 5 s or the factory algorithm takes them back; the configurable "
                          "eZV has no PG objects. Network write points Delta documents: MV1 remote schedule, MV801 "
                          "box mode manual commands. AV97 BACnetAddress forces the address and turns DNA off. "
                          "Balancing via MV800 OccupancyMode.",
                    status="VERIFIED", name_hints=EZV_HINTS, quirks=EZ_QUIRKS),
        ProductLine("ez", "enteliZONE eZ / eZP / eZFC / eZFCP (eZ-440R4-230, eZP-440R4-230, eZFC-424R4-24, "
                    "eZFCP-424R4-24)", r"\beZ(FC)?P?-\d{3}",
                    notes="BTL-30076: B-ASC, firmware 3.40-eZ2.1, rev 12, no COV-A. Factory application in objects "
                          "800-899; the program override rule (rewrite within 5 s) is for the programmable eZP / eZFCP "
                          "models: 3 programs x 5 KB, 10 scans/s. Configurable models have no PGs (upgrade with Flash "
                          "Loader 3.40 R4 and 3 Flash credits). Fan-coil network write points Delta documents: BV4 "
                          "remote occupancy, BV2 2-pipe media changeover.",
                    status="VERIFIED", quirks=EZ_QUIRKS),
        ProductLine("ezntw", "enteliZONE eZNTW wireless gateway (eZNTW-E868 / -E902 variants)", r"\beZNTW[-_]E", role="gateway",
                    notes="BTL-30357: B-ASC and B-GW, firmware eZONE V3.40-eZ3.1, rev 12. Model form eZNTW-En, n = 868 "
                          "or 902, optional C / HM / CHM suffix. No application guide read: object names, addressing "
                          "and the eZ 800-899 rule are not confirmed for it.", status="VERIFIED"),
        ProductLine("eznt", "enteliZONE eZNT (eZNT-T100 / -T304 / -T331; Wi-Fi eZNT-Wi-T304)", r"\beZNT[-_](?:Wi[-_])?T",
                    role="thermostat",
                    notes="BTL-30357: B-ASC, firmware eZONE V3.40-eZ3.1, rev 12. Model form eZNT-Tn, n = 100, 304 or "
                          "331, optional C / HM / CHM suffix. No application guide read: object names, addressing and "
                          "the eZ 800-899 rule are not confirmed for it.", status="VERIFIED"),
        # Model_Name separators: 2011-era firmware reported "DSC-1616E" (plugfest capture); internet-scan banners
        # (Shodan product facet, Dec 2026) show current controllers as "DSC_1616E", "DSC_633E", "DSC_R2424E", so every
        # Delta pattern accepts "-" or "_".
        ProductLine("dsc", "V3 DSC / DAC controllers (DSC-1616, DSC-R1616E, DSC-T305, DAC-1146/1180, DAC-T305)",
                    r"\bD[AS]C[-_]?[RT]?\d{3,4}",
                    notes="V3 legacy, firmware 3.40, rev 6: DSC is B-BC (BTL-23809), DAC is B-AAC (BTL-30080). DNA "
                          "(Derived Network Addressing) jumper ON by default; NET2 MS/TP default 76800, "
                          "max 99 controllers per trunk. Programmed in GCL+ (ORCAview or enteliWEB).",
                    status="VERIFIED", model_status="VERIFIED"),
        ProductLine("dvc", "V3 DVC / DFC controllers (DVC-V322, DVC-V304, DFC-304R3-240, DFC-322R3-240)",
                    r"\bD(VC[-_]?V|FC[-_]?)\d{3}",
                    notes="BTL-30080: B-AAC, firmware 3.40, rev 6, COV-A/B. No application guide read, so no point "
                          "names or checks beyond the general Delta ones.", status="VERIFIED"),
        ProductLine("dlc", "V3 DLC lighting controllers (DLC-G1212, DLC-P*)", r"\bDLC[-_]?[GP]",
                    notes="DLC-G1212 is B-AAC under BTL-30080; DLC-P models are B-BC under BTL-23809 (firmware 3.40, "
                          "rev 6). No application guide read.", status="VERIFIED"),
        ProductLine("asm", "ASM-24E access module", r"\bASM[-_]24",
                    notes="B-BC under BTL-23809 (firmware 3.40, rev 6). Access control: no guide read, no checks.",
                    status="VERIFIED"),
        ProductLine("dsm_rtr", "DSM-RTR router", r"\bDSM[-_]RTR\b", role="gateway",
                    notes="Router address = DIP switch value + 100.", status="VERIFIED"),
        ProductLine("bacstat", "BACstat DNT thermostat (e.g. DNT-T305)", r"\bDNT[-_]", role="thermostat",
                    notes="MS/TP default 76.8k; BACstat DNA addressing limited to instance 4194199. DNA conflict (C04) "
                          "and MAC conflict (C05) show in its System Stats / System Log.", status="VERIFIED", model_status="VERIFIED"),
        ProductLine("dns", "DNS network sensor (e.g. DNS-14)", r"\bDNS[-_]\d{2}\b", role="sensor",
                    notes="DNS-14: baud AV30 (76800 default), PIN AV31 (default 1011); LINKnet AI instance = LINKnet "
                          "address x 100 + 1.", status="VERIFIED"),
        ProductLine("enteliweb", "enteliWEB front end", r"\benteliWEB\b", role="supervisor",
                    notes="B-AWS and B-SCHUB; Windows Server 2016-2022 / Windows 10-11. The -API add-on licence enables "
                          "web services; the /enteliweb/api/.bacnet/ URL pattern is LIKELY (third-party sources).",
                    status="VERIFIED"),
    )
    quirks = {
        "max_apdu": "not stated in the O3 or enteliBUS PICS: read Max_APDU_Length_Accepted (property 62)",
        "segmentation": "O3 and enteliBUS: Tx and Rx with window size 1, so segmented reads are slow; poll with modest "
                        "ReadPropertyMultiple chunks (tuning advice UNVERIFIED)",
        "cov": "DS-COV-A/B and DS-COVP-A/B on O3 4.4.1 and enteliBUS 4.1; V4 4.14 adds DS-COVU-B",
        "proprietary_objects": "PG, CO, EV, BDE etc. are proprietary; type numbers are not published, so find them in "
                               "Object_List (types >= 128)",
        "priorities_note": "Not documented: which priority GCL+ or an operator manual command uses. Read Priority_Array "
                           "before writing. O3 4.4.1 PICS lists Priority_Array on AV, BV, MSV (and BitString / "
                           "CharString values, Lighting Output); the eZ PICS lists it on no object (lossy extracts).",
        "reserved_instances": "O3 firmware 2.3+: AV/BV/MV/CSV 1-999 and FIL 1-999, 1000-1099, 1200-1999 are reserved, "
                              "AIC/MIC 1-49 too (Delta KB Reserved Object Instance Ranges)",
        "version_property": "which Device property holds the product firmware is not in any controller PICS. The O3 "
                            "Edge BACnet guide points to the DEV 'Application Version' (read here as "
                            "Application_Software_Version, INFERRED); enteliWEB 4.1 fills Firmware_Revision with a "
                            "BACnet-stack build instead",
        "model_name": "no Delta controller PICS lists Model_Name: product-line detection is unconfirmed until one live "
                      "read",
        "status": "VERIFIED (PICS O3 4.4.1, enteliBUS 4.1, eZ 3.40-eZ2.1, BTL-31099) except where marked",
    }
    health = (
        HealthPoint("o3hub_can_term", "O3-HUB CAN termination status", r"^CAN Termination Status$", status="VERIFIED"),
    )
    exclude = (
        {"pattern": r"^(Play Light Ring Pattern|Light Ring Brightness|Send IR Code|IR Code \d+|Play Sound|Sound Volume|"
                    r"Power On Self Test Enable|Firmware Version|Send IR Blaster Code|CAN Termination Status)$",
         "reason": "Delta O3 configuration / diagnostic object"},
        {"pattern": r"^BACnetAddress$", "reason": "Delta eZ address object (AV97); writing it turns DNA off"},
    )
    # Which Device property carries the product firmware is not confirmed for any Delta controller (no controller PICS
    # lists Firmware_Revision or Application_Software_Version). O3 and V4-platform rules read `software`: the O3 Edge
    # BACnet guide says the DEV object's "Application Version" shows the firmware [INFERRED that this label is
    # Application_Software_Version, and that the V4 controllers do the same], hence LIKELY. The eZ rules stay on
    # `firmware` (no source either way) and are UNVERIFIED until a live read.
    # Internet-scan banners (Dec 2026) show enteliBUS doing this: eBMGR V3.40 / eBMGR-2 4.18.0.114 in software, a build
    # (six digits, or 7.14.0.EBUS.1.259) in firmware.
    compat = (
        # SecB0015: PHP flaws in the embedded HTTPS server affect all V4 controller firmware. 4.21.0.322 is the fix for
        # V4 IP controllers other than O3 (never 4.21.0.320: delayed-output bug); 4.18.3 LTS and O3's 4.19.1.3 pending.
        CompatRule("v4_secb0015", "V4 controller firmware before 4.21.0.322 has the embedded-web-server remote code "
                   "execution flaws CVE-2026-109618 / CVE-2026-109619 (Delta SecB0015)", model_re=V4_IP_NON_O3_RE,
                   field="software", min_version="4.0", max_version="4.21.0.322", level="warn", status="VERIFIED",
                   fix="Upgrade to 4.21.0.322 where supported (not 4.21.0.320). On 4.18 or earlier, 4.18.3 LTS is "
                       "pending; until then disable HTTPS on network port NP8, block inbound TCP 443 and keep the "
                       "controller on a trusted network.", source=SECB15),
        CompatRule("o3_secb0015", "O3 firmware before 4.19.1.3 has the embedded-web-server remote code execution flaws "
                   "CVE-2026-109618 / CVE-2026-109619 (Delta SecB0015)", model_re=O3_FW_RE, field="software",
                   min_version="4.0", max_version="4.19.1.3", level="warn", status="VERIFIED",
                   fix="Upgrade to O3 firmware 4.19.1.3 when available for the model; until then disable HTTPS on "
                       "network port NP8, block inbound TCP 443 and keep the device on a trusted network.",
                   source=SECB15),
        # SecB0016: Brotli decoder in Red5-PLUS and O3-EDGE firmware 4.18, 4.19 before 4.19.1.3, 4.21 before 4.21.322;
        # reachable only through Node-RED flows (Node-RED is off by default), so info level.
        CompatRule("secb0016_418", "Red5-PLUS / O3-EDGE firmware 4.18 includes the Brotli flaw CVE-2026-111497 (Delta "
                   "SecB0016; exposed only through Node-RED, off by default)", model_re=r"\bRed5[-_]PLUS|\bO3[-_]EDGE",
                   field="software", min_version="4.18", max_version="4.19", level="info", status="VERIFIED",
                   fix="Leave Node-RED disabled; the 4.18 update is pending.", source=SECB16),
        CompatRule("secb0016_419", "Red5-PLUS / O3-EDGE firmware 4.19 before 4.19.1.3 includes the Brotli flaw "
                   "CVE-2026-111497 (Delta SecB0016; exposed only through Node-RED)", model_re=r"\bRed5[-_]PLUS|\bO3[-_]EDGE",
                   field="software", min_version="4.19", max_version="4.19.1.3", level="info", status="VERIFIED",
                   fix="Upgrade to 4.19.1.3, or leave Node-RED disabled.", source=SECB16),
        CompatRule("secb0016_421", "Red5-PLUS / O3-EDGE firmware 4.21 before 4.21.322 includes the Brotli flaw "
                   "CVE-2026-111497 (Delta SecB0016; exposed only through Node-RED)", model_re=r"\bRed5[-_]PLUS|\bO3[-_]EDGE",
                   field="software", min_version="4.21", max_version="4.21.0.322", level="info", status="VERIFIED",
                   fix="Upgrade to 4.21.0.322 (not 4.21.0.320), or leave Node-RED disabled.", source=SECB16),
        # SecB0001 / ICSA-19-239-01 / CVE-2019-9569: enteliBUS 3.40 R5 build 571848 and earlier, fixed in 3.40 R6 build
        # 612850. V3 enteliBUS reports the build number alone in Firmware_Revision (McAfee's 2019 scan: eBMGR-TCH
        # "571848"; Home Assistant BACnet integration telemetry 2026: eBCON "802872", eBMGR-TCH "804872"). The -2 (V4)
        # models report "8.0.0.EBUS.1.387" and are excluded by the pattern and by min_version.
        CompatRule("entelibus_cve_2019_9569", "enteliBUS 3.40 firmware at or before R5 build 571848 has a remotely "
                   "exploitable buffer overflow (CVE-2019-9569, CVSS 9.8; Delta SecB0001)",
                   model_re=r"\beB(?:CON|MGR)(?:[-_]TCH)?\b(?![-_]2)", field="firmware", min_version="100000",
                   max_version="612850", level="warn", status="VERIFIED",
                   fix="Upgrade to enteliBUS 3.40 R6 build 612850 or later and keep the controller off the internet.",
                   source="Delta SecB0001 (2019-07-18); CISA ICSA-19-239-01"),
        # O3 firmware vs minimum enteliWEB / Proviso (Delta O3 KB "Software/Firmware Compatibility") [table VERIFIED]
        CompatRule("o3_419", "O3 firmware 4.19 needs enteliWEB 4.30+ and Proviso 2.14+", model_re=O3_FW_RE,
                   field="software", min_version="4.19", max_version="4.20", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_418", "O3 firmware 4.18 needs enteliWEB 4.29+ and Proviso 2.13+", model_re=O3_FW_RE,
                   field="software", min_version="4.18", max_version="4.19", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_416", "O3 firmware 4.16/4.17 needs enteliWEB 4.28+ and Proviso 2.11+", model_re=O3_FW_RE,
                   field="software", min_version="4.16", max_version="4.18", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_no_downgrade", "O3 on 4.x firmware cannot be downgraded to 2.x", model_re=O3_FW_RE,
                   field="software", min_version="4.0", level="info", status="LIKELY",
                   fix="Back up before any upgrade; there is no way back to 2.x.", source=O3_SRC),
        CompatRule("o3_27", "O3 firmware 2.7 needs enteliWEB 4.27+ and Proviso 2.9+", model_re=O3_FW_RE,
                   field="software", min_version="2.7", max_version="2.8", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_26", "O3 firmware 2.6 needs enteliWEB 4.25+ and Proviso 2.9+", model_re=O3_FW_RE,
                   field="software", min_version="2.6", max_version="2.7", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_24", "O3 firmware 2.4/2.5 needs enteliWEB 4.23+ (Proviso 2.7 / 2.8)", model_re=O3_FW_RE,
                   field="software", min_version="2.4", max_version="2.6", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_22", "O3 firmware 2.2/2.3 needs enteliWEB 4.20+ (Proviso 2.2 / 2.6)", model_re=O3_FW_RE,
                   field="software", min_version="2.2", max_version="2.4", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_21", "O3 firmware 2.1 needs enteliWEB 4.19+ with a patch for PG/GCL+ (Proviso 2.1)",
                   model_re=O3_FW_RE, field="software", min_version="2.1", max_version="2.2", level="info",
                   status="LIKELY", source=O3_SRC),
        CompatRule("o3_20", "O3 firmware 2.0 needs enteliWEB 4.18+ (Proviso 2.1)", model_re=O3_FW_RE,
                   field="software", min_version="2.0", max_version="2.1", level="info", status="LIKELY",
                   source=O3_SRC),
        CompatRule("o3_16", "O3 firmware 1.6 needs enteliWEB 4.16+ (Proviso 2.1)", model_re=O3_FW_RE,
                   field="software", min_version="1.6", max_version="2.0", level="info", status="LIKELY",
                   source=O3_SRC),
        # eZ firmware gates (eZV-440 Application Guide Ed. 2.6) [facts VERIFIED; property and version format unconfirmed]
        CompatRule("ezv_ev_messages", "eZV-440 / eZVP-440 firmware before 2.1 has no custom EV alarm messages" + EZ_UNCONF,
                   model_re=r"\beZVP?[-_]440", field="firmware", max_version="2.1", level="info", status="UNVERIFIED",
                   source="eZV-440 Application Guide"),
        CompatRule("ez_enocean", "eZ firmware before 2.2 has no enOcean GWT/GW objects" + EZ_UNCONF, model_re=EZ_RE,
                   field="firmware", max_version="2.2", level="info", status="UNVERIFIED",
                   source="eZV-440 Application Guide"),
        CompatRule("ez440_av97", "eZ-440R4-230 / eZP-440R4-230 firmware before 2.1 cannot take an address written to "
                   "AV97" + EZ_UNCONF, model_re=r"\beZP?[-_]440R4[-_]230", field="firmware", max_version="2.1",
                   level="info", status="UNVERIFIED", source="eZV-440 Application Guide"),
        CompatRule("ezfc_av97", "eZFC-424R4-24 / eZFCP-424R4-24 firmware before 2.2 cannot take an address written to "
                   "AV97" + EZ_UNCONF, model_re=r"\beZFCP?[-_]424R4[-_]24", field="firmware", max_version="2.2",
                   level="info", status="UNVERIFIED", source="eZV-440 Application Guide"),
        # V3 -> V4 database upgrade target firmware (KBA3334) [facts VERIFIED; property INFERRED as for the O3]
        CompatRule("v4_upgrade_ebus2", "enteliBUS-2 firmware before 4.15 cannot be the target of a V3 -> V4 database "
                   "upgrade (also needs enteliWEB 4.25+)", model_re=r"\beB(CON|MGR)[-_]2\b", field="software",
                   max_version="4.15", level="info", status="LIKELY", source=V4_SRC),
        CompatRule("v4_upgrade_red5", "Red5 firmware before 4.14.2 cannot be the target of a V3 -> V4 database upgrade "
                   "(also needs enteliWEB 4.25+); 4.14.2+ also has default AIC/AOC/MIC scale ranges built in",
                   model_re=r"\b(DC)?Red5\b", field="software", max_version="4.14.2", level="info", status="LIKELY",
                   source=V4_SRC),
    )
    tools = {
        "enteliWEB": "current front end and engineering tool (eW200/500/1000/2500/eWEnt); Device Actions > Save to File "
                     "for V3/V4 databases (extension not documented); V3 -> V4 upgrade needs 4.25+",
        "ORCAview (legacy V3)": "dongle-licensed workstation; databases .pdb (default_database.pdb)",
        "Flash Loader": "V3 firmware (.fls); does not save the database; eZ config -> programmable needs 3.40 R4",
        "O3 Setup (mobile app)": "Bluetooth, 6-digit PIN; O3 hub BACnet IP/Ethernet choice, MQTT broker, firmware",
        "N4 DeltaBench 2.0 (Niagara 4 add-on)": "Delta's own Niagara module set: manage Delta proprietary objects and "
                                                "properties, view/edit GCL+, save/restore databases and commission I/O "
                                                "from a station. Needs Niagara 4.14 and controllers on 4.18 firmware; "
                                                "included with Delta-branded Niagara licences, paid add-on otherwise "
                                                "(345920 up to 25 controllers, 345921 unlimited, 345922 upgrade)",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "PICS O3 4.4.1; PICS enteliBUS 4.1; BTL-31099 V4 platform",
        "eZV-440 Application Guide Ed. 2.6; DSC-R1616E Installation Guide; DNS-14 guide",
        "Delta O3 KB: BACnet Objects in the O3; Software/Firmware Compatibility",
        "O3-HUB Application Guide Ed. 1.9; O3 Sensor Hub 2 MQTT API Reference v1.0",
        "Delta KBA3334 V3 to V4 Database Upgrade",
        "enteliWEB and Red5-PLUS-1180 catalog sheets",
        "eZFC-424R4-24 Application Guide Ed. 2.6; enteliZONE Fan Coil Algorithm V2.5.x Application Guide",
        "PICS eZ configurable 3.40-eZ2.1; PICS enteliWEB 4.1; BTL-30076 (eZ), 30357 (eZNT), 30080 (DAC), 23809 (DSC)",
        "O3 Edge BACnet Application Guide; Delta Firmware Upgrade Guide; Delta KB Reserved Object Instance Ranges",
        "https://deltacontrols.com/wp-content/uploads/N4-DeltaBench-2.0-Catalog-Sheet-1.pdf",
        "https://www.fasken.com/en/experience/2016/07/delta-controls-acquired-by-delta-electronics",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        key = ctx.product_line.key if ctx.product_line else ""
        if key in ("ez", "ezv"):
            held = [p["name"] or f"{p['object_type']} {p['instance']}" for p in ctx.points
                    if p.get("commandable") and 800 <= int(p.get("instance") or -1) <= 899]
            # Delta's override rule is written for the programmable (P) models only; the eZ PICS lists no
            # Priority_Array, so nothing documented would hold a BACnet write on either kind.
            prog = bool(re.search(EZ_PROG_RE, str((ctx.info or {}).get("model") or ""), re.I))
            if key == "ezv":
                pts = "MV1 remote schedule; MV801 box mode has manual command states (CoolCmd_ / HeatCmd_)"
            else:
                pts = "on the fan-coil application BV4 remote occupancy and BV2 2-pipe media changeover"
            fix = (f"Use the network write points Delta documents instead ({pts}), or change the setpoint / input the "
                   "algorithm reads" + ("; or have a program hold the value." if prog else "."))
            if held and prog:
                out.append(Finding("info", "ez_factory_objects",
                                   "Objects 800-899 belong to the eZ factory algorithm. On this programmable model a "
                                   "program that overrides them must write more often than every 5 s or the algorithm "
                                   "takes control back (VERIFIED, eZ application guides, for programs). No Delta "
                                   "document says what happens to a one-shot BACnet write from this tool; the eZ PICS "
                                   "lists no Priority_Array, so it is probably overwritten at the next scan "
                                   "(UNVERIFIED): re-read the point after ~10 s.", held, fix, status="UNVERIFIED"))
            elif held:
                out.append(Finding("info", "ez_factory_objects",
                                   "Objects 800-899 belong to the eZ factory algorithm. Delta's override rule (rewrite "
                                   "within 5 s) covers programs on the programmable eZVP / eZP / eZFCP models only; "
                                   "this model does not read as one of those, and nothing documents a BACnet write to "
                                   "these objects on a configurable model (UNVERIFIED). Do not rely on such a write "
                                   "holding: re-read the point after ~10 s.", held, fix, status="UNVERIFIED"))
        if ctx.find(r"^BACnetAddress$"):
            out.append(Finding("info", "ez_av97", "AV97 BACnetAddress is present: writing it forces the BACnet address "
                               "and turns DNA (Derived Network Addressing) off. A 7th digit goes in its Description. "
                               "Re-enable DNA with the DNA checkbox on the DEV object.", ["BACnetAddress"],
                               status="VERIFIED"))
        if key in ("o3", "o3din", "entelibus"):
            out.append(Finding("info", "segmentation_window", "This Delta device segments with a window size of 1, so "
                               "large segmented replies (big object lists) are slow. Keep each ReadPropertyMultiple "
                               "call small.", status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        """DNA hints. VERIFIED (eZFC-424R4-24 guide p10): with DNA on, under a Delta parent, the last two digits of an
        MS/TP device's instance equal its MAC (parent 40100 + MAC 1 = 40101; no parent at power-up: instance = MAC).
        The full OEM|Area|System|Subnet decimal layout is still inferred, so the trunk-prefix note stays UNVERIFIED."""
        off, prefixes = [], defaultdict(set)
        for d in devices:
            net, _, mac = str(d["address"]).partition(":")
            if not (net.isdigit() and mac.isdigit()):
                continue
            inst, m = int(d["device_instance"]), int(mac)
            if 1 <= m <= 99:
                prefixes[net].add(inst // 100)
                if inst % 100 != m:
                    off.append(f"{d['address']} (instance {inst})")
        out = []
        if off:
            out.append(Finding("info", "dna_off", "Delta MS/TP device(s) whose instance does not end in their MAC. With "
                               "DNA (Derived Network Addressing) on, the last two digits of the instance equal the "
                               "MS/TP MAC (eZFC-424R4-24 guide), so these have DNA off (e.g. AV97 written on an eZ), a "
                               "hand-set instance, or a parent that is not a Delta device (DNA only works under one).",
                               off, status="VERIFIED"))
        mixed = [f"network {n}: prefixes {sorted(p)}" for n, p in prefixes.items() if len(p) > 1]
        if mixed:
            out.append(Finding("info", "dna_mixed_system", "Delta MS/TP devices on one trunk with different leading "
                               "digits (OEM/Area/System part) in the instance. Under DNA the prefix comes from the "
                               "parent controller, so a mix suggests DNA is off on some, a device powered up with no "
                               "parent (instance = MAC), or devices were moved between trunks. Inferred from the DNA "
                               "rule; Delta does not state it for a whole trunk.", mixed, status="UNVERIFIED"))
        return out

PROFILE = Delta()

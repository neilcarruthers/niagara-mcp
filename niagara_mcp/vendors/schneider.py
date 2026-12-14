"""Schneider Electric building automation: EcoStruxure Building Operation (EBO, formerly StruxureWare /
SmartStruxure) Enterprise Server, Edge Server and AS-P / AS-B automation servers, SpaceLogic IP
controllers (MP-C, MP-V, RP-C, IP-IO), Continuum b3 / bCX (Andover lineage), Building Expert (MPM),
the SpaceLogic touchscreen room controllers, SE8000 room controllers and I/A Series MNB controllers.
Research: 2026-12 (rounds 3 and 4), see guides/schneider.md.

No web API is wired up: EcoStruxure Web Services (EWS) is SOAP over POST at /EcoStruxure/DataExchange
with HTTP Digest authentication and a per-server licence, and REST exists only through the separately
licensed SmartConnector gateway. HttpApi does Basic/Bearer GET only.
"""

from __future__ import annotations

from dataclasses import replace

import re
from collections import defaultdict

from .base import CheckContext, CompatRule, Finding, ProductLine, VendorProfile

# SpaceLogic touchscreen room controller SXWTRCn500, BACnet Integration Guide 998-23139901-1 (May 2024) [VERIFIED]
TRC_HINTS = {
    "Room Temperature": "zone air temp", "Outdoor Temperature": "outside air temp",
    "Supply Temperature": "discharge air temp", "Room Humidity": "zone air humidity", "CO2 Level": "zone co2",
    "Occupied Heat Setpoint": "zone air temp heat occupied sp", "Occupied Cool Setpoint": "zone air temp cool occupied sp",
    "Occupancy Command": "occupied cmd", "Effective Occupancy": "occupied status",
}

# The integration guide stores writes at priorities 1-3 in EEPROM and 4-16 in RAM [VERIFIED]
TRC_EEPROM = "SXWTRC stores a value written at this priority in EEPROM (4-16 are held in RAM)"
TRC_WRITE_NOTE = ("SXWTRC room controllers store writes at priorities 1-3 in EEPROM (4-16 are held in RAM, per the "
                  "BACnet Integration Guide 998-23139901-1): repeated writes at 1-3 wear the memory, so keep "
                  "writes.priority at 4-16 for these devices.")

AS_RE = r"\bAS-[PB]\b|^AS$"  # a bare "AS": Model_Name of an automation server on 3.0 (live read)  # AS-P, AS-P-NL, AS-P-S, AS-B-24H, AS-B-36-P, AS-P-3, AS-P-L-3 ...
# BTL 31545 / 31591 list the server models only as "ES" and "CS" and no PICS prints Model_Name, so a real server
# may report a string this pattern misses (not changed: needs a live read).
SERVER_RE = r"\b(Enterprise|Edge)\s*Server\b|\bEBO\b|\bBuilding\s*Operation\b"
MPRP_RE = r"\bMP-[CV]\b|\bRP-[CV]\b"
# I/A Series MNB catalogue names from the SE knowledge base (MNB-V1, -V2, -70, -300, -1000); the Model_Name and the
# vendor ID these report are not documented.
MNB_RE = r"\bMNB-(V[12]|70|300|1000)\b"
MNB_OLD_RE = r"\bMNB-(V[12]|70|300)\b"  # the models the BO-override KB names; MNB-1000 is not affected
# SE8000 room controllers, from the one catalogue number the SE knowledge base gives (SE8300A5B00). ALC's SE6104 /
# SE6166 routers are a different product and do not match.
SE8000_RE = r"\bSE8\d{3}[A-Z]\d"
MP_BUILTIN_FIRST = 64001  # MP/RP built-in objects use instances 64001-65535 [VERIFIED, MP and MP/RP PICS]

MPRP_QUIRKS = {
    "segmentation": "transmit and receive, window 1 (MP PICS 2018, MP/RP PICS 2019): keep RPM batches small",
    "object_names": "max 32 bytes, no leading space",
    "builtin_instances": "user objects 10-64000; built-in objects 64001-65535 (names not published)",
    "proprietary_object_types": {128: "Script Function", 129: "IP Network Settings", 130: "Room Unit",
                                 131: "Room Unit Display", 132: "VAV Object", 133: "Flow Balance Data",
                                 134: "Settings"},
    "proprietary_properties": {517: "Infinity system path (Device)", 1639: "MPX serial number (Device)",
                               1600: "channel number (AI)", 1624: "autoconversion (AI)"},
    "cov": "DS-COV-A/B; COVU-B in BTL 31193",
}


class Schneider(VendorProfile):
    id = "schneider"
    name = "Schneider Electric (EcoStruxure Building Operation, SpaceLogic, Continuum)"
    aliases = ("ebo", "ecostruxure", "andover", "continuum", "struxureware", "tac", "schneider electric",
               "smartstruxure", "spacelogic", "smartx")
    # ASHRAE list [VERIFIED]: 10 = "Schneider Electric" (formerly "Tour Andover Controls Corporation": VERIFIED in the
    # Wireshark 1.2.0 copy of the list), 11 = "TAC", 19 = "TAC AB", 335 = "Schneider Electric". Only 10 is printed in
    # device documents (EBO AS/ES PICS 2024, MP and MP/RP PICS, b3xxx PICS 2013). Whether any product reports 11, 19
    # or 335 is UNVERIFIED; the Xenta 913 is a gateway and "not a native BACnet device", so it reports none.
    # 378 "Schneider Elektronik GmbH" and the drive-maker IDs are not Schneider building automation.
    # 140 "Viconics Electronics, Inc." (the SXWTRC / SE8000 lineage) is deliberately NOT claimed: no document read
    # says which vendor ID an SXWTRC or SE8000 reports, so those lines are found by model name only.
    vendor_ids = (10, 11, 19, 335)
    model_vendor_ids = (36, 140)  # 140 = Viconics (SE8000 room controllers; what they report is unconfirmed)
    vendor_name_re = r"schneider\s*electric|\bTAC\b|\bandover\b"
    product_lines = (
        ProductLine("trc", "SpaceLogic touchscreen room controller (SXWTRCn500, ex-Viconics)", r"\bSXWTRC",
                    role="thermostat",
                    notes="BACnet MS/TP. COM Address AV10 (default 254, range 0-254), baud MV8 (default Auto, "
                          "9600-115200), Max Master default 127 (0-127). Application MV119 is model-dependent. Lua "
                          "programming objects present. No segmentation, Max APDU 480. Writes at priorities 1-3 "
                          "are stored in EEPROM, 4-16 in RAM; '17' is the relinquish default. The guide prints no "
                          "vendor ID or vendor name: what an SXWTRC reports (10 or Viconics 140) is not documented.",
                    status="VERIFIED", name_hints=TRC_HINTS,
                    quirks={"segmentation": "none: no segmented messages in either direction (integration "
                                            "guide); keep ReadPropertyMultiple replies inside one APDU",
                            "max_apdu": "480 (integration guide 998-23139901-1)",
                            "priorities": {1: TRC_EEPROM, 2: TRC_EEPROM, 3: TRC_EEPROM,
                                           8: "EBO WorkStation Force, when an EBO server hosts the controller",
                                           16: "EBO's default write to a BACnet object value (EBO 1.4+), when an "
                                               "EBO server hosts the controller"},
                            "priorities_status": "VERIFIED for 1-3 (integration guide: EEPROM) and for what EBO "
                                                 "writes (SE KB); the controller's own use of the other slots is "
                                                 "not documented",
                            "write_note": TRC_WRITE_NOTE}),
        ProductLine("se8000", "SE8000 series room controller (ex-Viconics / SmartStruxure Lite)", SE8000_RE,
                    role="thermostat",
                    notes="Default device instance = model number + COM address: SE8300A5B00 at COM 57 is 83057, "
                          "so COM 1-127 gives 83xxx; a CommB address has to be set by hand (SE KB). MS/TP MAC "
                          "valid 1-127; the AS uses 0. No SE8000 PICS or integration guide was read: vendor ID "
                          "(10 or Viconics 140), segmentation, APDU and priorities are not documented here, and "
                          "the SXWTRC EEPROM rule is not known to apply.",
                    status="VERIFIED"),
        ProductLine("mnb", "I/A Series MNB controller (MNB-V1 / V2 / 70 / 300 / 1000)", MNB_RE,
                    notes="Legacy I/A Series MS/TP controllers, engineered with WorkPlace Tech. Firmware 1.420 or "
                          "older on MNB-V1, V2, 70 and 300: releasing an override on a BO can leave the value "
                          "not null; fixed in 1.424, MNB-1000 not affected (SE KB). The MNB firmware shown in EBO "
                          "can be stale because WorkPlace Tech upgrades it separately: refresh with Upload "
                          "Configuration, never Download (SE KB). No MNB PICS was read: vendor ID, Model_Name, "
                          "segmentation and priorities are not documented here.",
                    status="VERIFIED"),
        ProductLine("as", "EBO automation server (AS-P, AS-B)", AS_RE,
                    notes="PICS PP-v1.8 (fw 6.0.1): B-BC, rev 16, BACnet/IP router, MS/TP master and router on AS "
                          "only (9.6-76.8k, 1/4 unit load, 47 kOhm bias), BACnet/SC node and hub, BBMD, FD. BTL "
                          "31545 (fw 7.1.2.128, rev 19, 2026) adds AS-P-3 / AS-P-L-3, the Network Port object and "
                          "B-RTR / B-SCHUB / B-GW. The PICS gives Firmware_Revision '6.0.1' for EBO 6.0.1 and "
                          "Application_Software_Version 'N/A'. EBO does not support Life Safety objects. Becomes "
                          "a BACnet device only when a BACnet Interface is added (instance auto or manual). Object "
                          "names up to 254 characters. CpuUsage/MemUsage are WorkStation status data, not BACnet "
                          "objects. Classic AS is unsupported from EBO 3.2 (modernise to AS-P).",
                    status="VERIFIED",
                    quirks={"segmentation": "transmit and receive, window 1 (EBO PICS PP-v1.8)",
                            "cov": "DS-COV-A/B, DS-COVP-B"}),
        ProductLine("server", "EBO Enterprise Server / Edge Server", SERVER_RE, role="supervisor",
                    notes="Not Niagara. Same PICS as the AS (B-BC, window 1); BTL 31591 (fw 7.1.2) lists ES and CS "
                          "as B-AWS. The BTL listings call the models just 'ES' and 'CS' and no PICS prints "
                          "Model_Name, so a server may report a model this bolt-on does not recognise (UNVERIFIED). "
                          "Default BACnet write priorities are "
                          "set in the ES Interface Manager and inherited by every AS. Container Servers (Edge "
                          "Server / ES on Linux) can auto-generate duplicate Device IDs on one host.",
                    status="VERIFIED",
                    quirks={"segmentation": "transmit and receive, window 1 (EBO PICS PP-v1.8)"}),
        ProductLine("mprp", "SpaceLogic MP-C / MP-V / RP-C / RP-V IP controller", MPRP_RE,
                    notes="B-AAC (MP PICS fw 1.0/2.0, BACnet/IP only); BTL 31193 (fw 6.00.02) adds B-GW, MS/TP "
                          "9600-76800 and BACnet/SC. '-M' models (MP-C-24A-M, MP-C-36A-M) are MS/TP only. BACnet/IP "
                          "port 47808. Factory reset returns to AutoIP + DHCP and generally keeps the BACnet ID. A "
                          "second EBO server can only BACnet-host it and sees only the standard BACnet objects. "
                          "RP-C needs EBO 3.0 or later. 2026 specs: MP-C Pro (MP-C-15A/18A/18B/24A/36A, -BAA, -SMK) "
                          "names BACnet/IP and BACnet/SC but no MS/TP; RP-C Pro (RP-C-16B-F-24V-SF / -230V-SF) does "
                          "MS/TP through an RJ45 adapter (76800 max) from EBO 4.0.2, firmware 7.01.02 or later, "
                          "signed firmware only. BACnet/SC needs EBO 6.0.1 or later.",
                    status="VERIFIED", quirks=MPRP_QUIRKS),
        ProductLine("ipio", "SpaceLogic IP-IO module (IP-IO-DI10 / UIO10 / UIO5DOFA4)", r"\bIP-IO\b", role="io",
                    notes="Listed with the MP/RP controllers in BTL 31193 (B-AAC + B-GW).", status="VERIFIED"),
        ProductLine("b3", "Continuum b3 / bCX (Andover)", r"\bb3\d{3}|\bbCX\d",
                    notes="b3xxx PICS (fw 4.5, 2013): B-AAC, rev 6, MS/TP master 9600-76.8k, Max_Info_Frames 1-127. "
                          "Object names max 16 characters: first alphabetic, then alphanumeric, '_' or '.'. "
                          "(the SE KB says letters, digits and underscore only). "
                          "Programs: Plain English (Continuum) or Script (EBO); Plain English moved to Script needs "
                          "its bindings applied. Replacing a b3: flush used units first, a stale flash backup can "
                          "disrupt the MS/TP trunk. A new b3 ships with no valid MS/TP MAC and must be learned by "
                          "Continuum or EBO; configuring a new b3 from a third-party system is not supported, and "
                          "a b3 cannot create I/O or programs dynamically (SE KB). bCX (bCX4040, bCX4000) Comm2 MAC "
                          "defaults to 0 and b3s cannot work at MAC 0: keep the bCX at 0 and move any third-party "
                          "device off MAC 0 (SE KB). Changing a b3 device ID needs a RoamIO2 and the BACnet Service "
                          "Tool with the b3 off the trunk (SE KB).",
                    status="VERIFIED",
                    # a b3810 answered Model_Name "b3810" in a plugfest EPICS file (guide source 67); bCX is still a
                    # catalogue name
                    model_status="VERIFIED",
                    quirks={"segmentation": "transmit and receive, window 1 (b3xxx PICS)",
                            "object_names": "max 16 characters",
                            "priorities": {8: "Continuum CyberStation operator changes from graphics (workstation "
                                              "default); EBO WorkStation Force when EBO hosts the b3",
                                           10: "b3 Script / Continuum Plain English and CyberStation programs",
                                           16: "Continuum schedules (default) and WriteProperty without a priority; "
                                               "EBO's default write"},
                            "priorities_status": "VERIFIED (SE KB: default BACnet priority in EBO; CyberStation "
                                                 "program priority; Plain English vs graphics; BACnet schedules). "
                                                 "The CyberStation values are workstation defaults and can be "
                                                 "changed"}),
        ProductLine("building_expert", "EcoStruxure Building Expert / SmartStruxure Lite (MPM)",
                    r"\bMPM\b|Building\s*Expert|SmartStruxure\s*Lite",
                    notes="BACnet/Ethernet is the default (switch to BACnet/IP, UDP 47808, if needed). Every "
                          "Manager needs a unique device instance. Per-point write priority from firmware 2.4.x.",
                    status="VERIFIED",
                    quirks={"priorities": {10: "Building Expert monitor's default BACnet write priority",
                                           8: "default write priority on Managers upgraded from firmware 2.3.x or "
                                              "older"},
                            "priorities_status": "VERIFIED (SE KB: MPM BACnet Integration)"}),
    )
    quirks = {
        "max_apdu": "not printed in any Schneider PICS read (SXWTRC: 480): read Max_APDU_Length_Accepted from the "
                    "device",
        "segmentation": "window 1 on AS/ES, MP/RP and b3; none on SXWTRC: keep ReadPropertyMultiple batches small",
        "priorities": {8: "EBO WorkStation Force (manual operator override) on a BACnet object; Continuum "
                          "CyberStation operator changes from graphics (default)",
                       10: "Script programs created in b3; Continuum Plain English / CyberStation programs",
                       16: "EBO's default write to a BACnet object value (EBO 1.4+); Continuum schedules (default) "
                           "and WriteProperty without priority; schedules bound at 16 can interfere with simple "
                           "manual overrides"},
        "priorities_status": "VERIFIED (SE KB: default BACnet priority level in EBO; CyberStation command priority; "
                             "Plain English vs graphics; BACnet schedules). The EBO values are the priorities EBO "
                             "uses when it writes to BACnet objects; how an object hosted in an AS or ES arbitrates "
                             "writes from an outside client is not documented. Defaults are set in the ES Interface "
                             "Manager and in the CyberStation workstation settings, and Schneider's advice is one "
                             "scheme for the whole site. Writing at 8 collides with Force",
        "proprietary_properties": {515: "Serial_Number (Device, from the MAC address)",
                                   517: "Infinity path (Device): marks an EBO or Continuum device",
                                   "512-522": "Schedule transition times/values for Optimum Start-Stop"},
        "object_names": "AS/ES up to 254 characters; MP/RP 32 bytes; b3 16 characters",
        "mstp": "bCX Comm2 defaults to MAC 0 and the AS uses MAC 0: keep third-party devices off MAC 0 (SE KB)",
    }
    compat = tuple(replace(r, status="LIKELY") for r in (
        # The EBO version is assumed to be what an AS/ES reports as its firmware revision: the PICS gives
        # Firmware_Revision "6.0.1" for EBO 6.0.1 (Application_Software_Version is "N/A") and the BTL listings give
        # 7.1.2 and the four-part 7.1.2.128. No live read-back was seen, so the mapping is still an inference.
        CompatRule("sbo_pre15", "Building Operation versions up to 1.8.1 must be upgraded sequentially; this one is "
                   "older than 1.5", model_re=AS_RE + "|" + SERVER_RE, field="firmware", max_version="1.5",
                   level="info", fix="Follow the minimum upgrade path in Schneider's 'Rules for Upgrading'.",
                   source="SE KB: Rules for Upgrading"),
        CompatRule("sbo_15_17", "SBO 1.5-1.7 cannot go straight to EBO 3.2: upgrade to 2.0 first",
                   model_re=AS_RE + "|" + SERVER_RE, field="firmware", min_version="1.5", max_version="1.8",
                   level="info", source="SE FAQ FA378202"),
        CompatRule("sbo_18", "SBO 1.8 cannot go straight to EBO 3.2: upgrade to 3.1 first",
                   model_re=AS_RE + "|" + SERVER_RE, field="firmware", min_version="1.8", max_version="1.9",
                   level="info", source="SE FAQ FA378202"),
        CompatRule("ebo_device_id", "The BACnet Device ID of an ES / AS-P / AS-B cannot be changed before EBO 3.2.3",
                   model_re=AS_RE + "|" + SERVER_RE, field="firmware", max_version="3.2.3", level="info",
                   source="SE KB: BACnet device Instance Number in EcoStruxure"),
        CompatRule("asp_usb_ipv6", "Upgrading an AS-P / AS-B to 3.2.x over USB uses IP-over-USB and fails unless IPv6 "
                   "is enabled on the PC", model_re=AS_RE, field="firmware", max_version="3.2", level="info",
                   fix="Enable IPv6 on the laptop's network adapters before running Device Administrator.",
                   source="SE KB: Unable to upgrade AS-P to V3.2.x using USB"),
        CompatRule("mpm_priority", "Building Expert Manager firmware before 2.4 has no per-point write priority; "
                   "Managers upgraded from 2.3.x or older write at priority 8 instead of 10",
                   model_re=r"\bMPM\b|Building\s*Expert|SmartStruxure\s*Lite", field="firmware", max_version="2.4",
                   level="info", source="SE KB: MPM BACnet Integration"),
        # "1.420 or older" is what the KB names; 1.424 has the fix. That an MNB reports this number as its firmware
        # revision is an inference.
        CompatRule("mnb_bo_override", "I/A Series MNB-V1 / V2 / 70 / 300 firmware 1.420 or older: releasing an override "
                   "on a binary output can leave a value in the priority array instead of null (fixed in 1.424)",
                   model_re=MNB_OLD_RE, field="firmware", max_version="1.421", level="info",
                   fix="Upgrade the MNB firmware with WorkPlace Tech, and check the priority array after a release.",
                   source="SE KB: Problem with Override control of BACnet Output objects"),
    ))  # LIKELY: which Device property holds the version is inferred, not read from a device
    tools = {
        "WorkStation / WebStation": "EBO engineering and operation; editing needs the Editors licence SXWSWEDIT00001",
        "Script editor": "successor of Continuum Plain English; imported PE needs header/footer removed and bindings "
                         "applied",
        "Function Block editor": "AS/ES programs; not interchangeable with TAC Menta (Xenta)",
        "Building Commission (formerly eCommission)": "SpaceLogic IP controller commissioning, IP changes, firmware",
        "Device Administrator": "AS firmware upgrade (USB from 3.2.1 needs IPv6 on the PC)",
        "Backups": ".xbk backup sets; restore needs the exact same version incl. hotfixes",
        "XML export/import": "editing exported XML is unsupported; no CSV points-list export documented",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "EcoStruxure Building Operation AS/ES B-BC PICS PP-v1.8 (Jan 2024)",
        "EcoStruxure MP Series PICS (2018); MP and RP Series PICS (2019); BTL Listing 31193 SpaceLogic",
        "b3xxx Series PICS (2013)",
        "BTL Listings 31545 and 31591 EcoStruxure Building Operation (fw 7.1.2, 2026)",
        "SpaceLogic MP-C Pro specification 03-70035-04 and RP-C Pro specification (2026)",
        "SpaceLogic Touchscreen Room Controllers BACnet Integration Guide 998-23139901-1",
        "Schneider Electric Community knowledge base (priorities, device IDs, upgrades, EWS, b3/bCX, MNB, SE8000)",
        "Product Announcement PA-00349 (EWS licences)",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        key = ctx.product_line.key if ctx.product_line else ""
        if key == "mprp":
            builtin = [p["name"] for p in ctx.points if int(p.get("instance") or 0) >= MP_BUILTIN_FIRST]
            if builtin:
                out.append(Finding("info", "mp_builtin_objects", f"{len(builtin)} object(s) at instance "
                                   f"{MP_BUILTIN_FIRST} or above: on MP/RP controllers those are built-in objects, "
                                   "not engineered points. Their names are not published; review them by hand.",
                                   builtin, status="VERIFIED"))
        if key == "b3":
            long_names = [p["name"] for p in ctx.points if len(p["name"] or "") > 16]
            if long_names:
                out.append(Finding("warn", "b3_name_length", "Object names longer than 16 characters on a b3: the "
                                   "b3xxx PICS and the SE knowledge base limit b3 names to 16 (letters, digits and "
                                   "underscore; the PICS also allows '.'), so these may not be b3 objects or were "
                                   "truncated.", long_names, status="VERIFIED"))
        if key in ("as", "server", "b3"):
            out.append(Finding("info", "ebo_priorities", "When EBO writes to a BACnet object it uses priority 16 by "
                               "default and 8 for a WorkStation Force (operator override); b3 Script and Continuum "
                               "Plain English programs write at 10, CyberStation graphics at 8 and Continuum "
                               "schedules at 16 by default. An override at 8 collides with Force. How an object "
                               "hosted in an AS or ES arbitrates writes from an outside client is not documented.",
                               fix="Agree one priority scheme for the whole site (ES Interface Manager) before "
                                   "writing.", status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        out: list[Finding] = []
        servers = defaultdict(list)
        for d in devices:
            if re.search(AS_RE + "|" + SERVER_RE, str(d.get("model") or ""), re.I):
                servers[int(d["device_instance"])].append(d["address"])
        dup = [a for addrs in servers.values() if len(addrs) > 1 for a in addrs]
        if dup:
            out.append(Finding("warn", "ebo_duplicate_device_id", "EBO servers sharing a BACnet Device ID (or one server "
                               "answering on two addresses). The "
                               "auto-ID algorithm fails on Container Servers (Edge Server / ES on Linux), which can "
                               "get the same ID on one host; duplicates block discovery.", dup,
                               "Open the BACnet Interface, use 'Edit in Wizard' and set a unique Device ID.",
                               status="VERIFIED"))
        return out


PROFILE = Schneider()

"""Trane: Tracer SC / SC+ and Concierge (supervisors, not Niagara), Tracer UC210 / UC400 / UC600 /
UC800 unit controllers, Symbio 210 / 400-B / 500 / 700 / 800, BCI BACnet interfaces, and the
service tools (Tracer TU, TGP2, BACnet Setup Tool, Symbio UI). Research: 2026-12 (rounds 3 and 4), see
guides/trane.md.

Trane names objects as spaced English phrases with meaningful suffixes: Local (hard-wired),
BAS (written by a third-party BAS), Active (arbitrated value in use), Status, Request / Command.
The same instance means different things per application (AV112 is a CO2 value on a fan coil and a
discharge setpoint on a WSHP), so hints are by name only.

Model matching: BTL listings print the Symbio model numbers as bare "800", "210" and "210e". A bare number
is not matched here (model_re is not gated by vendor ID, and "800" alone could be anyone's); if a Symbio
returns only that as Model_Name the device is still Trane by vendor ID 2 but gets no product line.
Which Model_Name a Symbio or a Tracer SC+ really returns is not published.
"""

from __future__ import annotations

import re

from .base import CheckContext, CompatRule, Finding, HealthPoint, ProductLine, VendorProfile

# UC400 / Symbio 500 VAV application, Tracer SC+ IOM Appendix C [VERIFIED names; instances not published]
VAV_HINTS = {
    "Space Temperature Local": "zone air temp", "Space Temperature BAS": "zone air temp",
    "Space Temperature Active": "zone air temp effective",
    "Space Temperature Setpoint Local": "zone air temp sp", "Space Temperature Setpoint BAS": "zone air temp sp",
    "Space Temperature Setpoint Active": "zone air temp effective sp",
    "Space CO2 Concentration Local": "zone co2", "Space CO2 Concentration BAS": "zone co2",
    "Space CO2 Concentration Active": "zone co2",
    "Discharge Air Temperature": "discharge air temp", "Discharge Air Flow": "discharge air flow",
    "Air Valve Position Status": "damper position", "Supply Fan Speed": "fan speed cmd", "Fan Output": "fan run cmd",
    "Air Flow Setpoint Active": "discharge air flow effective sp",
    "Air Flow Setpoint Minimum": "discharge air flow min sp", "Air Flow Setpoint Maximum": "discharge air flow max sp",
    "Air Flow Setpoint Minimum Heat": "discharge air flow heat min sp",
    "Air Flow Setpoint Maximum Heat": "discharge air flow heat max sp",
    "Unoccupied Cooling Setpoint": "zone air temp cool sp", "Unoccupied Heating Setpoint": "zone air temp heat sp",
    "Occupancy Request": "occupied cmd", "Occupancy Status": "occupied status", "Occupancy Input": "occupied status",
}
# Symbio 400-B/500 fan coil / blower coil / unit ventilator (BAS-SVP060A-EN) and WSHP (BAS-SVP061C-EN) [VERIFIED];
# entering/leaving water temperatures are left out (the loop differs per application)
UNITARY_HINTS = {
    "Space Temperature Local": "zone air temp", "Space Temperature BAS": "zone air temp",
    "Space Temperature Active": "zone air temp effective",
    "Space Temperature Setpoint Local": "zone air temp sp", "Space Temperature Setpoint BAS": "zone air temp sp",
    "Space Temperature Setpoint Active": "zone air temp effective sp",
    "Space Humidity Local": "zone air humidity", "Space Humidity BAS": "zone air humidity",
    "Space Humidity Active": "zone air humidity", "Space CO2 Concentration Local": "zone co2",
    "Space CO2 Concentration BAS": "zone co2", "Discharge Air Temperature": "discharge air temp",
    "Outside Air Temperature Local": "outside air temp", "Outdoor Air Temperature BAS": "outside air temp",
    "Outdoor Air Temperature Active": "outside air temp", "Outdoor Air Damper Position": "outside air damper cmd",
    "Chilled Water Valve Command": "chilled water valve cmd", "Heating Valve Command": "hot water valve cmd",
    "Supply Fan Speed Request": "fan speed cmd", "Supply Fan Speed BAS": "fan speed cmd",
    "Supply Fan Status": "fan run status", "Supply Fan Enable": "fan run cmd",
    "Unoccupied Cooling Setpoint": "zone air temp cool sp", "Unoccupied Heating Setpoint": "zone air temp heat sp",
    "Occupancy Input": "occupied status", "Occupancy Request": "occupied cmd",
}
# UC400 FC/BC/UV/WSHP and Symbio 500 unitary set, BAS-SVP080A-EN Table 3 p.13 [VERIFIED; same IDs as the Symbio
# 400-B/500 guide]. Mode/occupancy instances differ between UC400 WSHP and VS-WSHP, so still by name only.
UC400_WSHP_HINTS = {
    "Space Temperature BAS": "zone air temp", "Space Temperature Setpoint BAS": "zone air temp sp",
    "Unoccupied Cooling Setpoint": "zone air temp cool sp", "Unoccupied Heating Setpoint": "zone air temp heat sp",
    "Occupancy Request": "occupied cmd",
}
# Symbio 700 Voyager 3 (BAS-SVP066B-EN) and Symbio 800 IntelliPak (BAS-PTS003B-EN) [VERIFIED]
RTU_HINTS = {
    "Outdoor Air Temperature Local": "outside air temp", "Outdoor Air Temperature Active": "outside air temp",
    "Outdoor Air Relative Humidity Local": "outside air humidity", "Outdoor Air Humidity Active": "outside air humidity",
    "Return Air Humidity Local": "return air humidity", "Space Humidity Active": "zone air humidity",
    "Space Humidity Input": "zone air humidity", "Discharge Air Temperature Local": "discharge air temp",
    "Discharge Air Temperature": "discharge air temp", "Return Air Temperature Input": "return air temp",
    "Return Air Temperature Active": "return air temp", "Duct Static Pressure Local": "discharge air pressure",
    "Space Temperature Input": "zone air temp", "Space CO2 Concentration Input": "zone co2",
    "Outdoor Air Flow Active": "outside air flow", "Outdoor Air Flow Local": "outside air flow",
    "Space Static Pressure Active": "zone air pressure", "Space Static Pressure Local": "zone air pressure",
    "Outdoor Air Damper Command": "outside air damper cmd", "Supply Fan Speed Command Status": "fan speed cmd",
    "Occupancy Input BAS": "occupied cmd", "Occupancy Request": "occupied cmd", "Occupancy Status": "occupied status",
    "Occupancy Input": "occupied status", "Discharge Air Cooling Setpoint BAS": "discharge air temp cool sp",
}
# Symbio 800 Agility chiller (BAS-SVP047B-EN) [VERIFIED names]
CHILLER_HINTS = {"Chilled Water Setpoint": "chilled water leaving temp sp"}

UC600_TREND_NOTE = ("third-party discovery of data logs, or Who-Has traffic, can drive the UC600 CPU to 100 % and drop "
                    "the whole MS/TP link (no Who-Has filter on the UC600); do not enumerate its Trend Logs")
UC600_TREND_SCOPE = ("Trane KB 44433560370957 describes a UC600 running a KCC program (shipped with many data logs and "
                     "TU trends) behind a JCI front end; it gives no firmware limit and does not say every UC600 is "
                     "affected, and the UC600 integration guide BAS-SVP18E is silent, so for other UC600s this is a "
                     "precaution")
# "TES Workstation" is what a Tracer Ensemble reported as Model_Name (HVAC-Network-Scanner field report, 2026-04-20;
# it also refused ReadPropertyMultiple, which the client's RPM fallback handles).
SUPERVISOR_RE = r"tracer\s*sc(\+|\b)|\bconcierge\b|\bensemble\b|\bTES\s+Workstation\b"
BCU_RE = r"tracer\s+building\s+control\s+unit|\bBMT[SWX]\b"
# Which Device property carries the SC+ (Synchrony) version is not published, so each SC+ rule exists twice
SC_VERSION_NOTE = ("; the rule is from Trane's release notes and reads Application_Software_Version, where Tracer SC and "
                   "SC+ report their release (e.g. \"v6.40.2415 (release)\")")
# BAS sensor points with a documented 15-minute rule
S400_REFRESH_RE = r"^(Space Temperature|Outdoor Air Temp(erature)?|Space Humidity|(Entering|Source) Water Temp(erature)?) BAS$"
S700_REFRESH_RE = (r"^(Outdoor Air Temperature|Space Temperature|Outdoor Air Humidity|Space Static Pressure|"
                   r"Space CO2 Concentration|Space Humidity|Return Air Humidity|Return Air Temperature|"
                   r"Occupancy Input) BAS$")
S400_WRITE_NOTE = ("the 15-minute rule covers the four BAS sensor points only (Space Temperature BAS, Outdoor Air Temp "
                   "BAS, Space Humidity BAS, Entering Water Temp BAS): not rewritten within 15 min, the object goes to "
                   "fault and the unit reverts to its own sensor; they are in fault at power-up and out of service by default. "
                   "No refresh rule is printed for setpoint or occupancy BAS points. A point is only used once it is "
                   "set to BAS in the Symbio UI (Tools > BAS Control Selection)")
S700_WRITE_NOTE = ("the 900 s heartbeat is listed on the sensor BAS points (outdoor/space/return temperature and "
                   "humidity, space static pressure, space CO2) and Occupancy Input BAS 'must be written to once every "
                   "15 minutes'; setpoint BAS points list heartbeat 0 (no refresh rule) and must be written above "
                   "priority 14. What the unit does when a heartbeat expires is not described in the part of the "
                   "guide that was read")
S800_WRITE_NOTE = ("the IntelliPak points list shows 'Heartbeat (seconds)' 900 on some BAS analog points (e.g. Discharge "
                   "Air Temperature BAS) and 0 on others; no Trane text read says what happens on expiry, so a one-time "
                   "write to a 900 s point may not hold [LIKELY]. Not addressed for Agility chillers")
UC600_WRITE_NOTE = ("BAS sensor points are out of service by default and the UC600 guide asks the BAS for 'a routine "
                    "update' of them; no interval is documented (the present value keeps the last value written)")


class Trane(VendorProfile):
    id = "trane"
    name = "Trane (Tracer SC+, UC400/UC600, Symbio)"
    aliases = ("tracer", "symbio")
    vendor_ids = (2,)  # "The Trane Company" on the ASHRAE list [VERIFIED]; BTL listings say "Trane U.S. Inc."
    vendor_name_re = r"\btrane\b"
    product_lines = (
        ProductLine("sc", "Tracer SC / SC+ / Concierge / Ensemble (Trane supervisor, not Niagara)", SUPERVISOR_RE,
                    role="supervisor",
                    notes="SC+: B-BC; 3 MS/TP links (60 devices each, 180 total), 240 BACnet/IP devices per SC+ and per "
                          "facility; BACnet/SC from 5.6 (Node) / 5.8 (Hub, CA); Comm 3/4 direct-wired from 6.0; BACnet "
                          "Service Filtering for Who-Has storms. Rotary 1-419 (0 = factory, unusable). Overrides: High "
                          "8, Medium 11, Low 13 (default). API Builder (6.2) is a REST client only. Ensemble: B-AWS + "
                          "B-SCHUB. Not published: the Model_Name an SC+ returns and which Device property holds the "
                          "Synchrony version.",
                    status="VERIFIED"),
        ProductLine("bcu", "Tracer Summit BCU (BMTS / BMTW / BMTX, legacy supervisor)", BCU_RE, role="supervisor",
                    notes="Reports Vendor Name 'Trane' and Model Name 'Tracer Building Control Unit'. Firmware Revision "
                          "= version and date of the factory software; Application Software Revision = the version "
                          "saved at the workstation, 'not necessarily the version in the BCU' (Tracer Ensemble help, "
                          "customer-hosted copy). BMTW and BMTX convert from BACnet/Ethernet to BACnet/IP with "
                          "BCUconfig.exe (Schneider Electric community article; BMTS not named).",
                    status="LIKELY", model_status="LIKELY"),
        ProductLine("uc600", "Tracer UC600 programmable AHU/plant controller", r"\bUC\s?600\b",
                    notes="B-AAC; segmentation window 1; DS-COV-B; strings max 64 bytes; MS/TP 9600-76800 (default "
                          "76800); MAC 0 reserved for a Tracer SC on the link. " + UC600_TREND_NOTE + ".",
                    status="VERIFIED",
                    quirks={"segmentation": "segmented request and response messages, window 1", "cov": "DS-COV-B",
                            "string_limit": "64 bytes", "skip_trend_logs": True,
                            "skip_trend_logs_note": UC600_TREND_NOTE,
                            "skip_trend_logs_status": "VERIFIED (Trane KB 44433560370957). Scope: " + UC600_TREND_SCOPE,
                            "write_note": UC600_WRITE_NOTE,
                            "write_refresh_status": "interval NOT documented for the UC600 (BAS-SVP18E p.12)"}),
        ProductLine("uc400", "Tracer UC400 programmable unit controller (VAV, FCU, RTU, WSHP)", r"\bUC\s?400\b",
                    notes="B-ASC (BTL-25122, fw 8.0); DS-COV-B; MS/TP 9600-76800. Standalone: device ID = rotary MAC. "
                          "Set the rotary before power-up. Configure with Tracer TU or the BACnet Setup Tool.",
                    status="VERIFIED", model_status="VERIFIED", quirks={"cov": "DS-COV-B"}, name_hints={**UC400_WSHP_HINTS, **VAV_HINTS}),
        ProductLine("uc210", "Tracer UC210 unit controller", r"\bUC\s?210\b",
                    notes="MS/TP; supported by the BACnet Setup Tool and Tracer TU.", status="VERIFIED"),
        ProductLine("uc800", "Tracer UC800 chiller controller", r"\bUC\s?800\b",
                    notes="BACnet MS/TP, LonTalk, Modbus (mix LIKELY). Not supported by the BACnet Setup Tool; use "
                          "Tracer TU over USB. Single Link Access needs UC800 firmware 5.24+.",
                    status="VERIFIED"),
        ProductLine("symbio210", "Symbio 210 / 210e (VAV, bypass)", r"\bsymbio\s*210",
                    notes="B-BC (BTL-30737, rev 15); BACnet/IP, MS/TP to 76800, ZigBee; DS-COV-A/B.",
                    status="VERIFIED", quirks={"cov": "DS-COV-A/B"}, name_hints=VAV_HINTS),
        ProductLine("symbio400_500", "Symbio 400-B / 500 (fan coil, blower coil, UV, WSHP, VAV)", r"\bsymbio\s*(400|500)",
                    notes="B-BC; MS/TP, optional Modbus RTU (19200, holding-register priority 12). The four BAS sensor "
                          "values (space temperature, outdoor air temperature, space humidity, entering water "
                          "temperature) must be rewritten at least every 15 min or the object faults and the unit "
                          "reverts to its own sensor; sensor objects start in fault at power-up. Set up with the "
                          "Symbio UI over USB (http://198.80.18.1), which replaces the BACnet Setup Tool: Tools > BAS "
                          "Control Selection picks BAS or Local per sensor/setpoint.",
                    status="VERIFIED", name_hints={**VAV_HINTS, **UNITARY_HINTS},
                    quirks={"write_refresh_s": 900,
                            "write_refresh_status": "VERIFIED for the four BAS sensor points (BAS-SVP060A p.12, "
                                                    "BAS-SVP061C p.15); no rule printed for setpoint or occupancy BAS "
                                                    "points",
                            "write_note": S400_WRITE_NOTE}),
        ProductLine("symbio700", "Symbio 700 (Voyager 3, Precedent, Odyssey RTU)", r"\bsymbio\s*700",
                    notes="MS/TP default 76800; Modbus. Sensor BAS points list a 900 s heartbeat and Occupancy Input "
                          "BAS must be written every 15 min; setpoint BAS points list heartbeat 0. Air-Fi setpoint at "
                          "14, wired setpoint at 15: write Space Temperature Setpoint BAS at priority 13 or a lower number (a stronger slot).",
                    status="VERIFIED", name_hints=RTU_HINTS,
                    quirks={"write_refresh_s": 900,
                            "write_refresh_status": "VERIFIED for sensor BAS points (Heartbeat Interval 900 s) and "
                                                    "Occupancy Input BAS (BAS-SVP066B Table 3, Appendix A); setpoint "
                                                    "BAS points list 0; behaviour on expiry not described",
                            "write_note": S700_WRITE_NOTE}),
        ProductLine("symbio800", "Symbio 800 (chillers, IntelliPak)", r"\bsymbio\s*800",
                    notes="B-AAC + B-RTR + B-BBMD (BTL-30575-1, rev 15; BTL and PICS print the model as '800'); "
                          "BACnet/IP UDP 47808, MS/TP default 76800 (rotary 000 disables MS/TP), Modbus, LonTalk "
                          "adapter; DS-COV-A/B. Web UI over USB only. Enable BBMD only if it is the only BACnet/IP "
                          "device on its subnet. IntelliPak BAS analog points list a 900 s heartbeat (behaviour not "
                          "documented).",
                    status="VERIFIED",
                    quirks={"cov": "DS-COV-A/B",
                            "segmentation": "segmented request and response messages, window 1 (PICS BAS-PRG023C)",
                            "write_note": S800_WRITE_NOTE,
                            "write_refresh_status": "LIKELY: a 900 s heartbeat is listed (BAS-PTS003B/C) but no text "
                                                    "defines it, so no write_refresh_s is set"},
                    name_hints={**RTU_HINTS, **CHILLER_HINTS}),
        ProductLine("bci", "BCI-R / BCI2-R / BCI-C / BCI-I BACnet interface", r"\bBCI2?-[RCI]\b", role="gateway",
                    notes="Set up with the BACnet Setup Tool. BCI-I/C/R: B-ASC, rev 14, MS/TP up to 115200 (BTL-25120; "
                          "the Setup Tool default is 76800). BCI2: B-BC, rev 15, BACnet/IP, MS/TP to 76800, ZigBee "
                          "(BTL-30829). BCI2-R: no dials; factory address random 031-127 "
                          "(on a label), device ID = address; web UI 198.80.18.1 on the USB port; its overrides do "
                          "not expire. Do not interrupt the first point-list build ('Rebuild BCI Points').",
                    status="VERIFIED"),
    )
    # Suffix grammar tokens the built-in vocabulary lacks (Active/Status/Command already exist)
    abbrev = {"bas": [], "local": [], "request": ["cmd"]}
    quirks = {
        "priorities": {1: "life safety",
                       5: "third-party BAS on sensor-backed setpoints (Trane: 'a BAS can control at priority 5 or "
                          "higher')",
                       6: "minimum on/off (reserved)", 7: "Trane communicating touch-screen zone sensor",
                       8: "Tracer SC+ 'Manual Override High'", 9: "Tracer SC+ linear reset with Trim/Respond",
                       11: "Tracer SC+ 'Manual Override Medium'",
                       13: "Tracer SC+ 'Manual Override Low' (default for user and simple overrides)",
                       14: "Air-Fi sensor setpoint (Symbio 700)", 15: "wired setpoint input (Symbio 700)"},
        "priorities_status": "VERIFIED table (SC+ IOM BAS-SVX077V; zone sensor guide BAS-SVP080A; Symbio 700 guide "
                             "BAS-SVP066B). Writing at 8 shares SC+ Manual Override High; 9 and 11 are SC+ slots too, "
                             "and only 10 and 12 have no documented Trane user. No Trane document recommends a "
                             "priority for third parties beyond '5 or higher' (sensor-backed setpoints) and 'higher "
                             "than 14' (Symbio 700 setpoints), so any other choice is UNVERIFIED: confirm per site "
                             "with the Tracer TU Override Request window",
        "write_refresh": "set per product line (write_refresh_s on Symbio 400-B/500 and Symbio 700 only): Symbio "
                         "400-B/500 four BAS sensor points 15 min; Symbio 700 sensor BAS points and Occupancy Input BAS "
                         "900 s; Symbio 800 IntelliPak lists a 900 s heartbeat without saying what it does; UC600 "
                         "wants 'a routine update' with no interval; nothing documented for UC210/UC400/Symbio 210 or "
                         "for setpoint BAS points",
        "bas_points_only": "third parties should write only points with 'BAS' in the name. UC210/400/600 and BCI: the "
                           "unit must be in BAS Control (System Control Command, BACnet Setup Tool; default Standalone "
                           "ignores BAS values). Symbio 400-B/500: each sensor/setpoint is set to BAS or Local under "
                           "Tools > BAS Control Selection in the Symbio UI",
        "max_apdu": "not documented for any Trane product; read Max_APDU_Length_Accepted from the Device object",
        "names": "tag by name, not instance: the same instance means different things per application",
    }
    health = (
        HealthPoint("diagnostic_present", "Diagnostic present (Symbio 800)", r"^Diagnostic Present$", warn_above=0,
                    status="LIKELY"),
        HealthPoint("diagnostic", "Trane diagnostic", r"^Diagnostic: ", warn_above=0, status="LIKELY"),
        HealthPoint("comm_status", "Communication status", r"^Communication Status$", status="VERIFIED"),
        HealthPoint("sensor_battery", "Air-Fi sensor battery (%)", r"^Sensor Battery Status$", status="VERIFIED"),
    )
    exclude = (
        {"pattern": r"Firmware (Major|Minor) Version$", "reason": "Trane module firmware version (Symbio 700)"},
    )
    compat = (
        CompatRule("tu_discovery", "Tracer TU BACnet Discovery needs firmware 8.6 or later on every device",
                   model_re=r"\bUC\s?(210|400|600)\b", field="firmware", max_version="8.6", level="info",
                   fix="Upgrade with Tracer TU (File Transfer Utility), or address the controller directly over USB.",
                   status="VERIFIED", source="Tracer TU User Guide BAS-SVU047C"),
        # Rule content VERIFIED (BAS-SLB131, BAS-PRD038Q). On the wire a legacy Tracer SC put its release in
        # Application_Software_Version ("v3.00.0558 (release)") and a kernel/hardware build in Firmware_Revision
        # ("2.6.30_HwVer12A-hydra", 2011 plugfest capture); Symbio BTL firmware strings have the same build form.
        # Reading Firmware_Revision would compare "2.6.30" or "4.4.44" against SC+ releases, so the rules read the
        # software version only. Internet-scan banners (Dec 2026) confirm the split on real SC+ units: Firmware_Revision
        # holds an OS build ("R24.V5", "R15.V2", "4.4.44_Zeus-DEV1.0.0") and Application_Software_Version the release
        # ("v6.40.2415 (release)"). The feature claims themselves stay LIKELY (release notes only).
        # Trane writes the minor as two digits: v5.10 is 5.1, not 5.10 (build numbers rise 5.10.1311 < 5.50.1525 <
        # 5.80.1821 < 6.00.2017). version_tuple compares parts as integers, so thresholds are written 5.80 / 6.00.
        CompatRule("sc_comm34_sw", "Tracer SC+ before 6.0 needs a communication bridge for Comm 3/4 legacy controllers "
                   "(6.0, June 2024, wires them directly)" + SC_VERSION_NOTE,
                   model_re=r"tracer\s*sc", field="software", max_version="6.00", level="info", status="LIKELY",
                   source="SC+ release highlights BAS-SLB131; Product Data BAS-PRD038Q"),
        CompatRule("sc_bacnet_sc_sw", "Tracer SC+ before 5.8 is a BACnet/SC Node only (Hub and CA from 5.8, May 2023)"
                   + SC_VERSION_NOTE,
                   model_re=r"tracer\s*sc", field="software", max_version="5.80", level="info", status="LIKELY",
                   source="SC+ release highlights BAS-SLB131"),
    )
    tools = {
        "Tracer TU": "service tool (licensed per PC, expires): USB, LAN to an SC (80/443), BACnet Discovery; files "
                     "UCxxxConfig, TGP2 .tgp2/.bc, backups and Facility Configuration Export .zip, reports .csv",
        "TGP2": "graphical programming, launched from Tracer TU",
        "BACnet Setup Tool 3.1.104": "free; UC210/400/600 and BCI-I/R/C (not UC800): data source (BAS Communicated vs "
                                     "Trane Equipment Control), name, time, baud, device ID, units; over USB. The "
                                     "UC600 guide covers it for baud, software device ID and units; full UC600 "
                                     "configuration needs Tracer TU 8.2+",
        "Symbio UI": "built-in web UI of Symbio 400-B/500 over USB (http://198.80.18.1); 'replaces the need to use the "
                     "BACnet Setup Tool': Tools > BAS Control Selection (BAS or Local per sensor/setpoint), protocol "
                     "under Installation > Identification and Communications > Protocol Configuration",
        "Tracer SC+ / Synchrony": "web UI; micro-SD holds 10 backups (licences excluded); Modbus server and API "
                                  "Builder (REST client) licences",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "Tracer SC+ IOM BAS-SVX077V-EN (2026); SC+ Product Data BAS-PRD038Q-EN",
        "Tracer UC600 Integration Guide BAS-SVP18E-EN; UC400 VAV IOP VAV-SVX07F-EN",
        "Symbio 400-B/500 guides BAS-SVP060A-EN (FC) and BAS-SVP061C-EN (WSHP)",
        "Symbio 700 guide BAS-SVP066B-EN; Symbio 800 BAS-PTS003B-EN / BAS-PTS003C-EN, BAS-SVP047B-EN, PICS BAS-PRG023C-EN",
        "Touch Screen Zone Sensor Integration Guide BAS-SVP080A-EN; SC+ release highlights BAS-SLB131-EN (06/2025)",
        "BTL listings 25120, 25122, 30575-1, 30737, 30829, 30974",
        "Tracer Ensemble help, legacy BCU Device page (customer-hosted copy); Schneider Electric community article 9390",
        "Trane KB: UC600 KCC integration issues; BACnet Setup Tool; what's overriding a point",
        "Tracer TU User Guide BAS-SVU047C-EN; BACnet Setup Tool README",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        key = ctx.product_line.key if ctx.product_line else ""
        bas = [p["name"] for p in ctx.points if p.get("commandable") and re.search(r"\bBAS\b", p["name"] or "")]
        mode = ""
        for p in ctx.find(r"^System Control Status$"):
            cur = ctx.current.get(p["id"]) or {}
            if cur.get("value") is not None:
                mode = f" System Control Status reads {cur.get('value_text') or cur.get('value')}."
        head = ("Trane: only points with 'BAS' in the name are meant for third-party writes; other commandable points "
                "belong to the unit's own logic or Tracer tools. ")
        if key == "symbio400_500":
            how = ("Symbio 400-B/500: a BAS point is used only when its source is set to BAS under Tools > BAS Control "
                   "Selection in the Symbio UI (USB, http://198.80.18.1; it replaces the BACnet Setup Tool), and BAS "
                   "sensor points start out of service and must be put in service.")
            fix, st = "Check BAS Control Selection in the Symbio UI and the point's Out_Of_Service flag.", "VERIFIED"
        elif key in ("uc210", "uc400", "uc600", "bci"):
            how = ("The unit must be in BAS Control (System Control Command, set with the BACnet Setup Tool; the default "
                   "Standalone ignores BAS setpoints and uses local values).")
            if key == "uc600":
                how += (" UC600: BAS sensor points are out of service by default; the UC600 guide covers the Setup Tool "
                        "for baud, device ID and units, and full configuration needs Tracer TU 8.2+.")
            fix, st = "Check 'System Control Status' and set BAS Control with the BACnet Setup Tool if needed.", "VERIFIED"
        else:
            how = ("How BAS control is enabled depends on the product: UC210/400/600 and BCI use System Control Command "
                   "(BACnet Setup Tool, default Standalone); Symbio 400-B/500 use BAS Control Selection in the Symbio "
                   "UI. No BAS-enable step was read for Symbio 210, 700 or 800: see the unit's integration guide or "
                   "points list.")
            fix, st = "Check 'System Control Status' if the unit has it, or the unit's integration guide.", "LIKELY"
        out.append(Finding("info", "trane_bas_writes", head + how + mode, bas, fix, status=st))

        def named(pattern: str) -> list[str]:
            return [p["name"] for p in ctx.find(pattern)]

        if key == "symbio400_500":
            out.append(Finding("info", "trane_bas_refresh", "Symbio 400-B/500: " + S400_WRITE_NOTE + ".",
                               named(S400_REFRESH_RE),
                               "Write the BAS sensor values from logic that refreshes them at least every 15 min, or "
                               "leave the source on Local.", status="VERIFIED"))
        elif key == "symbio700":
            out.append(Finding("info", "trane_bas_refresh", "Symbio 700: " + S700_WRITE_NOTE + ".",
                               named(S700_REFRESH_RE),
                               "Write these from a schedule or logic that refreshes them within 15 min, or leave "
                               "them alone.", status="VERIFIED"))
        elif key == "symbio800" and bas:
            out.append(Finding("info", "trane_bas_refresh", "Symbio 800: " + S800_WRITE_NOTE + ".", bas,
                               "Check the Heartbeat column of the unit's points list before relying on a one-time "
                               "write.", status="LIKELY"))
        elif key == "uc600" and bas:
            out.append(Finding("info", "trane_bas_refresh", "UC600: " + UC600_WRITE_NOTE + ".",
                               [n for n in bas if "Setpoint" not in n], status="VERIFIED"))
        elif bas and key not in ("sc", "bcu"):
            out.append(Finding("info", "trane_bas_refresh", "Some Trane units want BAS-written sensor and occupancy "
                               "values refreshed (15 min on Symbio 400-B/500 sensors and on Symbio 700 sensors and "
                               "Occupancy Input BAS). No interval is documented for this product line, or the line was "
                               "not recognised from the model name; check the unit's integration guide before relying "
                               "on a one-time write.", bas, status="UNVERIFIED"))
        if key == "uc600":
            out.append(Finding("warn", "uc600_trend_discovery", "UC600: " + UC600_TREND_NOTE + ". Scope: "
                               + UC600_TREND_SCOPE + ".",
                               fix="Do not discover or read its Trend Logs; delete unused data logs and TU trends; "
                                   "stop Who-Has toward it (BACnet Service Filtering on a Tracer SC+).",
                               status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        out: list[Finding] = []
        legacy, mac0, high_net = [], [], set()
        for d in devices:
            if re.search(SUPERVISOR_RE + "|" + BCU_RE, str(d.get("model") or ""), re.I):
                continue
            net, _, mac = str(d["address"]).partition(":")
            if not (net.isdigit() and mac.isdigit()):
                continue
            inst, n, m = int(d["device_instance"]), int(net), int(mac)
            if m == 0:
                mac0.append(d["address"])
            if n > 4190:
                high_net.add(n)
            if inst != n * 1000 + m and 100000 <= inst <= 999999 and inst % 1000 == m:
                legacy.append(f"{d['address']} (instance {inst})")
        if mac0:
            out.append(Finding("warn", "trane_mac0", "Trane controller(s) at MS/TP MAC 0. Trane field controllers use "
                               "001-127; on a UC600 link MAC 0 is reserved for the Tracer SC.", mac0,
                               "Set the rotary address (before power-up) to a unique 001-127.", status="VERIFIED"))
        if legacy:
            out.append(Finding("info", "trane_legacy_sc_ids", "Device IDs follow the legacy Tracer SC pattern (SC rotary "
                               "+ link + MAC, e.g. 211038). A Tracer SC+ assigns network number + 3-digit rotary "
                               "instead (11001), so replacing the SC or moving a unit re-IDs it: re-map points by "
                               "name.", legacy, status="VERIFIED"))
        if high_net:
            out.append(Finding("info", "trane_network_number", f"MS/TP network number(s) {sorted(high_net)} above 4190: "
                               "a Tracer SC+ cannot propose device IDs (network + rotary) there.",
                               fix="Keep Trane MS/TP network numbers at or below 4190.", status="VERIFIED"))
        return out


PROFILE = Trane()

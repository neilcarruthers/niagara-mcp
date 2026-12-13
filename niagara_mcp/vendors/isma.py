"""iSMA CONTROLLI: MAC36NL / MAC36PRO (Niagara), AAC20 (Sedona), FCU, MINI/MIX/MAX/COMPACT I/O
modules and nano EDGE ENGINE controllers. Formed in 2021 from Controlli and Global Control 5;
older firmware still reports "Global Control 5 Sp. z o.o." (the AAC20 BTL listing says "Global Control 5
S.A."). Owned by IMI plc since 30 Nov 2026. Research: 2026-12, see guides/isma.md.
"""

from __future__ import annotations

import re

from .base import CheckContext, CompatRule, Finding, HealthPoint, ProductLine, VendorProfile, version_tuple

# iSMA-B-FCU application V1.7 (also the RAC18-IP Universal FCU app) [VERIFIED names; the manual mixes spaces,
# underscores and typos, so keys are matched with spaces/underscores folded and the typos kept]
FCU_HINTS = {
    "Setpoint": "zone air temp sp", "Effective Setpoint": "zone air temp effective sp",
    "S1_Return_Temperature": "return air temp", "S2_Supply_Temperature": "discharge air temp",
    "S3_Space_Temperature": "zone air temp", "Heating_Valve": "hot water valve cmd",
    "Cooling_Valve": "chilled water valve cmd", "Coolling_Valve": "chilled water valve cmd",
    "Fan Value": "fan speed cmd", "Fan Status": "fan run status", "Occupancy Status": "occupied status",
    "Occupancy_Mode": "occupied cmd", "LCD Panel Temperature": "zone air temp",
    "LCD Panel Humidity": "zone air humidity", "LCD Panel CO2": "zone co2",
}
# AAC20 AHU Application V1.0 [VERIFIED]; points whose medium is ambiguous (preheat valve, return water) are left out
AAC20_AHU_HINTS = {
    "DischargeTemp": "discharge air temp", "ReturnTemp": "return air temp", "OutsideTemp": "outside air temp",
    "DischargePress": "discharge air pressure", "ReturnPress": "return air pressure",
    "DischargeHum": "discharge air humidity", "ReturnHum": "return air humidity", "OutsideHum": "outside air humidity",
    "DischargeFanControl": "discharge fan speed cmd", "ReturnFanControl": "return fan speed cmd",
    "CoolValve": "chilled water valve cmd", "TempSetpoint": "return air temp sp",
    "HumiditySetpoint": "return air humidity sp", "FansCommand": "fan run cmd", "FanFailureAlarm": "fan alarm",
    "Filters": "filter status",
}
# VAV14-IP built-in VAV application (software manual V1.4.0) [VERIFIED]
VAV14_HINTS = {
    "SpaceTemperature": "zone air temp", "SpaceCO2": "zone co2", "EffectiveTempSetpoint": "zone air temp effective sp",
    "ActualAirFlow": "discharge air flow", "EffectiveAirFlowSetpoint": "discharge air flow effective sp",
    "DischargeTemperature": "discharge air temp", "ActDischTempSetpoint": "discharge air temp sp",
    "OccCoolTempSetpoint": "zone air temp cool occupied sp", "OccHeatTempSetpoint": "zone air temp heat occupied sp",
    "StandbyCoolTempSetpoint": "zone air temp cool sp", "StandbyHeatTempSetpoint": "zone air temp heat sp",
    "UnoccCoolTempSetpoint": "zone air temp cool sp", "UnoccHeatTempSetpoint": "zone air temp heat sp",
    "SpaceCO2Setpoint": "zone co2 sp", "MaxOccCoolAirflowSetpoint": "discharge air flow cool max sp",
    "MinOccCoolAirflowSetpoint": "discharge air flow cool min sp",
    "MaxOccHeatAirflowSetpoint": "discharge air flow heat max sp",
    "MinOccHeatAirflowSetpoint": "discharge air flow heat min sp", "DamperPosition": "damper cmd",
    "FanSpeed": "fan speed cmd", "OccupancyStatus": "occupied status", "OccupancyMode": "occupied cmd",
}


MAC36NL_RE = r"MAC36\s*NL"
MAC36NL_EOL = ("MAC36NL is end of life: last-time buy 1 Aug to 31 Dec 2026 (while stock lasts). Niagara 4.15 is the last "
               "LTS and the last version for it, with updates and official Niagara 4 support to 31 Dec 2028. Niagara 5 "
               "will not run on a MAC36NL, only on MAC36PRO (expected 2027)")
MAC36NL_EOL_SOURCE = "Forest Rock KB: distributor republication of the iSMA notice; iSMA's own notice not seen"


class Isma(VendorProfile):
    id = "isma"
    name = "iSMA CONTROLLI (MAC36, AAC20, FCU, I/O modules)"
    vendor_ids = (826,)  # "iSMA CONTROLLI S.p.a." (formerly GC5's ID) [VERIFIED]
    vendor_name_re = r"\biSMA\b|global\s*control\s*5|\bGC5\b"
    product_lines = (
        ProductLine("mac36", "MAC36NL / MAC36PRO (Niagara 4 controller with 36 I/O)", r"\bMAC36", role="supervisor",
                    niagara=True,
                    notes="Platform on port 3011 (factory 192.168.1.123, tridium/niagara). Its Device object may report "
                          "Tridium's vendor ID rather than 826 (not documented; BTL-31115 does not state it). MAC36NL "
                          "is end of life: last-time buy to 31 Dec 2026, Niagara 4.15 is its last version. MAC36PRO "
                          "runs Niagara 4.10 to 4.15; Niagara 5 is expected on it in 2027.", status="VERIFIED"),
        ProductLine("aac20", "AAC20 (Sedona programmable controller)", r"\bAAC20",
                    notes="B-AAC. Only AV/BV/MSV objects (up to 200 each), named by the programmer; no COV: poll it. "
                          "DeviceCommunicationControl password defaults to AAC20BACnet. Firmware 3.4+ for the BACnet "
                          "device, 5.0+ (hardware 1.1) for MS/TP master. Names below are the standard AHU application.",
                    status="VERIFIED", name_hints=AAC20_AHU_HINTS,
                    quirks={"cov": False, "priorities": {8: "the AAC20's own Override action (BACnet slot In8)"},
                            "priorities_status": "LIKELY. AAC20 BACnet manual V1.7, AnalogValue: In8 'can be set by the "
                                                 "Override action or by the BACnet protocol', so it is one slot "
                                                 "shared by both. The manual does not print priority numbers; "
                                                 "In1..In16 = priorities 1..16 is the natural reading, not stated."}),
        ProductLine("fcu", "iSMA-B-FCU fan coil controller", r"iSMA-B-FCU|\bB-FCU-(LL|HL|HH)\b",
                    notes="Fixed point names, all AVs/BVs (Effective Setpoint AV100, S3_Space_Temperature AV115); the "
                          "manual mixes spaces and underscores in names.",
                    status="VERIFIED", name_hints=FCU_HINTS),
        ProductLine("vav14", "VAV14-IP nano EDGE ENGINE VAV controller (built-in VAV application)", r"\bVAV14",
                    notes="B-ASC with no COV, schedule or trend support: poll it. The built-in VAV app is erased by a "
                          "factory reset (restore from backup). Needs nEE OS 1.7.0 or later.",
                    status="VERIFIED", quirks={"cov": False}, name_hints=VAV14_HINTS),
        ProductLine("nee", "nano EDGE ENGINE (RAC18-IP, ZAC24-IP, UAC28-IP)", r"\b(RAC18|ZAC24|UAC28)\b",
                    notes="B-ASC with no COV, schedule or trend support: poll it. Programmed with iC Tool; exposed "
                          "points become AVs numbered from 0; the device instance defaults to a serial-based value. "
                          "The Universal FCU app uses the FCU names (some moved to MSV in app rev 1.5).",
                    status="VERIFIED", quirks={"cov": False}, name_hints=FCU_HINTS),
        ProductLine("io", "MINI / MIX / MAX / COMPACT I/O module", r"iSMA-B-(MINI|MIX|MAX|\d+[UIOTA])|\bBMIO-",
                    role="io",
                    notes="Instance 826000 + MAC; default 826001 (the manual's default table is for IP models, MAC 1). "
                          "Slave mode adds 128: whether that 128 is already part of the on-wire MAC is not confirmed "
                          "(see the instance_formula note). Web login platform/1000 on IP models. The WATCHDOG clears "
                          "every priority array when no valid BACnet message arrives within its time; priority arrays "
                          "exist on AO, BO, TO and TO PWM VALUE only.", status="VERIFIED"),
    )
    quirks = {"note": "Max APDU and segmentation are not published for any iSMA device: read them from the device."}
    compat = (
        CompatRule("mac36pro_4106", "MAC36PRO: a direct upgrade from Niagara 4.10.6 to 4.13.2 is not supported; go to "
                   "4.10.7 first or reflash the golden image", model_re=r"MAC36\s*PRO", min_version="4.10.6",
                   max_version="4.10.7", source="MAC36PRO release notes V1.4"),
        # no min_version: the end-of-life notice applies to every MAC36NL whatever Niagara build it runs.
        # compat_hits needs a version to be reported; checks() below covers a MAC36NL that reports none.
        CompatRule("mac36nl_last", MAC36NL_EOL, model_re=MAC36NL_RE, level="info", status="VERIFIED",
                   source=MAC36NL_EOL_SOURCE),
        CompatRule("vav14_os", "VAV14-IP needs nEE OS 1.7.0 or later", model_re=r"\bVAV14", field="firmware",
                   max_version="1.7.0", source="VAV14-IP manual V1.4.0"),
        CompatRule("aac20_bacnet", "AAC20 firmware before 3.4 has no BACnet local device; MS/TP master needs 5.0 "
                   "(hardware 1.1)", model_re=r"\bAAC20", field="firmware", max_version="3.4",
                   source="AAC20 BACnet manual"),
    )
    health = (
        HealthPoint("uptime", "I/O module uptime (s)", r"^UP_TIME$", warn_below=3600, status="VERIFIED"),
        HealthPoint("watchdog", "I/O module watchdog (s, 0 = off)", r"^WATCHDOG$", status="VERIFIED"),
    )
    exclude = (
        {"pattern": r"^(UP_TIME|WATCHDOG)$", "reason": "iSMA I/O module diagnostic"},
        {"pattern": r"^(App_version|App_status|Dip_Switch_Configuration)$", "reason": "iSMA FCU diagnostic"},
    )
    tools = {
        "iC Workbench / iC Niagara Expansion Pack": "MAC36NL/MAC36PRO (iSMA modules for Niagara)",
        "iC Tool": "nano EDGE ENGINE and Sedona (AAC20); successor of iSMA Tool",
        "iSMA Configurator": "I/O modules, FCU, AAC20: discovery, settings, firmware (project file format not documented)",
        "FCU Updater": "FCU and LP panels; project file config.iSMA, Backup_<timestamp> folders",
        "iC Connect / iC Device Manager / iC SmartView": "listed on the iSMA documentation portal; not researched",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "iSMA-B-MINI/MIX BACnet User Manual; Modbus User Manual DMP262en",
        "iSMA-B-FCU User Manual",
        "BTL-31115 MAC36NL; BTL-30607 AAC20; BTL-31312 nano EDGE ENGINE",
        "MAC36NL User Manual and release notes",
        "iC Tool release notes; FCU Updater manual",
        "AAC20 BACnet manual V1.7 (AnalogValue slots)",
        "https://docs.forestrock.co.uk/mac36nl-end-of-life-announcement (distributor)",
        "https://icdocs.ismacontrolli.com/",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        for p in ctx.find(r"^WATCHDOG$"):
            v = (ctx.current.get(p["id"]) or {}).get("value")
            if v:
                out.append(Finding("warn", "watchdog_armed",
                                   f"The I/O module watchdog is {v:g} s. If no valid BACnet message reaches the module "
                                   "within that time it sets every priority array to null and the outputs drop to "
                                   "their relinquish defaults, so a one-shot override from this tool may not hold. "
                                   "Writes certainly count as valid messages; whether reads (polling) do is not "
                                   "stated in the manual.", [p["name"]],
                                   "Keep valid BACnet traffic to the module flowing (writes certainly count), or set "
                                   "WATCHDOG to 0 if that is safe.", status="VERIFIED"))
        info = ctx.info or {}
        if (re.search(MAC36NL_RE, str(info.get("model") or ""), re.I)
                and version_tuple(info.get("software")) is None):
            out.append(Finding("info", "compat_mac36nl_last", f"{MAC36NL_EOL} [{MAC36NL_EOL_SOURCE}]",
                               status="VERIFIED"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        moved = []
        for d in devices:
            inst = int(d["device_instance"])
            net, _, mac = str(d["address"]).partition(":")
            if not (826000 <= inst <= 826255 and net.isdigit() and mac.isdigit()):
                continue
            base = inst - 826000
            if int(mac) not in (base, base - 128):
                moved.append(f"{d['address']} (instance {inst})")
        defaults = [d["address"] for d in devices if int(d["device_instance"]) == 826001]
        out = []
        if moved:
            # UNVERIFIED and not to be changed without a live slave-mode module. The manual prints the slave
            # formula as "Vendor ID * 1000 + MAC + 128". Reading A (what this code allows): the +128 is on top of
            # the on-wire MAC, so instance - 826000 - 128 = MAC. Reading B (round-4 research): the slave's on-wire
            # MAC is already 128 + the switch value, so instance - 826000 = MAC for masters and slaves alike. Under
            # B the base - 128 allowance wrongly passes a master whose instance is 128 above its MAC.
            out.append(Finding("info", "instance_formula", "iSMA device(s) whose instance follows 826000 + MAC for a "
                               "different MAC. Once an ID is written by hand the rotary switches no longer change it. "
                               "FCU slaves auto-bound to a master also take IDs 826001-826005, so check those first. "
                               "Not confirmed on a device: this check accepts an instance 128 above the MAC as a "
                               "slave-mode module. If a slave's on-wire MAC already includes the 128 (the other "
                               "reading of the manual), a master with instance = MAC + 128 is a moved device that "
                               "this check does not list.", moved, status="UNVERIFIED"))
        if len(defaults) > 1:
            out.append(Finding("warn", "default_instance", "More than one iSMA device answers as 826001, the I/O module "
                               "factory default. Unless they are FCU slaves on separate trunks (auto-binding numbers "
                               "slaves from 826001), these are duplicate instances.", defaults, status="LIKELY"))
        return out


PROFILE = Isma()

"""Honeywell in the Niagara world: classic Spyder, Stryker VAV, IRM-platform controllers
(Optimizer/Honeywell Unitary and VAV, Spyder Model 5/7, MERLIN NX, CPO-R, WEB-RL/RS) and
WEBs / Optimizer supervisors.

"IRM" is "integrated room management": a controller platform programmed with Honeywell's
honIrm modules inside Workbench (Honeywell's own name for the package is "IRM Niagara Tools").
It does not cover classic Spyder or Stryker, which use the Spyder Tool.
Research: 2026-12 (round 4 re-check of PICS and BTL listings), see guides/honeywell.md.
"""

from __future__ import annotations

import re

from .base import CheckContext, Finding, HealthPoint, ProductLine, VendorProfile

# IRM-platform controllers before Niagara assigns an instance [VERIFIED: Spyder Model 5 tool guide, Unitary and
# VAV install sheets]. That a device found at this instance IS an uncommissioned IRM controller is an inference
# [LIKELY]: other vendors' devices can sit at 4194302 too.
FACTORY_INSTANCE = 4194302

# Model strings are the orderable numbers on the BTL listings (25150, 24379, 31243, 30327 for Spyder; 30468,
# 31122, 31228, 30107-1 for IRM). No PICS prints Model_Name. The Spyder Tool's own configuration-object table
# (honeywellBacnetSpyder 4.11.0.9.4.50, BacnetSpyderConfigObjectSettings) gives Model_Name "Spyder" for the
# BACnet and Micro BACnet models, "SpyderRelays" for one BACnet model and "Stryker" for the Stryker wizard models,
# all with Vendor_Identifier 17 [LIKELY: read from the tool's code, not from a live device].
SPYDER_RE = (r"\bP[UV]B\d{4}|\b(?:CP-|CLLY)[UV]B\d{4}|\bCLB\d{4}S|\bSpyderRelays\b|"
             r"^(?!.*\b(?:spyder|model)\s*(?:model\s*)?[57]\b).*\bspyder\b")
IRM_RE = (r"\bUNI?-R[SL]\d|\bPC-RL\d|\bVAA-VA|\b(?:WEB|CPO)-VA\d|\bCLMEVA\d|\bCLMER[LS]|\bCPO-R[LS]|"
          r"\bWEB-R[LS]\d|\bAL-R[LS]\d|\bPCD7\.LR[LS]\d|\bTR-RS\d|\bspyder\s*(?:model\s*)?[57]\b|\bIRM\b")


class Honeywell(VendorProfile):
    id = "honeywell"
    name = "Honeywell (WEBs / Optimizer / Spyder / IRM)"
    # 17 = "Honeywell Inc." on the ASHRAE list [VERIFIED]; the IRM N4, CPO-R and CPO-VAV2A PICS print 17 as the
    # Vendor_Identifier [VERIFIED]; for classic Spyder the Spyder Tool's code sets 17 for every BACnet model [LIKELY],
    # still unread on a live device, so detection also uses names and models.
    vendor_ids = (17,)
    vendor_name_re = r"\bhoneywell\b|\bcentraline\b"
    product_lines = (
        ProductLine("spyder", "Spyder BACnet (PUB/PVB, Spyder Micro; ComfortPoint CP-UB/VB, CentraLine CLLY/CLB)",
                    SPYDER_RE,
                    notes="Programmed with the Spyder Tool (ControlProgram wiresheet, compile, quick/full download). "
                          "Every Spyder carries the same mandatory objects AV0-34 (HardwareID, BrandModel, Error0-15, "
                          "AlrmStatus, ConfigErrorID ...); no Honeywell library point list is published. Honeywell's "
                          "US site marks the classic Spyder BACnet VAV (PVB) as discontinued; it is still common in "
                          "the field. Spyder Model 5 and Model 7 are not this line (see the IRM line).",
                    status="VERIFIED",
                    quirks={"max_apdu": 206, "segmentation": "none",
                            "max_apdu_note": "206 and no segmentation are from PICS v17 (firmware 1.00, protocol "
                                             "revision 4); the 2018 BTL listings do not state either, so read "
                                             "Max_APDU_Length_Accepted from the device",
                            "cov": "older firmware (1.00-era, protocol revision 4: PICS v17, BTL-25150, BTL-24379): "
                                   "none. The 2018 listings for PVB0000AS/PVB4022AS (BTL-31243, BTL-30327, protocol "
                                   "revision 15) list DS-COV-B. The firmware where COV arrived is not sourced: "
                                   "confirm with a real subscription, and poll if in doubt",
                            "rpm_batch": 5,
                            "rpm_batch_note": "estimate (UNVERIFIED): replies must fit 206 bytes with no segmentation "
                                              "on firmware 1.00; no document gives a batch size",
                            "priority_arrays": "only AO/BO carry Priority_Array (read-only) and Relinquish_Default; "
                                               "AV/BV have neither, so a write to an AV/BV is a plain write with "
                                               "nothing to release (PICS v17)",
                            "object_names": "read-only over BACnet except on the Device object; rename in the Spyder Tool",
                            "firmware_field": "Firmware_Revision, e.g. '1.00 (build 9)' or '1.07 (build 01)'; "
                                              "Application_Software_Version is a build string",
                            "status": "VERIFIED for firmware 1.00 (Spyder and Spyder Micro PICS); COV on newer "
                                      "firmware LIKELY (BTL listings, not tested on a device)"}),
        ProductLine("stryker", "Stryker BACnet VAV (CVB4022AS / CVB4024NS)", r"\bCVB40\d{2}|\bstryker\b",
                    notes="Configurable VAV with a fixed AV-1xxx object map; VAV Configuration Wizard or TR75 wall module.",
                    status="VERIFIED"),
        ProductLine("pec", "Programmable Enhanced BACnet IP Controller (PEC)", r"\bPEC\s+BACnet\b",
                    notes="BACnet/IP programmable controller. Its PICS (Nov 2020) prints Model 'PEC BACnet', "
                          "Vendor_Identifier 17, Firmware_Revision '11.01 (build 01)', App SW '11.05 (build 10)', "
                          "protocol rev 15; internet-scan banners show the same Model_Name.",
                    status="VERIFIED"),
        ProductLine("ebi", "Enterprise Buildings Integrator (EBI) BACnet Direct interface", r"\bBACnet\s+Direct\b|\bEBI\b",
                    role="supervisor",
                    notes="Honeywell's EBI head-end (a workstation, B-AWS). EBI PICS R410 / R430 / R500 print Vendor ID "
                          "17; internet-scan banners show Model_Name 'BACnet Direct' under Honeywell. Treat it as a "
                          "client on the network, not a controller to write to.",
                    status="LIKELY"),
        ProductLine("irm", "IRM platform (Optimizer/Honeywell Unitary, Honeywell VAV, Spyder Model 5/7, MERLIN NX, "
                           "CPO-R, WEB-RL/RS, PCD7.LR, TR-RS)",
                    IRM_RE,
                    notes="Programmed in Workbench with the honIrm modules: Irm Bacnet Device Manager > IRM Program "
                          "(Control Manager, Periodic/Event Program, On Board IO); 'Teach to Controller' downloads, "
                          "'Learn from Controller' uploads. Factory device instance 4194302. Unitary template "
                          "IRMN_H_0003. Names follow Eff (effective) / Ext (network input) / Hw (hardware input) / "
                          "Cfg (configuration) prefixes. Object names can only be changed in the tool. "
                          "Spyder Model 5 is marked discontinued on Honeywell's US site; MERLIN NX and the CPO "
                          "large room controller are marked discontinued too. Spyder Model 7 is current and is put "
                          "on this line by inference (Honeywell's migration guide treats Models 5 and 7 as one "
                          "target and Model 7 is programmed in Workbench; no Model 7 PICS was read) [LIKELY]. "
                          "Models without the N suffix (CPO-RL1..8, CLMERL2, PCD7.LRx, TR-RSx; BTL-30107-1) are the "
                          "older RACL-based IRM, not IRM N4: the BACnet limits differ, see the notes.",
                    status="VERIFIED",
                    quirks={"segmentation": "IRM N4: yes, both directions, window 4 (PICS 2019). Older RACL "
                                            "CPO-R PICS: not supported. Unitary/VAV firmware 2.0.x: not on the "
                                            "BTL listings, read it from the device",
                            "cov": "DS-COV-A and DS-COV-B on IRM N4 (BTL-30468) and Unitary/VAV (BTL-31122, 31228); "
                                   "DS-COV-B only on the older RACL IRM (BTL-30107-1); no COVP/COVU",
                            "cov_limit": "150 COV subscriptions per Unitary/VAV controller (firmware 2.0.3.83)",
                            "write_property_multiple": "IRM N4 (BTL-30468) lists DS-WP-B but no DS-WPM-B: write one "
                                                       "property at a time. The 2023 Unitary and VAV listings do "
                                                       "list WritePropertyMultiple",
                            "priority_arrays": "IRM N4 PICS: AO/BO/MSO carry Priority_Array; AV/BV/MSV do not, so a "
                                               "write to an AV/BV/MSV is a plain write with nothing to release",
                            "object_names": "read-only over BACnet except the Device object (max 40 characters)",
                            "firmware_field": "Firmware_Revision (IRM N4 PICS 1.0.0.1; Unitary/VAV 2.0.3.83); "
                                              "Application_Software_Version is a name ('IRM Application')",
                            "status": "VERIFIED (IRM N4 PICS 2019 and BTL-30468; Unitary/VAV BTL listings and "
                                      "release bulletin); Spyder Model 7 LIKELY"},
                    abbrev={"hw": [], "ext": [], "cfg": [], "ctl": ["cmd"]},
                    name_hints={"EffRmTemp": "zone air temp effective", "EffRmHum": "zone air humidity",
                                "EffRmCO2": "zone co2", "ExtWmRmTemp": "zone air temp"}),
        ProductLine("ciper", "CIPer Model 30 / 50 (Niagara 4 edge and plant controllers)",
                    r"\bCIPer\b|\bWEB-?C30\d{2}|\bWEB-?EAGLE|\bEAGLE-?HAWK",
                    niagara=True,
                    notes="Niagara 4 controllers: CIPer 30 is WEB-C3036EPUBNH / WEB-C3036EPVBNH; CIPer 50 is "
                          "WEB-EAGLENx26ND / WEB-EAGLENx26D, the EAGLEHAWK NX hardware (B-BC, BACnet/IP and MS/TP per "
                          "its data sheet). BACnet behaviour follows the Niagara driver. Whether one reports Honeywell's "
                          "17 or Tridium's 36 is not printed anywhere: a CIPer answering 36 is caught as a Niagara "
                          "station instead. CIPer 30/50 were listed as not compatible with WEBs-N4 4.9.0.198.",
                    status="LIKELY"),
        ProductLine("supervisor", "WEBs / Optimizer supervisor or Advanced Controller (Niagara)",
                    r"\bWEB-?8000\b|\bWEB-?[0-9]{3,4}\b|\boptimizer\s+(?:supervisor|advanced)|\bN-ADV-|\bWEBs\b",
                    role="supervisor", niagara=True,
                    notes="A Niagara 4 station: BACnet behaviour follows the Niagara BACnet driver [LIKELY]. An Optimizer Advanced "
                          "reports vendor 17 / Honeywell after its HMI is commissioned (Honeywell's setBrandInformation), "
                          "Tridium's 36 before; Model_Name stays 'Niagara4 Station'. The "
                          "WEB-8000 PICS prints Firmware_Revision '3.8.112.1 or higher', which is not an N4 version: "
                          "do not read the station version from it. The Optimizer Advanced Controller (N-ADV) is "
                          "marked discontinued on Honeywell's site. A bare 'Optimizer' in a model name is not "
                          "enough to call a device a supervisor (the Unitary and VAV field controllers carry the "
                          "Optimizer name too).",
                    status="LIKELY"),
    )
    quirks = {
        "priorities": {8: "manual and balancing overrides from Honeywell tools (IRM); Spyder 'Set Outputs to Auto' "
                          "clears priority 8"},
        "priorities_status": "VERIFIED (IRM Application Guide; Spyder Tool guide). Spyder logic commands use a "
                             "programmer-chosen 'Logic Command Priority' 1-16, so read the priority array before "
                             "picking a slot",
    }
    health = (
        HealthPoint("stryker_alarm", "Stryker alarm status", r"^AV_AlarmStatus$", status="VERIFIED"),
        HealthPoint("spyder_alarm", "Spyder alarm status", r"^AlrmStatus$", status="VERIFIED"),
        HealthPoint("spyder_config_error", "Spyder configuration error ID", r"^ConfigErrorID$", warn_above=0,
                    status="UNVERIFIED"),  # the name is real; what a non-zero ID means is not published
    )
    abbrev = {"od": ["outside"], "odtemp": ["outside", "air", "temp"]}
    exclude = (
        {"pattern": r"^AV_(Error|AlarmInh)\d{1,2}$", "reason": "Stryker internal alarm/error flag"},
        {"pattern": r"^(HardwareID|BrandModel|VersionReflash|VersionMajor|VersionMinor|InUse|Error\d{1,2}|AlarmH|"
                    r"ConfigError(ID|Nature|Record)|WMCommError(DeviceAddr|FileID)|UniqueID\d|Debug\d{1,2}|"
                    r"DebugIndex\d{1,2})$",
         "reason": "Spyder mandatory diagnostic object"},
    )
    tools = {
        "Spyder Tool (HONEYWELLSPYDERTOOL palette)": "classic Spyder: ControlProgram wiresheet, Spyder Library "
                                                     "(.bog-based), Fetch Object Names; no documented CSV point export",
        "IRM tool (honIrm modules in Workbench)": "Honeywell calls the package 'IRM Niagara Tools' "
                                                  "(IRM_Tools_V_<Niagara version>...); IRM-platform controllers; "
                                                  "programs live in the station (.bog); firmware IRMN4-IMG_V*.bin",
        "Stryker VAV Configuration Wizard / TR75": "Stryker VAV",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "Honeywell IRM Application Guide EN2Z-1015GE51",
        "Spyder BACnet PICS v17; Spyder Micro BACnet PICS",
        "Spyder Tool for WEBs-N4 User Guide 31-00089-02",
        "Spyder Model 5 Engineering Tool User Guide 31-00282ES-01",
        "Stryker BACnet VAV System Engineering Guide 31-00105-01",
        "Honeywell Unitary Controller 31-00614-01; Honeywell VAV Controller 31-00725-01",
        "BTL listings 25150, 24379 (Spyder, Spyder Micro), 31243 and 30327 (Spyder 2018, DS-COV-B)",
        "BTL listings 30468 (IRM N4), 31122 (Unitary), 31228 (VAV), 30107-1 (ComfortPoint Open IRM); IRM N4 PICS",
        "Honeywell Unitary Controller SRB June 2024 (IRM Niagara Tools)",
    )

    def match(self, info: dict) -> tuple[float, str, ProductLine | None]:
        score, why, line = super().match(info)
        # An Optimizer Advanced rebrands its Local Device to Honeywell / 17 when its HMI is commissioned but keeps
        # Tridium's Model_Name; claim that name only when the vendor ID or name already says Honeywell, so a plain
        # Tridium station (36) is not taken for a Honeywell one.
        if line is None and score >= 0.85 and re.search(r"\bNiagara\s*4?\s*Station\b", str(info.get("model") or ""), re.I):
            line = next((pl for pl in self.product_lines if pl.key == "supervisor"), None)
            if line is not None:
                why += f", model {info.get('model')!r}"
        return score, why, line

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        if ctx.info.get("device_instance") == FACTORY_INSTANCE:
            out.append(Finding("warn", "factory_instance", f"Device instance is {FACTORY_INSTANCE}, the IRM factory "
                               "value: this controller has likely not been added to a station yet (the factory value "
                               "is documented; that this device is an uncommissioned IRM controller is an inference).",
                               fix="If it is an IRM controller, add it in the Irm Bacnet Device Manager so Niagara "
                                   "assigns its instance.",
                               status="LIKELY"))
        names = {p["name"] for p in ctx.points}
        if {"HardwareID", "BrandModel", "AlrmStatus", "ConfigErrorID"} <= names and not (
                ctx.product_line and ctx.product_line.key == "spyder"):
            out.append(Finding("info", "spyder_fingerprint", "This device carries the Spyder mandatory objects "
                               "(HardwareID, BrandModel, AlrmStatus, ConfigErrorID): it is a classic BACnet Spyder.",
                               status="VERIFIED"))
        if ctx.product_line and ctx.product_line.key == "spyder":
            rev = ctx.info.get("bacnet_protocol_revision")
            if isinstance(rev, int) and rev >= 15:
                cov = (f"COV: this controller reports protocol revision {rev}; the 2018 BTL listings (revision 15) "
                       "list DS-COV-B, so COV may work. Confirm with a real subscription before relying on it.")
            elif isinstance(rev, int) and rev <= 4:
                cov = (f"COV: none on this older firmware (protocol revision {rev}; PICS v17 and the 2009/2011 BTL "
                       "listings list no COV). Poll it.")
            else:
                cov = ("COV: none on older (1.00-era) firmware; the 2018 BTL listings list DS-COV-B. Confirm with a "
                       "real subscription, and poll if in doubt.")
            out.append(Finding("info", "spyder_limits", "Spyder: no segmentation and max APDU 206 on firmware 1.00 "
                               f"(PICS v17). {cov} Keep ReadPropertyMultiple small, and rename objects in the "
                               "Spyder Tool, not over BACnet. Only AO/BO have a priority array; AV/BV writes are "
                               "plain writes with nothing to release.",
                               status="VERIFIED" if isinstance(rev, int) and rev <= 4 else "LIKELY"))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        raw = [d for d in devices if int(d["device_instance"]) == FACTORY_INSTANCE]
        if not raw:
            return []
        return [Finding("warn", "uncommissioned_irm",
                        f"{len(raw)} device(s) answer as instance {FACTORY_INSTANCE}, the IRM factory instance: "
                        "likely uncommissioned IRM controllers (more than one at that instance is also a duplicate).",
                        [d["address"] for d in raw],
                        "Add each in the Irm Bacnet Device Manager so it gets a unique instance.", status="LIKELY")]


PROFILE = Honeywell()

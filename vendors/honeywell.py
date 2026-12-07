"""Honeywell in the Niagara world: classic Spyder, Stryker VAV, IRM-platform controllers
(Optimizer/Honeywell Unitary and VAV, Spyder Model 5, MERLIN NX, CPO-R, WEB-RL/RS) and
WEBs / Optimizer supervisors.

"IRM" is "integrated room management": a controller platform programmed with Honeywell's
honIrm modules inside Workbench (what techs call "the IRM tool"). It does not cover classic
Spyder or Stryker, which use the Spyder Tool. Research: 2026-12, see guides/honeywell.md.
"""

from __future__ import annotations

from .base import CheckContext, Finding, HealthPoint, ProductLine, VendorProfile

FACTORY_INSTANCE = 4194302  # IRM-platform controllers before Niagara assigns an instance [VERIFIED]


class Honeywell(VendorProfile):
    id = "honeywell"
    name = "Honeywell (WEBs / Optimizer / Spyder / IRM)"
    # 17 = "Honeywell Inc." on the ASHRAE list [VERIFIED]; the IRM N4, CPO-R and CPO-VAV2A PICS print 17 as the
    # Vendor_Identifier [VERIFIED]; for classic Spyder it is still assumed, so detection also uses names and models.
    vendor_ids = (17,)
    vendor_name_re = r"\bhoneywell\b|\bcentraline\b"
    product_lines = (
        ProductLine("spyder", "Spyder BACnet (PUB/PVB, Spyder Micro)", r"\bP[UV]B\d{4}|\bspyder\b(?!.*model\s*5)",
                    notes="Programmed with the Spyder Tool (ControlProgram wiresheet, compile, quick/full download). "
                          "Every Spyder carries the same mandatory objects AV0-34 (HardwareID, BrandModel, Error0-15, "
                          "AlrmStatus, ConfigErrorID ...); no Honeywell library point list is published.",
                    status="VERIFIED",
                    quirks={"max_apdu": 206, "segmentation": "none", "cov": False,
                            "rpm_batch": 5,
                            "rpm_batch_note": "estimate (UNVERIFIED): replies must fit 206 bytes with no segmentation",
                            "object_names": "read-only over BACnet except on the Device object; rename in the Spyder Tool",
                            "status": "VERIFIED (Spyder and Spyder Micro PICS)"}),
        ProductLine("stryker", "Stryker BACnet VAV (CVB4022AS / CVB4024NS)", r"\bCVB40\d{2}|\bstryker\b",
                    notes="Configurable VAV with a fixed AV-1xxx object map; VAV Configuration Wizard or TR75 wall module.",
                    status="VERIFIED"),
        ProductLine("irm", "IRM platform (Optimizer/Honeywell Unitary, Honeywell VAV, Spyder Model 5, MERLIN NX, "
                           "CPO-R, WEB-RL/RS)",
                    r"\bUN-R[SL]\d|\bVAA-VA|\bCLMER[LS]|\bCPO-R[LS]|\bWEB-R[LS]\d|\bAL-R[LS]\d|spyder\s*model\s*5|\bIRM\b",
                    notes="Programmed in Workbench with the honIrm modules: Irm Bacnet Device Manager > IRM Program "
                          "(Control Manager, Periodic/Event Program, On Board IO); 'Teach to Controller' downloads, "
                          "'Learn from Controller' uploads. Factory device instance 4194302. Unitary template "
                          "IRMN_H_0003. Names follow Eff (effective) / Ext (network input) / Hw (hardware input) / "
                          "Cfg (configuration) prefixes. Object names can only be changed in the tool.",
                    status="VERIFIED",
                    quirks={"segmentation": "yes (window 4)", "cov": "DS-COV only (no COVP/COVU)",
                            "cov_limit": "150 COV subscriptions per Unitary/VAV controller (firmware 2.0.3.83)",
                            "object_names": "read-only over BACnet except the Device object (max 40 characters)",
                            "status": "VERIFIED (IRM N4 PICS 2019; Unitary/VAV release bulletin)"},
                    abbrev={"hw": [], "ext": [], "cfg": [], "ctl": ["cmd"]},
                    name_hints={"EffRmTemp": "zone air temp effective", "EffRmHum": "zone air humidity",
                                "EffRmCO2": "zone co2", "ExtWmRmTemp": "zone air temp"}),
        ProductLine("supervisor", "WEBs / Optimizer supervisor or Advanced Controller (Niagara)",
                    r"\bWEB-?8000\b|\bWEB-?[0-9]{3,4}\b|\boptimizer\b|\bN-ADV-|\bWEBs\b", role="supervisor", niagara=True,
                    notes="A Niagara 4 station: BACnet behaviour follows the Niagara BACnet driver.", status="LIKELY"),
    )
    quirks = {
        "priorities": {8: "manual and balancing overrides from Honeywell tools (IRM); Spyder 'Set Outputs to Auto' "
                          "clears priority 8"},
        "priorities_status": "VERIFIED (IRM Application Guide; Spyder Tool guide)",
    }
    health = (
        HealthPoint("stryker_alarm", "Stryker alarm status", r"^AV_AlarmStatus$", status="VERIFIED"),
        HealthPoint("spyder_alarm", "Spyder alarm status", r"^AlrmStatus$", status="VERIFIED"),
        HealthPoint("spyder_config_error", "Spyder configuration error ID", r"^ConfigErrorID$", warn_above=0,
                    status="LIKELY"),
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
        "IRM tool (honIrm modules in Workbench)": "IRM-platform controllers; programs live in the station (.bog); "
                                                  "firmware IRMN4-IMG_V*.bin",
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
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        if ctx.info.get("device_instance") == FACTORY_INSTANCE:
            out.append(Finding("warn", "factory_instance", f"Device instance is {FACTORY_INSTANCE}, the IRM factory "
                               "value: this controller has not been added to a station yet.",
                               fix="Add it in the Irm Bacnet Device Manager so Niagara assigns its instance.",
                               status="VERIFIED"))
        names = {p["name"] for p in ctx.points}
        if {"HardwareID", "BrandModel", "AlrmStatus", "ConfigErrorID"} <= names and not (
                ctx.product_line and ctx.product_line.key == "spyder"):
            out.append(Finding("info", "spyder_fingerprint", "This device carries the Spyder mandatory objects "
                               "(HardwareID, BrandModel, AlrmStatus, ConfigErrorID): it is a classic BACnet Spyder.",
                               status="VERIFIED"))
        if ctx.product_line and ctx.product_line.key == "spyder":
            out.append(Finding("info", "spyder_limits", "Spyder: no segmentation, max APDU 206, no COV. Poll it, keep "
                               "ReadPropertyMultiple small, and rename objects in the Spyder Tool, not over BACnet."))
        return out

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        raw = [d for d in devices if int(d["device_instance"]) == FACTORY_INSTANCE]
        if not raw:
            return []
        return [Finding("warn", "uncommissioned_irm",
                        f"{len(raw)} device(s) answer as instance {FACTORY_INSTANCE}, the IRM factory instance "
                        "(more than one at that instance is also a duplicate).",
                        [d["address"] for d in raw],
                        "Add each in the Irm Bacnet Device Manager so it gets a unique instance.", status="VERIFIED")]


PROFILE = Honeywell()

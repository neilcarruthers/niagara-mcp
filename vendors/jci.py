"""Johnson Controls Facility Explorer: FX-PC field controllers (PCG/PCV/PCA/PCX) configured with
CCT, FX80/FX90 supervisors (Niagara-based), and the Metasys controllers that share CCT.
Research: 2026-12, see guides/jci.md.
"""

from __future__ import annotations

import re

from .base import Finding, ProductLine, VendorProfile


class JohnsonControls(VendorProfile):
    id = "jci"
    name = "Johnson Controls Facility Explorer (FX-PC, FX80/FX90, CCT)"
    # 5 = "Johnson Controls, Inc.", 107 = "JCI Systems Integration Services" [VERIFIED]. No FX entry exists;
    # what FX-PC devices report is not documented.
    vendor_ids = (5, 107)
    vendor_name_re = r"johnson\s*controls|facility\s*explorer"
    product_lines = (
        ProductLine("fx_pc", "FX-PC field controller (PCG general, PCV VAV, PCA advanced, PCX expansion)",
                    r"\b(FX|CH)-PC[GVAX]\d{4}",
                    notes="Configured in CCT (.caf application files). MS/TP by default, N2 switchable with CCT 13+. "
                          "PCA4911 and PCV1930 are BACnet/IP and BACnet/SC. A Release Mode 10.4 CAF cannot go into "
                          "an MS/TP FX-PCG/PCV/PCA; download Main and Boot code before the CAF.",
                    status="VERIFIED",
                    quirks={"max_apdu": "writable (any value above 50); a wrong value 'can cripple the bus' on MS/TP",
                            "segmentation": "window 1", "cov": "COV, COVP and COVU",
                            "status": "LIKELY (PICS checkboxes read through a text extractor)"}),
        ProductLine("fx_supervisor", "FX80 / FX90 supervisory controller or FX Server (Niagara)",
                    r"\bFX\s?-?(80|90)\b|\bFX-SC\d|\bFX\s*Server\b", role="supervisor", niagara=True,
                    notes="FX Workbench does not program FX-PC logic; CCT does. FX 14.15 is the FX80's last LTS release.",
                    status="VERIFIED"),
        ProductLine("metasys_field", "Metasys field controller sharing CCT (FEC/FAC/VMA, CG/CV series)",
                    r"\b(MS-|F4-)?(FEC|FAC|VMA|CGM|CGE|CVM|CVE)\d{3,5}", status="LIKELY",
                    notes="Configured with CCT like FX-PC."),
    )
    # CCT naming grammar: ZN-T, ZNT-SP, OA-H, ZN-Q, SF-C, HTG-O, SF-S (VERIFIED examples; the suffix rule is
    # inferred from them). Only tokens the built-in vocabulary does not already have.
    abbrev = {"h": ["humidity"], "q": ["co2"], "c": ["cmd"], "o": ["cmd"], "s": ["status"],
              "dap": ["discharge", "air", "pressure"], "effdat": ["effective", "discharge", "air", "temp"]}
    quirks = {
        "priorities": {7: "heavy equipment delay", 8: "operator override (CCT/Metasys)", 15: "scheduling",
                       16: "default"},
        "priorities_status": "VERIFIED (CCT Help 15.0, Command Priority Levels)",
        "cov_note": "CCT: on controllers with more than 100 AV objects points may not refresh; JCI's fix is "
                    "'Use COV Min Send Time' = False (VERIFIED, CCT troubleshooting). Keep COV traffic at or below "
                    "500 per minute per MS/TP network (VERIFIED, JCI MS/TP bulletin)",
    }
    tools = {
        "CCT (Controller Configuration Tool)": "FX-PC and Metasys field controllers; application files .caf "
                                               "(format not public), tool backups .bak; no documented CSV point export",
        "FX Workbench / FX Server": "Niagara-based supervisor engineering",
        "MAP Gateway": "commissioning and monitoring for PCA/PCG/PCV (PCA4911/PCV1930 from release 4.2)",
        "FX Builder / FX Tools Express": "legacy FX controllers over N2",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "FX-PC Series Product Bulletin LIT-12011657",
        "FX-PCA4911 / FX-PCV1930 PICS LIT-12013127",
        "CCT Help 15.0 (Command Priority Levels, Device Information Screen, Backup Files)",
        "PCA3613 Installation Guide (setting the device address)",
        "BTL Listing 31547 FX90",
    )

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        out: list[Finding] = []
        reserved, high = [], []
        sup = self.product_lines[1].model_re
        for d in devices:
            if re.search(sup, str(d.get("model") or ""), re.I):
                continue  # the supervisor itself owns MAC 0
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
                               "(0 for the supervisor, 1-3 for peripherals); field controllers use 4-127.", reserved,
                               status="VERIFIED"))
        if high:
            out.append(Finding("warn", "dip_128", "JCI controller(s) at a MAC above 127. FX-PC controllers ship with "
                               "DIP switch 128 ON (wireless mode), and one left ON can take a wired bus down.", high,
                               "Set switch 128 OFF and the address to 4-127, then power-cycle.", status="LIKELY"))
        return out


PROFILE = JohnsonControls()

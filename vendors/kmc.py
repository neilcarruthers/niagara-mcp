"""KMC Controls: Conquest (BAC-5900/9000/9300), FlexStat, SimplyVAV, legacy BAC series, the
BAC-5051E router, KMC Connect / BACstage tools, Converge (Niagara) and Commander (IoT cloud).
Research: 2026-12, see guides/kmc.md.
"""

from __future__ import annotations

from collections import Counter

from .base import Finding, ProductLine, VendorProfile

ROUTER_DEFAULT_INSTANCE = 5051  # BAC-5051E factory device instance [VERIFIED]


class Kmc(VendorProfile):
    id = "kmc"
    name = "KMC Controls (Conquest, FlexStat, SimplyVAV)"
    vendor_ids = (28,)  # "KMC Controls, Inc." [VERIFIED]
    vendor_name_re = r"\bKMC\b"
    product_lines = (
        ProductLine("conquest", "Conquest (BAC-5900 general, BAC-9000 VAV, BAC-9300 unitary)", r"\bBAC-(59|90|93)\d{2}",
                    notes="B-AAC; segmentation (window 7) and COV per PICS. Up to 10 Control Basic programs. "
                          "'E' models have a web page at 192.168.1.251 (admin/admin) out of the box.",
                    status="VERIFIED", quirks={"segmentation": "yes (window 7)", "cov": True}),
        ProductLine("flexstat", "FlexStat thermostat controller (BAC-12xxxx/13xxxx/14xxxx)", r"\bBAC-1[234]\d{4}",
                    role="thermostat", status="VERIFIED", quirks={"segmentation": "yes (window 10)", "cov": True}),
        ProductLine("simplyvav", "SimplyVAV (BAC-8001/8005/8205/8007)", r"\bBAC-8\d{3}\b",
                    notes="Fixed object names in upper case with spaces (AV1 SPACE TEMP, AV24 PRI ACTUAL FLOW).",
                    status="VERIFIED"),
        ProductLine("router", "BAC-5051E / 5051AE BACnet router", r"\bBAC-5051", role="gateway",
                    notes="Web UI 192.168.1.252 (admin/admin). MS/TP device status, token and error counters and a "
                          ".pcap capture are web pages, not BACnet objects.", status="VERIFIED"),
        ProductLine("legacy", "Legacy BACnet (BAC-58xx/70xx/73xx/74xx, BAC-A1616)", r"\bBAC-(58|70|73|74)\d{2}|BAC-A1616",
                    notes="38.4k with auto-baud by default; automatic MAC addressing with MAC 3 as the anchor.",
                    status="VERIFIED"),
    )
    quirks = {
        "priorities": {8: "KMC Commander manual writes and override schedules", 15: "KMC Commander holiday schedules",
                       16: "KMC Commander schedules"},
        "priorities_status": "VERIFIED (KMC Commander defaults; Control Basic write priority not documented)",
    }
    tools = {
        "KMC Connect": "backups .bnd / .bbk (Device Backup Manager), .kmd, Table View .tbvx; CSV exports of tables "
                       "and trends (column layout not documented)",
        "KMC Connect Lite (NFC)": "configure Conquest in the box: name, instance, MAC, baud, Max Master, IP",
        "BACstage (legacy)": ".BAC device backup, .NGB backup, .BAS Control Basic source",
        "Converge (Niagara 4 modules)": "Control Basic editor, Conquest application library, audit, GFX graphics",
        "KMC Commander": "IoT gateway + cloud; REST API documented in Swagger behind a login (endpoints not verified)",
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "Conquest PICS Rev B (2017); BTL-30013",
        "FlexStat PICS (2012)",
        "SimplyVAV Application Guide",
        "BAC-5051E Router Application Guide",
        "KMC Commander User Guide",
        "KMC Connect release notes; BACstage User Guide",
    )

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        out: list[Finding] = []
        routers = [d["address"] for d in devices if int(d["device_instance"]) == ROUTER_DEFAULT_INSTANCE]
        if len(routers) > 1:
            out.append(Finding("fault", "router_default_instance", f"{len(routers)} devices answer as instance "
                               f"{ROUTER_DEFAULT_INSTANCE}, the BAC-5051E factory instance: duplicate instances break "
                               "routing and discovery.", routers, "Give each router its own instance in its web page.",
                               status="VERIFIED"))
        elif routers:
            out.append(Finding("info", "router_default_instance", f"A device still uses instance {ROUTER_DEFAULT_INSTANCE}, "
                               "the BAC-5051E factory value; fine alone, but change it before adding a second router.",
                               routers))
        macs: Counter = Counter()
        for d in devices:
            net, _, mac = str(d["address"]).partition(":")
            if "5051" in str(d.get("model") or "") or "A1616" in str(d.get("model") or ""):
                continue  # routers and the BAC-A1616 belong at 0-2
            if net.isdigit() and mac.isdigit() and int(mac) <= 2:
                macs[d["address"]] += 1
        if macs:
            out.append(Finding("warn", "reserved_mac", "KMC controller(s) at MS/TP MAC 0-2, which KMC reserves for "
                               "routers and the BAC-A1616 (auto-addressing starts its anchor at 3).", list(macs),
                               status="VERIFIED"))
        return out


PROFILE = Kmc()

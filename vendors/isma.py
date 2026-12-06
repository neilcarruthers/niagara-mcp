"""iSMA CONTROLLI: MAC36NL / MAC36PRO (Niagara), AAC20 (Sedona), FCU, MINI/MIX/MAX/COMPACT I/O
modules and nano EDGE ENGINE controllers. Formed in 2021 from Controlli and Global Control 5;
older firmware still reports "Global Control 5 Sp. z o.o.". Research: 2026-12, see guides/isma.md.
"""

from __future__ import annotations

from .base import CheckContext, Finding, HealthPoint, ProductLine, VendorProfile


class Isma(VendorProfile):
    id = "isma"
    name = "iSMA CONTROLLI (MAC36, AAC20, FCU, I/O modules)"
    vendor_ids = (826,)  # "iSMA CONTROLLI S.p.a." (formerly GC5's ID) [VERIFIED]
    vendor_name_re = r"\biSMA\b|global\s*control\s*5|\bGC5\b"
    product_lines = (
        ProductLine("mac36", "MAC36NL / MAC36PRO (Niagara 4 controller with 36 I/O)", r"\bMAC36", role="supervisor",
                    niagara=True,
                    notes="Platform on port 3011 (factory 192.168.1.123, tridium/niagara). Its Device object may report "
                          "Tridium's vendor ID rather than 826 (not documented).", status="VERIFIED"),
        ProductLine("aac20", "AAC20 (Sedona programmable controller)", r"\bAAC20",
                    notes="B-AAC. BTL listing shows value objects only (no AI/AO/BI/BO) and no COV: poll it.",
                    status="VERIFIED", quirks={"cov": False}),
        ProductLine("fcu", "iSMA-B-FCU fan coil controller", r"iSMA-B-FCU|\bB-FCU-(LL|HL|HH)\b",
                    notes="Fixed point names, all AVs/BVs (Effective Setpoint AV100, S3_Space_Temperature AV115).",
                    status="VERIFIED"),
        ProductLine("nee", "nano EDGE ENGINE (RAC18-IP, VAV14-IP, ZAC24-IP, UAC28-IP)", r"\b(RAC18|VAV14|ZAC24|UAC28)\b",
                    notes="B-ASC with no COV, schedule or trend support: poll it. Programmed with iC Tool.",
                    status="VERIFIED", quirks={"cov": False}),
        ProductLine("io", "MINI / MIX / MAX / COMPACT I/O module", r"iSMA-B-(MINI|MIX|MAX|\d+[UIOTA])|\bBMIO-",
                    role="io",
                    notes="Instance 826000 + MAC (+128 in slave mode); default 826001. Web login platform/1000 on IP "
                          "models. The WATCHDOG clears every priority array when it fires.", status="VERIFIED"),
    )
    quirks = {"note": "Max APDU and segmentation are not published for any iSMA device: read them from the device."}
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
    }
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "iSMA-B-MINI/MIX BACnet User Manual; Modbus User Manual DMP262en",
        "iSMA-B-FCU User Manual",
        "BTL-31115 MAC36NL; BTL-30607 AAC20; BTL-31312 nano EDGE ENGINE",
        "MAC36NL User Manual and release notes",
        "iC Tool release notes; FCU Updater manual",
    )

    def checks(self, ctx: CheckContext) -> list[Finding]:
        out: list[Finding] = []
        for p in ctx.find(r"^WATCHDOG$"):
            v = (ctx.current.get(p["id"]) or {}).get("value")
            if v:
                out.append(Finding("warn", "watchdog_armed",
                                   f"The I/O module watchdog is {v:g} s. If nothing writes within that time it clears "
                                   "every priority array and the outputs drop to their relinquish defaults, so a "
                                   "one-shot override from this tool will not hold.", [p["name"]],
                                   "Have the supervisor refresh its writes, or set WATCHDOG to 0 if that is safe.",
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
            out.append(Finding("info", "instance_formula", "iSMA device(s) whose instance follows 826000 + MAC for a "
                               "different MAC. Once an ID is written by hand the rotary switches no longer change it. "
                               "FCU slaves auto-bound to a master also take IDs 826001-826005, so check those first.",
                               moved, status="UNVERIFIED"))
        if len(defaults) > 1:
            out.append(Finding("warn", "default_instance", "More than one iSMA device answers as 826001, the I/O module "
                               "factory default. Unless they are FCU slaves on separate trunks (auto-binding numbers "
                               "slaves from 826001), these are duplicate instances.", defaults, status="LIKELY"))
        return out


PROFILE = Isma()

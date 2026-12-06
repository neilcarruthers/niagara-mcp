"""Distech Controls: ECLYPSE (APEX, ECY), legacy ECB MS/TP controllers, EC-gfxProgram, EC-Net
(Niagara) and the ECLYPSE REST API. Research: 2026-12, see guides/distech.md.

The REST paths below are from Distech's wiki page titles and its CloudRelay example
(base /api/rest/v1, HTTP Basic). The JSON they return has not been seen on a real
controller yet, so the actions pass it through as-is and are marked LIKELY.
"""

from __future__ import annotations

import re
from typing import Any

from .base import ApiAction, ApiError, Finding, HttpApi, ProductLine, VendorProfile

BASE = "/api/rest/v1"


def _token(value: Any, what: str, pattern: str) -> str:
    s = str(value if value is not None else "").strip()
    if not re.fullmatch(pattern, s):
        raise ApiError("params", f"{what}: {s!r} is not valid")
    return s


def _get(path: str):
    def run(api: HttpApi, params: dict) -> Any:
        return api.get(BASE + path)
    return run


def _object_props(api: HttpApi, params: dict) -> Any:
    t = _token(params.get("object_type"), "object_type", r"[A-Za-z][A-Za-z-]{1,40}")
    i = _token(params.get("instance"), "instance", r"\d{1,7}")
    return api.get(f"{BASE}/protocols/bacnet/local/objects/{t}/{i}/properties")


def _objects_of_type(api: HttpApi, params: dict) -> Any:
    t = _token(params.get("object_type"), "object_type", r"[A-Za-z][A-Za-z-]{1,40}")
    return api.get(f"{BASE}/protocols/bacnet/local/objects/{t}/")


def _remote_device(api: HttpApi, params: dict) -> Any:
    d = _token(params.get("device_id"), "device_id", r"[A-Za-z0-9:_-]{1,40}")
    return api.get(f"{BASE}/protocols/bacnet/remote/devices/{d}/objects")


class Distech(VendorProfile):
    id = "distech"
    name = "Distech Controls (ECLYPSE, ECB, EC-Net)"
    # 364 = "Distech Controls Inc.", 332 = "Distech Controls SAS" [VERIFIED]; ECB/ECLYPSE default instance is
    # 364 * 1000 + MAC, so North American controllers report 364 [VERIFIED].
    vendor_ids = (364, 332)
    vendor_name_re = r"\bdistech\b"
    product_lines = (
        ProductLine("eclypse", "ECLYPSE controller (APEX, ECY-S1000, ECY-303/400/600, connected VAV/STAT)",
                    r"\bECY|\bECLYPSE\b|\bAPEX\b",
                    notes="B-BC; BACnet/IP router to MS/TP (ECY-S1000 adds BACnet/SC and MQTT). Web UI and REST API "
                          "over HTTPS; first login admin/admin forces a new password. A 20 s reset clears the licence.",
                    status="VERIFIED", quirks={"segmentation": "yes (window 255)",
                                               "proprietary_properties": {1000: "COV_Min_Send_Time",
                                                                          1001: "Time_To_Next_State", 1002: "Next_State",
                                                                          1003: "Saturation_Time", 1004: "COV_Period",
                                                                          1005: "Ramp_Time", 1011: "LoopDeadband"}}),
        ProductLine("ecb", "ECB MS/TP controller (ECB-VAV, -VAVS, -VVTS, -103/203/253)", r"\bECB\b|\bECB-",
                    notes="B-ASC. MAC by DIP switch (switch 8 must stay OFF). Default baud AUTO: a trunk where every "
                          "device is on AUTO stays silent.", status="VERIFIED"),
    )
    quirks = {}
    tools = {
        "EC-gfxProgram": "graphical programming for ECB/ECY/ECL; for ECY the project is stored in the station and the "
                         "controller (file extension not documented)",
        "EC-Net Support Pack": "Niagara modules; 'Bcp' devices talk REST; no licence needed on distech/distechEU brands",
        "ECLYPSE web interface": "backup/restore, licences, firmware, audit log export, IoT configuration",
    }
    api_actions = (
        ApiAction("info", "Controller information (GET /info)", _get("/info")),
        ApiAction("device", "Device information (GET /info/device)", _get("/info/device")),
        ApiAction("bacnet", "BACnet settings (GET /info/bacnet)", _get("/info/bacnet")),
        ApiAction("objects", "All local BACnet objects (GET /protocols/bacnet/local/objects)",
                  _get("/protocols/bacnet/local/objects")),
        ApiAction("objects_of_type", "Local objects of one type", _objects_of_type, ("object_type",)),
        ApiAction("object_properties", "All properties of one local object", _object_props, ("object_type", "instance")),
        ApiAction("remote_devices", "BACnet devices the controller knows downstream (GET /protocols/bacnet/remote/devices)",
                  _get("/protocols/bacnet/remote/devices")),
        ApiAction("remote_objects", "Objects of one downstream device", _remote_device, ("device_id",)),
        ApiAction("ip_ports", "BACnet/IP port settings", _get("/protocols/bacnet/communication/network/ip-ports")),
        ApiAction("mstp_ports", "MS/TP port settings", _get("/protocols/bacnet/communication/network/mstp-ports")),
    )
    sources = (
        "https://bacnet.org/assigned-vendor-ids/",
        "ECLYPSE A1000 PICS (2017); nLight ECLYPSE PICS",
        "ECB BTL-30229; ECB installation guides",
        "ECLYPSE User Guide; ECY-400 Hardware Installation Guide",
        "https://wiki.distech-controls.com/RestAPI",
        "https://github.com/DistechControls (CloudRelay README)",
        "EC-Net Support Pack user guide",
    )

    def network_notes(self, devices: list[dict]) -> list[Finding]:
        moved = []
        for d in devices:
            inst = int(d["device_instance"])
            net, _, mac = str(d["address"]).partition(":")
            if 364000 <= inst <= 364127 and net.isdigit() and mac.isdigit() and inst - 364000 != int(mac):
                moved.append(f"{d['address']} (instance {inst})")
        if not moved:
            return []
        return [Finding("info", "instance_formula", "Distech controller(s) whose instance follows the factory formula "
                        "364000 + MAC but for a different MAC: the MAC was changed after commissioning, or two "
                        "controllers were swapped.", moved, status="LIKELY")]


PROFILE = Distech()

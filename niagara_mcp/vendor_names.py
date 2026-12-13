"""Organisation names for BACnet vendor IDs, as ASHRAE's assigned-vendor-ID list gives them.

Used only when a device's own Vendor_Name was not read (an I-Am carries the numeric ID alone), so a
listing says "Trend (Novar Corp./Trend Control Systems Ltd.)" rather than "vendor id 91". The list
covers the vendors niagara-mcp has bolt-ons for and the other makers common on Niagara jobs; the
full register is at https://bacnet.org/assigned-vendor-ids/ (names copied from it, Dec 2026).

A name here says who holds the ID, not what a product reports: Niagara stations from OEMs (JCI FX,
Honeywell WEBs) can still report Tridium's 36, and a rebranded station can report its OEM's ID.
"""

from __future__ import annotations

ASHRAE_VENDOR_NAMES: dict[int, str] = {
    2: "The Trane Company",
    5: "Johnson Controls, Inc.",
    6: "ABB (Formerly American Auto-Matrix)",
    7: "Siemens Schweiz AG",
    8: "Delta Controls",
    9: "Siemens Schweiz AG",
    10: "Schneider Electric",
    11: "TAC",
    16: "United Technologies Carrier",
    17: "Honeywell Inc.",
    18: "Alerton / Honeywell",
    19: "TAC AB",
    22: "Siemens Schweiz AG",
    24: "Automated Logic Corporation",
    28: "KMC Controls, Inc.",
    35: "Reliable Controls Corporation",
    36: "Tridium Inc.",
    89: "Saia-Burgess Controls, Ltd.",
    91: "Novar Corp./Trend Control Systems Ltd.",
    107: "JCI Systems Integration Services",
    127: "ABB, Inc.",
    140: "Viconics Electronics, Inc.",
    171: "ABB (Formerly Cylon Controls, Ltd)",
    188: "Lynxspring, Inc.",
    226: "Phoenix Contact GmbH & Co. KG",
    313: "Siemens Industry, Inc.",
    332: "Distech Controls SAS",
    333: "Novar/Honeywell",
    335: "Schneider Electric",
    364: "Distech Controls Inc.",
    402: "Delta Controls Integration Products",
    826: "iSMA CONTROLLI S.p.a.",
}


def vendor_label(vendor_id: int | None, vendor_name: str | None = None) -> str:
    """The device's own Vendor_Name if it gave one, else the registered name for its ID, else 'vendor id N'."""
    if vendor_name:
        return vendor_name
    if vendor_id is None:
        return "unknown vendor"
    try:
        vid = int(vendor_id)
    except (TypeError, ValueError):
        return f"vendor id {vendor_id}"
    name = ASHRAE_VENDOR_NAMES.get(vid)
    return f"{name} (vendor id {vid})" if name else f"vendor id {vid}"

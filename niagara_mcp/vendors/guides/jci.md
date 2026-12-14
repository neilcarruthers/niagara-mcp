Johnson Controls Facility Explorer (FX). Field controllers: FX-PC family - PCG (general purpose), PCV (VAV), PCA (advanced application), PCX (expansion I/O) - configured with CCT, not with Workbench [VERIFIED 3][18]. Older Facility Explorer field controllers used FX Builder / FX CommPro N2 [VERIFIED 25].
Niagara-based supervisors: FX80 and FX90 (FX Supervisory software), with FX Server and FX Workbench as the Niagara head-end and engineering tool [VERIFIED 12][14][23][24].
Naming: the CH- prefix is the Asia-region part number and is FX-compatible [VERIFIED 2]. "Facility Explorer" has no BACnet vendor ID of its own; it sits under Johnson Controls [VERIFIED 1].
Metasys overlap: CCT is the same tool used for Metasys FEC/FAC/VMA/CG/CV; FX-PC and Metasys FEC/FAC are the same BTL product for the pairs listed together: MS-FEC2511 with FX-PCG2511 [VERIFIED 111], MS-FAC2611/2612 with FX-PCA2611/2612 [VERIFIED 112]. VMA to PCV18 is a replacement, not shown as the same hardware.
Metasys: network engines NAE/NCE/NIE (legacy) and SNE/SNC (current) are JCI's own supervisors, engineered in SCT - NOT Niagara. Field controllers CGM/CGE, CVM/CVE, CCE, FEC/FAC, VMA, IOM/XPM (CCT) and TEC3000 thermostats sit under them. ADS/ADX/OAS Metasys Servers host the REST API [VERIFIED 54][59][88]. The FX-branded F4-SNC is a Metasys engine, not an FX80/FX90 [VERIFIED 73].
Biggest Metasys gotcha for niagara-mcp: a BACnet client normally sees only the engine, with mapped copies of field points (new instance numbers), and Metasys operator commands release priorities 9-15 (see Priorities).

## Identify it on the network

### Vendor IDs (ASHRAE list) [VERIFIED 1]
| ID | Name on bacnet.org | Notes |
|---|---|---|
| 5 | Johnson Controls, Inc. | Expected for FX-PC and Metasys field controllers |
| 23 | York Controls Group | Legacy JCI/York |
| 36 | Tridium Inc. | FX80/FX90 stations may report 36 or JCI's ID |
| 107 | JCI Systems Integration Services | JCI |
| 1141 | Hitachi-Johnson Controls Air Conditioning, Inc. | VRF, out of scope |
- No entry contains "Facility Explorer" [VERIFIED 1].
- Metasys engines: the engine help states "The Johnson Controls Vendor ID is 5" [VERIFIED 53]. Seen on the wire: an NAE45 answered Vendor_Identifier `5`, Vendor_Name `JCI`, Model_Name `MS-NAE4510-2`, Firmware_Revision `5.1.0.4400` (the Metasys release, build included) and an empty Application_Software_Version [VERIFIED 135]. So on an engine the version is in Firmware_Revision. Still not confirmed for FX-PC field controllers.
- Internet-scan banners show a Metasys engine reporting Model_Name `MS-NAE5510-3` [VERIFIED 137, internet-scan banners], the same `MS-NAE....` form as the NAE45 above. The facet had no FX-PC string.
- The CCT "Controller Tool Help" (15.0), Device Information screen, lists the attributes of the controller itself (Vendor ID, Vendor Name, Model Name, Firmware Version, Appl SW Version, Max APDU Length, Max Master) and says "The Johnson Controls Vendor ID is 5" [VERIFIED 138, documented, not seen on the wire]. That is JCI's statement for its field controllers, so an FX-PC reporting 5 is now documented, but the Vendor_Identifier of an FX-PC has still not been read off a device.
- The FX-PCA2513/3613 PICS Annex A prints Vendor Name `Johnson Controls®` (with the registered mark, as PICS text; the wire string may differ), Application Software Version `10.5` and Firmware Revision `9.0`, and protocol revision "Version 1, Revison 18" (sic) [VERIFIED as listed 136]. So an FX-PC PICS has **both** version fields populated (release mode in Application_Software_Version, firmware in Firmware_Revision), unlike a Metasys engine (version in Firmware_Revision, Application_Software_Version empty). That is PICS text, not a live read. Vendor-name matching has to cope with three spellings: `JCI` (NAE on the wire), `Johnson Controls®` (PICS) and `Johnson Controls, Inc.` (ASHRAE list): the bolt-on matches `johnson controls`, `facility explorer` and `JCI`, case-insensitively, and uses the numeric ID first.
- No PICS or BTL listing read prints the actual Vendor_Identifier (round 4 checked the PCA4911 PICS Annex A, PCA2513 product description, engine and OAS PICS, BTL 24358/24011/30425/31519/31548/31541); "FX-PC reports 5" is documented by CCT help [138] but not read from a device [UNVERIFIED on the wire], and made more likely by the shared FEC/FX-PC listings [111][112]. Match on vendor ID plus Vendor_Name/Model_Name strings, log the value, do not hard-fail. Whether FX80/FX90 report 36 or 5 is not documented; check at runtime [UNVERIFIED].

- **Solution Navigator PICS (read Dec 2026, Neil's JCI dealer login; the files are served from files.hvacnavigator.com):**
  - **FX Field Controller Packages 6.0.0.289** (CCT device packages, Cochrane Tech Services, Jul 2026 build): each FX-PC's hardware definition and firmware use the order code with its `-0` suffix as the model name (`FX-PCA2611-0`, display name `FX-PCA2611`), and that string appears in plain text in the controller's main firmware image (`FX-PCA2611-0.main.76.6.2.2.6.bin`), so Model_Name is most likely `FX-PCA2611-0` style [LIKELY 142]. The rest of the firmware is compressed, so the Vendor_Identifier is not readable there; it stays 5 by JCI's documents. The bolt-on's FX-PC pattern matches the `-0` form.
  - FX-PC Series PICS, LIT-12011658 (issued 2015-11-15; tables dated 2014-12-05) for FX-PCG / PCV / PCX (FX-PCGx6xx, FX-PCVx6xx to x8xx, FX-PCXx7xx): Vendor Name `Johnson Controls, Inc.`, which is exactly the ASHRAE-registered name for vendor ID 5, so 5 for FX-PCG / PCV is now strongly indicated by a second JCI document (still no numeric ID printed, still not read off a device) [VERIFIED as listed 139]. Firmware Revision `6.2`, Application Software Version "Not Applicable", protocol Version 1 Revision 9, B-ASC, segmentation window 1 both ways, Max_APDU_Length_Accepted writable "Any value >50". This fills the FX-PCG / PCV16xx/18xx PICS gap in the table below: window 1 is now documented for them.
  - FX Supervisory Controller PICS, LIT-12013160 (November 2023) for the FX80: Vendor name `Johnson Controls` (no ", Inc."), Product name "Facility Explorer Supervisory Controller", Firmware revision `14.10.2 or higher`, Application software version `FX 14.10.2 or higher`, protocol revision 14, B-BC, transmit window 10 and receive window any; Max_APDU_Length_Accepted is listed with no value [VERIFIED as listed 140]. The Schedule object's **Weekly_Schedule and Exception_Schedule are marked writable**. The older AX-era FX20/30/60/70 PICS (LIT-12011047, 2014) prints firmware and software `3.6.47 or higher` and protocol revision 7 [VERIFIED as listed 141]. Neither prints a numeric vendor ID, so whether an FX80 answers 5 or 36 is still a runtime check. The `FX 14.10.2` form is not read as a Niagara version by the Niagara version picker (it looks for 3/4/5.x); FX 14.x maps to Niagara 4.x as noted on the fx_supervisor line.

- **"Write access denied" on an FX input point** (Cochrane Tech Services knowledge base (read Dec 2026 with Neil's login), "Adding Network Inputs", 2022): an FX controller's input points are read-only over BACnet, so a write from Niagara (or from niagara-mcp through a JACE that exports it) is refused. The fix is in CCT: add a Network Input to the application (Application > Control > Network Inputs > New), link it to the input it should drive, download, then write to the Network Input. Output points cannot take a Network Input; drive the input that feeds the output instead [VERIFIED as stated]. niagara-mcp reports `WRITE_ACCESS_DENIED` with the station-permission checklist; on an FX point this is the more likely cause.
- **Scheduling inside an FX-PCA**: the knowledge base has a procedure for internal scheduling of FX-PCA devices (not read in detail).

- **What an FX80 / FX90 station reports, from JCI's own software** (FX Workbench 14.15.4.33 from the Cochrane Tech Services portal, Dec 2026): the BACnet module is Tridium's (`bacnet-rt`, vendor `Tridium`, 4.15.4.24) and its Local Device class is byte-identical to Tridium's 4.15.3.28 build, with defaults Vendor_Name `Tridium`, Vendor_Identifier 36, Model_Name `Niagara4 Station`, Max APDU 1476 by default (configurable). No JCI module in the package (jciFxDriver, jciBacnetParser, jciSupport and the rest) sets these properties. So an FX80/FX90 on that build reports 36 and `Tridium`, and the FX80 PICS's "Johnson Controls" and "FX 14.10.2" describe the product, not the Device object [VERIFIED, vendor software]. niagara-mcp therefore treats an FX supervisory controller as a Niagara station. None of JCI's FX Workbench modules filter BACnet devices by vendor ID, so they say nothing about the FX-PC's own ID (still 5 by the PICS vendor name).

### FX-PC families [VERIFIED 2][3]
| Family | Role | BTL profile | Models |
|---|---|---|---|
| PCG | General purpose | B-ASC, rev 4 | FX-PCG1611-1, 1621-1 (display), 2611-0, 2621-0 (display), -ET variants |
| PCA | Advanced application | B-AAC; RTC (supercap 72 h+) | FX-PCA2611-0, 2612-1/-2, CH-PCA2513-0, CH-PCA3613-0, CH/FX-PCA4911-0 (BACnet/IP or BACnet/SC, 2 Ethernet) |
| PCV | VAV | B-ASC | FX-PCV1615/1626/1628/1630/1656-1, CH-PCV1617/1632-0, FX-PCV1826-1 (replaces VMA1440), FX-PCV1832-1 (replaces VMA1410/1415/1420), CH-PCV1930-0 (BACnet/IP) |
| PCX | Expansion I/O | MS/TP on SA bus | FX-PCX1711, 2711, 2721, 3711, 3721, 3731, 4711; CH-PCX2723, 3723, 3733 |
- FX-PCG16/26: Renesas RX631, 1 MB flash, 512 KB RAM [VERIFIED 4].
- FX-PCA4911 / FX-PCV1930 BACnet/IP PICS (app SW 10.5, FW 9.0): objects include Accumulator, AI/AO/AV, BI/BO/BV, Calendar, Device, Event Log, File, MSV, Network Port, Notification Class, Schedule, Trend Log; BIBBs include DS-COV-B, DS-COVP-B, DS-COVU-B, ReadRange, SCHED-E-B, DM-R-B [VERIFIED 8].
- FX-PCA4911/PCV1930 and PCA2513/3613 proprietary Device properties (CPU_USAGE, MEMORY_USAGE, FLASH_USAGE, JCI_STATUS, SAB_DEVICE_STATUS_LIST, BACNET_OID_USED and more): the PICS prints their property numbers, listed under Diagnostics [VERIFIED 40][108][109].
- Not documented: default device instance before commissioning.

### PICS limits
| Product | Max_APDU_Length_Accepted | Segmentation | COV | Tag |
|---|---|---|---|---|
| FX-PCA2513-0 / PCA3613-0 (MS/TP; LIT-12013492, 2020; app SW 10.5, FW 9.0, "Revison 18") | Writable, "any value > 50"; no default printed | Window size 1, requests and responses | DS-COV-B, DS-COVP-B, DS-COVU-B listed under "not required for B-AAC" (support implied) | [VERIFIED 39] |
| FX-PCA4911 / PCV1930 (BACnet/IP) | Writable, "any value > 50"; no default printed | "Window Size: 1", requests and responses (printed as text) | DS-COV-B, COVP-B, COVU-B | [VERIFIED 40][8][108][110] |
| FX-PCG / FX-PCV / FX-PCX (MS/TP; LIT-12011658, 2015, FW 6.2) | Writable, "Any value >50" | Window size 1, transmit and receive | - | [VERIFIED as listed 139] |
| FX20/30/60/70 supervisors (BTL-24119, SW 5.2, rev 7, B-BC, 2014) | n/a | n/a | DS-COV-A, DS-COV-B | [VERIFIED 42] |
- PCA2513/3613 Device writable [VERIFIED 39]: MAX_MASTER 4-127, MAX_INFO_FRAMES 1-255, APDU_TIMEOUT and APDU_SEGMENT_TIMEOUT 1,000-65,535 (restart), NUMBER_OF_APDU_RETRIES 2-10 (restart). Proprietary writable: COV_MIN_SEND_TIME 10-255, SEND_I_AM_RATE 60-86,400, SUPERVISORY_OFFLINE_TIMEOUT 1-255, NEXT_AVAILABLE_OID 30,000,001-41,799,991.
- Poller settings [UNVERIFIED]: honour the Max_APDU the device reports (it is writable, so sites differ); with window 1 a segmented RPM reply comes one segment per ack, so keep RPMs small on MS/TP; use COV but respect 500 COV/min per network; read COV_TRANSMITS_PER_MINUTE (where readable) as a health metric.

### Supervisors
- FX90 (FX-SC9BASE-0, -0E, FX-SC9WIFI-0): BTL-31547 B-BC, FW 14.14.3, protocol rev 16; BACnet/SC Hub (NM-SCH-B, NM-SCDC-A/B); i.MX8M+ quad 1.6 GHz, 2 GB RAM, 8 GB eMMC, 8 GB microSD [VERIFIED 12]. Needs FX software 14.13.2 or later; same footprint as FX80 and takes FX80 expansion modules [VERIFIED 13].
- FX80: TI AM3352 1 GHz, 1 GB RAM, 4 GB microSD, 2x Ethernet, 2x isolated RS-485, optional RS-485/LON/RS-232 plug-ins, up to 16 remote I/O modules (256 I/O) [VERIFIED 14]. BTL-31548: FX-SC8BASE / FX-SC8BDWIFI, B-BC, FW 14.14.3, rev 16 [VERIFIED 116].
- FX Server: BTL-31541, B-AWS (a workstation, not a B-BC), FW 14.14.3, rev 16; catalogue numbers FX-SL000-0, SL001, SL002, SL003, SL010, SL100, SLUNL [VERIFIED 117]. niagara-mcp matches `FX-SL...` as fx_supervisor, but whether a station reports that or a Niagara string as Model_Name is unknown [UNVERIFIED].

### Metasys overlap (only as the research states it)
- Metasys CG/CV series (CGM, CGE, CVM, CVE) "succeeds" FEC/FAC/VMA. CGM is MS/TP with N2 switchable; CGE/CVE are BACnet/IP and BACnet/SC [VERIFIED 9].
- MS-FAC2513-0 / MS-FAC3613-0: BTL B-AAC, FW 12.0.1.34, protocol rev 19 [VERIFIED 10].
- Facility Explorer sells F4-CGM (F4-CGM09090-0, 04060-0; MS/TP, N2 or Zigbee) and F4-CGE (BACnet/IP or SC) controllers [VERIFIED 132]: the same feature set as Metasys CGM/CGE, but the page never says Metasys. Treat as the same family, not the same part number [LIKELY].
- The FX-PC bulletin names only the PCV18 (VMA14xx replacement) as a direct hardware equivalent [VERIFIED 2].

### Metasys product lines and BTL listings
| Tier | Models | BACnet / BTL | Tag |
|---|---|---|---|
| Metasys Server | ADS, ADX (ADS-Lite-A/-E), OAS | ADS/ADX 12.0.0.7697 listed only as B-SCHUB (BTL-30920); not a B-BC. OAS (M4-OASSTD-0, M4-OASMIN-0): PICS firmware 12.0, rev 18, B-BC + B-SCHUB. Run the REST API | [VERIFIED 76][118] |
| Engines, legacy | NAE35/45/55/85, NCE25, NIE29/39/49/59/85/89 | B-BC + B-RTR, FW 8.1.0.2572, rev 12 (BTL-30072). NAE85/LCS85 FW 14.1.3.30: B-AWS + B-BC + B-SCHUB, rev 19 (BTL-31410) | [VERIFIED 74][75] |
| Engines, current | SNE (M4-SNE10500-0, 11000-0, 110L0-0, 22000-0); SNC (M4-SNC25150-0, 16120-0, -04) | B-BC + B-RTR, FW 10.1.0.1757, rev 15 (BTL-30512). F4-SNC at 12.0.0.3189, rev 18 adds B-SCHUB (BTL-30918) | [VERIFIED 72][73] |
| Field, current | CGM/CGE, CVM/CVE, CCE, XPM | CGE (M4-CGE09090-0/04060-0) B-AAC, FW 11.0.0.729, rev 18, IP + SC. CVM (M4-CVM03050-0/-0P) B-AAC, MS/TP only. CCE (M4-CCE09090-0) B-AAC, FW 12.0.1.34, rev 19, IP + SC | [VERIFIED 77][78][79] |
| Field, legacy MS/TP | FEC, FAC, VMA16/18/19, IOM | VMA16xx/18xx B-ASC, FW 6.2, rev 7 (BTL-24540); MS-FEC2511 B-ASC, SW 6.2, rev 9 (BTL-24358); MS-FAC2611/2612 B-AAC, SW 6.0, rev 7 (BTL-24011); MS-FAC2513/3613 B-AAC 12.0.1.34 (above) | [VERIFIED 80][10][111][112] |
| Thermostat | TEC3000 (TEC33xx/TEC36xx) | BACnet MS/TP or N2, field-selectable. 610-series (TEC3610-00-000 ...): B-ASC, SW 1.0, rev 9 (BTL-24345). Color (TEC3612/3613/3622/3623/3630/3631-13..16-000): B-AAC, SW 10.3, rev 12 (BTL-30374) | [VERIFIED 98][114][115] |
| Legacy N2 | UNT, AHU, VAV1xx, VMA14xx, DX-9100, XTM-105, XBN/XRE/XRL/XRM | Not BACnet; only seen as mapped objects inside an engine | [VERIFIED 54][94] |
- CG hardware: Renesas RX64M, 16 MB flash, 8 MB SDRAM. CGM: MS/TP or N2 (switchable). CGE: BACnet/IP, needs an engine at R9.0 or later. Needs TL-CCT-0 and MS-FCP-0 licences [VERIFIED 96]. XPM18000/09090/04060: SA bus of CGM, CVM, FAC, FEC, VMA16/18/19, SNC, NCE; FC bus of SNE, SNC, NAE35/45/55, NIE39/49/59, NCE25, NIE29; can mix with IOMs [VERIFIED 97].

### How a Metasys engine looks to niagara-mcp [VERIFIED 54][57][58]
- The engine is ONE BACnet gateway device. Integrated N2, LON, field-bus and BACnet points appear as its own AI, AO, BI, BO, MSI... objects; Trend and Averaging extensions appear as separate Trend Log / Averaging objects. The integrated devices' Device objects are not mapped.
- A mapped object gets a NEW BACnet instance, different from the field device's [58]; round 4 found only that third parties "view mapper objects" and no JCI statement on the numbering [57][131], so read instances live. Match mapped points on Object_Name, Description or the REST itemReference, not instance [approach UNVERIFIED].
- Names: the Metasys Name defaults to the remote Object_Name; renaming in the NAE does not rename the field object. The engine's Object Name is a label and may differ from its Computer Name [VERIFIED 54][66]. Not documented: the exact Object_Name string a mapped object carries on the engine's BACnet side - read it live, do not build it.
- "BACnet Integrated Objects" (Network tab) must be "Include in Object List" or mapped objects do not appear [VERIFIED 53][54]. Its default is not documented.
- Routing to the engine's MS/TP field bus is normally not enabled: "third-party BACnet/IP field devices only view mapper objects" [VERIFIED 131]. So a BACnet/IP poll sees the engine only, not the FEC/VMA/CG behind it. That the default is OFF, and JCI's advice against enabling it on NCE25/NAE35/NAE45, come from round 3 [57][54] and were not re-found in round 4 [LIKELY]. The setting exists as the engine's Routing Mode attribute (Disabled / Enabled / Enabled Without Broadcast) and as proprietary property ROUTING_MODE 4307 [VERIFIED 53][108].
- N2, LON and field-bus points are exposed as "the matching BACnet object type" (AI, AO, BI, BO, MSI) [VERIFIED 57]; N2 ADF/ADI data floats/integers and BD binary data map to AI/AO/BI/BO, not AV/BV, so "AI" on an engine does not mean a physical input [VERIFIED 95; tagging rule UNVERIFIED]. "Proprietary properties are not supported" for non-Metasys devices [VERIFIED 57].
- Do not set a domain name on the engine Device object: it renames every point object [VERIFIED 53][54]. Device Object Identifier must be unique site-wide. Encoding: Site BACnet Encoding Type defaults to UTF-8 (N30 networks need ANSI X3.4); upgrading to 13.0 forces UTF-8; TEC3000 defaults to UCS-2. A wrong encoding breaks Description writes and alarm acks [VERIFIED 103][69][98][55].
- Limits: one BACnet/IP integration per engine; MS/TP trunks 1-2 local, 3-20 remote field bus; auto States Text up to 1,000 sets, 2-500 states, 60 characters; the Command window shows only the first 32 states [VERIFIED 54].

### Metasys PICS limits
| Product | Max APDU | Segmentation | Tag |
|---|---|---|---|
| NAE/NCE PICS LIT-1201532 v9 (NAE35/45/55/85, NCE25 FW 9.0 rev 12; NAE55-3/NAE85 FW 10.0 rev 15) | Property 62, writable, applied only after a reboot; no range or default printed, so read live | Transmit and receive, window 127; 28 object types incl. Trend Log Multiple, Load Control, Command. Application Software Version "Not Applicable" | [VERIFIED 81][107] |
| OAS PICS (12.0 / 13.0) | Not read | Window 127 | [VERIFIED 118][119] |
| SNE/SNC (BTL-30512) | Not stated | Not stated; IP (BBMD, FD), MS/TP 9600-76800; UTF-8, UCS-2, DBCS | [VERIFIED 72] |
| CGE/CVM/CCE | Not in the listings | Not in the listings; UTF-8, UCS-2 | [VERIFIED 77-79] |
| FEC-generation MS/TP | Probably like FX-PCA2513/3613 (writable >50, window 1); BTL 24358, 24011, 31519 print neither and no FEC/FAC PICS was found. Stronger for FEC2511 / FAC2611 / FAC2513, which share listings with FX-PC | | [LIKELY 111][112] |
| VMA16/18 | - | MS/TP Auto (default) to 76800 | [VERIFIED 80] |
- Engine APDU Timeout recommendations: 6000 / 10000 / 20000 ms (high / medium / low network sensitivity) [VERIFIED 53]; PICS: MAX_MASTER 1-127, APDU_TIMEOUT and APDU_SEGMENT_TIMEOUT 1,000-65,535 ms, reboot to apply [VERIFIED 107]. Poller [UNVERIFIED]: large RPMs to an engine are fine (window 127); behind an engine, keep RPMs small and honour each device's Max APDU.

### Coverage notes (round 4)
- OAS (Open Application Server): Windows with SQL Server, not an engine and not Niagara; manages up to 200 BACnet/IP and BACnet/SC devices directly, MS/TP only through a router, up to 2 engines [VERIFIED 120][118]. Detected as `metasys_oas` from the PICS strings M4-OASSTD-0 / M4-OASMIN-0 (what Model_Name reports is not shown).
- Engine Model_Name: JCT help says it holds the device model, hardware revision and download code file name, so the live string may be longer than the catalogue number [VERIFIED 53]. No source gives a literal reading; every model match here is built from catalogue strings. Third-party listings show E-suffixed parts such as "MS-NAE5520-3E" [128][129].
- TEC3000 Color vs 610-series: the point names and instances in this guide come from the 610-series bulletin (Dec 2016). Color is a later BACnet software generation (SW 10.3, rev 12, B-AAC), so names and instances are UNCONFIRMED there; niagara-mcp still applies the tec3000 name hints to both [114][115][133].
- Not covered (no module line): Verasys (ZEC410/ZEC510, VEC100, TEC36xx on the Verasys bus): MS/TP 38.4k default, masters 4-127, sensor-bus devices 128-254, TEC36xx and VEC100 default to address 4 [VERIFIED 123]; older TEC2000 / TEC26xx thermostats (BTL 23776, 23777); OpenBlue Enterprise Manager (cloud collector, not a BACnet device).

## Addressing and MS/TP
- FC bus (MS/TP) address by 8-position DIP switch [VERIFIED 2][5].
- Valid controller MAC 4-127. 0 is reserved for the FC-bus supervisor; 1-3 for peripherals. Number sequentially from 4 with no gaps [VERIFIED 2][5].
- Switch 128 = wireless (ZFR) mode. Controllers ship with 128 ON. A controller on a wired bus with 128 ON and an address of 4-127 "can make the entire bus inoperable" [VERIFIED 5]. In N2 mode, switch 128 ON is how N2 addresses above 127 are set [VERIFIED 122]. A JCI device seen at MAC 128-254 is therefore not a fault by itself (subordinates and Verasys sensor-bus devices live there [41][123]); `dip_128` is an info note.
- N2 addresses 1-255 [VERIFIED 2].
- PCA4911 and PCV1930 on IP: three rotary switches [VERIFIED 2].
- Protocol: MS/TP is the default; PCG is software-selectable MS/TP or N2 via CCT; use CCT 13.0 or later to switch [VERIFIED 3][2].
- N2 mode loses Zone Bus, commissioning passthrough and Ethernet passthru, remote download over BACnet routing, and wireless [VERIFIED 3].
- Max Master 127 or lower; Max Info Frames applies to MS/TP only (shown in CCT) [VERIFIED 6].
- PCX expansion I/O runs MS/TP on the SA bus [VERIFIED 2]. FX-ATV7003 handheld VAV balancing tool sits on the SA bus at 9600-76.8k [VERIFIED 2].
- Device instance: set in CCT as "Instance Number (BACnet ID)" on the Network Settings tab; must be unique, including for peer-to-peer [VERIFIED 6][7].
- FC bus rules (LIT-12011670, FX 14.7.2) [VERIFIED 41]: 64 devices, 3 segments, 32 per segment. MAC 0 supervisor; 1-3 reserved for JCI; 4-127 masters; 128-254 subordinates; 255 never. Max Master must match on all devices.
- Baud: "Auto (default), 9600, 19,200, 38,400, 76,800" [VERIFIED 39]. CGM, CVM and FX-PC ship at Auto baud, so at least one device (normally the supervisor, 38,400 recommended) must be fixed [VERIFIED 41].
- Not documented: bias and termination specifics for the FC bus in the research.

### Metasys
- MS/TP rules are the same as FX: MAC 0 supervisor (engine), 1-3 reserved, 4-127 masters, switch-128 wireless trap [VERIFIED, as above].
- CGM: three rotary switches; MS/TP 4-127, N2 1-254. CGE: the rotary switches set a "controller number" used in CCT [VERIFIED 96]. TEC3000: MS/TP address 4-127, default 4; instance 1-4,194,303, default 1; baud Auto by default. Two TEC3000s left at defaults collide on MAC and instance [VERIFIED 98]; its bulletin's baud list also includes 1,200 (BTL lists 9600-76800). N2 bus: RS-485, "9600 (default)" per Chipkin's KB, a third party; no JCI statement found [LIKELY 106].
- SNE capacities [VERIFIED 60]:

| | SNE2200x | SNE1100x | SNE1050x | SNE110Lx |
|---|---|---|---|---|
| Replaces | NAE55 | NAE45 | NAE35 | NAE45-Lite |
| Max devices (all) | 600 | 150 | 60 | 110 |
| BACnet/IP devices | 200 | 100 | 50 | 10 |
| MS/TP trunks | 2 | 1 | 1 | 1 |
| MS/TP devices/trunk (JCI / with 3rd party) | 100 / 64 | 100 / 64 | 50 / 50 | 100 / 64 |
| N2 trunks x devices | 2 x 100 | 1 x 100 | 1 x 50 | none |
| Suggested objects | 5,000 | 2,500 | 2,500 | 2,500 |
- BACnet/IP and BACnet/SC share one BACnet Integration object capped at 150 devices combined (lower than the SNE2200's 200 IP devices on the same page - a JCI inconsistency). Add an MS/TP repeater above 50 JCI devices on a trunk [VERIFIED 60].
- JCI's third-party device requirements: MS/TP master, protocol rev 4+, B-SA or B-SS; highly desired: MS/TP at 38,400 or faster, APDU above 200 on MS/TP and 1024+ on IP, IP segmentation, RPM, SubscribeCOV, WPM. "As few as five devices can create significant performance issues" [VERIFIED 56].

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 143]: Metasys engines answered `MS-NAE3511-1` (Vendor_Name `JCI`, `2.2.0.5100`), `MS-NAE3510-1` (`Johnson Controls`, `6.1.0.3200`) and `M4-SNE10501-0` (`Johnson Controls`, `14.1.0.1788`): the `-0`/`-1` order-code suffix is part of Model_Name, as with the FX-PC. No FX-PC or FX80 appeared.

## Programming workflow

### FX-PC with CCT [VERIFIED 5][6][17][18]
1. Set the DIP address (4-127) with switch 128 OFF before powering on the bus.
2. In CCT Configuration mode, build the application from a System Selection Tree (AHU, terminal unit, central plant, VAV), then add custom logic.
3. Simulation mode: run logic, change inputs/setpoints, breakpoints, debugging console.
4. Commissioning mode: download, validate I/O, offsets, COV and polarity; optional VAV box flow test and balancer tab.
5. Set the Instance Number in CCT.
- Connections for download: FX supervisor Ethernet Passthru (with SCT), MAP Gateway 4.2+ / BACnet router, ZigBee, direct Ethernet [VERIFIED 17][18].
- Mass upload and download and template files are supported; a commissioning-only CCT exists [VERIFIED 17].
- FX Workbench does not program FX-PC logic; CCT does [VERIFIED 3][18].
- MAP Gateway (Mobile Access Portal): commissioning and monitoring for PCA, PCG, PCV; at Release 4.2 it also commissions PCA4911 and PCV1930 [VERIFIED 2].

### Supervisors
- FX80/FX90 are engineered in FX Workbench (Niagara). FX Server licence includes Niagara Historical Database, FX Workbench, Niagara Driver and oBIX client/server driver [VERIFIED 23]. FX Server 14.x is the single access point for multiple FX supervisors or IP field controllers [VERIFIED 24].
- FX90 licensing: core device licences FX-SC9CL### (5, 10, 25, 100, 200; e.g. 5 devices / 250 points), a 500-device demo licence that expires every October 31, maintenance FX-SC9Dxxx M1/M3/M5; FX-SC8DLxx add-on device licences work on FX80 and FX90 [VERIFIED 13].

### Metasys engines and servers (SCT)
- SCT (or SCT Pro) builds offline site archives and downloads them to engines and servers. "Upload" replaces the archive's data from the device; a "backup" is a point-in-time copy of an archive [VERIFIED 101]. SCT 11+ Rapid Archive Creation builds archives from controller application files and templates [VERIFIED 67].
- Field controllers (FEC/FAC/VMA/IOM/CG/CV/XPM, and SNC/NCE logic) use CCT, as for FX-PC; CCT 10.1+ also commissions N2-mode controllers [VERIFIED 48].
- Site Director rule: it must be at an equal or higher revision than every server and engine; engines are tested three releases back (at 12.0: 11.0, 10.1, 10.0); SCT cannot add an engine newer than the Site Director [VERIFIED 67][68].
- Advanced Security Enabled (Site object): False at 10.0, True from 10.1. When True, a 10.0+ Site Director rejects all pre-10.0 engines (they keep running but drop off the site). Mixed-release sites must set it False [VERIFIED 63][68]. Small-frame engines (NAE35/45, NCE25, NIE29/39/49): after an SCT download, issue Archive Device so the security database is saved to non-volatile memory [VERIFIED 68].
- NAE -> SNE paths: NAE35 -> SNE1050/1100/2200; NAE45 -> SNE1100/2200; NAE45-Lite -> SNE110L; NAE55 -> SNE2200. Remove the NAE from the site first. SCT does not enforce SNE device limits and does not say which devices it dropped (115 devices into an SNE1100 loses 15) [VERIFIED 62].
- N2 replacement: N2-capable CG/CV/FEC can stand in as UNT, AHU, VAV or VND; DX and VMA must be mapped as VND; unmapped legacy points show offline; Default Value commands do not survive a power cycle [VERIFIED 94]. CCT's N2 Mapping tab has a per-point "BACnet Exposed" checkbox [VERIFIED 102].

### Legacy FX Builder
- FX Tools Express = FX Builder Express (pick and configure apps from a library) plus FX CommPro N2 (download and commissioning; controller needs an N2 Open card). For older Facility Explorer controllers, not FX-PC [VERIFIED 25]. File extensions not stated.

### Standard application point names
JCI publishes no consolidated list; CCT builds names from System Selection Tree modules. Spelling below is exact (note embedded spaces). Printed instances come from the docs' example apps and may differ in a real `.caf`: use as a hint, not a key [UNVERIFIED].
- Naming grammar: Object Name = Object Name Prefix + "-" + Suffix (prefix `BLDG` + `SP` = `BLDG-SP`); velocity-pressure input suffix `-VP` (e.g. `SA-VP`) [VERIFIED 31].

**VAV hardware I/O and module outputs** (CCT Help 15.0) [VERIFIED 32][33]:
| Name | ID (where printed) | Meaning |
|---|---|---|
| ZN-Q | AI:1100 (DD example) | Zone CO2 |
| DA-T | - | AHU discharge air temp (subordinate VAV reads it as SA-T) |
| SF-C / SF-O | - | Fan command / series proportional fan output |
| HTG1-C, HTG2-C, HTG3-C / HTG-O | - | Box heat stages / modulating heat |
| SUPHTG1-C | BO:2126 (electric), BO:2128 (steam/HW) | Supplemental heat stage 1 |
| SUPHTG-O | AO:2129 (incremental), AO:2127 (proportional) | Supplemental heat modulating |
| CLG-O, SAFLOW-OUTSTATE | - | Flow-setpoint module: cooling flow %, state |
| CDD-OUTSTATE / HDD-OUTSTATE | MV:3123, 3126 / MV:3224, 3226 (constant, variable) | Cold/hot-deck damper state (DD) |
| (CD / HD damper % command) | AV:78241, 78370 / AV:78499, 78628 | Deck damper % command (DD) |
| (Autocal State), (Smoke Sequence-State) | MV:3091, MV:3915 | DD autocal and UL-864 smoke state |
| CD-OA%, HD-OA% | AV:10, AV:36 | Network input: deck OA % (DD) |
- Subordinate (slave) box network inputs, `MSTR` = from the master box [VERIFIED 32][33]: AUTOCAL-C, EMERGENCY-MODE, MSTRFAN-C, MSTRFAN-O, MSTRFLOW-PERCENT, MSTRFLOW-S, MSTRHTG1/2/3-C, MSTRHTG-O, MSTRSUPHTG1-C, MSTRSUPHTG-O, MSTRZN-CO2, OA-PERCENT, SA-T, MSTRCDFLOW-OUTSTATE, MSTRCDFLOW-PERCENT, MSTRHDFLOW-OUTSTATE, MSTRHDFLOW-PERCENT.

**Sensor and setpoint modules** (network inputs; object types not stated, normally AV/BV/MV [UNVERIFIED]) [VERIFIED 34]:
| Name | Meaning | Apps |
|---|---|---|
| ZN-T | Zone temp | AHU MA/100OA SD/DD, Rooftop |
| ZNT-SP | Common / zone temp setpoint | AHU, RTU, FC, HP, UV, VAV SD/DD |
| ZNX-SP (X 1-8) | Zone X setpoint | Multizone, CentHeat |
| ZN-H | Zone humidity | HP, UV |
| SA-T | Supply air temp | VAV single duct |
| OA-T / OA-H | OA temp / humidity | All except VAV slave / AHU, CentCool-Opt, HP, UV |
| OA-PERCENT; CD-OA%, HD-OA% | OA % | VAV SD, slave SD; VAV DD, slave DD |
| FLUSHPOS | Flush position | FC, UV, VAV SD/DD |
| DAT-SP, DAP-SP, BLDGP-SP | Discharge temp, duct static, building static setpoints | AHU |
| RAT-SP, MAT-SP, EAT-SP, DATLL-SP | Return / mixed / exhaust air temp, DA low-limit setpoints | AHU, RTU / UV / 100OA / HP, UV |
| CDT-SP, HDT-SP | Cold/hot-deck temp setpoints | AHU DD, MZ |
| DEHUM-SP, HUM-SP; CLGUNOCC-SP, HTGUNOCC-SP | Dehum/hum; night cool/heat setpoints | AHU |
| CLGOATLOCKOUT-SP, HTGOATLOCKOUT-SP | OA cool/heat enable | AHU, plant, HP, UV |
| MOADPOS-SP, MOAFLOW-SP, OAD-MINPOS | Min OA damper position / flow | AHU MA, MZ, RTU, HP, UV |
| SFSTG-SP, RFSTG-SP, EFSTG-SP; FLOW-DIFF, FLOW-LL, OCCFLOW-DIFF, UNOCCFLOW-DIFF | Fan stage-up; fan-tracking setpoints | AHU |
| FSCS-SF/-RF/-RLF/-EF; FBPD-SWO | Firefighter smoke control fans; network switchover | AHU |
| UNIT-RESET, FAN-RESET; PHP-ROT, RHP-ROT | Resets; preheat/reheat pump rotate | AHU, HP, UV |
| CH-SP, CHWDP-SP, CHWDT-SP, CW-SP, CWDP-SP, CWDT-SP, CTSTG-SP, CT-MINON, CT-MINOFF, SCHWPSTG-SP, DCPLF-SP, ISOVLV-RT | Chiller plant | CentCool(-Opt) |
| BLR-SP, BLRSTG-SP, HWDP-SP, HWFLOW-SP, HWLO-SP, HWTHI-SP, HWTLO-SP, HWT-OARSTA/B, HXSTG-SP, SHWPSTG-SP, STMP-SP, OALT-SP, FROST-SPX, FROST-DIFF, ZONE-DIFF | Heating plant | CentHeat |
| SLH-SP, SLP-SP, SLT-SP; STAGE-CAP | Sideloop hum/press/temp; stage capacity | Sideloop; CentCool, CentHeat |
- Literal names with spaces also exist: `CHW Coil X Percent Cmd`, `CP X Runtime Reset`, `CW VFD Ramp Time`, `PCHWP VFD Ramp Time`, `SCHWP VFD Ramp Time`, `Pump Delay` [VERIFIED 34].

**VAV -> AHU request outputs** (embedded space) [VERIFIED 35]: `CLG-REQ SRC` (cooling request, VAV SD/DD), `HTG-REQ SRC` (heating request, VAV SD/DD), `PRESS-REQ SRC` (pressure request, VAV SD/DD and slave SD/DD).

**N2-compatibility network inputs** (present when the N2 compatibility option is used, e.g. VMA14xx replacement) [VERIFIED 36]: OCC-C, STBY-C, WUP-C, OCCOVRTM / OCCTIME, FANSP%, FANONSP / FANOFFSP, BOXCLSE, SDWN-C, SPRAMPST, VENT-C, PRGE-C, COOLDOWN, MSTRFLOW-S; plus descriptive inputs (Heating Available, Water Flush Input, VAV Box Mode Input, N2 Common Setpoint, OA Fraction, Occupancy Schedule, Autocal Request, Setpoint Threshold). VMA14xx -> VMA1832 replacement also names OCC-S (MI), OCCSCHED (MO, 4 states), BOXMODE (MO, 8 states), HTGMODE (MI, 7 states), OCC-MODE (MO, 4 states), OCCLEVEL [VERIFIED 37].

**AHU Reset (trim and respond) app, LIT-12012070** (added only when installed) [VERIFIED 38]:
| Name | Type | Doc default |
|---|---|---|
| DAPSP-LV, FIXEDP-SP | AV | 1.0 in. W.C. |
| DATSP-LV, FIXEDT-SP, MINT-SP | AV | 55.0 F |
| FANOFFPRESS-SP / FANSTARTPRESS-SP | AV | 0.2 / 0.7 in. W.C. |
| FANOFFT-SP / FANSTARTT-SP | AV | 80.0 / 65.0 F |
| MAXPRESS-SP / MINPRESS-SP | AV | 1.3 / 0.15 in. W.C. |
| MAXT-SP | AV | 65.0 F |
| REQPRESS-SP, REQTEMP-SP | AV | 2 |
| RESPONDPRESS-SP / TRIMPRESS-SP | AV | 0.06 / 0.04 in. W.C. |
| RESPONDT-SP / TRIMT-SP | AV | 4.0 F / 2.0 |
| PRESSREQ-O, TEMPREQ-O | AV | Count of boxes requesting pressure / colder air |
| SF-S | BI | Supply fan status |
| SUMWINT-S | BV | Summer |
| OCC-S, WC-C | MV | Occupied; Normal (warmup/cooldown) |
| DAP-SP, DAT-SP | AV (output) | Static and DAT setpoints; map to DAT-SP, not EFFDAT-SP |
| TIMER, TIMER-RESET | BV | Internal timers |
- So EFFDAT-SP (effective DAT setpoint) is also a standard AHU name [VERIFIED 38].

**Tagger grammar** [UNVERIFIED as a rule; examples VERIFIED above]: suffixes `-T` temp, `-H` humidity, `-Q` CO2, `-P` pressure, `-VP` velocity pressure, `-SP` setpoint, `-C` binary command, `-O` analog output, `-S` status, `-OUTSTATE` module state. Prefixes ZN zone, DA discharge, SA supply, OA outdoor, RA return, MA mixed, EA exhaust, CD/HD cold/hot deck, SF/RF/EF fans, HTG/CLG/SUPHTG, MSTR from master, EFF effective.
- Not documented: hardware I/O names such as `RA-T`, `MA-T`, `SA-FLOW` vs `SAFLOW` (only seen inside `SAFLOW-OUTSTATE`), whether a VAV's zone sensor is named `ZN-T`, and the damper output name.
- Metasys FEC/FAC/VMA/CG/CV use the same CCT names as above [VERIFIED for shared CCT].

**TEC3000 (BACnet mode), LIT-12011956 Table 3 (610-series)** [VERIFIED 98]; instances as printed, may differ per model [UNVERIFIED]; names and instances UNCONFIRMED on TEC3000 Color (later software generation, see Coverage notes):
- SYSTEM-MODE MV:29500 (system mode), UNITEN-MODE MV:29501 (unit enable), HOLDRUN-MD MV:29509, NET-OCC MV:29519 (network occupancy command), OCC-CONFIG MV:29520, UNIT-S MV:29700 (unit status), LOCAL-OCC MV:6.
- Setpoints (AV): CLGOCC-SP 29502 / HTGOCC-SP 29503 (occupied), CLGUNOCC-SP 29504 / HTGUNOCC-SP 29505 (unoccupied), CLGSTBY-SP 29506 / HTGSTBY-SP 29507 (standby).
- EFF-ZNT AV:29701 (effective zone temp), EFF-SETPOINT AV:29705 (effective setpoint); built-in Schedule:10133 and Calendar:10019.
- The bulletin's own tables are inconsistent (EFF-OCC listed as AV and MV; AO16 assigned twice) [VERIFIED 98].

**N2 points on an engine** (PRN point types) [VERIFIED 95]: AI, AO, BI, BO map one to one; ADF and ADI (analog data float/integer) map to AI (monitor-only) or AO; BD (binary data) to BI or BO. Example legacy UNT zone temp: short name `ZN-T`, address `AI-1` [VERIFIED 94].
- REST naming: JCI's own examples keep engine logic under `Programming.<obj>` (e.g. `adx:nae23/Programming.AV1`) [VERIFIED 88].

## Tools and files
| Tool / file | What it is |
|---|---|
| CCT (Controller Configuration Tool) | Help LIT-12011147, install LIT-12011529; configures FEC, FAC, VMA, IOM, CG/CV, VAV, XPM, SNC, NCE and FX-PC [VERIFIED 17][18] |
| `.caf` | Controller Application File [VERIFIED 19] |
| `.bak` | CCT backup, saved next to the original; remove `.bak` to restore [VERIFIED 20] |
| Trunk Utilities | "Transfer Controller CAFs to Computer" (bulk upload), "Transfer CAFs to Multiple Controllers" [VERIFIED 21] |
| Bulk CAF Upgrade Utility | Topic title only [VERIFIED 22] |
| SCT | Can fill a controller template's points list from a `.caf` (BACnet alarms and trends not generated) [VERIFIED 19] |
| MAP Gateway | Phone/browser commissioning for PCA/PCG/PCV [VERIFIED 2] |
| FX-ATV7003 | Handheld VAV balancing tool [VERIFIED 2] |
| MS-FIT100 | Field Inspection Tool, bus health report [VERIFIED 16] |
| FX-BTCVT | Bluetooth converter on the SA bus [VERIFIED 29] |
| FX Workbench / FX Server | Niagara-based; station files are standard Niagara `.bog` [UNVERIFIED] |
| SCT / SCT Pro | Metasys archives for engines and servers; archives are SQL Server databases: SQL Server must be on the SCT computer, Open Archive "upgrades the archive database", and "Export Database" moves one to an older SQL Server [VERIFIED 125][101][71]. No open export format |
| PRN file | N2 point list read by the SCT/Online UI Insert Point Wizard (type, address, short name, units) [VERIFIED 95] |
| Metasys UI / Site Management Portal (SMP) / JCT | Web operation; engineering and admin (SMP Expert view shows internal objects); spaces and equipment [VERIFIED 55][53] |
| Performance Verification Tool | Inventory (page title only) [VERIFIED] |
- Not documented: the internal format of a `.caf`, and any CSV/Excel point-list export from CCT.
- Not documented: the SCT archive format and any CSV point export from SCT; the SCT/CCT version pairing per Metasys release.
- No consolidated standard point-name list is published for CCT System Selection Tree apps; names come from individual CCT Help module pages (see Programming workflow > Standard application point names) [VERIFIED for the method 17][31].

### Compatibility and upgrade rules
| Topic | Rule | Tag |
|---|---|---|
| CCT release modes | 5.0, 5.1, 10.0/FW 6.1, 10.2/FW 6.2, 10.3/FW 7.0+, 10.4/FW 8.0+ (firmware released with Metasys 10.0); CCT 15.0 adds 10.6. Tool version and CAF release mode are independent | [VERIFIED 43][44][45] |
| CAF upgrade | Older release mode -> newer, same device family: allowed (CCT prompts). Otherwise opens read-only (only default values editable; simulation needs upgrade or mode switch) | [VERIFIED 44] |
| CAF downgrade | Release Mode 10.4 cannot be downgraded to 10.2, so a 10.4 CAF cannot go into an MS/TP FX-PCG/PCV/PCA. A 10.2 PC-series CAF can be upgraded to 10.4 for F4-CGM/CVM | [VERIFIED 46] |
| F4-CGM09090-0 / F4-CVM03050-0 | CCT 13, Release Mode 10.4; CCT licence per laptop plus FX Field Controller Package (FCP) licence; FX-PCT cannot be used (no 10.4 mode) | [VERIFIED 46] |
| MS/TP <-> N2 switch on PCV/PCG/PCA | First possible at CCT 10.1; at CCT 13.0+ use 10.1 Release Mode | [VERIFIED 47] |
| MAP Gateway 4.2 | Commissions FX-PCA4911 / PCV1930 | [VERIFIED 47] |
| ZigBee dongle | Driver installed automatically from CCT 5.3+ | [VERIFIED 47] |
| Firmware order | Transfer Main Code and Boot Code first, then the CAF. Tool only transfers Main/Boot Code to devices on 6.x firmware. SA-bus expansion modules may need upgrading first (CCT alerts) | [VERIFIED 43] |
| CAF across tool versions | A CAF transfers to a controller of the same version whatever the tool version, except Release 5.3 apps from the Release 6.0 tool | [VERIFIED 43] |
| Alpha/Beta CCT (e.g. 3.0.22-3.0.25) -> GA | CAFs do not upgrade automatically | [VERIFIED 43][48] |
| Mixed firmware on one trunk | Allowed; some 10.x enumerations may display wrong in the field-bus engineering view | [VERIFIED 43][48] |
| Version numbers | Software and firmware numbers are not synchronized (CCT 10.2.0.3000 with main code 6.2.0.1054) | [VERIFIED 43] |
| FX-PCT -> CCT 14.0 | FX-PCT 10.2 or earlier: uninstall (Programs and Features), restart, install CCT 14.0; separate procedure for 10.3+ | [VERIFIED 49] |
| Pre-3.0 FEC with DIS17 | Upgrade the CAF, configure the display in CCT, download main and boot code, then the CAF | [VERIFIED 48] |
| FX supervisory 14.14.2 (May 2025, N4.14u2) | All systems on 14.14.1 or earlier should update (security fixes); FX 14.10 LTS update promised | [VERIFIED 50] |
| FX supervisory 14.14.4 (Mar 2026, N4.14u4) | Adds FX90 802.1x | [VERIFIED 51][52] |
| FX version naming | FX 14.x tracks Niagara 4.x minor (14.14.2 = N4.14u2; 14.15.5 "built on the Niagara 4.15u5 platform") | [VERIFIED for 14.x 50][51][127] |
| CVE-2025-43867 (FX80/FX90) | CISA ICSA-25-219-02: FX 14.10.10 and 14.14.1 affected (third-party component); fixed in 14.10.11 and 14.14.2. Guide only: which BACnet property carries the FX version is not documented, so there is no compat rule | [VERIFIED 126] |
- Not documented: a full release-mode to firmware to controller table (which modes each FX-PC accepts; what 10.5 and 10.6 map to).

### Metasys release support and upgrades
| Product / topic | Rule | Tag |
|---|---|---|
| NAE35, NAE45, NCE25 | Last release 9.0.7 ("Listed through 9.0.7 only"; Linux, -0/-2 hardware); succeeded by SNC/SNE | [VERIFIED 59][61] |
| NIE29/39/49 | Discontinued; last 9.0.7+. NIE59/89 field-upgrade to 12.0 | [VERIFIED 59] |
| NAE55xx-1 / -2 / -3 | -1 not supported from 10.0; -2 runs 10.0-11.0, not 12.0; -3 runs up to 12.0, N/A at 13.0 | [VERIFIED 54][59][61] |
| NAE85 | At 12.0 "can act as a Site Director only"; "Do not upgrade any child NAE85s to 12.0." Supported again at 13.0 | [VERIFIED 59][61] |
| SNE / SNC; BACnet/SC, MQTT | SNE/SNC from 10.1; at 13.0 supported engines are SNC, SNE, NAE85, NIE89. BACnet/SC and MQTT from 12.0 (MQTT on SNC/SNE only) | [VERIFIED 59][61] |
| N2 / LonWorks | Ticked for 9.0-11.0 and 13.0 in the 13.0.50 table; the 12.0 cell is blank in both guides (looks like a table glitch, our reading). "M4-SNE110Lx-0 does not support the N2 Bus" | [VERIFIED 59][121] |
| Others | CGE needs an engine at 9.0+ [96]; TEC3000 needs Metasys 7.0.2+ for text strings [98]; Metasys UI needs Site Director 7.0+ (Rapid Archive sites 8.0+) [67] | [VERIFIED] |
| SCT 16.0 | Engines 5.2+ can stay in the archive; uninstall SCT 13.0 or older first (in-place only from 13.2+); on unified ADS/ADX this stops the server, then upgrade the server to 12.0+. Its help text about "Release 14.0" making the site "Release 11.0" looks stale | [VERIFIED 68][70] |
| ADS/ADX to 13.0 | 7.x and older: uninstall first; 8.x+ in place. Side effects: Advanced Security set True (engines unpair), encoding forced UTF-8, object lists stored in engines and preferences lost, RADIUS/BasicSysAgent accounts removed, pre-8.1 passwords reset | [VERIFIED 69] |
| Metasys 16.0 | Announced 30 Jun 2026 (redundancy, Node-RED, "up to 1,300 IP devices" - vendor claims) | [VERIFIED 105] |
- niagara-mcp's compat check reads these from the device's `firmware` (Firmware_Revision). Engine firmware is the Metasys release [VERIFIED 81][118]: the PICS prints Firmware Revision 9.0 / 10.0 (OAS 12.0) with Application Software Version "Not Applicable", and BTL lists builds 8.1.0.2572 and 10.1.0.1757. On FX-PCA the PICS prints firmware 9.0 and application software 10.5 (the CAF release mode). That Metasys "Firmware Version" is BACnet property 44 is inferred (the PICS Device tables do not list 44). The NAE55 rules match the hardware revision with an optional E suffix ("-3E") [128].

## Priorities and overrides
CCT / Metasys field controller command priorities [VERIFIED 15]:
| Priority | Use |
|---|---|
| 1 | Manual life safety |
| 2 | Automatic life safety |
| 3, 4 | User defined |
| 5 | Critical equipment control |
| 6 | Minimum on/off |
| 7 | Heavy equipment delay |
| 8 | Operator override |
| 9-14 | User defined |
| 15 | Scheduling |
| 16 | Default |
- For niagara-mcp (writes at priority 8 by default): a niagara-mcp write lands in JCI's operator-override slot, the same slot an operator uses, and beats scheduling at 15 and the default at 16. It sits below minimum on/off (6) and heavy equipment delay (7), so those can hold an output against it [our inference; the table is VERIFIED]. Release priority 8 when done.

### What Metasys commands do to the array
- Operator Override writes at "Operator Override priority (8)"; Release All "Releases priorities 3 - 15" (BV page 15.0, BO page 13.1) [VERIFIED 82][130].
- State 0 / State 1 commands "release command Priorities 9 - 15 and then" write at 16; documented for BV only [VERIFIED 82].
- Conflict: the local controller display's Release All releases 3-5 and 7-16, never 6 (minimum on/off) [VERIFIED 83]. The two JCI documents disagree on whether 16 is released.
- Metasys UI offers temporary overrides with an expiry (clock icon) and Release [VERIFIED 84]. Not documented: the priority those use (assumed 8; round 4 re-checked Metasys UI Help 7.0.50 and found none) [UNVERIFIED]. Mapped objects on an engine show the active value and priority; a write needs equal or higher priority; input objects need Out-of-Service first [VERIFIED 54].
- REST `writePriorityEnumSet` names, in order 0-16: priorityNone, priorityManualEmergency, priorityFireApplications, priority3, priority4, priorityCriticalEquipment, priorityMinimumOnOff, priorityHeavyEquipDelay, priorityOperatorOverride (8), priority9, priority10, priorityDemandLimiting (11), priority12, priorityLoadRolling (13), priority14, prioritySchedulingOst (15), priorityDefault (16) [VERIFIED 88]: the v6 spec lists member IDs 0-16, so the ID is the BACnet priority number. Titles: 8 Operator Override, 11 Demand Limiting, 13 Load Rolling, 15 Scheduling, 16 Default; 3, 4, 9, 10, 12, 14 are "Application".
- Whether DLLR writes at 11 / 13 is [UNVERIFIED]: the enum names are the only hint [88]. The DLLR bulletin's "priority 1-10" is a load-shed ranking, not a BACnet priority [VERIFIED 85]; the Load Extension pages (SCT 16.0, JCT 6.0) name no command priority.
- TEC3000: from an NAE the bulletin commands AV/MV with Change Default, and the last command "that does not use priority" wins; it never says the value objects have priority arrays. Do not assume a prioritized write behaves as on a controller output [VERIFIED 98].

**For niagara-mcp on a Metasys site** [our recommendation; the release facts are VERIFIED]: a write at 8 is indistinguishable from a Metasys operator override; any write at 9-15 is wiped by an operator's State command or Release All; 11 and 13 are the only mid slots with a Metasys feature name. So 10, 12 or 14 only avoid a possible DLLR collision, they are not safe from release: re-read the priority array after writing. vendor_checks reports this as `metasys_release_range` on Metasys devices.

## Diagnostics
CCT Device Information screen [VERIFIED 6]. CPU Usage, Object Memory Usage and Supervisory Device Online match published proprietary properties by name (below); the SA Bus Performance / token-loop fields are not in the PICS property lists [UNVERIFIED as BACnet]:
| Field | Meaning / thresholds |
|---|---|
| CPU Usage | 50-minute running average, updated every 30 s |
| Object Memory Usage | % of object database used |
| Supervisory Device Online | MS/TP controller online or not |
| SA Bus Performance | Low / Med / High |
| SA Bus Average Token Loop Time | under 1000 ms high; 1000-2000 medium; over 2000 low |
| SA Bus COV Rcv Per Minute | under 300 high; 300-600 medium; over 600 low |
| SA Bus Writes Per Minute | Average writes sent on SA bus |
| Max Master | 127 or lower |
| Max Info Frames | MS/TP only |
- BACnet side: the PICS print JCI's proprietary Device property numbers, one scheme on engines and FX-PC [VERIFIED 107][108][109]. Both: CPU_USAGE 2583, MEMORY_USAGE 2581, OBJECT_MEMORY_USAGE 2582, FLASH_USAGE 2584, ESTIMATED_FLASH_AVAILABLE 2395 (the engine PICS reuses 2395 for ESTIMATED_FLASH_USAGE, a JCI duplicate), COV_TRANSMITS_PER_MINUTE 651 (engine name COV_TRANSMIT_RATE), BACNET_BROADCAST_RECEIVE_RATE 745, JCI_STATUS 847, STATUS 512, ITEM_REFERENCE 32527 (the Metasys itemReference as a string), PCODE 1320.
- FX-PCA only: COV_MIN_SEND_TIME 3929 (writable 10-255), SAB_DEVICE_STATUS_LIST 4513, SUPERVISORY_DEVICE_ONLINE 3653 (writable), SUPERVISOR_MAC_ADDRESS 3652, FC_BUS_COMMUNICATION_MODE 4400, BACNET_ENCODE_TYPE 32578 (writable 0-3), ROUTING_MODE 4307 (writable 0-2), BACNET_INTEGRATED_OBJECTS 4302 (read-only), NEXT_AVAILABLE_OID 787, SEND_I_AM_RATE 579. Engine only: COV_RECEIVE_RATE 650, BOARD_TEMPERATURE 2580, CPU_TEMPERATURE 2579 (not on every model), BATTERY_CONDITION 647, BATTERY_CHARGING 3563, BIOS_VERSION 3876.
- These are plain ReadProperty targets, but niagara-mcp does not read them yet (the numbers are in the bolt-on's quirks as documentation). Older firmware may answer unknown-property; tolerate errors. Numbers are as published, not read from a device.
- FC bus thresholds (LIT-12011670): keep each network at or below 500 COVs per minute; COV Min Send Time default 15 s (range 10-255). A wrong Max APDU "can cripple the bus" (no value given) [VERIFIED 41].
- MS-FIT100 bus report: Health (Bus Health Index), Devices, Idle Volts, Idle +/-, Issues, Token Loop ms, Runtime sec [VERIFIED 16].
- FX80/FX90: standard Niagara station diagnostics; see the Tridium guide.

### Metasys engines
- Engine Device object attributes: Vendor ID, Vendor Name, Model Name, Firmware Version, Max APDU Length, Segmentation, APDU Timeout, Duplicate References, Process ID List (empty or a single 0 accepts all), Restart Notification Recipients (default local broadcast), UTC Time Sync Recipients, Time Zone [VERIFIED 53]. Duplicate Device Identifiers: attribute on the BACnet Integration object (Diagnostic view), filled after a Relearn [VERIFIED 55].
- CPU: "50% or less ... is considered acceptable". High-CPU alarms usually come from LCT, Signal Select or Global Data logic on analog objects with small COV increments; raise the COV increment [VERIFIED 64][65].
- Engine CPU, memory, flash, board temperature and battery are in the engine PICS as proprietary Device properties (numbers above) [VERIFIED 107]. LEDs: overheat raises an alarm plus the HEARTBEAT/FAULT LED; NAE55-era hardware has a BATT FAULT LED - load-test the battery periodically, the protection circuit does not test it [VERIFIED 64][65].
- Time sync: the engine accepts BACnet TimeSync/UTCTimeSync only if no SNTP server is defined; wildcard times are rejected [VERIFIED 55]. Field controllers: CCT Device Information screen as above. The FX-PCA proprietary properties exist on engines too [VERIFIED 107]; on FEC/FAC/CG they are [LIKELY] (the PCA4911 PICS template marks rows "CVM models only", so it is shared with CG/CV), not confirmed per model.

## Web and other APIs
- FX-PC: BACnet only (MS/TP, IP, SC) or N2. No REST [VERIFIED 3].
- FX supervisors: Niagara (Fox, oBIX, web services); FX Server licence includes an oBIX client/server driver [VERIFIED 23].
- The Metasys REST API is Metasys Server only; FX is Niagara and no source gives FX this API [88].

### Metasys REST API (ADS/ADX/OAS only)
- Runs on the Metasys Server only - not on engines, and not supported on MVE (Validated Environments) sites [VERIFIED 88][87]. First released with Metasys 10.0 (v1); Monitoring and Commanding from Server 10.1 [VERIFIED 86][90].
- Versions: v1 = 10; v2 = 10.1, 11, 12; v3 = 11, 12; v4 = 12, 13; v5 = 13, 14; v6 = 14, 14.1, 15, 16. v6 at 15.0 deprecates some operations; 16.0 adds network-device fields [VERIFIED 86]. Round 4: the support matrix renders without tick marks and the landing page names v6 for Metasys 15 and 16 only, so v6 on 14.x rests on the versions index [LIKELY 86][87]. Not documented: removal dates.
- Base `https://{host}/api/v6`, media type `application/vnd.metasysapi.v6+json` [VERIFIED 88]. Auth: `POST /login` with `{"username","password"}` returns `accessToken` (JWT) and `expires`; send `Authorization: Bearer <token>`; `GET /refreshToken` refreshes. Token lifetime is "based on the user's Metasys profile" (no fixed value; use `expires`) [VERIFIED 88][91]. Only accounts with Access Type = API can log in (Standard and Tenant are rejected); the API user must also accept the terms and conditions or it "cannot access the Metasys REST API"; do not give API users ADMINISTRATOR [VERIFIED 91][124]. Licence: object/attribute reads, commands and batch need the Monitoring and Commanding licence, M4-APIMOCMD-0 [VERIFIED 88][92].
- Paths (v6): `/objects`, `/objects/{id}`, `/objects/{id}/attributes/{attributeId}` (e.g. presentValue), `/objects/{id}/commands`; FQR to GUID with `GET /objects/identifiers?fqr=...` (`/objectIdentifiers` deprecated); `/networkDevices` and `/networkDevices/{id}/networkDevices` (page, pageSize 1-1000, sort, objectType, classification; items carry `firmwareVersion`, `productVersion`, `ipAddress`, `pairing`), `/networkDevices/{id}/alarms`; `/equipment` ("Deprecated starting with Metasys Release 15.0", replaced by the "Get equipment tree" operation, whose path was not read; `GET /spaces` likewise), `/equipment/{id}/points` (not marked deprecated); `/objects/{id}/alarms`; trends `/objects/{id}/trendedAttributes/{attr}/samples` (engine) and `/timeSeries/{id}/trendedAttributes/{attr}/samples` (server); SSE `GET /stream`; enums `/schemas/enums/{name}` [VERIFIED 88].
- Commands: `PUT /objects/{id}/commands/{commandId}` with `{"parameters":[..],"annotation":..,"priority":"writePriorityEnumSet.priorityOperatorOverride"}` returns 202 [VERIFIED 88]. niagara-mcp never sends these. Paging: `page` (1-based), `pageSize` (alarms/audits 1-10000, equipment 1-1000); replies carry total/items/next/previous [VERIFIED 88]. Limits: poll at most 750 points per engine, no faster than once a minute, 20 batch requests a minute per server; streams at most 1,500 points per engine, COV Min Time default 15 s. A 403 can mean "not authorized ... or too many requests" (v6 common-errors table) [VERIFIED 88].
- Identity: each object has a GUID `id` and an `itemReference` like `Site:Engine/Trunk.Device.Point` (site object `siteDirector:siteDirector/$site`) [VERIFIED 93][88]. Third-party example `FieldBus1.4oPav.FX34.BinaryInputs` [LIKELY 104]. Client libraries: JCI .NET REST client and samples [VERIFIED 86].
- niagara-mcp actions (read-only GETs, one login per call): `network_devices`, `object_id`, `read_attribute`, `alarms`, `equipment`. Their paths and parameters are checked against the v6 spec [VERIFIED 88]; behaviour stays LIKELY until tried on a real server. `equipment` without an id uses the deprecated list call (fine on 14.x, may disappear later). Config: `vendors.jci.api.url: https://<ads-host>` with user_env/password_env. Use REST rather than BACnet where a site has an ADS/ADX and the licence: it gives item references, alarms and trends and avoids the mapped-instance problem [UNVERIFIED recommendation].

## Commissioning checklist
1. Install CCT: uninstall CCT 10.2 or older before upgrading; SQL Server Express needs port 1433 open; add antivirus/firewall exceptions [VERIFIED 26].
2. Back up before firmware or programming changes; there is no published firmware compatibility matrix, so check compatibility yourself [VERIFIED 26].
3. Set each controller's DIP address 4-127, sequential from 4 with no gaps, and switch 128 OFF on wired buses before power-up [VERIFIED 2][5].
4. Decide MS/TP or N2. Stay on MS/TP if you need passthrough, remote download or wireless; switching needs CCT 13.0+ [VERIFIED 3][2].
5. Build the `.caf` in CCT (System Selection Tree, then custom logic) and run it in Simulation [VERIFIED 17].
6. Set a unique Instance Number on the Network Settings tab [VERIFIED 7].
7. Check the CAF release mode matches the controller (10.4 CAFs do not fit MS/TP FX-PCG/PCV/PCA) [VERIFIED 46]. On a firmware change send Main Code and Boot Code first, then the CAF [VERIFIED 43]. Download through FX80/FX90 passthrough, MAP Gateway 4.2+, or direct Ethernet. If bulk SA-bus transfers fail, send Main Code then Application Code one device at a time; send wireless transfers in smaller batches [VERIFIED 17][27].
8. Do not set up peer-to-peer in Commissioning mode; it is lost after a power failure [VERIFIED 27].
9. In Commissioning mode, validate I/O, offsets, COV and polarity; run the VAV flow test / balancer tab as needed [VERIFIED 17].
10. On controllers with more than 100 AV objects, set "Use COV Min Send Time" = False so points refresh [VERIFIED 28].
11. Check the Device Information screen: SA Bus Token Loop under 1000 ms, COV Rcv under 300/min (JCI rates under 300 as high performance), Max Master 127 or lower [VERIFIED 6]. On the FC bus, fix the supervisor's baud (38,400 recommended) since FX-PC ship at Auto, make Max Master match on all devices, and keep the network at or below 500 COVs/min [VERIFIED 41].
12. Pull CAFs back to the computer with Trunk Utilities for the as-built backup [VERIFIED 21].
13. On FX90, confirm FX software is 14.13.2 or later and licences are not the October-31 demo licence [VERIFIED 13]. Supervisors on FX 14.14.1 or earlier should go to 14.14.2+ (14.10 LTS: 14.10.11) for security fixes, including CVE-2025-43867 [VERIFIED 50][126].

Metasys site (integrating with niagara-mcp):
14. Site Director at or above every engine's release; Advanced Security Enabled = False on a mixed-release site; on small-frame engines, Archive Device after each SCT download [VERIFIED 67][63][68].
15. Each engine: site-wide unique Device Object Identifier (no collision with integrated devices; check Duplicate Device Identifiers after a Relearn), "BACnet Integrated Objects" = Include in Object List, no domain name on the Device object [VERIFIED 53][54][55].
16. Expect only the engine on BACnet/IP (MS/TP routing normally not enabled; default and the NCE25/NAE35/NAE45 advice not re-found in round 4). Check the Site BACnet Encoding Type matches the devices (UTF-8 default; TEC3000 UCS-2). Use one time source: SNTP, or BACnet time sync with no SNTP server [VERIFIED 57][54][103][98][55].
17. Engine CPU at or below 50%; third-party MS/TP at 38.4k or faster [VERIFIED 64][65][56].
18. TEC3000s: move each off MAC 4 / instance 1; map points individually, not "Map All"; after a firmware update set the mode back from Control Off; do not rely on prioritized writes to its value objects (the bulletin's last non-priority command wins); on TEC3000 Color check names and instances live [VERIFIED 98; Color UNCONFIRMED].
19. Tick "BACnet Exposed" in CCT's N2 Mapping tab where needed; at handover get a full BACnet point list (all physical and calculated points, read/write) and the CCT/SCT licences [VERIFIED 102; advice LIKELY 99].
20. REST: API-type user who has accepted the terms and conditions, M4-APIMOCMD licence, polling under 750 points per engine per minute [VERIFIED 91][124][92][89].

## Known problems
- Whole wired FC bus dead -> one controller left with DIP switch 128 ON (factory default, wireless mode) and an address of 4-127 -> set 128 OFF [VERIFIED 5]. A JCI device answering at MAC 128+ is a different case (subordinate, Verasys sensor bus) and not a fault by itself [41][123].
- No passthrough or remote download to an FX-PC -> controller in N2 mode -> work on site with an FX-BTCVT Bluetooth converter on the SA bus [VERIFIED 29]; switching back to MS/TP with CCT 13.0+ restores passthrough [UNVERIFIED].
- CCT "Application and database versions do not match" -> SQL Browser / port 1433 / Named Pipes -> check SQL Browser, port 1433 and Named Pipes [VERIFIED 27].
- CCT upgrade fails -> old CCT 10.2 or earlier still installed -> uninstall first [VERIFIED 26].
- CCT licence will not update -> licences are updatable only within 12 months of purchase [VERIFIED 26].
- Bulk SA-bus transfer fails -> cause not stated -> send Main Code then Application Code, one device at a time; smaller batches for wireless [VERIFIED 27].
- Controller stuck in Boot Mode -> cause not stated -> recover with a Bluetooth converter [VERIFIED 27].
- Points mapped wrong or unassigned -> after a device change or upgrade [VERIFIED 27] -> check and reassign the points in CCT [UNVERIFIED fix].
- Peer-to-peer lost after power failure -> it was set up in Commissioning mode [VERIFIED 27] -> set it up outside Commissioning mode [UNVERIFIED fix].
- Points not refreshing on controllers with more than 100 AV objects -> COV min send time -> set "Use COV Min Send Time" = False [VERIFIED 28].
- FX90 commissioning: JACE does not pick the expected modules with newer NRE software -> cause not documented [LIKELY 30].
- Doc inconsistencies: FX-PC bulletin I/O counts (PCX2711-2, PCV1832-1) and the PCA4911/PCV1930 PICS header listing PCA2513/3613 -> copy-paste errors in JCI docs [VERIFIED 2][8].
- FX80 end of sale -> FX 14.15 (Niagara 4.15) is its last long-term release [VERIFIED 13].
- CAF will not load into an MS/TP FX-PCG/PCV/PCA -> it was built or upgraded in Release Mode 10.4, which cannot be downgraded to 10.2 -> rebuild in a 10.2-compatible mode [VERIFIED 46; fix UNVERIFIED].
- FX-PCT cannot open or build F4-CGM/CVM apps -> FX-PCT has no 10.4 mode -> use CCT 13+ with an FCP licence [VERIFIED 46].
- CAF opens read-only in CCT -> different device family or release mode not upgraded -> accept CCT's upgrade prompt or switch mode [VERIFIED 44].
- Release 5.3 app will not transfer from the Release 6.0 tool -> documented exception [VERIFIED 43].
- CAFs built on Alpha/Beta CCT not upgrading -> they do not upgrade automatically to GA [VERIFIED 43][48].
- Wrong enumeration text in the field-bus engineering view -> mixed 10.x firmware on one trunk [VERIFIED 43][48].
- Firmware not transferred by CCT -> tool only sends Main/Boot Code to devices on 6.x firmware; SA-bus expansion modules may need upgrading first [VERIFIED 43].
- MS/TP bus unstable or crippled -> Max APDU set wrong, or more than 500 COVs/min on the network, or no device at fixed baud (everything at Auto) -> correct the setting, fix one device's baud [VERIFIED 41].
- Metasys: poll sees only the engine -> third parties normally see only mapper objects in the engine; routing not enabled [VERIFIED 131]. Mapped points missing -> "BACnet Integrated Objects" not Include in Object List [VERIFIED 53][54]. Instances differ from the field device -> mapped objects get new IDs; match on name [VERIFIED 58].
- Metasys: niagara-mcp override vanished -> an operator State 0/1 command (releases 9-15) or Release All (3-15) [VERIFIED 82] -> re-read and re-apply; avoid 11/13 [UNVERIFIED]. This is the main documented cause of a vanished write.
- Every point object renamed -> a domain name was set on the engine Device object -> clear it [VERIFIED 53][54].
- Devices cycling online/offline -> engine busy, missing token passes -> adjust NAE network sensitivity. Duplicate/wrong engine identity -> engine OID collides with an integrated device (VMA1930/FAC4911 listed) -> check Duplicate Device Identifiers [VERIFIED 55].
- Third-party device lost after an IP change -> OID bound to IP at startup -> restart the engine. COV stale up to 1 h after a device restart -> no Restart Notification -> Resubscription Time 300 s (Expert view). Trend Logs not discovered -> no Logging_Type (prop 197) -> add manually. Description writes / alarm acks fail -> wrong BACnet Encoding Type [VERIFIED 55].
- Engine dead after an image, archive download or patch -> database exceeds flash -> reload offline [VERIFIED 64][65]. Host name and IP changed together, only one applied -> host name, reboot, then IP [VERIFIED 64].
- Engines unpaired after a server upgrade to 13.0 -> Advanced Security set True; engine object lists and preferences lost [VERIFIED 69]. Migrated SNE "Unable to Login" / "Unable to communicate with site director" -> promote to Site Director, then demote [VERIFIED 64]. Devices missing after NAE -> SNE -> SCT silently dropped those over the SNE limit [VERIFIED 62].
- TEC3000 "Map All" aborts -> map individually; Control Off after a firmware update -> set the mode back [VERIFIED 98]. TEC3000 Color points not tagged or at other instances -> Color (BTL 30374, SW 10.3) is a later BACnet software generation than the 610-series table (BTL 24345, SW 1.0) -> read names and instances live [VERIFIED listings 114][115; difference UNCONFIRMED]. TEC3000 write at a priority has no effect or is overridden -> the bulletin's last non-priority command wins [VERIFIED 98]. Mixed firmware on a Metasys trunk is fine; only newer .caf enumerations may display wrong [VERIFIED 48].
- REST 403 -> can mean too many requests [VERIFIED 88]; also check the account is Access Type API, has accepted the terms and conditions, and the M4-APIMOCMD licence is present [VERIFIED 91][124][92]. `GET /equipment` missing on a newer server -> deprecated from 15.0 [VERIFIED 88].
- Field complaints: tool and licence lock-in ("every tweak goes back to one supplier"); not every point exposed over BACnet unless specified [LIKELY 99]. Recurring hvac-talk topics: NAE backup with new SCT, CCT licences and branch packages, NAE account lockouts (titles only) [LIKELY 100]; round 4 could not open hvac-talk, reddit or controltalk (gone), so none of this is field-confirmed. N2 integrations (one third-party source): devices discovered but points empty until data types were corrected; N2 variant (Standard N2 / N2Open / Facility Explorer) misidentified [LIKELY 106][134].
- After FX 14.14.4, polls run at half the expected rate -> NCCB-68988: poll frequencies previously set at double the desired value should be reset to the real value [VERIFIED 51]. "Event Detection Enable" on export descriptors is deprecated in 14.14.4 (NCCB-73634) [VERIFIED 51].

## Sources
1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/ | 2. FX-PC Series Programmable Controllers and Related Products Product Bulletin LIT-12011657: https://cochranesupply.com/media/assets/product/documents/Johnson/FX-PC.pdf
3. FX-PC bulletin, Communications protocols: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PC-Series-Programmable-Controllers-and-Related-Products-Product-Bulletin/PC-Series-Programmable-Controllers-and-Expansion-Modules-Family/Communications-protocols | 4. FX-PC bulletin, PCG technical specifications: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PC-Series-Programmable-Controllers-and-Related-Products-Product-Bulletin/PCG-series-technical-specifications
5. PCA3613 Installation Guide, Setting the device address: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/PCA3613-Advanced-Application-Programmable-Controller-Installation-Guide/E/Setup-and-Adjustments/Setting-the-device-address | 6. CCT Help 15.0, Device Information Screen: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Configuring-Advanced-Controller-Features/Device-Information-Screen
7. CCT Help 15.0, Network Settings Tab: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Defining-Hardware/Hardware-Definition-Tabs/Network-Settings-Tab | 8. FX-PCA4911 / FX-PCV1930 BACnet/IP PICS LIT-12013127: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement
9. Metasys System Configuration Guide 12.0, CG and CV series: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Equipment-Controllers/CG-series-and-CV-series-Equipment-Controllers | 10. BTL Listing 31519 MS-FAC: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31519_JohnsonControls_MS-FAC.pdf
11. F4-CG catalog page (title only): https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/F4-CG-General-Purpose-Application-Controller-Catalog-Page/General-Purpose-Application-Controllers-CG-Series/Features-and-benefits | 12. BTL Listing 31547 FX90: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31547_JohnsonControls_FacilityExplorerFX90.pdf
13. Introducing the FX90 Supervisory Controller LIT-12001449: https://www.cochranesupply.com/wp/wp-content/uploads/2024/03/FX90_Supervisory_Controller.pdf | 14. FX80 Product Bulletin, Technical specifications: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX80-Supervisory-Controller-Product-Bulletin/Technical-specifications
15. CCT Help 15.0, Command Priority Levels: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Input-and-Output-Objects/Command-Priority-Levels | 16. MS-FIT100 Field Inspection Tool, General Bus Information: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/MS-FIT100-0-Field-Inspection-Tool-User-Guide/System-Menu/Report-Menu/General-Bus-Information
17. Metasys System Configuration Guide 12.0, CCT: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Controller-Configuration-Tool-CCT | 18. FX-PC bulletin, Controller Configuration Tool: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PC-Series-Programmable-Controllers-and-Related-Products-Product-Bulletin/Integration-to-FX-supervisory-controllers/Controller-Configuration-Tool-CCT
19. SCT Help 13.2, Populating Existing Controller Templates with .caf Files: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-SCT-System-Configuration-Tool-Help/13.2/Facility-Menu/Rapid-Archive-Creation/Populating-Existing-Controller-Templates-with-.caf-Files | 20. CCT Help 15.0, Backup Files: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Upgrading-System-Files/Perspectives-Concepts/Backup-Files
21. CCT Help 15.0, Transfer Controller CAFs to Computer: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Working-with-the-Trunk-Utilities/Working-with-the-Trunk-Utilities-Steps/Transfer-Controller-CAFs-to-Computer | 22. CCT Help 15.0, Opening a Controller Application File: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/User-Interface/User-Interface-Steps/Opening-a-Controller-Application-File
23. FX software ordering sheet (LP-FXW): https://www.cochranesupply.com/media/assets/product/documents/Johnson/LP-FXW.pdf | 24. FX Server 14.x catalog page: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-Server-Release-14.x-Catalog-Page/14.x/FX-Server-features-and-benefits
25. FX Tools Express Software Package product bulletin (Yumpu copy): https://www.yumpu.com/en/document/view/28881544/fx-tools-express... | 26. Stromquist, CCT Installation & Upgrades: https://www.stromquist.com/blog/980/blog-jci-cct-installation-upgrade-guide
27. JCI CCT Help 13.1, Troubleshooting: Tool Functionality: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Troubleshooting/Tool-Functionality | 28. JCI CCT Help 13.1, Troubleshooting: Controller Functionality: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Troubleshooting/Controller-Functionality
29. JCI FX Modernization Guide for N2, Downloading and commissioning: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/Modernization-Guide-for-N2-Controllers-Facility-Explorer/General-differences-and-considerations/Downloading-and-commissioning | 30. r/BuildingAutomation front-page snapshots (titles/summaries only): https://reddit.zackpollard.pro/r/BuildingAutomation
31. CCT Help 13.1, Object Naming and Signal Preferences: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Setting-Preferences/Setting-Preferences-Concepts/Object-Naming-and-Signal-Preferences | 32. CCT Help 15.0, VAV Master and Subordinate Single Duct Peer References: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/VAV-Applications/Master-and-Subordinate-VAV-Box-Peer-to-Peer-Communication/VAV-Master-and-Subordinate-Single-Duct-Peer-References
33. CCT Help 15.0, VAV Master and Subordinate Dual Duct Peer References: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/VAV-Applications/Master-and-Subordinate-VAV-Box-Peer-to-Peer-Communication/VAV-Master-and-Subordinate-Dual-Duct-Peer-References | 34. CCT Help 13.1, Sensor and Setpoint Modules: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Network-Input-Modules/Sensor-and-Setpoint-Modules
35. CCT Help 13.1, VAV Application Interconnection Modules: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Network-Output-Modules/VAV-Application-Interconnection-Modules | 36. CCT Help 13.1, N2 Compatibility Network Inputs: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/N2-Compatibility-Options/N2-Compatibility-Options-Concepts/N2-Compatibility-Network-Inputs
37. N2 VMA Application Note, Examining Units in the Point Mapping Utility: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/N2-VMA-Application-Note/Replacing-a-VMA14xx-with-a-VMA1832-Controller-on-an-NAE/Examining-Units-in-the-Point-Mapping-Utility | 38. Air Handling Unit Reset Application Note LIT-12012070 (Input Attributes; Output Attributes; Application Installation): https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Air-Handling-Unit-Reset-Application-Note/Input-Attributes ; https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Air-Handling-Unit-Reset-Application-Note/Output-Attributes ; https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Air-Handling-Unit-Reset-Application-Note/Application-Installation
39. FX-PCA2513/PCA3613 PICS LIT-12013492 (Segmentation; Device object; BIBBs Annex K; Data Link Layer): https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PCA2513-and-FX-PCA3613-Protocol-Implementation-Conformance-Statement/Segmentation-Capability ; .../Standard-Object-Types-Supported/Device ; .../BACnet-Interoperability-Building-Blocks-BIBBs-Annex-K ; .../Data-Link-Layer-Options | 40. FX-PCA4911/PCV1930 PICS, Segmentation Capability and Device object: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Segmentation-Capability ; https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Standard-Object-Types-Supported/Device
41. FX MS/TP Communications Bus Technical Bulletin LIT-12011670 (2019-10-02): https://s3.us-east-2.amazonaws.com/buildingcontrolsgroup.media/downloads_1/12011670.PDF | 42. BTL Listing 24119 Facility Explorer (FX20/30/60/70): https://www.bacnetinternational.net/btl/listings/johnson controls inc./BTL_Listing_24119_JCI_FXexplorer.pdf
43. CCT Help 15.0, Release Enhancements and Compatibility: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Upgrading-System-Files/Perspectives-Concepts/Release-Enhancements-and-Compatibility | 44. CCT Help 15.0, Release Modes: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/User-Interface/User-Interface-Concepts/Release-Modes
45. CCT Help 15.0, Summary of Changes (page summary only): https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Getting-Started/Summary-of-Changes | 46. Facility Explorer CGM and CVM Equipment Controllers (F4) brochure: https://smartcontrolshvac.com/wp-content/uploads/2021/11/FX-F4.pdf
47. FX-PC Series Product Bulletin (FX-PCV1930 copy): https://cdn.lsicloud.net/gothermals/Resources/FX-PCV1930-0%20PRODUCT%20BULLETIN.pdf | 48. Metasys System Configuration Guide 12.0, Compatibility rules for CCT and field controller revisions: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Metasys-system-revision-compatibility-overview/Compatibility-rules-for-CCT-and-field-controller-revisions
49. CCT Installation Instructions 14.0 (LIT-12011529), Upgrading FX PCT release 10.2 or earlier: https://docs.johnsoncontrols.com/bas/r/Johnson-Controls/en-US/Controller-Configuration-Tool-CCT-Installation-Instructions/14.0/Upgrading-CCT-and-FX-PCT-software/Upgrading-FX-PCT-release-10.2-or-earlier-software | 50. FX Supervisory Family Software Release 14.14.2 (LIT-12001519): https://docs.johnsoncontrols.com/bas/api/khub/documents/2ArhMwsxfoTgk_IN_NrwVA/content
51. FX Supervisory Family Software Release 14.14.4 (LIT-12001569): https://docs.johnsoncontrols.com/bas/api/khub/documents/6vbCkDNgJX3keMQGUwD8Mw/content | 52. Building Controls Group, FX 14.14.4 announcement: https://buildingcontrolsgroup.com/blogs/product-updates/facility-explorer-supervisory-family-software-release-14-14-4
53. JCT Help 7.0, Engine device object attributes: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Johnson-Controls-System-Configuration-Tool-JCT-Help/7.0/Infrastructure/Engine-device-object-attributes | 54. BACnet Controller Integration Technical Bulletin LIT-1201531 R11.0 (copy): https://manualmachine.com/johnsoncontrols/bacnet/17915563-technical-bulletin
55. LIT-1201531 11.0, BACnet System Integration troubleshooting guide: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/BACnet-Controller-Integration-Technical-Bulletin/11.0/Troubleshooting/BACnet-System-Integration-troubleshooting-guide | 56. LIT-1201531 11.0, Performance considerations for third party BACnet devices: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/BACnet-Controller-Integration-Technical-Bulletin/11.0/BACnet-Controller-Integration-overview/Performance-considerations-for-third-party-BACnet-devices
57. LIT-1201531 10.1, BACnet object support: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/BACnet-Controller-Integration-Technical-Bulletin/10.1/BACnet-Controller-Integration-overview/BACnet-object-support | 58. LIT-1201531 11.0, Items in the Navigation tree on the SMP UI: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/BACnet-Controller-Integration-Technical-Bulletin/11.0/BACnet-Controller-Integration-overview/Items-in-the-Navigation-tree-on-the-SMP-UI
59. Metasys System Configuration Guide 12.0, Network Engine comparison: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Network-Engines/Network-Engine-comparison | 60. Metasys System Configuration Guide 12.0, SNE Series Network Engines: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Network-Engines/SNE-Series-Network-Engines
61. Network and IT Guidance 13.0, Supported network engine models and releases: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Network-and-IT-Guidance-Technical-Bulletin/13.0/Network-and-IT-considerations/Supported-network-engine-models-and-releases-with-security-attributes | 62. SNE Commissioning Guide 12.0, NAE to SNE migration: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SNE-Commissioning-Guide/12.0/SNE-commissioning-overview/NAE-to-SNE-migration
63. SNE Commissioning Guide 12.0, Advanced Security Enabled: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SNE-Commissioning-Guide/12.0/SNE-commissioning-overview/Advanced-Security-Enabled | 64. SNE Commissioning Guide 12.0, Troubleshooting guide: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SNE-Commissioning-Guide/12.0/Troubleshooting/Common-SNE-problems/Troubleshooting-guide
65. NAE Commissioning Guide 11.0, Troubleshooting guide and Diagnostic tab: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/NAE-Commissioning-Guide/11.0/Troubleshooting/Common-NAE-problems/Troubleshooting-guide | 66. SNE Commissioning Guide 12.0, Object name: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SNE-Commissioning-Guide/12.0/SNE-commissioning-overview/Object-name
67. Metasys System Configuration Guide 12.0, General compatibility information for customer job sites: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Metasys-system-revision-compatibility-overview/General-compatibility-information-for-customer-job-sites | 68. SCT Help 16.0, System Software Upgrades: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SCT-System-Configuration-Tool-Help/16.0/Welcome/System-Software-Upgrades
69. Metasys Server Installation and Upgrade 13.0, In Place Upgrade Considerations: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-Server-Installation-and-Upgrade-Instructions/13.0/Metasys-Server-In-Place-Upgrade/In-Place-Upgrade-Considerations | 70. SCT Installation 16.0, Upgrading from SCT 13.2 or later: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SCT-Installation-and-Upgrade-Instructions/16.0/Detailed-procedures/Upgrading-from-SCT-Release-13.2-or-later-to-Release-16.0-software
71. SCT Installation 16.0, Summary of changes: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SCT-Installation-and-Upgrade-Instructions/16.0/Summary-of-changes | 72. BTL-30512 SNE/SNC: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_30512_JohnsonControls_SNE.pdf
73. BTL-30918 F4-SNC: https://bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_30918_JohnsonControls_SNCSupervisory.pdf | 74. BTL-30072 NAE/NCE/NIE 8.1: https://bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_30072-1_Johnson_NAE-NCE-NIE-81-1.pdf
75. BTL-31410 NAE85/LCS85: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31410_JohnsonControls_NAE85.pdf | 76. BTL-30920 ADS/ADX: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_30920_JohnsonControls_ApplicationandDataServer.pdf
77. BTL-31274 CGE: https://bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31274_JohnsonControls_MetasysGeneralPurpose.pdf | 78. BTL-31276 CVM: https://bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31276_JohnsonControls__MetasysVAVBox.pdf
79. BTL-31562 CCE: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31562_JohnsonControls_MetasysCCE.pdf | 80. BTL-24540 VMA: https://bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_24540_JCI_MS-VMA.pdf
81. NAE/NCE PICS LIT-1201532 v9 (Annex A; Segmentation Capability; Standard Object Types): https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/NAE/NCE-Protocol-Implementation-Conformance-Statement/9/Annex-A-Protocol-Implementation-Conformance-Statement-Normative | 82. CCT Help 15.0, Binary Value Commands: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Binary-Value-Object/Binary-Value-Commands
83. Local Controller Display User Guide 13.0, Releasing all overrides: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Local-Controller-Display-User-Guide/13.0/Display-operation-overview/Commanding-points/Releasing-all-overrides-and-command-priorities | 84. Metasys UI Help 7.0.50, What is a command: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-UI-Help/7.0.50/Commanding-and-acting-on-alarms-and-audits/Commanding-equipment
85. DLLR Technical Bulletin LIT-12011288, How Demand Limiting Works: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/DLLR-Technical-Bulletin/6/Concepts/Demand-Limiting-Overview/How-Demand-Limiting-Works | 86. Metasys API landing and API Versions index: https://jci-metasys.github.io/api-landing/guides/all-api-versions/
87. Metasys API Version Support Matrix: https://jci-metasys.github.io/api-landing/guides/version-support-matrix/ | 88. Metasys REST API v6 OpenAPI page: https://jci-metasys.github.io/api-landing/api/v6
89. Metasys API, Guidelines for Reading Attributes: https://jci-metasys.github.io/api-landing/guides/attribute-access-guidelines/ | 90. Network and IT Guidance 13.0.50, Metasys API: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Network-and-IT-Guidance-Technical-Bulletin/13.0.50/Network-and-IT-considerations/Metasys-Application-Programming-Interface-API
91. Security Administrator System TB 12.0, API Access: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Security-Administrator-System-Technical-Bulletin/12.0/API-Access | 92. ADS/ADX Product Bulletin 14.0, Ordering information: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Application-and-Data-Server-ADS-and-Extended-Application-and-Data-Server-ADX-Product-Bulletin/14.0/Ordering-information
93. Metasys REST Client for .NET and COM Developer Guide 4.2, GUID and fully qualified references: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-REST-Client-for-.NET-and-COM-Developer-Guide/4.2/GUID-and-fully-qualified-references | 94. Modernization Guide for N2 Controllers LIT-12012005 13.0, Integration into N2 supervisor: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Modernization-Guide-for-N2-Controllers-Metasys/13.0/General-differences-and-considerations/Integration-into-N2-supervisor
95. N2 VMA Application Note, Point Mapping Utility appendix: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/N2-VMA-Application-Note/Appendix-Understanding-the-SCT-and-Online-UI-Insert-Point-Wizard-Point-Mapping-Utility | 96. CG General Purpose Application Controller Catalog Page LIT-1901086: https://cochranesupply.com/media/assets/product/documents/Johnson/CG%20Controller%20Catalog.pdf
97. M4-XPM Expansion Modules Catalog Page LIT-1901145 (German): https://docs.johnsoncontrols.com/bas/r/Metasys/de-DE/Erweiterungsmodule-der-Serie-M4-XPM-Katalogseite/Kompatibilitat | 98. TEC3000 Series Technical Bulletin LIT-12011956: https://assets.kele.com/assets/product/e3441d4743fa80cf9879bbc19878d85d5f5a6aa5/jci_tec3000_series_thermostats-_technical_bulletin.pdf
99. puniq.de, Johnson Controls Metasys: An Integrator's Honest Review: https://puniq.de/insights/johnson-controls-metasys-review | 100. hvac-talk thread titles (search results only): https://hvac-talk.com/vbb/threads/2230459-Metasys-NAE-Backup-amp-New-Style-NAE-SCT
101. SCT Pro Help 10.2, Upload vs backup: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SCT-Pro-Help/10.2/Backing-up-an-archive/What-is-the-difference-between-an-upload-and-a-backup | 102. CCT Help 13.1, N2 Mapping Tab: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/N2-Compatibility-Options/N2-Compatibility-Options-Screens/N2-Mapping-Tab
103. LIT-1201531 11.0, Exposing BACnet information: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/BACnet-Controller-Integration-Technical-Bulletin/11.0/Detailed-procedures/Exposing-BACnet-information | 104. Elipse Metasys driver, Tag Reference: https://docs.elipse.com.br/documents/en-us/driver/metasys/latest/metasys_tagreference.html
105. JCI press release, Metasys 16.0: https://www.johnsoncontrols.com/media-center/news/press-releases/2026/06/29/johnson-controls-launches-metasys-16 | 106. Chipkin KB, Metasys N2: https://docs.chipkin.com/kb/metasys-n2
107. NAE/NCE PICS v9, Device object table: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/NAE/NCE-Protocol-Implementation-Conformance-Statement/9/BACnet-Standardized-Device-Profile-Annex-L/Standard-Object-Types-Supported/Device | 108. FX-PCA4911 / PCV1930 PICS, Device table: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Standard-Object-Types-Supported/Device
109. FX-PCA2513 / PCA3613 PICS, Device table: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PCA2513-and-FX-PCA3613-Protocol-Implementation-Conformance-Statement/Standard-Object-Types-Supported/Device | 110. FX-PCA4911 / PCV1930 PICS, Segmentation Capability: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Segmentation-Capability
111. BTL-24358 MS-FEC2511 / FX-PCG2511: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_24358_JCI_FEC2511.pdf | 112. BTL-24011 MS-FAC26xx / FX-PCA26xx: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_24011_JCI_FAC26xx.pdf
113. BTL-30425 FX-PCA4911: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_30425_JohnsonContr_FX-PCA.pdf | 114. BTL-30374 TEC3000 Color: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_30374_JohnsonCon_ColorTermi.pdf
115. BTL-24345 TEC3000 610-series: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_24345_JCI_TEC.pdf | 116. BTL-31548 FX80: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31548_JohnsonControls_FacilityExplorerFX80.pdf
117. BTL-31541 FX Server: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31541_JohnsonControls_FacilityExplorerServer.pdf | 118. OAS PICS 12.0, Annex A: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Open-Application-Server-OAS-Protocol-Implementation-Conformance-Statement/12.0/Annex-A-Protocol-Implementation-Conformance-Statement-Normative
119. OAS PICS 13.0, Segmentation Capability: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Open-Application-Server-OAS-Protocol-Implementation-Conformance-Statement/13.0/Segmentation-Capability | 120. Metasys System Configuration Guide 12.0, Server comparison: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Servers/Server-comparison
121. Metasys System Configuration Guide 13.0.50, Network Engine comparison: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/13.0.50/Metasys-system/Network-Engines/Network-Engine-comparison | 122. FAC2611 Installation Guide, N2 address above 127: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/FAC2611-Advanced-Application-Field-Equipment-Controller-Installation-Guide/L/Setup-and-Adjustments/Setting-the-N2-Controller-address-to-be-greater-than-127
123. Verasys BACnet MS/TP Communications: https://webselect.johnsoncontrols.com/pdf/VAVControls/Verasys%20BACnet%20MSTP%20Communications.pdf | 124. Security Administrator System TB 12.0, Creating a user who can access the Metasys REST API: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Security-Administrator-System-Technical-Bulletin/12.0/Detailed-procedures-for-the-Metasys-UI/Creating-a-user-who-can-access-the-Metasys-REST-API
125. SCT Installation 16.0, SQL Server Software: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/SCT-Installation-and-Upgrade-Instructions/16.0/SCT-installation-and-upgrade-overview/SQL-Server-Software | 126. CISA ICSA-25-219-02 (FX80/FX90, CVE-2025-43867): https://www.cisa.gov/news-events/ics-advisories/icsa-25-219-02
127. Building Controls Group, FX 14.15.5 note (distributor): https://www.buildingcontrolsgroup.com/news-events/tridium-niagara-web-launcher-is-available-for-download/ | 128. Tenable NNM plugin 764900 (NAE model strings, third party): https://tenable.com/plugins/nnm/764900
129. Tenable NNM plugin 764897 (E-suffixed NAE model strings, third party): https://tenable.com/plugins/nnm/764897 | 130. CCT Help 13.1, Binary Output Commands: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Binary-Output-Object/Binary-Output-Commands
131. BACnet Controller Integration TB 11.0, Enabling the routing mode: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/BACnet-Controller-Integration-Technical-Bulletin/11.0/Field-Bus-Integration-object-detailed-procedures/Enabling-the-routing-mode | 132. F4-CG catalog page, CG series model information: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/F4-CG-General-Purpose-Application-Controller-Catalog-Page/General-Purpose-Application-Controllers-CG-Series/CG-series-model-information
133. TEC3000 Color Series Product Bulletin, Technical specifications: https://docs.johnsoncontrols.com/bas/r/Johnson-Controls/en-US/TEC3000-Color-Series-Thermostats-Product-Bulletin/Technical-specifications
134. Chipkin, Metasys N2 to BACnet/IP integration article (third party): https://store.chipkin.com/articles/metasys-n2-to-bacnet-ip-integration-for-a-niagara-bms
135. ITI ICS-Security-Tools, pcaps/BACnet/bacnet_test.pcap (ReadProperty acks from an NAE45, firmware 5.1): https://github.com/ITI/ICS-Security-Tools/tree/master/pcaps/BACnet
136. FX-PCA2513 / PCA3613 / PCA4911 PICS Annex A (Normative): https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Annex-A-Protocol-Implementation-Conformance-Statement-Normative
137. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
138. Controller Tool Help 15.0, Device Information screen: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Configuring-Advanced-Controller-Features/Device-Information-Screen
139. FX-PC Series Controllers PICS, LIT-12011658, issued 2015-11-15 (Solution Navigator; dealer login): https://files.hvacnavigator.com/p/12011658.pdf
140. Facility Explorer Supervisory Controller PICS, LIT-12013160, November 2023 (Solution Navigator; dealer login): file "PICS_FX Superv Ctrl Prot Implem Conform Statement_12013160_11 2023.pdf" on files.hvacnavigator.com
141. FX Supervisory Controller PICS, LIT-12011047, issued 2014-02-14 (Solution Navigator; dealer login): https://files.hvacnavigator.com/p/12011047.pdf
142. Johnson Controls, Facility Explorer Field Controller Packages 6.0.0.289 (.jcpkg, CCT device packages; Cochrane Tech Services download): device bundles and FX-PCA2611 6.2.2.6 firmware package. Read by Neil's permission; not redistributed.
143. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

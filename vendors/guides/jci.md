Johnson Controls Facility Explorer (FX). Field controllers: FX-PC family - PCG (general purpose), PCV (VAV), PCA (advanced application), PCX (expansion I/O) - configured with CCT, not with Workbench [VERIFIED 3][18]. Older Facility Explorer field controllers used FX Builder / FX CommPro N2 [VERIFIED 25].
Niagara-based supervisors: FX80 and FX90 (FX Supervisory software), with FX Server and FX Workbench as the Niagara head-end and engineering tool [VERIFIED 12][14][23][24].
Naming: the CH- prefix is the Asia-region part number and is FX-compatible [VERIFIED 2]. "Facility Explorer" has no BACnet vendor ID of its own; it sits under Johnson Controls [VERIFIED 1].
Metasys overlap: CCT is the same tool used for Metasys FEC/FAC/VMA/CG/CV; FX-PC and Metasys FEC/FAC/VMA sharing hardware is [LIKELY 2], not stated by JCI.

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
- No PICS read prints the actual Vendor_Identifier; "FX-PC reports 5" is an assumption [UNVERIFIED]. Match on vendor ID plus Vendor_Name/Model_Name strings, log the value, do not hard-fail. Whether FX80/FX90 report 36 or 5 is not documented; check at runtime [UNVERIFIED].

### FX-PC families [VERIFIED 2][3]
| Family | Role | BTL profile | Models |
|---|---|---|---|
| PCG | General purpose | B-ASC, rev 4 | FX-PCG1611-1, 1621-1 (display), 2611-0, 2621-0 (display), -ET variants |
| PCA | Advanced application | B-AAC; RTC (supercap 72 h+) | FX-PCA2611-0, 2612-1/-2, CH-PCA2513-0, CH-PCA3613-0, CH/FX-PCA4911-0 (BACnet/IP or BACnet/SC, 2 Ethernet) |
| PCV | VAV | B-ASC | FX-PCV1615/1626/1628/1630/1656-1, CH-PCV1617/1632-0, FX-PCV1826-1 (replaces VMA1440), FX-PCV1832-1 (replaces VMA1410/1415/1420), CH-PCV1930-0 (BACnet/IP) |
| PCX | Expansion I/O | MS/TP on SA bus | FX-PCX1711, 2711, 2721, 3711, 3721, 3731, 4711; CH-PCX2723, 3723, 3733 |
- FX-PCG16/26: Renesas RX631, 1 MB flash, 512 KB RAM [VERIFIED 4].
- FX-PCA4911 / FX-PCV1930 BACnet/IP PICS (app SW 10.5, FW 9.0): objects include Accumulator, AI/AO/AV, BI/BO/BV, Calendar, Device, Event Log, File, MSV, Network Port, Notification Class, Schedule, Trend Log; BIBBs include DS-COV-B, DS-COVP-B, DS-COVU-B, ReadRange, SCHED-E-B, DM-R-B [VERIFIED 8].
- Not documented: segmentation and Max APDU for FX-PC (PICS sub-page not retrieved); default device instance before commissioning.

### Supervisors
- FX90 (FX-SC9BASE-0, -0E, FX-SC9WIFI-0): BTL-31547 B-BC, FW 14.14.3, protocol rev 16; BACnet/SC Hub (NM-SCH-B, NM-SCDC-A/B); i.MX8M+ quad 1.6 GHz, 2 GB RAM, 8 GB eMMC, 8 GB microSD [VERIFIED 12]. Needs FX software 14.13.2 or later; same footprint as FX80 and takes FX80 expansion modules [VERIFIED 13].
- FX80: TI AM3352 1 GHz, 1 GB RAM, 4 GB microSD, 2x Ethernet, 2x isolated RS-485, optional RS-485/LON/RS-232 plug-ins, up to 16 remote I/O modules (256 I/O) [VERIFIED 14].

### Metasys overlap (only as the research states it)
- Metasys CG/CV series (CGM, CGE, CVM, CVE) "succeeds" FEC/FAC/VMA. CGM is MS/TP with N2 switchable; CGE/CVE are BACnet/IP and BACnet/SC [VERIFIED 9].
- MS-FAC2513-0 / MS-FAC3613-0: BTL B-AAC, FW 12.0.1.34, protocol rev 19 [VERIFIED 10].
- Facility Explorer also sells F4-CGM branded CG controllers (e.g. F4-CGM09090-0); titles only seen [LIKELY 11]. Whether F4-CG equals Metasys CGM is not confirmed.
- The FX-PC bulletin names only the PCV18 (VMA14xx replacement) as a direct hardware equivalent [VERIFIED 2].

## Addressing and MS/TP
- FC bus (MS/TP) address by 8-position DIP switch [VERIFIED 2][5].
- Valid controller MAC 4-127. 0 is reserved for the FC-bus supervisor; 1-3 for peripherals. Number sequentially from 4 with no gaps [VERIFIED 2][5].
- Switch 128 = wireless (ZFR) mode. Controllers ship with 128 ON. Leaving it ON on a wired bus can take the whole bus down [VERIFIED 5].
- N2 addresses 1-255 [VERIFIED 2].
- PCA4911 and PCV1930 on IP: three rotary switches [VERIFIED 2].
- Protocol: MS/TP is the default; PCG is software-selectable MS/TP or N2 via CCT; use CCT 13.0 or later to switch [VERIFIED 3][2].
- N2 mode loses Zone Bus, commissioning passthrough and Ethernet passthru, remote download over BACnet routing, and wireless [VERIFIED 3].
- Max Master 127 or lower; Max Info Frames applies to MS/TP only (shown in CCT) [VERIFIED 6].
- PCX expansion I/O runs MS/TP on the SA bus [VERIFIED 2]. FX-ATV7003 handheld VAV balancing tool sits on the SA bus at 9600-76.8k [VERIFIED 2].
- Device instance: set in CCT as "Instance Number (BACnet ID)" on the Network Settings tab; must be unique, including for peer-to-peer [VERIFIED 6][7].
- Not documented: baud range, bias and termination specifics for the FC bus in the research.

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

### Legacy FX Builder
- FX Tools Express = FX Builder Express (pick and configure apps from a library) plus FX CommPro N2 (download and commissioning; controller needs an N2 Open card). For older Facility Explorer controllers, not FX-PC [VERIFIED 25]. File extensions not stated.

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
- Not documented: the internal format of a `.caf`, and any CSV/Excel point-list export from CCT.
- No published standard point-name list for CCT System Selection Tree apps was retrieved; names follow JCI standard application names [VERIFIED for the method 17].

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
- For niagara-mcp (writes at priority 8 by default): a niagara-mcp write lands in JCI's operator-override slot, the same slot an operator uses, and beats scheduling at 15 and the default at 16. It sits below minimum on/off (6) and heavy equipment delay (7), so those can hold an output against it [UNVERIFIED inference from the table]. Release priority 8 when done.

## Diagnostics
CCT Device Information screen (tool-side; whether these are BACnet properties is [UNVERIFIED]) [VERIFIED 6]:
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
- MS-FIT100 bus report: Health (Bus Health Index), Devices, Idle Volts, Idle +/-, Issues, Token Loop ms, Runtime sec [VERIFIED 16].
- FX80/FX90: standard Niagara station diagnostics; see the Tridium guide.

## Web and other APIs
- FX-PC: BACnet only (MS/TP, IP, SC) or N2. No REST [VERIFIED 3].
- FX supervisors: Niagara (Fox, oBIX, web services); FX Server licence includes an oBIX client/server driver [VERIFIED 23].
- The Metasys REST API is for Metasys servers and does not apply to FX [UNVERIFIED relevance].

## Commissioning checklist
1. Install CCT: uninstall CCT 10.2 or older before upgrading; SQL Server Express needs port 1433 open; add antivirus/firewall exceptions [VERIFIED 26].
2. Back up before firmware or programming changes; there is no published firmware compatibility matrix, so check compatibility yourself [VERIFIED 26].
3. Set each controller's DIP address 4-127, sequential from 4 with no gaps, and switch 128 OFF on wired buses before power-up [VERIFIED 2][5].
4. Decide MS/TP or N2. Stay on MS/TP if you need passthrough, remote download or wireless; switching needs CCT 13.0+ [VERIFIED 3][2].
5. Build the `.caf` in CCT (System Selection Tree, then custom logic) and run it in Simulation [VERIFIED 17].
6. Set a unique Instance Number on the Network Settings tab [VERIFIED 7].
7. Download through FX80/FX90 passthrough, MAP Gateway 4.2+, or direct Ethernet. If bulk SA-bus transfers fail, send Main Code then Application Code one device at a time; send wireless transfers in smaller batches [VERIFIED 17][27].
8. Do not set up peer-to-peer in Commissioning mode; it is lost after a power failure [VERIFIED 27].
9. In Commissioning mode, validate I/O, offsets, COV and polarity; run the VAV flow test / balancer tab as needed [VERIFIED 17].
10. On controllers with more than 100 AV objects, set "Use COV Min Send Time" = False so points refresh [VERIFIED 28].
11. Check the Device Information screen: SA Bus Token Loop under 1000 ms, COV Rcv under 300/min (JCI rates under 300 as high performance), Max Master 127 or lower [VERIFIED 6].
12. Pull CAFs back to the computer with Trunk Utilities for the as-built backup [VERIFIED 21].
13. On FX90, confirm FX software is 14.13.2 or later and licences are not the October-31 demo licence [VERIFIED 13].

## Known problems
- Whole wired FC bus dead -> one controller left with DIP switch 128 ON (factory default, wireless mode) -> set 128 OFF [VERIFIED 5].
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

## Sources
1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. FX-PC Series Programmable Controllers and Related Products Product Bulletin LIT-12011657: https://cochranesupply.com/media/assets/product/documents/Johnson/FX-PC.pdf
3. FX-PC bulletin, Communications protocols: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PC-Series-Programmable-Controllers-and-Related-Products-Product-Bulletin/PC-Series-Programmable-Controllers-and-Expansion-Modules-Family/Communications-protocols
4. FX-PC bulletin, PCG technical specifications: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PC-Series-Programmable-Controllers-and-Related-Products-Product-Bulletin/PCG-series-technical-specifications
5. PCA3613 Installation Guide, Setting the device address: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/PCA3613-Advanced-Application-Programmable-Controller-Installation-Guide/E/Setup-and-Adjustments/Setting-the-device-address
6. CCT Help 15.0, Device Information Screen: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Configuring-Advanced-Controller-Features/Device-Information-Screen
7. CCT Help 15.0, Network Settings Tab: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Defining-Hardware/Hardware-Definition-Tabs/Network-Settings-Tab
8. FX-PCA4911 / FX-PCV1930 BACnet/IP PICS LIT-12013127: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement
9. Metasys System Configuration Guide 12.0, CG and CV series: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Equipment-Controllers/CG-series-and-CV-series-Equipment-Controllers
10. BTL Listing 31519 MS-FAC: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31519_JohnsonControls_MS-FAC.pdf
11. F4-CG catalog page (title only): https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/F4-CG-General-Purpose-Application-Controller-Catalog-Page/General-Purpose-Application-Controllers-CG-Series/Features-and-benefits
12. BTL Listing 31547 FX90: https://www.bacnetinternational.net/btl/listings/johnson%20controls%20inc./BTL_Listing_31547_JohnsonControls_FacilityExplorerFX90.pdf
13. Introducing the FX90 Supervisory Controller LIT-12001449: https://www.cochranesupply.com/wp/wp-content/uploads/2024/03/FX90_Supervisory_Controller.pdf
14. FX80 Product Bulletin, Technical specifications: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX80-Supervisory-Controller-Product-Bulletin/Technical-specifications
15. CCT Help 15.0, Command Priority Levels: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Input-and-Output-Objects/Command-Priority-Levels
16. MS-FIT100 Field Inspection Tool, General Bus Information: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/MS-FIT100-0-Field-Inspection-Tool-User-Guide/System-Menu/Report-Menu/General-Bus-Information
17. Metasys System Configuration Guide 12.0, CCT: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Controller-Configuration-Tool-CCT
18. FX-PC bulletin, Controller Configuration Tool: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PC-Series-Programmable-Controllers-and-Related-Products-Product-Bulletin/Integration-to-FX-supervisory-controllers/Controller-Configuration-Tool-CCT
19. SCT Help 13.2, Populating Existing Controller Templates with .caf Files: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-SCT-System-Configuration-Tool-Help/13.2/Facility-Menu/Rapid-Archive-Creation/Populating-Existing-Controller-Templates-with-.caf-Files
20. CCT Help 15.0, Backup Files: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Upgrading-System-Files/Perspectives-Concepts/Backup-Files
21. CCT Help 15.0, Transfer Controller CAFs to Computer: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Working-with-the-Trunk-Utilities/Working-with-the-Trunk-Utilities-Steps/Transfer-Controller-CAFs-to-Computer
22. CCT Help 15.0, Opening a Controller Application File: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/User-Interface/User-Interface-Steps/Opening-a-Controller-Application-File
23. FX software ordering sheet (LP-FXW): https://www.cochranesupply.com/media/assets/product/documents/Johnson/LP-FXW.pdf
24. FX Server 14.x catalog page: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-Server-Release-14.x-Catalog-Page/14.x/FX-Server-features-and-benefits
25. FX Tools Express Software Package product bulletin (Yumpu copy): https://www.yumpu.com/en/document/view/28881544/fx-tools-express...
26. Stromquist, CCT Installation & Upgrades: https://www.stromquist.com/blog/980/blog-jci-cct-installation-upgrade-guide
27. JCI CCT Help 13.1, Troubleshooting: Tool Functionality: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Troubleshooting/Tool-Functionality
28. JCI CCT Help 13.1, Troubleshooting: Controller Functionality: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Troubleshooting/Controller-Functionality
29. JCI FX Modernization Guide for N2, Downloading and commissioning: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/Modernization-Guide-for-N2-Controllers-Facility-Explorer/General-differences-and-considerations/Downloading-and-commissioning
30. r/BuildingAutomation front-page snapshots (titles/summaries only): https://reddit.zackpollard.pro/r/BuildingAutomation

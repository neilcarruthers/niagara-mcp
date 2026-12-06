Honeywell in the Niagara world. Field controllers: classic Spyder BACnet (PUB/PVB) and Spyder Micro, Stryker BACnet VAV, and the IRM-platform controllers (Optimizer/Honeywell Unitary UN-RS/RL, Honeywell VAV VAA-VA, Spyder Model 5, and in EMEA CentraLine MERLIN NX, ComfortPoint Open CPO-R, WEB-RL/RS). Niagara-based supervisors: WEBs-N4/WEBs-AX, Honeywell Optimizer Supervisor, WEB-8000 JACE, Optimizer Advanced Controller.
What "IRM" is: IRM means "integrated room management" [VERIFIED 2]. It is a controller platform (hardware plus firmware), not a separate program. You program IRM controllers inside Honeywell's Niagara 4 Workbench with the `honIrm*` modules (Irm Bacnet Device Manager, Control Manager, IRM Program wire sheets, On Board IO). Techs and trainers call that set of modules the "IRM tool" (course titles such as "Honeywell IRM Tool & Optimizer 4.14") [LIKELY 10][11]; modules verified in [9][5][6]; that "IRM tool" is only field shorthand is [UNVERIFIED].
IRM does NOT cover classic Spyder (BACnet PUB/PVB, Lon PUL/PVL) or Stryker. Those use the older Spyder Tool (`HoneywellSpyderTool` palette) and the Stryker VAV Configuration Wizard [VERIFIED 19][15].
Not documented: whether the Optimizer Advanced Controller uses any IRM parts. It runs full Niagara 4 with standard wiresheet logic [VERIFIED 12]; "no IRM inside" is [UNVERIFIED].

## Identify it on the network

### Vendor IDs (ASHRAE list) [VERIFIED 1]
| ID | Name on bacnet.org | Notes |
|---|---|---|
| 17 | Honeywell Inc. | Expected for Spyder, Stryker, IRM field controllers |
| 18 | Alerton / Honeywell | Alerton; can show up on Honeywell jobs |
| 36 | Tridium Inc. | Niagara supervisors may report 36 or the OEM ID |
| 91 | Novar Corp./Trend Control Systems Ltd. | Trend |
| 333 | Novar/Honeywell | Novar |

- No separate entry exists for Honeywell GmbH (the IRM developer) [VERIFIED 1].
- None of the PICS read print the actual Vendor_Identifier value; "field controllers report 17" is an assumption [UNVERIFIED 7][8]. Match on vendor ID and on Vendor_Name/Model_Name strings, log what you see, do not hard-fail on a mismatch. Whether WEBs/Optimizer stations report 36 or Honeywell's ID is not documented; check at runtime [UNVERIFIED].

### Classic Spyder and Spyder Micro
- Unitary PUB1012S, PUB4024S, PUB6438S, PUB6438SR; VAV PVB0000AS, PVB4022AS, PVB4024NS, PVB6436AS, PVB6438NS. `-ILC` = individually licensed controller [VERIFIED 13].
- OEM variants on the PICS: CP-UB/CP-VB (ComfortPoint), CLLY (CentraLine), CLB, -CHN [VERIFIED 7].
- B-ASC, BTL-25150, protocol rev 4 [VERIFIED 14].
- PICS: no segmentation, Max_APDU 206, no COV BIBBs, no proprietary objects, Max_Master read-only at 127. Objects: Device, Program, File, AI/AO/AV, BI/BO/BV; Spyder Micro adds MSV [VERIFIED 7][8].
- Object_Name and Object_Identifier writable only on the Device object [VERIFIED 7].
- Device instance is auto-assigned when added to a WEBStation-AX project; can be changed by hand [VERIFIED 13].

### Stryker BACnet VAV
- CVB4022AS-VAV1 (with actuator), CVB4024NS-VAV1 (no actuator); configurable, preprogrammed VAV; BTL B-ASC [VERIFIED 15].
- Fixed object map (all AVs), good for recognising the device: SpaceTempIn AV-1213, SetpointIn AV-1201, DischargeAirTempIn AV-1181, FlowTrackOut AV-1148, CfgMorningWarmupType AV-1332 and more [VERIFIED 15]. See Diagnostics for alarm objects.

### IRM platform
- BTL "IRM N4" (BTL-30468, Honeywell GmbH): B-ASC, protocol rev 14; models CLMERL/CLMERS (MERLIN NX), CPO-RL/RS, AL-RL/RS, WEB-RL6N, WEB-RS5N. RL = large housing, RS = small [VERIFIED 3].
- The ComfortPoint Open large room controller page says B-AAC rev 1.12, so listings differ by brand/version [VERIFIED 16].
- Factory device instance 4194302 on Unitary, VAV and Spyder Model 5; Niagara assigns a real one when the device is added to a station [VERIFIED 5][6][9]. Treat any device sitting at 4194302 as an uncommissioned Honeywell IRM controller [UNVERIFIED].
- IRM Workbench device type: "Irm Bacnet Device" [VERIFIED 9].
- Not documented: Max APDU, segmentation and COV support for IRM; whether object instances are fixed or tool-assigned.

### Supervisors
- WEB-8000 PICS: B-BC, protocol rev 7, segmentation TX/RX (window 10), BBMD, IP-to-MS/TP router, COV (DS-COV-A/B, DS-COVU-A/B, DS-COVP-B), no CreateObject/DeleteObject over BACnet [VERIFIED 17].
- Optimizer Advanced Controller (N-ADV-133-H / N-ADV-134-H): full Niagara 4 on Ubuntu Core, i.MX 8M Plus, BTL B-BC; marked discontinued [VERIFIED 12].

## Addressing and MS/TP

### Classic Spyder
- MAC 0-127 by DIP switch [VERIFIED 13].
- Baud 9600/19200/38400/76800 per PICS; datasheet also lists 115.2k (conflict) [VERIFIED 7][13]. Baud is set at the global controller [VERIFIED 13].
- 1/4 unit load; up to 40 per segment, fewer than 30 recommended [VERIFIED 13].
- No bias resistors in the Spyder: the JACE or router must bias the segment [VERIFIED 13].
- Wiring: Honeywell 3322/3251 cable, shield grounded at one end, 80-130 ohm terminators [VERIFIED 13].

### Stryker
- MAC 0-127 by DIP switch; avoid 0-3; 0 is the factory default - do not leave it there [VERIFIED 15].
- Baud 9.6-115.2 kbps [VERIFIED 15].

### IRM platform
| Item | Unitary UN-RS/RL [5] | VAV VAA-VA [6] | Spyder Model 5 [9] |
|---|---|---|---|
| Backbone | BACnet IP, MS/TP or T1L | IP or MS/TP | MS/TP |
| MAC | 1-126 (one place says 1-127), 7-pos DIP; avoid 1-3 | DIP | IDs from Id Range Min/Max in IrmConfig |
| Auto MAC | All DIP ON or all OFF | All DIP ON or all OFF | - |
| Max Master | 127 default | 126 | - |
| Baud | 9.6-76.8k, default 38400, auto-baud up to 4 min at power-up | default 38400 | 9600-76800, default 38400 |
| Other | IP: DHCP, falls back to 169.254.x.x | Modbus default 76800 8E1; factory reset puts Max Info Frames to 10 | Up to 64 devices per channel |
All [VERIFIED].
- EMEA IRM guide: up to 30 controllers per MS/TP channel (MAC up to 30), with limitations at 38400; master and slave controllers must run the same firmware, bootloader and application version [VERIFIED 2].
- Sub-buses: Sylk and Modbus RTU (client) on Unitary/VAV; MERLIN NX uses Modbus RTU for wall modules, I/O and VAV dampers and Sylk for TR40x/TR42x [VERIFIED 5][6][4].

## Programming workflow

### Classic Spyder (Spyder Tool, guide 31-00089-02) [VERIFIED 19]
1. Add the device under a BACnet (or LON) network.
2. Enter Engineering Mode.
3. Build the ControlProgram on the wiresheet from function blocks (Analog, Built-in, Control, Data incl. Priority Override, Logic, Math, Zone Arbitration, Pass Thru).
4. Add physical points and software points; on BACnet add Object Input/Setpoint objects.
5. Compile (offline OK, Engineering Mode only).
6. Download: Quick Download sends only setpoints, schedule, wall-module config and DST; anything else needs a Full Download. Up to 5 retries.
7. Learn Logic (upload): quick upload keeps layout if the app is in the library; otherwise full upload and the layout is lost.
- Limits: BACnet Spyder Micro 200 function blocks; BACnet Spyder Relay 200 (Lon Relay 300).
- Licensing: the "Spyder BACnet Programmable Feature" must be licensed in WEBpro/WEBStation, and the JACE must be a WEBs JACE unless the controller is `-ILC`, which works with any Niagara brand [VERIFIED 13].

### Stryker
- Configure with the WEBStation-AX VAV Configuration Wizard or the TR75 (Zio) wall module (password default 0000). No free programming [VERIFIED 15].

### IRM (honIrm modules) [VERIFIED 9][5][6]
1. Irm Bacnet Device Manager > New > "Irm Bacnet Device". Offline: enter name and serial number, match to the discovered device on site.
2. IRM Program contains Control Manager (author, memory, sync status, Modbus settings), Periodic Program and Event Program (wire sheets), On Board I/O (UIO blocks).
3. Drag BACnet points onto the wire sheet to make RefIn/RefOut blocks (device instance, object type, instance).
4. "Teach to Controller" to download (on demand or immediate); "Learn from Controller" to upload.
5. Firmware: select controller > Download Firmware > `IRMN4-IMG_Vxxxx.bin`.
- Limits: 344 KB application memory, 8 KB per folder, 36 folders (4 reserved), 100 or 150 blocks per folder (guide gives both), 2000 total. Keep usage under 70%, never over 80%.
- Pinned or hidden slots are not saved to the controller.
- Practitioner view: Optimizer programming is "mostly live" in the IRM tool, but Sylk config changes still need a full download; live debugging is very slow; a Spyder-to-IRM conversion tool "works well" [LIKELY 22].

## Tools and files
| Tool / file | What it is |
|---|---|
| `HONEYWELLSPYDERTOOL` palette | Classic Spyder tool, must be licensed [VERIFIED 19] |
| Spyder Library | Sidebar (Windows > Side Bars > Spyder Library); default `<Drive>:\Honeywell\WEBStation-N4-x.x.xx.x\lib`; folders Device(s), Application(s), SBus_WM_Config(s); export/import supported; saving an app saves its PX files [VERIFIED 19] |
| `.bog` | Custom NV types export; the library is `.bog`-based [VERIFIED 19] |
| AX to N4 library migration | Add `libbog` to `BogMigrator.extensions` in `migrator.properties`, run `n4mig -allowNonDist`; N4 4.2.36.34+, from AX 3.8.x [VERIFIED 19] |
| XIF | LON only, goes to the WEBStation-N4 XIF folder [VERIFIED 19] |
| Spyder AX guide 63-2662 | Listed in search, not read [20] |
| `honIrmAppl`, `honIrmConfig` (rt/wb), `honIrmControl` | IRM modules, each `.jar` with a `.sig`; palettes honIrmControl and honIrmAppl (standard FCU app) [VERIFIED 9] |
| `EaglehawkNX.ntpl` | IRM station template [VERIFIED 9] |
| `IRMN4-IMG_V*.bin` | IRM firmware image [VERIFIED 9] |
| WEBStation-AX VAV Configuration Wizard, TR75 Zio | Stryker configuration [VERIFIED 15] |
| RoomUp app, RoomUp Monitor, COACH NX / ARENA NX, CARE, BACnetDeviceParameters | EMEA IRM tools [VERIFIED 2] |
| Honeywell Connect Mobile (BLE) | VAV balancing on IRM VAV [VERIFIED 6] |
- Not documented: a CSV/Excel point-list export in the Spyder Tool (use Niagara's generic table export - [UNVERIFIED] for Spyder); a standalone IRM program file format (programs live in the station `.bog` - [UNVERIFIED]); the Spyder library file extension.
- Spyder Object Configuration view (Name, Type, Category, Object Instance, Update Rate, Send Heartbeat) is the closest thing to a point list [VERIFIED 19].
- Tool builds are tied to WEBs N4 versions (e.g. Spyder Tool 7.2.10 for N4 4.3) [VERIFIED 27]; Honeywell Workbench trails Vykon releases by 6-8 months [LIKELY 23].

## Priorities and overrides
- Classic Spyder: outputs have a 16-level Priority Override block; each logic command gets a "Logic Command Priority" 1-16. "Set Outputs to Auto" nulls priority 8. Quick upload also pulls Relinquish_Default for AO/BO [VERIFIED 19].
- IRM: bulk balancing and manual overrides write priority 8 [VERIFIED 2].
- Stryker: setpoint arbitration SetpointOvrIn > SetpointIn > SetpointOffsetIn > wall module; SetpointOvrIn is reserved for a workstation or network tool [VERIFIED 15].
- For niagara-mcp (writes at priority 8 by default): priority 8 is Honeywell's own manual/operator slot on both Spyder and IRM. A niagara-mcp write can be wiped by "Set Outputs to Auto" or overwritten by a balancing/manual override, and vice versa. Warn the tech, or use 9-10 for AI writes [UNVERIFIED].
- Writable over BACnet on Spyder: AO/BO Present_Value and Relinquish_Default; AV/BV Present_Value [VERIFIED 7].

## Diagnostics

### Classic Spyder
- No CPU, memory or comm diagnostic objects in the PICS [VERIFIED 7][8]. Device health = Device object status plus the Program object [UNVERIFIED].
- Fail Detect: a BACnet input alarms after 5 consecutive missed updates [VERIFIED 19]. Update Rate/Send Heartbeat default 60 s (0-3600); heartbeat timeout = value x 5 [VERIFIED 19].
- Resource Usage and Error View in the Spyder Tool [VERIFIED 19].

### Stryker
- AV_AlarmStatus, AV_AlarmH, AV_Error0..15, AV_AlarmInh0..15 (names only, no instance numbers published) [VERIFIED 15].

### IRM Unitary status LED [VERIFIED 5]
| LED | Meaning |
|---|---|
| Green solid | Normal |
| Green blink 200 ms | Firmware download |
| Green blink 2 s | Auto MAC |
| Yellow | No valid MAC |
| Red solid | Sensor or short-circuit fault |
| Red blink 200 ms | Communication error |
| Red/green/yellow cycling | No application |
- MS/TP, Modbus and T1L LEDs are also documented [VERIFIED 5]. Control Manager shows memory use and sync status [VERIFIED 9]. VAV troubleshooting: IRM Program > On Board IO, check the UIO block OutCase status [VERIFIED 6].
- No BACnet-exposed IRM diagnostic objects found.
- EMEA IRM status objects: CtrlMd, CtrlSpEffMd, BypRemTim, AirFlow, DripPan, Cond, and `*_Dsp_Prty` output-cause objects [VERIFIED 2].
- IRM standard FCU app names (useful for tagging): RmTemp, RmTempEffSp, OccClgSp 23 C, OccHtgSp 21 C, StbyClgSp 25, StbyHtgSp 19, UnOccClgSp 28, UnOccHtgSp 16, OccSch (1=Unocc, 2=Stby, 3=Occ), OccMd, FCUFanStgCmd, FCUClgCtl, FCUHtgCtl and others [VERIFIED 2].

### Supervisors
- Standard Niagara station diagnostics, not BACnet; see the Tridium guide.

## Web and other APIs
- Classic Spyder: BACnet MS/TP only (LonTalk on PUL/PVL). No other API [VERIFIED 7][13].
- IRM Unitary/VAV: Modbus RTU client only (reads meters/I/O); it is not a Modbus server, so you cannot poll it over Modbus. BLE for Honeywell Connect Mobile [VERIFIED 5][6].
- Optimizer Advanced Controller: Fox/Fox-S, Niagara drivers, Azure IoT remote device management; each RS-485 port runs Panel Bus, MS/TP, Modbus or M-Bus [VERIFIED 12].
- Supervisors: Niagara web services (oBIX etc.); see the Tridium guide.
- Honeywell API Market Place (Forge) is linked from the product site; nothing ties it to these controllers [LIKELY 21].

## Commissioning checklist
1. Identify the family: model string PUB/PVB = classic Spyder, CVB...-VAV1 = Stryker, UN-/VAA-/RL/RS or instance 4194302 = IRM [VERIFIED 13][15][3][5].
2. Classic Spyder: confirm the JACE/Workbench is WEBs-branded with the Spyder feature licensed, or that the controller is `-ILC` [VERIFIED 13].
3. Match tool build to WEBs N4 version before starting (Spyder/Stryker tools are version-tied) [VERIFIED 27].
4. Wire MS/TP with 3322/3251 cable, shield grounded one end, 80-130 ohm terminators; make sure the JACE or router biases a Spyder segment. Keep Spyder segments under 30 devices [VERIFIED 13].
5. Set MAC: Spyder 0-127; Stryker off 0 and off 0-3; IRM avoid 1-3, or use Auto MAC (all DIP ON or OFF) [VERIFIED 13][15][5].
6. IRM: allow up to 4 minutes after power-up for auto-baud before deciding a device is dead [VERIFIED 5].
7. Add each device to the station so Niagara assigns a device instance; anything still at 4194302 is not done [VERIFIED 5][9].
8. EMEA IRM master/slave pairs: confirm same firmware, bootloader and application version [VERIFIED 2].
9. Program: Spyder - compile, Full Download for logic changes; IRM - Teach to Controller; keep IRM memory under 70% [VERIFIED 19][9].
10. IRM VAV: keep pickup tubing 3 ft (1 m) or less; power the box 1 hour before zero calibration [VERIFIED 6].
11. Stryker: configure with the VAV Configuration Wizard or a TR75 (wall-module password default 0000) [VERIFIED 15].
12. Poll classic Spyders, do not rely on COV; keep ReadPropertyMultiple requests small (APDU 206, no segmentation) [VERIFIED 7].
13. Before leaving, release any priority-8 overrides you set [UNVERIFIED] and check Relinquish_Default on outputs (quick upload pulls it on Spyder AO/BO) [VERIFIED 19]; keep a program copy, since classic Spyder programs are hard to get back out [LIKELY 25].

## Known problems
- Point timeouts and high JACE CPU after adding Honeywell controllers (JACE 8000 with 78 controllers) -> poster suspected the new Honeywell controllers [LIKELY 24] -> cut poll load and keep Spyder RPMs small (no COV, APDU 206) [VERIFIED 7]; the fix itself is [UNVERIFIED].
- RPM errors or empty reads on Spyder -> no segmentation, Max APDU 206 -> split requests [VERIFIED 7].
- Values not updating via COV on Spyder -> no COV support -> poll [VERIFIED 7].
- Cannot rename Spyder objects over BACnet -> Object_Name read-only except on Device -> rename in Spyder Tool, then "Fetch Object Names" [VERIFIED 7][19].
- Spyder program upload comes back with blocks stacked -> app not in library, full Learn Logic loses layout -> keep apps in the Spyder Library; classic programs are hard to extract, so back up [LIKELY 25][VERIFIED 19].
- Old Spyder BACnet firmware restarts cycled outputs, floating actuators resynced -> firmware bug; one tech blames supply sag below ~19 V -> update firmware, check 24 VAC supply [LIKELY 26].
- Spyder will not run Honeywell logic on a non-Honeywell JACE -> not licensed -> use `-ILC` models or WEBs JACE [VERIFIED 13].
- Stryker on MAC 0 -> factory default left in place -> set a MAC outside 0-3 [VERIFIED 15].
- IRM device shows yellow LED -> no valid MAC -> set DIP or use Auto MAC [VERIFIED 5].
- IRM device at instance 4194302 / duplicate instances -> not yet added to a station, or factory reset (VAV reverts to 4194302) -> add it in Irm Bacnet Device Manager [VERIFIED 5][6].
- IRM wire-sheet values stale after a power failure -> normal refresh lag of 3-5 min -> wait before troubleshooting [VERIFIED 9].
- IRM settings missing after Teach -> pinned or hidden slots are not saved to the controller [VERIFIED 9].
- Sylk changes on Optimizer not taking effect live -> Sylk config needs a full download [LIKELY 22].
- Optimizer short of I/O -> no expansion modules; people use iSMA Modbus IO or CIPer50 (possible Honeywell licensing restriction) [LIKELY 22].
- Conflicting specs: Spyder 115.2k (datasheet vs PICS), IRM MAC 1-126 vs 1-127, IRM blocks per folder 100 vs 150 -> doc conflicts -> use the conservative value [VERIFIED 7][13][5][9].
- MERLIN NX, CPO large room controller, Optimizer Advanced Controller are marked discontinued on Honeywell sites [VERIFIED 4][12][16].

## Sources
1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. Honeywell GmbH, IRM Application Guide EN2Z-1015GE51 R0818: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/centraline-de/hbt-bms-en2z1015-ge51r0818.pdf
3. BTL Listing 30468 "IRM N4": https://www.bacnetinternational.net/btl/listings/honeywell%20international/BTL_Listing_30468_HoneywellI_IRMN4.pdf
4. Honeywell MERLIN NX room controller: https://buildings.honeywell.com/gb/en/products/by-category/control-panels/building-controls/zone-and-unitary-controllers/merlin-nx-room-controller
5. Honeywell Unitary Controller Installation Instructions 31-00614-01: https://www.cochranesupply.com/media/assets/product/documents/Honeywell/unitarycontroller-installationinstructions.pdf (also https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/installation-guides/Honeywell-Optimizer-Unitary-Controller-Installation-Instructions-31-00614.pdf)
6. Honeywell VAV Controller Installation Instructions 31-00725-01: https://cochranesupply.com/media/assets/product/documents/Honeywell/VAVinstallsheet.pdf
7. Spyder BACnet PICS v17: https://www.bacnetinternational.net/catalog/manu/honeywell%20international/SpyderBACnetPICS_v17.pdf
8. Spyder Micro BACnet PICS: https://www.bacnetinternational.net/catalog/manu/honeywell%20international/SpyderMacroBACnet_PICS_15-Mar-2016.pdf
9. Spyder Model 5 Engineering Tool User Guide 31-00282ES-01: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/31-00282ES.pdf
10. Eventbrite, Honeywell IRM Certification (TRN-IRM-ASD): https://www.eventbrite.com/e/honeywell-irm-certification-trn-irm-asd-tickets-1975612922433
11. Broudy Precision Tech Center, Honeywell IRM Tool events (snippets only): https://www.bptechcenter.com/events/technical-services-office-hours-honeywell-irm-tool-optimizer-4-14-4-04-10-25
12. Honeywell Optimizer Advanced Controller: https://buildings.honeywell.com/us/en/products/by-category/building-management/controllers/plant-and-integration-controllers/honeywell-optimizer-advanced-controller
13. Spyder BACnet Programmable Controllers datasheet 63-1328-08: https://www.cochranesupply.com/media/assets/product/documents/Honeywell/Spyder%20BACnet%20Programmable%20Controllers.pdf
14. BTL Listing 25150 Spyder: https://www.bacnetinternational.net/btl/listings/honeywell%20international/BTL_Listing_25150_Honeywell_Spyder.pdf
15. Stryker BACnet VAV System Engineering Guide 31-00105-01: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/reference-guides/31-00105.pdf
16. ComfortPoint Large Open Room Controller: https://buildings.honeywell.com/us/en/products/by-category/control-panels/building-controls/zone-and-unitary-controllers/comfortpoint-large-open-room-controller
17. Honeywell WEB-8000 PICS: https://www.bacnetinternational.net/catalog/manu/honeywell%20international/48751328_Honewell_%20WEB-8000_%20PICS.pdf
18. Optimizer Suite Architecture brochure: https://buildings.honeywell.com/content/dam/hbtbt/en/documents/downloads/BMS-FY-OptimizerSuiteArch-01-00350-r2.pdf
19. Spyder Tool for WEBs-N4 User Guide 31-00089-02: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/31-00089.pdf
20. Spyder User Guide for AX 63-2662-01 (listed, not read): https://s3.amazonaws.com/smartsupport/media/1173/165561/original/Spyder-Tool-User-Guide-for-AX-Mar-2015----63-2662-1.pdf
21. Honeywell remote room controllers category page: https://buildings.honeywell.com/ca/en/products/by-category/building-management/controllers/remote-room-controllers
22. r/BuildingAutomation "Honeywell Optimizers" (mirror): https://redlib.cypherpunktools.com/r/BuildingAutomation/comments/1k54jx6/honeywell_optimizers/
23. r/BuildingAutomation "What are your thoughts and opinions on Honeywell" (mirror): https://r.darklab.sh/r/BuildingAutomation/comments/1fuqglx/what_are_your_thoughts_and_opinions_on_honeywell
24. r/BuildingAutomation front-page snapshots (titles/summaries only): https://reddit.zackpollard.pro/r/BuildingAutomation
25. controls.fail "New guy" (Spyder learn logic/upload): https://controls.fail/viewtopic.php?p=481
26. ControlTrends, Honeywell Firmware Update for Spyder BACnet: https://controltrends.org/hvac-smart-building-controls/by-vendor/honeywell-post-by-vendor/honeywell-bacnet-spyder/08/honeywell-firmware-update-for-spyder-bacnet/
27. Cochrane Tech Services, WEBs/Spyder/Stryker tool updates: https://support.cochranetechservices.com/en/announcements/article/software-updates-honeywell-webs-3-8u2-and-4-3-4-3-spyder-and-stryker-tools

KMC Controls field guide: Conquest (BAC-5900/9000/9300, Gen5 and "A"/Gen6), FlexStat (BAC-12/13/14xxxx), SimplyVAV (BAC-8xxx), legacy BAC-58xx/70xx/73xx/74xx/A1616, and the BAC-5051E/AE MS/TP router.
All of those are field controllers. KMC's Niagara piece is KMC Converge: Niagara 4 modules pre-installed in KMC Workbench (or CONVERGE-3P on other brands) [VERIFIED 22].
KMC Commander is a separate IoT gateway plus cloud (app.kmccommander.com), not Niagara [VERIFIED 7].
Tools: KMC Connect (Windows), KMC Connect Lite (phone, NFC), BACstage (legacy), TotalControl / Design Studio (legacy front end).
Suffix decoder for Conquest: "CE" = Ethernet/BACnet IP, "C" or no suffix = MS/TP, "A" = Gen6 (e.g. BAC-9301ACE) [VERIFIED 3,16]. The router is BAC-5051E (or BAC-5051AE) [VERIFIED 24].

## Identify it on the network

- BACnet vendor ID **28 = "KMC Controls, Inc."** [VERIFIED 1]
- No proprietary object types or properties are listed in the Conquest or FlexStat PICS [VERIFIED 2,4], but KMC does use proprietary properties (KMC Connect can trend "proprietary property IDs"; Converge uses them) [VERIFIED 6,23]. Not documented: the property numbers.
- Max APDU is not stated in the readable PICS; read Max_APDU_Length_Accepted from the device [VERIFIED 2,4].

| Family | Models | Profile / revision | Data links | Tag |
|---|---|---|---|---|
| Conquest Gen5 | BAC-5900 (general), BAC-9000 (VAV), BAC-9300 (unitary); BTL-30013 lists BAC-5901C/CE, 9001/CE, 9021, 9301/C/CE, 9311/C/CE | B-AAC, rev 12 (135-2010), firmware R1.1.0.0 (tested Feb 2017) | IP + foreign device on CE only; MS/TP master 9600-115200 on C / no-suffix | [VERIFIED 2,3] |
| Conquest "A" / Gen6 | BAC-9301ACE, BAC-9311ACE (5900A/9000A/9300A also in Connect Lite) | B-AAC, 135-2010 | Two 10/100 Ethernet ports on "E", BACnet/IP, foreign device | [VERIFIED 14,16] |
| FlexStat | BAC-12xxxx, -13xxxx, -14xxxx | B-AAC, firmware R2.1.0.0, rev 4 (PICS 2012) | IP (Annex J) + foreign device, 8802-3 Ethernet, MS/TP master/slave 9600-76800, PTP | [VERIFIED 4] |
| SimplyVAV | BAC-8001 (no fan/reheat), BAC-8005 (fan + reheat, 90 s actuator), BAC-8205 (true damper position, 60 s), BAC-8007 (dual duct) | PICS and BTL 24127 exist, not read | EIA-485 up to 76.8 kbaud | [VERIFIED 17,26] |
| Legacy BACnet | BAC-58xx, 70xx, 73xx, 74xx, BAC-A1616, BAC-10000 FlexStat | Not documented | MS/TP | [VERIFIED 21,22] |
| Router | BAC-5051E / BAC-5051AE | Default instance **5051** | IP, Ethernet, one MS/TP trunk | [VERIFIED 24] |

- BTL: Conquest BTL-30013 [VERIFIED 3]; FlexStat BTL 23910 exists (not read) [VERIFIED 27]; SimplyVAV BTL 24127 (not read) [VERIFIED 26].
- Segmentation: Conquest PICS states window 7 (supported checkbox not readable) [VERIFIED 2]; FlexStat window 10 [VERIFIED 4]; Conquest "E" datasheet says segmentation supported [VERIFIED 16].
- COV: Conquest DS-COV-B, COV_Increment on AI/AO/AV/Loop [VERIFIED 2]; FlexStat DS-COV-B, Active_COV_Subscriptions on Device [VERIFIED 4].
- Objects, Conquest: Accumulator, AI, AO, AV, BI, BO, BV, Calendar, Device, Event Enrollment, File, Loop, MSV, Notification Class, Program, Schedule, Trend Log, Trend Log Multiple; most creatable/deletable except Device [VERIFIED 2]. FlexStat: similar list, none creatable or deletable [VERIFIED 4].
- BAC-93x1ACE limits: 120 AV, 80 BV, 40 MSV, 10 Programs, 10 PID loops, 2 Schedules, 1 Calendar, 20 Trend Logs, 4 TLM, 5 Notification Classes, 40 Event Enrollments [VERIFIED 16]. BAC-90x1 is similar [VERIFIED 15].

### Default device instance
- Conquest via Connect Lite: Device ID 1-4194302, name/description/location up to 16 characters each [VERIFIED 14]. "Increment IDs" bumps Device ID together with MAC or IP, so many sites end up with instance tracking MAC, but there is no fixed formula [VERIFIED 14].
- Legacy BAC-58xx/70xx/73xx/74xx: factory instance is built from the electronic model number plus part of the serial; Restore Factory puts it back [VERIFIED 21].
- BAC-5051E: 5051 [VERIFIED 24].
- Not documented: Conquest and FlexStat factory-default instance and MAC.
- Naming: BACstage object Name up to 16 characters, unique per device; Description up to 32 [VERIFIED 20].

## Addressing and MS/TP

- Max 128 devices per trunk; set Max Master to 127 or at least the highest MAC [VERIFIED 24].
- Run length 4,000 ft (1,200 m) of 18 AWG shielded twisted pair [VERIFIED 15].
- EOL switch ships OFF; turn ON only at the two physical ends [VERIFIED 13].
- BACstage-era Device fields: MAC 1-127, default baud 38400, auto baud, Max Master, APDU Timeout default 3000 ms; Max Info Frames fixed at 1 and APDU Retries at 0 [VERIFIED 20].
- Legacy controllers: 38.4 kbaud default, auto-baud at power-up; auto can be turned off in the BACstage Device dialog [VERIFIED 21].
- Not documented: Conquest and FlexStat default baud, and whether Conquest auto-bauds.
- Network layout: MS/TP normally sits behind a BAC-5051E/AE or a JACE; Commander reaches MS/TP only through a BAC-5051AE [VERIFIED 7].

### Automatic MAC addressing (legacy BAC-58xx/70xx/73xx/74xx, firmware 2.0.0.0+)
- One "anchor" at MAC 3 hands MACs 4-127 to "nomads"; MACs 0-2 are reserved for routers and the BAC-A1616 [VERIFIED 21].
- Locking is one-way, no unlock [VERIFIED 21].
- Nomads that lose power while bench programming go back to factory settings [VERIFIED 21].
- Max Master too low on any controller makes devices disappear from device lists [VERIFIED 21].

### Conquest (NFC and Ethernet)
- Configure in the box, unpowered, with KMC Connect Lite: name, instance, MAC 0-127, baud 9600-76800, Max Master 1-127, IP/BBMD/foreign device [VERIFIED 14].
- NFC on by default; Level 1 password default `0000`. Not documented: Level 2 default (separate bulletin not found) [VERIFIED 14].
- Phones without NFC (and iPhones) need the HPO-9003 BLE fob [VERIFIED 14].
- Never plug Ethernet into the yellow Room Sensor port: it powers the NetSensor and can damage the Ethernet circuit [VERIFIED 12,13].
- CE models built after May 2016 have two Ethernet ports for daisy-chaining [VERIFIED 13].

### FlexStat
- Communications menu: set ACTIVE: CONFIGURE, edit, pick the protocol, restart. Only one protocol active at a time [VERIFIED 18].
- Restore Factory does **not** reset MAC or instance, and it halts custom Control Basic [VERIFIED 18].

## Programming workflow

- Language is Control Basic, stored in Program objects (BACstage calls them "Basic Programs") [VERIFIED 20]. Up to 10 programs per Conquest unitary controller [VERIFIED 16].
- Tools: KMC Connect (Control Basic editor, app wizards, VAV balancing) [VERIFIED 5]; KMC Converge in Workbench (wizards, NetSensor/table config, offline programming, full Control Basic editor with block programming, app library deployment) [VERIFIED 22,23].
- Moving old code: TotalControl Design Studio and KMC Connect will not import BACstage .bas or .ng files directly, but you can paste the program into the editor [VERIFIED 5]. Delete line numbers when moving a .BAS to a Next Generation controller [VERIFIED 5].
- `NETSENSORSTATUS` is a Control Basic keyword (with TIME, DOW, TIMEON, TBL); return values not documented [VERIFIED 20].

### Built-in applications
- Conquest VAV (BAC-9000): pressure independent or dependent, cooling only or changeover, staged/modulating/floating/time-proportional reheat, series or parallel fan, dual duct, supply/exhaust tracking, CAV [VERIFIED 15].
- Conquest unitary (BAC-93x1): AHU, chilled beam, CAV, FCU, HPU, RTU, unit ventilator, VAV with external actuator [VERIFIED 16].
- FlexStat: AHU (incl. packaged), RTU, FCU 2/4-pipe, HPU (BAC-1xxx63CW only) [VERIFIED 19]. Not documented: FlexStat object names (application guide not fetched).
- Converge ships a standard Conquest application library and tags library [VERIFIED 22]; its object names were not published.

### SimplyVAV fixed object names [VERIFIED 17]
Upper case with spaces. Use for tagging.

| Object | Name | Object | Name |
|---|---|---|---|
| AV1 | SPACE TEMP | BV1 | NEED AHU |
| AV3 | ACT COOL STPT | BV3 | NEED MORE STATIC |
| AV22 | PRI FLOW STPT | BV12 | BALANCE MODE |
| AV24 | PRI ACTUAL FLOW | MSV1 | OCCUPIED MODE |
| AV50 | DAMPER POSITION | AI4 | PRIMARY DUCT (pressure) |

## Tools and files

| Tool | Use | Files |
|---|---|---|
| KMC Connect (Windows) | Configure, program, back up BACnet and KMDigital; OPC service; Protocol Gateway service | .bnd Conquest/BACnet backup (objects, Control Basic, sensor config); .bbk from Device Backup Manager (since 1.0.11.12); .kmd KMD backup; .tbvx Table View; .bac BACstage import; .csv trend/TLM/runtime/audit; .xml Trend Archive; .zip site backup; KMCConnectOutput.log [VERIFIED 5,6] |
| KMC Connect Lite (phone/tablet, NFC) | Unpowered Conquest config, saved templates | Template format not documented [VERIFIED 14] |
| BACstage (legacy) | Config and Control Basic | .BAC device backup; .NGB (not compatible with .BAC); BACDOC.INI; .LOG alarms; .BAS source [VERIFIED 20,5] |
| TotalControl / Design Studio | Legacy front end and programming | Not documented |
| KMC Converge (N4) | KMC BACnet module, app library, fingerprint/audit baseline, Converge GFX HTML5 graphics | Signed N4 modules, station components [VERIFIED 22,23] |
| Firmware | Conquest "E": .zip via web page (extracted from the "Over-The-Network" EXE); BAC-5051E: .zip via web page then Commit | [VERIFIED 12,24] |

- Licensing: KMC Connect needs a USB HASP key, soft key or remote licence server [VERIFIED 5]; v2 site keys work on several PCs (R1.0.16.20) [VERIFIED 6]. Turn off PC sleep/hibernate or the hardware key can be corrupted [VERIFIED 5].
- Backup/restore: drag a device into Resource Manager to make a .bnd; restore needs matching model and manufacturer and matches objects by instance; site restores do not overwrite existing files [VERIFIED 5,6].
- Points list: KMC Connect exports Table View and Trend Viewer to CSV (column layout not documented) [VERIFIED 6]. Commander has "Download CSV" in Trends, Reports, Data Explorer [VERIFIED 7].
- OPC flavour (DA vs UA) in KMC Connect: not documented [VERIFIED 5 that the service exists].
- FlexStat firmware: HTO-1104 kit; remove the WD jumper during the update [VERIFIED 18].

## Priorities and overrides

- KMC Commander defaults [VERIFIED 7]:

| Commander write | Priority |
|---|---|
| Manual write | 8 |
| Override schedule | 8 |
| Holiday schedule | 15 |
| Schedule | 16 |

- Manual Write Timeout defaults to "None"; Commander reads priority arrays every 60 min [VERIFIED 7]. KMC recommends raising schedule and holiday priorities for controlled devices [VERIFIED 7].
- BACstage and KMC Connect ask for a write priority when you change Present Value by hand [VERIFIED 20].
- Not documented: the priority Control Basic writes at.
- Conquest PICS lists Priority_Array / Relinquish_Default on AV, BV and MSV, but not on AO/BO. Read the property live before assuming it is missing [UNVERIFIED that AO/BO lack it, 2].
- What this means for niagara-mcp (default priority 8): on a Commander site, a niagara-mcp write at 8 shares the slot with Commander manual writes and override schedules, and whichever writes last wins. Check the priority array first and say who else is at 8. Commander schedules at 15/16 sit under an 8 override, so a forgotten 8 holds the point against the schedule.

## Diagnostics

### Controller LEDs (BAC-9300) [VERIFIED 13]
- Green READY: flashes about once a second.
- Amber COMM: flickers while passing the token; slows to about 1 Hz when MS/TP is not communicating.
- Ethernet LEDs: green link, amber 100BaseT.

### Device object (BACstage Device dialog) [VERIFIED 20]
- Database Revision, Local Time/Date, Version, System Status, DST Status, Last Restore Time, Segmentation Supported, Max Segments, Max APDU Length, Backup Failure Timeout, APDU Segment Timeout, UTC Offset.

### BAC-5051E router web pages [VERIFIED 24]
- Device Status: each MAC shown active, offline, unassigned, router or duplicate; Total Devices, average token cycle time, token time per device, last master MAC.
- Token Use: thresholds at 100 ms and at the APDU Timeout.
- MS/TP Metrics: TX/RX frames, data frames, TX errors, CRC errors, unexpected frames, duplicate MACs, token retries/timeouts, received tokens, poll-for-master, frame aborts, discards, reparses.
- MS/TP Capture: saves a .pcap for Wireshark, up to 1 MB.
- These are web pages only, not BACnet objects; niagara-mcp cannot read them over BACnet [UNVERIFIED whether an API exists, 24].

### KMC Commander [VERIFIED 7]
- Alarm types: Point Value, Gateway Status, Network Status, Device Status, Point Status.
- Cloud loss: yellow triangle at 5 min-1 h, red after more than 1 h.

### Wiring checks
- Multimeter: A-B about 0.2 VDC; each leg to ground 2.0-2.5 VDC [VERIFIED 28].
- AppStat: under 10 kOhm from A or B to ground means a damaged port, usually from phasing [VERIFIED 29].

## Web and other APIs

### Conquest "E" and BAC-5051E web pages
- Conquest "E": HTML5 config pages at 192.168.1.251/24, gateway 192.168.1.1, login `admin` / `admin` [VERIFIED 12,13]. No REST API documented.
- BAC-5051E: 192.168.1.252/24, `admin` / `admin` (case sensitive), BACnet UDP 47808 [VERIFIED 24].

### KMC Commander
- Hardware: Dell Edge Gateway 3002, Advantech UNO-420 (cellular Dell ships with SIM); VM CMDR-VM as .vmx/.vmdk/.vhd/.vhdx/.img [VERIFIED 7,11].
- Protocols: BACnet IP and Ethernet, MS/TP via BAC-5051AE, KMDigital via KMD-5551E, Modbus TCP from an imported register-map CSV (one Modbus TCP device per network), SNMP with MIB (161/162), Node-RED add-on or snap over SSH [VERIFIED 7,10].
- REST: KMC calls it a "RESTful web service"; api.kmccommander.com redirects (302) to `https://app.kmccommander.com/v2/api/swagger` [VERIFIED 7,8]. Endpoint paths: **not verified** (Swagger JSON not retrieved).
- Auth: KMC guide says copy your API key from Profile > API [VERIFIED 7]. A third-party Python client says requests need a JWT from email + password + licenseId [LIKELY 9]. Which applies to which API version: not documented.
- That client covers networks, devices, points (read trend, set value), alarms, trends, schedules, update logs [LIKELY 9].
- Node-RED nodes `v1Login`, `v1Parser` (Zinc to JSON for the older "BX/V1 API"), `verifyJwt`, `setUrl` [VERIFIED 10].
- Rate: KMC warns Commander "provides data at a finite rate"; limit queries. No number published [VERIFIED 10].
- MQTT device stream: claimed by a third-party integrator only [LIKELY 25].
- Licensing: annual "points of interest" licences CMDR-1YR-LIC-000100 to -010000; trends on licensed points do not count; 14-day grace, decommissioned after 60 days [VERIFIED 7,11].
- Commander BACnet source ports start at 47808 when Max Invoke ID is above 1 (default 1) [VERIFIED 7].

### KMC Connect
- OPC service and Protocol Gateway service exist [VERIFIED 5]. OPC type not documented.

## Commissioning checklist

1. Confirm the model suffix (C = MS/TP, CE = Ethernet, A = Gen6) and use KMC Connect R1.0.16.20 or later if Gen5 and Gen6 Conquest are mixed [VERIFIED 3,6,16].
2. Conquest: set name, instance, MAC, baud and Max Master in the box with Connect Lite over NFC (HPO-9003 fob for phones without NFC) [VERIFIED 14,31].
3. Legacy auto-addressing: set the anchor at MAC 3, keep 0-2 for routers/BAC-A1616, and only lock when the trunk is final (no unlock) [VERIFIED 21].
4. Set Max Master to 127 or at least the highest MAC on every device; keep the trunk to 128 devices and 4,000 ft of 18 AWG shielded pair [VERIFIED 15,24].
5. EOL ON at the two physical ends only [VERIFIED 13].
6. Meter the trunk before power-up blame: A-B about 0.2 VDC, each leg to ground 2.0-2.5 VDC; under 10 kOhm A/B-to-ground on an AppStat means a damaged port [VERIFIED 28,29].
7. Ethernet Conquest: cable into the Ethernet port, never the yellow Room Sensor port; browse 192.168.1.251, log in `admin`/`admin`, set IP/BBMD [VERIFIED 12,13].
8. Router: browse 192.168.1.252 (`admin`/`admin`), check Device Status for duplicate or offline MACs and Token Use against 100 ms; save an MS/TP capture if in doubt [VERIFIED 24].
9. Check LEDs: READY about 1 Hz, COMM flickering (slow 1 Hz = not on the token) [VERIFIED 13].
10. Make a .bnd backup per controller in KMC Connect (or a scheduled .bbk) after programming [VERIFIED 5,6].
11. Commander sites: review write priorities (manual 8, schedule 16, holiday 15) and raise schedule/holiday priority where KMC recommends [VERIFIED 7,30].
12. Before handover, read Priority_Array on commandable points and clear leftover priority-8 writes; Commander manual writes and override schedules share priority 8 [VERIFIED 7,30]. Priority-array polling in Commander defaults to 60 min and 0 turns it off [VERIFIED 30].

## Known problems

- Devices missing from device lists -> Max Master below the highest MAC on some controller -> set Max Master to 127 or the highest MAC everywhere [VERIFIED 21,24].
- Gen6 Conquest not handled cleanly -> KMC Connect older than R1.0.16.20 -> upgrade Connect [VERIFIED 6].
- Nomad controller back at factory settings -> lost power while bench programming before lock -> re-address and lock once on the trunk [VERIFIED 21].
- Ethernet Conquest dead after cabling -> Ethernet plugged into the yellow Room Sensor port -> use the Ethernet port; damage is possible [VERIFIED 12,13].
- FlexStat custom program stopped after a reset -> Restore Factory halts custom Control Basic (MAC and instance stay) -> reload the program [VERIFIED 18].
- KMC Connect licence key corrupted -> PC slept or hibernated -> disable sleep and hibernate on the programming PC [VERIFIED 5].
- AppStat off the trunk, port reads under 10 kOhm to ground -> port damaged, usually from phasing -> fix phasing, replace the unit [VERIFIED 29].
- Override does not stick or gets overwritten -> Commander manual writes and override schedules also use priority 8 -> check the priority array and agree on priorities with the Commander owner [VERIFIED 7,30].
- Extra UDP source ports seen from Commander -> Max Invoke ID above 1 -> expected behaviour; allow for it in firewall rules [VERIFIED 7,30; fix UNVERIFIED].
- Scheduled backups, firmware upgrades and discovery have needed fixes in KMC Connect releases -> stay on the current release; note .bbk vs .bnd backup types [VERIFIED 6].
- Converge does not configure the field controllers for you; KMC tools reportedly lock when the JACE SMA lapses; a "six programs" limit; BAC-5051 MS/TP port and mini-USB failures -> single practitioner reports; confirm with KMC. The "six programs" claim conflicts with the 10 programs on BAC-93x1ACE [LIKELY 32; VERIFIED 16 for 10].
- "Niagara compatibility mode" on Conquest firmware R1.2.0.9+ (Connect 1.0.10.4+) -> what it changes is not documented [VERIFIED 6 that it exists].
- KMD PID "Repeats" capped at 455 min (legacy KMD only) [VERIFIED 6].

## Sources

1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. KMC Conquest PICS Rev B: https://www.bacnetinternational.net/catalog/manu/kmc%20controls/PICS_KMC_Conquest_Controllers_Combined_Rev_B.pdf
3. BTL Listing 30013, KMC Conquest: https://www.bacnetinternational.net/btl/listings/kmc%20controls/BTL_Listing_30013_KMCControl_ConquestAd.pdf
4. FlexStat PICS 91401901C: https://www.bacnetinternational.net/catalog/manu/kmc%20controls/PICS_BAC-12xxxx-13xxxx-14xxxx_FlexStat_91401901C.pdf
5. KMC Connect Installation and Reference Rev N: https://kmccontrols.com/wp-content/uploads/2024/05/SOFTWARE_MANUAL_KMC_Connect_InstallationAndReference_RevN.pdf
6. KMC Connect Release Notes TB151027 Rev O: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/TECHNICAL_BULLETIN_TB151027_KMC_ConnectReleaseNotes_RevO.pdf
7. KMC Commander Software Application Guide AG231019F: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/AG_KMC_Commander_Software_AG231019F.pdf
8. KMC Commander API docs (redirects to Swagger UI): https://api.kmccommander.com
9. commanderiot Python client (third party): https://github.com/HawkenIndustries/pycommander/
10. KMC Commander Node-RED Add-On AG180824D: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/AG_Commander_Node-RED_Add-On_AG180824D.pdf
11. KMC Commander Virtual Machine datasheet 86203515B: https://kmccontrols.com/wp-content/uploads/kmc_documents/DS_KMC_Commander_Virtual_Machine_86203515B.pdf
12. Conquest Ethernet Config Pages AG160602F: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/AG_Conquest_Ethernet_Config_Pages_AG160602F.pdf
13. BAC-9300 Installation Guide 92501902J: https://www.KMCcontrols.com/wp-content/uploads/kmc_documents/IO_BAC-9300_92501902J.pdf
14. KMC Connect Lite IO 91001912M: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/IO_ConnectLite_91001912M.pdf
15. BAC-9000 Series datasheet 92103501T: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/DS_BAC-90x1_92103501T.pdf
16. BAC-93x1ACE datasheet: https://kmccontrols.com/wp-content/uploads/kmc_documents/DS_BAC-93x1ACE.pdf
17. SimplyVAV Application and Installation Guide Rev N: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/APPLICATION-AND-INSTALLATION-GUIDE-SimplyVAV-Controllers-Rev-N.pdf
18. FlexStat Operation Guide 91301902U: https://www.KMCcontrols.com/wp-content/uploads/kmc_documents/OG_FlexStat_91301902U.pdf
19. FlexStat BAC-12xxxx manual (manuals.plus): https://manuals.plus/kmc-controls/bac-12xxxx-flexstat-controllers-sensors-manual
20. Reference to BACstage 90201963 Rev M: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/ReferenceToBACstage_90201963RevM.pdf
21. MS/TP Automatic MAC Addressing Installation Guide: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/INSTALLATION_GUIDE_InstallationInstructionsForFMSTPautomaticMACaddressing.pdf
22. KMC Converge datasheet 91003519A: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/DS_KMC_Converge_91003519A.pdf
23. KMC blog, Converge: https://www.kmccontrols.com/blog/kmc-and-niagara-programming-join-together-in-kmc-converge/
24. BAC-5051E Application Guide Rev N: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/AG_BAC-5051E_RevN.pdf
25. Rayven KMC Commander integration page (secondary): https://www.rayven.io/solutions/data-integration-platform/bms-integration/kmc-commander-integration
26. SimplyVAV PICS / BTL 24127 (not read): https://www.bacnetinternational.net/catalog/manu/kmc%20controls/PIC_SimplyVAV_BAC-8xxx_RevA.pdf ; https://www.bacnetinternational.net/btl/listings/kmc%20controls/BTL_Listing_24127_KMC_SimplyVAV.pdf
27. FlexStat BTL listing 23910 (not read): https://www.bacnetinternational.net/btl/listings/kmc%20controls/0pq87h-BTL_Listing_23910_KMC_Flexstat.pdf
28. KMC, Guide for Troubleshooting MSTP Network w/ Multimeter: https://www.KMCcontrols.com/wp-content/uploads/kmc_documents/Guide-for-Troubleshooting-MSTP-Network-w-Multimeter_5-18.pdf
29. KMC TB210331A AppStat Network Comm Diag: https://www.KMCControls.com/wp-content/uploads/kmc_documents/TB210331A_AppStat-Network-Comm-Diag.pdf
30. KMC Commander, Protocol Settings: https://docs.kmccommander.com/Content/Settings/Protocol-Settings.htm
31. KMC blog, Introducing KMC Connect Lite: https://www.kmccontrols.com/blog/introducing-kmc-connect-lite/
32. r/BuildingAutomation "KMC with Niagra opinions" (mirror copy, practitioner): https://lr.in.psf.lt/r/BuildingAutomation/comments/1hddh7w/kmc_with_niagra_opinions

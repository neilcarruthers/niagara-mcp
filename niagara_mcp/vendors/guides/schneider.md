Schneider Electric field guide: EcoStruxure Building Operation (EBO, formerly StruxureWare / SmartStruxure Building Operation, "SBO") Enterprise Server, Edge Server and AS-P / AS-B automation servers; SpaceLogic IP controllers MP-C, MP-V, RP-C and IP-IO; Continuum b3 / bCX (Andover lineage) and i2; EcoStruxure Building Expert (MPM); SpaceLogic touchscreen room controllers (SXWTRCn500, ex-Viconics); SE8000 room controllers and legacy I/A Series MNB controllers (thin coverage).
None of these is Niagara-based. The EBO Enterprise Server and Edge Server are Schneider's own supervisors; AS-P / AS-B are automation servers that also route BACnet; MP/RP/IP-IO, b3 and the room controllers are field devices.
Names: "Andover", "Continuum", "TAC", "StruxureWare", "SmartStruxure" and "EBO" are all this vendor. i2 is Infinet, not BACnet [VERIFIED 27,47]. No product named "MP-SC" appears in Schneider's 2026 MP-C Pro and RP-C Pro specifications [VERIFIED 42,50], so niagara-mcp no longer has an MP-SC line.
Not covered (no model string to match): SE7000 series and Viconics-branded thermostats (vendor ID 140 "Viconics Electronics, Inc." is not claimed, see below); EasyLogic controllers; TM168BACS (legacy, PICS prints the name "Schneider Electric" and no ID [VERIFIED 65]); Xenta 913, a gateway that is "not a native BACnet device" [VERIFIED 56]; TAC Vista.

## Identify it on the network

- ASHRAE vendor IDs [VERIFIED 1]: **10 = "Schneider Electric"** (formerly "Tour Andover Controls Corporation" [VERIFIED 2, a copy of the 2009 ASHRAE list]), **11 = "TAC"**, **19 = "TAC AB"**, **335 = "Schneider Electric"**. Not ours: 378 Schneider Elektronik GmbH (probably unrelated [UNVERIFIED]), 189/203 Schneider-Toshiba drives, 238 Square D, 133 Veris [VERIFIED 1].
- Every Schneider device document read prints **vendor ID 10**: EBO ES / AS-P / AS-B / Edge Server CS (PICS PP-v1.8, Jan 2024) [VERIFIED 3]; MP-C, MP-V, RP-C [VERIFIED 4,5]; Continuum b3xxx (2013) [VERIFIED 7]. No document shows a product reporting 11, 19 or 335 [UNVERIFIED]; the Xenta 913 has no BACnet identity of its own [VERIFIED 56]. niagara-mcp claims 10, 11, 19, 335.
- **Vendor ID 140 = "Viconics Electronics, Inc."** [VERIFIED 1] is the lineage of the SXWTRC and SE8000 room controllers, but the SXWTRC integration guide prints no vendor ID or name [VERIFIED 28], so which ID those devices report is [UNVERIFIED]. niagara-mcp does **not** claim 140: an SXWTRC or SE8000 reporting 140 is still found by its model name.
- EBO servers: the PICS gives Firmware_Revision "6.0.1" for EBO 6.0.1 and Application_Software_Version "N/A" [VERIFIED 3]; BTL listings show 7.1.2 and the four-part 7.1.2.128 [VERIFIED 48,49]. niagara-mcp's EBO version rules read the firmware revision; no live read-back confirms it [UNVERIFIED]. The BTL listings name the server models only "ES" and "CS", so a server's Model_Name may not match the "Enterprise Server" / "Edge Server" pattern [UNVERIFIED].
- Device object proprietary property **517 = Infinity path** (EBO, MP/RP and b3) and 515 = Serial_Number (from the MAC) [VERIFIED 3,4,7]. A Device object that answers property 517 is a strong EBO/Continuum marker.
- Seen in a plugfest EPICS file (Steve Karg library, tac-plugfest-epics.txt [67]; a text listing of the property values a TAC device answered with, not a live read by niagara-mcp): a Continuum **b3810** with vendor ID 10, Vendor_Name `TAC`, Model_Name `b3810`, Firmware_Revision `Bootloader 4.400032`, Application_Software_Version `Firmware 4.400032`, Max APDU 478, segmented both ways. So `b3810` is a literal Model_Name (the `b3` line matches it), the version is in **Application_Software_Version prefixed `Firmware `**, and Firmware_Revision holds the bootloader build, also prefixed. The same file lists a Continuum CyberStation workstation: vendor ID 10, Vendor_Name `TAC`, Model_Name `Continuum Cyberstation`, Firmware_Revision and Application_Software_Version both `1.74.0.20060929`, Max APDU 1350, segmented both ways. Neither has a version rule today; the b3 PICS value `4.5` (2013) and the EPICS `4.400032` are on different scales, so do not write a b3 rule against one from the other [VERIFIED as listed 67].
- Internet-scan banners (Shodan's product facet [VERIFIED 68, internet-scan banners]) show `AS-P` as a Model_Name, so an EBO AS-P reports its bare catalogue code. The PICS suffix variants (AS-P-NL, AS-P-S ...) were not in the facet.
- Not documented: exact Model_Name strings for ES, AS-B, MP-C, RP-C, MNB, SE8000. Detection patterns are built from catalogue numbers.
- Max_APDU: not printed in any Schneider PICS read (SXWTRC: 480 [VERIFIED 28]). Read Max_APDU_Length_Accepted (property 62) from the device.

### PICS / BTL summary
| Family | Document | Profile / rev | Segmentation | COV | Tag |
|---|---|---|---|---|---|
| EBO ES, AS-P, AS-B, Edge Server CS | PICS PP-v1.8 (Jan 2024), fw 6.0.1 | B-BC, rev 16 | T/R, **window 1** | COV-A/B, COVP-B | [VERIFIED 3] |
| MP-C / MP-V | PICS July 2018, fw 1.0 | B-AAC, rev 12, BACnet/IP only | T/R, window 1 | COV-A/B | [VERIFIED 4] |
| MP / RP-C | PICS April 2019, fw 2.0 | B-AAC, rev 14, BACnet/IP only | T/R, window 1 | COV-A/B | [VERIFIED 5] |
| SpaceLogic MP/RP/IP-IO | BTL 31193, fw 6.00.02.00042 (Mar 2024) | B-AAC + B-GW, rev 24 | not listed | COV-A/B, COVU-B | [VERIFIED 6] |
| Continuum b3xxx | PICS 2013, fw 4.5 | B-AAC, rev 6 | T/R, window 1 | COV-A/B | [VERIFIED 7] |
| EBO ES, AS-B, AS-P, AS-P-3, AS-P-L-3, CS | BTL 31545, fw 7.1.2.128 (Apr 2026) | B-BC, B-RTR, B-SCHUB, B-GW, rev 19; adds Network Port object | not listed | — | [VERIFIED 48] |
| EBO ES, AS-P-3, CS | BTL 31591, fw 7.1.2 | B-AWS | not listed | — | [VERIFIED 49] |
| SXWTRCn500 | Integration Guide 998-23139901-1 (2024) | — | **none**, Max APDU 480 | — | [VERIFIED 28] |

### EBO servers (AS-P, AS-B, ES, Edge Server)
- Models in the PICS: AS-B-24/24H/24-P/24H-P/36/36H/36-P/36-H-P; AS-P, AS-P-NL, AS-P-NL-S, AS-P-S, AS-P-NLS-SMK, AS-P-SBA [VERIFIED 3].
- Data links: BACnet/IP router; MS/TP master and router (AS only) at 9.6/19.2/38.4/76.8k; BACnet/SC node and hub; BBMD, FD [VERIFIED 3].
- Objects: AI, AO, AV, BI, BO, BV, Calendar, Device, Event Enrollment, File, Integer Value, Loop, MI, MO, MV, Notification Class, Schedule, Trend Log; value, schedule, calendar, loop and trend objects are creatable [VERIFIED 3]. Schedule proprietary properties 512-522 (previous/next/following transitions for Optimum Start-Stop) [VERIFIED 3].
- Limits: instance 1-4194302; object name up to 254 characters; description 1000; MV up to 4096 states [VERIFIED 3].
- EBO does not support BACnet Life Safety objects (seen reading a Siemens Cerberus panel from an AS-P) [LIKELY 64].
- An ES or AS becomes a BACnet device only when a **BACnet Interface** is added; the Instance ID is auto-generated or manual. Read it at BACnet Interface > Advanced > Object ID [VERIFIED 9].

### SpaceLogic MP / RP / IP-IO
- MP PICS models: MP-C-15A/18A/18B/24A/36A, MP-V4/V7/V9 [VERIFIED 4]. BTL 31193 covers MP-C, MP-V-7A/9A, IP-IO-DI10/UIO10/UIO5DOFA4, RP-C-12A/B/C, RP-C-16A/B/C, RP-V-4A/5A (each also -BAA) and adds MS/TP master 9600-76800 and BACnet/SC [VERIFIED 6]. 2026 specs: MP-C Pro (MP-C-15A/18A/18B/24A/36A, -BAA, -SMK) names BACnet/IP and BACnet/SC but no MS/TP [VERIFIED 42]; RP-C Pro (RP-C-16B-F-24V-SF, RP-C-16B-F-230V-SF) wants firmware 7.01.02 or later, signed firmware only [VERIFIED 50].
- Proprietary object types 128 Script Function, 129 IP Network Settings, 130 Room Unit, 131 Room Unit Display, 132 VAV Object, 133 Flow Balance Data, 134 Settings [VERIFIED 4,5].
- Proprietary properties: Device 517 (Infinity path), 1639 (MPX serial); MPX 1706-1860; AI 1600 (channel), 1624 (autoconversion) [VERIFIED 4].
- **Instances: user objects 10-64,000; built-in objects 64,001-65,535.** Object_Name max **32 bytes**, no leading space. MI/MO 3 states, MV 32 [VERIFIED 4,5].

### Continuum b3 / bCX
- Hardware names seen: b3xxx, bCX4040, bCX4000, bCX1-CR [VERIFIED 30,57].
- Object types include Command and Program plus standard I/O, value, schedule, calendar and trend types; "all other objects 1 to 200" instance range [VERIFIED 7].

### Building Expert (MPM) and touchscreen room controllers
- Building Expert Managers each need a unique device instance [VERIFIED 40].
- SXWTRCn500: BACnet MS/TP with Lua programming objects; no segmentation, Max APDU 480 [VERIFIED 28].
- SE8000 series: default device instance = model number + COM address (SE8300A5B00 at COM 57 = 83057, so COM 1-127 gives 83xxx); a CommB address must be set by hand [VERIFIED 63]. No SE8000 PICS was read; niagara-mcp matches `SE8xxx` catalogue numbers only.

### I/A Series MNB (legacy)
- MNB-V1, MNB-V2, MNB-70, MNB-300, MNB-1000: MS/TP controllers engineered with WorkPlace Tech [VERIFIED 61,62]. No MNB PICS was read: vendor ID, Model_Name and segmentation are Not documented; niagara-mcp matches the catalogue names.

## Addressing and MS/TP

- AS MS/TP port: 1/4 unit load, 47 kOhm bias, 9.6-76.8k [VERIFIED 3].
- b3: MS/TP master 9600-76.8k; `Max_Info_Frames` limited to 1-127 [VERIFIED 7].
- **MAC 0**: bCX Comm2 defaults to MAC 0 (range 0-127) and b3 devices cannot work at MAC 0; Schneider's advice is to keep the bCX at 0 and move any third-party device off 0 [VERIFIED 57]. The AS also uses MAC 0; SE8000 MACs are valid 1-127 [VERIFIED 63].
- A new b3 ships with no valid MS/TP MAC and must be learned by Continuum or EBO; configuring a new b3 from a third-party BACnet system is not supported [VERIFIED 58]. Changing a b3 device ID needs a RoamIO2 and the BACnet Service Tool, with the b3 unplugged from the trunk [VERIFIED 59].
- bCX / b3 across IP subnets: "Each separate subnet requires a single BBMD" [VERIFIED 60].
- RP-C Pro MS/TP goes through an RJ45 adapter (76800 max) and needs EBO 4.0.2 or later; BACnet/SC on MP-C / RP-C Pro needs EBO 6.0.1 or later [VERIFIED 42,50].
- MP-C: "-M" models (MP-C-24A-M, MP-C-36A-M) are MS/TP only. Dual Ethernet ports. Com A RS-485 (RJ45) is either a sensor bus (up to 4 SpaceLogic sensors, 61 m) or Modbus RTU (up to 20 devices, 1,000 registers). BACnet/IP default port 47808 [VERIFIED 25,42].
- MP/RP factory reset returns to **AutoIP + DHCP**; the BACnet ID is generally kept. IP changes need a warm start from the hosting server [VERIFIED 24].
- Building Expert: BACnet/Ethernet is the default; switch to BACnet/IP (UDP 47808) if needed [VERIFIED 40].
- SXWTRCn500: `COM Address` AV10 default **254** (range 0-254); baud MV8 default **Auto** (9600-115200); Max Master default 127 (0-127) [VERIFIED 28].
- Not documented: AS-P/AS-B default MAC, EOL arrangement and b3 default baud.

## Programming workflow

### EBO (AS-P, AS-B, ES)
- Engineering in WorkStation / WebStation; programming and graphics editing need the Editors licence SXWSWEDIT00001 on the included client licences [VERIFIED 46].
- Two languages: **Script** (successor of Continuum Plain English) and **Function Block** (not interchangeable with TAC Menta; Menta import has limits) [VERIFIED 37,38].
- Plain English imported into Script: remove the dump header/footer and **apply bindings**; not every PE command exists. Missing bindings make Script on b3/i2 behave wrongly ("Invalid Compilation") [VERIFIED 37,39].
- Upgrade paths [VERIFIED 34,35]: SBO 1.9+ goes straight to EBO 3.2; SBO 1.5-1.7 via 2.0; SBO 1.8 via 3.1; 1.8.1 and older must be upgraded sequentially; 3.2+ does **not** support the classic AS (modernise to AS-P). 1.4.0.4020 and 1.5 are not runtime compatible (mixed ES/AS versions do not share alarms).
- Device ID of an ES / AS-P / AS-B can be changed from EBO 3.2.3 (not 3.3) [VERIFIED 9].
- Duplicate BACnet device names block discovery; from 1.8.1 they go to "Unconfigured devices" with an alarm [VERIFIED 11].
- Object names in b3 and EBO-hosted b3: max 16 characters, first alphabetic, then alphanumeric, `_` or `.` per the PICS; the KB says letters, digits and underscore only. ES/AS objects have no such limit [VERIFIED 7,12].

### SpaceLogic IP controllers (MP/RP/IP-IO)
- Commissioned with Building Commission (formerly eCommission): IP changes and firmware [VERIFIED 24,26,42].
- **Rehosting** to another server can lose scripts and function blocks held outside the device: export and import instead [VERIFIED 24].
- A second EBO server can only BACnet-host the device and sees only the standard BACnet Applications folder [VERIFIED 24].
- RP-C is supported only from EBO 3.0. Device firmware vs EBO release is a per-release table published as an image [VERIFIED 26].
- EasyLogic hosted as third-party MS/TP does not convert automatically to native EBO: delete and re-host; programming may be lost [VERIFIED 27].

### Continuum b3
- Replacing a b3: enter the new serial in Continuum, reload, Backup to Flash, "Send to Database". Flush used b3s first: a stale flash backup can disrupt the MS/TP network [VERIFIED 29].
- b3s cannot create I/O or programs dynamically [VERIFIED 58].

### I/A Series MNB
- MNB firmware is upgraded with WorkPlace Tech, separately from EBO, so the version EBO shows can be stale: refresh it with Upload Configuration, never Download [VERIFIED 61].

### Standard application point names
- MP/RP built-in objects live at instances 64,001-65,535, but their names are not published [VERIFIED 4]. Not documented: RP-C default application names.
- No default EBO object list exists; AS/ES points are engineered.

#### SpaceLogic touchscreen room controller SXWTRCn500 [VERIFIED 28]
| Name | Object | Meaning |
|---|---|---|
| Room Temperature | AV100 | zone temperature |
| Outdoor Temperature | AV101 | |
| Supply Temperature | AV102 | |
| Room Humidity | AV103 | |
| CO2 Level | AV106 | |
| Occupied Heat Setpoint | AV39 | default 72 F |
| Occupied Cool Setpoint | AV40 | default 75 F |
| COM Address | AV10 | MS/TP MAC, default 254 |
| Occupancy Command | MV10 | writable |
| Effective Occupancy | MSI33 | resulting state |
| System Mode | MV16 | |
| Fan Mode | MV17 | |
| PI Heating Demand | AO21 | % |
| PI Cooling Demand | AO22 | % |
| Application | MV119 | model-dependent enumeration |
| BACnet Baud Rate | MV8 | default Auto |

- niagara-mcp maps the temperature, humidity, CO2, occupied setpoint and occupancy names above when a SXWTRC model is detected. Supply Temperature is read as discharge air temperature [UNVERIFIED interpretation].

## Tools and files

| Tool | Use | Tag |
|---|---|---|
| WorkStation / WebStation | EBO engineering and operation; Editors licence SXWSWEDIT00001 for programming/graphics | [VERIFIED 46] |
| Script editor / Function Block editor | AS/ES programs | [VERIFIED 37,38] |
| Building Commission (ex eCommission) | SpaceLogic IP controllers: commissioning, IP, firmware (mobile and PC) | [VERIFIED 24,26,42] |
| Device Administrator | AS firmware upgrade; USB from 3.2.1 uses IP-over-USB and **needs IPv6** on the PC | [VERIFIED 36] |
| Backups `.xbk` | restore needs the **exact same version including hotfixes**; the server name is part of the backup | [VERIFIED 31,32] |
| XML export / import | editing exported XML is unsupported (little error checking on import) | [VERIFIED 33] |

- Not documented: any CSV/Excel points-list export.

## Priorities and overrides

niagara-mcp writes at priority 8 by default. On EBO that is the WorkStation **Force** level.

| Writer | Priority | Tag |
|---|---|---|
| EBO write to a BACnet object value | **16** (default from EBO 1.4) | [VERIFIED 13,14] |
| EBO WorkStation Force of a BACnet object (operator override) | **8** (Manual Operator) | [VERIFIED 13] |
| Script programs created in b3 | **10** | [VERIFIED 13] |
| Continuum CyberStation, operator change from graphics | **8** (workstation default) | [VERIFIED 55] |
| Continuum Plain English / CyberStation program (Infinity-path write) | 10 | [VERIFIED 16,55] |
| Continuum schedule | 16 (default) | [VERIFIED 54] |
| Continuum WriteProperty without a priority | 16 | [VERIFIED 16] |
| SXWTRC: any writer at 1-3 | stored in **EEPROM**; 4-16 are RAM; "17" is the relinquish default | [VERIFIED 28] |
| Building Expert monitor | **10**; 8 on Managers upgraded from firmware 2.3.x or older; per-point priority from 2.4.x | [VERIFIED 40] |

- Defaults are set in the ES **Interface Manager** (System/Interface Manager/BACnet) and inherited by every AS [VERIFIED 13,15].
- Binding a schedule at 16 "can interfere with simple manual overrides" [VERIFIED 15].
- On MPX/RPC, once a binding uses "Transfer Value to", priority bindings are blocked [VERIFIED 15].
- Scope: the EBO rows are the priorities EBO uses when it writes to BACnet objects. How an object hosted in an AS or ES arbitrates writes from an outside client is Not documented [13].
- Continuum: because graphics write at 8 and Plain English at 10, an operator value holds until it is relinquished; Schneider's fix is to set the Workstation BACnet command priorities to 10 [VERIFIED 55]. A schedule at 16 cannot beat a manual command at a higher priority [VERIFIED 54].
- No Schneider document names a slot for third-party overrides. Lower numbers win, so a write at 11-16 does not take effect while a Script or Plain English program at 10 drives the point. Schneider's advice is one scheme for the whole site, kept identical across systems [VERIFIED 13,14,15].
- SXWTRC: never write repeatedly at priorities 1-3 (EEPROM wear). niagara-mcp shows this warning on every proposed override for a detected SXWTRC [VERIFIED 28].
- I/A Series MNB-V1 / V2 / 70 / 300 with firmware 1.420 or older: releasing an override on a BO can leave the value not null; fixed in 1.424, MNB-1000 not affected [VERIFIED 62]. niagara-mcp flags it when such a device reports firmware below 1.421.

## Diagnostics

- AS status data in WorkStation (AS Properties > Basic): **CpuUsage, MemUsage, ProductID, Partnumber, Serial, SWversion** [VERIFIED 43]. Not shown to be BACnet objects: niagara-mcp cannot read them unless someone maps them to BACnet AVs in EBO.
- AS-P **CPU temperature** on the Basic tab since EBO 3.2: internal debugging only, no limit defined [VERIFIED 44].
- High AS CPU can drop the AS offline at the ES; a common cause is graphics reading many fast-changing UIs. Raise the UI COV thresholds [VERIFIED 45].
- EBO has port logging for BACnet MS/TP traffic (KB title only) [VERIFIED 47].
- Not documented: LEDs, MS/TP error counters as objects.

## Web and other APIs

- **EcoStruxure Web Services (EWS)**: SOAP over POST, served by ES, EC and AS. Endpoint path `/EcoStruxure/DataExchange` on HTTP or HTTPS; the EWS server must be enabled, and plain HTTP needs "Enforce Secure Communication" off [VERIFIED 51]; no default port is stated. **HTTP Digest** auth, realm `ews@SxWBM`, qop auth; EBO 3.2 disabled MD5 by default and uses SHA-256 [LIKELY 23, a user-posted server challenge]. The spec is on the Exchange Download Center under "SmartConnector Server" [VERIFIED 18]. Not documented: the WSDL operation list.
- EWS licences per server (PA-00349, 2014) [VERIFIED 19]: SW-EWS-1 SXWSWEWSX00001 consume only; SW-EWS-2 SXWSWEWSX00002 serve and consume; SW-EWS-3 SXWSWEWSX00003 serve and consume plus trend history. No licence for Schneider-to-Schneider integrations (DCE, PME, Building Analytics, Continuum/Vista transition) [VERIFIED 17,19].
- EBO itself serves **no REST**; its generic SOAP/XML/Script web services are client-only [VERIFIED 21]. REST comes from the **SmartConnector RESTful EWS Gateway** (Swagger UI), which needs a SmartConnector licence plus an EBO server licence [VERIFIED 20]. Token: `POST /GetToken` with form fields `grant_type=password`, `username`, `password` [LIKELY 22, accepted forum answer; this is the gateway, not EBO]. The gateway's SoapEwsRestProvider has no bulk read, and the older SboEwsRestProvider is unsupported past EBO 3.1 [LIKELY 52].
- Other ways EBO serves data: BACnet, Modbus slave / TCP, MQTT (3.2+), LonWorks, SNMP v3 [VERIFIED 53].
- niagara-mcp has **no Schneider API actions**: EWS is SOAP over POST with Digest auth (its HTTP client does Basic/Bearer GET only), and the REST gateway is a separately licensed product.

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 69]: an automation server answered Model_Name **`AS`** with Firmware_Revision `Server 3.0.1.104`; two older ones answered `SmartStruxure` with `2.20.1.4` and `2.22.1.7` (StruxureWare 2.x); a room controller `RP-C-16A-F-230V` with `3.03.01.02101`; and `spaceLYnk` with `0.6.0`. A bare `AS` now matches the AS line; `SmartStruxure` stays at vendor level because the string alone does not say AS or Enterprise Server.

## Commissioning checklist

1. Decide site-wide BACnet write priorities in the ES Interface Manager before engineering; note Force = 8, b3 Script = 10, default = 16; on Continuum, graphics = 8, Plain English = 10, schedules = 16 [VERIFIED 13,14,15,54,55].
2. Give every ES / Edge Server a unique Device ID; on Container Servers do not trust the auto-ID (use "Edit in Wizard") [VERIFIED 10].
3. Check for duplicate BACnet device names before discovery [VERIFIED 11].
4. Read Max_APDU_Length_Accepted from each device and keep ReadPropertyMultiple small: AS, MP/RP and b3 segment with window 1 [VERIFIED 3,4,5,7].
5. Before a USB firmware upgrade to 3.2.x, enable IPv6 on the laptop [VERIFIED 36].
6. Take `.xbk` backups and note the exact version and hotfix; a restore needs the same [VERIFIED 32].
7. Before moving a SpaceLogic IP controller to another server, export its scripts and function blocks [VERIFIED 24].
8. After converting Plain English to Script, apply the bindings and check for "Invalid Compilation" [VERIFIED 37,39].
9. Replacing a b3: flush the used unit, enter the new serial, reload, Backup to Flash, Send to Database [VERIFIED 29].
10. Check the SpaceLogic firmware vs EBO / Niagara N4 module table (RP-C needs EBO 3.0+) [VERIFIED 26].
11. On a bCX or AS MS/TP trunk, make sure no third-party device sits at MAC 0 [VERIFIED 57,63].
12. On SXWTRC room controllers keep BMS writes at priorities 4-16 [VERIFIED 28].

## Known problems

- Device not discovered -> duplicate BACnet device name -> rename; from 1.8.1 it lands in "Unconfigured devices" with an alarm [VERIFIED 11].
- Two servers with the same Device ID on one host -> Container Server auto-ID bug -> set a unique ID with "Edit in Wizard" [VERIFIED 10].
- Scripts / function blocks gone after rehosting an MP/RP -> they were held outside the device -> export and import instead of rehosting [VERIFIED 24].
- Second EBO server shows only standard BACnet objects of an MP/RP -> it can only BACnet-host the device -> engineer from the owning server [VERIFIED 24].
- Script on b3/i2 misbehaves or "Invalid Compilation" -> bindings not applied after Plain English import [VERIFIED 37,39].
- USB upgrade of AS-P to 3.2.x fails -> IPv6 disabled on the PC [VERIFIED 36].
- AS drops offline at the ES -> high CPU from graphics on fast-changing UIs -> raise UI COV thresholds [VERIFIED 45].
- Backup will not restore -> version or hotfix mismatch -> restore on the exact same version [VERIFIED 32].
- Database corrupt after XML import -> exported XML was edited -> do not edit exported XML [VERIFIED 33].
- MS/TP trunk disrupted after a b3 swap -> stale flash backup on a used b3 -> flush it first [VERIFIED 29].
- Manual overrides do not stick or get stomped -> schedule bound at 16, or a third-party system writing at 8/10 -> agree priorities site-wide [VERIFIED 13,15].
- Override at 8 from niagara-mcp disappears or fights the operator -> EBO Force uses 8 -> write at another level [VERIFIED 13].
- Slow or failed large RPM -> segmentation window 1 -> smaller requests [VERIFIED 3,4,5,7].
- EasyLogic hosted as third-party MS/TP will not convert to native -> no automatic conversion -> delete and re-host [VERIFIED 27].
- Licence confusion (EWS, SmartConnector, Editors) is a recurring KB theme; licence activation can stop at 80% or crash License Administrator (KB title) [VERIFIED 17,19,46,47].
- AS-P CPU temperature looks high -> it is a debug value with no limit -> do not alarm on it [VERIFIED 44].
- Continuum point ignores its Plain English program -> an operator changed it from a graphic at 8, the program writes at 10 -> relinquish it, or set the Workstation BACnet priorities to 10 [VERIFIED 55].
- Continuum schedule does not move a point -> schedules write at 16 and a manual command sits above -> relinquish the manual command [VERIFIED 54].
- Third-party device or b3 at MS/TP MAC 0 does not communicate under a bCX -> bCX Comm2 owns MAC 0 -> move the device [VERIFIED 57].
- New b3 not seen by a third-party front end -> it has no valid MAC until Continuum or EBO learns it [VERIFIED 58].
- bCX / b3 on another subnet not seen -> every subnet needs one BBMD [VERIFIED 60].
- MNB BO stays commanded after release -> firmware 1.420 or older on MNB-V1 / V2 / 70 / 300 -> upgrade to 1.424 or later [VERIFIED 62].
- MNB firmware version in EBO is wrong -> upgraded separately in WorkPlace Tech -> Upload Configuration (never Download) [VERIFIED 61].
- Life Safety points of a fire panel unreadable from EBO -> EBO does not support Life Safety objects [LIKELY 64].
- Old I/A Series Niagara R2 only: writes seem not to reach BACnet objects in PollOnDemand, which poll only while a linked graphic is open [VERIFIED 66].
- No Reddit or integrator-forum threads on Schneider were found; the problems above come from Schneider's own community knowledge base.

## Sources

1. ASHRAE BACnet vendor IDs - https://bacnet.org/assigned-vendor-ids/
2. Wireshark packet-bacapp.c (tag wireshark-1.2.0) - https://raw.githubusercontent.com/wireshark/wireshark/wireshark-1.2.0/epan/dissectors/packet-bacapp.c
3. EcoStruxure Building Operation AS/ES B-BC PICS, Jan 2024 - https://bacnetinternational.net/catalog/manu/schneider%20electric/EcoStruxure%20PICS_Jan%2025%202024.pdf
4. EcoStruxure MP Series PICS, July 2018 - https://www.bacnetinternational.net/catalog/manu/schneider%20electric/ecostruxure_mpc_pics_protocol_rev12_july_2018_final.pdf
5. EcoStruxure MP and RP Series PICS, April 2019 - https://www.bacnetinternational.net/catalog/manu/schneider%20electric/EcoStruxure%20RP-C%20PICS_Protocol%20Rev%2014_April26_2019_FINAL.pdf
6. BTL Listing 31193 Schneider Electric SpaceLogic - https://bacnetinternational.net/btl/listings/schneider%20electric/BTL_Listing_31193_SchneiderElectric_SpaceLogic.pdf
7. b3xxx Series PICS (2013) - https://www.bacnetinternational.net/catalog/manu/schneider%20electric/b3xxx%20PICS%20document.pdf
8. SE KB: How are EcoStruxure products seen by third-party BACnet devices - https://community.se.com/t5/Building-Automation-Knowledge/How-are-EcoStruxure-products-seen-by-third-party-BACnet-devices/ta-p/2624
9. SE KB: BACnet device Instance Number in EcoStruxure - https://community.se.com/t5/Building-Automation-Knowledge/BACnet-device-Instance-Number-Instance-ID-in-EcoStruxure/ta-p/2436
10. SE KB: Container Servers create same Instance ID - https://community.se.com/t5/Building-Automation-Knowledge/Container-Servers-create-same-Instance-ID-for-BACnet-interface/ta-p/467562
11. SE KB: BACnet device can't be discovered due to duplicate name - https://community.se.com/t5/Knowledge-Base/BACnet-device-can-t-be-discovered-due-to-duplicate-name/ta-p/2461
12. SE KB: EBO object names limitation - https://community.se.com/t5/Building-Automation-Knowledge/EcoStruxure-Building-Operation-object-names-limitation/ta-p/4225
13. SE KB: Define the default BACnet Priority Level in EBO - https://community.se.com/t5/Building-Automation-Knowledge/Define-the-default-BACnet-Priority-Level-in-EcoStruxure-Building/ta-p/2408
14. SE KB: Setting default BACnet priority levels in EBO - https://community.se.com/t5/Building-Automation-Knowledge/Setting-default-BACnet-priority-levels-in-EcoStruxure-Building/ta-p/4290
15. SE KB: BACnet Object binding options using priorities - https://community.se.com/t5/Building-Automation-Knowledge/BACnet-Object-binding-options-using-priorities/ta-p/162983
16. SE KB: BACnet command priority of CyberStation programs - https://community.se.com/t5/Building-Automation-Knowledge/What-BACnet-Command-priority-does-a-Cyberstation-program-use-in/ta-p/8831
17. SE KB: License needed for EWS - https://community.se.com/t5/Building-Automation-Knowledge/License-needed-for-EcoStruxure-Web-Services-EWS/ta-p/1410
18. SE KB: Published Documentation on EWS - https://community.se.com/t5/Building-Automation-Knowledge/Published-Documentation-on-EcoStruxure-Web-Services/ta-p/2132
19. Product Announcement PA-00349 (EWS add-ons, Aug 2014) - https://iportal.se.com/Contents/docs/PA-00349.PDF
20. SE KB: Configure SmartConnector RESTful EWS Gateway - https://community.se.com/t5/Building-Automation-Knowledge/Configure-SmartConnector-RESTful-EWS-Gateway-to-serve-EBO-data/ta-p/416646
21. SE KB: Can EBO serve data via Web Services - https://community.se.com/t5/Building-Automation-Knowledge/Can-EBO-serve-data-via-Web-Services/ta-p/1975
22. SE SmartConnector forum: third parties read the EBO SOAP/REST API - https://community.se.com/t5/SmartConnector-Forum/How-to-accurately-let-third-parties-read-the-EBO-SOAP-REST-API/td-p/455060
23. SE SmartConnector forum: EwsClient and EBO 3.2 MD5 - https://community.se.com/t5/SmartConnector-Forum/How-does-the-EwsClient-connect-to-EBO-3-2-if-MD5-is-not-enabled/td-p/266497
24. SE KB: SmartX IP Controller IP settings and BACnet hosting - https://community.se.com/t5/Building-Automation-Knowledge/SmartX-IP-Controller-MPX-RPC-IP-address-settings-and-BACnet/ta-p/153653
25. EBO WebHelp 7.1: MP-C Controllers - https://ecostruxure-building-help.se.com/bms/topics/show.castle?id=11828
26. SE KB: SpaceLogic BACnet/IP firmware compatibility with EBO and Niagara N4 - https://community.se.com/t5/Building-Automation-Knowledge/SpaceLogic-BACnet-IP-devices-firmware-compatibility-with-EBO-and/ta-p/369870
27. SE KB: EasyLogic and SpaceLogic controllers as BACnet MS/TP third-party devices - https://community.se.com/t5/Building-Automation-Knowledge/EasyLogic-and-SpaceLogic-Controllers-amp-RP-IO-Modules-as-BACnet/ta-p/450816
28. SpaceLogic Touchscreen Room Controllers BACnet Integration Guide 998-23139901-1 - https://iportal.se.com/Contents/docs/998-23139901-1_TRCSE-BACNET-INTEGRATION-GUIDE_EN_CP20240508.PDF
29. SE KB: Steps for replacing a BACnet b3 controller - https://community.se.com/t5/Building-Automation-Knowledge/Steps-for-replacing-a-BACnet-B3-controller-and-things-to/ta-p/8794
30. SE KB: bCX and b3 BACnet compliance - https://community.se.com/t5/Building-Automation-Knowledge/The-bCX-and-b3-controllers-are-BACnet-compliant-why-do-they-not/ta-p/6247
31. SE FAQ FA343559 (ES backup/restore) - https://www.se.com/za/en/faqs/FA343559
32. SE KB: How to restore a Building Operation server backup - https://community.se.com/t5/Building-Automation-Knowledge/How-to-restore-a-StruxureWare-Building-Operation-server-backup/ta-p/4291
33. SE KB: Editing an exported XML file is not supported - https://community.se.com/t5/Building-Automation-Knowledge/Editing-an-exported-XML-file-is-not-supported/ta-p/1957
34. SE FAQ FA378202 (upgrade older SBO/EBO) - https://www.se.com/ae/en/faqs/FA378202/
35. SE KB: Rules for Upgrading - https://community.se.com/t5/Building-Automation-Knowledge/Rules-for-Upgrading/ta-p/2192
36. SE KB: Unable to upgrade AS-P to V3.2.x using USB - https://community.se.com/t5/Building-Automation-Knowledge/Unable-to-upgrade-AS-P-to-V3-2-x-using-USB/ta-p/259464
37. SE KB: Differences between Continuum Plain English and Building Operation Script - https://community.se.com/t5/Building-Automation-Knowledge/Differences-between-Continuum-Plain-English-and-StruxureWare/ta-p/4711
38. SE KB: Function Block Editor vs Menta Editor - https://community.se.com/t5/Building-Automation-Knowledge/The-differences-between-Function-Block-Editor-and-Menta-Editor/ta-p/2409
39. SE KB: Plain English Script program on b3 or i2 - https://community.se.com/t5/Building-Automation-Knowledge/Plain-English-Script-program-used-on-b3-or-i2-controller-is-not/ta-p/1687
40. SE KB: MPM BACnet Integration - https://community.se.com/t5/Knowledge-Base/MPM-BACnet-Integration/ta-p/2745
41. SE FAQ FA375737 (SmartX sensors per controller) - https://www.se.com/ae/en/faqs/FA375737/
42. SpaceLogic MP-C Pro specification 03-70035-04 (Apr 2026) - https://download.se.com/files?p_Doc_Ref=03-VV035
43. SE KB: Building Operation AS status data - https://community.se.com/t5/Building-Automation-Knowledge/StruxureWare-Building-Operation-AS-status-data/ta-p/5174
44. SE KB: AS-P CPU Temperature - https://community.se.com/t5/Building-Automation-Knowledge/AS-P-CPU-Temperature/ta-p/506593
45. SE KB: AS goes offline at the ES due to high CPU usage - https://community.se.com/t5/Building-Automation-Knowledge/AS-goes-offline-at-the-ES-due-to-high-CPU-usage/ta-p/2148
46. SE KB: Included client licenses in Enterprise Server (Editors licence) - https://community.se.com/t5/Building-Automation-Knowledge/Function-and-feature-of-included-client-licenses-in-Enterprise/ta-p/443944
47. SE Community KB index, EBO label (article titles) - https://community.se.com/t5/Building-Automation-Knowledge/tkb-p/knowledge-base_public/label-name/ecostruxure%20building%20operation
48. BTL Listing 31545 EcoStruxure Building Operation (fw 7.1.2.128) - https://www.bacnetinternational.net/btl/listings/schneider%20electric/BTL_Listing_31545_SchneiderElectric_EcoStruxure.pdf
49. BTL Listing 31591 EcoStruxure Building Operation B-AWS (fw 7.1.2) - https://www.bacnetinternational.net/btl/listings/schneider%20electric/BTL_Listing_31591_SchneiderElectric_EcoStruxureBuilding.pdf
50. SpaceLogic RP-C Pro specification - https://download.se.com/files?p_Doc_Ref=03-VV077
51. SE KB: Troubleshooting SmartConnector SoapEwsRestProvider connection - https://community.se.com/t5/Building-Automation-Knowledge/Troubleshooting-Smart-Connector-SoapEwsRestProvider-connection/ta-p/387374
52. SE SmartConnector forum: Get EBO values to 3rd party - https://community.se.com/t5/SmartConnector-Forum/Get-EBO-values-Not-Ews-Value-to-3rd-party/td-p/418987
53. SE KB: Different options for EBO to serve data to 3rd party systems - https://community.se.com/t5/Building-Automation-Knowledge/Different-options-for-EBO-to-serve-data-to-3rd-party-systems/ta-p/378522
54. SE KB: BACnet Schedules and BACnet command priorities (Continuum) - https://community.se.com/t5/Building-Automation-Knowledge/BACnet-Schedules-and-BACnet-command-priorities/ta-p/7050
55. SE KB: Points are not responding to Plain English program control - https://community.se.com/t5/Building-Automation-Knowledge/Points-are-not-responding-to-Plain-English-program-control/ta-p/7499
56. SE KB: BACnet address and object ID for the Xenta 913 - https://community.se.com/t5/Building-Automation-Knowledge/What-is-the-BACnet-address-and-BACnet-object-ID-for-the-Xenta/ta-p/3936
57. SE KB: bCX BACnet MAC ID Comm2 setting - https://community.se.com/t5/Building-Automation-Knowledge/bCX-BACnet-MAC-ID-Comm2-setting/ta-p/2903
58. SE KB: Can b3 devices be configured using a third-party BACnet system - https://community.se.com/t5/Building-Automation-Knowledge/Can-b3-devices-be-configured-using-a-third-party-BACnet-system/ta-p/1738
59. SE KB: Change a b3's device ID using the RoamIO service tool - https://community.se.com/t5/Building-Automation-Knowledge/How-to-change-b3-s-device-ID-using-the-RoamIO-service-tool/ta-p/1360
60. SE KB: Cannot see B3 Controllers - https://community.se.com/t5/Building-Automation-Knowledge/Cannot-see-B3-Controllers/ta-p/7692
61. SE KB: MNB firmware version may not be correctly reported in EBO - https://community.se.com/t5/Building-Automation-Knowledge/MNB-firmware-version-may-not-be-correctly-reported-in-EBO-and/ta-p/438372
62. SE KB: Problem with Override control of BACnet Output objects (MNB 1.420) - https://community.se.com/t5/Building-Automation-Knowledge/Problem-with-Override-control-of-BACnet-Output-objects-within/ta-p/4098
63. SE KB: Device ID of SE8000 series BACnet controllers - https://community.se.com/t5/Building-Automation-Knowledge/Device-ID-Device-Instance-of-SE8000-series-BACnet-controllers/ta-p/1243
64. SE community: Reading Life Safety points from Siemens Cerberus - https://community.se.com/t5/Ask-the-Community/Issue-with-Reading-Life-Safety-Points-from-Siemens-Cerberus/td-p/493574
65. TM168BACS PICS BBV2468608-07 (2012) - https://www.bacnetinternational.net/catalog/manu/schneider%20electric/BBV2468608-07%20TM168BACS%20PICS%202012-02-01.pdf
66. SE KB: Setpoints and commands from Niagara objects not being sent (R2) - https://community.se.com/t5/Building-Automation-Knowledge/Setpoints-and-Commands-from-Niagara-objects-are-not-being/ta-p/2514
67. Steve Karg BACnet capture library, tac-plugfest-epics.txt (EPICS text from a TAC/Continuum plugfest; the CyberStation build string is dated 20060929): https://kargs.net/captures/
68. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
69. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

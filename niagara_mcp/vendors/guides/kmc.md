KMC Controls field guide: Conquest (BAC-5900/9000/9300, Gen5 and "A"/Gen6 "Conquest II"), FlexStat (BAC-12/13/14xxxx, plus Conquest FlexStat BAC-19xxxx), SimplyVAV (BAC-8xxx), legacy BAC-58xx/70xx/73xx/74xx/A1616, and the BAC-5051E/AE MS/TP router.
All of those are field controllers. KMC's Niagara piece is KMC Converge: Niagara 4 modules pre-installed in KMC Workbench (or CONVERGE-3P on other brands) [VERIFIED 22]. Converge GFX graphics stop working on Niagara 4.15 [VERIFIED 41].
KMC Commander is a separate IoT gateway plus cloud (app.kmccommander.com), not Niagara [VERIFIED 7].
Tools: KMC Connect (Windows), KMC Connect Lite (phone, NFC), BACstage (legacy), TotalControl / Design Studio (legacy front end).
Suffix decoder for Conquest: "CE" = Ethernet/BACnet IP, "C" or no suffix = MS/TP, "A" = Gen6 (e.g. BAC-9301ACE) [VERIFIED 3,16]. The router is BAC-5051E (or BAC-5051AE) [VERIFIED 24].
Not covered by this bolt-on (round 4): BAC-120063CW-ZEC zone equipment controller (its number matches the FlexStat pattern; datasheet not read), TrueFit / AFMS point lists, KMD / KMDigital behind a KMD-5551E, the BAC-A1616BC building controller beyond its MAC rule, and the Commander cloud API (endpoints unverified: do not integrate). No KMC discontinuation notice was found for the BAC-5051E, BAC-12/13/14xxxx FlexStat or SimplyVAV; the 2025 SimplyVAV datasheet shows BAC-8000 is still current [VERIFIED 46].

## Identify it on the network

- BACnet vendor ID **28 = "KMC Controls, Inc."** [VERIFIED 1]
- No proprietary object types or properties are listed in the Conquest or FlexStat PICS [VERIFIED 2,4], but KMC does use proprietary properties (KMC Connect can trend "proprietary property IDs"; Converge uses them) [VERIFIED 6,23]. Not documented: the property numbers.
- Internet-scan banners show a KMC router reporting Model_Name `BAC-5051E` [VERIFIED 47, internet-scan banners], so the router's catalogue name is what the Device object sends. No Conquest or FlexStat string was in the facet.
- Max APDU is not stated in the readable PICS or in any KMC BTL listing read; read Max_APDU_Length_Accepted from the Device object [VERIFIED 2,4,26,27,38,39]. MS/TP devices are capped at 480 octets by the BACnet standard [UNVERIFIED: general BACnet rule, not from KMC documents].
- Firmware is in **Firmware_Revision**, with an R prefix: R1.1.0.0 on the Conquest Gen5 PICS, R2.1.0.0 on the FlexStat PICS, R1.0.0.0 on the Conquest II (Gen6) BTL listing. Application_Software_Version is "0.1" on Conquest and "N/A" on FlexStat [VERIFIED 2,4,38]. Gen6 numbering restarts below Gen5, and old FlexStat programs quote other prefixes (E1.3.0.2), so compare numbers within one family only.

| Family | Models | Profile / revision | Data links | Tag |
|---|---|---|---|---|
| Conquest Gen5 | BAC-5900 (general), BAC-9000 (VAV), BAC-9300 (unitary); BTL-30013 lists BAC-5901C/CE, 9001/CE, 9021, 9301/C/CE, 9311/C/CE | B-AAC, rev 12 (135-2010), firmware R1.1.0.0 (tested Feb 2017) | IP + foreign device on CE only; MS/TP master 9600-115200 on C / no-suffix | [VERIFIED 2,3] |
| Conquest "A" / Gen6 (Conquest II) | BAC-9301ACE, BAC-9311ACE (5900A/9000A/9300A also in Connect Lite); 21 models in BTL-31362 (see below) | Datasheet says B-AAC, 135-2010 [16]; BTL-31362 lists **B-BC**, rev 16, firmware R1.0.0.0 [38] | Two 10/100 Ethernet ports on "E", BACnet/IP, foreign device; MS/TP 9600-115200; **no BACnet/SC** | [VERIFIED 14,16,38] |
| FlexStat | BAC-12xxxx, -13xxxx, -14xxxx | B-AAC, firmware R2.1.0.0, rev 4 (PICS 2012) | IP (Annex J) + foreign device, 8802-3 Ethernet, MS/TP master/slave 9600-76800, PTP | [VERIFIED 4] |
| Conquest FlexStat | BAC-19xxxx (e.g. BAC-190236CW) | Not read (no PICS or BTL listing found); own Application Guide AG200824C | "E" models default to BACnet over Ethernet, Device ID 1 | [VERIFIED 37 for the default; rest not documented] |
| SimplyVAV | BAC-8001 (no fan/reheat), BAC-8005 (fan + reheat, 90 s actuator), BAC-8205 (true damper position, 60 s), BAC-8007 (dual duct) | B-ASC, firmware R1.0.0.5, app APP1.0.7.0, rev 7 (PICS Rev A 2014; BTL-24127) | MS/TP master 9600/19200/38400/76800 | [VERIFIED 17,26] |
| Legacy BACnet | BAC-58xx, 70xx, 73xx, 74xx, BAC-A1616, BAC-10000 FlexStat | Not documented | MS/TP | [VERIFIED 21,22] |
| Router | BAC-5051E / BAC-5051AE | Default instance **5051**; BAC-5051AE is B-RTR, BTL-31358, rev 16 | IP, Ethernet, one MS/TP trunk (9600-115200) | [VERIFIED 24,39] |

- BTL: Conquest Gen5 BTL-30013 [VERIFIED 3]; Conquest II BTL-31362 [VERIFIED 38]; BAC-5051AE BTL-31358 [VERIFIED 39]; FlexStat BTL-23910 [VERIFIED 27]; SimplyVAV BTL-24127 [VERIFIED 26].
- COV_Increment on Conquest AI/AO/AV/Loop [VERIFIED 2]; FlexStat Device has Active_COV_Subscriptions [VERIFIED 4]. Conquest "E" datasheet says segmentation supported [VERIFIED 16].

### PICS / BTL limits
| Product | Document | Segmentation | COV | Other | Tag |
|---|---|---|---|---|---|
| SimplyVAV | PICS Rev A (2014), BTL-24127 (tested Aug 2011) | PICS fields blank (unsupported or unreadable) | **None**: no DS-COV-B | B-ASC. DS-RP-A/B, DS-RPM-B, DS-WP-A/B, DS-WPM-B, DM-DDB-A/B, DM-DCC-B, DM-DOB-B, DM-TS-B, DM-RD-B. ANSI X3.4 charset | [VERIFIED 26] |
| Conquest Gen5 | PICS Combined Rev B (Feb 2017) | Transmit and receive, window 7 | DS-COV-B | Device has Active_COV_Subscriptions, Max_Info_Frames, Max_Master | [VERIFIED 2] |
| Conquest II (Gen6 "A") | BTL-31362 (tested May 2025) | Not stated | DS-COV-A/B, DS-COVP-A/B; no DS-COVU | AE-N-I-B, AE-ACK-B, AE-INFO-B, AE-CRL-B, SCHED-I-B, SCHED-E-B, T-VMT-I-B, T-ATR-B, T-VMMV-I-B, T-AMVR-B, DM-BR-B, DM-LM-B, DM-OCD-B, NM-FDR-A. UTF-8 | [VERIFIED 38] |
| BAC-5051AE | BTL-31358 (May 2025) | Not stated | None | RC-B, BBMD config-B, FDR-A | [VERIFIED 39] |
| FlexStat BAC-1xxxxx | PICS (2012), BTL-23910 sw 2.1.0.0, rev 4 (Aug 2012) | Window 10 (PICS) | DS-COV-B only | MS/TP 9600-76800, IP/FD, Ethernet | [VERIFIED 4,27] |

- Conquest II models in BTL-31362: BAC-5901AC/ACE(-AFMS), BAC-5971AC/ACE(-AFMS), BAC-9001A/ACE, BAC-9021A, BAC-9301A/AC/ACE, BAC-9311A/AC/ACE(-AFMS/-AMD) [VERIFIED 38]. AFMS = KMC Airflow Measurement System: the -AFMS controllers carry the airflow measurement programming [VERIFIED 43]. "-AMD" is not documented.
- **Do not subscribe COV on SimplyVAV; poll it** [VERIFIED 26].
- Objects, Conquest: Accumulator, AI, AO, AV, BI, BO, BV, Calendar, Device, Event Enrollment, File, Loop, MSV, Notification Class, Program, Schedule, Trend Log, Trend Log Multiple; most creatable/deletable except Device [VERIFIED 2]. FlexStat: similar list, none creatable or deletable [VERIFIED 4].
- BAC-93x1ACE and BAC-93x1A limits (both datasheets agree): 120 AV, 80 BV, 40 MSV, **10 Programs**, 10 PID loops, 2 Schedules, 1 Calendar, 20 Trend Logs, 4 TLM, 5 Notification Classes, 40 Event Enrollments [VERIFIED 16,44]. BAC-90x1 is similar [VERIFIED 15].

### Default device instance
- Conquest via Connect Lite: Device ID 1-4194302, name/description/location up to 16 characters each [VERIFIED 14]. "Increment IDs" bumps Device ID together with MAC or IP, so many sites end up with instance tracking MAC, but there is no fixed formula [VERIFIED 14].
- Legacy BAC-58xx/70xx/73xx/74xx: factory instance is built from the electronic model number plus part of the serial; Restore Factory puts it back [VERIFIED 21].
- BAC-5051E: 5051 [VERIFIED 24].
- Conquest FlexStat BAC-19xxxx "E" models: default to BACnet over Ethernet with Device ID **1** [VERIFIED 37].
- Not documented: Conquest and BAC-12/13/14xxxx FlexStat factory-default instance and MAC.
- Naming: BACstage object Name up to 16 characters, unique per device; Description up to 32 [VERIFIED 20].

## Addressing and MS/TP

- Trunk size, two KMC figures: the BAC-5051E router guide allows "no more than 128" devices on its MS/TP trunk [VERIFIED 24]; KMC's planning note AN0404A says a single MS/TP network "tops out at about 60" and each segment holds no more than 32 devices [VERIFIED 45]. Design to the AN0404A numbers (32 per segment, about 60 per network); treat 128 as the router's hard ceiling.
- MAC plan, two KMC conventions: AN0404A puts the router at MAC 0, service tools at 1-4 and controllers from 5 [VERIFIED 45]; the legacy auto-MAC guide reserves 0-2 and starts its anchor at 3 [VERIFIED 21]. niagara-mcp warns on controllers at 0-2 only. The router guide says the router MAC is "typically 0" and names no reserved range [VERIFIED 24].
- Set Max Master to 127 or at least the highest MAC [VERIFIED 24].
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
- The Operation Guide's example comms screens show MAC 1, 38400 baud, auto-baud OFF, Max Master 127. These are example screens, not stated defaults [VERIFIED 18].

## Programming workflow

- Language is Control Basic, stored in Program objects (BACstage calls them "Basic Programs") [VERIFIED 20]. Up to 10 programs per Conquest unitary controller (BAC-93x1ACE and BAC-93x1A datasheets) [VERIFIED 16,44].
- Tools: KMC Connect (Control Basic editor, app wizards, VAV balancing) [VERIFIED 5]; KMC Converge in Workbench (wizards, NetSensor/table config, offline programming, full Control Basic editor with block programming, app library deployment) [VERIFIED 22,23].
- Moving old code: TotalControl Design Studio and KMC Connect will not import BACstage .bas or .ng files directly, but you can paste the program into the editor [VERIFIED 5]. Delete line numbers when moving a .BAS to a Next Generation controller [VERIFIED 5].
- `NETSENSORSTATUS` is a Control Basic keyword (with TIME, DOW, TIMEON, TBL); return values not documented [VERIFIED 20].

### Built-in applications
- Conquest VAV (BAC-9000): pressure independent or dependent, cooling only or changeover, staged/modulating/floating/time-proportional reheat, series or parallel fan, dual duct, supply/exhaust tracking, CAV [VERIFIED 15].
- Conquest unitary (BAC-93x1): AHU, chilled beam, CAV, FCU, HPU, RTU, unit ventilator, VAV with external actuator [VERIFIED 16].
- FlexStat: AHU (incl. packaged), RTU, FCU 2/4-pipe, HPU (BAC-1xxx63CW only) [VERIFIED 19]. FlexStat Object_Name strings: not documented (Application Guide could not be fetched); instance meanings are below.
- Converge ships a standard Conquest application library and tags library [VERIFIED 22]; its object names were not published.

### Standard application point names
- Names were read from PDFs through a summarising fetcher: spot-check spelling against the PDF or a live device before hard-coding.
- **Key any name map by model family, not by vendor ID alone.** Example: the fan is BO5 on SimplyVAV but BO6 on a BAC-9001 single-duct [VERIFIED 17,33].

#### SimplyVAV BAC-8001/8005/8205/8007: complete published object list [VERIFIED 17]
- Upper case with spaces, as printed. The guide's own quirks are kept: `OCC HT SPT` (AV6), mixed-case `ApplicationID` (AV51), `CHNG_OVER_DELAY` (AV55). Instance gaps (e.g. AV25-31) are as published. No units or read/write flags given.
- No BI objects; the PICS object list also omits Binary Input [VERIFIED 26].

| Object | Name | Object | Name |
|---|---|---|---|
| AI1 | `DISCHARGE AIR` (10K Type III) | AI2 | `SPACE SENSOR` (Type II, deg F) |
| AI3 | `SETPOINT OFFSET` | AI4 | `PRIMARY DUCT` (pressure) |
| AI5 | `SECONDARY DUCT` (dual duct) | AO3 | `ANALOG HEAT` (0-100 %) |
| AO4 | `FAN SPEED` (0-100 %) | BO1 | `DAMPER CW` |
| BO2 | `DAMPER CCW` | BO5 | `FAN` |
| BO6 | `HT STAGE 1` | BO7 | `HT STAGE 2` |
| BO8 | `HT STAGE 3` | AV1 | `SPACE TEMP` |
| AV2 | `STPT OFFSET` | AV3 | `ACT COOL STPT` |
| AV4 | `ACT HEAT STPT` | AV5 | `OCC CL STPT` |
| AV6 | `OCC HT SPT` | AV7 | `UNOCC CL STPT` |
| AV8 | `UNOCC HT STPT` | AV9 | `MIN CL STPT` |
| AV10 | `MAX HT STPT` | AV11 | `MIN STPT DIFF` |
| AV12 | `STBY OFFSET` | AV13 | `MIN COOL FLOW` |
| AV14 | `MAX COOL FLOW` | AV15 | `MIN HEAT FLOW` |
| AV16 | `MAX HEAT FLOW` | AV17 | `AUXILIARY FLOW` |
| AV18 | `PRI K FACT` | AV19 | `PRI CORR SLOPE` |
| AV20 | `PRI CORR OFFST` | AV21 | `PRI LO FLOW CORR` |
| AV22 | `PRI FLOW STPT` | AV23 | `PRI RAW FLOW` |
| AV24 | `PRI ACTUAL FLOW` | AV32 | `MIN FAN SPEED` |
| AV33 | `MAX FAN SPEED` | AV36 | `DAT STPT` |
| AV37 | `SAT CHANGEOVER` | AV38 | `LOCAL OVRD TIME` |
| AV39 | `STANDBY TIME` (motion timer) | AV40 | `STANDBY TRIGGER` |
| AV43 | `MEASURED MAX` (balancing) | AV44 | `MEASURED MIN` (balancing) |
| AV45 | `PRI SAVE MIN FLO` | AV47 | `DAT MAXIMUM` |
| AV48 | `CW DMP POS` | AV49 | `CCW DMP POS` |
| AV50 | `DAMPER POSITION` | AV51 | `ApplicationID` (no description) |
| AV54 | `MOTOR PAUSE` | AV55 | `CHNG_OVER_DELAY` (cooling changeover delay) |
| AV56 | `LOW AUTO OCC` (low limit for auto occupancy) | BV1 | `NEED AHU` |
| BV2 | `NEED COLDER SPLY` | BV3 | `NEED MORE STATIC` |
| BV4 | `LOCAL OVRD` | BV5 | `MOTION OVRD` |
| BV6 | `MOTION SENSOR` (wall stat) | BV7 | `NEED HOTTER SPLY` |
| BV8 | `CHANGEOVER MODE` | BV9 | `DAT LIMITING` |
| BV10 | `CLOCKWISE CLOSE` | BV11 | `AUTO OCCUPANCY` |
| BV12 | `BALANCE MODE` | BV13 | `DAT SENSOR` (present) |
| BV14 | `PRI BAL TRIGGER` | MSV1 | `OCCUPIED MODE` |
| MSV2 | `FAN CONFIG` | MSV3 | `REHEAT` (type) |
| MSV6 | `WALL SENSOR` (type) | LOOP1 | `CL LOOP` |
| LOOP2 | `HT LOOP` | LOOP3 | `DAT` (discharge air loop) |

#### Conquest BAC-9000 VAV: hardware I/O labels [VERIFIED 33; Object_Name strings UNVERIFIED]
- These are KMC's printed labels for each I/O object in the factory application. The exact Object_Name strings and all AV/BV/MSV application objects are in the Conquest Application Guide AG150217Q, which could not be fetched: **not documented here**. Tag by instance, read names from the device.

| Object | BAC-9001 single duct | BAC-9001 dual duct | BAC-9021 pressure-dependent |
|---|---|---|---|
| AI1 / AI2 / AI3 | Space Sensor (Room Sensor port) / Space Setpoint Offset / Discharge Air Temperature | same | same |
| AI4 | Analog Input #4 | Analog Input #4 | Analog Input #4 |
| AI5 | Analog Input #5 | Secondary Duct Pressure | Analog Input #5 |
| AI6 | Analog Input #6 | Secondary Damper Position | Analog Input #6 |
| AI7 | Primary Duct Pressure (internal) | same | none (no internal sensor) |
| AI8 | Primary Damper Position (internal) | same | same |
| AO3 | Analog Heat | Analog Output #3 | Analog Heat |
| AO4 | Fan Speed | Analog Output #4 | Analog Output #4 |
| AO5 | Analog Output #5 | Analog Output #5 | Analog Output #5 |
| BO1 / BO2 | Primary Damper CW / CCW (internal actuator) | same | same |
| BO6 | Fan | Binary Output #6 | Binary Output #6 |
| BO7 | Heating Stage 1 | Secondary Damper CW | Heating Stage 1 |
| BO8 | Heating Stage 2 | Secondary Damper CCW | Heating Stage 2 |
| BO9 | Heating Stage 3 | Binary Output #9 | Heating Stage 3 |

#### Conquest BAC-9300 unitary: hardware I/O labels by application [VERIFIED 34,35; Object_Name strings UNVERIFIED]
- Common inputs (FCU, HPU, RTU): AI1 Space Sensor, AI2 Space Setpoint Offset, AI3 Discharge Air Temperature, AI4 Outdoor Air Temp, AI5 Space Humidity, AI7 Analog Input #7, AI8 Analog Input #8.
- FCU 2-pipe adds AI6 Supply Water Temperature and BI7 Fan status; FCU 4-pipe, HPU and RTU use BI6 Fan status. BAC-9311 adds AI9 Duct Pressure (internal); on BAC-9311 RTU, AI7 is Economizer Feedback.
- Column alignment of some FCU and HPU rows was ambiguous in the source: treat those as [LIKELY 34] until checked against the PDF.

| Object | FCU 2-pipe | FCU 4-pipe | HPU | RTU |
|---|---|---|---|---|
| AO7 | Analog Heat/Cool Valve | Analog Cooling Valve | Analog Output #7 | Analog Cooling Output |
| AO8 | Auxiliary Heat (prop.) | Analog Heating Valve | Analog Output #8 | Analog Heating Output |
| AO9 | Analog Output #9 | Analog Output #9 | Economizer Output | Economizer Output |
| AO10 | Fan Speed Control | Fan Speed Control | Analog Output #10 | Analog Output #10 |
| BO1 | Fan Low Speed | Fan Low Speed | Fan Start - Stop | Fan Start - Stop |
| BO2 | Fan Medium Speed | Fan Medium Speed | Stage 1 Compressor | Cool Stage 1 |
| BO3 | Fan High Speed | Fan High Speed | Stage 2 Compressor | Cool Stage 2 |
| BO4 | Binary Heat/Cool Valve | Binary Cooling Valve | Reversing Valve | Binary Output #4 |
| BO5 | Auxiliary Heat (on/off) | Binary Heating Valve | Auxiliary Heat | Heating Stage 1 |
| BO6 | Binary Output #6 | Binary Output #6 | Binary Output #6 | Heating Stage 2 |

- BAC-9311 in VAV mode [VERIFIED 34]: AI1 Space Sensor, AI2 Space Setpoint Offset, AI3 Discharge Air Temperature, AI4-AI7 Analog Input #4-#7, AI8 Primary Damper Position, AI9 Primary Duct Pressure, AO7 Analog Heat, AO8 Fan Speed, BO1 Fan, BO2-BO4 Heating Stage 1-3, BO5 Primary Damper CW, BO6 Primary Damper CCW.

#### FlexStat BAC-12/13/14xxxx: instance meanings (firmware-dependent)
- **Caution: instance meanings have shifted across firmware.** In the 2010 factory programs AV40 was not space temperature; in the current Operation Guide it is. Read Object_Name from the device; do not hard-code these tables [VERIFIED 18,36].
- Current Operation Guide 91301902U, instance-to-function as printed [VERIFIED 18]:

| Object | Function | Object | Function |
|---|---|---|---|
| AI1 | Space temp (onboard) | AV40 | Space temp (Space Temp alarm and trend log #1) |
| AI2 | Fan status (or unused) | AV78 | CO2 level (higher of internal/external) |
| AI3 | Mixed air temp (low-limit source before R2.1.0.18) | AV80 / AV81 / AV82 | `COOLING INTG` / `HEATING INTG` / `ECON INTG` |
| AI4 | Outside air temp | BI6 | Motion sensor |
| AI5 | Space humidity | BV4 | Low Limit Alarm |
| AI7 | Remote space temp | BV5 | Fan Fail Alarm |
| AI9 | External CO2 sensor (SAE-10xx) | BV24 | Motion sensor occupancy override |
| AI10 | Onboard CO2 sensor | BV35 | Motion sensor occupancy standby |
| AV17 | Comp OAT Low (compressor lockout) | BO6 | Economizer on/off relay (BAC-1xxx63 RTU) |
| AV22 / AV23 | Humidity / OAT (display mappings of AI5 / AI4) | AO9 | Modulating economizer output |

- 2010 factory-program aliases, firmware R1.3.0.4 in a BAC-1xx63C [VERIFIED 36 as Control Basic aliases]. They are **not** Object_Name strings (the reference says it does not give Object_Name) and the firmware is old:
  - AI1 `SPACE_TEMP`. AV1 `MIN_DEADBAND`, AV2 `ACT_CLG_STPT`, AV3 `ACT_HTG_STPT`, AV4 `UNOCC_CLG_STPT`, AV5 `UNOCC_HTG_STPT`, AV6 `DEADBAND`, AV7 `MIN_CLG_STPT`, AV8 `MAX_HTG_STPT`, AV11 `ECON_ENABLE_TEMP`, AV12 `STAGE_DELAY`, AV13 `FAN_SHUTOFF_DELAY`, AV14 `AUX_HEAT_DELAY`, AV15 `DEHUM_STPT`, AV16 `OVRD_TIMER`, AV17 `COMP_OAT_LL`, AV20 `OCC_CLG_STPT`, AV21 `OCC_HTG_STPT`, AV22 `SPACE_HUM`, AV23 `OAT`, AV26 `CURRENT_MODE_STPT`, AV27 `UI_STPT`, AV29 `CLG_VALVE_NEED`, AV30 `HTG_VALVE_NEED`, AV33 `MIN_STPT_DIFF`.
  - MSV1 `APP_MAIN_TYPE`, MSV2 `APP_SUB_TYPE`, MSV3 `FAN_CONTROL_OPTION`, MSV4 `OAD_OPTION`, MSV5 `FAN_STATUS_OPTION`, MSV6 `AUX_HEAT_OPTION`, MSV7 `SYSTEM_MODE`, MSV8 `FAN_SPEED_OUTPUT`.
  - BV1 `OCC_MODE`, BV2 `STPT_OVRD`, BV3 `ECON_MODE`, BV4 `LOW_ALARM`, BV5 `FAN_ALARM`, BV7 `HTG_CLG_MODE`, BV8 `COMP_LOCKOUT`, BV14 F/C selection, BV19 `VALVE_TYPE`, BV20 `DEHUM_ENABLE`. LOOP1 `CLG_LOOP`, LOOP2 `HTG_LOOP`, LOOP3 OAD/MAT loop, LOOP4 `DEHUM_HTG_LOOP`.
  - AHU outputs: AO7 `CLG_VLV`, AO8 `HTG_VLV`, AO9 `OA_DAMPER`, BO1 `FAN`.
  - RTU outputs: BO1 `FAN`, BO2 `COOL1` (reversing valve in HP), BO3 `COOL2` (`COMP1` in HP), BO4 `HEAT1` (`COMP2` in HP), BO5 `HEAT2` (`AUX_HT` in HP), BO6 emergency heat or economizer enable, AO9 `OA_DAMPER`.
  - FCU 4-pipe: AO7 `CLG_VLV`, AO8 `HTG_VLV` (modulating), BO4/BO5 two-position cool/heat valves, BO1-BO3 fan speeds. FCU 2-pipe: AI3 `WATER_TEMP`, AO7 modulating valve, BO4 two-position valve.

#### Conquest FlexStat BAC-19xxxx: DCV objects only [VERIFIED 37]
- AV1 is space temp on BAC-19xxxx. Other objects not documented here. BAC-19xxxx is a Conquest-based firmware line with its own guide: the BAC-12/13/14xxxx tables above and the R2.1.0.18 low-limit rule do not apply to it. BACnet profile, segmentation and COV were not read from a PICS: check the device.
- Defaults in brackets: AV57 CO2 Level `ROOM_CO2` (0 ppm), AV58 CO2 Basic Deadband (200), AV59 CO2 Basic Setpoint (1200), AV60 Standard DCV Baseline, outside CO2 (380), AV61 Standard DCV Start Point (580), AV62 Standard DCV Max CO2 (980), MSV12 DCV Mode None / Basic / Standard (None).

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
- KMC Workbench: "Niagara 4-based", Windows only; no specific N4 version published [VERIFIED 42].

### Compatibility and upgrade rules
| Item | Rule | Tag |
|---|---|---|
| Converge GFX vs Niagara 4.15 | CONVERGE-GFX, -GFX-3P, -GFX-SUP, -GFX-SUP-3P unsupported after 1 Sept 2025 and "will stop functioning" from Niagara 4.15. **Known-bad upgrade: do not move a station using Converge GFX to N4.15+.** Converge (non-GFX) minimum Niagara version: not documented | [VERIFIED 41] |
| Gen5/Gen6 Conquest | Use KMC Connect **R1.0.16.20** (21 Nov 2024) or later: full Gen5/Gen6 interchangeability and Gen6 knowledgebase | [VERIFIED 6] |
| Niagara compatibility mode | Connect 1.0.10.4 (May 2018) "Supports Niagara compatibility mode in Conquest controllers with firmware R1.2.0.9 and later". That is Connect support for the mode, not proof older firmware lacks it; what the mode does is not documented. Applies to Gen5 numbering only (Gen6 is listed at R1.0.0.0) | [VERIFIED 6,38] |
| Conquest firmware commit | The update does not apply until the device restarts. Connect 1.0.10.4+ has "Auto Commit and Restart"; the Output window logs old and new firmware versions | [VERIFIED 6] |
| Firmware Update Manager | Before Connect **R1.0.13.8** (Mar 2020) it did not cancel correctly on error. R1.0.16.22 (June 2025) adds more unspecified firmware-upgrade fixes | [VERIFIED 6] |
| FlexStat BAC-19xxxx | First config page in Connect R1.0.15.5 (Jan 2022); Application Library support in R1.0.16.15 (Apr 2024) | [VERIFIED 6] |
| Conquest Custom Applications | Before Connect R1.0.16.15, deploying failed to write table objects | [VERIFIED 6] |
| SimplyVAV audit | Auditing BAC-8000 controllers broken before Connect 1.0.11.12 (Aug 2019) | [VERIFIED 6] |
| HTO-1105 flash pod | Does **not** support firmware upgrades to FlexStat or SimplyVAV | [VERIFIED 40] |
| FlexStat firmware (Firmware Upgrade Tool Rev H) | Use an isolated USB hub or a laptop on battery (ground loop); remove the WD jumper; custom Control Basic may be halted afterwards depending on autorun | [VERIFIED 40] |
| Conquest / STE-9000 firmware (Rev H tool) | Disconnect network connections; remove the cover on BAC-5900/9300; STE-9000 must sit on the ROOM SENSOR jack of a powered Conquest; **do not click Cancel** after Replace Firmware or firmware may corrupt | [VERIFIED 40] |
| FlexStat low-limit alarm | Firmware R2.1.0.18 moved the low-limit alarm source from AI3 (MAT) to the DAT sensor; FDD rules must check firmware. BAC-12/13/14xxxx only, not BAC-19xxxx. Shown on screen as "FW: FLEXSTAT R2.1.0.18" (Main Menu > About) | [VERIFIED 18] |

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
- Not documented: the priority Control Basic writes at by default. The `RLQ` keyword takes `object@priority` for releasing a level [VERIFIED 20].
- **Priority 8 is busy on KMC even without Commander:** the BACstage reference says a Loop object's "default priority level is 8" and that "Priority 8 is reserved for manual operator commands" (sites may differ) [VERIFIED 20].
- Priority arrays: the Conquest and FlexStat PICS tables list optional properties only. Priority_Array / Relinquish_Default appear there for AV, BV and MSV (where they are optional); AO/BO are simply absent from the optional lists, which says nothing about outputs lacking them. Commandable outputs are expected to carry both; read the property live [VERIFIED 2,4 for the tables; expectation for AO/BO LIKELY].
- What this means for niagara-mcp (default priority 8): on a Commander site, a niagara-mcp write at 8 shares the slot with Commander manual writes and override schedules, and whichever writes last wins. A Loop object at its default also writes its output at 8, so an 8 override on a loop-driven output fights the loop. Check the priority array first and say who else is at 8. Commander schedules at 15/16 sit under an 8 override, so a forgotten 8 holds the point against the schedule.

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
- These are web pages only, not BACnet objects; niagara-mcp cannot read them over BACnet [VERIFIED 24 that the guide shows them only as web pages; whether any API exists UNVERIFIED].

### KMC Commander [VERIFIED 7]
- Alarm types: Point Value, Gateway Status, Network Status, Device Status, Point Status.
- Cloud loss: yellow triangle at 5 min-1 h, red after more than 1 h.

### FlexStat alarm objects
- BV4 Low Limit Alarm, BV5 Fan Fail Alarm; AV40 is the Space Temp alarm object on current firmware [VERIFIED 18].
- Low-limit source is MAT (AI3) before firmware R2.1.0.18 and DAT from R2.1.0.18 on [VERIFIED 18].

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
- Auth: KMC guide says copy your API key from Profile > API [VERIFIED 7]. A third-party Python client documents a JWT obtained from email + password + licenseId [VERIFIED 9 for what that client does]. Which applies to which API version: not documented. KMC's own API docs site (api.docs.kmccommander.com) blocks automated fetching and the Swagger page is an empty shell without a login: use a logged-in browser if you need it.
- That client covers networks, devices, points (read trend, set value), alarms, trends, schedules, update logs [VERIFIED 9, README function list]. It also has create/update/delete and `set_point_value_by_id` calls: niagara-mcp must not implement any write call; read-only GETs only, and none until the endpoints are verified.
- Node-RED nodes `v1Login`, `v1Parser` (Zinc to JSON for the older "BX/V1 API"), `verifyJwt`, `setUrl` [VERIFIED 10].
- Rate: KMC warns Commander "provides data at a finite rate"; limit queries. No number published [VERIFIED 10].
- MQTT device stream: claimed by a third-party integrator only [LIKELY 25].
- Licensing: annual "points of interest" licences CMDR-1YR-LIC-000100 to -010000; trends on licensed points do not count; 14-day grace, decommissioned after 60 days [VERIFIED 7,11].
- Commander BACnet source ports "start with 47808 and go up consecutively" when Max Invoke ID is above 1 (default 1, maximum 5) [VERIFIED 7,30].

### KMC Connect
- OPC service and Protocol Gateway service exist [VERIFIED 5]. OPC type not documented.

## Commissioning checklist

1. Confirm the model suffix (C = MS/TP, CE = Ethernet, A = Gen6) and use KMC Connect R1.0.16.20 or later if Gen5 and Gen6 Conquest are mixed [VERIFIED 3,6,16].
2. Conquest: set name, instance, MAC, baud and Max Master in the box with Connect Lite over NFC (HPO-9003 fob for phones without NFC) [VERIFIED 14,31].
3. Legacy auto-addressing: set the anchor at MAC 3, keep 0-2 for routers/BAC-A1616, and only lock when the trunk is final (no unlock) [VERIFIED 21].
4. Set Max Master to 127 or at least the highest MAC on every device; plan 32 devices per segment and about 60 per MS/TP network (AN0404A), never more than the router's 128, and 4,000 ft of 18 AWG shielded pair [VERIFIED 15,24,45].
5. EOL ON at the two physical ends only [VERIFIED 13].
6. Meter the trunk before power-up blame: A-B about 0.2 VDC, each leg to ground 2.0-2.5 VDC; under 10 kOhm A/B-to-ground on an AppStat means a damaged port [VERIFIED 28,29].
7. Ethernet Conquest: cable into the Ethernet port, never the yellow Room Sensor port; browse 192.168.1.251, log in `admin`/`admin`, set IP/BBMD [VERIFIED 12,13].
8. Router: browse 192.168.1.252 (`admin`/`admin`), check Device Status for duplicate or offline MACs and Token Use against 100 ms; save an MS/TP capture if in doubt [VERIFIED 24].
9. Check LEDs: READY about 1 Hz, COMM flickering (slow 1 Hz = not on the token) [VERIFIED 13].
10. Make a .bnd backup per controller in KMC Connect (or a scheduled .bbk) after programming [VERIFIED 5,6].
11. Commander sites: review write priorities (manual 8, schedule 16, holiday 15) and raise schedule/holiday priority where KMC recommends [VERIFIED 7,30].
12. Before handover, read Priority_Array on commandable points and clear leftover priority-8 writes; Commander manual writes and override schedules share priority 8 [VERIFIED 7,30]. Priority-array polling in Commander defaults to 60 min and 0 turns it off [VERIFIED 30].
13. Firmware: commit and restart after a Conquest update (or use Auto Commit and Restart); never click Cancel in the Firmware Upgrade Tool after Replace Firmware; do not use the HTO-1105 pod on FlexStat or SimplyVAV [VERIFIED 6,40].
14. Before a Niagara upgrade, check whether the station uses Converge GFX; do not take it to N4.15+ [VERIFIED 41].
15. SimplyVAV: set the integration to poll, not COV [VERIFIED 26]. Map points by model family (tables in Programming workflow) and confirm names on the device.

## Known problems

- Devices missing from device lists -> Max Master below the highest MAC on some controller -> set Max Master to 127 or the highest MAC everywhere [VERIFIED 21,24].
- Gen6 Conquest not handled cleanly -> KMC Connect older than R1.0.16.20 -> upgrade Connect [VERIFIED 6].
- Nomad controller back at factory settings -> lost power while bench programming before lock -> re-address and lock once on the trunk [VERIFIED 21].
- Ethernet Conquest dead after cabling -> Ethernet plugged into the yellow Room Sensor port -> use the Ethernet port; damage is possible [VERIFIED 12,13].
- FlexStat custom program stopped after a reset -> Restore Factory halts custom Control Basic (MAC and instance stay) -> reload the program [VERIFIED 18].
- KMC Connect licence key corrupted -> PC slept or hibernated -> disable sleep and hibernate on the programming PC [VERIFIED 5].
- AppStat off the trunk, port reads under 10 kOhm to ground -> port damaged, usually from phasing -> fix phasing, replace the unit [VERIFIED 29].
- Override does not stick or gets overwritten -> Commander manual writes and override schedules also use priority 8 -> check the priority array and agree on priorities with the Commander owner [VERIFIED 7,30].
- Extra UDP source ports seen from Commander -> Max Invoke ID above 1 -> expected behaviour (default 1, maximum 5, ports count up from 47808). KMC's advice: keep Max Invoke ID at 1 if a firewall blocks the extra ports, or open them [VERIFIED 30].
- Scheduled backups, firmware upgrades and discovery have needed fixes in KMC Connect releases -> stay on the current release; note .bbk vs .bnd backup types [VERIFIED 6].
- Converge does not configure the field controllers for you; KMC tools reportedly lock when the JACE SMA lapses; a "six programs" limit; BAC-5051 MS/TP port and mini-USB failures -> all from one practitioner thread; confirm with KMC [LIKELY 32, single source]. The "six programs" claim is contradicted for the BAC-93x1A and BAC-93x1ACE, whose datasheets list 10 Control Basic programs; it may describe another model [VERIFIED 16,44 for 10].
- "Niagara compatibility mode": KMC Connect 1.0.10.4+ supports it on Gen5 Conquest firmware R1.2.0.9+ -> what it changes is not documented; niagara-mcp flags older Gen5 firmware as info only, and skips Gen6 "A" models [VERIFIED 6 that it exists].
- KMD PID "Repeats" capped at 455 min (legacy KMD only) [VERIFIED 6].
- Converge GFX graphics dead after a Niagara upgrade -> Converge GFX stops functioning from N4.15 (unsupported after 1 Sept 2025) -> stay below 4.15 or replace the graphics before upgrading [VERIFIED 41].
- Conquest still on old firmware after a "successful" update -> update not committed until restart -> restart, or use Auto Commit and Restart (Connect 1.0.10.4+) [VERIFIED 6].
- Firmware update hangs or will not cancel cleanly -> Firmware Update Manager bug before Connect R1.0.13.8 -> upgrade Connect [VERIFIED 6].
- Corrupt firmware on a Conquest or STE-9000 -> Cancel clicked after Replace Firmware -> never cancel; keep network disconnected and the STE-9000 on a powered Conquest's ROOM SENSOR jack [VERIFIED 40].
- FlexStat or SimplyVAV will not take firmware from the HTO-1105 pod -> pod does not support them -> use the Firmware Upgrade Tool [VERIFIED 40].
- FlexStat firmware upload fails or port damaged -> ground loop through the laptop -> isolated USB hub or laptop on battery; remove the WD jumper [VERIFIED 40].
- Custom Control Basic stopped after a FlexStat firmware update -> program halted depending on autorun -> restart the program [VERIFIED 40].
- FlexStat low-limit FDD rule misfires -> firmware R2.1.0.18+ uses DAT, not MAT (AI3), as the low-limit source -> check firmware before choosing the input [VERIFIED 18].
- Custom Application deploy leaves tables empty, BAC-19xxxx FlexStat cannot be configured, or SimplyVAV audit fails -> KMC Connect too old (needs R1.0.16.15, R1.0.15.5 and 1.0.11.12 respectively; BAC-19xxxx App Library needs R1.0.16.15) -> upgrade Connect [VERIFIED 6].
- SimplyVAV values never update over COV -> SimplyVAV has no DS-COV-B -> poll [VERIFIED 26].
- Wrong points tagged after copying a VAV map between models -> instances differ by family (fan BO5 on SimplyVAV, BO6 on BAC-9001) and FlexStat instance meanings changed with firmware (AV40) -> map per model family and read Object_Name [VERIFIED 17,18,33,36].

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
26. SimplyVAV PICS Rev A (03-14-14) and BTL Listing 24127: https://www.bacnetinternational.net/catalog/manu/kmc%20controls/PIC_SimplyVAV_BAC-8xxx_RevA.pdf ; https://www.bacnetinternational.net/btl/listings/kmc%20controls/BTL_Listing_24127_KMC_SimplyVAV.pdf
27. BTL Listing 23910, KMC FlexStat: https://www.bacnetinternational.net/btl/listings/kmc%20controls/0pq87h-BTL_Listing_23910_KMC_Flexstat.pdf
28. KMC, Guide for Troubleshooting MSTP Network w/ Multimeter: https://www.KMCcontrols.com/wp-content/uploads/kmc_documents/Guide-for-Troubleshooting-MSTP-Network-w-Multimeter_5-18.pdf
29. KMC TB210331A AppStat Network Comm Diag: https://www.KMCControls.com/wp-content/uploads/kmc_documents/TB210331A_AppStat-Network-Comm-Diag.pdf
30. KMC Commander, Protocol Settings: https://docs.kmccommander.com/Content/Settings/Protocol-Settings.htm
31. KMC blog, Introducing KMC Connect Lite: https://www.kmccontrols.com/blog/introducing-kmc-connect-lite/
32. r/BuildingAutomation "KMC with Niagra opinions" (mirror copy, practitioner): https://lr.in.psf.lt/r/BuildingAutomation/comments/1hddh7w/kmc_with_niagra_opinions
33. KMC BAC-9000 Installation Guide 921-019-01N: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/IO_BAC-9000_92101901N.pdf
34. KMC BAC-9300 Series Installation Guide 925-019-02G (mirror): https://manualmachine.com/kmccontrols/bac9301rtu/22775668-installation-manual
35. KMC BAC-9300ACE Installation Guide 925-019-08B: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/IO_BAC-9300ACE_B.pdf
36. KMC FlexStat Control Basic Programs Reference R1304: https://www.KMCcontrols.com/wp-content/uploads/kmc_documents/FlexStat_Control_Basic_Programs_Reference_R1304.pdf
37. KMC BAC-19xxxx FlexStat Application Guide AG200824C: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/AG_BAC-19xxxx_Application_Guide_AG200824C.pdf
38. BTL Listing 31362, KMC Conquest II: https://www.bacnetinternational.net/btl/listings/kmc%20controls/BTL_Listing_31362_KMCControls_ConquestII.pdf
39. BTL Listing 31358, KMC BAC-5051AE: https://www.bacnetinternational.net/btl/listings/kmc%20controls/BTL_Listing_31358_KMCControl_ConquestII.pdf
40. KMC Firmware Upgrade Tool Installation and Operation Rev H: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/INSTALLATION-AND-OPERATION-Firmware-Upgrade-Tool-RevH.pdf
41. KMC TB250619 Converge GFX End-of-Life: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/TB250619_KMC-Converge-GFX-End-of-Life-Announcement.pdf
42. KMC Workbench datasheet 910-035-14D: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/DS_KMC_Workbench_91003514D.pdf
43. KMC product page BAC-9311C-AFMS (Airflow Measurement System): https://kmccontrols.com/product/bac-9311c-afms
44. KMC BAC-93x1A datasheet S92503508D: https://www.kmccontrols.com/wp-content/uploads/kmc_documents/DS_BAC-93x1A_S92503508D.pdf
45. KMC application note AN0404A Rev B (planning BACnet networks): https://www.KMCcontrols.com/wp-content/uploads/kmc_documents/AN0404A_RevB.pdf
46. KMC SimplyVAV BAC-8000 datasheet 91503504L (2025; family still current, COV not mentioned): https://kmccontrols.com/wp-content/uploads/kmc_documents/DS_BAC-8000-91503504L_2025.pdf
47. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)

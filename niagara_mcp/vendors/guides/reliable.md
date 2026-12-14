Reliable Controls field guide: MACH-ProSys / MACH-ProCom, MACH-ProWebSys / MACH-ProWebCom, MACH-Pro1/Pro2, MACH-ProPoint expansion I/O, MACH-ProZone, MACH-ProAir (VAV), MACH-ProLight, MACH-ProView, RC-FLEXair / RC-FLEXone, SMART-Space Controller, and the RC-Studio / RC-WebView / RC-RemoteAccess / RC-Archive software.
None of it is Niagara-based. Field controllers: the MACH-Pro and RC-FLEX families. Workstation / servers: RC-Studio (B-AWS), RC-WebView (B-OWS), RC-RemoteAccess (B-RTR, B-SCHUB).
Naming correction: the programming language is **Control-BASIC**, not "RCL" [VERIFIED 10, 11, 12]. The legacy protocol is **RCP** (Reliable Controls Protocol) [VERIFIED 9].
Tools: RC-Studio (programming, graphics), RC-Toolkit (MSet addressing, OS Send firmware, Network Diagnostics, Panel File Utility).

## Identify it on the network

- BACnet vendor ID **35 = "Reliable Controls Corporation"** (Victoria, BC) [VERIFIED 1].
- Seen on the wire (Steve Karg capture library, TestRun4_-_Outside_of_Router.pcap [23]): three Reliable devices answered with vendor ID 35, Vendor_Name `Reliable Controls Corporation` and a **Model_Name**: `MACH-ProSys` (Firmware_Revision `7.06.14765|01,01|--,--|--,--|--,--|--,--|--,--|--,--|--,--`, Max APDU 1476, segmented both ways, protocol rev 4; Application_Software_Version was not read), `MACH2` (Firmware_Revision `6.43 ` with a trailing space, Max APDU 480, protocol rev 2) and `ETHER-Link` (`6.64 `, Max APDU 1476, rev 4) [VERIFIED 23]. A second capture (softdel-BTL, 2006) shows an `ETHER-Link` with vendor ID 35 and no strings read [VERIFIED 23]. So Reliable controllers do report Model_Name, and `MACH-ProSys` is the literal string the `prosys` line matches. Current products report it too: internet-scan banners show `MACH-ProWebCom`, `MACH-ProWebSys`, `MACH-ProCom` and `MACH-ProSys` as Model_Name [VERIFIED 24, internet-scan banners], so the model names in the first column below are what the wire carries, not just catalogue wording. `MACH2` and `ETHER-Link` are older products with no product line here; vendor ID 35 still claims them.
- The ProSys Firmware_Revision is composite: `version.build`, then `|`-separated module pairs. The release is the leading dotted number (`7.06`; `14765` is a build). niagara-mcp's version parser takes the first dotted run (7.06.14765, compared as 7, 6, 14765), so a rule such as 7.50 compares against 7.06 and fires correctly (unit check in tests/unit_checks.py). Whether the `7.06` here is the same scale as the "firmware 7.50" in the MACH-ProAir guide is not stated [UNVERIFIED]. The BTL listings below print one "N.NN" software version per product (8.02, 8.04, 8.08 ...); that a v8 panel's Firmware_Revision starts with that number is LIKELY, not seen.
- BTL listing text does not print Model_Name, Application_Software_Version or the numeric vendor ID, and no Reliable PICS was readable (re-checked 2026-12-06 and 2026-12-13); the wire evidence is the capture and the banners above. The orderable-number patterns the bolt-on also matches (MP-S, MPW-S, MPZ-..., RCFA ...) are a guess at what those devices report; the banners suggest the long names are what devices send. MACH-ProZone, ProAir, RC-FLEX and the rest were not in the banner facet [UNVERIFIED]. Unconfigured MPA controllers use their model name as device name [VERIFIED 7, 6].

| Product | Models | Version | BTL | Profile | Date |
|---|---|---|---|---|---|
| MACH-ProSys / MACH-ProCom | MP-S, MP-S-H / MP-C | 8.08 | 30209 | B-BC | Sep 2015 |
| MACH-ProWebSys / ProWebCom | MPW-S, MPW-S-H / MPW-C | 8.08 | 30210 | B-BC (also B-OWS) | Sep 2015 |
| MACH-Pro1 / Pro2 | MP1, MP1-H / MP2, MP2-H | 8.02 | 30208 | B-BC | Sep 2014 |
| MACH-ProZone | MPZ-44/48/84/88 | 8.04 | 30443-1 | B-BC | May 2019 |
| MACH-ProAir | MPA series (9 models) | 8.04 | 30444-1 | B-BC | May 2019 |
| MACH-ProLight | MPL-44U ... MPL-88GE | 8.02 | 30365 | B-BC, B-LD | Nov 2018 |
| MACH-ProView / ProView LCD | MPV, MPV-R / MPV-L, -R, -OD | 8.24 / 8.18 | 30167 / 30609 | B-BC (LCD also B-OD) | Jan 2017 |
| RC-FLEXair / RC-FLEXair-M | RCFA / RCFA-M (8 each) | 1.1.1 / 1.5.2 | 30883 / 31314 | B-BC | May 2022 / Dec 2024 |
| RC-FLEXone-M | RCFO-M-242/444/646/848 (+ -C, -H, -C-H) | 1.5.3 | 31342 | B-BC, rev 19 | Dec 2024 |
| SMART-Space Controller | SSC, SSCE, SSCP, SSC2-32/44/45 | 8.10 | 25167 | B-GEN | May 2015 |
| RC-Studio | RC-ST3 | 3.6 | 30170 | B-AWS | Jul 2017 |
| RC-WebView | RC-WB3 | 3.13.3 | 30710 | B-OWS | Sep 2015 |
| RC-Archive | RC-AR3-200 ... S5000 | 3.0 | 23931 | B-GEN | Nov 2012 |
| RC-RemoteAccess | RC-RA3 | 3.7 | 31331 | B-RTR, B-SCHUB | Mar 2025 |

All rows [VERIFIED 2]. PICS links on the BTL site are placeholders, so no Reliable PICS was readable [VERIFIED 2, 5].

- MACH-ProPoint expansion: MPP-IO, MPP-IO-H, MPP-IO-U, MPP-IO-U-H, MPP-I, MPP-O, MPP-O-H; up to 7 per MACH-ProSys (max 180 in / 120 out) [VERIFIED 10]. Not documented: whether a ProPoint shows up as its own BACnet device.
- MACH-ProSys/ProCom 8.08: B/IP + BBMD, Ethernet, MS/TP master 9600-76800, router; COV-A, COV-B, DS-COVU-B; DS-WPM-B but no WPM-A; **no segmentation BIBBs listed**; protocol rev 14 [VERIFIED 3].
- The same listing has MSO and MSV but **no Multi-State Input object type**, so multistate points in these panels are outputs or values [VERIFIED 3].
- RC-FLEXone-M 1.5.3: MS/TP master 9600-76800; DS-COV-A/B, DS-COVU-A/B; object types include Global Group, Group, Network Port, Trend Log Multiple; rev 19 [VERIFIED 4]. MS/TP is the only data link in the BTL listing: the Ethernet / IP behaviour below comes from the user guide and cannot be BTL-cited [VERIFIED 4, 11].
- MACH-ProSys hardware: B/IP x 2, Ethernet, MS/TP and PTP; 2x EIA-485 (76.8 kbps max); EIA-232 115.2 kbps; Modbus RTU/TCP master (128 slaves) and slave; SNMP, SMTP (TLS), SNTP, DHCP [VERIFIED 10].
- **Max APDU and segmentation window: not documented.** Read Max_APDU_Length_Accepted (62) and Segmentation_Supported (107) from the device.
- No proprietary object types are listed; RC-FLEX uses proprietary *properties* (see Diagnostics) [VERIFIED 11, 12].
- SMART-Sensor SS3-E: addresses 1-16 on four-wire SMART-Net, 10 programmable objects, optional -J jack to the host's MS/TP; configured through its host. Whether it is its own BACnet device is not stated [UNVERIFIED 18; searched 2026-12-06: SS3-E product page, RC-FLEXone guide pp.29-30 and 59]. SMART-Net port: 16 sensors on MACH-ProSys [VERIFIED 10], 8 on RC-FLEX [VERIFIED 11, 12].

## Addressing and MS/TP

### Device ID and MAC
- MS/TP MAC 1-127 (SMART-Space Controller 1-254). Unconfigured units ship with no MAC and temporarily use the "Configuration MAC" [VERIFIED 6, 12].
- Device ID 1-4,194,302. **"Do not use device ID 0"** (it causes problems with older BACnet software) [VERIFIED 11, 12].
- MSet **Device ID Auto Fill**: Device ID = Base Address + MAC # (MS/TP) or Base Address + Node # (IP, Node 1-255) [VERIFIED 12]. A Device ID set in MSet "will not change if the subnetwork host panel # is changed" [VERIFIED 7].
- The older MACH-ProAir guide gives the Device ID range as 0 to 4,194,302; the bolt-on follows the later RC-FLEX "do not use 0" statement [VERIFIED 7, 11].

### Default numbering conventions

| Product / tool | Rule | Tag |
|---|---|---|
| Setup Tool / SS-L (older MACH-Pro) | main network device = 1000 x MAC; subnet A = 1000 x Host# + MAC; subnet B = 1000 x Host# + 200 + MAC; a subnet controller that cannot reach its host falls back to 1000 + MAC | [VERIFIED 6, 7] |
| MACH-ProCom / ProWebCom | default device number = 1000 x Network Host # (Host 1-255) | [VERIFIED 9] |
| MACH-ProCom "Default System Network Numbers" | BACnet Main = Host# x 100; Sub A = Host# x 100 + 1; Sub B = Host# x 100 + 2 | [VERIFIED 9] |
| MACH-ProView | default device 100000; with Default System Network Numbers device = Host# + 100000; networks 20 (BACnet/IP1, UDP 47808) and 30 (BACnet/IP2, UDP 47809) | [VERIFIED 8] |

The bolt-on's network notes use these: device ID 0 (warn), more than one device at 100000 (warn), and on networks numbered Host# x 100 + 1 / + 2 it lists (info level) devices that break the Setup Tool / SS-L pattern Host# x 1000 (+200 on Sub B) + MAC when a neighbour follows it. Each convention is documented [VERIFIED 7, 9]; no document states the network-number and device-number rules together, so matching a site against both is an inference [LIKELY]. Sites commissioned with RC-Toolkit MSet (Base + MAC) legitimately do not fit, nor does a controller on the 1000 + MAC fallback, so treat the note as a prompt to look, not a fault.

### MS/TP settings
- Subnetwork MAC 0 is the router port; Max Info Frames 20; Max Masters 127; up to 126 masters / 200 slaves per network [VERIFIED 9].
- RC-FLEX auto-detects baud, listening at 76800 first; Reliable recommends fixing the baud in MSet [VERIFIED 11, 12].
- MACH-ProSys EIA-485 ports: 76.8 kbps max [VERIFIED 10].
- RC-Toolkit Network Diagnostics MS/TP view shows "Link speed", "Baud changes", "Total UART errors" [VERIFIED 12].
- Not documented: bias/EOL details.

### IP defaults
- MACH-ProCom/ProWebCom and MACH-ProView ship at **192.168.1.200 / 255.255.255.0, gateway 192.168.1.1** [VERIFIED 8, 9].
- RC-FLEX: DHCP, falling back to 169.254.0.0/16 link-local [VERIFIED 11, 12].
- RC-FLEX has two Ethernet ports with RSTP: do not connect the RSTP recovery link on a working network before it is configured [VERIFIED 11, 12].

## Programming workflow

- Language: **Control-BASIC** ("User programmable control strategy in a readable, BASIC-like language") [VERIFIED 10, 11, 12]. Programs are written and downloaded with RC-Studio (syntax highlighting) [VERIFIED 15].
- Control-BASIC limits:

| Product | Programs | Other | Tag |
|---|---|---|---|
| MACH-ProSys | 128 x 3200 bytes | 1024 variables, 1536 Net Ins / 512 Net Outs | [VERIFIED 10] |
| MACH-ProCom | - | max 2040 BACnet objects | [VERIFIED 9] |
| MACH-ProZone | 3.2 KB per program, 8.5 KB total | 128 objects | [VERIFIED 6] |
| RC-FLEXair | 64 x 6400 bytes | 256 values, 256 Net Ins / 128 Net Outs | [VERIFIED 12] |
| RC-FLEXone | 64 x 6400 bytes | 512 values | [VERIFIED 11] |

- RC-FLEX supported statements: ALARM, ALARM-TYPE, DALARM, ON-ALARM, CALL, CLEAR, CLOSE, DECLARE, DISABLE, ENABLE, END, FOR, GOSUB, GOTO, IDLE, IF/IF+/IF-, LET, NEXT, ON, OPEN, RELINQUISH, RETURN, SET-PRIORITY, START, STOP, WRITE, REM. An unsupported statement (PRINT, PHONE, ON-ERROR ...) makes the program exit with Exit = Yes [VERIFIED 12].
- Standard applications come from the Support Center "Standard App Builder" (dealer login) [VERIFIED 11].
- Firmware: RC-Toolkit **OS Send**. Backup/Restore Device(s) is on by default; stages are pan backup, kernel, firmware, pan restore; use "Retry Selected" on failure [VERIFIED 6].
- RC-FLEX USB: firmware 1.5+ uses NCM, 1.4.1 and earlier RNDIS [VERIFIED 12].
- Clearing the database deletes trend logs, alarm buffers, Net Ins/Outs and programs: back up the panel file first [VERIFIED 12].

### Standard application point names

RC-FLEXair / MACH-ProAir built-in VAV objects [VERIFIED 12, 7]. Names are prefixed with the device name (guide example: device 1002 -> `VAV1002-VP`):

| Object | Suffix | Meaning |
|---|---|---|
| AI4 | -VP | velocity pressure |
| AI5 | -DMP-POS | damper position 0-100 % |
| BI6 | -DMP@END | damper at end stop |
| MO7 / AO7 | -DMP | damper command (multistate by default, or analog) |
| BO8 | -CW-CLS | Yes = clockwise to close |
| AV1 | -DIAM | duct/box diameter |
| AV2 | -FLO-CAL | measured flow for calibration (resets to 0 after K is set) |
| AV3 | -CAL-K | calibration constant K (typically 0.5-1.0) |
| AV4 | -FLO | volumetric flow |
| AV5 | -FLO-SP | flow setpoint |
| BV6 | -FLO-CTRL | must be Yes for VAV flow control |
| AV7 | -FLO-DB | deadband, default 10 % of SP |
| AV28 | DMP-SP-OVR / D-OVR | override mode 1 Auto ... 8 Open damper |
| AV29 | FL-OVR | manual setpoint for modes 4-6 |

- Flow = sqrt(DP) x 4005 x box area x K [VERIFIED 12].
- Automatic trend logs append `-TL` / `-RTL` (e.g. `AH1-MAD-TL`) and cannot be deleted [VERIFIED 11].
- The bolt-on reads FLO as flow and CW as "clockwise" (not condenser water) on these lines, and leaves the calibration objects (-CW-CLS, -DIAM, -FLO-CAL, -CAL-K, -FLO-DB) out of tagging.
- Not documented: object names of other standard applications.

## Tools and files

| Tool | What it does | Files / notes |
|---|---|---|
| RC-Studio (RC-ST3) | B-AWS; programming, HTML5 graphics via RC-GrafxSet (.bmp/.jpg/.png backgrounds), Point Report worksheets; Windows 10-11 / Server 2016-2022 | [VERIFIED 15]; v3.7 released (date not shown) [VERIFIED 16] |
| RC-Toolkit | MSet (addressing, baud, Device ID Auto Fill, RCP enable), OS Send, Network Diagnostics, Panel File Utility | [VERIFIED 12] |
| Panel file | **`.pan`**, in the `pan` subfolder of the job directory; OS Send backups go to `C:\ProgramData\Reliable Controls\RC-Toolkit\pan\` | [VERIFIED 7, 9]; router-model panel files restore only to router models [VERIFIED 8] |
| RC-WebView 3.16.1 | exports Job File assets as a `.zip` job package for RC-Studio | [VERIFIED 14] |

- Not documented: points-list CSV/Excel export columns; RC-Studio licence model.

### Compatibility and upgrade rules

| Product | Rule | Tag |
|---|---|---|
| MACH-Pro v8 | needs an MSet setting to talk legacy RCP; v7 does RCP and BACnet | [VERIFIED 9] |
| MACH-ProAir | RC-Toolkit 2.50+, RC-Studio Update 1.76+; host MACH-Pro firmware 7.50+ for BACnet alarms | [VERIFIED 7] |
| MACH-ProZone | RC-Studio 2.0 Update 1.70+; OS Send needs RC-Toolkit 2.0 2.46+ | [VERIFIED 6] |
| RC-FLEX | COV_Notification_Mode needs "8.31+" (as printed in the guide); Alarm_Recurrence_Delay 1.5+; Object_Instance 1.5.1+ | [VERIFIED 11] |
| RC-FLEX USB | 1.5+ NCM, 1.4.1 and earlier RNDIS | [VERIFIED 12] |
| RC-WebView | BACnet File Services need RC-Studio 3.6.1+ | [VERIFIED 13] |
| Panel files | router-model files only to router models | [VERIFIED 8] |

The bolt-on checks the device-side ones against reported firmware (`compat_v8_rcp`, `compat_host_mpa_alarms`, `compat_flex_*`). Not documented: MACH-Pro v8 release notes or known-bad upgrade paths.

## Priorities and overrides

- Reliable point status 3 "Priority override" is shown for an override at any "priority other than 8 or 10" [VERIFIED 11, 12].
- Writing 0 to piPP_Point_Status (:1338) returns the point to automatic and "relinquishes all priorities except 1 (Life safety), 6 (Minimum off/on time), and 10 (Auto)" [VERIFIED 11, 12].
- The same write clears the Out_Of_Service flag on outputs and values. On inputs, calendars, programs, loops and schedules it only returns the object to automatic (no priority array involved) [VERIFIED 11, 12].
- Control-BASIC has RELINQUISH and SET-PRIORITY statements (listed, syntax not described in the readable guides) [VERIFIED 12, 7].
- Operator overrides sit at **8**: MACH-ProView LCD Manual "The priority is 8", and a Timed override's "priority 8 is relinquished when the timer expires"; the SMART-Space Controller Hand/Off/Auto OFF and ON command the output "at a priority of 8" [VERIFIED 8, 21].
- **10** is the default write priority, shared by operator changes made in Auto and by Control-BASIC (last write wins): "at the default priority of 10" [VERIFIED 21, 8].
- ProView LCD "Edit in View" modes: No / Auto (priority 10) / Timed (priority 8) / Manual (priority 8, LISTview only) [VERIFIED 8].
- Reliable's own MACH-ProAir VAV program uses **9** for manual damper control: "Set priority 9 to override automatic (priority level 10) motor control", then relinquishes it to go back to normal [VERIFIED 7].
- Not stated in any readable source: the priority RC-Studio's own override uses and the RC-FLEX HOA-switch priority [UNVERIFIED; RC-Studio manual not readable, 2026-12-06]. 8 is also BACnet's standard Manual Operator slot, so 8 is the consistent reading.

| Priority | Reliable use | Survives Reliable "return to auto"? |
|---|---|---|
| 1 | Life safety | yes [VERIFIED] |
| 6 | Minimum on/off time | yes [VERIFIED] |
| 8 | operator Manual / Timed override (ProView LCD, SSC HOA) [VERIFIED 8, 21] | **no** [VERIFIED] |
| 9 | manual damper control in the MACH-ProAir standard VAV program; shown as "Priority override" [VERIFIED 7, 12] | **no** [VERIFIED] |
| 10 | Auto, the default: operator-in-Auto and Control-BASIC writes [VERIFIED 8, 21] | yes [VERIFIED] |
| any other | shown as "Priority override" | no (except 1, 6, 10) |

- What it means for niagara-mcp (writes at 8 by default): **an MCP write at 8 shares the operator's slot.** It replaces an operator Manual or Timed override already there, and a later operator override replaces it [VERIFIED 8, 21 for the priority numbers].
- **A Timed override running out releases the slot**: the panel relinquishes priority 8 when the timer expires, so an MCP value written into slot 8 while an operator's timer was running goes with it, with no message to the MCP [VERIFIED 8 for the relinquish; the effect on a value written since is expected, not device-tested].
- **A Reliable "return to auto" wipes it** [VERIFIED 6, 8, 11, 12 for the priority numbers; that RC-Studio's button is the :1338 write is inferred, and :1338 is documented for RC-FLEX only].
- Do not move the MCP to 10: that is the default Auto / Control-BASIC slot. Priority 9 (or 7) shows as "Priority override", is still cleared by return to auto, and 9 is where the MACH-ProAir VAV program puts manual damper control [VERIFIED 11, 12, 7]. Moving off 8 only avoids the slot-8 collision.
- Read Priority_Array before writing (`override_sweep` or `get_priority_array`): a value already at 8 that the MCP did not place is probably an operator's Manual or Timed override. Tell the site's operators when an MCP override is in place.
- The bolt-on gives this as two info findings (`return_to_auto`, `operator_slot_shared`). It cannot yet name the points whose slot 8 is taken, because vendor checks are not handed the priority arrays.

## Diagnostics

### RC-FLEX proprietary properties [VERIFIED 11, 12]

| Prop # | Name | Use |
|---|---|---|
| 1111 | Motor_Calibration | -1 trigger, 0 disabled, 1 automatic, 2 in progress |
| 1119 | HOA_Switch | values not documented |
| 1329 | Allow_Quick_Connect_Mode | default True |
| 1330 | Auto_Log_Reference | the object's automatic trend log |
| 1338 | piPP_Point_Status | 0 Auto, 1 Timed override, 2 Manual, 3 Priority override, 4 Out of service (outputs only), 5 Overridden HOA off, 6 Overridden HOA hand |
| 1360 | COV_Notification_Mode | 0 unique Net Outs, 1 consolidated |
| 1362 / 1363 | Net_Ins_Error_Count / Net_Outs_Error_Count | network input/output comm health |
| 1364 / 1366 / 1367 | Port_Status / Port Speeds / Port STP State | Ethernet ports (array 1 = ETH1, 2 = ETH2) |
| 1368 / 1369 | LLDP Enable / (Redundancy) Alarm Enable | |
| 1371-1376 | Neighbor ID / Name / Location / IP / MAC / Description | LLDP, up to 5 neighbours |
| 1378 / 1379 | Reset_on_Start / Reset_on_Stop | loop integral |
| 1382 | Event_Transition_Count | write 0 to reset |
| 1390 | Alarm_Recurrence_Delay | seconds; fw 1.5+ |
| 1395 | Object_Instance | fw 1.5.1+ |

- Health to watch: :1362 / :1363 error counts, :1364 Port_Status, :1338 point status (anything not 0 = not in auto), :1382 event transitions [VERIFIED 11, 12]. Not documented: thresholds. These are properties, so niagara-mcp must read them by property number; they are not objects the bolt-on can find by name.

### Other
- System alarms: "No Program", "SMART-Sensor Offline", "Stale Wireless"; device-offline alarms are raised by the host MACH-Pro [VERIFIED 6, 7].
- MACH-ProZone: 16 intrinsic alarms active max; the 17th drops the oldest [VERIFIED 6].
- Memory: "DB Remaining" and "Trend Remaining" (worksheets) [VERIFIED 6].
- RC-Toolkit Network Diagnostics MS/TP: Link speed, Baud changes, Total UART errors [VERIFIED 12].

## Web and other APIs

- RC-Studio can read and write analog and binary values on other vendors' BACnet controllers but cannot program or schedule them (Reliable's support FAQ) [VERIFIED 22]. It does not replace a Niagara supervisor for third-party devices.
- **RC-WebView 3.16.1 RESTful API** (released 15 May 2025): reads and writes controller data [VERIFIED that it exists, 14, 19]. Endpoints, auth, licensing and docs are **not public**; the bolt-on has no API actions.
- RC-WebView server: Windows Server 2016-2022, SQL Server 2014-2019, TLS 1.2, AD single sign-on; licence up to 500 IP connections per server; 12-month update subscription, keeps working after it lapses [VERIFIED 13].
- MACH-ProWeb controllers: onboard web server on HTTP 80; FTP 21 + passive 3000-3020 for resource transfer. After a Clear Port Setup they need an OS Send to restore the web server [VERIFIED 9, 17]. No JSON/XML API documented for it.
- Modbus RTU/TCP master and slave on MACH-ProSys [VERIFIED 10]; Modbus on MACH-ProView router models only [VERIFIED 8].
- Default credentials: user **"longview" with a blank password** on the RC-FLEX host and RC-Toolkit on MACH-ProView; MACH-ProView Wi-Fi SSID "MACH-ProView_Wi-Fi" [VERIFIED 8, 12]. Treat as a security finding.

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 25]: `MACH-ProSys` `8.31.5|01,10|01,07|`, `MACH-ProWebSys` `8.30|01,10`, `MACH-ProWebCom` `8.31.4` and `7.80`, and `MACH-ProZone MPZ-88` `8.05.4` (Vendor_Name `Reliable Controls Corporation`). Firmware_Revision is the release, sometimes followed by `|`-separated module versions; the parser reads the leading number.

## Commissioning checklist

1. Confirm vendor ID 35 and the model; read Max APDU (62) and Segmentation_Supported (107) since no PICS is published [VERIFIED 1, 2].
2. Set MAC (1-127; SSC 1-254) and Device ID in RC-Toolkit MSet; never Device ID 0 [VERIFIED 6, 11, 12].
3. Decide the numbering plan: Device ID Auto Fill (Base + MAC / Node) or Default System Network Numbers (Host# x 100, +1, +2) and stick to it across the site [VERIFIED 9, 12].
4. Fix the MS/TP baud in MSet rather than leaving RC-FLEX on auto-detect [VERIFIED 11, 12].
5. MS/TP: router port at MAC 0, Max Masters 127, Max Info Frames 20 unless the site needs otherwise [VERIFIED 9].
6. IP: move every MACH-ProCom/ProWebCom/ProView off 192.168.1.200 before adding the next; check RC-FLEX did not fall back to 169.254 [VERIFIED 8, 9, 11, 12].
7. RC-FLEX ring: commission each controller before connecting the RSTP recovery link; do not leave USB connected on a live network [VERIFIED 11, 12].
8. Change the default "longview" / blank login and the MACH-ProView Wi-Fi [VERIFIED 8, 12].
9. VAV (MPA / RC-FLEXair): set -DIAM, run calibration (-FLO-CAL then -CAL-K), set -FLO-CTRL to Yes [VERIFIED 12].
10. Check tool versions against the compatibility table (MPA: RC-Toolkit 2.50+, RC-Studio Update 1.76+, host 7.50+) [VERIFIED 7].
11. Back up every panel file (.pan) before OS Send or a database clear [VERIFIED 6, 12].
12. Before an MCP override, read the priority array (slot 8 may already hold an operator's Manual or Timed override) and tell operators that a Reliable "return to auto" will clear it [VERIFIED 8, 11, 12, 21].

## Known problems

- MCP override vanished -> an operator did "return to auto" in a Reliable tool, which clears every priority except 1, 6, 10 -> re-apply and agree a process with the site [VERIFIED 11, 12].
- MCP override at 8 vanished with nobody pressing anything -> an operator's Timed override was in slot 8 and its timer ran out, which relinquishes priority 8 -> check the priority array before writing [VERIFIED 8 for the relinquish; effect on an MCP value not device-tested].
- Operator's manual override replaced -> the MCP wrote at 8, the same slot -> release it and agree who holds the point [VERIFIED 8, 21].
- Point shows "Priority override" in RC-Studio -> something wrote at a priority other than 8 or 10 [VERIFIED 11, 12].
- RC-FLEX MS/TP drops or changes speed -> baud auto-detect -> fix the baud in MSet [VERIFIED 11, 12].
- Ring network goes down while commissioning -> RSTP recovery link connected too early, or USB left plugged in -> disconnect and configure first [VERIFIED 11, 12].
- Outputs go to zero on power cycle, then resume [VERIFIED 12].
- Programs, trends and alarms gone -> database was cleared -> restore the .pan backup [VERIFIED 12].
- Front end misbehaves with a Reliable device -> device ID 0 -> renumber [VERIFIED 11].
- Multistate value looks off by one -> Reliable multistates start at 1 [VERIFIED 6].
- MACH-ProWeb web page gone after Clear Port Setup -> needs an OS Send [VERIFIED 9, 17].
- Panel file will not restore -> router-model files only go to router models [VERIFIED 8].
- Older RCP panels cannot talk to a v8 controller -> enable RCP in MSet [VERIFIED 9].
- Oldest intrinsic alarm disappears on an MPZ -> 16 active max; the 17th drops the oldest [VERIFIED 6].
- Laptop cannot see RC-FLEX over USB -> wrong USB network driver for the firmware (RNDIS up to 1.4.1, NCM from 1.5) [VERIFIED 12].
- Forum discussion: hvac-talk has "RC Studio" and "Reliable Control" threads, and one titled "Question on bringing Reliable Controls into Tridium using BACnet"; content not read: hvac-talk refused the fetch (client_error) on 2026-12-06 [UNVERIFIED 20]. No practitioner problem seen in two or more places was found for Reliable into Niagara; that is a gap in the research, not a clean bill.
- Not covered by the bolt-on (no public detail): RC-WebView REST endpoints; lifecycle status of MACH-Pro1/Pro2 and ProWebSys; whether MACH-Pro 8.x exposes :1338; SET-PRIORITY / RELINQUISH syntax (RC-Studio help).

## Sources

1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. BTL listed products, Reliable Controls: https://www.bacnetinternational.net/btl/?m=10
3. BTL Listing 30209, MACH-ProSys/ProCom: https://bacnetinternational.net/btl/listings/reliable%20controls%20corporation/BTL_Listing_30209_Reliable_MACHProCom.pdf
4. BTL Listing 31342, RC-FLEXone-M: https://www.bacnetinternational.net/btl/listings/reliable%20controls%20corporation/BTL_Listing_31342_ReliableControls_RCFLEXoneM.pdf
5. BTL product page, MACH-ProWebSys: https://www.bacnetinternational.net/btl/?p=1373
6. MACH-ProZone User Guide (2012): https://ibc.ie/wp-content/uploads/Mach-ProZone_userguide.pdf
7. MACH-ProAir User Guide: https://ibc.ie/wp-content/uploads/Mach-ProAir_userguide.pdf
8. MACH-ProView User Guide: https://ibc.ie/wp-content/uploads/Mach-ProView_userguide.pdf
9. MACH-ProCom / MACH-ProWebCom User Manual: https://manualmachine.com/reliablecontrols/machprowebcom/22312583-user-manual
10. MACH-ProSys catalog MPS-21/09/18-LD: https://serv-all.ca/wp-content/uploads/2025/06/MACH-ProSys_MP-S_B-BC.pdf
11. RC-FLEXone User Guide (30 Apr 2025): https://serv-all.ca/wp-content/uploads/2025/07/RCFO-User-Guide.pdf
12. RC-FLEXair User Guide (16 Apr 2025): https://serv-all.ca/wp-content/uploads/2025/07/RCFA-User-Guide.pdf
13. RC-WebView product page: https://www.reliablecontrols.com/products/software/RCwv/
14. Reliable press release, RC-WebView 3.16.1 (15 May 2025): https://www.reliablecontrols.com/news/releases.php?id=243
15. RC-Studio product page: https://reliablecontrols.com/RCST
16. Reliable press release, RC-Studio 3.7: https://reliablecontrols.com/news/releases.php?id=184
17. Reliable press release, MACH-ProWeb (28 Feb 2011): https://reliablecontrols.com/news/releases.php?id=83
18. SMART-Sensor EPD page: https://reliablecontrols.com/SS3-E
19. "What is an API..." by Reliable Controls, AutomatedBuildings (May 2026): https://www.automatedbuildings.com/2026/05/what-is-an-api-and-why-is-it-essential-in-building-automation/
20. hvac-talk Reliable thread titles (not read): https://hvac-talk.com/vbb/threads/894682-RC-Studio ; https://hvac-talk.com/vbb/threads/493442-Reliable-Control
21. SMART-Space Controller user manual, "Hand/Off/Auto Feature": https://manualmachine.com/reliablecontrols/smartspacecontroller/20425387-user-manual
22. Reliable Controls support FAQ (RC-Studio and other vendors' controllers): https://reliablecontrols.com/support
23. Steve Karg BACnet capture library, TestRun4_-_Outside_of_Router.pcap and part_softdel-BTL_00000_20061004114152.pcap (decoded I-Am / ReadProperty acks): https://kargs.net/captures/
24. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
25. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

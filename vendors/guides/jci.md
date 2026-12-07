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
- FX-PCA4911/PCV1930 read-only proprietary Device properties (names only, property numbers not published): CPU_USAGE, MEMORY_USAGE, OBJECT_MEMORY_USAGE, FLASH_USAGE, ESTIMATED_FLASH_AVAILABLE, COV_TRANSMITS_PER_MINUTE, BACNET_BROADCAST_RECEIVE_RATE, SAB_DEVICE_STATUS_LIST, SUPERVISOR_MAC_ADDRESS, FC_BUS_COMMUNICATION_MODE, BACNET_OID_USED, JCI_STATUS and more [VERIFIED 40].
- Not documented: default device instance before commissioning.

### PICS limits
| Product | Max_APDU_Length_Accepted | Segmentation | COV | Tag |
|---|---|---|---|---|
| FX-PCA2513-0 / PCA3613-0 (MS/TP; LIT-12013492, 2020; app SW 10.5, FW 9.0, "Revison 18") | Writable, "any value > 50"; no default printed | Window size 1, requests and responses | DS-COV-B, DS-COVP-B, DS-COVU-B listed under "not required for B-AAC" (support implied) | [VERIFIED 39] |
| FX-PCA4911 / PCV1930 (BACnet/IP) | Writable, "any value > 50" | Window size 1 | DS-COV-B, COVP-B, COVU-B | [VERIFIED 40][8] |
| FX-PCG / FX-PCV16xx/18xx (MS/TP) | No public PICS found; assumed same as PCA2513/3613 | Assumed window 1 | - | [UNVERIFIED] |
| FX20/30/60/70 supervisors (BTL-24119, SW 5.2, rev 7, B-BC, 2014) | n/a | n/a | DS-COV-A, DS-COV-B | [VERIFIED 42] |
- PCA2513/3613 Device writable [VERIFIED 39]: MAX_MASTER 4-127, MAX_INFO_FRAMES 1-255, APDU_TIMEOUT and APDU_SEGMENT_TIMEOUT 1,000-65,535 (restart), NUMBER_OF_APDU_RETRIES 2-10 (restart). Proprietary writable: COV_MIN_SEND_TIME 10-255, SEND_I_AM_RATE 60-86,400, SUPERVISORY_OFFLINE_TIMEOUT 1-255, NEXT_AVAILABLE_OID 30,000,001-41,799,991.
- Poller settings [UNVERIFIED]: honour the Max_APDU the device reports (it is writable, so sites differ); with window 1 a segmented RPM reply comes one segment per ack, so keep RPMs small on MS/TP; use COV but respect 500 COV/min per network; read COV_TRANSMITS_PER_MINUTE (where readable) as a health metric.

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
- FC bus rules (LIT-12011670, FX 14.7.2) [VERIFIED 41]: 64 devices, 3 segments, 32 per segment. MAC 0 supervisor; 1-3 reserved for JCI; 4-127 masters; 128-254 subordinates; 255 never. Max Master must match on all devices.
- Baud: "Auto (default), 9600, 19,200, 38,400, 76,800" [VERIFIED 39]. CGM, CVM and FX-PC ship at Auto baud, so at least one device (normally the supervisor, 38,400 recommended) must be fixed [VERIFIED 41].
- Not documented: bias and termination specifics for the FC bus in the research.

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
| FX version naming | FX 14.x tracks Niagara 4.x minor (14.14.2 = N4.14u2) | [VERIFIED 50][51]; as a general rule [LIKELY] |
- Not documented: a full release-mode to firmware to controller table (which modes each FX-PC accepts; what 10.5 and 10.6 map to).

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
- BACnet side: FX-PCA4911/PCV1930 expose read-only proprietary Device properties CPU_USAGE, MEMORY_USAGE, OBJECT_MEMORY_USAGE, FLASH_USAGE, COV_TRANSMITS_PER_MINUTE, BACNET_BROADCAST_RECEIVE_RATE, SAB_DEVICE_STATUS_LIST, JCI_STATUS and others; property numbers not published, so niagara-mcp cannot read them by number yet [VERIFIED 40].
- FC bus thresholds (LIT-12011670): keep each network at or below 500 COVs per minute; COV Min Send Time default 15 s (range 10-255). A wrong Max APDU "can cripple the bus" (no value given) [VERIFIED 41].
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
7. Check the CAF release mode matches the controller (10.4 CAFs do not fit MS/TP FX-PCG/PCV/PCA) [VERIFIED 46]. On a firmware change send Main Code and Boot Code first, then the CAF [VERIFIED 43]. Download through FX80/FX90 passthrough, MAP Gateway 4.2+, or direct Ethernet. If bulk SA-bus transfers fail, send Main Code then Application Code one device at a time; send wireless transfers in smaller batches [VERIFIED 17][27].
8. Do not set up peer-to-peer in Commissioning mode; it is lost after a power failure [VERIFIED 27].
9. In Commissioning mode, validate I/O, offsets, COV and polarity; run the VAV flow test / balancer tab as needed [VERIFIED 17].
10. On controllers with more than 100 AV objects, set "Use COV Min Send Time" = False so points refresh [VERIFIED 28].
11. Check the Device Information screen: SA Bus Token Loop under 1000 ms, COV Rcv under 300/min (JCI rates under 300 as high performance), Max Master 127 or lower [VERIFIED 6]. On the FC bus, fix the supervisor's baud (38,400 recommended) since FX-PC ship at Auto, make Max Master match on all devices, and keep the network at or below 500 COVs/min [VERIFIED 41].
12. Pull CAFs back to the computer with Trunk Utilities for the as-built backup [VERIFIED 21].
13. On FX90, confirm FX software is 14.13.2 or later and licences are not the October-31 demo licence [VERIFIED 13]. Supervisors on FX 14.14.1 or earlier should go to 14.14.2+ for security fixes [VERIFIED 50].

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
- CAF will not load into an MS/TP FX-PCG/PCV/PCA -> it was built or upgraded in Release Mode 10.4, which cannot be downgraded to 10.2 -> rebuild in a 10.2-compatible mode [VERIFIED 46; fix UNVERIFIED].
- FX-PCT cannot open or build F4-CGM/CVM apps -> FX-PCT has no 10.4 mode -> use CCT 13+ with an FCP licence [VERIFIED 46].
- CAF opens read-only in CCT -> different device family or release mode not upgraded -> accept CCT's upgrade prompt or switch mode [VERIFIED 44].
- Release 5.3 app will not transfer from the Release 6.0 tool -> documented exception [VERIFIED 43].
- CAFs built on Alpha/Beta CCT not upgrading -> they do not upgrade automatically to GA [VERIFIED 43][48].
- Wrong enumeration text in the field-bus engineering view -> mixed 10.x firmware on one trunk [VERIFIED 43][48].
- Firmware not transferred by CCT -> tool only sends Main/Boot Code to devices on 6.x firmware; SA-bus expansion modules may need upgrading first [VERIFIED 43].
- MS/TP bus unstable or crippled -> Max APDU set wrong, or more than 500 COVs/min on the network, or no device at fixed baud (everything at Auto) -> correct the setting, fix one device's baud [VERIFIED 41].
- After FX 14.14.4, polls run at half the expected rate -> NCCB-68988: poll frequencies previously set at double the desired value should be reset to the real value [VERIFIED 51]. "Event Detection Enable" on export descriptors is deprecated in 14.14.4 (NCCB-73634) [VERIFIED 51].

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
31. CCT Help 13.1, Object Naming and Signal Preferences: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Setting-Preferences/Setting-Preferences-Concepts/Object-Naming-and-Signal-Preferences
32. CCT Help 15.0, VAV Master and Subordinate Single Duct Peer References: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/VAV-Applications/Master-and-Subordinate-VAV-Box-Peer-to-Peer-Communication/VAV-Master-and-Subordinate-Single-Duct-Peer-References
33. CCT Help 15.0, VAV Master and Subordinate Dual Duct Peer References: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/VAV-Applications/Master-and-Subordinate-VAV-Box-Peer-to-Peer-Communication/VAV-Master-and-Subordinate-Dual-Duct-Peer-References
34. CCT Help 13.1, Sensor and Setpoint Modules: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Network-Input-Modules/Sensor-and-Setpoint-Modules
35. CCT Help 13.1, VAV Application Interconnection Modules: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/Network-Output-Modules/VAV-Application-Interconnection-Modules
36. CCT Help 13.1, N2 Compatibility Network Inputs: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/13.1/N2-Compatibility-Options/N2-Compatibility-Options-Concepts/N2-Compatibility-Network-Inputs
37. N2 VMA Application Note, Examining Units in the Point Mapping Utility: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/N2-VMA-Application-Note/Replacing-a-VMA14xx-with-a-VMA1832-Controller-on-an-NAE/Examining-Units-in-the-Point-Mapping-Utility
38. Air Handling Unit Reset Application Note LIT-12012070 (Input Attributes; Output Attributes; Application Installation): https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Air-Handling-Unit-Reset-Application-Note/Input-Attributes ; https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Air-Handling-Unit-Reset-Application-Note/Output-Attributes ; https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Air-Handling-Unit-Reset-Application-Note/Application-Installation
39. FX-PCA2513/PCA3613 PICS LIT-12013492 (Segmentation; Device object; BIBBs Annex K; Data Link Layer): https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/FX-PCA2513-and-FX-PCA3613-Protocol-Implementation-Conformance-Statement/Segmentation-Capability ; .../Standard-Object-Types-Supported/Device ; .../BACnet-Interoperability-Building-Blocks-BIBBs-Annex-K ; .../Data-Link-Layer-Options
40. FX-PCA4911/PCV1930 PICS, Segmentation Capability and Device object: https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Segmentation-Capability ; https://docs.johnsoncontrols.com/bas/r/Facility-Explorer/en-US/BACnet/IP-FX-PCA4911-and-FX-PCV1930-Controllers-Protocol-Implementation-Conformance-Statement/Standard-Object-Types-Supported/Device
41. FX MS/TP Communications Bus Technical Bulletin LIT-12011670 (2019-10-02): https://s3.us-east-2.amazonaws.com/buildingcontrolsgroup.media/downloads_1/12011670.PDF
42. BTL Listing 24119 Facility Explorer (FX20/30/60/70): https://www.bacnetinternational.net/btl/listings/johnson controls inc./BTL_Listing_24119_JCI_FXexplorer.pdf
43. CCT Help 15.0, Release Enhancements and Compatibility: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Upgrading-System-Files/Perspectives-Concepts/Release-Enhancements-and-Compatibility
44. CCT Help 15.0, Release Modes: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/User-Interface/User-Interface-Concepts/Release-Modes
45. CCT Help 15.0, Summary of Changes (page summary only): https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Controller-Tool-Help/15.0/Getting-Started/Summary-of-Changes
46. Facility Explorer CGM and CVM Equipment Controllers (F4) brochure: https://smartcontrolshvac.com/wp-content/uploads/2021/11/FX-F4.pdf
47. FX-PC Series Product Bulletin (FX-PCV1930 copy): https://cdn.lsicloud.net/gothermals/Resources/FX-PCV1930-0%20PRODUCT%20BULLETIN.pdf
48. Metasys System Configuration Guide 12.0, Compatibility rules for CCT and field controller revisions: https://docs.johnsoncontrols.com/bas/r/Metasys/en-US/Metasys-System-Configuration-Guide/12.0/Metasys-system/Metasys-system-revision-compatibility-overview/Compatibility-rules-for-CCT-and-field-controller-revisions
49. CCT Installation Instructions 14.0 (LIT-12011529), Upgrading FX PCT release 10.2 or earlier: https://docs.johnsoncontrols.com/bas/r/Johnson-Controls/en-US/Controller-Configuration-Tool-CCT-Installation-Instructions/14.0/Upgrading-CCT-and-FX-PCT-software/Upgrading-FX-PCT-release-10.2-or-earlier-software
50. FX Supervisory Family Software Release 14.14.2 (LIT-12001519): https://docs.johnsoncontrols.com/bas/api/khub/documents/2ArhMwsxfoTgk_IN_NrwVA/content
51. FX Supervisory Family Software Release 14.14.4 (LIT-12001569): https://docs.johnsoncontrols.com/bas/api/khub/documents/6vbCkDNgJX3keMQGUwD8Mw/content
52. Building Controls Group, FX 14.14.4 announcement: https://buildingcontrolsgroup.com/blogs/product-updates/facility-explorer-supervisory-family-software-release-14-14-4

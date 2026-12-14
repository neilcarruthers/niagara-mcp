Siemens Smart Infrastructure field guide: Desigo PX (PXC..D, PX Modular/Compact, engineered in Xworks Plus), Desigo PXC4 / PXC5 / PXC7 ("Desigo PXC", engineered in ABT Site) and their APOGEE-compatible PXC.A variants, Desigo room automation (PXC3, DXR1, DXR2), APOGEE (PXC Modular / PXC Compact panels, TEC / PTEC terminal controllers, Insight) and Talon.
None of these is Niagara-based. The supervisor is Desigo CC (or Insight for APOGEE); both are Siemens' own platforms.
Naming: "PXC" alone means nothing. PXC..D (e.g. PXC36-E.D) is Desigo PX; PXC4.E16 / PXC7.E400L is the new Desigo PXC; PXC7.E400.A is the APOGEE-compatible version that runs PPCL; PXC-16/24/36 and PXC Modular are APOGEE panels [VERIFIED 5,11,13,29].
Biggest trap: the APOGEE BACnet/IP port. The 2018 owner's manual gives UDP **5033** as the default [VERIFIED 28]; the 2013 application guide says the port is "usually 47808" [VERIFIED 53]. The two are not reconciled: if panels are missing, scan the other port.
Not covered by niagara-mcp (no model string to match): APOGEE MBC/MEC "Power" panels and legacy BMEC, which Desigo CC treats like third-party BACnet devices [VERIFIED 61,67]; LON-based Desigo PX (a Baudrate Niagara driver exists [LIKELY 69]); PXG3.L/.M routers and PXG3.W100 [LIKELY 70]; Cerberus fire panels, which expose Life Safety objects [LIKELY 68]; PXM50 panels.

## Identify it on the network

- ASHRAE vendor IDs: **7, 9, 22 = "Siemens Schweiz AG"**, **313 = "Siemens Industry, Inc."** [VERIFIED 1]. Former names (old Wireshark tables): 7 Landis & Staefa Division Europe, 9 Siemens Building Technologies Inc., 22 Cerberus AG (fire lineage), 313 Siemens Energy & Automation [VERIFIED 3, a copy of the 2009 ASHRAE list]. Seen on the wire: two devices at the Siemens 2011 plugfest table sent I-Am with vendor ID 7; their model and version strings were not read in the capture [VERIFIED 72].
- What devices actually report:

| Family | Reported vendor ID / name | Tag |
|---|---|---|
| Desigo PX, PXC3, DXR2, Desigo CC, Insight, PXM20 | ID **7**, "Siemens Building Technologies" | [VERIFIED 13,14] |
| APOGEE BACnet field panels (PXC Modular / Compact, fw 3.x) | ID **7**, Vendor_Name "Siemens BAU", Model_Name "Siemens BACnet EMEC" | [VERIFIED 53,54: manuals, not a live read] |
| APOGEE PXC Compact / Modular on BACnet/IP, firmware `EPXC V3.5.2` / `PXME V3.5.2` | ID **7**, Vendor_Name "Siemens Schweiz" (I-Am) or "Siemens Building Technologies" (ReadProperty), Model_Name "Siemens BACnet Field Panel" | LIKELY 76 (third-party field report); Model_Name also [VERIFIED 75, internet-scan banners] |
| APOGEE PXC Compact UEC (PXC24.2-UCM.A, fw 3.2.2) and PTEC/ATEC PICS | corporate name "Siemens Industry, Inc."; number not printed | [VERIFIED 27,55] |
| PXC4/5/7, PXC.A | not printed in BTL 31062, 31202, 31066 or the datasheets | Not documented [5,7,10,56,57] |

- PXC4/5/7 and PXC.A probably report 7 [UNVERIFIED]. No device document prints 9, 22 or 313. niagara-mcp claims all of 7, 9, 22, 313 and picks the product line from Model_Name.
- APOGEE field panels: the same manuals give Object_Name max 30 characters, Max_APDU_Length_Accepted 1497, Max_Segments 32, Segmentation_Supported BOTH; Firmware_Revision and Application_Software_Version both carry the firmware revision [VERIFIED 53,54]. "Siemens BACnet EMEC" does not tell PXC Modular from PXC Compact; niagara-mcp puts it on the APOGEE panel line.
- **Model_Name strings seen** (internet-scan banners, as aggregated by Shodan's product facet [VERIFIED 75, internet-scan banners]): `PXC4.E16`, `PXC5.E24` and `PXC7.E400S` (so on Desigo PXC4/5/7 the Model_Name is the type designation, as the catalogue prints it); `PXC100-E.D` (Desigo PX; the same banners give hardware `HW=V3.00`); `PXG3.L` and `PXG3.L-1` (the Desigo BACnet router; no product line matches them); `Desigo CC`; and `Siemens BACnet Field Panel` for APOGEE PXC, which a second, independent source agrees with (row above). One more string has no identified product: `Siemens BACnet-Server` (several banners); treat it as vendor-only. The earlier "Siemens BACnet EMEC" is what the fw 3.x manuals say; devices on 3.5 firmware send the Field Panel string.
- Field report on DXR2 and others [LIKELY 76, third-party field report]: Model_Name `DXR2.E10PL-1`, `DXR2.E12P-1` and `DXR2.E18-1` (note the `-1` suffix; Firmware_Revision `v01.21`), a Desigo CC that answered Model_Name `Desigo CC` with two objects in its Object_List, and an Insight that answered `Insight` with one. The PICS firmware string for PXC3 is `FW=01.21.31.131;WPC=1.4.130;SVS-300.1:SBC=13.21;` (DXR2: `...110...`), Application_Software_Version "various" [VERIFIED as listed 58]. The `DXR[12]\.[EM]\d` pattern matches the `-1` forms.
- Still not documented: Model_Name for DXR1, PXC3 and PTEC (no banner or report), and whether a PXC4/5/7 Firmware_Revision matches the BTL strings below.
- Max_APDU: not extractable from any Siemens PICS read (only the APOGEE manual value above). Read Max_APDU_Length_Accepted (property 62) from the device.

### PICS / BTL summary
| Family | Document | Profile / rev | Segmentation | COV | Tag |
|---|---|---|---|---|---|
| PXC4/5/7 | BTL 31062, fw 02.20.172.27, and BTL 31202, fw 02.21.194.15 (June 2023) | B-BC all; PXC5/7 also B-SCHUB, B-RTR, B-BBMD; rev 16 | not listed | COV-A/B, COVP-A/B, COVU-B | [VERIFIED 5,56] |
| PXC.A | BTL 31066, fw 02.20.155.13 / 02.20.184.10 (Nov 2022): PXC7.E400.A, PXC4.E16.A | B-BC; PXC7.E400.A also B-BBMD, B-RTR, B-SCHUB | not listed | — | [VERIFIED 57] |
| Desigo PX | PICS CM110665en_11, FW V6, BACnet 1.12 | — | T/R, **window 4** | COV-A/B, COVP-A/B, COVU-A/B | [VERIFIED 13] |
| PXC3 / DXR2 | PICS CM110665en_06 (2016) and PICS SBC 13.21, rev 13 | — | T/R, **window 32** | COV-A/B, COVP-A/B, COVU-A/B | [VERIFIED 14,13,58] |
| Desigo CC workstation | CM110665en_11 | — | window 32 | COV-A/B, COVP-A/B | [VERIFIED 13] |
| APOGEE PXC Compact UEC | 149-837 (2012), fw 3.2.2 | B-AAC | T/R, **window 32** | COV-A/B, COVU-A/B | [VERIFIED 27] |
| APOGEE PTEC / ATEC | PICS 149-1033 (2015), rev 9 | — | **none** | — | [VERIFIED 55] |

- PXC4/5/7 models in BTL 31062: PXC7.E400L/M/S, PXC5.E24, PXC5.E003, PXC4.E16, PXC4.E16S, PXC4.M16, PXC4.M16S; data links BACnet/IP (BBMD, FD), BACnet/Ethernet, MS/TP 9600-76800, BACnet/SC hub [VERIFIED 5].
- PXC.A variants: PXC4.E16.A, PXC5.E24.A, PXC7.E400.A (S55375-C120/-C114/-C126); own PICS A6V13495554, values not readable [VERIFIED 11,12]. BTL 31066 lists only PXC7.E400.A and PXC4.E16.A and adds Command and Pulse Converter objects [VERIFIED 57]. Desigo CC can discover a PXC.A but not import it from a tools file [VERIFIED 62].
- DXR2 models: DXR2.E09/E09T/E10/E12P/E18 (IP), DXR2.M09/M09T/M10/M11/M12P/M18 (MS/TP); PXC3.E16A/E72/E72A/E75/E75A [VERIFIED 14]; the newer PICS adds DXR2.E12PX, E17C, E17CX and M12PX [VERIFIED 58]. Catalogue numbers carry suffixes (DXR2.E10PL-102B).
- DXR1 (current, one room, HVAC only, ABT Site): DXR1.E09PDZ, E09PLZ, E10PL, E10PD, E02PLZ, E02PDZ (BACnet/IP); DXR1.M09PDZ, M09PLZ (MS/TP), suffix -112/-113 [VERIFIED 59,60]. niagara-mcp matches `DXR1.` on the PXC3/DXR2 line; no DXR1 PICS was read, so segmentation and COV are not documented for it.
- PXC4/5/7 firmware strings in BTL listings [VERIFIED as listed 73]: `02.20.172.27` (BTL-31062, rev 16, no prefix); `FW=02.20.121.18-55` for PXC5.E003 and `FW=02.20.121.18-47` for PXC4.* (BTL-30812, rev 15, listed by Siemens Schweiz AG); `02.20.155.13` and `02.20.184.10` for the APOGEE-branded PXC7.E400.A / PXC4.E16.A (BTL-31066, rev 15). So the string has an **optional `FW=` prefix** and an **optional `-NN` suffix**. niagara-mcp's version parser takes the first dotted run, so `FW=02.20.121.18-55` reads as 2.20.121.18 and the `-55` is dropped (unit check). Listings print one "firmware" field; whether a device returns the same text in Firmware_Revision is not shown. No Model_Name or numeric vendor ID is printed for PXC4/5/7 in any of them.
- Desigo PX / PXC3 / DXR PICS: the vendor line reads `Siemens Building Technologies (Vendor ID 7)`, Model_Name has no value, Firmware_Revision `FW=V6` (older PICS CM110665en: `V5.00.xxx`) and Application_Software_Version `-` [VERIFIED as listed 74]. The "(Vendor ID 7)" is part of the PICS header text, not a wire reading; the wire evidence for 7 is the plugfest capture [72]. The `FW=` prefix is therefore also used on Desigo PX.
- PXC24 PICS (Siemens Industry, Inc.): model `PXC24.2-UCM.A`, firmware `3.2.2`, software revision `N/A`, no numeric ID [VERIFIED as listed 27]. The `PXC\d{2}\.\d-` pattern behind the Compact compat rules matches that literal model string.
- Firmware strings in the PXC3/DXR2 PICS: `FW_DXR2.E_V01.20.54.247`, `FW_PXC3_V01.20.54.1223` [VERIFIED 14]; newer: `FW=01.21.31.110;WPC=1.4.130;SVS300.1:SBC=13.21;` [VERIFIED 58]. Only the first dotted number is a firmware version.
- APOGEE PXC Compact for BACnet (PXC-16/24/36): B-BC on BACnet/IP or MS/TP, some MS/TP models B-AAC; BTL from firmware 3.0 [VERIFIED 29].
- Default device instance: Desigo PX Object identifier is set by XWP at commissioning [VERIFIED 18]. Not documented: factory default instances for any Siemens family.

## Addressing and MS/TP

### Desigo PXC4 / PXC5 / PXC7
- PXC7: MS/TP up to 115200 baud; up to 60 / 120 / 240 MS/TP devices for E400S / M / L [VERIFIED 7,8].
- PXC4.E16(-2) is BACnet/IP and BACnet/SC only; its RS485 port is Modbus RTU / M-Bus, **not MS/TP**. PXC4.M16 variants are the MS/TP models [VERIFIED 9,10,36].
- PXC7.E400.A: COM1-COM3 run P1 (APOGEE FLN), COM4 runs MS/TP [VERIFIED 11].
- PXC7 WAN port active from device version 1.6; the WAN port does not support BACnet/SC [VERIFIED 7,8].
- Internetwork limits: 1,500 devices and 10 IP segments; 500 devices per ABT Site project [VERIFIED 6].
- PXC5/7 can be BBMD, time master (NTP or RTC, default interval 150 min) and life-check device (polls every 5 min, recommended max 250 devices) [VERIFIED 6].

### PXC3 / DXR2
- DXR2.M.. models are MS/TP master at 9600-115200; DXR2.E.. are BACnet/IP [VERIFIED 14].

### APOGEE
- PXC Compact: MS/TP ALN and MS/TP FLN at 9600 to 115.2 kbps; P1 FLN at 4800-38.4 kbps [VERIFIED 29]. The UEC PICS lists MS/TP 9600-76800 while the spec text says 115.2k (inconsistent inside the doc) [VERIFIED 27].
- FLN needs a licence (LSM-FLN or LSM-FLN36): up to 32 FLN devices on PXC-16/24, 96 on PXC-36 [VERIFIED 29].
- **Port**: the owner's manual says BACnet/IP and Ethernet P2 default to TCP/IP port 5033 and every device on the network must use the same port [VERIFIED 28]. The application guide says the BACnet/IP MAC is the IP address plus a UDP port, "usually 47808" [VERIFIED 53]. Which one a given panel uses: read it from the panel.
- DXR1 on Ethernet: two-port switch, daisy chain of at most 20 devices; a ring needs RSTP [VERIFIED 60].
- P2 Ethernet and BACnet/IP panels cannot talk to each other directly, even on the same wire [VERIFIED 28].
- BACnet/IP ALN: up to 100 field panels, 1,000 per Insight. Field panel DNS node names max 30 characters, no spaces [VERIFIED 28].
- Changing the ALN type coldstarts the panel [VERIFIED 28].
- P1 FLN drop range before firmware 2.8.5: 0-31 networked, 0-99 standalone [VERIFIED 28].
- PTEC / TEC: MS/TP MAC is in `AO 1 CTLR ADDRESS`; factory value 255 in application 6601, 99 in application 6540 [VERIFIED 30,31].

- Not documented: bias/EOL details, max master defaults and auto-baud for any Siemens family.

## Programming workflow

### Desigo PXC4/5/7, PXC3, DXR2 (ABT Site)
- ABT Site does configuration, programming, commissioning and certificate management over WLAN, Ethernet or cloud; ABT Go is the mobile tool (commissioning, I/O test, reports) [VERIFIED 36].
- New ABT users often cannot find the PXC4/5 in the library: it is on another tab [LIKELY 51].
- DXR2 firmware comes as signed `.fmwz` files (e.g. `signed_FW_V8.0_DXR2_V01.21.172.22-6095.fmwz`, library 51_07). The DXR2 system version must match (V8.0); update from ABT Site's Application overview, "Check update" [LIKELY 50].
- Room automation: do not change interface names or access levels 6-7 in ABT Site or Desigo CC graphics break. Imported single rooms get prefix `R_` -> `R1S_` (e.g. `R1S_HvacCoord11`) [VERIFIED 15].
- PXC5.E003 object capacity needs licences; the Desigo Engineering Framework is described as licence-free [VERIFIED 36].

### Desigo PX (Xworks Plus)
- XWP: CFC programming (levels B-D); Solution Browser for locked Level-A standard solutions [VERIFIED 42].
- There is no central data store: configuration and description data **cannot be read back** from the stations; keep the project [VERIFIED 45]. Device properties changed online are lost on replacement unless re-entered in XWP [VERIFIED 18].
- LibSet versions encode the system version [VERIFIED 45].
- Limits per PXC..D: 4,000 BACnet objects; 1,400 COV server subscriptions; 400-950 COV client resources by model; trend buffers 64 KB (about 5,000 entries) [VERIFIED 44].
- Object naming (Technical Designation, TD): colon after the site, apostrophe between other levels, period before the pin, e.g. `GUB:AGeb6'Ahu3St'FanSu`. Max: site 10, object 9, pin 8, whole TD 80 characters. User Designation (UD) is optional and customer-defined [VERIFIED 19]. Whether Object_Name equals the TD or the UD: Not documented.

### APOGEE / PXC.A (PPCL)
- PXC.A and APOGEE panels run PPCL [VERIFIED 11,25].
- APOGEE point fields: System Name is unique and cannot be changed after saving; Name can change; Descriptor max 16 characters [VERIFIED 46].
- Options are LSM-* licences: LSM-FLN, LSM-IB36, LSM-SNMP, Adaptive Control [VERIFIED 28,29].
- When both protocols define a function, "the BACnet function is implemented" [VERIFIED 28].

### Standard application point names
- Desigo PX block pins (`PrVal`, `PrioArr`, `DefVal`, `StaFlg`, `OoServ`, `Dstb`) are block/property mnemonics, not object names [VERIFIED 21]. Not documented: default object lists for PXC4/5/7 or DXR2 applications.
- APOGEE BACnet PTEC: names below are the Descriptor column of the app notes; that they equal the BACnet Object_Name is [LIKELY]. Application number is in `AO 2 APPLICATION`; point numbers equal object instances [VERIFIED 30,31].

#### PTEC application 6601, VAV cooling or heating [VERIFIED 30]
| Name | Object | Meaning / default |
|---|---|---|
| CTLR ADDRESS | AO1 | MS/TP MAC, default 255 |
| APPLICATION | AO2 | app number (doc shows 6687, inconsistent with the title) |
| RMTMP OFFSET | AO3 | room temp offset |
| ROOM TEMP | AI4 | room temperature |
| HEAT.COOL | BO5 | mode, default COOL |
| DAY CLG STPT / DAY HTG STPT | AO6 / AO7 | 74 / 70 |
| NGT CLG STPT / NGT HTG STPT | AO8 / AO9 | 82 / 65 |
| RM STPT MIN / RM STPT MAX | AO11 / AO12 | 55 / 90 |
| RM STPT DIAL / STPT DIAL | AI13 / BO14 | setpoint dial / dial enable |
| SUPPLY TEMP | AI15 | |
| WALL SWITCH / DI OVRD SW | BO18 / BI19 | |
| OVRD TIME / NGT OVRD | AO20 / BO21 | hours / NIGHT |
| DAY.NGT | BO29 | occupancy, default DAY |
| CLG FLOW MIN / MAX | AO31 / AO32 | CFM, 220 / 2200 |
| HTG FLOW MIN / MAX | AO33 / AO34 | CFM |
| AIR VOLUME | AI35 | CFM |
| FLOW COEFF | AO36 | 1 |
| DMPR COMD / DMPR POS | AO48 / AO49 | % |
| MTR1 TIMING | AO51 | 95 s |
| COOL TEMP / HEAT TEMP | AO61 / AO62 | 65 / 80 |
| CLG P/I/D GAIN, HTG P/I/D GAIN, FLOW P GAIN | AO63-65, AO67-69, AO71 | |
| DO 1...DO 6 | BO41-46 | |
| DI 2, DI 4, DI 5, DI 6 | BI24, BI40, BI25, BI10 | |
| AOV 1 / AOV 2 | AO66 / AO70 | volts |

#### PTEC application 6540, unit conditioner [VERIFIED 31]
- Same naming family as 6601. Differences: `CTLR ADDRESS` AO1 default 99; `APPLICATION` AO2 shown as 6591; `MTR 3 COMD/POS/TIMING` AO37/38/39; `DO 1...DO 8` BO41-47 and BO50; `AI 3` AI30, `AI 4` AI31; `AOV1/2/3` AO32/33/34; `CLG BIAS` AO66, `HTG BIAS` AO70; `CTL TEMP` AO78; `MTR1 ROT ANG` / `MTR2 ROT ANG` AO56/57.
- niagara-mcp maps ROOM TEMP, DAY/NGT CLG/HTG STPT, DAY.NGT, AIR VOLUME, CLG/HTG FLOW MIN/MAX and DMPR COMD/POS when an APOGEE TEC line is detected [UNVERIFIED rule set derived from 30,31].

## Tools and files

| Tool | Scope | Files | Tag |
|---|---|---|---|
| ABT Site | PXC4/5/7, DXR2, PXC3, Control Point | Desigo CC imports ABT projects offline as `.s1x`; online import of PXC4/5/7 needs fw 2.20.172+ | [VERIFIED 36,20,39] |
| ABT Go | mobile commissioning | — | [VERIFIED 36] |
| ABT Pro | named only in a KNX PL-Link section title | — | [VERIFIED 42, name only] |
| Xworks Plus (XWP) | Desigo PX | EXP export (2.37+); EXP and ZIP (4.0+) | [VERIFIED 42,40] |
| Desigo CC field import | — | SiB-X XML, CSV, SIBX, EXP, XLSX, S1X, ZIP, CFG; Siemens room devices (e.g. RDB160) via EDE with a hand-edited `Hierarchy-Logical.txt` | [VERIFIED 38,41] |
| Insight / Desigo CC export utility for APOGEE BACnet | reads a field panel database; points off the naming convention land in a **Local IO** folder | — | [VERIFIED 47] |
| Desigo Configuration Module (DCM) | sales configurator; phase-out 2023-10-31 to end of 2026 | — | [VERIFIED 42] |
| DXR2 firmware | — | signed `.fmwz` | [LIKELY 50] |

- Column layouts of `.s1x`, EXP and SiB-X: Not documented. Treat them as opaque.
- Desigo CC renames on import: data point names lose spaces and `, . : ; ! ? [ ] { } / \ | * % @ $ " '` (replaced by `_`); "." in descriptions becomes `_`; ":" and "*" in UD become `;` [VERIFIED 16].

## Priorities and overrides

niagara-mcp writes at priority 8 by default. On Siemens that is the **operator** level: it collides with Desigo CC, PXM20 and web overrides, and with APOGEE OPER.

### Desigo PX output and value blocks (AO, BO, MO, AVAL, BVAL, MVAL) [VERIFIED 21]
| Priority | Desigo use |
|---|---|
| 1 | safety, local (fire, emergency off, service switch: ValSfty/EnSfty) |
| 2 | higher-level safety (smoke extraction) via CMD_CTL |
| 3 | not used |
| 4 | critical / plant protection (frost, interlocks: ValCrit/EnCrit) |
| 5 | higher-level critical via CMD_CTL |
| 6 | internal: minimum on/off times, switch-on/off delays; **not writable externally** |
| 7 | local manual (manual switch, mode selector) |
| 8 | operator: Desigo CC, PXM20, web client; XWP online test (EnOp then ValOp) |
| 9-13 | not used by Desigo |
| 14 | program value, superposed control (CMD_CTL / PWR_CTL) |
| 15 | program value, local (ValPgm/EnPgm) |
| 16 | program value from other PX via BACnet references; schedulers ASCHED/BSCHED/MSCHED |
| "17" | DefVal (relinquish default) |

- Input blocks are overridden with `OoServ` and `DefVal`, not the priority array [VERIFIED 21].
- No Siemens document names a slot for third-party overrides. `vendor_info` lists the slots this bolt-on has no use recorded for; treat that as a starting point and agree the slot with whoever looks after the system.
- Siemens' Building Operator Discovery guide sums the array up as 1-6 safety and protection, 7 delay time on/off, 8 manual operation, 9-16 program mode [VERIFIED 63]; it disagrees with the table above on slot 7.
- Not documented: whether PXC4/5/7 and DXR1/DXR2 use the same table.

### APOGEE / PXC.A
- PPCL priorities, highest to lowest: OPER, SMOKE, EMER, PDL, NONE [VERIFIED 23,24].
- APOGEE BACnet field panels (firmware 3.x), **default** map [VERIFIED 53,54: manuals, not a live read]:

| BACnet priority | APOGEE use |
|---|---|
| 8 | OPER (operator) |
| 10 | SMOKE |
| 12 | EMER (emergency) |
| 14 | PDL (peak demand limiting) |
| 15 | scheduling in manual 125-3020 (the 2013 guide puts it at 16) |
| 16 | PPCL / NONE, TEC tool |
| relinquish default | TEC application |

- **The map is configurable per panel** (System > BACnet > Priorities > Modify; the manual's example moves SMOKE to 11) [VERIFIED 54]. Check the panel before trusting the defaults: a third-party write at 10, 12 or 14 lands on SMOKE, EMER or PDL.
- Desigo CC's own priority-mapping template (example OPER = 8, table only an image) is a library setting, not the panel's slots [VERIFIED 22].
- PXC.A: no document gives its slots for SMOKE, EMER, PDL and NONE [UNVERIFIED that it follows the map above]; niagara-mcp lists 10/12/14 as "possibly" in use there.
- `RELEAS(@EMER, pt)` releases only the EMER slot; it will not release a point held at SMOKE or OPER [VERIFIED 25].
- PXC.A: priority 8 is the default write priority; only numeric, Boolean and enumerated priority arrays. P1 unbundled subpoints: two writers at 16 = last command wins; two at 1-15 = configuration error; a 1-15 writer beats a 16 writer [VERIFIED 26].

## Diagnostics

### Desigo PX
| Item | Meaning | Tag |
|---|---|---|
| `SysSta` on the Device object | DOWNLOAD_REQUIRED (STOP, no program), NON_OPERATIONAL (STOP with program), OPERATIONAL (RUN) | [VERIFIED 43]; that it is the standard System_Status [UNVERIFIED] |
| `OoServ` on the Device object | XWP sends RUN/STOP through it | [VERIFIED 43] |
| `MemStc` on the Device object | free/used D-MAP memory (XWP, Desigo CC, PXM20) | [VERIFIED 44] |
| Trend log `Reliability` = "Memory limit reached" | D-MAP RAM exhausted | [VERIFIED 44] |
| `StaFlg` OVERRIDDEN | local manual switch on an I/O module used | [VERIFIED 21] |
| System events | "Change to operating state", "Power restoration", "Restart", "Reset" | [VERIFIED 43] |
| Fatal error rule | same error 3 times in 15 min: restart, D-MAP/BACnet stop. Recover with the "ForceFWDownload" pin and reset | [VERIFIED 43] |

- These are proprietary Device-object properties; their property numbers are not published, so niagara-mcp cannot read them as health points.
- PXC5/7 life check alarms when assigned devices are unreachable (5 min cycle) [VERIFIED 6].
- Not documented: CPU-load or MS/TP statistics objects for PXC4/5/7 or APOGEE.

## Web and other APIs

- **Desigo CC Web Service Interface (WSI)** [VERIFIED 34,35]: HTTP/HTTPS; OAuth 2.0 Resource Owner Password Credentials grant at `/token`; `/heartbeat` keeps the session alive (expires after 10 min idle); push via SignalR 2.2.0; optional client certificate in header `X-ARR-ClientCert`. Limits: 100 concurrent sessions, 5,000,000 value updates/day, 20,000 value subscriptions, 250,000 event notifications/day. Self-hosted, normally behind a reverse proxy; up to 10 WSI instances per project; unsecured mode stops working after upgrading to v5.0.
  - The help names functions `subscribeValues`, `unsubscribeValues`, `read(objectReference, propertyName, maxAge)` and `executePropertyCommand`, with no URL or HTTP verb [VERIFIED 64,65]. SMC shows a per-install "Help URL" once the web application is created, so the API description is generated per site [VERIFIED 66].
  - Not documented: the read resources beyond `/token` and `/heartbeat`, and whether WSI needs its own licence. niagara-mcp has **no WSI actions** for that reason.
- Desigo CC licensing: clients and "objects in scan", checked at start and every 5 min; demo mode 30 min; courtesy mode up to 30 days [VERIFIED 33].
- **PXC4/5/7 Haystack interface** (Haystack tagging / REST API) exists [VERIFIED 36]. Not documented: endpoints, auth, licence.
- **PXC4/5/7 and DXR2 web interface** (Desigo Control Point, HTML5): commissioning doc A6V13151547 has sections on users, ports, IPv4, object view, manual overrides, firmware update [VERIFIED 37]. Not documented: default IP and credentials.
- **Building X Openness** (cloud, not on-premises): OAuth2 client credentials at `https://eu.buildingx.siemens.com/oauth/token`, bearer JWT valid 86,400 s; base `https://eu.buildingx.siemens.com/api/openness/<service>/`; old `api.bpcloud.siemens.com` until 31 Mar 2027 [VERIFIED 32].
- Modbus TCP/RTU and KNX PL-Link are PXC4/5/7 interfaces [VERIFIED 36].

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 77]: PXC4/5/7 answer Firmware_Revision as a plain dotted build with no `FW=` prefix and no suffix: `PXC4.E16` `02.22.233.30`, `PXC4.E16-2` `02.23.273.19`, `PXC4.E16S` `02.23.273.22`, `PXC5.E24` `02.23.273.19`, `PXC7.E400L` `02.24.314.2`, `PXC7.E400M` `02.21.194.36`, `PXC7.E400S` `02.23.273.16`; `DXR2.E18-1` `01.22.273.16`; `PXC3.E75A-1` `v01.21`. Desigo PX keeps the long form, with the hardware in Model_Name: `PXC100-E.D / HW=V3.00` with `FW=V6.30.026 / SBC=15.01 / FLI=06.30 / BBI=13.06 / LWI=01.10 / PMC=01.30 / STF=01.20`, `PXC001-E.D / HW=V4.01` (`FW=V6.30.066L KNX S-mode / ...`), and PX Modular as `PXC64-U + PXA30-W2 / HW=V2.00` (`FW=V6.00.314 / ...`), now matched by the desigo_px line together with `PXA40-W2`. Others seen: Climatix `C400`, `C600`, `POL908` (`11.xx`), `POS3.57` / `POS3.67` (`FW=04.60.01.13:BL=...`), `OMNI1`; Vendor_Name `Siemens Building Technologies` or `Siemens Switzerland Ltd.`

## Commissioning checklist

1. Find out the ALN protocol (P2 or BACnet) and UDP port (5033 or 47808) before scanning an APOGEE site; scan the other port if panels are missing [VERIFIED 28,53].
2. Identify the product family from Model_Name (PX vs PXC4/5/7 vs PXC.A vs APOGEE) before choosing a tool: XWP, ABT Site and Touch & Web generations are commonly confused [LIKELY 49,50,51].
3. Read Max_APDU_Length_Accepted and Segmentation_Supported from the device; keep ReadPropertyMultiple small on Desigo PX (window 4) [VERIFIED 13].
4. On Desigo PX, read `SysSta` (must be OPERATIONAL) and `MemStc` in XWP or Desigo CC [VERIFIED 43,44].
5. Before ABT work on DXR2, confirm the firmware library and system version match [LIKELY 50].
6. Before overriding, check priorities 1-7 are empty and do not assume 8 is free; Desigo CC operators use 8 [VERIFIED 21]. On APOGEE, check the panel's priority map first (defaults 8/10/12/14/16) [VERIFIED 53,54].
7. On PTEC/TEC, confirm `CTLR ADDRESS` is not still 255 (app 6601) and read `APPLICATION` to know which point table applies [VERIFIED 30,31].
8. After replacing a Desigo PX station, re-enter any device properties changed online; they are not in the XWP project [VERIFIED 18].
9. For Desigo CC online import of PXC4/5/7, firmware must be 2.20.172 or later [VERIFIED 20].
10. Always connect APOGEE operator tools to the panel with the newest firmware [VERIFIED 28].

## Known problems

- APOGEE panels missing from the scan -> they may be on the other UDP port (5033 per the owner's manual, 47808 per the application guide) -> scan the other port or check the ALN port on the panels [VERIFIED 28,53].
- Third-party override on an APOGEE panel behaves like a smoke or emergency command -> it was written at 10 or 12, the default SMOKE / EMER slots -> check the panel's priority map [VERIFIED 53,54].
- PXC5.E003 MS/TP port alarm "Configuration error" while a scan still finds the MS/TP devices -> one unanswered forum post, cause unknown [UNVERIFIED 71].
- Desigo CC shows an MBC/MEC "Power" panel as a third-party BACnet device -> limited support by design; PXC needs firmware 3.5.5+ [VERIFIED 61].
- P2 panel and BACnet/IP panel on the same wire do not see each other -> they cannot interoperate directly -> use one ALN type [VERIFIED 28].
- Cross-Trunk requests from BACnet to APOGEE P2 points fail -> not supported [VERIFIED 28].
- Slow RPM from Desigo PX -> segmentation window 4 -> smaller requests [VERIFIED 13].
- Write at 6 rejected on Desigo PX -> priority 6 is internal (min on/off) -> use another level [VERIFIED 21].
- `RELEAS(@EMER, pt)` does not free a point -> it is held at SMOKE or OPER -> release that slot [VERIFIED 25].
- Device settings lost after a PX swap -> online changes are not in XWP -> re-enter them [VERIFIED 18].
- Desigo PX schedule object references (ASCHED/BSCHED/MSCHED) cannot be changed from Desigo CC -> read-only from the management platform [VERIFIED 17].
- "time" on KickFnct and other PX blocks always shows `1/1/2014 1:00:00 AM` in Desigo CC -> known display behaviour [VERIFIED 17].
- Desigo CC online import fails -> not supported with an FEP installation [VERIFIED 17].
- Trend log Reliability "Memory limit reached" -> D-MAP RAM full on PXC..D -> check `MemStc`, reduce trends [VERIFIED 44].
- PX restarts and stops D-MAP/BACnet -> same fatal error 3 times in 15 min -> "ForceFWDownload" pin and reset [VERIFIED 43].
- COV updates stopped after a firmware update -> a forum report blames "firmware 51.01 to 51.06" on an unnamed Siemens product; may relate to DXR2/PXC library 51_xx [LIKELY 52; link UNVERIFIED].
- DXR2 will not take an application in ABT Site -> system version / library mismatch -> "Check update" in Application overview [LIKELY 50].
- PXM50 Touch & Web not supported in ABT -> needs XWorks and a PXG3.W100; Control Point (PXM50.E/-1) uses ABT [LIKELY 49].
- Desigo CC BACnet revision support conflicts (rev 1.18 vs "not above 1.15") -> two help sets disagree -> check the installed version's help [VERIFIED 20,40].
- Techs report ABT is slow and bulky to install; DXR templates are easy but hard to customise; APOGEE/PPCL is still common; Desigo licensing is said to cost several times a comparable Niagara system [LIKELY 52, opinions].

## Sources

1. ASHRAE BACnet vendor IDs - https://bacnet.org/assigned-vendor-ids/
2. Wireshark packet-bacapp.c (release-3.6 vendor table) - https://raw.githubusercontent.com/wireshark/wireshark/release-3.6/epan/dissectors/packet-bacapp.c
3. Wireshark packet-bacapp.c (tag wireshark-1.2.0) - https://raw.githubusercontent.com/wireshark/wireshark/wireshark-1.2.0/epan/dissectors/packet-bacapp.c
4. Wireshark packet-bacapp.c (master-2.0) - https://raw.githubusercontent.com/wireshark/wireshark/master-2.0/epan/dissectors/packet-bacapp.c
5. BTL Listing 31062 Siemens Desigo PXC7/5/4 - https://www.bacnetinternational.net/btl/listings/siemens/BTL_Listing_31062_Siemens_DesigoPXC7.pdf
6. System functions of PXC4/5/7 devices on BACnet/IP (A6V13193565) - https://sid.siemens.com/r/A6V13193565/20347804683___en-US_20425095947
7. PXC7.E400 datasheet A6V15239345 (2025-12-11) - https://sid.siemens.com/api/khub/documents/ESUHe~rPTMSnigtJCC2_DA/content
8. PXC7.E400L-N datasheet A6V13454994 (2025-11-20) - https://sid.siemens.com/api/khub/documents/erVN8jwk4k1OgHSJU7pHcQ/content
9. PXC4.E16 datasheet A6V11646018_l (2024-02-02) - https://sid.siemens.com/api/khub/documents/RhM23S4sW8hDReJXWokbTg/content
10. PXC4.E16-2 datasheet A6V15239325 (2025-12-11) - https://sid.siemens.com/api/khub/documents/tnrIeMG0y87UPVP0zVrqoA/content
11. PXC7 Installation Instructions A6V13315067 (PXC7.E400.A) - https://sid.siemens.com/api/khub/documents/RqWUdT_UHbMMLxEI7zBx8A/content
12. PICS data sheet PXC.A, A6V13495554 - https://sid.siemens.com/r/A6V13495554
13. Desigo V6.1 BACnet PICS CM110665en_11 - https://www.bacnetinternational.net/catalog/manu/siemens/PICS.CM110665en_11.pdf
14. PXC3 and DXR2 PICS CM110665en_06 - https://www.bacnetinternational.net/catalog/manu/siemens/PICS%20PXC3%20and%20DXR2%20MP%201.2(2).pdf
15. Desigo CC help: Special Features of Desigo Automation - https://mybuilding.siemens.com/D036861342594/Help/EngineeringHelp/en-US/14312222859.html
16. Desigo CC help: Naming Conventions - https://mybuilding.siemens.com/d036861342594/help/engineeringhelp/en-us/21029559179.html
17. Desigo CC help: Special Features for Desigo PX - https://mybuilding.siemens.com/D036861342594/Help/EngineeringHelp/en-US/14111230859.html
18. Desigo V6.3 basic doc: device object - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13226899211
19. Desigo V6.3 basic doc: TD/UD naming - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13226119563
20. Desigo CC help: Desigo Automation import (14311973259) - https://mybuilding.siemens.com/d036861342594/help/engineeringhelp/en-US/14311973259.html
21. Desigo V6.3 basic doc: Blocks AO, BO, MO, AVAL, BVAL, MVAL - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13226954123
22. Desigo CC help: Priority Mapping - https://gbscampus.vu.nl/WebApp/Help/EngineeringHelp/en-US/21632307979.html
23. Desigo CC help: Command Priority (PPCL glossary) - https://legacy.pvamu.edu/ClickOnce_Client/Help/EngineeringHelp/en-US/13811513099.html
24. Desigo CC help: At Priority Indicators - https://legacy.pvamu.edu/ClickOnce_Client/Help/EngineeringHelp/en-US/17356658059.html
25. PXC.A PPCL User Guide 125-1896, Emergency (@EMER) - https://sid.siemens.com/r/A6V10374898/21253010315_23094716171__en-US_18720361995
26. PXC.A web help, priority array (A6V12893115) - https://sid.siemens.com/r/A6V12893115/20314002187_23584138891__en-US_21340520971
27. PXC Compact Series UEC (149-837) incl. PICS - https://www.bacnetinternational.net/catalog/manu/siemens/PXCCompact%20UEC%2004.12.pdf
28. PXC Compact Series Owner's Manual 553-104 - https://cache.industry.siemens.com/dl/files/471/109787471/att_1044225/v1/A6V10221356.pdf
29. PXC Compact Series for BACnet Networks 149-206 - https://cache.industry.siemens.com/dl/files/093/109788093/att_1044847/v2/A6V10304787.pdf
30. Application Note 140-1162, BACnet PTEC VAV, App 6601 - https://sid.siemens.com/api/khub/documents/u7vbADd6TSAQvTT~OOprGQ/content
31. BACnet PTEC Unit Conditioner App 6540 (140-0944) - https://sid.siemens.com/api/khub/documents/DPrIvJU~Ro36Qf8r2BI9cA/content
32. Siemens Building X Openness llms.txt - https://developer.siemens.com/building-x-openness/llms.txt
33. Desigo CC help: Overview of Licensing - https://mybuilding.siemens.com/D036861342594/Help/EngineeringHelp/en-US/13438527243.html
34. Desigo CC help: Web Service Interface - https://gbscampus.vu.nl/WebApp/Help/EngineeringHelp/en-US/14091882123.html
35. Desigo CC help: Using the Web Service Interface - https://dcc.fsk.stockholm.se/extdcc_admin/Help/EngineeringHelp/en-US/23637026955.html
36. Desigo PXC4/PXC5/PXC7 Range Description A6V13054432 - https://hit.sbt.siemens.com/RWD/DB/HQEU/en_20230228_124012_758/Assets/A6V13202299_Desigo_%20PXC4%20PXC5%20_%20PXC7%20Automation%20controls%20for%20_en.pdf
37. Web interface Desigo PXC4/5/7 and DXR2 Commissioning A6V13151547 - https://sid.siemens.com/r/A6V13151547
38. Desigo CC help: Field Data Import - https://gbscampus.vu.nl/WebApp/Help/EngineeringHelp/en-US/13378907787.html
39. Desigo CC help: Perform a New Data Import - https://gbscampus.vu.nl/WebApp/Help/EngineeringHelp/en-US/16832538251.html
40. Desigo CC help: Compatibility List - https://mybuilding.siemens.com/D036861342594/Help/EngineeringHelp/en-US/14110698763.html
41. Desigo CC help: Importing Siemens room devices with an EDE file - https://mybuilding.siemens.com/D036861342594/Help/EngineeringHelp/en-US/22414103691.html
42. Desigo V6.3 basic doc: Desigo tools - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13225073547
43. Desigo V6.3 basic doc: PX operating states - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13226922251
44. Desigo V6.3 basic doc: PXC..D limits - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13227225483
45. Desigo V6.3 basic doc: Data maintenance - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13225907723
46. Desigo CC help: APOGEE Point Editor - https://legacy.pvamu.edu/ClickOnce_Client/Help/EngineeringHelp/en-US/16589358987.html
47. Desigo CC help: APOGEE BACnet Field Panel Database Overview - https://legacy.pvamu.edu/ClickOnce_Client/Help/EngineeringHelp/en-US/13801795595.html
48. Automation.com, "Siemens upgrades TALON building control to BACnet" (2008) - https://www.automation.com/article/siemens-upgrades-talon-building-control-to-bacnet
49. Siemens Industry Online Support forum post 1150358 (PXM50/ABT) - https://support.industry.siemens.com/forum/us/en/post/1150358
50. Siemens Industry Online Support forum post 1207881 (DXR2 firmware/ABT 5.1) - https://support.industry.siemens.com/forum/cn/en/post/1207881
51. Siemens Industry Online Support forum post 1084463 (PXC4 in ABT library) - https://support.industry.siemens.com/forum/CN/en/post/1084463
52. r/BuildingAutomation "Siemens" thread (Redlib mirror) - https://axebps-redlib.hf.space/r/BuildingAutomation/comments/1k4zvky/siemens
53. BACnet for APOGEE Systems Application Guide 125-1984 Rev 3 (2013; third-party host of a Siemens document) - https://docshare02.docshare.tips/files/26938/269389994.pdf
54. APOGEE BACnet ALN Field Panel User's Manual 125-3020 (command priorities, Device object) - https://sid.siemens.com/api/khub/documents/0Yy5n0ZXkiO6tLCOmGY2nA/content
55. BACnet PICS 149-1033 APOGEE ATEC/PTEC (2015) - https://sid.siemens.com/api/khub/documents/3sixaV3QZN8rQTwuob~0zQ/content
56. BTL Listing 31202 Siemens Desigo PXC7/5/4 (fw 02.21.194.15) - https://bacnetinternational.net/btl/listings/siemens/BTL_Listing_31202_Siemens_DesigoPXC7.pdf
57. BTL Listing 31066 APOGEE PXC7.A / PXC4.A - https://www.bacnetinternational.net/btl/listings/siemens/BTL_Listing_31066_Siemens_APOGEEPXC7.pdf
58. Desigo PXC3 and DXR2 PICS (SBC 13.21) - https://www.bacnetinternational.net/catalog/manu/siemens/Desigo-PXC3-and-DXR2-Automation-Stations_SBC.%2013.21_PICS.pdf
59. Desigo V6.3 basic doc: room automation range (DXR1/DXR2) - https://sid.siemens.com/r/A6V11602351/22505934987__V6.3_en-US_13225357835
60. DXR1.E10PL datasheet A6V11393933 - https://sid.siemens.com/api/khub/documents/Av6b6_Dhao6XknIHwjQ5vw/content
61. Desigo CC help: Verifying Field Panel and Hardware/Firmware Support - https://legacy.pvamu.edu/ClickOnce_Client/Help/EngineeringHelp/en-US/17354773259.html
62. Desigo CC help: APOGEE PXC.A Overview - https://legacy.pvamu.edu/ClickOnce_Client/Help/EngineeringHelp/en-US/19994356363.html
63. Siemens Building Operator Discovery onboarding A6V11881627 - https://sid.siemens.com/api/khub/documents/uIGAitlL9iyXkwAfMfaCxg/content
64. Desigo CC help: Subscribe and Unsubscribe Types and Functions - https://mybuilding.siemens.com/D025938170736/Help/EngineeringHelp/en-US/13676111371.html
65. Desigo CC help: read Function - https://gbscampus.vu.nl/WebApp/Help/EngineeringHelp/en-US/13674407947.html
66. Desigo CC help: Setting up the Web Service Interface - https://gbscampus.vu.nl/WebApp/Help/EngineeringHelp/en-US/14091561995.html
67. APOGEE BMEC datasheet 127-0949 (2005) - https://sid.siemens.com/api/khub/documents/68TSCSzRb0sTv4rsRi2FMQ/content
68. SE community: Reading Life Safety points from Siemens Cerberus - https://community.se.com/t5/Ask-the-Community/Issue-with-Reading-Life-Safety-Points-from-Siemens-Cerberus/td-p/493574
69. Baudrate Siemens Desigo driver (Niagara Marketplace) - https://www.tridium.com/us/en/niagara-marketplace/baudrate/siemens-desigo
70. Siemens Industry Online Support forum post 1199968 (third-party devices into PX, PXG3.M) - https://support.industry.siemens.com/forum/ww/en/post/1199968
71. Siemens Industry Online Support forum post 1262711 (PXC5.E003 MS/TP) - https://support.industry.siemens.com/forum/CN/en/post/1262711
72. Steve Karg BACnet capture library, plugfest-2011-siemens-1.pcap: https://kargs.net/captures/
73. BTL Listings 31062 (Desigo PXC7/5/4), 30812 (Desigo PXC4/5) and 31066 (APOGEE PXC7.A / PXC4.A): https://www.bacnetinternational.net/btl/listings/siemens/BTL_Listing_31062_Siemens_DesigoPXC7.pdf ; https://www.bacnetinternational.net/btl/listings/siemens/BTL_Listing_30812_Siemens_DESIGOPXC4.pdf ; https://www.bacnetinternational.net/btl/listings/siemens/BTL_Listing_31066_Siemens_APOGEEPXC7.pdf
74. Desigo V6.00 BACnet PICS and older CM110665en_06_001: https://www.bacnetinternational.net/catalog/manu/siemens/Desigo V6.00 PICS.pdf ; https://www.bacnetinternational.net/catalog/manu/siemens/CM110665en_06_001.pdf
75. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
76. jamesccupps/HVAC-Network-Scanner (MIT), hvac_scanner/device_profiles.py, entries marked "field-verified 2026-04-20": https://github.com/jamesccupps/HVAC-Network-Scanner (third-party field report, single author)
77. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

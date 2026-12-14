Distech Controls field guide: ECLYPSE IP controllers (ECY-S1000, APEX, ECY-303, ECY-400, ECY-600, and connected ECY-VAV / ECY-STAT / ECY-CSC / ECY-TU-203), legacy ECB BACnet MS/TP controllers, ECL LonWorks controllers, EC-gfxProgram, EC-Net and its Support Pack, the ECLYPSE REST API, and the Atrius / Facilities link.
Niagara-based: EC-Net (EC-BOS, EC-Net Pro, EC-Net Facilities, which was formerly called EC-Net 4) [VERIFIED 16,18,23,24]. Field controllers: ECLYPSE (BACnet B-BC, routes IP to MS/TP), ECB (B-ASC on MS/TP), ECL (LonWorks, not BACnet) [VERIFIED 12,13,18,19].
Naming notes: "ECY" = ECLYPSE. In the EC-Net Support Pack, "Bcp" devices talk REST, not a "BCP" protocol; the prefix is historical [VERIFIED 18]. Allure sensors use a proprietary RS-485 subnet on RJ-45, not BACnet [VERIFIED 9,19].
Acuity-branded ECLYPSE variants (nLight ECLYPSE, ECLYPSE A1000) still report "Distech Controls Inc." [VERIFIED 13,14]. No Distech "Spaces" product or API was found.
Not covered by the bolt-on's model matching: EC-BOS / EC-Net stations (Niagara JACE-class; their Device vendor and model strings were not found, so they are not matched by model) and ECL (LonWorks, no BACnet). ECLYPSE I/O extension modules (ECY-8UI, ECY-16DI, ECY-8UI6UO-HOA) extend an ECY controller and are not separate BACnet devices, so do not look for them on MS/TP [LIKELY; model names seen on Kele distributor listings, no URL recorded]. ECY-PTU-208 (connected PTU) falls under the ECLYPSE line by its ECY prefix; no point list was found. The ECLYPSE Mobile app and Atrius BuildingOS are outside BACnet reads.

## Identify it on the network

- Vendor IDs: **364 = "Distech Controls Inc."**, **332 = "Distech Controls SAS"** (France) [VERIFIED 1].
- North American ECB and ECY use 364; the default instance formula is built on it [VERIFIED 7,11]. Not documented: whether any EU product reports 332.
- **Default device instance = 364 x 1000 + MAC** (MAC 37 -> 364037) on ECB and ECLYPSE MS/TP; can be changed after commissioning [VERIFIED 7,11]. If an instance is 364000 + n, n is probably the MAC.
- **Model_Name seen** (internet-scan banners, Shodan product facet [VERIFIED 44, internet-scan banners]): `ECY-S1000 Rev 1.0A` (the revision is part of the string; the `\bECY` pattern still matches), plus `ENS-1` and `ENS`, which are not Distech: ENS-1 is Schneider Electric's I/A Series G3 Enterprise Network Server, a Niagara AX supervisor (Schneider Electric knowledge base on ENS-1 oBIX licensing) [VERIFIED as named]; the facet grouped them here only by the search terms.
- Install-guide example: the ECY-400 Series guide's Device Information screen shows Model Name `ECY-650-BI` and firmware `15.1.0.13` [LIKELY 45, an on-controller screen; the BACnet property is not shown]. So the model-name shape is the BTL catalogue name with the `-BI` suffix. `15.1.0.13` is a different scheme from the BTL strings (`1.22.23149.1`); do not assume Firmware_Revision equals it.
- Max APDU: not in the readable PICS or in any Distech BTL listing read; read it from the Device object [VERIFIED 13,14,35,36,37]. Segmentation is also not stated in the ECB and APEX listings [VERIFIED 35,36,37].

| Family | Models | Profile | Data links / notes | Tag |
|---|---|---|---|---|
| ECLYPSE system | ECY-S1000, APEX, ECY-303 / -303-M3, ECY-400, ECY-600 | B-BC (BTL listed) | S1000: BACnet/IP, BACnet/SC, MS/TP, MQTT, Modbus RTU/TCP, M-Bus, REST; IP-MS/TP-SC routing, BBMD. ECY-303: IP only, REST, Modbus on -M3 | [VERIFIED 10,19,20] |
| ECY-S1000 (spec sheet SP_17) | ECY-S1000, -28 / -48 licence tiers | B-BC, AMEV AS-A/AS-B | BACnet/SC listed as "Node; Beta"; MS/TP to IP and SC (Beta) routing; up to 20 I/O modules (320 I/O) | [VERIFIED 38] |
| ECY-APEX | BTL-30851, software 1.17.22026.602 (Jan 2022) | B-BC, rev 15 | DS-COV-A/B, DS-COVP-B, DS-COVU-A/B; DM-OCD-B; BBMD/FD; MS/TP 9600-76800; **no SC in the listing** | [VERIFIED 37] |
| ECLYPSE connected | ECY-VAV, ECY-STAT, ECY-CSC, ECY-TU-203 | B-BC per user guides (not BTL-checked per model) | BACnet/IP, Wi-Fi. ECY-STAT spec sheet: B-BC, BACnet/SC transport and routing listed as Beta | [VERIFIED 25,26,34] |
| ECLYPSE A1000 (Acuity) PICS | ECYA1000 24 SVS / 24 BAC SVS | B-BC, rev 14, fw 1.14.17053.1 | Segmentation window 255; MS/TP master 9600-115200; IP-MS/TP router | [VERIFIED 13] |
| nLight ECLYPSE PICS | 701-00092/94/96/98-001 | B-BC, rev 14, fw 1.14.15306.1 | Window 255; MS/TP 9600-115200; BBMD; Annex H tunnelling router | [VERIFIED 14] |
| ECB (legacy) | ECB-VAV, -VAV-N, -VAVS, -VAVS-O, -VVTS, -103, -203, -253 (BTL-30229) | B-ASC, rev 9, fw 1.2.13337.1 (Dec 2013) | MS/TP master 9600/19200/38400/76800; DS-RP/RPM/WP/WPM, **DS-COV-A/B**, SCHED-I-B; segmentation, vendor ID and max APDU not stated | [VERIFIED 12] |
| ECB ASC series | BTL-31024: ECB-103, -203, -253, -VAV, -VAV-N, -VAVS (fw A:2.17.20287.2); ECB-PTU-107/207/208/307/308 (fw A:2.7.20287.2) | B-ASC, rev 15 (tested Nov 2020) | MS/TP 9600-76800; DS-COV-A/B, DS-COVU-A/B; Multi-State Input supported | [VERIFIED 35] |
| ECB AAC series | BTL-31023: ECB-300, 350, 400, 403, 410, 413, 450, 453, 600, 610, 650 (A:3.12.20322.1) | B-AAC, rev 15 (Dec 2020) | DS-COV-A/B, DS-COVU-A/B; AE-N-I-B, AE-ACK-B, AE-ASUM-B, AE-ESUM-B, AE-INFO-B, SCHED-I-B, Notification Class | [VERIFIED 36] |
| ECL | ECL-103, ECL-VAV, ECL-PTU | LonWorks; EC-Net reaches them through LONWORKS | | [VERIFIED 18] |

- ECLYPSE BTL-31198 (ECY-APEX-BI, ECY-S1000-BI, ECY-650/600/450/400/303-BI, ECY-PTU-*, ECY-VAV*, ECY-STAT-*-BI) was read on 2026-12-13 through a summarising fetch tool: firmware `1.22.23149.1`, protocol revision 22 (as reported), B-BC, no vendor ID [VERIFIED as listed 15].
- Strings in the PICS and listings [VERIFIED as listed 13,14,15]: the A1000 PICS prints Vendor_Name `Distech Controls Inc.`, Firmware `1.14.17053.1` and Application Software `1.7.17053.228`; the nLight ECLYPSE PICS prints `Distech Controls Inc.`, Firmware `1.14.15306.1`, Application Software `1.4.16189.10`. Model_Name is listed as a property with no value in the A1000 PICS; the product models are `ECYA1000 24 SVS` / `ECYA1000 24 BAC SVS`. So an ECLYPSE has **both** version fields populated, four dotted parts with a 5-digit build; the release is the leading `1.14` / `1.22`. The bolt-on's `\bdistech\b` vendor-name pattern matches `Distech Controls Inc.`. No ECLYPSE capture was seen, so what a live unit returns in Model_Name is still unconfirmed [UNVERIFIED].
- COV: DS-COV-A/B is a listed BIBB on every ECB listing: BTL-30229 (2013, rev 9, fw 1.2.13337.1), BTL-31024 and BTL-31023 (2020, rev 15; these add DS-COVU-A/B) [VERIFIED 12,35,36]. This corrects the earlier "COV only from the 2020 firmware" reading. A listing is the tested capability, not a field test of every unit: confirm with a real subscription and poll if it is refused.

### Proprietary properties (ECLYPSE A1000 PICS) [VERIFIED 13]
| ID | Property | ID | Property |
|---|---|---|---|
| 1000 | COV_Min_Send_Time | 1004 | COV_Period |
| 1001 | Time_To_Next_State | 1005 | Ramp_Time |
| 1002 | Next_State | 1006, 1007 | Saturation limit enables |
| 1003 | Saturation_Time | 1011 | LoopDeadband |

- Which objects carry which property: not readable. No proprietary object types seen [VERIFIED 13].
- Scope: these IDs and the "window 255" segmentation come only from the A1000 and nLight PICS (protocol rev 14, firmware 1.14). They were not checked against newer ECLYPSE firmware; read the Device object before relying on them [VERIFIED 13,14 for that firmware only].
- COV: COV BIBBs are listed as "not required for B-BC", but objects carry COV_Increment, COV_Period and COV_Min_Send_Time and Device has Active_COV_Subscriptions. Confirm DS-COV-B per firmware [VERIFIED 13 for the properties].

### ECB-VAV object counts [VERIFIED 21]
- AV: 25 commandable + 75 non-commandable. BV: 10 + 40. MSV: 10 + 40.
- 8 PID loops, 2 Schedules, 1 Calendar.
- The datasheet does not mention a priority array; that non-commandable values have none is standard BACnet, not a Distech statement [VERIFIED 21,43 for the counts only].

## Addressing and MS/TP

### ECB [VERIFIED 11]
- MAC on an 8-position DIP switch: MAC = sum of the ON switches. Switch 8 must stay OFF. Use 1-127 and power-cycle after changing.
- All switches OFF: set the MAC from an Allure EC-Smart-Vue sensor, which can also set baud, device ID and subnet ID.
- Default baud is AUTO. If **every** device on the trunk is AUTO, nobody talks; at least one device must have a fixed baud.

### Trunk rules [VERIFIED 7,9,11]
- Recommended baud 38,400.
- No more than 50 Distech devices per segment.
- 1,220 m (4,000 ft) max, daisy-chain only.
- EOL and bias ON only at the two ends.
- Set Max Master on every MS/TP device to the highest MAC on the trunk [VERIFIED 11].

### ECLYPSE
- The ECY RS-485 port carries either BACnet MS/TP or Modbus RTU and must be set in the web interface first [VERIFIED 7].
- ECLYPSE routes BACnet/IP to MS/TP for downstream ECB/ECY MS/TP devices [VERIFIED 13,19].
- Modbus slave addresses: TCP 1-254, RTU 1-247 [VERIFIED 7].

## Programming workflow

### EC-gfxProgram (ECB, ECY, ECL) [VERIFIED 16,17]
- Graphical blocks (over 100), Code Library (snippets and full projects), Toolbox Builder, Live Trend block.
- Offline controller emulator, debug Watch List, Statistics pane (memory and resources).
- Can send code to several devices at once. Windows 8.1 or later.
- Launch from the desktop, from an EC-BOS / EC-Net Pro, or a Px LaunchButton. Needs EC-BOS / EC-Net licensed for 3.5 or later.
- ECY projects are stored **in both the station and the controller**. If they differ, it asks which to keep; a backup option copies both to the PC [VERIFIED 16].
- Only one place can edit a device's program at a time [VERIFIED 16].
- EC-gfxProgram debug values are served as a REST service over HTTP [VERIFIED 10].

### Preloaded applications
- ECB-VAV ships with VAV sequences, chosen from an Allure EC-Smart-Vue or from EC-Net via `dcgfxApplications` [VERIFIED 21]. For ECB-VAVS the object names **are** published, inline in the Preloaded Applications User Guide (table below) [VERIFIED 30].
- EC-Smart-Vue access password for the preloaded app: **9995**. The Smart-Vue writes the preloaded objects (setpoint offset AV7, occupancy/bypass, etc.) and can set MAC, baud and device ID; no separate Smart-Vue object table exists [VERIFIED 30].
- Distech "Preloaded applications" page [VERIFIED 27]: ECL/ECB-PTU fan coil, chilled ceiling, chilled beam; ECL/ECB/ECLYPSE VAV cooling only, cooling with reheat, parallel fan, series fan, dual duct. ECLYPSE application selection is through the ENVYSION viewer.
- For tagging: EC-Net "Create Points" copies the EC-gfxProgram block description into the proxy point description, so block descriptions are the best human-readable source [VERIFIED 16].

### Standard application point names
Names were read through a summarising fetcher: spot-check spelling against the PDF or a live device before hard-coding.

#### ECB-VAVS preloaded VAV app [VERIFIED 30]
- CamelCase, no spaces. Same instances on ECB-VAV / ECB-VAV-N preloaded apps: [LIKELY 30], not confirmed and leaning against. The guide is written for the ECB-VAVS; its comparison chart shows differences (heating stage limits, stage types, sensor types, integrated vs external actuator) and it says to "confirm applicability against the individual device datasheets" [VERIFIED 30]. The bolt-on still applies these names to any ECB-VAV* model: treat tags on ECB-VAV / ECB-VAV-N as unconfirmed until one device is read.
- The guide writes multi-state as both "MV" and "MSV", and gives MSV15 to both `OccupancyStatus` and `HVACModeStatus`; it does not resolve the conflict [VERIFIED 30 that the conflict is in the guide]. Verify on a device.
- Allure EC-Smart-Vue overrides "normally time out after two hours". The flow setpoint override and the damper override cannot be active together [VERIFIED 30].
- Wiring: Heat1Type always outputs on DO1 and AO4; Heat2 uses DO2 and AO4.
- Not found in the guide: instances for space temp, discharge air temp, damper position, fan.

| Object | Name (meaning) | Object | Name (meaning) |
|---|---|---|---|
| MSV1 | `OccupancyCmd` (network command; occupied after CommFailDelay) | MSV2 | `HVACModeCmd` (Auto, Heat, Morning Warm-up, Cool, Night Purge, Pre-Cool, Off) |
| MSV15 | `OccupancyStatus` / `HVACModeStatus` (guide conflict) | MSV17 | `OccDetection` (motion sensor) |
| MSV18 | `WindowContact` | AV54 | `CommFailDelay` |
| AV47 | `BypassTime` (override duration) | AV7 | `SetPtOffset` (room sensor adjust) |
| AV36 | `ActCoolSP` | AV37 | `ActHeatSP` |
| AV38 | `UnoccCoolSP` | AV39 | `StandbyCoolSP` |
| AV40 | `OccCoolSP` | AV41 | `OccHeatSP` |
| AV42 | `StandbyHeatSP` | AV43 | `UnoccHeatSP` |
| AV50 | `EffectSP` (effective setpoint) | AV12 | `DischAirSP` |
| AV56 | `MaxDischAirSP` | AV1 | `ActFlow` (from DP and K-factor) |
| AV2 | `ActFlowSP` | AV6 | `DuctInTemp` (duct inlet temp) |
| AV9 | `DamperOvr` (damper position override) | AV11 | `Shedding` (load shed, %) |
| AV26 | `MinFlowSP` (min occupied flow) | AV27 | `MaxFlowCoolSP` |
| AV28 | `MinFlowHeatSP` (min flow with duct heat) | AV29 | `MaxFlowHeatSP` |
| AV30 | `MinFlowStbySP` | AV31 | `MinFlowUnoccSP` |
| AV33 | `FlowCalib` (measured flow for calibration) | AV10 | `CO2Sensor` (ppm, valid to 5000) |
| AV52 | `CO2Setpoint` (default 1000 ppm) | AV53 | `CO2Load` (CO2 PID, %) |
| AV99 | `Elevation` (CO2 correction) | AV48 | `MaxOatDuctHeat` (OAT limit) |
| AV49 | `MaxOatPerimHeat` (OAT limit) | MSV20 | `BoxType` |
| MSV13 | `HeatPriority` (heat source order) | MSV21 | `Heat1Type` |
| MSV22 | `Heat2Type` | MSV29 | `DuctHeatStgs` |
| BV12 | `VVTMode` (no flow input) | BV18 | `HotWaterReheat` |
| BV19 | `DualMaximum` | BV20 | `Heat1NormOpen` |
| BV21 | `Heat2NormOpen` | | |

**VPACC (built-in fault detection)** [VERIFIED 30]: usable directly as FDD inputs for niagara-mcp.

| Object | Name (default) | Object | Name (default) |
|---|---|---|---|
| AV80 | `EnDelayVPACC` (60 min) | AV81 | `CUSUM_K_VPACC` (3) |
| AV82 | `SpaceTempStdErr` (0.4 delta-F) | AV83 | `SpaceTempErrAlmSp` (500 delta-F) |
| AV84 | `AirFlowStdErr` (10 cfm) | AV85 | `AirFlowErrAlmSp` (900 cfm) |
| AV86 | `DischTempStdErr` (1 delta-F) | AV87 | `DischTempErrAlmSp` (500 delta-F) |
| AV88 / AV89 | `SpaceTempPosErr` / `SpaceTempNegErr` (CUSUM +/-) | AV90 / AV91 | `AirFlowPosErr` / `AirFlowNegErr` |
| AV92 | `AirFlowAbsErr` (absolute CUSUM) | AV93 / AV94 | `DischTempPosErr` / `DischTempNegErr` |
| MSV40 | `VPACCStatus`: normal / low or high space temp / low or high discharge temp / unstable, low or high airflow | | |

#### ECLYPSE preloaded applications (app types only; no object lists published)
- ECY-303 / -303-M3: preloaded rooftop-unit applications and graphics in the ENVYSION viewer; -(SI) / -(IMP) suffix sets metric or imperial units. Point names not published [VERIFIED 20,31].
- ECY-VAV: "all standard VAV applications": Cooling with Reheat VAV Box & Perimeter Heating, Parallel Fan VAV Box, Series Fan VAV Box, Room Pressurization [VERIFIED 32].
- ECY-STAT: three variants, -R Rooftop/Heat Pump, -F Fan Coil, -Z Zone Control. The installation guide gives only terminal wiring ("Fan ON/OFF", "Cool 1 ON/OFF", "Damper (floating)"), no BACnet objects [VERIFIED 33,34].
- Not documented: ECY-303, ECY-VAV and ECY-STAT preloaded point names. Read them from the device or the REST object list.

## Tools and files

| Tool / item | Notes | Tag |
|---|---|---|
| EC-gfxProgram | Project file extension **not documented** (spec sheet, Getting Started guide and product page searched) | [UNVERIFIED] |
| EC-Net Support Pack (N4) | -wb, -rt, -ux `.jar` modules plus `.dist` files under `C:\Niagara\EC-Net4-[version]\Distech Controls Files`; minimum Niagara 4.1.27.20 | [VERIFIED 18] |
| ECLYPSE web UI | Backup and Restore, Licenses, firmware update (also for I/O extension modules), Export Audit Log, Extensions, IoT Configuration (Docker example), BLE | [VERIFIED 7,10] |
| ECLYPSE backup | File extension and container **not documented**. REST backup pages exist (`/system/backup/create`, `.../targets/{target}/files/{fileName}`, `.../restore`) but create and restore are POSTs: not used by niagara-mcp | [UNVERIFIED; page titles 42] |
| Atrius modules | `dcBuildingOS-rt.jar`, `dcBuildingOS-wb.jar`; Niagara 4.4.73.24+ | [VERIFIED 23] |

### EC-Net Support Pack [VERIFIED 18]
- WizardService runs the REST, MS/TP and RADIUS wizards; TLS 1.2/1.3 to ECB/ECL added in v1.1 (Feb 2025).
- BcpBacnetDevice is the recommended device type for Distech gear.
- Proxy sync modes: Disabled, UpdateToDev, Mirror. Synchronizes schedules. BcpWeatherExport broadcasts weather.
- Code sync writes a backup of code and points to the station File space.
- Licensing: none needed when the Niagara brandID is `distech` or `distechEU`; other brandIDs need a Distech licence tied to the Host ID. Going over point or device limits disables WizardService, RestService and RadiusService.

### Points list
- No CSV/Excel points-list export documented for EC-gfxProgram or ECLYPSE. Use the REST object listing (`GET .../local/objects`) instead [VERIFIED 5 that the endpoint exists].

### Compatibility and install order
| Item | Rule | Tag |
|---|---|---|
| EC-Net Support Pack | Minimum **Niagara 4.1.27.20**. Platforms: Windows, NPM6E, NPM6, NPM3, JVLN, TITAN. v1.0 Feb 2022; v1.1 Feb 2025 added TLS 1.2/1.3 for the Wizard service (ECB/ECL only). Stop the station and close EC-Net before installing. Install on the PC **before** installing the .dist on an EC-BOS. Version-to-Niagara mapping beyond the minimum: not documented; no Niagara 4 upper limit is stated and Niagara 5 support for EC-Net was not found | [VERIFIED 18] |
| Software install order (Software Center) | EC-Net 4 (latest) -> EC-Net Facilities Unified package -> EC-gfxProgram -> Productivity Enhancing Tools (only installs after EC-gfxProgram). Windows 8+, Bonjour required | [VERIFIED 39,40] |
| EC-gfxProgram | Windows 8.1+. No firmware or EC-Net version matrix published | [VERIFIED 17] |
| Mobile apps | myDC Control works with Generation 1 ECY controllers only; the Eclypse Facilities app works only with Eclypse Facilities controllers | [VERIFIED 39] |
| ECLYPSE factory reset | Clears user accounts **and the licence**, regenerates HTTPS certificates; back up the licence first | [VERIFIED 9,33] |
| ECLYPSE firmware vs EC-gfxProgram / EC-Net / Niagara | No public matrix or release notes; Distech publishes them as "View Read Me" notes inside Software Center (login required). Known-bad ECLYPSE upgrade paths: not documented | [VERIFIED 40] |

## Priorities and overrides

- EC-Net Support Pack "BcpTuningPolicy" turns off Write On Start, Write On Up and Write On Enabled so the EC-BOS does not overwrite controller values [VERIFIED 18].
- EC-Net reads the whole priority array with read-property-multiple when polling, so field overrides show [VERIFIED 18].
- Not documented: which priority EC-gfxProgram logic or EC-Net writes at. The Support Pack guide mentions priority only as the poll rate "to poll the Priority Array", and the A1000 PICS gives no default [UNVERIFIED; searched 13,18].
- **ECB-VAVS preloaded VAV app: priority 14 is the network-command slot.** A network value controlled at priority 14 (e.g. `OccupancyCmd` MSV1) falls back to its default after `CommFailDelay` (AV54) if the supervisor stops writing; the guide advises writing "at a priority other than 14" when that fallback is not wanted [VERIFIED 30; ECB-VAVS only, not confirmed on ECB-VAV / ECB-VAV-N].
- Effect on niagara-mcp (inference, not from the guide): a write at the default priority 8 is outside that comm-fail logic, so it neither refreshes nor trips it, and it can hold a value after the network is lost, defeating the fail-to-default. Release such overrides when done. A one-shot write at 14 will itself drop back after CommFailDelay [UNVERIFIED inference from 30]. The bolt-on lists priority 14 for the ECB-VAV line, so `propose_override` warns if the tool's write priority is set to 14.
- ECB: the datasheet counts commandable and non-commandable values (25 + 75 AV, 10 + 40 BV, 10 + 40 MSV on ECB-VAV) but does not mention a priority array [VERIFIED 21,43]. ECLYPSE: the A1000 PICS lists Priority_Array on AO, AV, BO, BV and MSV with a writable Relinquish_Default, so those types are commandable there [VERIFIED 13].
- ECLYPSE REST: how (or whether) a write priority is passed is not documented.
- What this means for niagara-mcp (default priority 8): read the object's Priority_Array before writing. If the property is absent the object is non-commandable and a write has no slot to relinquish later; that is standard BACnet behaviour, not a Distech statement [UNVERIFIED for Distech]. Because the controller-side priority is unknown outside the VAVS app, check after writing that 8 is actually the active slot.

## Diagnostics

### ECB status LED [VERIFIED 11]
| Pattern | Meaning |
|---|---|
| Long-long-long | No BACnet token received |
| Short-short-long | Brown-out |
| Short-long | Invalid MAC (0 or above Max Master) |
| Continuous fast | Firmware upgrade in progress |
| Off | Normal |

### ECB-VAVS built-in fault detection (VPACC) [VERIFIED 30]
- `VPACCStatus` (MSV40) reports normal, low/high space temp, low/high discharge temp, or unstable/low/high airflow. CUSUM error values are AV88-AV94; thresholds AV82-AV87 (see Programming workflow).

### ECLYPSE
- Web menus BACnet Settings > Diagnostics and Network Settings > Network Diagnostics exist; contents not read [VERIFIED 10].
- REST info endpoints `GET /info`, `/info/device`, `/info/bacnet` exist [VERIFIED 5]. The `/info` body is JSON made of href/name link objects (`device`, `bacnet`, `extensionManagement`, `supportedServices`, `network`) plus an `apiRevision` (sample shows "8.0") [VERIFIED 6]; per-object payloads have not been seen.
- Not documented: BACnet objects for CPU, memory or battery. Use the REST `/info` endpoints or Device object properties.

### Trunk check
- A silent trunk with every device on AUTO baud is a known cause; fix one device's baud [VERIFIED 11].

## Web and other APIs

### ECLYPSE REST API
- Docs: public wiki at https://wiki.distech-controls.com/RestAPI [VERIFIED 2]. Page bodies render in JavaScript, so only titles and descriptions were read.
- Base: `https://<controller>/api/rest/v1/...`; Distech's CloudRelay README shows `GET https://10.0.0.1/api/rest/v1/info` [VERIFIED 6].
- Auth: **HTTP Basic** [VERIFIED 3,6]. Users come from web UI User Management (local or RADIUS) [LIKELY 10]; the APEX guide has a User Management section but no text on API accounts, so this stays unconfirmed.
- Responses: "appropriate HTTP status codes for every request" [VERIFIED 4]; JSON body, href-linked (HATEOAS style), e.g. `{"device":{"href":"/api/rest/v1/info/device","name":"device"},"apiRevision":"8.0",...}` [VERIFIED 6, CloudRelay README sample].
- Session cookie: the CloudRelay README's sample response carries `Set-Cookie: ECLYPSERESTSESSIONID=...;Secure;HttpOnly`, so the controller opens a server-side session on a Basic-auth request [VERIFIED 6]. Handled: the HTTP client now keeps a cookie jar per station and sends it back along with Basic on every GET, so one controller session is reused instead of one per call (proved against a fake that counts sessions; untested on hardware). Session limits and timeouts are not documented [UNVERIFIED].
- Rate limits: none published. Licensing: standard ECLYPSE feature [VERIFIED 22]; on non-Distech-branded Niagara, EC-Net's RestService needs a licence [VERIFIED 16,18].

**Confirmed endpoints** (wiki page titles, paths under `/api/rest/v1`) [VERIFIED 5]:
```
GET  /info
GET  /info/device
GET  /info/bacnet
GET  /protocols/bacnet
GET  /protocols/bacnet/local
GET  /protocols/bacnet/local/objects
GET  /protocols/bacnet/local/objects/{objectType}/
GET  /protocols/bacnet/local/objects/{objectType}/{objectInstance}/
GET  /protocols/bacnet/local/objects/{objectType}/{objectInstance}/properties
POST /protocols/bacnet/local/objects/write-property-multiple
GET  /protocols/bacnet/remote
GET  /protocols/bacnet/remote/devices
GET  /protocols/bacnet/remote/devices/{remoteDeviceId}/
GET  /protocols/bacnet/remote/devices/{remoteDeviceId}/objects
GET  /protocols/bacnet/remote/devices/{remoteDeviceId}/objects/{objectType}/
GET  /protocols/bacnet/communication
GET  /protocols/bacnet/communication/network
GET  /protocols/bacnet/communication/network/ip-ports
GET  /protocols/bacnet/communication/network/ip-ports/{id}/
POST /protocols/bacnet/communication/network/ip-ports/{id}/
GET  /protocols/bacnet/communication/network/ip-ports/{id}/bbmd-list
GET  /protocols/bacnet/communication/network/mstp-ports
GET  /protocols/bacnet/communication/network/mstp-ports/{id}/
POST /protocols/bacnet/communication/network/mstp-ports/{id}/
```
Further endpoint titles in the wiki that the bolt-on does not call [VERIFIED 5 that the titles exist]: `GET /info/supported-services`, `GET /info/network`, `GET /info/extension-management`, `POST /protocols/bacnet/local/objects/read-property-multiple` and `GET /protocols/bacnet/local/objects/overrides`. `mstp-ports` is listed above from an earlier read; it did not turn up again in the 2026-12-13 title search [UNVERIFIED].
**Not confirmed (payload formats unknown, capture from a live controller before coding)** [UNVERIFIED]:
- `{objectType}` spelling (e.g. `analog-value` vs `analogValue`).
- JSON property names in requests and responses, and the write-property-multiple body.
- How a write priority is passed.
- Whether a single-property PUT exists; pagination.

### Remote access (CloudRelay) [VERIFIED 6]
- Open-source Azure IoT Hub relay. Azure AD client-credentials bearer token plus a `Remote-Query: /api/rest/v1/...` header; forwards only Accept, Content-Type and Content-Length.

### Other ECLYPSE interfaces [VERIFIED 10,19,20]
- MQTT (ECY-S1000), Modbus TCP/RTU, M-Bus, BACnet/SC, Docker IoT containers on APEX, Bluetooth LE room devices and beacons.

### Ports
- RADIUS UDP 1812/1813 [VERIFIED 7].
- ECLYPSE port table: only SMTP 25, DNS 53, DHCP 67, HTTP 80 were readable. Not documented: HTTPS, BACnet 47808, MQTT, Fox on ECLYPSE [VERIFIED 10].
- EC-Net (not ECLYPSE): BACnet 47808/udp; Fox/HTTP 1911, 3011, 80 [VERIFIED 23].

### Atrius / EC-Net Facilities [VERIFIED 23,24]
- Pushes **history only** (not live values) to `api.buildingos.com` over HTTPS 443.
- Client ID / Client Secret plus a Gateway ID. 15-minute history interval recommended.
- Names: Atrius Facilities, Eclypse Facilities (formerly Eclypse Building Intelligence), EC-Net Facilities.

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 46]: ECLYPSE Model_Name carries a revision suffix: `ECY-303 Rev 1.0A`, `ECY-S1000 Rev 1.0A`, `ECY-TU203 Rev 1.0A`, `ECY-APEX Rev 1.0A`, plus `ECY-253-BI`, `ECY-S1000-BI`; Firmware_Revision is the ECLYPSE build (`1.22.22026.1`, `1.22.23149.1`, `1.19.23041.871`). Vendor_Name `Distech Controls` or `Distech Controls, Inc.` All match the eclypse line.

## Commissioning checklist

1. ECB: set the MAC on DIP switches 1-7 (switch 8 OFF), 1-127, then power-cycle; or leave all OFF and set it from an EC-Smart-Vue [VERIFIED 11].
2. Give at least one device on each trunk a fixed baud (38,400 recommended); never leave every ECB on AUTO [VERIFIED 7,11].
3. Keep to 50 Distech devices per segment, 4,000 ft, daisy-chain; EOL and bias ON only at the ends [VERIFIED 7,9,11].
4. Check each ECB LED: off = normal; long-long-long = no token; short-long = bad MAC [VERIFIED 11].
5. ECLYPSE first connection: join Wi-Fi `ECLYPSE-XXYYZZ` (last 6 hex of MAC), password `eclypse1234`, browse `https://192.168.0.1`, or use `https://eclypse-xxxxxx.local`. Ethernet is DHCP with no fixed default IP [VERIFIED 7,8,9].
6. Log in `admin` / `admin`, set the forced strong password, and create your own admin; Distech recommends deleting the default admin [VERIFIED 7,9].
7. Back up the licence and the controller from the web UI **before** any 20-second reset (5 s = reboot, 10 s = IP reset, 20 s = factory reset with licence cleared) [VERIFIED 9].
8. Configure the ECY RS-485 port as MS/TP or Modbus RTU in the web UI before wiring the trunk in [VERIFIED 7].
9. Check device instances follow 364 x 1000 + MAC or record any you change [VERIFIED 7,11].
10. EC-Net: install a Support Pack that matches the JACE/EC-Net version (mismatch gives "Not Licensed"); on non-Distech JACEs use the Unified Package; check the JACE 9000 Host ID has the "SD" prefix before ordering licences [VERIFIED 28]. Niagara must be 4.1.27.20 or later; stop the station and close EC-Net, install on the PC first, then the .dist on the EC-BOS [VERIFIED 18].
11. Engineering PC: install EC-Net 4, then the EC-Net Facilities Unified package, then EC-gfxProgram, then Productivity Enhancing Tools; Bonjour required [VERIFIED 39,40].
12. ECB-VAVS preloaded app: select and set up from EC-Smart-Vue (password 9995) or dcgfxApplications; confirm MSV15 and the point names on the device before tagging [VERIFIED 30].
13. EC-Net: use BcpBacnetDevice, keep BcpTuningPolicy (no write on start/up/enabled), and on big ECLYPSE jobs pick UpdateToDev or Mirror sync to cut overreading [VERIFIED 18].
14. VAV startup: the ECLYPSE Commissioning Solution can run VAV/PTU startup automatically, a percentage of boxes at a time so safeties do not trip, and email reports [VERIFIED 29; time savings are a vendor claim].
15. After syncing code, confirm the station and controller hold the same EC-gfxProgram version [VERIFIED 16].

## Known problems

- Whole MS/TP trunk silent -> every ECB set to AUTO baud -> fix the baud on at least one device [VERIFIED 11].
- ECB short-long blink, not on the network -> MAC 0 or above Max Master -> set a MAC 1-127 below Max Master, power-cycle [VERIFIED 11].
- ECLYPSE lost its licence -> 20-second factory reset clears it -> restore from the licence backup made in the web UI [VERIFIED 9].
- EC-gfxProgram asks which program to keep -> station and controller copies of the ECY project differ -> pick the right one; use the backup option to save both first [VERIFIED 16].
- Debug session keeps dropping -> EC-Net load manager interrupts it on a heavily loaded station -> reduce station load or debug off-peak [VERIFIED 16; fix UNVERIFIED].
- REST, Wizard or RADIUS service stopped with no clear alarm -> EC-Net Support Pack licence point/device limit exceeded -> remove points and do a manual licence refresh (removal does not trigger a re-check; checks run at boot, hourly and when points are added) [VERIFIED 18].
- High CPU / overreading on large ECLYPSE jobs -> proxy sync reading too much -> use UpdateToDev or Mirror sync mode [VERIFIED 18].
- "Not Licensed" on a genuine JACE -> Support Pack version does not match the JACE -> install the matching pack [VERIFIED 28].
- Distech workbench opens on a standard Niagara licence but the Wizard service is unlicensed -> non-Distech brand needs Distech licensing for WizardService -> order the Distech licence for that Host ID [VERIFIED 18 for the rule; LIKELY 41 for the field report, one forum thread].
- Cannot get Distech software -> it is distributed through the Distech Software Center (free account) or a distributor's tech services; one poster waited a month for registration -> ask the distributor [LIKELY 41, single report].
- Wizard will not launch on GEN2 ECY after installing the Support Pack on a non-Distech JACE -> use the Unified Package [VERIFIED 28].
- Licence will not apply on a JACE 9000 -> Host ID missing the "SD" prefix -> use the full Host ID with "SD" [VERIFIED 28].
- Productivity Enhancing Tools will not install -> EC-gfxProgram not installed yet -> follow the order EC-Net 4, Facilities Unified package, EC-gfxProgram, Productivity Enhancing Tools [VERIFIED 39,40].
- Support Pack install fails or station misbehaves after it -> installed with the station running / EC-Net open, or .dist put on the EC-BOS before the PC install, or Niagara older than 4.1.27.20 -> stop the station, close EC-Net, install on the PC first [VERIFIED 18].
- myDC Control app cannot see an ECLYPSE -> app supports Generation 1 ECY only -> use the web UI or EC-Net [VERIFIED 39].
- SubscribeCOV refused or no updates from an ECB -> COV is a listed BIBB on every ECB listing, including BTL-30229 (2013, rev 9), but a listing is not a field test of that unit's firmware -> poll, and note the firmware version [VERIFIED 12,35,36 for the listings].
- ECB-VAVS network command (occupancy etc.) drops back to its default -> written at priority 14 and not refreshed within CommFailDelay (AV54) -> keep the supervisor writing, or use another priority if the fallback is not wanted [VERIFIED 30].
- ECB-VAVS status points mapped wrong -> preloaded app guide lists MSV15 for both OccupancyStatus and HVACModeStatus -> read Object_Name on the device [VERIFIED 30].
- Expecting BACnet/SC on ECY-S1000 / ECY-STAT -> SC is listed as Beta on both; not in the APEX BTL listing -> do not plan production SC without confirming firmware [VERIFIED 34,37,38].

## Sources

1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. Distech ECLYPSE REST API wiki: https://wiki.distech-controls.com/RestAPI ; https://wiki.distech-controls.com/en/RestAPI/Documentation
3. REST API Authentication: https://wiki.distech-controls.com/RestAPI/Documentation/Authentication
4. REST API Responses: https://wiki.distech-controls.com/en/RestAPI/Documentation/Responses
5. REST endpoint pages (titles), e.g. https://wiki.distech-controls.com/RestAPI/Protocols/BACnet/Local/Objects/GET-objects ; https://wiki.distech-controls.com/RestAPI/Protocols/BACnet/Local/Objects/WritePropertyMultiple/POST-writePropertyMultiple ; https://wiki.distech-controls.com/RestAPI/Info/Device/GET-device
6. Distech CloudRelay (official GitHub): https://github.com/DistechControls/CloudRelay
7. ECLYPSE User Guide (manualslib copy): https://www.manualslib.com/manual/1299017/Distech-Ecypse.html
8. ECLYPSE manual (manuals.online): https://manuals.online/distech-controls/controllers/eclypse/user-manual/waf8
9. ECY-400 Series Installation Guide: https://docs-be.distech-controls.com/bundle/ECY-400-Series_IG/raw/resource/enus/ECY-400-Series_IG.pdf
10. ECLYPSE APEX User Guide (manuals.online): https://manuals.online/distech-controls/control-system/eclypse-apex/user-manual/1100r
11. ECB-VAV Installation Guide: https://docs-be.distech-controls.com/bundle/ECB-VAV_IG/raw/resource/enus/ECB-VAV_IG.pdf
12. BTL Listing 30229, Distech ECB: https://www.bacnetinternational.net/btl/listings/distech%20controls,%20inc./BTL_Listing_30229_Distech_ECB-VAV.pdf
13. ECLYPSE A1000 B-BC PICS: https://www.bacnetinternational.net/catalog/manu/acuity%20brands/eclypse_a1000_b-bc_pics_10_en.pdf
14. nLight ECLYPSE B-BC PICS: https://nLight.acuitybrands.com/-/media/abl/nlight/files/resources/specification-tools/nlight-eclypse-b-bc_pics_10_en-pdf.pdf
15. BTL Listing 31198, Distech ECLYPSE (read 2026-12-13 as a fetch-tool summary; earlier reads failed): https://bacnetinternational.net/btl/listings/distech%20controls%20inc./BTL_Listing_31198_DistechControls_ECLYPSE.pdf
16. EC-gfxProgram Getting Started UG: https://docs-be.distech-controls.com/bundle/EC-gfxProgram-Getting-Started_UG/raw/resource/enus/EC-gfxProgram%20Getting%20Started_UG.pdf
17. EC-gfxProgram spec sheet: https://docs-be.distech-controls.com/bundle/EC-gfxProgram_SP/raw/resource/enus/EC-gfxProgram_SP.pdf
18. EC-Net Support Pack UG: https://docs-be.distech-controls.com/bundle/EC-Net-Support-Pack_UG/raw/resource/enus/EC-Net-Support-Pack_UG.pdf
19. ECY-S1000 datasheet (Cochrane copy): https://cochranesupply.com/media/assets/product/documents/Distech/ECY-S1000.pdf
20. ECY-303 datasheet (Cochrane copy): https://www.cochranesupply.com/media/assets/product/documents/Distech/ECY-303.pdf
21. ECB-VAV datasheet: https://www.hts.com/wp-content/uploads/2019/03/ECB-VAV_DS_14_EN-1.pdf
22. Distech Open Service Platform brochure: https://www.distech-controls.com/-/media/abl/distechcontrols/files/products/building-owners-and-facility/brochure_openserviceplatform.pdf
23. Atrius help, EC-Net Facilities (Niagara 4): https://intercom.help/atrius/en/articles/7950145-ec-net-facilities-niagara-4
24. Distech Facilities suite: https://distech-controls.com/facilities
25. ECY-STAT User Guide (manuals.online): https://manuals.online/distech-controls/thermostat/eclypse-ecy-stat/user-manual/u1wg
26. ECLYPSE Connected Thermostat manual (manuals.online): https://manuals.online/distech-controls/thermostat/eclypse/user-manual/1jic2
27. Distech preloaded applications page: https://www.distech-controls.com/products/detail/947866
28. Stromquist, EC-Net/JACE startup guide (distributor): https://www.stromquist.com/blog/1095/ecnetguide
29. Distech, ECLYPSE Commissioning Solution: https://distech-controls.com/products/detail/947883/eclypse-commissioning-solution
30. Distech ECB-VAVS Preloaded Applications User Guide (ECB-VAVS Preloaded_UG_10_EN): https://docs-be.distech-controls.com/bundle/ECB-VAVS-Preloaded_UG/raw/resource/enus/ECB-VAVS%20Preloaded_UG.pdf
31. Distech ECY-303 spec sheet ECY-303_SP_20_EN: https://cdn.shopify.com/s/files/1/0229/3052/2190/files/ECY-303_SP.pdf
32. Distech ECY-VAV datasheet ECY-VAV_DS_20_EN (Cochrane copy): https://www.cochranesupply.com/media/assets/product/documents/Distech/ECY-VAV-POE(IMP).pdf
33. Distech ECY-STAT Installation Guide ECY-STAT_IG_14_EN: https://docs-be.distech-controls.com/bundle/ECY-STAT_IG/raw/resource/enus/ECY-STAT_IG.pdf
34. Distech ECY-STAT spec sheet ECY-STAT_SP_17_EN: https://docs-be.distech-controls.com/bundle/ECY-STAT_SP/raw/resource/enus/ECY-STAT_SP.pdf
35. BTL Listing 31024, Distech ECB ASC Series: https://bacnetinternational.net/btl/listings/distech%20controls,%20inc./BTL_Listing_31024_DistechControls_ECBASCSeries.pdf
36. BTL Listing 31023, Distech ECB AAC Series: https://bacnetinternational.net/btl/listings/distech%20controls,%20inc./BTL_Listing_31023_DistechControls_ECBAACSeries.pdf
37. BTL Listing 30851, Distech ECY-APEX: https://www.bacnetinternational.net/btl/listings/distech%20controls,%20inc./BTL_Listing_30851_DistechControls_ECYAPEX.pdf
38. Distech ECY-S1000 spec sheet ECY-S1000_SP_17_EN: https://docs-be.distech-controls.com/bundle/ECY-S1000_SP/raw/resource/enus/ECY-S1000_SP.pdf
39. Distech Software Center Installation app note (ax001): https://www.distech-controls.com/-/media/abl/distechcontrols/files/aboutus/training/eu/ax001_downloadinstall_dc_sw_en_all.pdf
40. Distech "Soyez prets" Software Center guide (FR, 10/05/2022): https://www.distech-controls.com/-/media/abl/distechcontrols/files/aboutus/training/french/soyez-prets.pdf
41. r/BuildingAutomation "Distech EC-Net Niagara workbench" (Redlib mirror; one forum thread): https://redlib.hackliberty.org/r/BuildingAutomation/comments/1kts8mt/distech_ecnet_niagara_workbench
42. Distech REST wiki, System Backup pages (titles only): https://wiki.distech-controls.com/RestAPI/System/Backup/Create/POST-create
43. ECB-VAV datasheet (Cochrane copy): https://www.cochranesupply.com/media/assets/product/documents/Distech/ECB-VAV.pdf
44. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
45. ECY-400 Series Installation Guide, Device Information example: https://docs-be.distech-controls.com/bundle/ECY-400-Series_IG/raw/resource/enus/ECY-400-Series_IG.pdf
46. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

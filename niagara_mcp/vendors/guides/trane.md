Trane field guide: Tracer UC210 / UC400 / UC600 / UC800 unit controllers, Symbio 210 / 400-B / 500 / 700 / 800, BCI-R / BCI2-R / BCI-C / BCI-I BACnet interfaces, and the Tracer SC / SC+, Concierge and Ensemble supervisors.
None of these is Niagara-based: the Tracer SC+ (with Tracer Synchrony software) is Trane's own supervisor; Ensemble is the enterprise front end; Concierge is an SC+ with a 10-inch display for small buildings.
Tools: Tracer TU (licensed service tool), TGP2 (graphical programming inside TU), the free BACnet Setup Tool (BST) for integrating UC and BCI units into a non-Trane BAS, and the built-in Symbio UI on Symbio 400-B/500.
Not covered: TD7 touch display, VariTrac, Air-Fi sensors as devices, Tracer ES; the legacy Tracer Summit BCU is recognised by model name only.
Trane names objects as spaced English phrases with meaningful suffixes (Local / BAS / Active / Status / Request / Command). Write only to "BAS" points, and tag by name: the same instance means different things per application.

## Identify it on the network

- BACnet vendor ID **2 = "The Trane Company"** [VERIFIED 1]. No separate ID for "Trane U.S. Inc." or American Standard; BTL listings use "Trane U.S. Inc." / "Trane USA" as company names [VERIFIED 1,11-14].
- Max APDU: not found for any Trane product (the Symbio 800 PICS and the BTL listings print none). Read Max_APDU_Length_Accepted from the Device object [30].
- Model strings: BTL listings print the Symbio models as bare **"800"**, **"210"** and **"210e"**; the Symbio 800 PICS prints Model Number "800" [VERIFIED 12,14,30]. niagara-mcp does not match a bare number (it could be anyone's), so a Symbio that returns only "800" is still Trane by vendor ID 2 but gets no product line: no name hints and only the generic write notes. What Model_Name a Symbio returns is not published [UNVERIFIED]; an SC+ is now seen (next bullet).
- **Seen in internet-scan banners** (Model_Name as aggregated by Shodan's product facet [VERIFIED 36, internet-scan banners]): `Tracer SC+` and `Tracer SC`. Both match the `tracer\s*sc` pattern. No Symbio, UC400/UC600 or Ensemble string was in the facet.
- **Field report** (a third-party scanner's notes from a customer site [LIKELY 37, third-party field report]): Vendor_Name `The Trane Company` (the ASHRAE list name above, so it matches the vendor-ID claim); Model_Name `Tracer SC+`, `Tracer SC`, `Symbio 400-500`, `Symbio 700-800`, `UC400`, `UC600` and `TES Workstation`. The last is a Tracer Ensemble; it refused ReadPropertyMultiple, so poll it with single ReadProperty (the client's RPM fallback does this). The Symbio strings are ranges covering two models each, so a pattern for `Symbio 800` alone would miss them; niagara-mcp matches `TES Workstation` on the supervisor line.
- UC600 PICS (BAS-SVP18E-EN, 2022) prints `Vendor Name: Trane` and `Product Model Number: Tracer® UC600`; Vendor_Identifier, Firmware, App SW and Model_Name appear only as property names, with no values [VERIFIED as listed 5]. The `UC\s?600` model pattern matches the registered-mark spelling.
- **SC / SC+ version fields in internet-scan banners** (Shodan "bacnet \"Tracer SC+\"", Dec 2026 [VERIFIED 36, internet-scan banners]): Vendor_Name `Trane`. On an SC+, Firmware_Revision is an OS build (`R24.V5`, `R24.V1`, `R15.V2`, or the Symbio-style `4.4.44_Zeus-DEV1.0.0` / `4.4.44_SCNbuild-TracerSC-DEVELOPMENT`), and Application_Software_Version carries the release as `vM.mm.BBBB (release)`: `v5.10.1311`, `v5.50.1525`, `v5.80.1821`, `v6.00.2017`, `v6.20.2208`, `v6.40.2415`. A legacy Tracer SC shows firmware `2.6.30_HwVer12AB-hydra` with `v4.40.1218` / `v4.40.1230`. The minor is two digits (v5.10 is 5.1; the build numbers rise in step), so the version rules compare against 5.80 and 6.00, not 5.8 and 6.0. That `4.4.44_SCNbuild` also appears on SC+ units suggests SC+ and Symbio share an OS base [LIKELY].
- BTL firmware strings: Symbio 800 (BTL-30575-1) prints `4.4.44_SCNbuild-Tracer` with `SC-DEVELOPMENT` on the next line; Symbio 210/210e (BTL-30737) prints two version strings, `A: 1.0` and `F: 4.4.44_SCNbuild-TracerSC-DEVELOPMENT` [VERIFIED as listed 12,14]. That `A:` means Application_Software_Version and `F:` Firmware_Revision is a reading of the prefixes, not stated in the listing [LIKELY 14]. If so, a Symbio keeps a release-like `1.0` in the application field and the `4.4.44_SCNbuild` build in firmware, the same split a legacy Tracer SC shows on the wire. No Symbio or SC+ capture has been seen; SC+ banners are above.
- Legacy BCU (BMTS / BMTW / BMTX) reports Vendor Name "Trane", Model Name "Tracer Building Control Unit" [LIKELY 34, customer-hosted copy of Trane help].

| Product | Role | BTL / profile | Data links | Tag |
|---|---|---|---|---|
| Tracer UC400 | Programmable unit controller (VAV, FCU, RTU, WSHP) | BTL-25122, fw 8.0, rev 14, B-ASC (Jan 2015); DS-COV-B; DM-OCD-B | MS/TP 9600-76800, ZigBee | [VERIFIED 11] |
| Tracer UC600 | Programmable AHU/plant controller | B-AAC; segmentation window 1; DS-COV-B; PICS model "Tracer UC600" | MS/TP 9600-76800 (default 76800; PICS also lists 115200 for the manager role) | [VERIFIED 5] |
| Tracer UC210 | Small unit controller | — | MS/TP | [VERIFIED 21,15] |
| Tracer UC800 | Chiller controller (CenTraVac, Series R ...) | — | BACnet MS/TP, LonTalk, Modbus | [VERIFIED 15; protocol mix LIKELY 18] |
| Symbio 210 / 210e | VAV / bypass | BTL-30737, rev 15, B-BC (Jan 2018) | BACnet/IP, MS/TP to 76800, ZigBee | [VERIFIED 14] |
| Symbio 400-B / 500 | Unit controller (FC/BC/UV, WSHP, VAV) | "BTL certified as a B-BC profile device" | MS/TP; Modbus RTU option (default 19200, holding-register priority 12) | [VERIFIED 4,7] |
| Symbio 700 | Voyager 3 / Precedent / Odyssey RTU | — | MS/TP default 76800; Modbus | [VERIFIED 3] |
| Symbio 800 | Chillers, IntelliPak | BTL-30575-1, rev 15, B-AAC + B-RTR + B-BBMD (Jan 2018); DS-COV-A/B; segmentation window 1 (PICS) | BACnet/IP (UDP 47808), MS/TP default 76800, Modbus, LonTalk adapter | [VERIFIED 12,17,18,30] |
| Seen on the wire (2011 plugfest [35]) | `UC400`: vendor ID 2, Vendor_Name `Trane`, Firmware_Revision `1.00.042`, Application_Software_Version `5.00.009`, Max APDU 480, segmented both ways, protocol rev 8. `Tracer SC`: Max APDU 1024, segmented both ways, rev 8. A third Trane device reported model `BSV` (firmware `v6.97`, software `6.96`, Max APDU 1476) | | | [VERIFIED 35] |
| Tracer SC+ | Supervisor | B-BC | 3 MS/TP links, IP, BACnet/SC, Modbus RTU/TCP, LonTalk (USB), Comm 3/4, Air-Fi, VRF | [VERIFIED 8,9] |
| Tracer Ensemble | Enterprise front end | BTL-30974, sw 6.4.348.0, B-AWS + B-SCHUB (Nov 2022) | BACnet/IP, BACnet/SC hub | [VERIFIED 13] |
| Tracer Concierge | SC+ plus display | — | MS/TP up to 30 per link, Air-Fi | [VERIFIED 25] |
| BCI-R / BCI2-R / BCI-C / BCI-I | BACnet interface for ReliaTel / chillers / IntelliPak | BCI-I/C/R: BTL-25120, fw 28.0 / 6.0 / 6.0, rev 14, B-ASC. BCI2: BTL-30829, rev 15, B-BC | BCI: MS/TP to 115200 (BST default 76800). BCI2: BACnet/IP, MS/TP to 76800, ZigBee / Air-Fi | [VERIFIED 21,27,31] |
| Tracer Summit BCU (legacy) | Old supervisor (BMTS / BMTW / BMTX) | Firmware Revision = factory software version and date; Application Software Revision = version saved at the workstation [34] | BACnet/Ethernet; BMTW and BMTX convert to BACnet/IP with BCUconfig.exe (BMTS not named) | [VERIFIED 23, a Schneider community article] |

- Strings: UC600 supports ANSI X3.4, UCS-2, ISO 8859-1 with a **64-byte maximum string length** [VERIFIED 5]. UC400 and Symbio 210/800 list ISO 10646 (UTF-8) [VERIFIED 11,12,14].
- Not documented: Tracer ES (legacy) BACnet details, UC800 PICS and points. Trane PICS for the SC/Ensemble, UC600 and UC400 (BAS-PRG019B, PRG010E, PRG007F) exist but could not be fetched [16]. The UC800 protocol mix stays LIKELY: source 18 is a Symbio 800 document.

### Device ID rules [VERIFIED]
| Situation | Rule | Source |
|---|---|---|
| Standalone UC400 | Device ID = rotary MAC (dials 042 give 042) or soft-set in TU | [16] |
| Legacy Tracer SC | SC rotary + link + MAC: SC 21, link 1, MAC 038 = **211038** | [16] |
| Tracer SC+ over MS/TP | Network number then 3-digit rotary: network 11, rotary 001 = **11001** | [8] |
| SC+ over BACnet/IP / Air-Fi | Network + rotary (1 and 42 = 01042; 13 and 001 = 13001) | [8] |
| SC+ rotary range | 1-419; 0 is factory and cannot be used | [8] |
| SC+ network numbers | Keep 4190 or below, or the SC+ cannot propose IDs | [8] |
| Software device ID range | 1-4194302 (the UC600 guide's 4,194,392 and UC400 guide's 4094302 are typos) | [3,17,5,16] |
| BCI2-R | No dials; factory address random 031-127 (on a label); Device ID defaults to the address | [27] |
- A unit moved from a legacy SC to an SC+ (or between systems) can change its device ID. Re-map points by name.

## Addressing and MS/TP

- MS/TP MAC 001-127. UC600: MAC 0 is reserved for a Tracer SC on the link. Symbio 800: rotary 000 disables MS/TP [VERIFIED 5,17].
- Set the rotary address **before** power-up and keep it unique on the link [VERIFIED 22,16].
- Default baud 76800 on UC600, Symbio 700/800 and BST-set units [VERIFIED 5,3,17,22].
- SC+ limits: 60 devices per MS/TP link, 180 MS/TP per SC+, 240 BACnet/IP, Modbus RTU 90 per SC+ / 30 per link, LonTalk 120 per link, 240 per facility [VERIFIED 8,9].
- One BBMD per subnet; UDP ports must match across SC+s [VERIFIED 8]. Symbio 800: enable its BBMD only if it is the only BACnet/IP device on its subnet [VERIFIED 17].
- Not documented: Max Master, bias and EOL details for Trane links.

- **Live reads**: HVAC-Network-Scanner's field-verified profiles (2026-04-20) key on Vendor_Name `The Trane Company` with Model_Name `Tracer SC+`, `Tracer SC`, `Symbio 400-500`, `Symbio 700-800`, `UC400`, `UC600` and `TES Workstation` (a Tracer Ensemble workstation that rejects ReadPropertyMultiple) [LIKELY 37: a third party's code built from real devices]. Home Assistant BACnet integration telemetry adds `Tracer Summit Enhanced BCU (BMTX), M2` with Firmware_Revision `17.073` [VERIFIED 38]. All of these match a product line. Still unread: where a Symbio puts its release (Application_Software_Version or Firmware_Revision).

## Programming workflow

1. Tracer TU connects by USB (best), LAN to a system controller (port 80, 443 for HTTPS), BACnet Discovery, Single Link Access through a UC800 (fw 5.24+), or the TU Communication Adapter through a zone sensor [VERIFIED 15].
2. TGP2 (Utilities > TGP2 Editor in TU) is the graphical programming tool [VERIFIED 10,8].
3. File Transfer Utility (in TU): mass download of firmware, configurations, backups and programs to SCs, UC210/400/600 and wireless devices [VERIFIED 15].
4. For a non-Trane BAS on UC210/400/600 and BCI-I/R/C (not UC800) use the BACnet Setup Tool [VERIFIED 21,22]:
   - Set "System Control Command" (BO1) to **BAS Control**. The default, Standalone, ignores BAS setpoints. Verify on BI1 "System Control Status".
   - Pick IP or SI units. Defaults: SI, 76800 baud, device ID = rotary.
   - Power the unit at least 120 s before connecting. Do not interrupt a BCI's first point-list build ("Rebuild BCI Points" exists).
   - UC600: BAS sensor points are out of service by default; its guide covers BST for baud, device ID and units, and full configuration needs Tracer TU 8.2+ [VERIFIED 5].
   - Symbio 400-B/500 do **not** use BST: the Symbio UI (USB, `http://198.80.18.1`) "replaces the need to use the BACnet Setup Tool". Tools > BAS Control Selection sets each sensor and setpoint to BAS or Local (then save); BAS sensor points start out of service; protocol settings are under Installation > Identification and Communications > Protocol Configuration [VERIFIED 4].
   - Symbio 210, 700 and 800: no BAS-enable step was read; see the unit's integration guide [UNVERIFIED].
5. SC+ software: Synchrony upgrades from the UI, USB stick or TU; no service tool needed since 5.0 [VERIFIED 8,24].

### Standard application point names
Naming grammar [VERIFIED pattern 2-8,17]: `Local` = hard-wired sensor; `BAS` = written by the BAS; `Active` = arbitrated value in use (trend this); `Status` = feedback; `Request` / `Command` = commandable; `Diagnostic: ...` = diagnostic BVs.
**Tag by name, not instance**: AV112 is "Space CO2 Concentration BAS" on a fan coil but "Discharge Air Temperature Setpoint Active" on a WSHP; Reset Diagnostic is BV-10110 on Symbio 700/IntelliPak and BV-10101 on Agility [VERIFIED 4,7,3,2,17].

#### UC400 / Symbio 500 VAV (names only; instances not published) [VERIFIED 8]
- AI: Space Temperature Local (AI1), Space Temperature Setpoint Local (AI2), Space CO2 Concentration Local, Discharge Air Temperature, Supply Air Temperature Local.
- AO: Air Valve Position Status, Supply Fan Speed, Water Valve Position. BO: Fan Output, ECM Fan Output, Heat Output 1-3. BI: Occupancy Input.
- AV: Air Flow Setpoint Active / Minimum / Maximum (and Heat, Standby variants), Discharge Air Flow, Space Temperature Active / BAS, Space Temperature Setpoint Active / BAS, Space CO2 Concentration Active / BAS, Ventilation Setpoint Active / BAS / Local, Unoccupied Cooling / Heating Setpoint, Occupied Offset, Standby Offset.
- MV: Occupancy Request / Status, Heat Cool Mode Request / Status, Emergency Override BAS, Air Flow Override, Water Valve Override. MI: Communication Status, Timed Override Status.

#### Symbio 400-B/500 fan coil / blower coil / UV (selection of 56) [VERIFIED 4]
| Name | ID | Name | ID |
|---|---|---|---|
| Space Temperature Local | AI1 | Space Temperature BAS | AV14 |
| Space Temperature Setpoint Local | AI2 | Space Temperature Setpoint BAS | AV27 |
| Space Humidity Local | AI3 | Space Temperature Setpoint Active | AV28 |
| Discharge Air Temperature | AI4 | Unoccupied Cooling / Heating Setpoint | AV23 / AV24 |
| Entering Water Temperature Local | AI5 | Occupied Offset | AV30 |
| Outside Air Temperature Local | AI8 | Supply Fan Speed Request | AV63 |
| Space CO2 Concentration Local | AI21 | Space CO2 Concentration BAS | AV112 |
| Outdoor Air Damper Position | AO1 | Occupancy Input | BI1 |
| Chilled Water Valve Command | AO2 | Supply Fan Status | BI5 |
| Heating Valve Command | AO3 | Diagnostic: Filter Change Required | BV8 |
| Outdoor Air Temperature BAS / Active | AV1 / AV3 | Heat Cool Mode Request | MV4 |
| Space Humidity BAS / Active | AV2 / AV6 | Supply Fan Speed BAS | MV8 (and MO1, as printed) |
| Entering Water Temperature BAS / Active | AV4 / AV5 | Emergency Override BAS | MV9 |

#### Symbio 400-B/500 WSHP additions [VERIFIED 7]
- Leaving Water Temperature AI8, Compressor Speed Command AO2, Source Water Temperature BAS AV4, Space Temperature Active AV59, Discharge Air Temperature Setpoint Active AV112, Condensate Overflow Input BI4, Supply Fan Status BI6, Refrigerant Leak Detection System Input BI7, Supply Fan Enable BO1, Compressor 1/2 Command BO4/BO5, Reversing Valve Output BO7. Supply Fan Motor Signal Output AO1 "cannot be written to".

#### UC400 FC/BC/UV/WSHP and Symbio 500 vs communicating zone sensor [VERIFIED 6, Table 3 p.13]
- Space Temperature Local AI1, Space Temperature BAS AV14, Unoccupied Cooling/Heating Setpoint AV23/AV24, Space Temperature Setpoint BAS AV27, Occupied Offset AV30; same IDs as the Symbio 400-B/500 guide.
- Differs by application: Heat Cool Mode Request BAS MV4 (UC400 WSHP) / MV3 (VS-WSHP); Occupancy Request MV6 (WSHP) / MV1 (VS-WSHP) (1 Occupied, 2 Unoccupied, 3 Occupied Bypass, 4 Occupied Standby). Supply Fan Speed Status and the economizing setpoints were still unreadable.

#### Symbio 700 Voyager 3 (selection) [VERIFIED 3]
- AI: Outdoor Air Temperature Active AI-10118, Discharge Air Temperature Local AI-10124, Return Air Temperature Input AI-10126, Duct Static Pressure Local AI-10155, Space Temperature Input AI-10218, Space CO2 Concentration Input AI-11103, Sensor Battery Status AI-11150.
- BV (writable): Occupancy Input BAS BV-10113 (15-min heartbeat), Cooling Lockout BAS BV-10115, Unit Stop Command BV-11113, Demand Limit Request BAS BV-11226, Reset Diagnostic BV-10110.
- MV (writable): Emergency Override BAS MV-10102 (1 Normal ... 6 Fire), Economizer Airside Enable BAS MV-10103, Heat Cool Mode Request MV-10104, Occupancy Request MV-10106 (adds 5 Auto), Timed Override Request MV-10110.

#### Symbio 800 IntelliPak and Agility chiller (selection) [VERIFIED 2,17; Agility access LIKELY]
- IntelliPak (rev C of the list, Dec 2025, firmware 62000663-4-20-0006, supersedes rev B [32]): Discharge Air Temperature AI-10124, Discharge Air Temperature BAS AV-10111 (heartbeat 900 s), Discharge Air Cooling Setpoint BAS AV-10121, Demand Limit Setpoint AV-10163, Diagnostic Present BI-10176, Cooling Lockout BAS BV-10115, Occupancy Status MI-10103.
- Agility: Chilled Water Setpoint AV-10100, Demand Limit Setpoint AV-10101, Hot Water Setpoint AV-10102, Chiller Auto Stop Command BAS BV-10102, Chiller Mode Command BAS MV-10100, Chiller Running State BI-10109, Operating Mode MI-10100.
- VRF through SC+: device names `VRF_<controller IP>:<port>_<MNET address>`; each controllable value has a BAS point and an arbitration point [VERIFIED 19].

## Tools and files

| Tool | Facts | Tag |
|---|---|---|
| Tracer TU | Files: controller config "UCxxxConfig"; TGP2 `.tgp2` and `.bc`; backups and Facility Configuration Export `*.zip`; reports `.csv`; chiller reports XML; importable "CSET" file | [VERIFIED 15] |
| TU licensing | Per PC (Software Serial Number + PC ID), expires, two-week grace. Tiers: Pro-Chiller View, Professional, Unlimited, Pro-Controls, Advantage, Complete | [VERIFIED 15] |
| BACnet Setup Tool 3.1.104 | Free; UC210/400/600, BCI-I/R/C (not UC800); data source, name, time, baud, device ID, units; USB | [VERIFIED 21,22] |
| Symbio UI | Built into Symbio 400-B/500; USB only, `http://198.80.18.1`; BAS Control Selection, protocol configuration | [VERIFIED 4] |
| SC+ backups | micro-SD holds 10 (FIFO), licence files excluded; TU can back up and restore | [VERIFIED 8] |
| Concierge | Setup Wizard on the display (Technician Tools PIN 4833) | [VERIFIED 25] |
| BCI2-R / Symbio web UI | Over the USB service port; BCI2-R at 198.80.18.1; Symbio 800 web UI is USB-only (its Ethernet ports give no access) | [VERIFIED 27,18] |
- Not documented: SC+ default IP and backup file extension.

### Compatibility and upgrade rules
| Product | Rule | Source |
|---|---|---|
| Tracer SC -> SC+ | SC+ 5.0 (Feb 2018) is a "simple, drop-in, replacement" | [VERIFIED 24] |
| SC+ Comm 3/4 | Before 6.0 (June 2024) a communication bridge was needed; 6.0 "or greater" wires legacy controllers directly | [VERIFIED 9,24] |
| SC+ BACnet/SC | 5.6 (Sept 2021) = Node only; 5.8 (May 2023) adds Node + Hub and Node + Hub + CA | [VERIFIED 24] |
| SC+ COV datalogs | 5.5 (Dec 2020) per the round-4 read; an earlier read of the same page gave 5.6 | [LIKELY 24] |
| SC+ other releases | 5.7 (Dec 2022) BACnet capture, NTP; 6.1 (Jan 2025) updated BTL certification | [VERIFIED 24] |
| SC+ version on BACnet | Not published. Seen on the wire, a legacy Tracer SC (model `Tracer SC`) reported Firmware_Revision `2.6.30_HwVer12A-hydra` (a kernel/hardware build) and Application_Software_Version `v3.00.0558 (release)` (the release) [VERIFIED 35]. Symbio BTL firmware strings have the same build form ("4.4.44_SCNbuild-Tracer SC-DEVELOPMENT") [30,31]. niagara-mcp therefore reads the SC/SC+ release from Application_Software_Version only; that an SC+ does the same is LIKELY | [LIKELY 30,31,35] |
| SC+ 6.2 (May 2025) | DHCP for BACnet/IP devices, API Builder; Trane Connect SSO needs 6.2+ | [VERIFIED 24] |
| SC+ upgrades | Blocked when the Software Maintenance Plan has expired | [VERIFIED 8] |
| TU BACnet Discovery | Needs firmware 8.6+ on all devices | [VERIFIED 15] |
| UC800 Single Link Access | Needs UC800 fw 5.24+; UC800 / BCI-C file transfer, backup and chiller config only over direct USB | [VERIFIED 15] |
| TU incremental configuration save | Build 2.65+, needs a sealed factory configuration | [VERIFIED 15] |
| Concierge 2H/2C and Bypass Damper templates | TU 9.4+ (10.4+ changes the template path) | [VERIFIED 26] |
| BACnet Setup Tool 3.1.104 | Not backward compatible: uninstall the old version first; Windows 7 SP1/10 only | [VERIFIED 21] |

## Priorities and overrides

| Priority | Use | Source |
|---|---|---|
| 1 | Life safety | [VERIFIED 8] |
| 5 | Third-party BAS on sensor-backed setpoints: "A BAS can control at priority 5 or higher" | [VERIFIED 6] |
| 6 | Minimum on/off (reserved) | [VERIFIED 6] |
| 7 | Trane communicating touch-screen zone sensor | [VERIFIED 6] |
| 8 | SC+ "Manual Override High" | [VERIFIED 8] |
| 9 | SC+ Linear Reset with Trim/Respond ("should be set to") | [VERIFIED 8] |
| 11 | SC+ "Manual Override Medium" | [VERIFIED 8] |
| 13 | SC+ "Manual Override Low" (default for user overrides; simple override also uses 13) | [VERIFIED 8] |
| 14 | Air-Fi sensor setpoint (Symbio 700) | [VERIFIED 3] |
| 15 | Wired setpoint input (Symbio 700) | [VERIFIED 3] |

- Symbio 700: write Space Temperature Setpoint BAS "at a higher priority than 14" [VERIFIED 3].
- Third parties should write **only to points with "BAS" in the name** [VERIFIED 10]. UC/BCI units must be in BAS Control (BST) or they ignore BAS values [VERIFIED 22]; on Symbio 400-B/500 each point is set to BAS in the Symbio UI [VERIFIED 4].
- Tracer TU Override Request window lists the owners: "The owner with the lowest value priority determines the output" [VERIFIED 10].
- BCI2-R web UI overrides do not expire [VERIFIED 27].
- For niagara-mcp (writes at 8 by default): 8 is the SC+ "Manual Override High" slot, so an SC+ operator and this tool share it. 9 and 11 are SC+ slots as well; only 10 and 12 have no documented Trane user. No Trane document recommends a priority for third parties beyond "5 or higher" (sensor-backed setpoints [6]) and "higher than 14" (Symbio 700 setpoints [3]), so any choice is UNVERIFIED: confirm per site with the TU Override Request window. Do not use 6-7.

### Refreshing BAS-written values (what each document says)
| Line | Rule | Applies to | Tag |
|---|---|---|---|
| Symbio 400-B/500 | "minimum periodic refresh rate ... is 15 minutes"; else the object faults and the unit reverts to its own sensor; sensor objects start in fault at power-up | Space Temperature BAS, Outdoor Air Temp BAS, Space Humidity BAS, Entering Water Temp BAS (WSHP table: Source Water Temperature BAS) | [VERIFIED 4,7] |
| Symbio 700 | "Heartbeat Interval (seconds)" 900; Occupancy Input BAS "must be written to once every 15 minutes"; expiry behaviour not described | Sensor BAS AVs (outdoor / space / return temperature and humidity, space static pressure, space CO2) and Occupancy Input BAS BV-10113 | [VERIFIED 3] |
| Symbio 800 IntelliPak | "Heartbeat (seconds)" column 0 or 900; no text defines it | Some BAS analogs, e.g. AV-10111 | [LIKELY 2,32: listed, behaviour not documented] |
| UC600 | BAS must "provide a routine update"; the value "maintains the last value written" | BAS sensor points (out of service by default) | [VERIFIED 5; interval NOT documented] |
| UC210 / UC400 / Symbio 210 / Agility | Nothing found | — | Not documented |
- Setpoint BAS points have no stated refresh rule: Symbio 700 lists heartbeat 0 on them, and the Symbio 400-B/500 guides print none.
- niagara-mcp sets `write_refresh_s` (the 15-minute warning on every proposed override) only on Symbio 400-B/500 and Symbio 700, and adds a line-specific note on those, on Symbio 800 and on UC600.
- "Periodic refresh is not recommended" in the zone sensor guide [6] is about communicating sensors on ReliaTel / Symbio 800, a different topic.

## Diagnostics

| Object | ID | Product | Source |
|---|---|---|---|
| Communication Status | MI3 | Symbio 400-B/500 FC | [VERIFIED 4] |
| Communication Status | MI (no instance printed) | UC400 / Symbio 500 VAV | [VERIFIED 8] |
| Diagnostic Present | BI-10176 | Symbio 800 IntelliPak | [VERIFIED 2] |
| Reset Diagnostic / Reset Diagnostic Request | BV-10110 (700), BV2 (400-B/500 FC), BV-10101 (Agility) | | [VERIFIED 3,4,17] |
| On-Board I/O Firmware Major / Minor Version | AI-11132 / AI-11133 | Symbio 700 | [VERIFIED 3] |
| Module firmware versions | AI-11134 to AI-11145 | Symbio 700 | [VERIFIED 3] |
| Sensor Battery Status | AI-11150 (%) | Symbio 700 | [VERIFIED 3] |
- VAV diagnostic BVs (UC400 / Symbio 500): Diagnostic: Air Flow Override Local, Flow Sensor Calibration Failure, Flow Sensor Failure, Low Primary Air Flow, High Air Flow [VERIFIED 8].
- Not documented: state meanings of Diagnostic Present and Communication Status; no thresholds published.
- Diagnostic names are VERIFIED [2,32]; that Diagnostic Present / `Diagnostic: ...` above 0 means active is LIKELY (no document defines the states).
- Tool side: TU Override Request window shows who owns a point (a renamed BACnet device is not labelled "BACnet" there) [VERIFIED 10]; SC+ BACnet Service Filtering stops Who-Has storms; "The UC600 has no BACnet filtering option" [VERIFIED 20].

## Web and other APIs

- Tracer SC+ "API Builder" licence (6.2, May 2025): the SC+ is a **REST client** (GET/POST/PUT, JSON) pulling from external APIs, up to 1,000 points; it "does not allow the SC+ to operate as a server" [VERIFIED 8,24].
- SC+ "Web Services" exists in the IOM contents but the text was not readable. Endpoints, auth and any inbound REST/XML server are **not confirmed** [8]. The often-cited `/evox/` path has no source [UNVERIFIED]. A third-party "trane-mcp" says it wraps the "API Builder surface", with no paths or auth, which conflicts with API Builder being a REST client [UNVERIFIED 28]. The SC+ IT card says "No incoming port required" for the standard remote-access setup (internet side, not the BAS LAN) [VERIFIED 33].
- Modbus: server licence up to 10,000 points (first 500 in Core); client 1,000 points [VERIFIED 8].
- SC+ licences: Base (factory, TIS, up to 240 devices, no control apps), Core Application, add-ons (CPC, Adv. CPC, CPC Mission Critical, VRF, API Builder, Modbus Server, Demand Management), Demo (5 days) [VERIFIED 8].
- niagara-mcp has no Trane API actions: no inbound endpoint is verified.

## Commissioning checklist

1. Confirm vendor ID 2 and the model; read Max_APDU from the Device object (not documented) [1].
2. Check rotary addresses before power-up: unique, 001-127, not 0 on a UC600 link; Symbio 800 rotary 000 disables MS/TP [VERIFIED 5,16,17,22].
3. Check device IDs against the supervisor in use (legacy SC 211038 style vs SC+ 11001 style); keep SC+ network numbers at or below 4190 [VERIFIED 8,16].
4. BCI2-R: read the random factory address from its label [VERIFIED 27].
5. UC210/400/600 and BCI: run the BACnet Setup Tool: System Control Command = BAS Control, confirm System Control Status, units, baud. Power 120 s first; do not interrupt a BCI point-list build [VERIFIED 22]. UC800 needs Tracer TU instead [VERIFIED 22]. Symbio 400-B/500: use BAS Control Selection in the Symbio UI and put the BAS sensor points in service [VERIFIED 4].
6. Write only "BAS" points, at the priority agreed for the site (see the table); avoid 6-7 [VERIFIED 6,10].
7. BAS-supplied sensor values on Symbio 400-B/500, and sensor values and Occupancy Input BAS on Symbio 700, must be refreshed at least every 15 min from logic or a schedule [VERIFIED 3,4,7]. Other lines: see the refresh table; UC600 wants a routine update with no stated interval [5].
8. UC600 (especially KCC units): do not discover or read its Trend Logs; delete unused data logs and TU trends; stop Who-Has toward it (SC+ BACnet Service Filtering where an SC+ is present) [VERIFIED 20]. niagara-mcp skips trend-log reads on every UC600; the KB is about a KCC-programmed UC600 on a JCI front end and names no firmware, so for other UC600s that is a precaution.
9. When a value will not follow, open the TU Override Request window to see the owning priority [VERIFIED 10].
10. TU BACnet Discovery needs device firmware 8.6+ [VERIFIED 15].

## Known problems

- UC600 MS/TP link drops, TD7 hangs during third-party integration -> front end discovers its data logs or floods Who-Has; CPU hits 100 % and the UC600 has no Who-Has filter -> disable data-log discovery, delete unused data logs/TU trends, stop Who-Has [VERIFIED 20; reported for a KCC-programmed UC600 on a JCI BAS, no firmware stated; the UC600 guide 5 is silent].
- BAS setpoints ignored -> UC/BCI unit in Standalone (BST default) -> set BAS Control with BST, verify System Control Status [VERIFIED 22]. Symbio 400-B/500 -> point still set to Local, or BAS sensor point out of service -> BAS Control Selection in the Symbio UI [VERIFIED 4].
- BAS sensor value reverts after about 15 min or the object faults (Symbio 400-B/500, Symbio 700) -> no periodic rewrite -> refresh every 15 min or less [VERIFIED 3,4,7].
- BCI point list incomplete after first power-up -> wait 2 minutes; USB power alone is not enough for BAS point configuration [VERIFIED 22].
- Device IDs changed after an SC replacement -> legacy SC 6-digit IDs vs SC+ network+MAC -> re-map by name [VERIFIED 8,16].
- Point name maps to a different instance on the next unit -> instances differ per application -> match on name [VERIFIED 4,7].
- Override will not clear on a BCI2-R -> its web UI overrides do not expire -> release them in the BCI2-R UI [VERIFIED 27].
- BCI points incomplete -> first point-list build interrupted -> "Rebuild BCI Points" [VERIFIED 22].
- Long object names fail on a UC600 -> 64-byte string limit [VERIFIED 5].
- Cannot reach a UC800 with BST -> not supported; use Tracer TU [VERIFIED 22].
- Writes collide with SC+ operators -> both at priority 8 (Manual Override High) -> pick another priority for this tool [VERIFIED 8].
- Forum threads ("No BACnet Trane UC 400 with Router", "Trane WSHP BACnet controls and Tridium", "Intellipak BACnet integration - Comm 3", "Tracer TU Trane BACnet service tool UC400") show integration and write problems; bodies unreadable, causes UNVERIFIED [29]. Tracer TU's per-PC expiring licence vs the free but limited BST is a recurring cost of access [VERIFIED 15,21].

## Sources

1. ASHRAE/BACnet International, Assigned Vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. Trane Symbio 800 Integration Points List, IntelliPak, BAS-PTS003B-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Points%20List/BAS-PTS003B-EN_12042024.pdf
3. Trane BACnet and Modbus Integration to Voyager 3 with Symbio 700, BAS-SVP066B-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP066B-EN_04132024.pdf
4. Trane Symbio 400-B/500 Integration Guide (FC/BC/UV), BAS-SVP060A-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP060A-EN_10082022.pdf
5. Trane Tracer UC600 Integration Guide, BAS-SVP18E-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP18E-EN_07012022.pdf
6. Trane Touch Screen Programmable Zone Sensor Integration Guide, BAS-SVP080A-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP080A-EN_08302023.pdf
7. Trane Symbio 400-B/500 Integration Guide, WSHP, BAS-SVP061C-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP061C-EN_01102026.pdf
8. Trane Tracer SC+ with Tracer Synchrony IOM, BAS-SVX077V-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Installation%20Operation%20and%20Maintenance/BAS-SVX077V-EN_07312026.pdf
9. Trane Tracer SC+ Product Data, BAS-PRD038Q-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Product%20Data/BAS-PRD038Q-EN_03312026.pdf
10. Trane Support KB, "How do you determine what's overriding a point using Tracer TU": https://support.trane.com/hc/en-us/articles/31863174875533-How-do-you-determine-what-s-overriding-a-point-using-Tracer-TU
11. BTL Listing 25122, Trane UC400: https://bacnetinternational.net/btl/listings/trane usa, inc./BTL_Listing_25122_Trane_UC400-2.pdf
12. BTL Listing 30575-1, Trane Symbio 800: https://bacnetinternational.net/btl/listings/trane usa, inc./BTL_Listing_30575-1_Trane_Symbio800.pdf
13. BTL Listing 30974, Trane Tracer Ensemble: https://bacnetinternational.net/btl/listings/trane usa, inc./BTL_Listing_30974_Trane_TracerEnsemble.pdf
14. BTL Listing 30737, Trane Symbio 210: https://bacnetinternational.net/btl/listings/trane usa, inc./BTL_Listing_30737_Trane_Symbio210.pdf
15. Trane Tracer TU Service Tool User Guide, BAS-SVU047C-EN: https://aem-prd-www.trane.com/content/dam/Trane/Commercial/global/building-management-&-automation-systems/service-tools/tracer-tu/BAS-SVU047C-EN_09152022.pdf
16. Trane Tracer UC400 for VAV Units IOP, VAV-SVX07F-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Installation%20Operation%20and%20Maintenance/VAV-SVX07F-EN_04092020.pdf
17. Trane BACnet and Modbus Integration to Agility with Symbio, BAS-SVP047B-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP047B-EN_09092023.pdf
18. Trane LonTalk Integration Guide, Symbio 800, BAS-SVP084A-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP084A-EN_08302024.pdf
19. Trane Mitsubishi VRF Integration License for SC+, BAS-SVP044C-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Integration/BAS-SVP044C-EN_10122025.pdf
20. Trane Support KB, "UC600 KCC unit integration issues with JCI/third-party vendor BAS": https://support.trane.com/hc/en-us/articles/44433560370957-UC600-KCC-unit-integration-issues-with-JCI-third-party-vendor-BAS-MS-TP-link-loses-comm-TD7-not-working
21. Trane BACnet Setup Tool 3.1.104 README: https://trane.com/content/dam/Trane/Commercial/software/tools/BACnet_Setup_Tool_README.pdf
22. Trane Support KB, "Trane BACnet Setup Tool - Setup Trane BCI/UC for Integration into non-Trane BAS": https://support.trane.com/hc/en-us/articles/360060611371-Trane-BACnet-Setup-Tool-Setup-Trane-BCI-UC-for-Integration-into-non-Trane-BAS
23. Schneider Electric Community, "Convert Trane BCU from BACnet Ethernet to BACnet IP": https://community.se.com/t5/Building-Automation-Knowledge/Convert-Trane-BCU-BMTW-or-BMTX-from-BACnet-Ethernet-to-BACnet-IP/ta-p/9390
24. Trane, Tracer SC+ / Synchrony highlighted features by release, BAS-SLB131-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Sales/BAS-SLB131-EN_06252025.pdf
25. Trane Tracer Concierge IOM, BAS-SVX074E-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Installation%20Operation%20and%20Maintenance/BAS-SVX074E-EN_06102023.pdf
26. Trane Support KB, "LCU UC400 BACnet MS/TP Controller preprogrammed for RTU or Heat Pump": https://support.trane.com/hc/en-us/articles/5647419530637--LCU-UC400-BACnet-MS-TP-Controller-preprogrammed-for-RTU-or-Heat-Pump
27. Trane Support KB, "BCI2-R Setup Information": https://support.trane.com/hc/en-us/articles/6790033293581-BCI2-R-Setup-Information
28. Glama listing, NoBanks/trane-mcp (third-party): https://images.glama.ai/mcp/servers/NoBanks/trane-mcp
29. hvac-talk thread titles (bodies unreadable): https://hvac-talk.com/vbb/threads/2233199-No-BACnet-Trane-UC-400-with-Router ; https://hvac-talk.com/vbb/threads/1425891-Trane-WSHP-BACnet-controls-and-Tridium ; https://hvac-talk.com/vbb/threads/1791411-Intellipak-BACnet-integration-Comm-3 ; https://hvac-talk.com/vbb/threads/1324321-Tracer-TU-Trane-BACnet-service-tool-UC400
30. Trane Symbio 800 PICS, BAS-PRG023C-EN (Mar 2021): https://www.trane.com/content/dam/Trane/Commercial/global/controls/controls-literature/symbio/symbio-page-literature-/BAS-PRG023C-EN_03212021.pdf
31. BTL Listings 25120 (BCI-I/C/R) and 30829 (BCI2) (file names not recorded): https://bacnetinternational.net/btl/listings/trane usa, inc./
32. Trane Symbio 800 Integration Points List, IntelliPak, BAS-PTS003C-EN (Dec 2025): https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Points%20List/BAS-PTS003C-EN_12172025.pdf
33. Trane Tracer SC+ IT setup card, BAS-SLM054B-EN: https://elibrary.tranetechnologies.com/public/commercial-hvac/Literature/Sales/BAS-SLM054B-EN_09222020.pdf
34. Tracer Ensemble help, "Device - BMTS, BMTW and BMTX" (customer-hosted copy): https://trane.kellogg.edu/TracerEnsemble/Help/en-US/Status/Legacy_Equipment/Device_—_BMTS_BMTW_and_BMTX.htm
35. Steve Karg BACnet capture library, plugfest-2011-trane-1.pcap (decoded ReadProperty acks): https://kargs.net/captures/
36. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
37. jamesccupps/HVAC-Network-Scanner (MIT), hvac_scanner/device_profiles.py, entries marked "field-verified 2026-04-20": https://github.com/jamesccupps/HVAC-Network-Scanner (third-party field report, single author)
38. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

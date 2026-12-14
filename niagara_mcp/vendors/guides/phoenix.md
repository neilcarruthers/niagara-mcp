Phoenix Contact building automation field guide: Emalytics (Phoenix's Niagara-based BMS brand), ILC 2050 BI / BI-L and
ILC 2250 BI / BI-L controllers on Inline I/O, CATAN C1 modular room/building controller, and PLCnext Control (general PLC).
Niagara-based: ILC 2050 BI(-L) and ILC 2250 BI are Niagara 4 controllers engineered in Workbench/Emalytics; treat them like a JACE.
Not Niagara: PLCnext Control (IEC 61131 / Linux PLC, no native BACnet). CATAN C1: whether it runs Niagara on-device is not confirmed.
Naming correction: the ILC 2050 BI is NOT a PC Worx PLC with a BACnet configurator. Its datasheet says "Programming tool: Emalytics",
"Programming languages: Niagara Framework" [VERIFIED 7]. No PC Worx BACnet configurator was found for any current product [UNVERIFIED].
Also covered: EMpro energy meters (BACnet field devices, BTL-listed at FW 2.0.0; new meters sit at device instance 4194303 until commissioned) [VERIFIED 29, 30].
Background: Phoenix bought SYSMIK GmbH Dresden in 2015; that is why the factory login is `sysmik` and the I/O driver is `SysMikScaIo` [VERIFIED 3, 4].

## Identify it on the network

- BACnet vendor ID **226**, listed as `Phoenix Contact GmbH & Co. KG` [VERIFIED 1].
- Do not confuse with **Phoenix Controls** (lab airflow), a different company with its own BTL listings [VERIFIED 2].
- What an ILC 2050 BI reports: Phoenix's own PICS (109215_en_00, 19 Aug 2019) gives **Vendor Name `Tridium`**, Application Software Version and Firmware Revision both `4.7.110.32.2` (a Niagara build), protocol revision 14, segmentation both ways (transmit window 10) [VERIFIED 43, as documented]. So the ILC presents as a Niagara 4 station, not under Phoenix's 226. The PICS gives no Vendor_Identifier number or Model_Name value; Niagara 4 stations seen in internet-scan banners report vendor name `Tridium` and Model_Name `Niagara4 Station`, and an OEM-branded one kept `Tridium` too, so expect the ILC to look like any Niagara station [LIKELY]. This bolt-on keys on vendor 226 and the name `Phoenix Contact`, so it will only recognise an ILC whose Model_Name names it; treat an ILC as a Niagara station (it is one).
- Not documented: exact `model-name` string for ILC 2050 BI; default device instance of ILC 2050/2250 BI. The bolt-on matches "ILC 2050 BI" / "ILC 2250 BI"; a Device object that reports a Niagara model name without "ILC" would be missed [UNVERIFIED].
- Hypothesis to test on a live unit: the BTL "firmware" 4.10.4.34 has the shape of a Niagara 4.10 update 4 build number, so the Device object's version strings may be the Niagara version, not a Phoenix firmware number [UNVERIFIED 32].
- Searched 2026-12-06 without an answer to the three points above: BTL-31019 (no vendor ID, no Model_Name), ILC manual pp.31/34/40/41/49, Phoenix ILC 2050 BI and 2250 BI-L product pages, Niagara BACnet guide.
- **EMpro default device instance 4194303** ("not valid for ongoing operation and must be changed"); default device name = model name + serial number. Treat any EMpro at 4194303 as uncommissioned and expect duplicates on a new job [VERIFIED 29].

| Product | Art. no. | What it is | BACnet |
|---|---|---|---|
| ILC 2050 BI | 2403160 | Niagara 4 controller on Inline I/O. Cortex-A8 1 GHz, 1 GB RAM, 2 GB eMMC, Linux, 4x RJ45 (2 logical IP interfaces), 2x RS-485, USB-A, mini-USB, microSD, RTC. Up to 63 Inline modules | **B-BC**, **BTL-31019** at FW 4.10.4.34, protocol rev 15, tested 15 Mar 2023 [VERIFIED 2, 7, 32] |
| ILC 2050 BI-L | 2404671 | Same plus LonMark TP/FT-10 | B-BC (same listing) [VERIFIED 2, 8, 9] |
| ILC 2250 BI | 1541303 | Successor: quad-core (Arm Cortex-A53 4x 1.6 GHz, 2048 MB LPDDR4, 512 kB NVRAM, 5 GB eMMC [VERIFIED 34]), 63 I/O modules, secure boot / signed SW / TPM; retrofit replacement for ILC 2050 BI(-L); engineered with Emalytics / Niagara | No BTL listing found [VERIFIED 5, 10] |
| ILC 2250 BI-L | 1535543 | LON variant of 2250 BI: "one LON interface (CEA-709)", four LAN, two USB, two RS-485, Niagara 4 [VERIFIED 11] | No BACnet or BTL statement on the product page; no BTL listing found [VERIFIED 11, 2] |
| CATAN C1 EN | 1371432 | Modular building controller (listed under the PLCnext Control family). 14 configurable I/O, 3x Ethernet, 2x RS-485, 2x USB-C, 2x SPE to Catan modules (DALI 4 lines; I/O 24 channels), KNX approved. Niagara licence SKUs `NC4-CATAN-xxx` | Not stated; no BTL listing found [VERIFIED 5, 12] |
| PLCnext Control | AXC F 1152/2152/3152 (e.g. 2404267) | General IEC 61131 / Linux PLC | **No native BACnet**; Phoenix staff on the PLCnext forum: 19 Feb 2020 "not on the development roadmap"; 30 Apr 2021 no plans to implement or certify it for the AXC F 2152; 4 Apr 2025 "no changes to report" [VERIFIED 13] |
| EMpro energy meters | EEM-MA390-R (1576552), EEM-MA391-R (1576585), EEM-MA390-R-24DC (1576594), EEM-MA790-R (1576595) | Energy meters | B-ASC, **BTL-31504**, FW 2.0.0, tested 26 Feb 2026 [VERIFIED 2, 30] |

### PICS / BTL limits
| Product | Listing | COV | Max APDU / segmentation |
|---|---|---|---|
| ILC 2050 BI / BI-L | BTL-31019, B-BC, FW 4.10.4.34, rev 15 [VERIFIED 32] | DS-COV-A, DS-COV-B, DS-COVP-B, DS-COVU-B [VERIFIED 32] | Not stated |
| EMpro | BTL-31504, B-ASC, FW 2.0.0 [VERIFIED 30] | DS-COV-B; COV on all measured values, each AI needs a COV increment; **max 4 COV subscriptions per AI** [VERIFIED 28, 30] | Not stated |

- ILC 2050 BI BIBBs, full list from the listing: DS-RP/RPM/WP/WPM A+B, DS-COV-A/B, DS-COVP-B, DS-COVU-B, DS-V-A, DS-M-A; AE-N-A, AE-N-I-B, AE-N-E-B, AE-ACK-A/B, AE-ASUM-B, AE-ESUM-B, AE-INFO-B, AE-VN-A, AE-VM-A, AE-CRL-B; SCHED-I-B, SCHED-E-B, SCHED-VM-A; T-VMT-A/I-B/E-B, T-ATR-A/B, T-VMMV-A, T-V-A; DM-DDB-A/B, DM-DOB-A/B, DM-DCC-B, DM-TS-A/B, DM-UTC-A/B, DM-RD-B, DM-BR-B, DM-R-A/B, DM-LM-A/B, DM-OCD-B, DM-ANM-A, DM-ADM-A, DM-ATS-A, DM-MTS-A; NM-RC-B; GW-EO-B. The client-side (A) roles mean the station can poll other devices, as a Niagara supervisor does. Objects (22 types): AI, AO, AV, BI, BO, BV, Calendar, CharacterString Value, Device, Event Enrollment, File, Integer Value, Large Analog Value, Loop, MSI, MSO, MSV, Notification Class, Positive Integer Value, Schedule, Structured View, Trend Log. BACnet/IP with BBMD and Foreign Device, MS/TP master at 9600, 19200, 38400, 57600, 76800 or 115200, 8802-3 10BASE-T; UTF-8 and UCS-2. Test requirements January 2022. The listing has no vendor ID, segmentation, Max APDU or Model_Name line [VERIFIED 32].
- EMpro BIBBs: DS-RP/RPM/WP/WPM/COV-B, T-VMT-I-B, DM-DDB/DOB/DCC/TS/UTC/RD-B, NM-FDR-A. Objects AI, AV, BI, BO, BV, CSV, Device, MSV, Network Port, PIV, Trend Log; BACnet/IP incl. foreign device, MS/TP 9600-115200; UTF-8 [VERIFIED 30].
- ILC BI units are Niagara stations, so APDU/segmentation behaviour follows the Niagara BACnet driver [UNVERIFIED].
- **No Max_APDU_Length_Accepted or segmentation value is published for any Phoenix product**; the PICS sit in product download areas that could not be read. Read `max-apdu-length-accepted` / `segmentation-supported` from the Device object live; fall back to single ReadProperty if RPM fails [UNVERIFIED; BTL-31019 and BTL-31504 re-read 2026-12-06, neither has these lines].

## Addressing and MS/TP

### ILC 2050 BI / BI-L
- BACnet MS/TP runs on **COM1/COM2 only** (the two RS-485 ports) [VERIFIED 7].
- Factory IP **192.168.1.1 / 255.255.255.0** on the first Ethernet interface (eth0); the second interface (eth1) is disabled by default [VERIFIED 36 (vendor manual section 3.3.1), 16]. Which port label that is was not confirmed.
- Four RJ45 ports, two logical IP interfaces; switch port allocation 1+3, 2+2, 3+1 or 4+0, with RSTP status shown on the USB service page [VERIFIED 14; allocation and RSTP detail VERIFIED 15, integrator KB, single source].
- MS/TP master baud rates 9600, 19200, 38400, 57600, 76800, 115200 [VERIFIED 32]. Not documented: MS/TP MAC range, max master, bias/termination switches. These are set in the Niagara MS/TP network as on any Niagara 4 host [UNVERIFIED].

### ILC 2250 BI and CATAN C1
- ILC 2250 BI(-L) defaults, from the user manual UM EN ILC 2250 BI rev 02 (2026-06-09), valid for Emalytics 1.11.2 or later [VERIFIED 44]:
  - eth0 (ports LAN 3/LAN 4) 192.168.1.1 / 255.255.255.0; eth1 (LAN 1/LAN 2) disabled. With no gateway the field stays empty (the 2050 BI used `0.0.0.0`).
  - Niagara platform user `phoenix` (factory password in the manual, section 3.1; it differs from the 2050 BI's). First login asks for a controller-encryption passphrase, then a new user.
  - Web-based management `https://<IP>:8443`, or `https://169.254.252.10:8443` over USB 1 (the 2050 BI used `http://172.16.0.10:8080` plus Telnet).
  - BACnet MS/TP only on COM1/COM2; RS-485 ports added with IB IL RS UNI-PAC terminals carry any serial protocol except MS/TP. Inline I/O still through the SysMikScaIo driver.
- No PICS or BTL listing on the 2250 BI product page's downloads (checked 2026-12-14). Current Niagara support there: N4-Emalytics-HW-Support 4.15.5.22.P6 and 4.14.6.22.P7, Emalytics 1.12.6 and 1.11.7.
- **BACnet identity, from Phoenix's add-on package (N4-Emalytics-HW-Support-4.15.5.22.P6, Inno Setup; jars read, nothing installed)** [LIKELY 45]: no Phoenix, SysMik or Emalytics module replaces or edits the BACnet Local Device (no reference to Vendor_Name, Vendor_Identifier or Model_Name setters on it; unlike Honeywell's Optimizer Advanced, which sets 17 / Honeywell). An ILC 2250 BI, ILC 2050 BI or CATAN C1 should therefore answer like any Niagara station: Vendor_Identifier 36, Vendor_Name `Tridium`, Model_Name `Niagara4 Station`, unless the integrator edited the Local Device. This matches the 2050 BI PICS (Vendor Name `Tridium`) [43]. Not yet read from a live controller.
- Niagara platform model names in the package's dist files (what Workbench's platform view shows, not BACnet): `SCA3` = ILC 2050 BI (SysMik OS, armv7l), `I2250` = ILC 2250 BI, `C1` = CATAN C1 [VERIFIED 45]. The Fox brandId comes from each unit's licence and is not in the package.
- The `emalyticsHVAC` module adds a BACnet **Loop** export descriptor (`BBacnetLoopDescriptor`) next to its HVAC sequence and loop blocks, so an Emalytics station can export its control loops as Loop objects, which `read_control_details` reads [VERIFIED 45; whether a given site exports them is up to the integrator].

### EMpro
- BACnet/IP (incl. foreign device) and MS/TP 9600-115200 [VERIFIED 30]; separate Network Port objects NP:1 IP and NP:2 MS/TP [VERIFIED 28]. Not documented: MAC setting method, max master.

### PLCnext Control
- No BACnet MS/TP or BACnet/IP [VERIFIED 13].

## Programming workflow

### ILC 2050 BI / 2250 BI (Niagara 4)
- Tool: **Niagara 4 Workbench / Emalytics** plus Phoenix OEM modules ("ILC-2050-BI OEM drivers/add-ons" from the product page) [VERIFIED 7, 16].
- Steps. The `sysmik` / `intesa` platform login is in the vendor manual, section 3.3 [VERIFIED 36]; the forced new passphrase and the wizard steps come from one integrator KB [VERIFIED 16, single source]. The manual edition read is the German one and may predate the Niagara 4.10 build, so expect small differences:
  1. Install the Phoenix OEM drivers/add-ons into Workbench.
  2. Workbench > Open Platform with **Platform TLS** to 192.168.1.1, login `sysmik` / `intesa`. You are forced to create a new platform passphrase and account on first login.
  3. Commissioning Wizard: licence (`.license` file or Tridium server), runtime profiles (UX, WB), optional station, LAN1/LAN2 IPs, users, install modules, reboot.
- Inline I/O: Driver Manager > New > `SysmikScaIoNetwork`; Device Manager > Discover reads the connected terminals; add points. I/O appears as network > terminals ("Klemmen") > data points [VERIFIED 4].
- Licensing (Emalytics Controller, by data points): NC4-100, NC4-250 (2404194), NC4-500 (2404195), NC4-1250 (2404196), POINTS-1250 (2404201); each needs an SMA (e.g. NC4-250-SMA-1YR 2404204). Supervisor licences SUP-1, SUP-100 etc. "Pay-per-use" by connected points [VERIFIED 6, 27].
- No Phoenix-standard HVAC application or point naming found [VERIFIED 4]. Emalytics claims to normalise data from all trades (each point defined once); no published tag dictionary [VERIFIED 6].
- Phoenix describes a "room automation library" with function blocks for lighting (impulse, stairway, dimming, daylight, constant light), shading, and a single-block room heating/cooling controller, but publishes no block or point names [VERIFIED 31]. "BACtwin" / "Emalytics Room" as product names were not found [UNVERIFIED that they exist].

### PLCnext Control
- Tool: **PLCnext Engineer**. Without it, Phoenix staff (26 Jul 2024) named two routes for a project: a Software Package through Device and Update Management, or moving the SD card [VERIFIED 21, staff post]. FTP was suggested by a community member and the original poster confirmed and scripted it (Aug 2024); it is not a vendor-stated route [LIKELY 21]. No CLI for `.pcwex` was mentioned.

### Standard application point names
- **ILC 2050 BI / 2250 BI / Emalytics templates**: no published standard application or point list [VERIFIED 31, 4]; names are whatever the integrator built in the station [UNVERIFIED].
- **EMpro** (BTL-listed at FW 2.0.0; the BACnet topics appear in help rev 004, 2026-06-29). Instances start at **1**, not 0. Default device instance 4194303 [VERIFIED 28, 29]. Object map as published (AI:1-50 names are not listed online; they are in the register table / PICS):

| Object id | Meaning |
|---|---|
| AI:1-50 | Instantaneous measured values (names not published online) |
| AI:51 / 54 / 57 | Maximum value (active / reactive / apparent power) |
| AI:52 / 55 / 58 | AVG value (same order) |
| AI:53 / 56 / 59 | Trend value (prediction) |
| AI:60 | Maximum value active power delivery |
| AI:61-110 | Meter readings (energy counters) |
| AV:1-8 | Upper and lower limits for alarms 1-4 |
| BI:1 / BI:2-5 | Digital input / limit value alarms 1-4 |
| BO:1 | Digital output |
| BV:1-13 | 1 pulse counter enable, 2 voltage transducer present, 3-5 inversion I1/I2/I3, 6 sync averaging with DI, 7 ack limit alarms via DI, 8 acknowledge alarms, 9-12 auto-ack alarms 1-4, 13 enable SNTP |
| MSV:1-13 | 1 grid type, 2 secondary current input, 4/5 prediction / averaging filter type, 6 tariff switching mode, 7 tariff number, 8 DO function, 9-12 monitored value for alarms 1-4, 13 DST control |
| PIV:1-18 | 1 DI pulse weight, 2 impulse counter (RO), 3/4 primary/secondary VT rated voltage, 5 primary current input, 6/7 prediction/averaging interval, 8-9 operating hours (RO), 10-13 / 14-17 alarm 1-4 delay / hysteresis, 18 SNTP update rate |
| CSV:1-7 | 1 SNTP server, 2 reset to factory settings, 3 **disable write over BACnet**, 4-7 reset objects for counters and AVG/Max values |
| TL:1-8 | Data logs 1-8 |
| NP:1 / NP:2 | IP / MS/TP datalink |

Source for the table: [VERIFIED 28]. AI names for 1-50 and 61-110 and their units: not documented online.

## Tools and files

| Tool | Use | Files |
|---|---|---|
| Niagara 4 Workbench / Emalytics + Phoenix OEM modules | ILC 2050/2250 BI, Catan | Standard Niagara (`.bog`, `.dist`, `.jar`) [tool VERIFIED 7, 16; formats UNVERIFIED for Phoenix-specific] |
| `SysMikScaIo` driver kit (`SysmikScaIoNetwork`) | Inline I/O on ILC 2050 BI | Discover terminals in Device Manager [VERIFIED 4] |
| PLCnext Engineer | PLCnext Control | Project `.pcwex` [LIKELY 21]; archive `*.pcweax` and `*.plcnax2` (both in Phoenix help; which version switched is UNVERIFIED); libraries `*.plcnlx2` (current) / `*.pcwlx` (legacy); OPC UA client config `*.opcua` [VERIFIED 17, 18, 19] |
| PLCnext Engineer export/import | PLCnext Control | Export IEC 61131-10 XML, AutomationML, "PLCnext Engineer Software Package" (zip); import PLCopen XML 1.01. No variables CSV import/export documented [VERIFIED 20] |
| PC Worx | Legacy ILC 1xx/3xx PLCs | Not researched; no BACnet relevance found [UNVERIFIED] |

### Compatibility and upgrade rules
| Product | Version | Rule |
|---|---|---|
| ILC 2050 BI / BI-L | 4.10.4.34 | Only BTL-tested build (BTL-31019, Mar 2023) [VERIFIED 32] |
| ILC 2050 BI | Niagara 4 | Product page and manual's Niagara chapter say only "Niagara 4"; no firmware-vs-Niagara build table published [VERIFIED absence 33, 4] |
| ILC 2250 BI (1541303) | Niagara 4 | Datasheet names "Emalytics" as the tool but states no firmware or Niagara build; EU Cyber Resilience Act compliance noted for 11 Dec 2027 [VERIFIED 34] |
| EMpro | FW 1.7.1 or earlier vs 2.0.x | Help version history tags data logging, alarming, Modbus mapping and the web server "(from 2.0.0)". The BACnet topics appear in revision 004 (2026-06-29) without that tag; revision 005 (2026-11-10) adds a firmware filter "FW version 2.0.1, FW version 1.7.1 (or earlier)". The BTL listing is FW 2.0.0, the only firmware with a conformance claim [VERIFIED 35, 30]. Whether FW 1.7.1 or earlier speaks BACnet is not documented, so the rule "BACnet needs FW >= 2.0.0" stays [UNVERIFIED]. A "Compatibility Matrix" help topic exists but could not be read |
| Phoenix OEM Niagara modules | - | Versions not published outside the product download area; not found |

## Priorities and overrides

- ILC 2050/2250 BI: not published. As Niagara 4 stations, priority behaviour follows the Niagara BACnet driver [UNVERIFIED].
- Not documented: which BACnet priorities Phoenix/Emalytics Niagara applications write at.
- PLCnext: no BACnet, so no priority array. REST writes simply set the variable value [VERIFIED 23].
- For niagara-mcp (writes at priority 8 by default): treat an ILC BI like any JACE. Before overriding, read the Priority_Array to see what already holds the point; release at 8 when done [UNVERIFIED].
- EMpro: CSV:3 "Disable write over BACnet" blocks BACnet writes when set [VERIFIED 28]. Whether EMpro AV/BV/MSV/PIV objects have a priority array is not documented.
- USB service page can force Inline DOs ON/OFF/AUTO directly, outside BACnet [VERIFIED 14; force detail VERIFIED 15, integrator KB, single source]. Check it is back to AUTO when you leave.

## Diagnostics

### ILC 2050 BI USB service page
- Connect mini-USB (USB OTG), browse `http://172.16.0.10:8080`, log in with platform credentials [VERIFIED 14, 37]. The USB link is a virtual network that works "independent of IP settings" [VERIFIED 37].
- Security note: the manual's Table 3-2 also lists **Telnet on port 23** over that USB link, next to HTTP 8080 [VERIFIED 37]. Anyone with physical access to the mini-USB port gets a network path to the controller.
- Shows host ID, software versions, Niagara runtime status, port IPs, time source, switch port allocation and RSTP status, and **live Inline I/O** (DI, RTD, AI/AO values, manual DO force ON/OFF/AUTO) [VERIFIED 14 for the page; contents VERIFIED 15, integrator KB, single source].
- Useful for IP, host ID and I/O test without Workbench [VERIFIED 14].
- Manual also covers a system shell, SFTP server, startup website, Niagara daemon and an "I/O server" [VERIFIED 9].

### Station health
- Standard Niagara platform/station health (CPU, heap) [UNVERIFIED]. No Phoenix-specific BACnet health objects documented.

### EMpro
- Read the Device object and the NP:1/NP:2 Network Port objects for comms state; operating hours in PIV:8-9, alarms in BI:2-5 [VERIFIED 28]. No other health objects documented.

### Hardware limits
- Operating -25 to 55 C with derating [VERIFIED 7].
- Inline local bus current budget: 8 A (UM + US), 2 A logic. This limits module count before the 63-module cap [VERIFIED 7].

## Web and other APIs

### ILC 2050 BI
- Datasheet protocols: BACnet/IP, BACnet MS/TP (COM1/COM2), Modbus TCP/RTU, KNX IP, DALI/DALI-2, LON IP, EnOcean, SMI, MP-Bus, M-Bus, SNMP, MQTT, OPC UA, Simple OpenADR, LDAP, SMS, CSV, oBIX; web server. These run as Niagara drivers, licensed per driver/point [VERIFIED 7].
- Manual's Niagara chapter lists BACnet IP, MS/TP, LonWorks IP852, TP/FT-10 (BI-L), Modbus TCP/RTU, M-Bus, KNX/IP, SNMP, oBIX [VERIFIED 4].
- Non-BACnet path for niagara-mcp is the same as any JACE (oBIX / Niagara web). No Phoenix-specific REST API found [UNVERIFIED].

### PLCnext Control REST data interface [auth flow and fields VERIFIED 22, 23, 38; see tags below]
- Neither "HTTPS only" nor "user authentication on by default" is stated on the Introduction, Authentication or Variables pages: the Authentication page says authentication can be turned off, and a forum thread shows a PLC with it off [22, 24, 42]. Both are therefore [UNVERIFIED]; they were wrongly tagged VERIFIED here before. The response field `userAuthenticationRequired` says which case a given controller is in.
- **Firmware caveat**: the Info Center says the authentication flow below is "available from firmware 2026.0 LTS" and says nothing about older firmware. Forum traces from 2020 and 2021 show the same v1.2 calls, so it is probably not new, but older controllers are [UNVERIFIED 22, 39, 40]. On a second read of the Authentication page only `expires_in` (and the WBM "Maximum session time") carries the 2026.0 LTS tag; the auth-token / access-token flow itself is not tagged, and the request and response fields match what the bolt-on sends [VERIFIED 22].
- Auth step 1: `POST https://<plc>/_pxc_api/v1.2/auth/auth-token` body `{"scope":"variables"}` -> `{"code":..., "expires_in":600}` (code tied to caller IP).
- Auth step 2: `POST /_pxc_api/v1.2/auth/access-token` body `{"code":..., "grant_type":"authorization_code", "username":..., "password":...}` -> Bearer token. Send `Authorization: Bearer <token>`. Errors in `WWW-Authenticate` (`invalid_token`, `invalid_grant`).
- Session timeout = WBM "Maximum session time" (from FW 2026.0 LTS).
- Read: `GET https://<plc>/_pxc_api/api/variables?pathPrefix=Arp.Plc.Eclr/&paths=A,B` (POST variant with `text/plain` body for long lists). Response has `apiVersion`, `projectCRC`, `userAuthenticationRequired`, `variables[{path,value}]`. (the Variables page's form; the bolt-on uses the versioned `/_pxc_api/v1.2/variables` instead, see below.)
- Write: `PUT https://<plc>/_pxc_api/api/variables` JSON `{pathPrefix, variables:[{path, value, valueType: "Constant"|"Variable"}]}`.
- Requirements: variables need the **HMI** flag; the project needs at least one (empty) HMI page. Pin a version (e.g. v1.2), not `latest`. Also groups, sessions, reports endpoints. No rate limits documented.
- Doc inconsistency: POST read path shown as `/_pxc_api/variables` (no `/api`). Verify on hardware.
- The docs show an optional `sessionID` query parameter ("so it isn't timed out", `""` if none) and a `/sessions` endpoint [VERIFIED 23, 38].
- A 401 with `invalid_token`: check the token is in the Authorization header, not the body, and that the call comes from the IP that asked for the code (two forum threads plus the Info Center) [VERIFIED 39, 40, 22]. One 2021 poster who skipped the session step and used the unversioned path got this 401; staff did not confirm that as the cause [UNVERIFIED 39].
- The bolt-on's `read_variables` action follows the documented flow plus the staff trace, and has not been run against a controller [LIKELY 41, 40, 38]. One API version (default `v1.2`; set `api_version: v1.1` under `vendors.phoenix.api` in config.yaml if your firmware wants it) is used for everything: login POSTs to `/_pxc_api/<ver>/auth/...`, then `GET /_pxc_api/<ver>/variables?pathPrefix=..&paths=..` with the Bearer token. Its default prefix `Arp.Plc.Eclr/` is the docs' example, not a documented default: pass `prefix` if the project differs. It never writes.
- **Handled (defensively; untested on hardware) [LIKELY 41, 40, 38]:** the only working traces are Phoenix staff's and use a versioned path for everything, plus `POST /_pxc_api/v1.2/sessions` (form body `stationID=<name>&timeout=<ms>`) before the read; the one poster who used the unversioned paths with no session got 401 `invalid_token` [41, 40]. Staff did not say why, so session-versus-path as the cause is still an inference. The bolt-on therefore tries the versioned read with the Bearer token first; on a 401/403 (or a 400 mentioning a session) it opens a read session (`POST .../sessions`, `station_id` option, default `niagara-mcp`; `session_timeout_ms`, default 300000) and retries once with `sessionID=<id>` on the query string (the Variables page's spelling; the staff trace shows `SessionID`, so the parameter case is unconfirmed). The session POST is the only extra POST the client allows beyond logins; it opens a read handle and changes nothing on the controller. Token and session are cached per station for `expires_in` (or until a 401, which triggers one re-login) instead of logging in on every read. Errors now show the controller's `WWW-Authenticate` / JSON `error`, `reason` or `message`, and a data-call 401 is no longer called a refused login. Array elements (`Arr[2; 4; 6-8]`) are accepted in paths; more than 200 paths in one call is an error (the cap is the bolt-on's own, not documented), not a silent cut.
- Version numbers disagree: the Request page says minor 0..1 with v1.1 current; the Authentication example and the staff traces use v1.2; a forum thread shows `v1.1/variables` answering with `apiVersion` 1.2.0.0 [38, 22, 41, 42]. Which minor a firmware accepts is not documented.
- Array paths in the docs use `PartArray[2; 4; 6-8]` (semicolons and spaces); the bolt-on's variable-path check allows `[\w./\[\]-]` only and rejects them, and it caps a read at 200 paths, a limit of its own [23]. Documented status codes: 200, 400, 408, 500 [23].

### PLCnext OPC UA server [VERIFIED 25, 26]
- Variables are **not visible by default**: set "Visibility of variables" (all / marked / none) in PLANT > OPC UA.
- Clients log in with WBM users holding roles `DataViewer`, `DataChanger`, `FileReader`, `FileWriter`.
- Deprecated policies (Basic128Rsa15, Basic256, Basic256Sha256) off by default. **An empty trust store trusts all clients.**
- Default port not stated (4840 appears only in an example URL).

### PLCnext and BACnet
- No native BACnet, and staff say none is planned (2020, 2021, Apr 2025) [VERIFIED 13]. Workarounds in the same thread are suggestions only: cross-compiling bacnet-stack (staff, 2020), Node-RED and BAC0 (community); unsupported, no BTL. No BACnet app was found on the PLCnext Store (search only) [UNVERIFIED]. A Phoenix customer who needs BACnet is pointed to Emalytics / ILC BI.

## Commissioning checklist

**ILC 2050 BI (from the research; ILC 2250 BI defaults are not documented)**
1. Before touching the site LAN, connect directly: the factory IP is 192.168.1.1 [VERIFIED 36, 16]. That it often matches a router's address is this guide's own warning, not from a source.
2. Optional quick check without Workbench: mini-USB, `http://172.16.0.10:8080`, confirm host ID, software versions and Inline I/O [VERIFIED 14, 37].
3. Install the Phoenix OEM drivers/add-ons from the product page into Workbench [VERIFIED 16, integrator KB, single source].
4. Open Platform with Platform TLS, `sysmik` / `intesa` [VERIFIED 36]; set the new platform passphrase and account when forced [VERIFIED 16, integrator KB].
5. Commissioning Wizard: licence, runtime profiles, station, LAN1/LAN2 IPs (move off 192.168.1.1), users, modules, reboot [VERIFIED 16, integrator KB, single source].
6. Confirm licence size (NC4-xxx points) and SMA [VERIFIED 6, 27].
7. Check Inline module count against the bus current budget (8 A UM+US, 2 A logic) and the 63-module cap [VERIFIED 7].
8. Add `SysmikScaIoNetwork`, Discover terminals, add points [VERIFIED 4].
9. Put MS/TP trunks on COM1/COM2 only [VERIFIED 7].
10. On the USB page, set any forced DOs back to AUTO [VERIFIED 14].

**EMpro (BACnet, FW 2.0.x)**
1. Check firmware is 2.0.x before planning BACnet. This is a precaution: 2.0.0 is the only BTL-tested firmware, and whether earlier firmware speaks BACnet is not documented [VERIFIED 30; requirement UNVERIFIED].
2. Change the device instance off **4194303** on every meter before adding the next one, so the supervisor never sees duplicates [VERIFIED 29].
3. Set a COV increment on each AI the supervisor subscribes to; keep to 4 or fewer subscribers per AI [VERIFIED 28].
4. Confirm CSV:3 "Disable write over BACnet" matches the job (off if the supervisor must write limits or acknowledge alarms) [VERIFIED 28].
5. Get the AI:1-50 / 61-110 name and unit list from the register table or PICS in the product downloads; it is not online [VERIFIED 28].

**PLCnext REST access (if used)**
1. Flag the needed variables HMI and add at least one HMI page [VERIFIED 23, 24].
2. Create a WBM user; pin API version v1.2 [VERIFIED 22, 24]. On firmware before 2026.0 LTS, test the login first: the documented flow is only stated from that release [UNVERIFIED 22].
3. For OPC UA, set variable visibility and load the trust store (empty trusts everyone) [VERIFIED 25, 26].

## Known problems

- Can't reach a new ILC 2050 BI / it clashes on the LAN -> factory IP 192.168.1.1 [VERIFIED 36, 16] matches a router (this guide's inference) -> change it in the wizard before connecting to site LAN.
- Station can't take the full 63 Inline modules -> local bus current budget (8 A UM+US, 2 A logic) runs out first; check the budget before adding modules [VERIFIED 7].
- MS/TP not available on a port -> only COM1/COM2 support MS/TP [VERIFIED 7].
- Can't find BACnet on PLCnext -> not supported, not on roadmap [VERIFIED 13]; BAC0/Node-RED workarounds are unsupported community suggestions.
- PLCnext REST returns 401 `invalid_token` -> token not in the Authorization header, call from a different IP than the one that got the code, or an expired code (600 s in the docs' example) [VERIFIED 22, 39, 40]; on older firmware possibly a missing session or versioned path [UNVERIFIED 39]; the bolt-on now retries with a session by itself; if it still fails, the message shows the controller's reason, and `api_version` (v1.1 vs v1.2) is the next thing to try [41].
- PLCnext REST returns nothing for a variable -> it lacks the HMI flag, or the project has no HMI page [VERIFIED 23, 24].
- PLCnext REST POST read 404s -> docs show `/_pxc_api/variables` vs `/_pxc_api/api/variables`; verify on hardware [VERIFIED 23].
- OPC UA client sees no variables -> visibility defaults to hidden [VERIFIED 25, 26].
- Can't deploy a `.pcwex` from Linux/CLI -> staff name a Software Package (Device and Update Management) or moving the SD card [VERIFIED 21]; FTP is community-confirmed only [LIKELY 21].
- New EMpro meters all answer at device instance 4194303 -> factory default, "not valid for ongoing operation" -> renumber each meter during commissioning [VERIFIED 29].
- EMpro COV subscription refused -> max 4 subscriptions per AI object -> poll, or reduce subscribers [VERIFIED 28].
- EMpro object at instance 0 not found -> EMpro numbers objects from 1 [VERIFIED 28].
- Writes to an EMpro rejected -> CSV:3 "Disable write over BACnet" is set [VERIFIED 28].
- EMpro has no BACnet at all -> possibly firmware before 2.0.0: the help does not say which firmware added BACnet, and 2.0.0 is the only BTL-tested one -> check the firmware and the help's Compatibility Matrix before updating [UNVERIFIED cause; 30, 35].
- Driver gets APDU/segmentation errors on an ILC BI or EMpro -> values not published -> read them from the Device object and fall back to single ReadProperty [UNVERIFIED].
- Field experience: no practitioner discussion was found for Emalytics or PLCnext. Expect the generic Niagara station-health issues (point timeouts / {stale}, tool and version mismatches, schedule export faults) plus Inline I/O module status [UNVERIFIED; searched again 2026-12-06: PLCnext forum, Forest Rock KB, general search].
- Not covered by the bolt-on: ILC 2250 BI / BI-L (no BTL listing; defaults now documented above); the 2050 BI's lifecycle status (no notice found; treat as legacy but still shipping); Phoenix "Device and Update Management"; PLCnext 2025.x changes (WBM2 with OAuth2 single sign-on, one remoting session per TCP connection) were not checked for REST impact [UNVERIFIED].

## Sources

1. BACnet International, assigned vendor IDs - https://bacnet.org/assigned-vendor-ids/
2. BTL product search - https://www.bacnetinternational.net/btl/search.php
3. Phoenix Contact UK press release, acquisition of Sysmik GmbH - https://www.mynewsdesk.com/uk/phoenix-contact-uk/news/phoenix-contact-expands-building-automation-expertise-acquisition-of-sysmik-gmbh-by-the-group-132733
4. ILC 2050 BI user manual p.49 (Niagara integration) - https://www.manualslib.de/manual/744712/Phoenix-Contact-Ilc-2050-Bi.html?page=49
5. Phoenix Contact Canada, Building automation overview - https://www.phoenixcontact.com/en-ca/products/building-automation
6. Phoenix Contact Canada, Building management system (Emalytics) - https://www.phoenixcontact.com/en-ca/products/building-automation/building-management-system
7. Phoenix Contact ILC 2050 BI datasheet (2403160) - https://www.phoenixcontact.com/us/products/2403160/pdf
8. Phoenix Contact ILC 2050 BI-L product page (2404671) - https://www.phoenixcontact.com/en-in/products/controller-ilc-2050-bi-l-2404671
9. ILC 2050 BI user manual 107144_en_01, table of contents - https://manualedistruzioni.it/phoenix-contact/controllers/ilc-2050-bi/instruction-manual/1iav2
10. Phoenix Contact ILC 2250 BI product page (1541303) - https://www.phoenixcontact.com/en-us/products/controller-ilc-2250-bi-1541303
11. Phoenix Contact ILC 2250 BI-L product page (1535543) - https://www.phoenixcontact.com/en-in/products/controller-ilc-2250-bi-l-1535543
12. Phoenix Contact CATAN C1 EN product page (1371432) - https://www.phoenixcontact.com/en-ca/products/controller-catan-c1-en-1371432
13. PLCnext Community forum, BACnet Protocol in PLCnext - https://forum.plcnext-community.net/t/bacnet-protocol-in-plcnext/11736
14. ILC 2050 BI user manual p.34 (commissioning web page) - https://www.manualslib.de/manual/744712/Phoenix-Contact-Ilc-2050-Bi.html?page=34
15. Forest Rock KB, ILC 2050 BI diagnostics without Workbench - https://docs.forestrock.co.uk/accessing-diagnostic-info-on-the-ilc-2050-bi-without-using-workbench
16. Forest Rock KB, Commissioning the Phoenix Contact ILC 2050 BI - https://docs.forestrock.co.uk/commissioning-the-phoenix-contact-ilc-2050-bi
17. PLCnext Engineer help, File menu - https://engineer.plcnext.help/latest/File_Menu.htm
18. PLCnext Engineer help, Project handling - https://engineer.plcnext.help/latest/UI_ProjectHandling.htm
19. PLCnext Engineer help, Adding libraries - https://engineer.plcnext.help/latest/LibraryManagement_AddLibrary.htm
20. PLCnext Engineer help, Importing/Exporting project data - https://engineer.plcnext.help/latest/ImportExport_Data.htm
21. PLCnext Community forum, Uploading PCWEX files from Linux computer - https://forum.plcnext-community.net/t/uploading-pcwex-files-from-linux-computer/9051
22. PLCnext Info Center, REST data interface - Authentication - https://plcnext.help/te/Communication_interfaces/REST_data_interface/REST_data_interface_Authentication.htm
23. PLCnext Info Center, REST data interface - Variables - https://plcnext.help/te/Communication_interfaces/REST_data_interface/REST_data_interface_Variables.htm
24. PLCnext Info Center, REST data interface - Introduction - https://plcnext.help/te/Communication_interfaces/REST_data_interface/REST_data_interface_Introduction.htm
25. PLCnext Info Center, Quickstart OPC UA server configuration - https://plcnext.help/te/Communication_interfaces/OPC_UA/OPCUA_server_configuration.htm
26. PLCnext Engineer help, OPC UA Server Settings - https://engineer.plcnext.help/latest/UI_PLANT_OPCUA_ServerSettings.htm
27. Phoenix Contact, Emalytics Supervisor licence listings - https://www.phoenixcontact.com/en-in/products/building-automation/building-management-system?p=3
28. EMpro help (rail mounted), BACnet Functions - https://www.phoenixcontact.com/empro-help/rm/tasks/Network settings/BACnet/Functions.htm
29. EMpro help (rail mounted), BACnet General information - https://www.phoenixcontact.com/empro-help/rm/tasks/Network settings/BACnet/General_information.htm
30. BTL Listing 31504, Phoenix Contact EMpro - https://www.bacnetinternational.net/btl/listings/phoenix contact gmbh und co. kg/BTL_Listing_31504_PhoenixContact_EMpro.pdf
31. Phoenix Contact, Room automation - https://www.phoenixcontact.com/en-de/room-automation
32. BTL Listing 31019, Phoenix Contact ILC 2050 BI - https://www.bacnetinternational.net/btl/listings/phoenix contact gmbh und co. kg/BTL_Listing_31019_PhoenixContact_ILC2050BI.pdf
33. Phoenix Contact ILC 2050 BI product page (2403160) - https://www.phoenixcontact.com/en-in/products/controller-ilc-2050-bi-2403160
34. Phoenix Contact ILC 2250 BI datasheet PDF (1541303) - https://www.phoenixcontact.com/us/products/1541303/pdf
35. EMpro help, Version history - https://www.phoenixcontact.com/empro-help/Version_history.htm
36. ILC 2050 BI user manual (German edition) p.41, sections 3.3 / 3.3.1 (factory IP, platform login) - https://www.manualslib.de/manual/744712/Phoenix-Contact-Ilc-2050-Bi.html?page=41
37. ILC 2050 BI user manual p.31, USB OTG link and Table 3-2 - https://www.manualslib.de/manual/744712/Phoenix-Contact-Ilc-2050-Bi.html?page=31
38. PLCnext Info Center, REST data interface - Request - https://plcnext.help/te/Communication_interfaces/REST_data_interface/REST_data_interface_Request.htm
39. PLCnext Community forum, Problem with REST data interface authentication - https://forum.plcnext-community.net/t/problem-with-rest-data-interface-authentication/11269
40. PLCnext Community forum, REST authorization bearer token denied - https://forum.plcnext-community.net/t/rest-authorization-bearer-token-denied/10440
41. PLCnext Community forum, working staff trace with versioned auth, /sessions and variables (discussion comment 9593; also thread 10440, source 40): https://forum.plcnext-community.net/discussion/comment/9593
42. PLCnext Community forum, thread 11454 (v1.1 variables answering apiVersion 1.2.0.0; authentication disabled on the PLC; one 400 missingPaths): thread URL not recorded
43. Phoenix Contact, ILC 2050 BI(-L) BACnet PICS 109215_en_00 (2019-08-19): https://bacnetinternational.net/catalog/manu/phoenix%20contact%20gmbh%20und%20co.%20kg/PICS.109215_en_00.pdf
44. Phoenix Contact, UM EN ILC 2250 BI, revision 02 (2026-06-09), 111927_en_02: https://www.phoenixcontact.com/en-us/products/controller-ilc-2250-bi-1541303 (Downloads > Manual)
45. Phoenix Contact, N4-Emalytics-HW-Support-4.15.5.22.P6.exe (Niagara add-on package, Downloads > Software on the ILC 2250 BI product page; licence terms accepted by Neil). Module and dist metadata and class references read; not redistributed.

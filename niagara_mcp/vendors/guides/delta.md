Delta Controls field guide: V4 platform (O3-DIN-CPU/SRC, Red5 PLUS/EDGE/FIELD/MODULE, enteliBUS-2 eBCON-2/eBMGR-2), O3 room sensors (O3 EDGE/SENSE) and O3 Sensor Hubs (O3-HUB, O3-HUB2), legacy V3 gear (DSC/DAC/DVC/DFC/DLC, enteliBUS eBCON/eBMGR, eZ/eZV/eZFC enteliZONE and their programmable eZP/eZVP/eZFCP versions, eZNT/eZNTW, BACstat DNT, DNS sensors, DSM-RTR) and the enteliWEB front end.
All of these are field controllers, sensors or Delta's own front end; none is Niagara-based. Delta's Niagara pieces are the "Delta JACE 9000" on its 2024 architecture sheet [VERIFIED 25, 43] and **N4 DeltaBench**, a Niagara 4 add-on for Delta controllers (see Tools and files) [VERIFIED 42].
Naming: Delta Controls (17850 56th Ave, Surrey BC; vendor ID 8) [VERIFIED 1, 4] is a wholly owned subsidiary of Delta Electronics (Taiwan), bought in 2016 through Delta Electronics (Netherlands) B.V. [LIKELY 40, law-firm deal page]. Vendor ID 435 is the parent group's own ID: a device reporting 435 is still not a Delta Controls controller [VERIFIED 1]. "DNA" means **Derived Network Addressing**, not "Delta Network Addressing" [VERIFIED 11, 12]. GCL+ is the programming language. ORCAview is the legacy V3 workstation; enteliWEB is current [VERIFIED 17, 19].

## Identify it on the network

| Vendor ID | Name on the ASHRAE list | Use |
|---|---|---|
| 8 | Delta Controls | what real Delta controllers report [VERIFIED 1] |
| 402 | Delta Controls Integration Products | on the list (East Sooke BC, a separate small entity). No PICS or BTL listing read prints a vendor ID, so which products report 402 is not documented [UNVERIFIED 1] |
| 435 | Delta Electronics, Inc. | the parent group's ID, not Delta Controls controllers: do not apply these rules [VERIFIED 1; ownership LIKELY 40] |
| 439 | ESC Automation Inc. | registry address is Delta's own (17850 56th Ave, Surrey) [VERIFIED 1]; a BC BAS integrator bought by GDI in Dec 2019 [LIKELY 41]. Not a Delta controller line |

The bolt-on claims only 8. Treat 402 as "confirm by model" and 439 as not Delta unless the model says so.

| Family | Document | Profile / rev | Data links | Segmentation | COV |
|---|---|---|---|---|---|
| O3 / O3-DIN-CPU 4.4.1 | PICS [2] | B-BC, rev 14 | B/IP + foreign device, Ethernet, MS/TP 9600-76800; routes 2 Eth + 1 B/IP + 3 MS/TP | Tx/Rx, **window 1** | DS-COV-A/B, DS-COVP-A/B [VERIFIED 2] |
| enteliBUS eBCON / eBMGR / eBMGR-TCH 4.1 | PICS 8 Jun 2018 [3] | B-BC + B-GW, rev 14 | B/IP + FD, Ethernet, MS/TP 9600-**115200**; eBMGR 1 Eth + 2 B/IP + 2 MS/TP, eBCON 1 + 1 + 1 | Tx/Rx, window 1 | DS-COV-A/B, DS-COVP-A/B [VERIFIED 3] |
| V4 platform 4.14 (eBMGR-2, eBCON-2, O3-DIN, Red5 ROOM/1180/1146/634/606, DCRed5) | BTL-31099, 18 Sep 2022 [4] | B-BC + B-GW, rev 18 | B/IP + BBMD + FD, Ethernet 10BASE-T, MS/TP 9600-76800, **BACnet/SC** | not listed | adds DS-COVU-B [VERIFIED 4] |
| eZ configurable / programmable: eZV-440, eZVP-440, eZ-440R4-230, eZP-440R4-230, eZFC-424R4-24, eZFCP-424R4-24 | BTL-30076 [31]; PICS 3.40-eZ2.1 [30] | **B-ASC**, rev 12 | MS/TP 9600-76800 | Tx/Rx, window 1 | COV-B, COVU-B, **no COV-A**; Program and Event Enrollment only on the P models [VERIFIED 30, 31] |
| eZNTW-En (n = 868 or 902), eZNT-Tn (n = 100, 304, 331); optional C / HM / CHM suffix | BTL-30357 [32] | B-ASC (eZNTW also B-GW), rev 12, eZONE V3.40-eZ3.1 | - | - | - [VERIFIED 32] |
| DAC-1146/1180/633/633PoE/606/322/304/1600, DAC-T305, DVC-V322/V322PoE/V304, DFC-304R3-240/322R3-240, DNT-T305, DLC-G1212 | BTL-30080 [33] | B-AAC, rev 6, fw 3.40 | - | - | COV-A/B [VERIFIED 33] |
| eBMGR, eBCON, DSC-1616E/1212E/1180E/1146E/633E/606E, DSC-T305, DSC-R1616E/R2424E, DLC-P*, ASM-24E, DSM-T0B, DSM-RTR | BTL-23809 [34] | B-BC, rev 6, fw 3.40 | - | - | - [VERIFIED 34] |
| enteliWEB 4.1 (eWEB) | PICS, marked DRAFT [35] | B-AWS, rev 14 | - | window 4/4 | - [VERIFIED 35] |
| Red5-PLUS-1180 | catalog Jan 2023 [23] | router, BBMD, BACnet/SC | 2x Ethernet; NET1/NET2 RS-485 MS/TP to 76800 or LINKnet; NET3 CAN only; Modbus RTU (5 devices, 1 port); BLE 5.0; NFC | - | - [VERIFIED 23] |

- V3 legacy: DSC/DAC (DSC-1616, DAC-1146/1180), enteliBUS eBCON/eBMGR, eZ/eZV/eZFC, BACstat DNT, DNS sensors [VERIFIED 17, 18].
- Red5 is marketed as the next-generation DSC, with GCL+ plus "Node Red Support and Loadable Python Modules" [VERIFIED 24]. Not documented: any detail of the Node-RED or Python support.
- 2024 line-up: Red5 EDGE / EDGE-VAV / FIELD / PLUS / PLUS-ROOM / MODULE (8xP, SMI, 4F4xP, 1DOOR, DALI), O3 EDGE / SENSE / Sensor Hub, enteliBUS Manager/Controller, enteliZONE, Delta JACE 9000; software enteliCLOUD, enteliPREM, enteliVIEW, enteliWEB, enteliVAULT, Proviso [VERIFIED 25].
- O3 Sensor Hub 2 is a BACnet/IP or BACnet/Ethernet device with MQTT, BLE and an (unpublished) REST API [VERIFIED 7, 8, 9]. Sensor Hub 1 (O3-HUB) is different: a CAN device on the O3BUS of a controller's NET3 port whose objects appear in that controller; it "cannot be software addressed" [VERIFIED 5]. Hub model strings in the guides: O3-HUB, O3-HUB-2xP, O3-HUB-En868(-2xP), O3-HUB-En902(-2xP); O3 sensors: O3-EDGE-02, O3-EDGE-O2-E8, O3-EDGE-O2-E9 [VERIFIED 5, 36].
- Character set UTF-8; time sync ignores dates before 2000 or after 2099 [VERIFIED 2, 3].
- Every object except Device can be created/deleted; "proprietary properties are supported" [VERIFIED 2, 3].
- **Proprietary objects** (PG, CO, EV, BDE ...): type numbers are not published. Find them in Object_List as types >= 128; do not assume numbers [VERIFIED that they are unpublished, 2, 3].
- **Max_APDU_Length_Accepted is not stated** in either PICS: read property 62 from the device [VERIFIED 2, 3]. Static device binding answer was illegible.
- Same AV number, different meaning per product (O3 AV6 = light ring brightness, DNS-14 AV6 = setpoint, eZV AV6 = discharge air temp): tag by model, never by instance alone [VERIFIED 6, 11, 13].
- **Priority_Array by object type**: O3 4.4.1 PICS lists it on AV, BV, MSV, BitString/CharString values and Lighting Output; the eZ 3.40-eZ2.1 PICS lists it on no object (only Relinquish_Default on AO/BO). The extracts drop the Writable/Optional columns, so this proves nothing for AO/BO (where the property is required); for eZ AV/BV/MV the absence is meaningful [VERIFIED as listed 2, 30].
- **Reserved object instances on the O3 (fw 2.3+)**: AV/BV/MV/CSV 1-999; FIL 1-999, 1000-1099 and 1200-1999; AIC/MIC 1-49. Do not create objects there [VERIFIED 38].
- **Seen on the wire (2011 BACnet plugfest capture [44]):** two Delta devices answered with vendor ID 8 and a Model_Name: `DNT-CHM221` (Application_Software_Version `4.0`, Firmware_Revision `9927`, Max APDU 480, no segmentation, protocol rev 6) and `eZ-V304AF` (Application_Software_Version `V3.40`, Firmware_Revision `1403`, Max APDU 480, segmented-both, protocol rev 6) [VERIFIED 44]. So Delta controllers of that era do report Model_Name; Firmware_Revision held a build number and the release was in Application_Software_Version; the eZ padded both strings with a NUL byte (niagara-mcp strips it). Another plugfest capture [44] shows the V3 line the same way: `DSC-1616E` and `DAC-T305` (Firmware_Revision `15604`, Application_Software_Version `V3.40`, Max APDU 480, segmented both ways, protocol rev 4), BACstats `DNT-T103` (`3319` / `4.0` plus a NUL) and `DNT-T221` (`0028` / `3.0a`, Max APDU 128), and the workstation `OWS340` [VERIFIED 44]. These are 2011 firmware and an older eZ model name (not the current eZV-440 form), so the current O3/eZ/Red5 string formats are still unconfirmed.
- Vendor_Name was read on one device only: a `DSC-1616E` answered Vendor_Name `Delta Controls` in plugfest-delta-2b.cap [VERIFIED 45]; the other Delta devices in these captures had no vendor name read. The bolt-on's `\bdelta\s*controls\b` pattern matches that string.
- **Current DSC models report an underscore** (internet-scan banners, Model_Name as aggregated by Shodan's product facet [VERIFIED 46, internet-scan banners]): `DSC_1616E`, `DSC_1212E`, `DSC_1180E`, `DSC_1146E`, `DSC_1280E`, `DSC_633E`, `DSC_606E` and `DSC_R2424E`, against the hyphenated `DSC-1616E` in the 2011 capture above. The enteliBUS family reports `eBMGR`, `eBMGR-2`, `eBCON` and `eBMGR-TCH` (hyphen kept) [VERIFIED 46, internet-scan banners]. niagara-mcp's Delta model patterns accept `-` or `_` in either position. Firmware and software strings of current products were not in the banner facet.
- **Live reads from current controllers (Home Assistant BACnet integration, telemetry from users' installs, `TESTED_DEVICES.md` / `.github/tested_devices.json`, read Dec 2026)** [VERIFIED 45]: each line is Model_Name and Firmware_Revision as read off a device (the integration reads `firmwareRevision`; Application_Software_Version is not reported).

  | Model_Name | Firmware_Revision | Line |
  |---|---|---|
  | `Red5-EDGE-634` | `8.0.0.Red5.1.387` | V4 |
  | `O3-DIN-SRC` | `8.0.0.O3-DIN.1.387` | V4 |
  | `eBMGR-2` | `8.0.0.EBUS.1.387` | V4 |
  | `eBCON` | `802872` | V3 enteliBUS |
  | `eBMGR-TCH` | `804872` | V3 enteliBUS |
  | `DSM_RTR` | `189697` | V3 router |
  | `eZNT-Wi-T304CHM` | `510082` | enteliZONE thermostat (Wi-Fi) |

  So on the **V4 platform Firmware_Revision is `8.0.0.<family>.1.<build>`**, not the 4.x release (4.14 to 4.21) that Delta's bulletins and KBAs use; the release must be elsewhere (Application_Software_Version, still unread), which is why the V4 and O3 compat rules read that field. V3 products put a bare build number in Firmware_Revision. The Wi-Fi thermostat reports `eZNT-Wi-T304CHM`, a form the BTL listing did not show; the eZNT pattern now accepts it. Model strings use `-` here (`Red5-EDGE-634`) where the scan banners also show `_`.
- **eZ model strings, indirectly**: an enteliWEB device list published with a discovery script (jcbrough/enteliWEB-Discovery-Tool, `Get All Devices/output.json`) shows uncommissioned eZ controllers named `eZFC-424R4-24 601` and `eZVP-440 603`, i.e. the default device name is the model string plus the instance [VERIFIED as shown 49]. That supports `eZFC-424R4-24` / `eZVP-440` as the Model_Name form the eZ patterns expect, but it is the Object_Name, not a Model_Name read [LIKELY]. The same export lists each FCU's control loops as `CO` objects (Delta's name for BACnet Loop objects), e.g. `Supply Air Control Loop`, which `read_control_details` reads.
- **Security bulletins tied to these versions**: SecB0001 / ICSA-19-239-01 (CVE-2019-9569): enteliBUS eBMGR, eBMGR-TCH and eBCON on 3.40 R5 build 571848 and earlier; fixed in 3.40 R6 build 612850 [VERIFIED 46]. Because V3 enteliBUS reports the build in Firmware_Revision (McAfee's scan showed `Firmware: 571848`, `Application Software: V3.40`, Model `eBMGR-TCH`), the bolt-on flags a build below 612850. SecB0016 (2026-10-28) covers O3-EDGE and Red5-PLUS firmware 4.21 before 4.21.322, 4.19 before 4.19.1.3, and 4.18 [VERIFIED 47]; SecB0015 rev 3 (2026-10-22, CVE-2026-109618 / -109619, PHP in the embedded HTTPS server) affects all V4 controller firmware; 4.21.0.322 is the fix for V4 IP controllers other than O3 (do not install 4.21.0.320, delayed-output bug), 4.18.3 LTS and O3's 4.19.1.3 were pending; workaround: disable HTTPS on network port NP8 (and its out-of-service property on 4.21 and earlier) and block TCP 443 [VERIFIED 47, 48]. Both are now rules on Application_Software_Version (see below).
- **Where V4 puts the release (internet-scan banners, `bacnet "Red5-PLUS"`, Dec 2026)** [VERIFIED, banners]: Application_Software_Version holds it, with a code in brackets, e.g. `4.19.0.266 (4180-001)`, `4.18.0.122 (4170-001)`, `4.18.2.10 (4170-001)`, `4.17.0.1021 (4160-001)`, `4.16.0.2100 (4160-001)`, `4.20.0.1002 (4200-001)`, while Firmware_Revision holds a platform build `7.12.0.Red5.1.315` ... `7.15.0.Red5.1.427` (and `8.0.0.Red5.1.387` in the telemetry above, presumably 4.21). So the V4 and O3 rules that read Application_Software_Version read the right field (confirmed for Red5-PLUS; assumed for O3 and enteliBUS-2).
- **Model detection is partly confirmed for current products.** The banner strings above settle Model_Name for the DSC and enteliBUS lines, but the other families (O3, Red5, eZ, DNT) have not been seen on the wire in current form. None of the four controller PICS (O3 4.4.1, enteliBUS 4.1, eZ 3.40-eZ2.1) lists Model_Name, Firmware_Revision or Application_Software_Version in the Device object [VERIFIED 2, 3, 30]. The bolt-on's model patterns come from BTL and catalogue strings; treat product-line detection for the families not seen above as UNVERIFIED until one live read of `model-name`, `vendor-name`, `application-software-version`, `firmware-revision` and `description` from a Delta device.
- **Full Model_Name sweep from internet-scan banners** (Shodan facet `bacnet "Delta Controls"`, 968 banners, Dec 2026 [VERIFIED, internet-scan banners]): `eBMGR` 347, `DSC_1616E` 138, `DSM_RTR` 132, `eBMGR-2` 53, `eBCON` 48, `eBMGR-TCH` 39, then the DSC family (`DSC_633E`, `_1146E`, `_1212E`, `_606E`, `_1180E`, `_R2424E`, `_1280E`, `_R1616E`), `Red5-PLUS-1146` / `-1180` / `-606`, `ASM_24E` and one `eTCH-7ET`. Separators vary on the same product (`DSC_1280E`, `DSC-1280E`, `DSC1616E`; `DSM_RTR`, `DSM-RTR`), and suffixes `-MOD1` ... `-MOD30`, `-MB`, `-ENO` and `-2` are appended to the base model. What `-MODn` and `-ENO` mean is not published [UNVERIFIED]. All of these match a product line except `eTCH-7ET` (one banner, probably an enteliTOUCH panel [UNVERIFIED]), which falls back to Delta by vendor ID with no product line.
- Covered by pattern but with no application guide read (no point names, no specific checks): eZNT / eZNTW, DVC / DFC, DLC, ASM-24E. Not covered: DSM-T0B, and the software products enteliCLOUD, enteliVIEW, enteliPREM, enteliVAULT, Proviso, enteliSKETCH.
- Not documented: factory device instances; whether V3 (DSC/DAC, ORCAview) has an end-of-life date.

## Addressing and MS/TP

### DNA (Derived Network Addressing)
- DNA "assigns addresses automatically based on the BACnet network type and the Delta product type" [VERIFIED 11]. The DNA jumper is ON by default on DSC-R1616E [VERIFIED 12]. The DSC-1616 manual section is titled "Derived Network Addressing (DNA)" [VERIFIED 39].
- **The rule the bolt-on checks**: "The last 2 digits of the BACnet address is equal to the MS/TP MAC address." Example: MAC 1 under a parent at 40100 becomes 40101. With no parent controller at power-up the address is just the MAC. DNA only works when the parent is a Delta device [VERIFIED 28].
- MS/TP address form is **OEM_Area_System_Subnet**. With DNA on, OEM, Area and System are inherited from the system-level device above. Area 0-99, System 0-99, OEM 0-3. The device address (1-99) is used as the MAC and mapped in as the Subnet value [VERIFIED 13, 14].
- System, Area and OEM can only be set by hand on MS/TP with DNA off [VERIFIED 13, 14].
- BACstat DNA addressing is limited to 4194199 [VERIFIED 14]. A BACstat logs a DNA conflict as C04 and a MAC conflict as C05 in System Stats / System Log [VERIFIED 14].
- Controller-type jumper (Area / System / Subnet) picks which part of the address the DIP/MAC value fills. All controllers on one segment must be the same type except the router. "The BACnet controller number should not be confused with the DIP switch setting." DIP is binary-weighted (address 5 = switches 4 + 1) [VERIFIED 12].
- V3 system controllers: DIP value x 100, max 9900; references look like `100.EV13` [VERIFIED 17]. DSM-RTR: router address = DIP setting + 100 [VERIFIED 15].
- Instance layout: Delta publishes no decimal formula. The fields above plus the 40100 -> 40101 example fit OEM|AA|SS|NN (e.g. Area 1, System 02, Subnet 05 = 10205; OEM 0-3 as the millions digit fits BACnet's 4,194,303 limit) [UNVERIFIED: inferred layout]. The bolt-on's `dna_off` note (instance does not end in the MAC) rests on the verified last-two-digits rule [VERIFIED 28]; `dna_mixed_system` (several prefixes on one trunk) is an inference and stays an info-level hint [UNVERIFIED].
- `dna_off` limits: it only fits DNA-on MS/TP devices with MAC 1-99; a device that powered up with no parent has instance = MAC and still passes; Ethernet/IP controllers have no MS/TP MAC.
- Not documented: how DNA derives network numbers (Delta KBA-1159 likely covers it; not read).

### eZ address override (AV97)
- Write AV97 BACnetAddress to force the address (it "can run from 1 to 4 million or more" [VERIFIED 28]). AV holds six digits; the seventh goes in AV97's Description. Writing AV97 turns DNA off; turn it back on with the DNA checkbox on the DEV object [VERIFIED 11].
- AV97 writes need eZ-440R4-230 fw 2.1+ / eZFC-424R4-24 fw 2.2+ [VERIFIED 11].

### MS/TP wiring and speed
- DSC NET2 default **76800**; max 99 controllers; add a repeater (RPT-768) beyond 4000 ft or more than 50 controllers [VERIFIED 12].
- BACstat default 76.8k [VERIFIED 14]; DNS-14 baud in AV30 (76,800 default) [VERIFIED 13].
- enteliBUS 4.1 MS/TP goes to 115200; O3 and V4 stop at 76800 [VERIFIED 2, 3, 4].
- O3-HUB address is the rotary switch only (2-9, default 2), not settable in software [VERIFIED 5].
- Not documented: bias/EOL details, Max Master defaults, auto-baud.

## Programming workflow

- **GCL+** lives in PG objects. Long names go in apostrophes: `If 'AHU1 OCCUPIED' Then`, `Start 'AHU1 Return Fan Control'`, `If 'AHU1 Return Fan Status' OnFor 10s Then`, `Call 'AHU1 Fan Control Program'` [VERIFIED 17].
- Red5-PLUS-1180: 24.4 KB per GCL+ PG, 20 MB database [VERIFIED 23].
- eZ programmable models (eZVP-440, eZP-440R4-230, eZFCP-424R4-24 [VERIFIED 31]): 3 programs x 5 KB, 10 scans/s. Configurable models have no PGs; upgrading config -> programmable needs Flash Loader 3.40 R4, 3 Flash credits and a database backup first (Flash Loader does not save it) [VERIFIED 11].
- V3 object abbreviations: AI/BI, AO/BO, AV/BV ("Variable"), MV, CO (PID loop), SCH, CAL, OS (optimum start), BT (binary totalizer), EV (event), PG (program), TL / MT (trend / multi-trend), DEV, and config objects AIC, AOC, BDC, MIC [VERIFIED 17].
- GCL+ reference manual is dealer-gated (forum requests for it are common) [UNVERIFIED 26].

### eZ factory application (objects 800-899)
- On **programmable models only** (eZVP, eZP, eZFCP), a program may override objects 800-899 but "must write more frequently than every 5 seconds" or the factory algorithm recaptures control [VERIFIED 11, 28]. Configurable models have no PG objects, so the rule has nothing to apply to there [VERIFIED 11].
- **BACnet writes are not covered by any Delta document** [UNVERIFIED]. The eZ PICS lists no Priority_Array on AV/BV/MV, so a client write to an 8xx object is probably a plain Present_Value write that the next algorithm scan overwrites [INFERRED from 30]. Re-read after ~10 s.
- **Supported network write points** [VERIFIED 11, 29]: eZV "MV1 can be written over the network" (remote schedule); eZV MV801 box mode can be commanded to manual states (CoolCmd_ / HeatCmd_); fan-coil algorithm BV4 remote occupancy flag and BV2 2-pipe media changeover are written over BACnet. Use these before touching 800-899.
- The bolt-on raises `ez_factory_objects` for commandable 800-899 objects: `warn` on a model string that reads as programmable (eZVP/eZP/eZFCP), `info` on the others; both stay UNVERIFIED for the BACnet-write half and name the supported points in the fix.

### V3 -> V4 database upgrade (KBA3334) [VERIFIED 16]
- Needs enteliWEB 4.25+ and V4 target firmware: enteliBUS-2 4.15+, Red5 4.14.2+. Not for live sites.
- **GCL+ text is not copied**: save every PG's text first.
- `Line_2_Units` became `Line2_Units` (error QERR_CLASS_GCL::QERR_CODE_UNKNOWN_PROPERTY).
- With no control source, AVs default to 0, BVs inactive, MVs 1.
- Event *enable* reference is replaced by event *inhibit*; V4 AOs have no direct/reverse property.
- V3 objects with no V4 equivalent are dropped: AG, AS, CEL, CR, CU, DC, DG, EC, EVL, EVR, GW, GWT, LG, NET, IPS, BMD, LS, MN, PI, SUG, ZC, ZF. Network settings move from NET/IPS/BMD to standard Network Port (NP) objects.
- V4 renames: AT/BT -> ATZ/BTZ; LC is the closest to LG; SV and FIL hold gateway config; ORS (Object Restriction Settings, one instance linked to SUA1). AIC/AOC/MIC default scale ranges are built into 4.14.2+.
- Bug V4FW-14056 truncated names at the first space ("AV_1"), fixed in enteliWEB 4.31.311. V4FW-12743: non-ASCII names (degree sign, accented letters) break recreation. The upgrade log always says "failed".

### Standard application point names

eZV-440 VAV (Application Guide Ed. 2.6) [VERIFIED 11]:

| Object | Name | Meaning |
|---|---|---|
| AV1 | SpaceTemp | space temperature |
| AV3 | SpaceCO2 | space CO2 |
| AV4 | SpaceHumidity | space RH |
| AV6 | Discharge AirTemp (name as extracted, unsure) | discharge air temp |
| AV9 | OutdoorAirTemp | outdoor air temp |
| AV97 | BACnetAddress | address override (turns DNA off) |
| AV182 / AV183 | CO2OccOnSetpoint / CO2OccOffSetpoint | DCV setpoints |
| AV800 / AV801 | CurrentHeatingSetpoint / CurrentCoolingSetpoint | active setpoints |
| AV802 | HeatCoolLoad | heating 0..100 / cooling 0..-100 |
| AV803-805 | Heat1 / Heat2 / Heat3 | heat stages |
| AV808 | AirflowDemand | airflow demand |
| AV810 | Fan1 | fan stage 1 |
| AV813 | DemandCtrlVent | DCV |
| AV830 | AirflowSetpoint | duct airflow SP |
| AV831 | DamperDemand | flow loop damper demand |
| AV832 | DamperCmd | damper command |
| BV800 | AirflowStatus | when off, all duct heat disabled |
| MV800 | OccupancyMode | set to Balancing_ during balancing |
| MV801 | VAVDuct1BoxMode | box mode |
| MV806 | OccIndicator | occupancy indicator |
| SCH1 | Local Schedule | - |

Also: AV96 NFC password, AV142 balancing timeout, AV829 active space setpoint, MV1 remote schedule, MV13 Eco Mode, MV170 duct heater airflow check, TL1-TL4 trends (names not extracted). Inputs 5/6 = Damper1Feedback_ / VAVAirflow_. Balancing states None_, OpenCmd_, CloseCmd_, ClgMaxFlow_; Zero Calibrate; FlowFactor Auto Adjust [VERIFIED 11].

O3 room sensor ("BACnet Objects in the O3") [VERIFIED 6]:

| Id | Name | Id | Name |
|---|---|---|---|
| AI3 | Occupant Temperature | AI12 | Light Level |
| AI4 | IR Temperature | AI13 | Color Temperature |
| AI5 | Internal Temperature | AI14-16 | Light Sensor Red/Green/Blue Component |
| AI6 | Occupant Humidity | AI17 | Sound Level |
| AI7 | Internal Humidity | AV33 | Temperature Setpoint |
| BI8 | Occupancy | AV34 | Light Level Setpoint |
| BI9 | Motion Sensor | AV40 | Occupancy Estimation |
| AI10 | Acoustic Activity Level | AV41 | Sound Level Rollup |
| BI11 | Acoustic Occupancy | AV23 / AV24 | Motion Sensitivity / Occupancy Audio Sensitivity |
| AV25 | Occupancy Audio Retrigger Period (s, default 1200) | AV26 | Occupancy Inactivity Period (s, default 300) |
| AI1/BI1/AO1/BO1 | Universal IO Channel 1 | AI2/BI2/AO2/BO2 | Universal IO Channel 2 |
| MV1 / AV6 | Play Light Ring Pattern / Light Ring Brightness | MV9, CSV11-22 | Send IR Code, IR Code 1..12 |
| MV28 / AV30 | Play Sound / Sound Volume | AV39 | Occupancy Remaining Latch Time |

O3-HUB (Sensor Hub 1, Application Guide Ed. 1.9): instances `30s0nn`, s = rotary address 2-9 [VERIFIED 5]. AI30s000 Room Temperature, AI30s001 Estimate Occupant Humidity, BI30s002 Occupancy, BI30s003 Motion Sensor, AI30s004 Light Level, AI30s005 Color Temperature, AI30s009 Humidity at Ceiling, AI30s010 Internal Temperature, AI30s011 IR Temperature, AI30s012 Internal Temperature 2, AI30s016 Sound Pressure Level, AV30s033 Motion Sensitivity, AV30s038 Occupancy Inactivity Period, AV30s004 Light Ring Brightness, MV30s010 Send IR Blaster Code, BV30s043 CAN Termination Status; 2xP universal I/O at 30s098 / 30s099.

DNS-14 network sensor [VERIFIED 13]: DEV1; AI1 temperature; AV4 KeyPress; AV5 external value (e.g. OAT); AV6 Setpoint (21 C / 71 F default); AV7 Day Min; AV8 Day Max; AV13 algorithm mode; AV15 display code; AV16 AI1 calibration; AV30 baud (76,800); AV31 PIN (default 1011). LINKnet AI instance = LINKnet address x 100 + 1 (address 5 -> AI501).

## Tools and files

| Tool | What it does | Files |
|---|---|---|
| enteliWEB | current front end / engineering; eW200, eW500, eW1000, eW2500, eWEnt (5000 I/O, expandable); B-AWS, B-SCHUB; Windows Server 2016/2019/2022, Win 10/11 [VERIFIED 19] | Device Actions > Save to File for V3/V4 databases; "Save to Server" only restores to the same controller [VERIFIED 16]. Not documented: saved-database extension |
| ORCAview (V3) | legacy workstation, dongle required [VERIFIED 17] | `.pdb`, default `default_database.pdb` [VERIFIED 17] |
| Flash Loader | V3 firmware | `.fls`; does not save the database [VERIFIED 11] |
| O3 Setup app | Bluetooth, 6-digit PIN; O3 hub BACnet IP vs Ethernet, MQTT broker; firmware upgrade needs internet [VERIFIED 7, 27] | - |
| N4 DeltaBench 2.0 | Delta's Niagara 4 add-on: a station can manage Delta proprietary object types and properties, view and edit GCL+, save/restore databases and commission I/O on V4 firmware. Needs Niagara 4.14; supported controllers are on 4.18 firmware. Included with Delta-branded Niagara licences, paid add-on for third-party Niagara: 345920 (up to 25 controllers), 345921 (unlimited), 345922 (upgrade) [VERIFIED 42] | - |

- On a Niagara station that already has DeltaBench modules, proprietary objects (PG, GCL+ text, databases) are reachable through Delta's own tooling; this bolt-on only speaks standard BACnet [VERIFIED 42 for what DeltaBench does].
- Not documented: enteliWEB points-list export format or columns.

### Compatibility and upgrade rules

O3 firmware vs minimum front end (Delta O3 KB) [VERIFIED 10]:

| O3 firmware | Min enteliWEB | Min Proviso |
|---|---|---|
| 4.19 | 4.30 | 2.14 |
| 4.18 | 4.29 | 2.13 |
| 4.17.0.1021 | 4.28 | 2.11 |
| 4.16.0.2100 | 4.28 | 2.11 |
| 2.7.1 | 4.27 | 2.9 |
| 2.6.4 | 4.25 | 2.9 |
| 2.5.3 / 2.4.5 | 4.23 | 2.8 / 2.7 |
| 2.3.6 / 2.2.1 | 4.20 | 2.6 / 2.2 |
| 2.1.11 | 4.19 (patch needed for PG/GCL+) | 2.1 |
| 2.0.19 | 4.18 | 2.1 |
| 1.6.16 | 4.16 | 2.1 |

- O3 4.x cannot be downgraded to 2.x [VERIFIED 10].
- eZV-440 custom EV alarm messages need fw 2.1+; enOcean GWT/GW objects 2.2+; AV97 write needs eZ-440R4-230 2.1+ / eZFC-424R4-24 2.2+ [VERIFIED 11].
- V3 -> V4: enteliWEB 4.25+, enteliBUS-2 4.15+, Red5 4.14.2+ [VERIFIED 16].
- O3 AV/NP objects by firmware: DEV object holds firmware from 2.0+ (CSV41 Firmware Version is legacy); SUA and ORS on O3 2.7+; NP13 MQTT Broker 4.16+ [VERIFIED 6].
- **O3 Edge PICS** (Product Version 2.0, 6 Apr 2021, protocol rev 18, B-ASC; Delta's O3 help centre): BACnet/IP (plus foreign device) and BACnet/Ethernet, not a router or BBMD; segmentation both ways with **window 1**; Schedule and Calendar objects with SCHED-I-B / SCHED-E-B, and **Weekly_Schedule writable**; Priority_Array on AV, BV, BitString, CharacterString, Large Analog Value and Lighting Output. Like the O3-DIN PICS it prints no Device-object values (vendor ID, Model_Name, firmware strings, Max APDU) [VERIFIED as listed]. Delta's help centre refers to O3s "running 4.19 firmware", so O3 Edge moved from the 2.x line to the V4 numbering [VERIFIED as stated]; what Firmware_Revision returns on one is still unread.
- **Which Device property holds the firmware is only partly known.** The O3 Edge BACnet guide says to "check that the Application Version shows the correct firmware version" in the DEV object [VERIFIED 36]; the KB says firmware is in DEV from 2.0 without naming the property [VERIFIED 6]. enteliWEB 4.1 fills both: Application Software Version 4.1 and Firmware Revision 5.3.0.PC.1.262, a BACnet-server build [VERIFIED 35]. No controller PICS lists either property. Reading "Application Version" as Application_Software_Version, and assuming V4 controllers behave like the O3, is INFERRED: confirm with one live read. Internet-scan banners now show the split on real controllers [VERIFIED, internet-scan banners, Dec 2026]: a V3 `eBMGR` / `eBMGR-TCH` reports Application_Software_Version `V3.40` and a bare six-digit number in Firmware_Revision (a build or serial-like value that differs per unit); a V4 `eBMGR-2` reports Application_Software_Version `4.18.0.114 (4170-001)` and Firmware_Revision `7.14.0.EBUS.1.259`, the same BACnet-server build style as enteliWEB above. So on the enteliBUS line the release is in Application_Software_Version, which is what the O3 / V4 rules read; for the O3 itself and the eZ line it is still unseen.
- The bolt-on therefore checks `compat_o3_*` and `compat_v4_upgrade_*` against the reported **software** version (Application_Software_Version) and marks them LIKELY; `compat_ez*` stay on Firmware_Revision and are UNVERIFIED (no source says which property an eZ uses, or whether it reads 2.x or the listing string 3.40-eZ2.1).
- The O3 table is for O3 sensors only. Sensor Hubs are excluded from `compat_o3_*`: Hub 2 has its own 1.x firmware line (upgrade guide example 1.6.13), which would falsely match the O3 1.6 row [VERIFIED 37 for the 1.x line; exclusion is a precaution].
- N4 DeltaBench 2.0 needs Niagara 4.14 and controllers on 4.18 firmware [VERIFIED 42]. Current versions seen: O3 4.19 in Delta's KB, V4 BTL at 4.14, enteliWEB at least 4.31 [VERIFIED 4, 10, 16].
- Not documented: what Proviso is.

## Priorities and overrides

- **Not documented** in any readable Delta source: the priority GCL+ writes at, and the priority an enteliWEB/ORCAview operator "manual" uses. No source read states either (round 4 searched the O3 KB, O3 Edge and O3-HUB guides, KBA3334, eZ guides and the upgrade guide). Delta does have an operator "Manual" mode (enteliWEB Command > Manual Value), with no BACnet priority given for it [VERIFIED 36, 37].
- Which objects are commandable at all: see the Priority_Array list under Identify it on the network. eZ AV/BV/MV show none, so a priority given in a write to them is probably ignored [INFERRED from 30].
- Read the Priority_Array before writing; niagara-mcp's default priority 8 may or may not collide with Delta's own logic.
- eZ 800-899: on programmable models the factory algorithm takes objects back unless a program rewrites them every < 5 s [VERIFIED 11, 28]; whether a one-shot BACnet override holds is not documented on any model [UNVERIFIED]. Prefer the supported write points: MV1 remote schedule, MV801 box mode commands (eZV), BV4 remote occupancy, BV2 2-pipe media (fan coil) [VERIFIED 11, 29].
- V4 has ORS (Object Restriction Settings, linked to SUA1), also on O3 2.7+ [VERIFIED 6, 16]. Not documented: whether ORS blocks BACnet writes from third parties. eZ ORS unlock defaults: DELTA / login [VERIFIED 11].

## Diagnostics

- O3: AV39 Occupancy Remaining Latch Time, BV8 Power On Self Test Enable, CSV41 Firmware Version (legacy; DEV holds firmware from 2.0+), NP10 Bluetooth, NP13 MQTT Broker (4.16+) [VERIFIED 6].
- O3-HUB: BV30s043 CAN Termination Status; CSV30s099 audio load verification [VERIFIED 5]. Hub command objects revert by themselves (Play Sound, Send IR Blaster Code go back to Idle/Off), so a read-back that differs from the write is normal; BV30s007 must be disabled for the light ring pattern to work [VERIFIED 5].
- BACstat: DNA conflict = C04, MAC conflict = C05 in System Stats / System Log [VERIFIED 14].
- V4 controllers: network status lives in NP (Network Port) objects [VERIFIED 16].
- Not documented: named CPU, memory or MS/TP error-counter objects on Red5 or enteliBUS.
- V3 -> V4 upgrade log always reports "failed": judge by the result, not the log [VERIFIED 16].

## Web and other APIs

### enteliWEB web services [LIKELY 20, 21; licence VERIFIED 19]
- Licence: "-API" add-on = web services, mobile app, interface API and ODBC driver; offered for eW200 and eWEnt [VERIFIED 19].
- URL pattern (third-party sources, not Delta docs): `GET https://<host>/enteliweb/api/.bacnet/<site>/<device>/<objtype>,<instance>/<property>?alt=json`, e.g. `.../.bacnet/<site>/101/analog-input,1/present_value?alt=json`. Without `alt=json` the reply is XML. Property names follow ISO 16484-5 [LIKELY 20, 21].
- Auth: an enteliWEB user whose group covers the objects. On 4.25+ the host must be in `ALLOWED_HOSTS` in the `api\v1` `.env` file. HTTPS, TLS 1.2 [LIKELY 21]. enteliCLOUD uses OAuth 2.0 [LIKELY 20].
- Full reference is behind Delta's support login [LIKELY 21]. KODE Labs' connector polls point history every 5 min by default (min 5 min, max 1 h) and lists rate limiting only as a possible cause of gaps [VERIFIED 22, as stated by KODE, a third party].
- Not documented: write operations, alarm/trend endpoints, on-prem auth scheme. The bolt-on has no API actions.

### O3 Sensor Hub 2 MQTT (MQTT API Reference Guide v1.0, 8 Jan 2021) [VERIFIED 7]
- MQTT 3.1.1; internal Mosquitto broker on the hub IP, port **1883** (**8883** with TLS). The MQTT broker setting is made in the O3 Setup app [VERIFIED 27].
- **Default internal broker credentials: user `user` / password `admin`.** Change with `setting/mqttPassword` (5-31 characters, then reboot). Treat a hub still on the default as a security finding.
- Topics: `events/object/<name>` publishes `Present_Value`; `commands/object/<name>` takes JSON `{"data": ...}`; `commands/fw/updateFw`; `commands/reboot`; `setting/...` answers on `config/...`.
- O3 4.16+ has an NP13 MQTT Broker object [VERIFIED 6].
- BLE GATT API is also published [VERIFIED 7]. A REST API with TLS is advertised but no endpoints are published [VERIFIED 8, 9].

### Other
- Red5-PLUS-1180: Modbus RTU master for up to 5 devices on one port [VERIFIED 23].

## Commissioning checklist

1. Confirm vendor ID 8 and the model; if a device shows 402, 435 or 439, confirm by model before trusting Delta rules [VERIFIED 1].
2. Read Max_APDU_Length_Accepted (62) and Segmentation_Supported from each device; on O3/enteliBUS keep RPM batches small (window 1) [VERIFIED 2, 3].
3. Check the DNA jumper and controller-type jumper on every DSC/DAC; all controllers on a segment must be the same type except the router [VERIFIED 12].
4. Set DIP addresses 1-99 (binary-weighted) and check each derived instance ends in the MAC and shares its parent's prefix; look at the `dna_off` / `dna_mixed_system` notes. DNA needs a Delta parent [VERIFIED 12, 13, 28; full decimal layout UNVERIFIED].
5. MS/TP: 76800 on DSC NET2 and BACstats; max 99 controllers; repeater past 4000 ft or 50 controllers [VERIFIED 12, 14].
6. eZ: if you need a fixed address, write AV97 (7th digit in its Description) and record that DNA is now off [VERIFIED 11].
7. eZ: do not rely on overrides of objects 800-899; use MV1 / MV801 (eZV) or BV4 / BV2 (fan coil), or change setpoints/inputs, and re-read after 10 s [VERIFIED 11, 29; BACnet behaviour on 800-899 UNVERIFIED].
8. O3-HUB (Hub 1): set the rotary address (2-9) before power-up; check BV30s043 CAN termination; look for its objects in the parent controller, not as a device of its own [VERIFIED 5].
9. O3 Hub 2: in the O3 Setup app pick BACnet IP or Ethernet, set the MQTT broker, and change the default MQTT password (`user`/`admin`) [VERIFIED 7, 27].
10. Check O3 firmware against the enteliWEB / Proviso table before upgrading; 4.x cannot go back to 2.x [VERIFIED 10].
11. Back up every database (enteliWEB Save to File) before any firmware or Flash Loader work [VERIFIED 11, 16].
12. V3 -> V4 upgrades: copy all GCL+ text out first, check AV/BV/MV defaults, fix `Line2_Units`, rename non-ASCII object names, use enteliWEB 4.31.311+ to avoid name truncation [VERIFIED 16].
13. Read the Priority_Array before any write; Delta's own priorities are not documented.
14. First Delta device on a job: read `model-name`, `application-software-version` and `firmware-revision` and compare with what the bolt-on detected; no PICS confirms them.
15. Niagara station: check whether N4 DeltaBench modules are installed before planning GCL+ or database work through BACnet [VERIFIED 42].

## Known problems

- Segmented reads crawl -> O3 and enteliBUS segment with window size 1 -> small ReadPropertyMultiple batches [VERIFIED 2, 3].
- Override on an eZ AV8xx keeps snapping back -> factory algorithm owns 800-899 (programs on P models must rewrite every < 5 s; BACnet writes undocumented) -> use MV1 / MV801 / BV4 / BV2 or the setpoint instead [VERIFIED 11, 29 for the rule and the points; snap-back of a BACnet write UNVERIFIED].
- Device instance looks unrelated to the DIP switch -> "The BACnet controller number should not be confused with the DIP switch setting"; the controller-type jumper decides which address part the DIP fills -> check jumper and DNA [VERIFIED 12].
- DNA gives odd instances under a third-party router -> DNA only works when the parent is a Delta device -> set the address by hand (AV97 on eZ) [VERIFIED 28].
- O3 firmware rule shown for a Sensor Hub, or no rule shown for an O3 -> version property / model string unconfirmed -> read both version properties and compare by hand [see Compatibility and upgrade rules].
- Point tagged wrong on mixed Delta sites -> same AV number means different things on O3, DNS-14 and eZ -> tag by model [VERIFIED 6, 11, 13].
- Address changed and DNA "stopped working" on an eZ -> writing AV97 turns DNA off -> tick DNA on the DEV object [VERIFIED 11].
- After V3 -> V4 upgrade the programs are empty -> GCL+ text is not copied -> paste the saved text back [VERIFIED 16].
- After V3 -> V4 upgrade, values read 0 / inactive / 1 -> no control source, defaults applied -> re-link control sources [VERIFIED 16].
- GCL+ error QERR_CLASS_GCL::QERR_CODE_UNKNOWN_PROPERTY -> `Line_2_Units` renamed `Line2_Units` [VERIFIED 16].
- Object names cut to "AV_1" after upgrade -> bug V4FW-14056 -> enteliWEB 4.31.311+ [VERIFIED 16].
- Objects with degree signs or accents fail to recreate -> V4FW-12743 -> rename to ASCII first [VERIFIED 16].
- Upgrade log says "failed" -> it always does -> check the result directly [VERIFIED 16].
- O3 will not go back to 2.x -> one-way 4.x upgrade [VERIFIED 10].
- ORCAview "Unable to logon to the network" with the right credentials -> corrupted install -> uninstall with the install disk and reinstall [LIKELY 18]. Default ORCAview login DELTA / LOGIN [LIKELY 18].
- O3 Hub 2 MQTT open with default credentials -> `user` / `admin` -> change via `setting/mqttPassword` [VERIFIED 7].
- Forum time sinks (thread titles only, unread): reading/writing proprietary objects on DAC-1180E, DNA and Delta BACnet addressing, BBMD conflicts between ORCAview/enteliWEB and other front ends, enteliWEB to Niagara integration, deleting controllers from enteliWEB, string points in enteliWEB, big OR statements in GCL+ [UNVERIFIED 26].

## Sources

1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. PICS for O3 Integrated Room Control System 4.4.1: https://www.bacnetinternational.net/catalog/manu/delta%20controls/pics_for_o3_integrated_room_control_system_4.4.1.pdf
3. PICS for enteliBUS 4.1 (8 Jun 2018, Ed. 1.0): https://www.bacnetinternational.net/catalog/manu/delta%20controls/pics_for_entelibus_4.1.pdf
4. BTL Listing 31099, Delta V4 Product Platform: https://www.bacnetinternational.net/btl/listings/delta%20controls/BTL_Listing_31099_DeltaControls_V4ProductPlatform.pdf
5. O3-HUB Application Guide Ed. 1.9: https://deltacontrols.com/wp-content/uploads/O3-HUB-Application-Guide.pdf
6. Delta O3 KB, BACnet Objects in the O3: https://delta-o3.zendesk.com/hc/en-us/articles/4427505298963-BACnet-Objects-in-the-O3
7. O3 Sensor Hub 2.0 MQTT API Reference Guide v1.0: https://deltacontrols.com/wp-content/uploads/MQTT-API-Reference-Guide-1-1.pdf
8. O3 Sensor Hub 2 Rev4 deck: https://deltacontrols.com/wp-content/uploads/O3-Sensor-Hub-2-Rev4.pdf
9. O3 Sensor Hub 2.0 Catalog Sheet: https://deltacontrols.com/wp-content/uploads/O3_Sensor_Hub_2.0_Catalog_Sheet.pdf
10. Delta O3 KB, Software/Firmware Compatibility: https://delta-o3.zendesk.com/hc/en-us/articles/4648965737875-Software-Firmware-Compatibility
11. eZV-440 Application Guide Ed. 2.6: http://bsds.co.th/wp-content/uploads/2018/05/eZV-440_Application_Guide_v2.2.pdf
12. DSC-R1616E Rev 2.0a Installation Guide Ed. 1.2: http://bsds.co.th/wp-content/uploads/2018/05/DSC-R1616E-Rev-2.0a-Installation-Guide.pdf
13. DNS-14 Rev 1.6 Installation & Application Guide Ed. 1.9: http://bsds.co.th/wp-content/uploads/2018/05/DNS-14-Rev-1.6-Installation-Application-Guide.pdf
14. BACstat II Release 4 Application Guide Ed. 4.1: http://bsds.co.th/wp-content/uploads/2018/05/BACstat-II-Release-4-Application-Guide.pdf
15. RSD app note, Yaskawa CM049 with Delta DSM-RTR: https://www.rsdtotalcontrol.com/assets/prod/810.pdf
16. Delta KBA3334, V3 to V4 Database Upgrade Feature: https://deltacontrols.com/wp-content/uploads/PDS-KBA-3334.pdf
17. ORCA Tutorial, Create an AHU Database Ed. 2.10 (2005): https://wiki.hvac.io/_media/suppliers/delta_controls/orcaview/documents.tips_77018178-04-orca-tutorial2-1-333r1.pdf
18. wiki.hvac.io ORCAview page: https://wiki.hvac.io/_export/raw/suppliers/delta_controls/orcaview
19. enteliWEB Catalog Sheet (Nov 2022): https://deltacontrols.com/wp-content/uploads/enteliWEB-Catalog-Sheet.pdf
20. enteliWEB-Discovery-Tool readme (jcbrough): https://github.com/jcbrough/enteliWEB-Discovery-Tool/blob/master/readme.md
21. Fibric marketplace, Delta enteliWEB: https://www.fibric.io/integrations/c/cn-delta-enteliweb
22. KODE Labs enteliWEB connector: https://docs.kodelabs.com/products/integrations/controllers/enteliWeb.md
23. Red5-PLUS-1180 Catalog Sheet (Jan 2023): https://deltacontrols.com/wp-content/uploads/Red5-PLUS-1180_Catalog-Sheet.pdf
24. Delta Product Catalog, Red5 Plus: https://deltacontrols.com/wp-content/uploads/DeltaControls-–-ProductCatalog_Red5-Plus.pdf
25. Delta DS System Architecture V17 (2024): https://deltacontrols.com/wp-content/uploads/DS-System-Architecture_V17.pdf
26. hvac-talk Delta thread titles (not read), e.g. https://www.hvac-talk.com/threads/how-do-i-read-write-bacnet-proprietary-object-properties-on-a-delta-dac-1180e.2239499/ and https://hvac-talk.com/vbb/threads/467032-Delta-BACnet-network-addressing
27. O3 Sensor Hub 2 Quick Start Guide: https://deltacontrols.com/wp-content/uploads/O3-Sensor-Hub-2-Quick-Start-Guide-2.pdf
28. eZFC-424R4-24 Application Guide Ed. 2.6: http://bsds.co.th/wp-content/uploads/2018/05/eZFC-424R4-24_Application_Guidev2.2.pdf
29. enteliZONE Fan Coil Algorithm V2.5.x Application Guide: https://bsds.co.th/wp-content/uploads/2018/05/enteliZONE-Fan-Coil-Algorithm-V2.5.x-Application-Guide.pdf
30. PICS for enteliZONE MS/TP configurable controllers 3.40-eZ2.1: https://www.bacnetinternational.net/catalog/manu/delta%20controls/48751328_pics_for_entelizone_mstp_configurable_controllers_3.40-ez2.1.pdf
31. BTL Listing 30076, Delta eZ / eZVP: https://www.bacnetinternational.net/btl/listings/delta%20controls/BTL_Listing_30076_Delta_eZVP.pdf
32. BTL Listing 30357, enteliZONE eZNT / eZNTW: https://www.bacnetinternational.net/btl/listings/delta%20controls/BTL_Listing_30357_DeltaContr_enteliZONE.pdf
33. BTL Listing 30080, Delta DAC: https://www.bacnetinternational.net/btl/listings/delta%20controls/BTL_Listing_30080_Delta_DAC.pdf
34. BTL Listing 23809, Delta enteliBUS / DSC: https://www.bacnetinternational.net/btl/listings/delta%20controls/BTL_Listing_23809_Delta_entelliBUS.pdf
35. PICS for enteliWEB 4.1 (DRAFT): https://www.bacnetinternational.net/catalog/manu/delta%20controls/48751328_PICS%20for%20enteliWEB%20(4.1).pdf
36. O3 Edge BACnet Application Guide (manuals.plus copy): https://manuals.plus/m/9a6a81ae5cbb357ee070028389e60d5050a857f266e3b7ee1a15507fedc513d8
37. Delta Firmware Upgrade Guide: https://deltacontrols.com/wp-content/uploads/Firmware-Upgrade-Guide.pdf
38. Delta O3 KB, Reserved Object Instance Ranges: https://delta-o3.zendesk.com/hc/en-us/articles/10944682421523-Reserved-Object-Instance-Ranges
39. DSC-1616 installation guide excerpt (manual mirror): https://manualedistruzioni.it/delta-controls/ip-access-controllers/dsc-1616/user-manual/18l2e
40. Fasken (law firm), Delta Controls acquired by Delta Electronics (2016): https://www.fasken.com/en/experience/2016/07/delta-controls-acquired-by-delta-electronics
41. CB Insights, ESC Automation: https://www.cbinsights.com/company/esc-automation
42. N4 DeltaBench 2.0 Catalog Sheet: https://deltacontrols.com/wp-content/uploads/N4-DeltaBench-2.0-Catalog-Sheet-1.pdf
43. Delta Product Catalog, JACE 9000: https://deltacontrols.com/wp-content/uploads/DeltaControls-–-ProductCatalog_Jace-9000.pdf
44. Steve Karg BACnet capture library, plugfest-2011-delta-1.pcap and plugfest-delta-2.cap (decoded I-Am / ReadProperty acks): https://kargs.net/captures/
45. Steve Karg BACnet capture library, plugfest-delta-2b.cap (decoded I-Am / ReadProperty acks): https://kargs.net/captures/
46. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
45. CervezaStallone/home-assistant-bacnet-integration, TESTED_DEVICES.md and .github/tested_devices.json (telemetry from installs; source "telemetry"): https://github.com/CervezaStallone/home-assistant-bacnet-integration
46. Delta Controls SecB0001 (2019-07-18) and CISA ICSA-19-239-01; McAfee ATR, "HVACking: Understanding the Delta Between Security and Reality" (bacnet-info of an eBMGR-TCH): https://deltacontrols.com/wp-content/uploads/SecB0001_Security_Bulletin.pdf , https://www.cisa.gov/news-events/ics-advisories/icsa-19-239-01
47. Delta Controls Cybersecurity page, bulletin list (SecB0016, 2026-10-28): https://deltacontrols.com/programs-services/cybersecurity/
48. Delta Controls SecB0015 Security Bulletin rev 3: https://deltacontrols.com/wp-content/uploads/SecB0015_Security_Bulletin_rev3.pdf ; SecB0016 rev 2: https://deltacontrols.com/wp-content/uploads/SecB0016_Security_Bulletin_Rev2.pdf
49. jcbrough/enteliWEB-Discovery-Tool (GitHub), `Get All Devices/output.json` and `Device and Object Discovery from enteliWEB GUI.csv`: https://github.com/jcbrough/enteliWEB-Discovery-Tool

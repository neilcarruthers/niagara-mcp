Honeywell in the Niagara world. Field controllers: classic Spyder BACnet (PUB/PVB) and Spyder Micro, Stryker BACnet VAV, and the IRM-platform controllers (Optimizer/Honeywell Unitary UN-RS/RL, Honeywell VAV VAA-VA, Spyder Model 5 and Model 7, and in EMEA CentraLine MERLIN NX, ComfortPoint Open CPO-R, WEB-RL/RS). Niagara-based supervisors: WEBs-N4/WEBs-AX, Honeywell Optimizer Supervisor, WEB-8000 JACE, Optimizer Advanced Controller.
What "IRM" is: IRM means "integrated room management" [VERIFIED 2]. It is a controller platform (hardware plus firmware), not a separate program. You program IRM controllers inside Honeywell's Niagara 4 Workbench with the `honIrm*` modules (Irm Bacnet Device Manager, Control Manager, IRM Program wire sheets, On Board IO). Techs and trainers call that set of modules the "IRM tool" (course titles such as "Honeywell IRM Tool & Optimizer 4.14") [LIKELY 10][11]; Honeywell's own name for the package is "IRM Niagara Tools" (files `IRM_Tools_V_4.13.2...`) [VERIFIED 28]; modules verified in [9][5][6].
IRM does NOT cover classic Spyder (BACnet PUB/PVB, Lon PUL/PVL) or Stryker. Those use the older Spyder Tool (`HoneywellSpyderTool` palette) and the Stryker VAV Configuration Wizard [VERIFIED 19][15].
The Optimizer Advanced Controller runs full Niagara 4 with standard wiresheet logic [VERIFIED 12]; it is not an IRM field controller. The IRM Niagara Tools are installed against stations: the 2024 Unitary SRB lists them as compatible with Optimizer Supervisor and the "Advanced Plant Controller" (4.10.7.x) [VERIFIED 28]. So expect IRM tool modules in a station on those platforms, managing IRM controllers below it.
Product status (round 4): Honeywell's US pages mark the classic Spyder BACnet VAV (PVB) and Spyder Model 5 unitary as discontinued [VERIFIED 49]; MERLIN NX, the CPO large room controller and the Optimizer Advanced Controller are marked discontinued too [VERIFIED 4][12][16]. All are still common on sites. Spyder Model 7 VAV is current (IP or MS/TP, programmed in WEBs-N4 Workbench) [VERIFIED 49]; no Model 7 part numbers or PICS were read, so it is treated as IRM-platform because the migration guide handles Models 5 and 7 as one target [LIKELY 29].
Not covered by this bolt-on: TC500A thermostat (integration guide [50], only partly read: auto-MAC is on by default and a unique Device ID must be entered), Honeywell EBI R430, ComfortPoint CP-SPC, Excel 10 / Excel 5000 and other LON lines, and IRM Tools packages for Niagara 4.14/4.15.

## Identify it on the network

### Vendor IDs (ASHRAE list) [VERIFIED 1]
| ID | Name on bacnet.org | Notes |
|---|---|---|
| 17 | Honeywell Inc. | Expected for Spyder, Stryker, IRM field controllers |
| 18 | Alerton / Honeywell | Alerton; can show up on Honeywell jobs |
| 36 | Tridium Inc. | Niagara supervisors may report 36 or the OEM ID |
| 91 | Novar Corp./Trend Control Systems Ltd. | Trend |
| 333 | Novar/Honeywell | Novar |

- (See "Vendor ID 17 for IRM controllers, from Honeywell's own code" below: settled for Optimizer and Spyder 5/7.)
- Internet-scan banners: the plain `bacnet` product facet had no Honeywell product [56], but a free-text search (`bacnet Honeywell`, Dec 2026) shows two: `BACnet Direct` (8, EBI's BACnet interface) and `PEC BACnet` (3, the Programmable Enhanced BACnet IP Controller, whose PICS prints Vendor_Identifier 17) [VERIFIED 56, internet-scan banners]. Both now have product lines. No Spyder, Optimizer, CIPer or WEBs string appeared: Spyder is MS/TP and so never reaches an internet scan, and WEBs / CIPer stations would show under Vendor_Name `Tridium` if they report 36, which is itself a hint that they do not use 17 in the banners seen [LIKELY]. The Spyder, Optimizer and CIPer vendor IDs are still unconfirmed on the wire.
- No separate entry exists for Honeywell GmbH (the IRM developer) [VERIFIED 1].
- The IRM N4, CPO-R (classic IRM) and CPO-VAV2A PICS print Vendor_Identifier 17 [VERIFIED 30][31][36]. The classic Spyder PICS do not print it; the Spyder Tool's code uses 17 for every BACnet Spyder model [LIKELY 57] (not yet read from a live device) (the four Spyder BTL listings do not print it either [14][46][47][51]); the EBI R430 PICS also prints 17 [VERIFIED 48]. Vendor_Name strings printed: "Honeywell International, Inc" (Spyder), "Honeywell International Inc." (IRM N4), "Honeywell" (WEB-8000) [VERIFIED 7][30][17]. Match on vendor ID and on Vendor_Name/Model_Name strings, log what you see, do not hard-fail on a mismatch. Whether WEBs/Optimizer stations report 36 or Honeywell's ID is not documented; check at runtime [UNVERIFIED].
- **Sibling-product evidence for 17** (these are other Honeywell products, not Spyder; they make "Spyder reports 17" more likely but do not confirm it): the Programmable Enhanced BACnet IP Controller (PEC) PICS of 5 Nov 2020 prints Vendor_Identifier 17, Vendor_Name `Honeywell International, Inc`, Firmware_Revision `11.01 (build 01)`, App SW `11.05 (build 10)`, protocol rev 15 [VERIFIED as listed 53]; the ComfortPoint Open CP-VAV / CP-SPC PICS in a CHUV directive annex prints Vendor ID 17, Vendor_Name `Honeywell International Inc.`, App SW `2.00.00.89` and Firmware_Revision `ComfortPoint_VAV_v2.5.1` (a name, not a number) [VERIFIED as listed 54]. The Spyder (CP-UB / CP-VB are its OEM models), Optimizer (BTL-31122: one version, `2.0.3.83`, rev 16) and CIPer50 (BTL-30535: Firmware `4.7.110.32.12`, a Niagara build; vendor shown as Honeywell GmbH) listings print no ID. A CIPer is a Niagara box and may report Tridium's 36 [UNVERIFIED].
- **CIPer hardware** (Dec 2026): the CIPer Model 50 product data (31-00197-01, 2019) lists models WEB-EAGLENx26ND (no HMI) and WEB-EAGLENx26D (with HMI), conforms to B-BC, and runs BACnet/IP and MS/TP (one or both onboard RS-485 ports) per 135-2012; it prints no vendor ID, Max APDU or Model_Name [VERIFIED as stated]. The EAGLEN part numbers make it the EAGLEHAWK NX platform built by Honeywell GmbH, which fits the BTL-30535 vendor `Honeywell GmbH` [LIKELY]. CIPer Model 30 is WEB-C3036EPUBNH / WEB-C3036EPVBNH (data sheet 31-00236EFS-01). Both now match a `ciper` product line on vendor ID 17; one reporting 36 is handled as a Niagara station.
- **Alerton strings seen on the wire** (vendor ID 18, which no bolt-on here claims; a note for jobs where Alerton devices turn up on a Honeywell site) [VERIFIED 55]: Model_Name `BCM-Eth Controller` / `BCM-MS/TP Controller` (Firmware_Revision `BCM-Eth Loader 2.00 (Build 16)`, App SW `BCM-Eth Controller 2.00 (Build 16)`, Max APDU 1476, segmented both ways, rev 4); `VLC-853 Controller` and `VAV-SD` (Firmware_Revision `RL Z.01e VLC   SN 0211112020619   ` padded with spaces, App SW `AZ60 V 4.03b5`, Max APDU 128, no segmentation); `LSi Controller` (`BACtalk LSi   v3.10 A`, `LSi Controller v3.11 E`); `VLC-16160C3` (Vendor_Name `Alerton BACtalk`, Firmware_Revision `V1.12`, Max APDU 206); `BTI-100 Controller`; and the workstation `Envision for BACtalk` (Vendor_Name `Alerton`, App SW `2.0 (Build 0752)`). Vendor_Name was `Alerton Technologies, Inc.` on one device, `ALERTON TECHNOLOGIES` on another and unread on most, so match Alerton on the ID, not the name. These are 2006-era strings.

### Classic Spyder and Spyder Micro
- Unitary PUB1012S, PUB4024S, PUB6438S, PUB6438SR; VAV PVB0000AS, PVB4022AS, PVB4024NS, PVB6436AS, PVB6438NS. `-ILC` = individually licensed controller [VERIFIED 13].
- **Identity from the Spyder Tool's code (Dec 2026)**: in the Spyder Tool 4.11.0.142 package (module `honeywellBacnetSpyder` 4.11.0.9.4.50, from Cochrane Tech Services), class `BacnetSpyderConfigObjectSettings` returns Vendor_Identifier **17** for every BACnet model it knows (ModelBACnet1-4, ModelMicroBACnet1-5 and the two Stryker wizard models) and -1 otherwise, with vendor name `Honeywell`. Model_Name is `Spyder` for ModelBACnet1-3 and all Micro models, `SpyderRelays` for ModelBACnet4, and `Stryker` for the Stryker models. The class's strings are obfuscated (a 5-byte XOR) and were decoded to read this. It is what the tool writes and expects, read from code, not from a live device [LIKELY 57].
- OEM variants on the BTL listings: CP-UB6438S, CP-VB6438NS, CP-VB6436AS (ComfortPoint); CLLYUB6438S(R), CLLYVB6436AS, CLLYVB6438NS, CLLYUB4024S, CLLYUB1012S, CLLYVB4024NS, CLLYVB4022AS, CLLYVB0000AS (CentraLine); CLB1453S, CLB1433S, CLB1311S, CLB6438S; -CHN [VERIFIED 14][51]. No PICS prints Model_Name: what a live device reports is not documented.
- B-ASC, BTL-25150 (2009, software 1.00), protocol rev 4 [VERIFIED 14]; Spyder Micro BTL-24379 (Dec 2011, software 7.0), rev 4 [VERIFIED 51]. Neither lists COV.
- 2018 listings BTL-31243 and BTL-30327 (PVB0000AS, PVB4022AS with -E, -O1, -O2, -O3, optional -PACK): B-ASC, protocol rev 15, **DS-COV-B listed**; BTL-31243 firmware 1.07 (build 01), application 7.23 [VERIFIED 46][47]. Which firmware first had COV is not documented.
- Firmware is in Firmware_Revision ("1.00 (build 9)" on PICS v17); Application_Software_Version is a build string [VERIFIED 7]. Spyder PICS v17 prints App SW `1.00 (build 12)`; the Spyder Micro PICS (15 Mar 2016) prints Firmware_Revision `1.00 (build 05)`, App SW `7.00 (build 17)`, protocol rev 4 and no vendor ID value [VERIFIED as listed 7, 8]. Both fields are `N.NN (build NN)`; niagara-mcp's parser reads the leading number.
- Newer Spyder Micro firmware (BTL-31243, requirements as of Feb 2024; models include PVB0000AS-E and PVB4022AS-0xPACK): Firmware Revision `1.07 (build 01)`, Application Software Version `7.23 (build 03)`, protocol rev 15, B-ASC, DM-DCC-B and DM-RD-B supported; no vendor ID printed [VERIFIED as listed]. A Honeywell technical-solutions article (000066907, Apr 2026, read with Neil's Honeywell login) says DM-RD-B on the -E Spyder needs a password and points to that listing for it; it also says a cold start must go through a BACnet router, not directly from a Windows PC [VERIFIED as stated].
- PVB0000AS-E / PVB4022AS-E product data sheet (attachment to article 000066907): MS/TP only, 9.6k / 19.2k / 38.4k / 76.8k / 115.2k baud, MAC 0-127 set by DIP switches, up to 63 devices per segment (fewer than 30 recommended), plus a Sylk bus for wall modules; BTL B-ASC. It prints no vendor ID or Model_Name [VERIFIED as stated].
- Spyder Model 7 (WEB-VA75...) is BACnet/IP: without DHCP it takes a link-local address 169.254.1.x, with x the last two hex digits of its serial number in decimal, and re-tries DHCP every minute; discovery is from the IRM Bacnet Device Manager (Honeywell article 000045712) [VERIFIED as stated]. Being IP, a Spyder 7 could appear in a scan, but none did. Honeywell's own knowledge article on checking Spyder communications is restricted to a higher partner level, so the Spyder vendor ID stays a one-read item.
- PICS v17 (firmware 1.00): no segmentation, Max_APDU 206, no COV BIBBs, no proprietary objects, Max_Master read-only at 127. Objects: Device, Program, File, AI/AO/AV, BI/BO/BV; Spyder Micro adds MSV [VERIFIED 7][8].
- Object_Name and Object_Identifier writable only on the Device object [VERIFIED 7].
- Device instance is auto-assigned when added to a WEBStation-AX project; can be changed by hand [VERIFIED 13].
- Fingerprint: every BACnet Spyder carries the same mandatory objects AV:0-34 (HardwareID AV:0 ... UniqueID5 AV:34), whatever app is loaded [VERIFIED 19]. Table under Programming workflow > Standard application point names.

### Stryker BACnet VAV
- CVB4022AS-VAV1 (with actuator), CVB4024NS-VAV1 (no actuator); configurable, preprogrammed VAV; BTL B-ASC [VERIFIED 15].
- Fixed object map (all AVs), good for recognising the device: SpaceTempIn AV-1213, SetpointIn AV-1201, DischargeAirTempIn AV-1181, FlowTrackOut AV-1148, CfgMorningWarmupType AV-1332 and more [VERIFIED 15]. See Diagnostics for alarm objects.

### IRM platform
- BTL "IRM N4" (BTL-30468, Honeywell GmbH): B-ASC, protocol rev 14; models CLMERL/CLMERS (MERLIN NX), CPO-RL/RS, AL-RL/RS, WEB-RL6N, WEB-RS5N. RL = large housing, RS = small [VERIFIED 3].
- The ComfortPoint Open large room controller page says B-AAC rev 1.12, so listings differ by brand/version [VERIFIED 16].
- **Vendor ID 17 for IRM controllers, from Honeywell's own code** (Spyder Model 5, 7 & Unitary Tool 2.10.0.4 modules for Niagara 4.13.2, from the Cochrane Tech Services portal, read Dec 2026): the Honeywell device manager's device interface (`honeywellDeviceManager-rt`, `BIHonDevice.getSupportedVendorIds`) returns the list `[17]` and no class in the package overrides it, and the Irm Bacnet Device Manager's learn (`HonBacnetDeviceLearn`) only adopts a discovered device whose Vendor_Identifier is in that list. Honeywell's private-transfer helper (`honBacnetHelper-rt`) also uses 17. So Optimizer Unitary / VAV and Spyder Model 5 / 7 report vendor ID 17: the tool could not learn them otherwise [VERIFIED, vendor tool code]. This does not cover classic Spyder (a different tool) or Niagara-based CIPer / Optimizer Advanced, which report what their Niagara BACnet module sets (36 and `Niagara4 Station` by default; see the README). The tool's model table (`DeviceModelEnum` and per-brand tables for WEBs, HBS, Centraline, Alerton, Trend, SBC) uses bare order codes (`RL1644ES24NM`, `RS0844MS24NM`, `VA75IB24NM`, `VA423B24N`, TC300/400/500/600 thermostats) with the brand prefix (WEB-, UN-, CLM...) added per brand; whether the Device object's Model_Name carries the prefix is still unread. The controller firmware images (`.ufw`, a zip of `.bin` files) are encrypted, so they show only a header (`NEW_HEADER`, version, `FCU_MSTP` / `VAVA_IP` and so on).
- **Optimizer Advanced station identity, from Honeywell's own software** (Optimizer Advanced Software Tool 1.10.15 / v4.13.2.1.10.5, Cochrane Tech Services portal): `honPlantControllerHMI-rt` (vendor Honeywell, 4.13.2.1.0.15) has `HonPlantControllerBacnetUtils.setBrandInformation`, which sets the station's Local Device Vendor_Name to `Honeywell` and Vendor_Identifier to **17**; it is called from the HMI commissioning job (`BCommissionHMIJob`). It does not touch Model_Name, so that stays Tridium's `Niagara4 Station`, with firmware and software from the BACnet module (`<build>` / `Tridium <build>`) [VERIFIED, vendor software]. An Optimizer Advanced therefore reports 17 / `Honeywell` after HMI commissioning and Tridium's 36 / `Tridium` before. The controller OS images (`.epkg` in the `.dist` files) are encrypted. Whether WEBs or Optimizer Supervisor builds do the same is not checked (their installers were not read); by default a Niagara station reports 36.
- **CIPer Model 30 station identity, from Honeywell's own package** (CIPer Model 30 Tool v4.11.0.1.2.380, Cochrane Tech Services, Dec 2026): the CIPer 30 is a Niagara 4.11 station on QNX (platform model `IPC`, dists `nre-core-honeywell-IPCQNX-arm`, `nre-config-honeywell-IPC` 4.11.0.142.18.1). Its module set ships Tridium's own `bacnet-rt` 4.11.0.142 (vendor `Tridium`), and none of Honeywell's modules (honeywellSylkDevice, honeywellFunctionBlocks, ipcBaseDriver, ipcCommBus, ipcProgrammingTool, honeywellVersionManager) references the BACnet Local Device or sets a vendor or model. Unlike the Optimizer Advanced, there is no brand-setting step, so a CIPer 30 should report Tridium's 36, `Tridium` and `Niagara4 Station` unless the integrator edits them [LIKELY 58: read from the package, not a live device]. Its data sheet and installation guide say BTL B-BC and print no vendor ID.
- **IRM FAQ (Honeywell's "FAQ VOL3b IRM CONTROLLERS" v3.22, via the same portal)** [VERIFIED as stated]:
  - Fail Detect on IRM software objects is off by default; when enabled, each object has a Fail Detect Time (default 300 s; classic Spyder used 60 s and five misses) and falls back to null, last good value or a fixed value, setting Status_Flags to fault. "Any point with a Fail Detect enabled MUST be periodically written": a one-off override from niagara-mcp on such a point will lapse to its fallback, so the JACE proxy needs a re-write tuning policy (README, Troubleshooting).
  - The IRM tuning policy defaults to COV; Niagara uses COV for the first 20 proxy points of a Spyder 5 and the first 50 of a Spyder 7, then polls. A WEBs 4.8 MS/TP COV bug can leave proxy points stale; the FAQ says to set COV false in the BACnet tuning policies on WEBs 4.8 and earlier.
  - Spyder 5 ships at instance 4194302 and the device ID is re-assigned every time it is added to a station; Max Master defaults to 127 and returns to the factory value on reset, and a Max Master below any real MAC on the trunk corrupts the bus. Original V1 Spyder 5 firmware could not live on a trunk with MACs above 32.
  - On a JACE without Honeywell's IRM modules (a non-Honeywell brand), Spyder 5 devices may not appear in the AX BACnet Device Manager; the HTML5 Bacnet Device Manager finds them.
- **IRM tool and controller firmware versions** (Cochrane Tech Services knowledge base (read Dec 2026 with Neil's login), "Honeywell Optimizer - IRM Program Version Summary", updated to July 2026) [VERIFIED as stated]. Controller firmware is a four-part dotted number:

  | IRM tool | Released | Niagara | Controller firmware |
  | --- | --- | --- | --- |
  | 5.3.12 | Jul 2026 | 4.15u1 | Optimizer Unitary and VAV 2.1.4.6 (adds Modbus RTU I/O expansion on the Unitary, up to 8 UIO) |
  | 5.1.24 | Dec 2025 | 4.15u1 | Optimizer Unitary 2.1.3.27, Optimizer VAV 2.1.3.28, Spyder Model 7 VAV 2.1.3.28 |
  | 5.0.5 | Aug 2025 | 4.15u1 (in the base Optimizer Supervisor download) | Optimizer Compact VAV, the new name for Spyder 5; tool numbering simplified |
  | 3.4.0.4 | Jun 2025 | 4.14, 4.10u8 | Optimizer VAV T1L, Unitary and Spyder 7 VAV 2.1.2.19; Spyder 5 2.0.4.25 |
  | 3.2.0.6 | Mar 2025 | 4.14, 4.13u2/3, 4.10u8 | Optimizer VAV IP/MSTP 2.0.8.32; Spyder 5 2.0.4.25 / 2.0.3.08 (adds Debug Mode) |
  | 2.11.0.7 | Sep 2024 | 4.13u2, 4.10u7/u8 | Unitary and VAV MSTP 2.0.8.32 (TR100 support) |
  | 2.10.0.4 | Apr 2024 | 4.13u2, 4.10u5 | Unitary 2.0.7.58; Spyder 5 2.0.4.15 / 2.0.3.08 (TR50, Honeywell BDM) |

  The article says a mismatched IRM tool and firmware causes failed downloads or learns, missing features, communication errors and "Password Mismatch", and that Honeywell will not escalate a case until they match. Which Device property carries these numbers is not stated; the IRM N4 PICS form (`2.0.x`) suggests Firmware_Revision [LIKELY]. "Optimizer Compact VAV" is a catalogue name; whether a Spyder 5 on new firmware changes its Model_Name is unknown.
- **Devices that need a periodic re-write** (same knowledge base, "Re-Write Policy Setup", Aug 2025): the TC500 thermostat, and other controllers depending on configuration, revert a commanded setpoint, occupancy or MSV to local or default after a timeout unless the value is re-sent; Honeywell recommends a dedicated Niagara tuning policy with Max Write Time 1 minute (30 s has been used for other devices) [VERIFIED as stated]. A niagara-mcp override on a JACE point that proxies such a device needs that policy on the JACE side; see Troubleshooting in the README.
- Optimizer Unitary service-button factory reset (31-00614-01 Rev 04-24, models UN-RS0844 and UN-RL1644): "The device instance will revert to its default of 4194302" and the device name reverts to the model name; MAC returns to Auto (0xFF), Max Master to 127, Max Info Frames to 10 [VERIFIED 5, documented]. So the factory Object_Name of an Optimizer Unitary is its model name (the sheet gives a placeholder, not the literal string), and two fresh units clash on 4194302 until each is added to a station. MS/TP units get a real instance when added to a Niagara station.
- Factory device instance 4194302 on Unitary, VAV and Spyder Model 5; Niagara assigns a real one when the device is added to a station [VERIFIED 5][6][9]. Tool guide: "each new IRM controller has assigned the factory device ID = 4194302" [VERIFIED 52]. A device sitting at 4194302 is likely an uncommissioned IRM controller [LIKELY: other vendors may use the same value].
- IRM Workbench device type: "Irm Bacnet Device" [VERIFIED 9].
- Newer IRM BTL listings: Unitary (UN-RS0844..., UN-RL1644..., UNI-RS0844TSB24NM, PC-RL1684MS(B)24NM) BTL-31122 and VAV (VAA-VA75I/M/T..., VAA-VA00..., WEB-VA..., CPO-VA..., CLMEVA...) BTL-31228, both FW 2.0.3.83, protocol rev 16, B-AAC, 2023 [VERIFIED 33][34].
- IRM N4 fingerprint: proprietary object types 512 DDC Command Object, 513 Output Reference, 514 Input Reference; property 1024 DDC_Command; Device property 1026 = Bootloader Version (8-char string) [VERIFIED 30].
- Classic (non-N4, RACL) IRM CPO-R/CLMER/AL-R/PCD7.LR fingerprint [VERIFIED 31]: proprietary object types 130 Analog Flag, 131 Binary Flag, 132 Parameter, 149 Input Terminal, 150-152 Binary/Analog/Multi-State Output Terminal, 153 Plant, 156 Sylk Wallmodule, 157 Sylk Terminal. Device properties 516 Proprietary Objects List, 520 MSTP Baudrate (R/W), 529 RACL cycle time, 567/568/569 MAC Id/Min/Max, 1012 Controller state, 1055 Commissioning Status (R/W), 1056 Application Version. Object properties 512 Plant reference, 1013 Flexlink, 1046-1048 master/slave; AI/AO 532 Tech Address, 533 Sensor Offset (R/W on AI), 1057 Characteristic. Use for detection, not naming.
- Older RACL IRM listing BTL-30107-1 (Dec 2015, FW 3.0.2, rev 12, B-AAC, DS-COV-B): CPO-RL1..RL8, CPO-RL7U, CPO-RS1..RS6, AL-RL2, AL-RS4, CLMERL2/6/8, CLMERS4/5, PCD7.LRL2, PCD7.LRS4/5, TR-RS4, TR-RS5 [VERIFIED 51]. IRM N4 models end in N (CPO-RL4N, CLMERL4N, WEB-RL6N); the older ones do not.
- Object instances: no published table fixes IRM instance numbers; names are set by the application in the tool [VERIFIED 30].
- IRM N4 PICS other limits [VERIFIED 30]: Object_Name max 40 chars, Description 132, DCC password 20. Object_Name writable only on the Device object. Device writable: Object_Name, Location, Description, Local_Time/Date, UTC_Offset, Max_Master, Max_Info_Frames. AV/BV/MSV/MSO writable: Present_Value and Out_Of_Service only (no Relinquish_Default on AV). AO/BO/MSO carry Priority_Array; AV/BV/MSV do not. Firmware_Revision 1.0.0.1; Application_Software_Version is the name "IRM Application".
- IRM N4 has no WritePropertyMultiple: BTL-30468 lists DS-WP-B but not DS-WPM-B; the 2023 Unitary and VAV listings do list it [VERIFIED 3][33][34]. Write one property at a time to IRM N4.
- Unitary BTL objects: Accumulator, AI, AO, AV, BI, BO, BV, Calendar, Device, File, MSO, MSV, Notification Class, Schedule; MS/TP 9600-76800, BACnet/IP and Foreign Device, UTF-8 [VERIFIED 33].

### PICS limits
| Product | Max_APDU | Segmentation | COV | Tag |
|---|---|---|---|---|
| Classic Spyder, firmware 1.00 era (rev 4) | 206 | None | None | [VERIFIED 7][8][14][51] |
| Spyder 2018 listings (PVB0000AS/PVB4022AS, rev 15) | Not in listing | Not in listing | DS-COV-B | [VERIFIED 46][47] |
| IRM N4 (PICS 2019, FW 1.0.0.1, rev 14) | Required, no value printed | Window 4, requests and responses | DS-COV-A, DS-COV-B | [VERIFIED 30][3] (BTL-30468 lists both; no COVP/COVU) |
| Unitary FW 2.0.3.83 | Not in listing | Not in listing | DS-COV-A/B; max 150 COV client subscriptions per controller | [VERIFIED 33][28] |
| VAV FW 2.0.3.83 | Not in listing | Not in listing | DS-COV-A/B | [VERIFIED 34] |
| CPO-R classic IRM (PICS 2022, FW RX_v3.2.7.b1, rev 12) | Not printed | Not supported | DS-COV-B | [VERIFIED 31] (2017 v6.0 lost its checkboxes [35]) |
| CPO-VAV2A Compact VAV (2012, rev 9) | Not printed | Not supported | DS-COV-B | [VERIFIED 36] |
| CP-VAV BTL-23850 (FW 2.5.1, rev 7, B-AAC) | n/a | n/a | DS-COV-B | [VERIFIED 37] |
| PEC8044-PB1-SO (2025, rev 15, B-AAC; not IRM) | 1476 | Neither line marked ([LIKELY] none) | DS-COV-B | [VERIFIED 38] |
| Optimizer Advanced Controller | Not stated | Not stated | Not stated; B-BC approval "in progress"; MS/TP up to 64 devices/channel, 9.6-115.2k | [VERIFIED 39] |
| WEB-8000 | - | Window 10 | DS-COV-A/B, COVU, COVP | [VERIFIED 17] |
- Not documented: Max APDU for IRM N4/Unitary/VAV, and segmentation for the 2.0.x firmware (only BTL listings found).
- Poller settings [UNVERIFIED]: on MS/TP assume 480; on IP read Max_APDU_Length_Accepted from the Device object at discovery. Treat IRM N4 segmentation (window 4) as supported but keep RPM batches modest.

### Supervisors
- WEB-8000 PICS: B-BC, protocol rev 7, segmentation TX/RX (window 10), BBMD, IP-to-MS/TP router, COV (DS-COV-A/B, DS-COVU-A/B, DS-COVP-B), no CreateObject/DeleteObject over BACnet [VERIFIED 17].
- Optimizer Advanced Controller (N-ADV-133-H / N-ADV-134-H): full Niagara 4 on Ubuntu Core, i.MX 8M Plus, BTL B-BC; marked discontinued [VERIFIED 12].

## Addressing and MS/TP

### Classic Spyder
- MAC 0-127 by DIP switch [VERIFIED 13].
- Baud 9600/19200/38400/76800 per PICS; datasheet also lists 115.2k (conflict) [VERIFIED 7][13]. Baud is set at the global controller [VERIFIED 13].
- 1/4 unit load; up to 40 per segment, fewer than 30 recommended [VERIFIED 13].
- No bias resistors in the Spyder: the JACE or router must bias the segment [VERIFIED 13].
- Wiring: Honeywell 3322/3251 cable, shield grounded at one end, 80-130 ohm terminators [VERIFIED 13].

### Stryker
- MAC 0-127 by DIP switch; avoid 0-3; 0 is the factory default - do not leave it there [VERIFIED 15].
- Baud 9.6-115.2 kbps [VERIFIED 15].

### IRM platform
| Item | Unitary UN-RS/RL [5] | VAV VAA-VA [6] | Spyder Model 5 [9] |
|---|---|---|---|
| Backbone | BACnet IP, MS/TP or T1L | IP or MS/TP | MS/TP |
| MAC | 1-126 (one place says 1-127), 7-pos DIP; avoid 1-3 | DIP | Factory MAC 0xFF; IDs from Id Range Min/Max in IrmConfig (Min MAC 1, Max MAC 32) [52] |
| Auto MAC | All DIP ON or all OFF | All DIP ON or all OFF | - |
| Max Master | 127 default | 126 | 32 on new factory controllers, extendable to 127 [52] |
| Baud | 9.6-76.8k, default 38400, auto-baud up to 4 min at power-up | default 38400 | 9600-76800, default 38400 |
| Other | IP: DHCP, falls back to 169.254.x.x | Modbus default 76800 8E1; factory reset puts Max Info Frames to 10 | Up to 64 devices per channel |
All [VERIFIED].
- EMEA IRM guide: up to 30 controllers per MS/TP channel (MAC up to 30), with limitations at 38400; master and slave controllers must run the same firmware, bootloader and application version [VERIFIED 2].
- 2024 Unitary SRB recommended maxima: 62 MS/TP devices per channel behind a supervisor router (WEB-8000, EAGLEHAWK or Optimizer Advanced Controller); 40 behind a JACE 8000/EAGLEHAWK controller; 40 IP/T1L devices in a ring, 100 in a daisy chain [VERIFIED 28].
- IRM Unitary/VAV BACnet/IP: UDP port is fixed at 47808; other ports cannot be configured [VERIFIED 28].
- Sub-buses: Sylk and Modbus RTU (client) on Unitary/VAV; MERLIN NX uses Modbus RTU for wall modules, I/O and VAV dampers and Sylk for TR40x/TR42x [VERIFIED 5][6][4].

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 59]: a classic Spyder answered Vendor_Name `Honeywell International Inc.`, Model_Name **`Spyder`** and Firmware_Revision `1.00 (build 7)`, which matches the model name in the Spyder Tool's code [57]; the vendor ID was not part of the telemetry. Also seen: `CP-IPC` (ComfortPoint Open plant controller, Firmware_Revision `CP-IPC 2.1.10`, Vendor_Name `Honeywell International Inc.`), and `XLWeb2` (XL Web II, `12-02-04`). The CP-IPC reports its own firmware string, not a Niagara build, while the CIPer Model 30 package (whose platform is also called `IPC`) runs Niagara 4.11; whatever hardware they share, their BACnet identities come from different software, so do not carry one over to the other. Neither has a product line; both match Honeywell by name.

## Programming workflow

### Classic Spyder (Spyder Tool, guide 31-00089-02) [VERIFIED 19]
1. Add the device under a BACnet (or LON) network.
2. Enter Engineering Mode.
3. Build the ControlProgram on the wiresheet from function blocks (Analog, Built-in, Control, Data incl. Priority Override, Logic, Math, Zone Arbitration, Pass Thru).
4. Add physical points and software points; on BACnet add Object Input/Setpoint objects.
5. Compile (offline OK, Engineering Mode only).
6. Download: Quick Download sends only setpoints, schedule, wall-module config and DST; anything else needs a Full Download. Up to 5 retries.
7. Learn Logic (upload): quick upload keeps layout if the app is in the library; otherwise full upload and the layout is lost.
- Limits: BACnet Spyder Micro 200 function blocks; BACnet Spyder Relay 200 (Lon Relay 300).
- Licensing: the "Spyder BACnet Programmable Feature" must be licensed in WEBpro/WEBStation, and the JACE must be a WEBs JACE unless the controller is `-ILC`, which works with any Niagara brand [VERIFIED 13].

### Stryker
- Configure with the WEBStation-AX VAV Configuration Wizard or the TR75 (Zio) wall module (password default 0000). No free programming [VERIFIED 15].

### IRM (honIrm modules) [VERIFIED 9][5][6]
1. Irm Bacnet Device Manager > New > "Irm Bacnet Device". Offline: enter name and serial number, match to the discovered device on site.
2. IRM Program contains Control Manager (author, memory, sync status, Modbus settings), Periodic Program and Event Program (wire sheets), On Board I/O (UIO blocks).
3. Drag BACnet points onto the wire sheet to make RefIn/RefOut blocks (device instance, object type, instance).
4. "Teach to Controller" to download (on demand or immediate); "Learn from Controller" to upload.
5. Firmware: select controller > Download Firmware > `IRMN4-IMG_Vxxxx.bin`.
- Limits: 344 KB application memory, 8 KB per folder, 36 folders (4 reserved), 100 or 150 blocks per folder (guide gives both), 2000 total. Keep usage under 70%, never over 80%.
- Other published limits: Spyder Model 5 32 folders x 100 FB, 2,000 total; Spyder Model 7 100 x 100, 6,000 total [VERIFIED 29]. 2024 IRM application (Unitary SRB): 100 folders, 100 FB per folder, 5,000 total [VERIFIED 28].
- Pinned or hidden slots are not saved to the controller.
- Practitioner view: Optimizer programming is "mostly live" in the IRM tool, but Sylk config changes still need a full download; live debugging is very slow; a Spyder-to-IRM conversion tool "works well" [LIKELY 22].

### Spyder to IRM migration (spyderToIrmNxMigrator-wb) [VERIFIED 29]
- Workbench > Tools > Spyder To IRM Nx Migrator; source can be a station, library, exported library or custom palette. WEBs-N4 only, AX not supported.
- LON Spyder must first be migrated to BACnet Spyder. The source must have no validation errors.
- Only control programs and their points migrate: no alarm or history extensions, enum names/defaults or counter inputs. Pulse-meter and momentary BIs become modulating inputs; 0-10 mA AOs become 4-20 mA; one schedule per TR75 wiresheet; "Last Day of Month" holidays dropped.
- Target defaults to the largest Model 5/7 hardware: reassign model and pins. The migrator does not check limits; exceeding them aborts the migration. Station passwords are not migrated.
- Air-flow-balancer points CfgKfactor, BalBoxZeroOffset, BalKFactorOffset are created; fix their units after migration.
- Not documented: whether BACnet object names and instances are preserved.
- EMEA (CentraLine/Honeywell GmbH IRM Migration Tool): BACnet Spyder only; no AX backups (move AX to CentraLine N4 first); upgrade N4.1-4.7 stations to N4.8 first, output is "IRM compatible version 4.8"; COV of Sylk IO is not migrated [VERIFIED 45].

### Standard application point names
**Classic Spyder mandatory objects** (Table 59; in every BACnet Spyder, not part of the app) [VERIFIED 19]:
| Object | ID | Object | ID |
|---|---|---|---|
| HardwareID | AV:0 | AlrmStatus (spelled "Alrm") | AV:22 |
| BrandModel | AV:1 | AlarmH | AV:23 |
| VersionReflash | AV:2 | ConfigErrorID | AV:24 |
| VersionMajor | AV:3 | ConfigErrorNature | AV:25 |
| VersionMinor | AV:4 | ConfigErrorRecord | AV:26 |
| InUse | AV:5 | WMCommErrorDeviceAddr | AV:27 |
| Error0 ... Error15 | AV:6 ... AV:21 | WMCommErrorFileID | AV:28 |
| | | UniqueID0 ... UniqueID5 | AV:29 ... AV:34 |
- Meanings are inferred from the names [UNVERIFIED]. Table 58 also lists fixed AVs DebugIndex0-13 and Debug0-13, instances not given [VERIFIED 19].
- Spyder Library: Honeywell ships "a default library", but no Honeywell VAV or unitary app names or point lists are published [VERIFIED 19]. App point names are whatever the programmer used; fall back to name heuristics.

**IRM templates**
- Unitary: shipped template IRMN_H_0003 v1.0.0.11, variants TR40/TR42 wired wall module and Modbus TR80; FCU/unitary app (heat, cool, DX, 3-speed or variable fan, 6-way valve, ceiling heat/cool, fresh-air damper with CO2) [VERIFIED 28].
- Spyder Model 5: demo app IRMN_H_0001_Ver_1.0.1.5; honIrmAppl palette = standard FCU app [VERIFIED 9].
- VAV (VAA-VA, Spyder 5 VAV): no published standard app or point list. Not documented.

**IRM published names** (instances not published unless shown):
| Name | Type / ID | Meaning | Tag |
|---|---|---|---|
| EffRmTemp, EffRmHum, EffRmCO2 | BacnetNumericInput | Effective room temp / humidity / CO2 | [VERIFIED 28] |
| `Hw...` prefix | BacnetNumericInput | Hard-wired sensor inputs; EventDetection on only if wired | [VERIFIED 28] |
| `Ext...` prefix | BacnetEnumValue | Values written by a plant/supervisory controller; FailDetect on only if actually fed | [VERIFIED 28] |
| `Cfg...` prefix, e.g. Cfg0107_ApplHvacMdBits_Clg02_DX | BacnetBooleanValue | Config parameter (DX-cooling mode bit) | [VERIFIED 28] |
| EffWindow | MSV:8 (example) | Effective window contact | [VERIFIED 9] |
| EffOccMd | MSV:13 (example) | Effective occupancy mode | [VERIFIED 9] |
| ExtWmRmTemp | AV | Room temp from an external BACnet wall module | [VERIFIED 9] |
| FanStage | MSO | Staged fan status (slow/medium/high) | [VERIFIED 9] |
- EMEA IRM FCU names (RmTemp, RmTempEffSp, OccMd, ...) are under Diagnostics [VERIFIED 2].
- Prefix grammar for tagging [UNVERIFIED as a rule]: `Eff` effective/arbitrated, `Ext` network input, `Hw` hardware input, `Cfg` config, `...Sp` setpoint, `...Ctl` output command, `...Md` mode. US Optimizer Unitary and EMEA IRM FCU being one app family is [LIKELY].

**Alerton standard VAV apps** (vendor 18; often on Honeywell jobs). Balancing objects from the Connect Mobile guide; property labels, not Object_Name strings [VERIFIED 32]: Airflow AI:10, Damper Position AV:9, Drive Time AV:64, Reheat/Fan Setpoint AV:66, Max/Min Setpoint AV:67/68, Heating Valve Cmd AV:172, Fan Speed Cmd AV:174, Box Size AV:250, Velocity Cutoff % AV:251, K-Factor AV:252, Force to Min/Reheat/Max Setpoint BV:9/10/11, Force Damper Close/Open BV:12/13, Lock Damper BV:16, Fan Command BV:193.

## Tools and files
| Tool / file | What it is |
|---|---|
| `HONEYWELLSPYDERTOOL` palette | Classic Spyder tool, must be licensed [VERIFIED 19] |
| Spyder Library | Sidebar (Windows > Side Bars > Spyder Library); default `<Drive>:\Honeywell\WEBStation-N4-x.x.xx.x\lib`; folders Device(s), Application(s), SBus_WM_Config(s); export/import supported; saving an app saves its PX files [VERIFIED 19] |
| `.bog` | Custom NV types export; the library is `.bog`-based [VERIFIED 19] |
| AX to N4 library migration | Add `libbog` to `BogMigrator.extensions` in `migrator.properties`, run `n4mig -allowNonDist`; N4 4.2.36.34+, from AX 3.8.x [VERIFIED 19] |
| XIF | LON only, goes to the WEBStation-N4 XIF folder [VERIFIED 19] |
| Spyder AX guide 63-2662 | Listed in search, not read [20] |
| `honIrmAppl`, `honIrmConfig` (rt/wb), `honIrmControl` | IRM modules, each `.jar` with a `.sig`; palettes honIrmControl and honIrmAppl (standard FCU app) [VERIFIED 9] |
| `EaglehawkNX.ntpl` | IRM station template [VERIFIED 9] |
| `IRMN4-IMG_V*.bin` | IRM firmware image [VERIFIED 9] |
| WEBStation-AX VAV Configuration Wizard, TR75 Zio | Stryker configuration [VERIFIED 15] |
| RoomUp app, RoomUp Monitor, COACH NX / ARENA NX, CARE, BACnetDeviceParameters | EMEA IRM tools [VERIFIED 2] |
| Honeywell Connect Mobile (BLE) | VAV balancing on IRM VAV [VERIFIED 6] |
- Not documented: a CSV/Excel point-list export in the Spyder Tool (use Niagara's generic table export - [UNVERIFIED] for Spyder); a standalone IRM program file format (programs live in the station `.bog` - [UNVERIFIED]); the Spyder library file extension.
- Spyder Object Configuration view (Name, Type, Category, Object Instance, Update Rate, Send Heartbeat) is the closest thing to a point list [VERIFIED 19].
- Tool build numbers are issued per Niagara version: they begin with it (`4.10.0...`, `4.11.0...`, `IRM_Tools_V_4.13.2...`) [VERIFIED 28][43][44]. Older numbering, e.g. Spyder Tool 7.2.10 and Stryker Tool 5.0.31 for N4 4.3 [LIKELY 27, distributor announcement]. Honeywell Workbench trails Vykon releases by 6-8 months [LIKELY 23, one practitioner].

### Compatibility and versions
| Release | Tool / firmware builds | Rule | Tag |
|---|---|---|---|
| WEBs-N4 4.8.0.110.5 (Jan 2020) | Spyder Model 5 Tool 1.1.0.9; honIrmConfig 1.1.0.9; honIrmAppl 1.0.1.6; honIrmControl 1.0.0.0 | First WEBs release supporting Spyder Model 5 | [VERIFIED 40] |
| WEBs-N4 4.9.0.198 (Sept 2020) | Spyder Model 5 Tool 4.9.0.2.2.0.5 (all honIrm*) | CIPer Model 30/50 listed as NOT compatible; Spyder/Stryker tools stayed at 4.8 builds | [VERIFIED 41] |
| Spyder Model 5 maintenance | FW V2.0.1.12, WEBStation-N4 tool V2.2.0.21 | "Compatible with WEBStation-N4.9 and 4.9u1" | [VERIFIED 42, distributor tech tip] |
| WEBs-N4 4.10.0.154 (2021) | Spyder Tool 4.10.0.8.3.40; Stryker Tool 4.10.0.6.0.40; Spyder Model 5 Tool 4.10.0.2.2.0.24 | | [VERIFIED 43] |
| WEBs-N4 4.11.0.142 (2022) | Spyder Tool 4.11.0.9.4.50; Stryker 4.11.0.6.0.44; Spyder Model 5 Tool 4.11.0.2.2.2.38; airFlowBalancer 4.11.0.11 | | [VERIFIED 44] |
| Unitary Q2-2024 SRB | Tools V2.11.0.7; FW V2.0.8.32 (`NC_Unitary_V2.0.8.32.ufw`); template IRMN_H_0003 1.0.0.11; bootloader 1.9.2.1; BLE FW 0.0.0.8; FB library IRMN_FB_Ver_2.0.0.0; BMS Startup/Point Check-out 1.1.0 | Package per Niagara: `IRM_Tools_V_4.13.2.2.11.0.7` for N4.13.2, `IRM_Tools_V_4.10.7.2.11.0.7` for N4.10.7; compatible with Optimizer Supervisor 4.10.7.42.1 and 4.13.2.18, Advanced Plant Controller 4.10.7.42.0.7 | [VERIFIED 28] |
| Spyder Model 5 Engineering Tool guide | Spyder5_Tool_1.0.0.37; FW `IRMN4-IMG_V0.0.7.1.bin` | Needs "WEBStation N4.4.94.xx and higher" (as printed) | [VERIFIED 9] |
- Newer IRM tools on a higher Niagara are backward compatible: the SRB says the latest tool release "will be backward-compatible with the older tools", and a station can move to a newer Niagara (licence permitting) and keep its data [VERIFIED 28].
- Naming convention, not a "must match exactly" rule: the tool build prefix is the Niagara version it was built for (`4.10.0.…`, `4.11.0.…`, `IRM_Tools_V_4.13.2.…`); pick the package for your Workbench version [VERIFIED 28, 40-44].
- Spyder Tool and Stryker Tool do not support the HTML5 HX web profile; use the WB web profile [VERIFIED 40][43][44].
- Not documented: IRM Tools packages for Niagara 4.14/4.15, or for the VAV controller.

## Priorities and overrides
- Classic Spyder: outputs have a 16-level Priority Override block; each logic command gets a programmer-chosen "Logic Command Priority" 1-16, and the guide says a binding's priority "should be different" from the one the logic drives. "Set Outputs to Auto" nulls priority 8. Quick upload also pulls Relinquish_Default for AO/BO [VERIFIED 19]. So the slot the program writes at differs per job: read the priority array before choosing one.
- IRM: bulk balancing and manual overrides write priority 8 [VERIFIED 2].
- IRM N4 AV/BV/MSV/MSO: only Present_Value and Out_Of_Service are writable over BACnet; Relinquish_Default on AV is not [VERIFIED 30].
- **Which objects have a priority array:** Spyder (PICS v17) AO/BO only; IRM N4 AO/BO/MSO only. AV/BV (and IRM MSV) have no Priority_Array, so a write there is a plain write: it cannot be released, and the program or the next writer simply overwrites it [VERIFIED 7][30]. Not checked for the 2018 Spyder firmware or Unitary/VAV 2.0.x: read the object.
- EMEA Spyder-to-IRM migration: physical output priority comes from "Bacnet Object Advanced Settings", else default priority 12 [VERIFIED 45]. Check migrated outputs before assuming where logic writes.
- Stryker: setpoint arbitration SetpointOvrIn > SetpointIn > SetpointOffsetIn > wall module; SetpointOvrIn is reserved for a workstation or network tool [VERIFIED 15].
- For niagara-mcp (writes at priority 8 by default): priority 8 is Honeywell's own manual/operator slot on both Spyder and IRM [VERIFIED 2][19]. A niagara-mcp write can be wiped by "Set Outputs to Auto" or overwritten by a balancing/manual override, and vice versa. Warn the tech. Using 9-10 instead is our recommendation, not a Honeywell rule; check the priority array first, because Spyder logic may already sit on any level.
- Writable over BACnet on Spyder: AO/BO Present_Value and Relinquish_Default (Priority_Array read-only); AV/BV Present_Value, with no priority array or relinquish default [VERIFIED 7].

## Diagnostics

### Classic Spyder
- No CPU, memory or comm diagnostic objects in the PICS [VERIFIED 7][8]. Device health = Device object status plus the Program object [UNVERIFIED].
- Fail Detect: a BACnet input alarms after 5 consecutive missed updates [VERIFIED 19]. Update Rate/Send Heartbeat default 60 s (0-3600); heartbeat timeout = value x 5 [VERIFIED 19].
- Resource Usage and Error View in the Spyder Tool [VERIFIED 19].
- Candidate BACnet health points from the mandatory set: Error0-15 (AV:6-21), AlrmStatus AV:22, AlarmH AV:23, ConfigErrorID/Nature/Record AV:24-26, WMCommError* AV:27-28 [names VERIFIED 19; use as health set UNVERIFIED]. Version from VersionMajor/Minor/Reflash AV:2-4.

### Stryker
- AV_AlarmStatus, AV_AlarmH, AV_Error0..15, AV_AlarmInh0..15 (names only, no instance numbers published) [VERIFIED 15].

### IRM Unitary status LED [VERIFIED 5]
| LED | Meaning |
|---|---|
| Green solid | Normal |
| Green blink 200 ms | Firmware download |
| Green blink 2 s | Auto MAC |
| Yellow | No valid MAC |
| Red solid | Sensor or short-circuit fault |
| Red blink 200 ms | Communication error |
| Red/green/yellow cycling | No application |
- MS/TP, Modbus and T1L LEDs are also documented [VERIFIED 5]. Control Manager shows memory use and sync status [VERIFIED 9]. VAV troubleshooting: IRM Program > On Board IO, check the UIO block OutCase status [VERIFIED 6].
- No BACnet-exposed IRM N4 diagnostic objects found; Device property 1026 gives the bootloader version [VERIFIED 30]. Classic CPO-R exposes Device properties 1012 Controller state, 1055 Commissioning Status, 1056 Application Version and 520 MS/TP baud [VERIFIED 31].
- Unitary: max 150 COV client subscriptions per controller [VERIFIED 28]. After a full teach the Service LED may flash yellow (comm error) because of template FailDetect/EventDetection defaults: turn EventDetection on `Hw` points only if wired, FailDetect on `Ext` points only if fed by the plant controller [VERIFIED 28].
- EMEA IRM status objects: CtrlMd, CtrlSpEffMd, BypRemTim, AirFlow, DripPan, Cond, and `*_Dsp_Prty` output-cause objects [VERIFIED 2].
- IRM standard FCU app names (useful for tagging): RmTemp, RmTempEffSp, OccClgSp 23 C, OccHtgSp 21 C, StbyClgSp 25, StbyHtgSp 19, UnOccClgSp 28, UnOccHtgSp 16, OccSch (1=Unocc, 2=Stby, 3=Occ), OccMd, FCUFanStgCmd, FCUClgCtl, FCUHtgCtl and others [VERIFIED 2].

### Supervisors
- Standard Niagara station diagnostics, not BACnet; see the Tridium guide.

## Web and other APIs
- Classic Spyder: BACnet MS/TP only (LonTalk on PUL/PVL). No other API [VERIFIED 7][13].
- IRM Unitary/VAV: Modbus RTU client only (reads meters/I/O); it is not a Modbus server, so you cannot poll it over Modbus. BLE for Honeywell Connect Mobile [VERIFIED 5][6].
- Optimizer Advanced Controller: Fox/Fox-S, Niagara drivers, Azure IoT remote device management; each RS-485 port runs Panel Bus, MS/TP, Modbus or M-Bus [VERIFIED 12].
- Supervisors: Niagara web services (oBIX etc.); see the Tridium guide.
- Honeywell API Market Place (Forge) is linked from the product site; nothing ties it to these controllers [LIKELY 21].

## Commissioning checklist
1. Identify the family: model string PUB/PVB (also CP-UB/VB, CLLY, CLB) = classic Spyder, CVB...-VAV1 = Stryker, UN-/UNI-/PC-RL/VAA-/WEB-VA/RL/RS or instance 4194302 = IRM [VERIFIED 13][15][3][5][33][34]. Spyder Model 5 and Model 7 are IRM-style, not classic Spyder [VERIFIED 9 for Model 5; LIKELY 29 for Model 7].
2. Classic Spyder: confirm the JACE/Workbench is WEBs-branded with the Spyder feature licensed, or that the controller is `-ILC` [VERIFIED 13].
3. Match tool build to WEBs N4 version before starting (Spyder/Stryker tools are version-tied) [LIKELY 27][VERIFIED 40][43][44]; for IRM Unitary use the `IRM_Tools_V_<Niagara version>...` package for your Niagara build [VERIFIED 28]. In the IRM tool, pick the exact controller model before a firmware download; the tool does not block the wrong firmware [VERIFIED 28].
4. Wire MS/TP with 3322/3251 cable, shield grounded one end, 80-130 ohm terminators; make sure the JACE or router biases a Spyder segment. Keep Spyder segments under 30 devices [VERIFIED 13].
5. Set MAC: Spyder 0-127; Stryker off 0 and off 0-3; IRM avoid 1-3, or use Auto MAC (all DIP ON or OFF) [VERIFIED 13][15][5].
6. IRM: allow up to 4 minutes after power-up for auto-baud before deciding a device is dead [VERIFIED 5].
7. Add each device to the station so Niagara assigns a device instance; anything still at 4194302 is not done [VERIFIED 5][9]. IRM on BACnet/IP: keep the network on UDP 47808 [VERIFIED 28].
8. EMEA IRM master/slave pairs: confirm same firmware, bootloader and application version [VERIFIED 2].
9. Program: Spyder - compile, Full Download for logic changes; IRM - Teach to Controller; keep IRM memory under 70% [VERIFIED 19][9].
10. IRM VAV: keep pickup tubing 3 ft (1 m) or less; power the box 1 hour before zero calibration [VERIFIED 6].
11. Stryker: configure with the VAV Configuration Wizard or a TR75 (wall-module password default 0000) [VERIFIED 15].
12. Poll classic Spyders on 1.00-era firmware (no COV); on newer firmware (protocol rev 15) test a real COV subscription before relying on it [VERIFIED 7][46][47]. Keep ReadPropertyMultiple requests small (APDU 206, no segmentation on firmware 1.00) [VERIFIED 7].
13. Before leaving, release the priority-8 overrides you set on outputs (AO/BO, and MSO on IRM): only those have a priority array [VERIFIED 7][30]. A value you wrote to an AV/BV/MSV has no slot to release: write the wanted value back or let the program overwrite it. Check Relinquish_Default on outputs (quick upload pulls it on Spyder AO/BO) [VERIFIED 19]. Keep the app in the Spyder Library: Learn Logic does pull a program back, but the layout is lost unless the app is in the library [VERIFIED 19; LIKELY 25].

## Known problems
- Point timeouts and high JACE CPU after adding Honeywell controllers (JACE 8000 with 78 controllers) -> poster suspected the new Honeywell controllers [LIKELY 24] -> cut poll load and keep Spyder RPMs small (APDU 206; no COV on 1.00-era firmware) [VERIFIED 7]; the fix itself is [UNVERIFIED].
- RPM errors or empty reads on Spyder -> no segmentation, Max APDU 206 (firmware 1.00 PICS) -> split requests [VERIFIED 7].
- Values not updating via COV on Spyder -> no COV on 1.00-era firmware (rev 4); the 2018 listings (rev 15) list DS-COV-B -> check the protocol revision, test a subscription, poll if in doubt [VERIFIED 7][46][47].
- Override on an AV/BV/MSV will not release -> those objects have no priority array on Spyder and IRM N4 -> write the wanted value back; only AO/BO (and IRM MSO) can be released [VERIFIED 7][30].
- WritePropertyMultiple rejected by an IRM N4 controller -> service not supported (no DS-WPM-B) -> write one property at a time [VERIFIED 3].
- Cannot rename Spyder objects over BACnet -> Object_Name read-only except on Device -> rename in Spyder Tool, then "Fetch Object Names" [VERIFIED 7][19].
- Spyder program upload comes back with blocks stacked -> app not in library, full Learn Logic loses layout -> keep apps in the Spyder Library. Learn Logic works (one practitioner: "you can pull a program"); the cost is the lost layout [VERIFIED 19; LIKELY 25].
- Old Spyder BACnet firmware restarts cycled outputs, floating actuators resynced -> firmware bug acknowledged by Honeywell (2013 update, shipped in re-flash tool v2.5: controllers "may restart") [VERIFIED 26, trade-site repost] -> update firmware. One anonymous commenter blames supply sag below ~19 V [UNVERIFIED, single source]; checking the 24 VAC supply costs nothing.
- Spyder will not run Honeywell logic on a non-Honeywell JACE -> not licensed -> use `-ILC` models or WEBs JACE [VERIFIED 13].
- Stryker on MAC 0 -> factory default left in place -> set a MAC outside 0-3 [VERIFIED 15].
- IRM device shows yellow LED -> no valid MAC -> set DIP or use Auto MAC [VERIFIED 5].
- IRM device at instance 4194302 / duplicate instances -> not yet added to a station, or factory reset (VAV reverts to 4194302) -> add it in Irm Bacnet Device Manager [VERIFIED 5][6].
- IRM wire-sheet values stale after a power failure -> normal refresh lag of 3-5 min -> wait before troubleshooting [VERIFIED 9].
- IRM settings missing after Teach -> pinned or hidden slots are not saved to the controller [VERIFIED 9].
- Sylk changes on Optimizer not taking effect live -> Sylk config needs a full download [LIKELY 22].
- Optimizer short of I/O -> no expansion modules; people use iSMA Modbus IO or CIPer50 [LIKELY 22, two commenters]. That Honeywell may licence-block third-party I/O is one commenter's claim [UNVERIFIED].
- Conflicting specs: Spyder 115.2k (datasheet vs PICS), IRM MAC 1-126 vs 1-127, IRM blocks per folder 100 vs 150 -> doc conflicts -> use the conservative value [VERIFIED 7][13][5][9].
- MERLIN NX, CPO large room controller, Optimizer Advanced Controller, classic Spyder BACnet VAV (PVB) and Spyder Model 5 are marked discontinued on Honeywell sites [VERIFIED 4][12][16][49]. Plan replacements; Spyder Model 7 is the current Spyder.
- IRM tool lets you download the wrong firmware -> open issue BTOOLS-19529, tool does not block unsupported firmware -> select the correct model first [VERIFIED 28].
- Unitary unreachable after firmware v2.0.7.57 -> v2.0.7.58 -> GBCG-51712 -> power-cycle the controller [VERIFIED 28].
- Unitary sync status changes after upgrading to v2.0.7.56 -> BTOOLS-19950 (open) -> no fix published [VERIFIED 28].
- Unitary Service LED flashes yellow after a full teach -> template FailDetect/EventDetection defaults -> fix per point type (Hw/Ext) [VERIFIED 28]. Also open in the same SRB: software-watchdog reset during full teach, reboot under heavy broadcast traffic [VERIFIED 28].
- IRM Unitary/VAV not found on BACnet/IP -> network not on UDP 47808, which is fixed -> use 47808 [VERIFIED 28].
- Spyder/Stryker tool views broken in the browser -> HTML5 HX profile not supported -> use the WB web profile [VERIFIED 40][43][44].
- CIPer Model 30/50 problems on WEBs-N4 4.9.0.198 -> listed as not compatible in that release [VERIFIED 41].
- Spyder to IRM migration aborts -> migrator does not check Model 5/7 limits, or source has validation errors, or it is a LON Spyder -> fix errors, convert LON to BACnet Spyder, split the app [VERIFIED 29]. After migration: re-enter station passwords, re-add alarm/history extensions, fix airflow-balancer units [VERIFIED 29].
- WEB-8000 upgrade from N4.8 to 4.9+ -> 64-bit Workbench and QNX 6.5 -> 7.0 give a new host ID (move the licence) and delete `/var/slog`; unsigned modules stop the station starting -> sign all modules, do not use "Upgrade All Out of Date", passphrase 10+ chars with upper, lower and digit. A clean-dist restore to N4.9U1 or N4.1 erases stations and modules [VERIFIED 41][43][44].

## Sources
1. ASHRAE/BACnet assigned vendor IDs: https://bacnet.org/assigned-vendor-ids/
2. Honeywell GmbH, IRM Application Guide EN2Z-1015GE51 R0818: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/centraline-de/hbt-bms-en2z1015-ge51r0818.pdf
3. BTL Listing 30468 "IRM N4": https://www.bacnetinternational.net/btl/listings/honeywell%20international/BTL_Listing_30468_HoneywellI_IRMN4.pdf
4. Honeywell MERLIN NX room controller: https://buildings.honeywell.com/gb/en/products/by-category/control-panels/building-controls/zone-and-unitary-controllers/merlin-nx-room-controller
5. Honeywell Unitary Controller Installation Instructions 31-00614-01: https://www.cochranesupply.com/media/assets/product/documents/Honeywell/unitarycontroller-installationinstructions.pdf (also https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/installation-guides/Honeywell-Optimizer-Unitary-Controller-Installation-Instructions-31-00614.pdf)
6. Honeywell VAV Controller Installation Instructions 31-00725-01: https://cochranesupply.com/media/assets/product/documents/Honeywell/VAVinstallsheet.pdf
7. Spyder BACnet PICS v17: https://www.bacnetinternational.net/catalog/manu/honeywell%20international/SpyderBACnetPICS_v17.pdf
8. Spyder Micro BACnet PICS: https://www.bacnetinternational.net/catalog/manu/honeywell%20international/SpyderMacroBACnet_PICS_15-Mar-2016.pdf
9. Spyder Model 5 Engineering Tool User Guide 31-00282ES-01: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/31-00282ES.pdf
10. Eventbrite, Honeywell IRM Certification (TRN-IRM-ASD): https://www.eventbrite.com/e/honeywell-irm-certification-trn-irm-asd-tickets-1975612922433
11. Broudy Precision Tech Center, Honeywell IRM Tool events (snippets only): https://www.bptechcenter.com/events/technical-services-office-hours-honeywell-irm-tool-optimizer-4-14-4-04-10-25
12. Honeywell Optimizer Advanced Controller: https://buildings.honeywell.com/us/en/products/by-category/building-management/controllers/plant-and-integration-controllers/honeywell-optimizer-advanced-controller
13. Spyder BACnet Programmable Controllers datasheet 63-1328-08: https://www.cochranesupply.com/media/assets/product/documents/Honeywell/Spyder%20BACnet%20Programmable%20Controllers.pdf
14. BTL Listing 25150 Spyder: https://www.bacnetinternational.net/btl/listings/honeywell%20international/BTL_Listing_25150_Honeywell_Spyder.pdf
15. Stryker BACnet VAV System Engineering Guide 31-00105-01: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/reference-guides/31-00105.pdf
16. ComfortPoint Large Open Room Controller: https://buildings.honeywell.com/us/en/products/by-category/control-panels/building-controls/zone-and-unitary-controllers/comfortpoint-large-open-room-controller
17. Honeywell WEB-8000 PICS: https://www.bacnetinternational.net/catalog/manu/honeywell%20international/48751328_Honewell_%20WEB-8000_%20PICS.pdf
18. Optimizer Suite Architecture brochure: https://buildings.honeywell.com/content/dam/hbtbt/en/documents/downloads/BMS-FY-OptimizerSuiteArch-01-00350-r2.pdf
19. Spyder Tool for WEBs-N4 User Guide 31-00089-02: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/31-00089.pdf
20. Spyder User Guide for AX 63-2662-01 (listed, not read): https://s3.amazonaws.com/smartsupport/media/1173/165561/original/Spyder-Tool-User-Guide-for-AX-Mar-2015----63-2662-1.pdf
21. Honeywell remote room controllers category page: https://buildings.honeywell.com/ca/en/products/by-category/building-management/controllers/remote-room-controllers
22. r/BuildingAutomation "Honeywell Optimizers" (mirror): https://redlib.cypherpunktools.com/r/BuildingAutomation/comments/1k54jx6/honeywell_optimizers/
23. r/BuildingAutomation "What are your thoughts and opinions on Honeywell" (mirror): https://r.darklab.sh/r/BuildingAutomation/comments/1fuqglx/what_are_your_thoughts_and_opinions_on_honeywell
24. r/BuildingAutomation front-page snapshots (titles/summaries only): https://reddit.zackpollard.pro/r/BuildingAutomation
25. controls.fail "New guy" (Spyder learn logic/upload): https://controls.fail/viewtopic.php?p=481
26. ControlTrends, Honeywell Firmware Update for Spyder BACnet: https://controltrends.org/hvac-smart-building-controls/by-vendor/honeywell-post-by-vendor/honeywell-bacnet-spyder/08/honeywell-firmware-update-for-spyder-bacnet/
27. Cochrane Tech Services, WEBs/Spyder/Stryker tool updates: https://support.cochranetechservices.com/en/announcements/article/software-updates-honeywell-webs-3-8u2-and-4-3-4-3-spyder-and-stryker-tools
28. Honeywell Optimizer Unitary Controller SRB "Updated Firmware and IRM Niagara Tools", June 28 2024: https://sbc-support.com/uploads/tx_srcproducts/Honeywell_Unitary_Controller_24V_and_230V_Release_SRB_0624_SBC.pdf
29. Spyder Model 5 and Spyder Model 7 Migration Guide 31-00363-01 Rev 05-22: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/reference-guides/hbt-bms-SpyderModel5andSpyderModel7-MigrationGuide-31-00363.pdf
30. IRM N4 PICS (25-Mar-2019): https://www.bacnetinternational.net/catalog/manu/honeywell%20international/IRM-N4-PICS.pdf
31. Honeywell ComfortPoint Open IRM Controller PICS (Aug 2022): https://www.bacnetinternational.net/catalog/manu/honeywell%20international/CPO-R_PICS.pdf
32. Honeywell Connect Mobile App Quick Start Guide 31-00839 (manuals.plus copy): https://manuals.plus/m/ba74c1462493df988532d4be438ea929559a4da394a5dcbeffd98da6e68ed681
33. BTL Listing 31122 Honeywell Unitary Controller: https://www.bacnetinternational.net/btl/listings/honeywell international/BTL_Listing_31122_HoneywellI_UnitaryController.pdf
34. BTL Listing 31228 Honeywell VAV Controller: https://bacnetinternational.net/btl/listings/honeywell international/BTL_Listing_31228_HoneywellI_VAVController.pdf
35. ComfortPoint Open IRM Controller PICS v6.0 (July 2017): https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/reference-guides/bms-from-hco-030923/hbt-bms-en0b0748-ge51r0717.pdf
36. CPO-VAV2A PICS (Apr 2012): https://www.bacnetinternational.net/catalog/manu/honeywell international/CPO_VAV2A_PICS.pdf
37. BTL Listing 23850 CP-VAV: https://www.bacnetinternational.net/btl/listings/honeywell international/BTL_Listing_23850_HNW_CP-VAV.pdf
38. Honeywell PICS, PEC8044-PB1-SO (July 14 2025): https://www.bacnetinternational.net/catalog/manu/honeywell%20international/PICS.pdf
39. Optimizer Advanced Controller datasheet 31-00631-01 Rev 07-23: https://www.cochranesupply.com/media/assets/product/documents/Honeywell/OptimizerController_datasheet.pdf
40. Honeywell WEBs-N4 4.8.0.110.5 Software Release Bulletin (Jan 2020): https://hbtmkto.honeywell.com/rs/127-UCB-316/images/4.8.0.110.5%20Software%20Release%20Bulletin.pdf
41. Honeywell WEBs-N4 4.9.0.198 Software Release Bulletin (Sept 2020): https://hbtmkto.honeywell.com/rs/127-UCB-316/images/Honeywell_WEBs-N4_SRB.pdf
42. Jackson Control tech tip, Spyder Model 5 Maintenance Release (2021-05-19): https://www.jacksoncontrol.com/technical-tips/2021/5/19/spyder-model-5-maintenance-release-96a4t
43. Honeywell WEBs-N4 4.10.0.154 SRB (Rev 07-2021): https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/notices-and-notifications/product-bulletins/hbt-bms-Honeywell-WEBs-N4-Software-Release-Bulletin-N4-10-0-154.pdf
44. Honeywell WEBs-N4 4.11.0.142 SRB (Rev 05-2022): https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/notices-and-notifications/product-bulletins/hbt-bms-WEBs-N4-11-SoftwareReleaseBulletin.pdf
45. Honeywell GmbH IRM Migration Tool Migration Guide EN2Z-1061GE51 R0221 / 31-00333-02: https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/bms-from-hco-030923/hbt-bms-en2z1061-ge51r0221.pdf
46. BTL Listing 31243 Honeywell Spyder (tested 15 Aug 2018): https://www.bacnetinternational.net/btl/listings/honeywell international/BTL_Listing_31243_Honeywell_Spyder.pdf
47. BTL Listing 30327 Honeywell Spyder (tested 15 Aug 2018): https://www.bacnetinternational.net/btl/listings/honeywell international/BTL_Listing_30327_Honeywell_Spyder.pdf
48. Honeywell EBI R430 PICS: https://www.bacnetinternational.net/catalog/manu/honeywell international/EBI_PICS.pdf
49. Honeywell US product pages for Spyder BACnet VAV, Spyder Model 5 and Spyder Model 7 VAV (read in round 4; URLs not recorded): https://buildings.honeywell.com/us/en
50. Honeywell TC500A BACnet Integration Guide 31-00478-06 (first part read only): https://prod-edam.honeywell.com/content/dam/honeywell-edam/hbt/en-us/documents/manuals-and-guides/user-manuals/hon-ba-bms-TC500A-BACnet-Integration-Guide-31-00478-06.pdf
51. BTL Listing 24379 Spyder Micro (Dec 2011) and BTL Listing 30107-1 ComfortPoint Open IRM (Dec 2015), BACnet International listings (read in round 4; URLs not recorded): https://www.bacnetinternational.net/btl/
52. Spyder Model 5 Engineering Tool guide, Cochrane Supply copy: https://www.cochranesupply.com/media/assets/product/documents/Honeywell/SPyder5%20Engineering%20Tool.pdf
53. Honeywell Programmable Enhanced BACnet IP Controller PICS, 5 Nov 2020: https://www.bacnetinternational.net/catalog/manu/honeywell international/BACnet_PICS.pdf
54. CHUV directive annex 3 (ComfortPoint Open CP-VAV / CP-SPC PICS): https://www.chuv.ch/fileadmin/sites/cits/documents/cit-directive_600_annexe_3.pdf ; BTL-30535 CIPer50: https://www.bacnetinternational.net/btl/listings/honeywell international/BTL_Listing_30535_Honeywell_CIPer50.pdf
55. Steve Karg BACnet capture library, alerton-plugfest-2.cap, part_alerton-plugfest_00001/00009/00017_20061004*.pcap, read-properties.cap, WhoIs_I-Am_Epics.cap and plugfest-delta-2.cap (BTI-100) (decoded I-Am / ReadProperty acks): https://kargs.net/captures/
56. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
57. Honeywell Spyder Tool 4.11.0.142 (Cochrane Tech Services download, Aug 2022): honeywellBacnetSpyder.jar 4.11.0.9.4.50, classes BacnetSpyderConfigObjectSettings (vendor ID, vendor name, Model_Name per model) and BBacnetSpyder. Read by Neil's permission; not redistributed.
58. Honeywell CIPer Model 30 Tool v4.11.0.1.2.380 (Cochrane Tech Services download, Jun 2023): Niagara dists and modules (modules_update.tar.gz) and the bundled data sheet 31-00236 / installation instructions 31-00183. Read by Neil's permission; not redistributed.
59. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

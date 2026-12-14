iSMA CONTROLLI field guide: MAC36NL / MAC36PRO (Niagara 4 controllers with 36 onboard I/O), AAC20 (Sedona controller),
iSMA-B-FCU (fan coil), I/O modules (MINI, MIX/MAX, COMPACT), nano EDGE ENGINE room/VAV controllers, iSMA-B-LP room panels.
Supervisors: MAC36NL and MAC36PRO run a Niagara station (treat them like a JACE). Field devices: AAC20, FCU, nEE, I/O modules.
Ownership: iSMA CONTROLLI is NOT part of Sauter. It formed in May 2021 when Controlli S.p.A. (Italy) and Global Control 5 (GC5, Poland) merged [LIKELY 3]. IMI plc announced the purchase on 7 Oct 2026 and completed it on 30 Nov 2026 (EV EUR 63m) [VERIFIED 1, 57; news reports].
Naming: older docs/firmware say "Global Control 5 Sp. z o.o.", newer say iSMA CONTROLLI; expect both strings in the field [VERIFIED 10]; the AAC20 BTL listing still names the vendor "Global Control 5 S.A." [VERIFIED 9]. iSMA-B-LP is a room panel, not a PLC [VERIFIED 13].
Official manuals: icdocs.ismacontrolli.com (versioned pages); downloads at support.ismacontrolli.com [VERIFIED 56]. MAC36NL is end-of-life (last buy 31 Dec 2026) [VERIFIED 52, distributor republication of the iSMA notice].
Not covered by the bolt-on (on the iSMA portal, no model matching or point lists): Touch Point / Touch Point 2.0, Control Point, PA / PA-LED / PD / SP / 2D / 2D1B panels, LP (Modbus and BACnet), MG-IP gateway, W0202, SfAR-1M and SfAR-S I/O, AAC20 DALI / M-Bus / Visualization kits, iC SmartView. ZAC24-IP-D and UAC28-IP are matched only through the nano EDGE ENGINE line, with no point list [VERIFIED 56 that they are listed].

## Identify it on the network

- BACnet vendor ID **826**, listed as `iSMA CONTROLLI S.p.a.` [VERIFIED 4]. Internet-scan banners show `iSMA-B-8I-IP` as a Model_Name [VERIFIED 59, internet-scan banners]: an I/O module reports its catalogue name, `-IP` suffix included. It was GC5's ID, renamed; there is no separate GC5 entry [VERIFIED 4, 10].
- Do not match on Sauter (80) or IMI Hydronic (926); those are different vendor IDs [VERIFIED 4].
- nano EDGE ENGINE (RAC18-IP etc.) reports vendor id **826** [VERIFIED 44].
- MAC36NL/PRO may report Tridium's (or another) vendor ID instead of 826 because they run a Niagara station. Still not confirmed; identify by `model-name` and `application-software-version` (Niagara build, e.g. 4.12.2.16) [UNVERIFIED].
- BTL-30607 (AAC20 family, tested Jul 2020) prints firmware `6.0`, rev 16, B-AAC, and files the product under **"Global Control 5 S.A."** (Warsaw), the pre-iSMA company name; BTL-31115 (MAC36NL) prints `4.12.2.16`, a Niagara build, rev 15, B-BC. Neither prints the vendor ID [VERIFIED as listed 9, 5]. The bolt-on's vendor-name pattern accepts `iSMA`, `Global Control 5` and `GC5`, so a device that still reports the old company name is found when the vendor ID is not 826.
- Not documented: the `model-name` a device actually returns for MAC36NL, AAC20, FCU. BTL listing model strings: `iSMA-B-MAC36NL`, `-RS`, `-M`; `iSMA-B-AAC20`, `-D`, `-M`, `-LCD`, `-LCD-D`, `-LCD-M`; `RAC18-IP`, `VAV14-IP` [VERIFIED 5, 9, 12]. BTL-31115 does not state the MAC36NL vendor ID [VERIFIED 5]. nEE device name is generated from the model (LocalDevice named model + serial number) [VERIFIED 44, 45].

| Family | Models | What it is | BACnet profile / BTL |
|---|---|---|---|
| MAC36NL | iSMA-B-MAC36NL, -RS, -M | Niagara 4 controller, 36 I/O; host ID prefix `GC5-MACNL` | B-BC, BTL-31115, fw 4.12.2.16, rev 15 [VERIFIED 5, 6] |
| MAC36PRO | iSMA-B-MAC36PRO, -RS, -M | Newer Niagara controller, 16 UI / 4 DI / 8 DO relay / 8 AO; 64-bit Linux, 8 GB microSD | No BTL listing found [VERIFIED 7, 8]; quad-core 1.6 GHz / 2 GB RAM, 64-bit iSMA OS [VERIFIED 8, distributor page]. That page says 8 GB microSD while the SKU lists an iSMA-B-SD-PRO-16G card: check the card size before ordering |
| AAC20 | iSMA-B-AAC20, -D, -M, -LCD... | Sedona programmable controller | B-AAC, BTL-30607 at v6.0 (rev 16) and a v6.5 listing [VERIFIED 9, 11] |
| FCU | iSMA-B-FCU-LL, -HL, -HH | Pre-programmed (also programmable) fan coil | B-ASC, v2.7 [VERIFIED 11] |
| MINI I/O | 8U, 8I, 4I4O-H, 4U4O-H, 4U4A-H, 4O-H, 4TO-H (+ -IP) | Modbus/BACnet I/O | B-SA, v7.1 [VERIFIED 11]; PICS says B-SS / B-SA [VERIFIED 50] |
| MIX/MAX I/O | MIX18, MIX38, 24I, 12O-H (+ -IP) | Modbus/BACnet I/O | B-SA, v7.1 [VERIFIED 11] |
| COMPACT I/O | BMIO-0800, -8000, -0404, -4004, -4040, -0004, -00004, ...ETH | BACnet/Modbus I/O | B-SA, v7.1 [VERIFIED 11] |
| nano EDGE ENGINE | RAC18-IP, VAV14-IP (BTL-31312, v1.7.0); ZAC24-IP-D, UAC28-IP (v1.10.0) | Room/VAV/zone controllers on iSMA's own runtime, not Niagara | B-ASC, rev 19 [VERIFIED 11, 12] |

**Default device instances**
- MINI/MIX: `826 * 1000 + MAC` in MS/TP master mode [VERIFIED 10, 14]. Default **826001**; the manual's default table is for IP modules (MAC 1) [VERIFIED 10].
- Slave mode: the manual prints `Device ID = Vendor ID * 1000 + MAC + 128 (only in BACnet SLAVE)` and says the slave MAC is 128 plus the switch value, range 128-227 ("will set the MAC module to 139 (128+11)"); worked example, switches 41: master 826041, slave 826169 [VERIFIED 10, documented, not seen on the wire]. With the MAC written as 128 + switch, the instance is 826000 + that MAC, so slave instances run 826128-826227. What the manual does not say is whether the MS/TP address on the wire is that 128+ MAC or the bare switch value, so the instance formula is settled by the manual and the wire address is not. Two readings of the wire address, **not settled without a live slave** [UNVERIFIED]: (A) the 128 is added on top of the on-wire MAC (switches 41 -> wire MAC 41, instance 826169); (B) the on-wire MAC already includes the 128 (switches 41 -> wire MAC 169, instance 826169), so instance minus 826000 equals the wire MAC for masters and slaves alike. The PICS line "slave mode at MAC > 127" [50] leans towards B. The bolt-on's network check still allows reading A and its finding is marked UNVERIFIED.
- Once a Device ID is written, the rotary switches stop changing it; only "restore default settings" brings back MAC-based IDs [VERIFIED 10].
- FCU: 826 + three-digit MAC (MAC 83 -> 826083). Auto-binding derives slave IDs from the master (master 826101 -> slaves 826001..826005) [VERIFIED 15].
- nEE: Device Id defaults to a value based on the serial number [VERIFIED 44].
- AAC20: device instance is the LocalDevice `Object Identifier` slot; no default stated [VERIFIED 34].
- iSMA tools assume a "default BACnet subnet 82600" when suggesting IDs from Modbus addresses [VERIFIED 13, 16].
- Rule of thumb: vendor 826 with instance 826000-826255 is almost certainly an I/O module or FCU at MAC = last three digits. For a slave-mode module, "minus 128" holds only under reading A above and is probably wrong under reading B [UNVERIFIED].

**Services / objects worth knowing before you poll**
- MAC36NL: BACnet/IP with BBMD and Foreign Device, MS/TP, BACnet/SC hub, COV (incl. Property), Trend, Schedule, Calendar, router/BBMD config [VERIFIED 5].
- AAC20: objects AV, BV, MSV, Calendar, Schedule, Trend Log, Notification Class, Device only (no AI/AO/BI/BO; physical I/O appears as values). No COV BIBB [VERIFIED 9]. Local-device limits: AV 200, BV 200, MSV 200, Schedule 30, Trend Log 100, Notification Class 10 [VERIFIED 32].
- nEE RAC18-IP / VAV14-IP: AI/AO/AV, BI/BO/BV, MSI/MSO/MSV, Network Port. RP/RPM/WP/WPM, DDB, DOB, DCC, RD only. **No COV, schedule or trend BIBBs: poll them** [VERIFIED 12].
- MINI/MIX: COV on AI, AO, BI, BO (binary on every change, analog on COV Increment) [VERIFIED 10].

**PICS / conformance (what is and is not published)**
- MINI/MIX/MAX I/O (PICS 2024-10-10, FW 7.1, protocol rev 22): DS-COV-B; services RP, RPM, WP, WPM, ReadRange, Who-Is, Who-Has, COV, ReinitializeDevice (COLDSTART, WARMSTART, ACTIVATE_CHANGES); initiates I-Am, I-Have. Character set ANSI X3.4 only. Objects include Device and **Network Port** (e.g. MIX38: AI 8, AO 6, AV 22, BI 12, BO 12, BV 8, MSV 22, Accumulator 12) [VERIFIED 48, 50].
- AAC20 (BACnet manual V1.7, BTL-30607), FCU (app manual V1.7), nEE (BTL-31312): APDU, segmentation and COV not stated [VERIFIED absence 32, 37, 44].
- **Max APDU and segmentation are not published for any iSMA product.** Read `max-apdu-length-accepted` / `segmentation-supported` live; fall back to single ReadProperty if RPM fails [UNVERIFIED].

## Addressing and MS/TP

### I/O modules (MINI/MIX)
- Address = S2 x 10 + S1 (0-99) [VERIFIED 10, 14].
- S3 bits 1-3 = baud: 000 user register, 001 76800, 010 4800, 011 9600, 100 19200, 101 38400, 110 57600, 111 115200 [VERIFIED 10, 14].
- S3 bits 4-5 = protocol: 00 Modbus RTU, 01 Modbus ASCII, **10 BACnet MS/TP master, 11 BACnet slave** [VERIFIED 10, 14]. PICS: MS/TP 4800-115200 incl. 76800; slave mode at MAC > 127 [VERIFIED 50].
- S3 bit 6 ON at power-up = factory reset. Switch changes take effect after restart [VERIFIED 10, 14].
- Serial defaults: user baud register 7680 (= 76800), 8 data bits, 1 stop, no parity, 0 ms delay, watchdog off [VERIFIED 14].
- Bias: Device property 3045 RS485_BIASING on MINI HW >= 2.0 [VERIFIED 10].
- BACnet slave mode has no discovery; IP modules do not support slave mode [VERIFIED 10].
- IP models default 192.168.1.123/24, gw 192.168.1.1, BACnet UDP 47808, Device ID 826001 [VERIFIED 14]. BBMD registration is disabled if the BBMD IP is left at default; HTTP port 0 disables the web server [VERIFIED 48].

### MAC36NL
- One opto-isolated RS485 (second on -RS), up to 128 devices, Modbus RTU/ASCII and BACnet MS/TP, 2400-115200 baud, address 1-247. M-Bus only on -M [VERIFIED 5, 6].
- BTL lists MS/TP master at 9600-115200 [VERIFIED 5].
- Bias/termination switch: END (120 ohm + 680 ohm bias), BIA (bias only), NONE. Bias on one device per trunk only [VERIFIED 6].
- Two independent 10/100 Ethernet ports (ETH1 = eth0, ETH2 = eth1); acts as BACnet router/BBMD [VERIFIED 5, 6].

### AAC20 and nEE
- AAC20: MS/TP master 2400-115200 baud [VERIFIED 9]. BACnet Network defaults: UDP port 47808, APDU timeout 6000 ms [VERIFIED 33].
- nEE: MS/TP master 9600-115200 [VERIFIED 12]; Max Master range 0-127, default Max Info Frames 3 [VERIFIED 44]. MS/TP and Modbus RTU cannot share one serial port [VERIFIED 45].
- Not documented: AAC20 / nEE / FCU MAC setting method, AAC20 max master, auto-baud.

### FCU
- MAC appears as the last three digits of the device instance (see above) [VERIFIED 15]. CFG DIP 1 = 2-pipe (ON) / 4-pipe (OFF, default) [VERIFIED 15]. Not documented: FCU baud selection.

## Programming workflow

### MAC36NL / MAC36PRO (Niagara)
- Engineer with **iC Workbench** or any Niagara Workbench plus the **iC Niagara Expansion Pack** (replaced `MAC36NL_files_installer` from release 1.11, Jul 2024; older versions use the legacy `iSMA_MAC36NL_files_installer_v1.10`). Recommended N4.15.2 [VERIFIED 18, 20].
- Connect to 192.168.1.123, platform port 3011 (platform TLS). No default station shipped [VERIFIED 6].
- A licence file is required or the station will not run. Licence software sits on the SD card, so moving the card moves the settings [VERIFIED 6].
- Onboard I/O via the **iSMA IO Driver** (`LocalIO` component, `DigitalUniversalInput` etc.) [VERIFIED 18]. LocalIO points do not consume Niagara licence points [VERIFIED 46].
- Upgrade: get the zip from iSMA support, close Workbench, run the included `.bat`, open platform, Commissioning Wizard, "Upgrade All Out of Date", reboot, check Platform Administration. **CleanDist before a system upgrade** [VERIFIED 6].
- MAC36PRO licensing: Niagara core licence by device and point count, e.g. iSMA-B-MAC36PRO-L-1250 = 25 devices / 1,250 points (BACnet IP/MSTP, Modbus RTU/TCP, SNMP); "Requires SMA" [VERIFIED 24, distributor page]. Niagara builds a distributor offers on the PRO: 4.10.6.18, 4.10.7.42.1, 4.10.9.14.1, 4.13.2.18, 4.14.0.162 [VERIFIED 8].
- Library: **iClib** is a Niagara 4 palette of **device templates** (MINI/MIX/MAX, AAC20, VAV14-IP, FCU, MG-IP, W0202, 2D, 2D1B, LP, Touch/Control Point, SfAR, EBV/MVC503R-MB/MVE-2-RS actuators) with "BACnet predefined points", plus Modbus networks in `iSMA_CONTROLLI_Library`. It has **no named HVAC applications** [VERIFIED 49]. This corrects the earlier reading of the iClib datasheet as a library of HVAC application blocks [LIKELY 19]. Its predefined point names are not published.

### AAC20 (Sedona) and nano EDGE ENGINE
- **iC Tool** (free): wire sheet, Kit Manager, schedules, trends, Multi Device Manager, backups; BACnet discovery from 1.6.0, USB programming from 1.7.0. Successor to "iSMA Tool" [VERIFIED 17, 21, 22].
- Sedona kits are imported into iC Tool / iSMA Tool and uploaded with **Kit Manager** [VERIFIED 17, 22].
- RAC18-IP from Niagara Workbench uses the **nE2 Link** extension; the RAC18-IP "does not host a full Niagara station" [VERIFIED 23, distributor KB]. nE2 Link version tracks the nEE version [VERIFIED 40].
- AAC20 BACnet server: nothing is auto-generated. Add AnalogValue / BinaryValue / MultiStateValue components under `BACnet Network > LocalDevice` and type the name and instance in [VERIFIED 32, 35].

### FCU
- Pre-programmed application; configure/update with **FCU Updater** [VERIFIED 13, 15].
- Before restore: "Copy values from NV to default/User". Before backup: "Copy ... to NV" (FCU FW >= 2.3, Updater >= 2.5.1) [VERIFIED 13].

### I/O modules
- Set address/baud/protocol on the switches, then configure with **iSMA Configurator** [VERIFIED 16].

### Standard application point names

General rule: object names on iSMA devices are positional or app-defined, never site tags. iSMA manuals mix spaces and underscores and keep typos. Match names case-insensitively with spaces and underscores folded together, keep a typo alias list (Coolling, Visable, Occuapancy, Conntact, VALE, CONFIGRATION), and read Object_Name live before hard-coding a rule [UNVERIFIED design note from 37, 48].

**AAC20 BACnet server rules** [VERIFIED 32-35]
- Tree: `Drivers > BACnet Network` > `LocalDevice`, `Remote IP Master`, `Remote MS/TP Master`. Local points are AV/BV/MSV only.
- AnalogValue slots: `BACnet Name` (the object name a remote device reads), Description, Units, `Object ID`, Out, **In1..In16** (In1 = Emergency Set or BACnet, In8 = Override or BACnet, In2-In16 writable, In16 by Set; lower number wins; Relinquish Default is "the lowest priority"), Relinquish Default, intrinsic-alarm slots.
- LocalDevice `Password` default **`AAC20BACnet`** (used for DeviceCommunicationControl / ReinitializeDevice).
- Firmware gates: Local Device FW >= 3.4; BACnet IP master FW >= 4.5; MS/TP master HW >= 1.1 and FW >= 5.0. Remote masters: up to 500 objects per type.

**AAC20 AHU Application** (manual V1.0, Jul 2024; the only preloadable AAC20 app found) [VERIFIED 36]

| Range | Names (object id order) |
|---|---|
| AV:0-11 RO sensors | DischargeTemp, ReturnTemp, OutsideTemp, ReturnWTemp, DischargePress, ReturnPress (Pa), CO2, DischargeHum, ReturnHum, CoolLimTemp, MedMixExTemp, OutsideHum |
| AV:12-18 RO outputs % | DischargeFanControl, ReturnFanControl, ERControl, PreHeatValve, CoolValve, ReHeatValve, HumidifierControl |
| AV:19-23 RW setpoints | TempSetpoint (22), HumiditySetpoint (55), CO2Setpoint (600), DischargePressureSpt (500), AV:23 **also named DischargePressureSpt** but is the return-fan DP setpoint (500) |
| AV:24-30 RW modes | HeaterMode, EnergyRecovMode, CoolerMode, HumidifierMode, EconomizerMode, TempCtrlMode, HumCtrlMode |
| AV:31-33 RW ranges | CO2Range (2000), DisPressRange (1000), RetPressRange (1000) |
| MSV:0 RO | PlantMode: BACnet 1 Off, 3 Night cycle, 5 Occupied (Modbus 0/2/4) |
| BV:0-9 RO status | ERdiffPressure, Filters, Thermostat (freeze stat), PreHPumpStatus, FanDiffPressure, OperationSwitch, HumidifierStatus, ReHPumpStatus, Hygrostat, ERStatus |
| BV:10-15 RO commands | DampersCommand, FansCommand, PreHeatPump, ERCommand, HumidifierCommand, ReHeatPump |
| BV:16-21 RO alarms | FanFailureAlarm, PreHeatPumpAlarm, ReHeatPumpAlarm, ERFailureAlarm, HumidifierFailureAlarm, Reset (MIX18 only) |
| SCH:0 RW | PlantSchedule |
- Modbus mirror: AV0-18 at 1000-1036 (2 registers each), setpoints 1100-1108, modes 1200-1218, BVs as bits of 2000/2001, schedule 1500.

**iSMA-B-FCU default application, full list** (app manual V1.7, 30 Jan 2025; format `instance Name (default)`; temps in tenths, 210 = 21.0 C) [VERIFIED 37]
- RW AV: 0 Occupancy_Mode (0 Unocc / 1 Occ / 2 Standby [VERIFIED 15]) · 1 Setpoint (210) · 2 Setpoint_Offset · 3 Fan_Mode · 4 FCU_Mode (1; 0 Off / 1 Auto / 2 Heat / 3 Cool / 4 Fan [VERIFIED 15]) · 5 Setpoint_Offset_Range (30) · 6 Net_Temperature (210) · 10 Heating_Cooling_Switch_Diff (10) · 11 Unoccupied_Offset (20) · 12 Standby_Offset (50) · 13 Occupancy_Time_Remote_Trigger (60 min) · 14 Occupancy_Time_Presence_Sensor (10 min) · 15/16 PWM_Heating/Cooling_Period (300 s) · 17 Fan_Scale (30) · 18-21 Fan_Off / Fan_Speed_1 / _2 / _3_Threshold (5/30/60/90 %) · 22 Fan_Off_Delay (5 s) · 23 Fan_Soft_Start_Time (20 s) · 24 Kp (100) · 25 Ti (10 min)
- RW AV cont.: 26/27 Heating/Cooling_Binary_Diff (4) · 28 Second_Stage_Threshold_Binary (2) · 29 `Second_Stage_Diff Binary` (6) · 30 Second_Stage_Threshold_Analog (80 %) · 31 Second_Stage_Diff_Analog (5 %) · 32/33 Supply_Temperature_Low/High_Limit (100/400) · 34 Supply_Limits_Time (30 s) · 35 Window_Status_Delay (60 s) · 36 Return_To_Space_Time (30 s) · 37 FCU_Test_Mode · 38 Fan_Soft_Start_Value (75 %) · 39 Valves_Dead_Band · 40/41/42 Return/Supply/Space_Temperature_Offset · 43-45 S1/S2/S3_Sensor_Type (1) · 46-48 Heating/Cooling/Fan_Valve_Manual_Value · 50 LCD_Panel_Temperature_Offset · 51 LCD_Setpoint_Step (50) · 52 LCD_Setpoint_Low_Limit (180) · 53 `LCD Setpoint High Limit` (240) · 54/56/58/60/62 Remote_Slave1..5_Device_ID · 64 Slaves_Ping_Frequency (15 min)
- RO AV: 100 `Effective Setpoint` · 101 `Occupancy Status` (3 = Forced Occupied [VERIFIED 15]) · 102 `Fan Status` · 103 `Fan Type` · 104 Cv · 105 Dip_Switch_Configuration · 106 App_version (2.0) · 110 Heating_Valve · 111 `Coolling_Valve` (sic) · 112 `Fan Value` · 113 S1_Return_Temperature · 114 S2_Supply_Temperature · 115 S3_Space_Temperature · 120-122 `LCD Panel Temperature` / `Humidity` / `CO2`
- RW BV 0-29: 0 `Offset In Occupied Only` · 1/2 `Fan Heating/Cooling Occupied Active` · 3 Return_To_Space_Enable · 4/5 `HTG/CLG Relay Enable` · 6-8 I1_Remote_Occ_Trigger / I2_Presence_Sensor / I3_Window_Contact `_Invert` · 9 Local_Remote_Auto_Binding · 10-14 Heating_Valve / Cooling_Valve / HTG_Relay / CLG_Relay / Fan_Output `_Manual_Enable` · 15-27 LCD flags (`LCD Fan Visable`, `LCD Occupancy Visable` sic, etc.) · 28/29 HTG/CLG_Relay_Manual_State
- RO BV: 64 `Occupied Forced` · 80/81 Heating/Cooling_Second_Stage · 82 `I1_Remote_Occuapancy_Trigger` (sic) · 83 I2_Presence_Sensor_Card_Holder · 84 `I3_Window_Conntact` (sic) · 85 I4_Occupancy_LED · 96-100 Slave1..5_Active · 101-105 Slave1..5_Window_Status
- Device proprietary properties: 5002 App_status, 5101 VALID_FRAMES_FOR_US_CNT, 5103 ERROR_FRAMES_CNT, 5104 TRANSMITTED_FRAMES_CNT.
- Modbus: AV n = holding register 100 + n; BV n = coil 1200 + n [VERIFIED 15, 37].
- **Correction to round 1:** BV0 is listed as `Offset In Occupied Only` (spaces) in V1.7, not `Offset_In_Occupied_Only`. Which spelling the device returns is not known [UNVERIFIED]. Tag by name, not object type.

**RAC18-IP Universal FCU Application** (downloadable nEE app, rev 1.5 of 17 Mar 2026 for nEE 1.9.0; not preloaded) [VERIFIED 38, 39]
- Same names and instances as the iSMA-B-FCU list above, but Modbus coils at **200 + n** (not 1200 + n; BV 64 -> coil 264) [VERIFIED 38].
- Rev 1.5 changed **FCU Mode, Fan Mode, Fan Status, Sensor Type, FCU Test Mode, Fan Type, Occupancy Status, Occupancy Mode** from AV to **MSV**; the table still shows them as AV and the new MSV instances are not given. Discover the object list live [VERIFIED 39 for the change; new instances unknown].
- The two documents disagree on the offset defaults: the V1.5 page lists Unoccupied_Offset 50 (ID 11) and Standby_Offset 20 (ID 12); the V1.7 FCU manual has 20 and 50 [VERIFIED 37, 38 that they disagree]. Which is right is unknown, and the page read also showed a doubtful unit, so do not hard-code either: read the values from the device. The RAC18-IP manual itself describes no default application [VERIFIED 40].

**VAV14-IP built-in VAV application** (software manual V1.4.0, nEE OS 1.10.0; ships with the unit; **factory reset erases it**, restore from backup) [VERIFIED 41, 42]
- The manual prints names with the id in front (`AV37 SetpointOffsetRange`); whether Object_Name includes the prefix is unknown [UNVERIFIED]. BO2 `Units` selects metric/imperial. In brackets: a plain number is the instance, `=x` is the default (metric/imperial).

| Ids | Names |
|---|---|
| AI:0-17 RO | UpTime (0), SpaceTemperature (1), U2SpaceTemperature (3), PanelTemperature (4), SpaceCO2 (5), PanelCO2 (6), U4CO2Sensor (8), EffectiveTempSetpoint (9), CentralTempSetpoint (10), ActualAirFlow (11), EffectiveAirFlowSetpoint (12), DischargeTemperature (13), ActDischTempSetpoint (14), DifferentialPressure (15), U1DischTemperature (16), U3SetpointOffset (17); AI:100 AppVersion |
| AV:0-5 temp SPs | OccCool (=23/74), OccHeat (=21/70), StandbyCool (=25/77), StandbyHeat (=19/67), UnoccCool (=28/80), UnoccHeat (=16/64) `...TempSetpoint` |
| AV:6-10 | SpaceCO2Setpoint (=1000), MaxDischTempSetpoint (=32/90), MinDischTempSetpoint (=13/55), HotAirTempSetpoint (=26/78), NetTemperature (=-327, not used) |
| AV:11-17 flows | MaxOccCool (=400/800), MinOccCool (=100/200), MaxOccHeat (=200/400), MinOccHeat (=100/200) `...AirflowSetpoint`, StandbyAirFlowSetpoint (=50/100), UnoccAirFlowSetpoint (=25/50), StartupFanAirflowSetpoint (=35/75) |
| AV:18-41 | 18 NetDuctInTemp, 19 NetOutdoorTemp (=-327), 20 LoadShedding, 21/22 Max/MinDamperPosition (=100/0), 23/24 Max/MinFanSpeed (=100/20), 25 DamperDriveTime (=90 s), 26 DamperResponse (=15), 28 MaxOatReheater (=32/90), 29 MaxOatPerimeter (=18/65), 30 FloatReheaterValveDriveTime (=120 s), 32/33 TimePropReheaterPeriod / TimePropPerimeterPeriod (=60 s), 34 BypassTimeOverride (=120 min), 35 StandbyTimeOverride (=15 min), 36 ChangeoverDelay (=2 min), 37 SetpointOffsetRange (=6), 38 CO2SensorRange (=2000), 39 FanDelayOff (=30 s), 40 NetCO2, 41 NetOffset |
| AV:56-67 | 56 PanelTempSetpoint, 58 OffsetTempSetpoint, 61 K-Factor (=1000), 62 CalculatedK-Factor, 64-66 UserSetPosition / UserSetAirflow / AirflowCalibration, 67 DamperControl |
| AO:0-4 RO | DamperPosition, ReheaterControl, FanSpeed, PerimeterControl, AHUOutdoorDamper |
| BI:0-1 / BV:0-13 | PresenceSensor, WindowContact / AutoOccMode, WarmUpHeater, WarmUpParallelFan, StandbySeriesFan, PresenceSensorInvert, WindowContactInvert, DeviceType, DualHeat (8), DamperDirection (9), FanControlMode, HeatDamperPriority, DeviceConfigurationSource, PressureZeroing (13) |
| BO | PerimeterStatus (0), FanStatus (1), Units (2), PanelHeating (16), PanelCooling (17), PanelSetpointMode (55), PanelSetpointDisplay (56) |
| MSI / MSO | HVACStatus (MSI:1), OccupancyStatus (MSI:2), ReheaterStatus (MSO:0) |
| MSV:0-25 | PanelFanStatus, HVACMode (=Auto), OccupancyMode (=Unoccupied), PanelOccupancyStatus/Mode/Reset (3-5), Damper/Fan/Reheater/PerimeterCommand (7-10, =None), FanType, ReheaterType, PerimeterType, HeaterPriority (11-14), U1DischargeTempType (21), U2SpaceTempType (22), TemperatureInputSelector / SetpointOffsetSelector / CO2InputSelector (23-25, =Panel) |
- Source gives BO16's Modbus address as "00017 (116)", probably a typo for 00117 [VERIFIED 42].

**nano EDGE ENGINE exposure rules (user-programmed RAC18-IP etc.)** [VERIFIED 43-45]
- A data point's BACnet extension exposes it as an **Analog Value**; ObjectID is numbered automatically from 0 up; `Expose` slot true/false; from V1.7 a client can change the object ID over BACnet.
- Object name source not stated; probably the component name [UNVERIFIED]. So names are whatever the programmer called the components.

**MAC36 onboard I/O** [VERIFIED 46, 47]
- Driver components: `iSMAIONetwork`, `LocalIODevice`, `UniversalInput`, `DigitalUniversalInput`, `DigitalInput`, `DigitalInputCounter`, `AnalogOutput`, `DigitalOutput`, `RotarySwitch`, `DIPSwitch`. Terminal labels U1-U16, A1-A8 (AO), I1-I4 (DI), O1-O8 (DO).
- No document says local I/O is auto-exposed to BACnet; it would go through the Niagara BACnet Export Table, so names are integrator-chosen [UNVERIFIED].

**MINI/MIX/MAX I/O module names** (confirmed for FW 7.1) [VERIFIED 10, 48]
- AI0..7 = `UI-1`..`UI-8` (UI1 = AI0), AO0..5 = `AO-1`..`AO-6`, BI0..11 = `BI-1`..`BI-12`, BO0..11 = `BO-1`..`BO-12` (4TO-H: `TO-1`..`TO-4` = BO0..3, PWM = AO `TO-n_PWM VALUE`), BV0..7 `UI-n_DRY_CONTACT`, AV0 `UP_TIME`, AV1 `WATCHDOG`, AV2..13 `BI-n_COUNTER`, AV14..21 `UI-n_FILTER`, Accumulator 0..11 `BIA-n_COUNTER`.
- 24I(-IP): BI-13..BI-24 (BI:12-23), `BI-13_COUNTER`..`BI-24_COUNTER` (AV:42-53), `BIA-13_COUNTER`..`BIA-24_COUNTER` (Accumulator 12-23).
- AV:22-25 `AO-1_HAND_VALE`..`AO-4_HAND_VALE` (sic).
- MSV: `UI-n_CONFIGURATION` (1-8), `UI-n_RESOLUTION` (9-16), `AO-n_CONFIGURATION` (17-22), `AO-n_HAND_STATUS` / `BO-n_HAND_STATUS` (23-26), `BO-5_HAND_STATUS`..`BO-12_HAND_STATUS` (27-34, 12O-H only); 4TO-H `TO-n_CONFIGURATION`, `TO-n_HAND_STATUS`.
- 4I4O-H / 4U4O-H: MSV `BI-n_INPUT_MODE` (27-30), BV `BI-n_COMMAND` (8-11), `BI-n_BLOCK_INPUT` (12-15); 4I4O-H AV `BI-n_MODE_TIME` (26-29); 4U4O-H AV `BI-n_SETPOINT` (30-33), `BI-n_DIFFERENTIAL` (34-37).
- Spelling: V1.12 shows `UI-1_DRY_ CONTACT` (space; probably a doc/extraction artifact); rev 1.1 changelog spells `UI_CONFIGRATION` [VERIFIED 48]. Names are positional, so tags must come from the integrator's mapping.

## Tools and files

| Tool | Targets | Notes |
|---|---|---|
| iC Workbench | MAC36NL/PRO | iSMA-branded Niagara Workbench. Builds 4.10.11.12, 4.13.3.48, 4.14.3.24, 4.15.2.38 [VERIFIED 18, 20] |
| iC Niagara Expansion Pack | Any Niagara Workbench | Adds iSMA modules and MAC36 support packs. 4.10.11.7 / 4.13.3.1 / 4.14.3.1 / 4.15.2.1 [VERIFIED 18, 20]. **Must match the Workbench build** (EP 4.13.2 needs Workbench 4.13.2); admin rights and 4 GB free [VERIFIED 53] |
| iSMA IO Driver | MAC36NL onboard I/O | v2.4.0.0 fixes frozen LocalIO values [VERIFIED 18] |
| iC Tool | nEE, AAC20 (Sedona) | Release notes read: 1.8.1 (2 Feb 2026) [VERIFIED 21]; manual lists releases to 1.10.0 (16 Jun 2026) [VERIFIED 54] |
| nE2 Link | RAC18-IP from Workbench | [VERIFIED 23]; version tracks nEE (1.10 with nEE 1.10.0) [VERIFIED 40] |
| iSMA Configurator (Windows, free) | MIX, MINI (+IP), FCU, LP, 2D1B, 2D, AAC20(-LCD), W0202, MG-IP | Discover/configure over RS485 (Modbus RTU / MS/TP), IP or USB; firmware update except FCU/AAC20; saves a project file, format not documented [VERIFIED 16] |
| FCU Updater (Windows) | FCU, LP | USB, RS485, or IP via gateway (iSMA Modbus Tunnel or MAC36NL). Project file `config.iSMA`; backups in `Backup_<timestamp>` folders. Needs 32-bit Oracle Java [VERIFIED 13] |

- Also on the portal, not researched: iC Connect, iC Device Manager, iC SmartView [VERIFIED 56 that they are listed].
- Manual versions on the portal (read 2026-12-06): iC Tool V1.10.0, nEE Programming V1.10.1, RAC18-IP V1.10.0, nE2 Link V1.10.0, VAV14 V1.4.0, MAC36 start-up V1.15, MAC36 LocalIO V1.6, AAC20 BACnet V1.7, Multiprotocol I/O BACnet V1.12 (23 Jul 2025), Universal FCU V1.5, FCU application V1.7, FCU Updater V2.7, iC Niagara Expansion Pack V1.0, iSMA Configurator V1.6, iSMA Tool V1.6 [VERIFIED 56].
- No CSV/Excel point-list export documented for any iSMA tool; MAC36 export uses standard Niagara features [UNVERIFIED]. Not documented: iC Tool and iSMA Configurator project file formats.

### Compatibility and upgrade rules

**MAC36NL release history** (release notes V1.14, 2 Dec 2025) [VERIFIED 18]

| Release | Niagara builds added | Rule / note |
|---|---|---|
| Factory (Oct 2018) - 1.0 (Feb 2019) | N4.4, 4.6, 4.7 | Data Recovery Service for all versions |
| 1.3 (Mar 2020) / 1.4 (Dec 2020) | 4.8 (then 4.8.0.110.1), 4.9 | Extension auto-recognition only from HW v2.1; new 4.8 CleanDist |
| 1.5 (Jun 2021) / 1.6 (Dec 2021) | 4.9.1.30, 4.10.0.154, 4.10.1.36 | `PlatDataRecoveryService` required at commissioning; Modbus tunnel issue on 4.10 fixed in 4.10.1.36 |
| 1.7 (Aug 2022) / 1.8 (Feb 2023) | 4.11.1.16, 4.10.3.20, 4.12.0.156 | 802.1X and BACnet/SC need N4.11; IO driver 2.3 then 2.4 |
| 1.9 (Jul 2023) / 1.10 (May 2024) | 4.12.2.16, 4.13.2.18 | BACnet rev 15 (BTL build); CleanDist 2.1 |
| 1.11 (Jul 2024) | 4.10.7.42; EP 4.10.7 / 4.13.2 | Installer replaced by iC Workbench / Expansion Pack |
| 1.12 (Jan 2025) / 1.13 (Aug 2025) | 4.10.9.16, 4.14.0, 4.15.1.16 | N4.14 template stations won't run on 4.10 or older (TLS 1.3) |
| 1.14 (Dec 2025) | EP/WB 4.10.11, 4.13.3, 4.14.3, 4.15.2 | Recommends N4.15.2 (LTS) |
- Start-up manual V1.15: MAC36NL Niagara 4.8 and later; MAC36PRO Niagara 4.10.U7 and later [VERIFIED 51].
- **MAC36NL end of life**: last time buy 1 Aug - 31 Dec 2026; Niagara 4 support ends 31 Dec 2028; **N4.15 is the last version**, no Niagara 5 (only MAC36PRO, which supports 4.10 to 4.15 with Niagara 5 "expected in 2027"). N4.15 is the last LTS, with updates to the end of 2028. Licence transfer to MAC36PRO: active SMA + iSMA-B-LIC-CHG-MAC + new MAC36PRO + new iSMA-B-SD-PRO; for already-purchased licences, usually only the iSMA-B-LIC-CHG-MAC part is needed [VERIFIED 52: a distributor's republication of the iSMA policy; iSMA's own notice not seen]. The bolt-on shows this notice on every MAC36NL.

**MAC36PRO release history** (release notes V1.4) [VERIFIED 28]

| Release | Niagara | Rule / note |
|---|---|---|
| 1.0 (Feb 2024) | 4.10.6.18 | First release; 4.10.6.18 support "will be limited" |
| 1.1 (Jul 2024) | 4.10.7, 4.13.2 | **No direct 4.10.6 -> 4.13.2 upgrade**: go to 4.10.7 first or reflash the golden image. 4.10.6 -> 4.10.7 can be slow (save station, reflash `mac36pro-secureboot-imx8mp-var-dart_73.wic`) |
| 1.2 (Jan 2025) | 4.10.9, 4.14.0 | CleanDist 3.3 covers all MAC36PRO versions; MAC-3452 TLS 1.3 template issue; MAC-3438 M-Bus on 4.14.0 |
| 1.3 (Aug 2025) | 4.15.1 | Device Management Webserver (port 5580), local IP over USB2, WireGuard client (N4.15) |
| 1.4 (Dec 2025) | 4.10.11.12, 4.13.3.48, 4.14.3.24, 4.15.2.38; OS64 v.153 | Stronger default network security; MAC-4058 RTC date-mismatch fix |

**nano EDGE ENGINE and iC Tool** [VERIFIED 54, 41, 40]
- Each iC Tool 1.x.0 adds "support for nano EDGE ENGINE V1.x" (1.1.0 Aug 2022 ... 1.10.0 Jun 2026; 1.2.0 added Sedona/AAC20). Use iC Tool at or above the device's nEE minor version; no explicit matrix is published [UNVERIFIED].
- **VAV14-IP requires nEE OS >= 1.7.0 and blocks downgrade below 1.7.0**; a Control Point VAV panel needs FW 2.5 first [VERIFIED 41].
- RAC18-IP on OS before V1.4.1: interrupted comms to Local I/O, Modbus and BACnet points, hard-fault log entries, unexpected restarts; update OS and libraries with the iC Tool Software Manager [VERIFIED 55, distributor KB].
- Universal FCU app rev 1.5 targets nEE 1.9.0 and changes 8 objects AV -> MSV [VERIFIED 39].
- RAC18-IP manual 1.10.0, nEE 1.10.0 and nE2 Link 1.10 released 16 Jun 2026 [VERIFIED 40].

**AAC20 and I/O modules**
- AAC20 minimum FW per BACnet feature: server 3.4, IP master 4.5, MS/TP master 5.0 (+ HW 1.1) [VERIFIED 32].
- MINI/MIX/MAX: FW 6.0 first BACnet-certified; COV added early (manual 1.1); MINI-IP RS485 biasing needs HW >= 2.0; DHCP on MAX (manual 1.9) and MINI/MIX (1.10); BACnet rev 22 at FW 7.1 [VERIFIED 48]. Firmware via iSMA Configurator; HW < 2.0 or FW < 6.0 cannot update over BACnet [VERIFIED 16].

## Priorities and overrides

- MINI/MIX I/O: priority arrays exist on AO, BO, TO and TO PWM VALUE objects only [VERIFIED 10].
- **Watchdog**: AV1 `WATCHDOG` (seconds, 0 = off). If **no valid BACnet message** arrives within that time, "all PRIORITY_ARRAYs will be set to null" and outputs go to Relinquish_Default [VERIFIED 10]. The trigger is the absence of any valid message, not the absence of a write. Writes certainly count; whether a ReadProperty (plain polling) counts is not stated [UNVERIFIED].
- AAC20 local points: In1..In16 map to BACnet priorities 1-16 [LIKELY 35: the natural reading; the manual prints no priority numbers and does not call the slots a Priority_Array]. Slot text [VERIFIED 35]: In1 "can be set by the Emergency Set action or by the BACnet protocol"; In8 by the Override action or BACnet; In16 by Set. In8 is one slot shared by the local Override action and BACnet writes, so a niagara-mcp write at 8 and a local Override overwrite each other [UNVERIFIED inference that BACnet priority 8 is In8].
- Not documented: which priority iSMA tools, FCU logic or nEE logic write at.
- FCU points are all AVs/BVs (setpoint AV1, FCU_Mode AV4 etc.) [VERIFIED 15]; whether they are commandable (priority array) is not documented.
- MAC36NL/PRO: behaves as a Niagara station; priorities follow the Niagara BACnet driver [UNVERIFIED for iSMA]. Tridium's BACnet guide says a writable proxy maps 16 levels to the object's priorities and Emergency Override writes "priority level 1" [VERIFIED 58, Niagara not iSMA; partial read].
- For niagara-mcp (writes at priority 8 by default): before an override on an I/O module, read AV1 `WATCHDOG`. If > 0, the override will vanish when the watchdog fires; it fires when valid BACnet traffic to the module stops (writes certainly keep it alive, reads not confirmed). On an AAC20, check In8 is not already a local Override. Release at 8 when done; do not expect the module to hold it across a watchdog event [UNVERIFIED, inferred from 10, 35].

## Diagnostics

| Device | What to read | Notes |
|---|---|---|
| MINI/MIX (BACnet) | AV0 `UP_TIME` (s), AV1 `WATCHDOG`; Device props 5101 valid frames for this device, 5102 valid frames not for it, 5103 error frames, 5104 transmitted frames | ReadProperty on the Device object [VERIFIED 10]. AV0 is "seconds since last power-up or reset", so a drop means a restart or reset [VERIFIED 10] |
| MINI/MIX (BACnet) | Device props 3020 HW_VERSION, 3030 VERSION_TYPE, 3045 RS485_BIASING, 3084 BAUD_RATE, 3085 USER_BAUD_RATE, 3101-3105 IP/mask/gw/HTTP/UDP port, 5001 WATCHDOG | [VERIFIED 10] |
| MINI/MIX (Modbus) | 30004/30006/30008 received/error/sent frames (32-bit), 30012 uptime, 30001 firmware + type, 30130 HW x10, 30131 MAC | Reset on power cycle or comm change [VERIFIED 14] |
| FCU | `App_status` (Device prop 5002 / Modbus 99: 0 OK; 253/254/255 yield/restart/hibernate), `Slave1_Active`..`Slave5_Active` (BV96..), `App_version` (AV106), `Dip_Switch_Configuration` (AV105) | [VERIFIED 15] |
| FCU | Device props 5101 VALID_FRAMES_FOR_US_CNT, 5103 ERROR_FRAMES_CNT, 5104 TRANSMITTED_FRAMES_CNT | [VERIFIED 37] |
| VAV14-IP | AI0 `UpTime`, AI100 `AppVersion`, MSI1 `HVACStatus` | [VERIFIED 42] |
| AAC20 BACnet | BACnet Network / LocalDevice `Status` and `Fault Cause` slots | Sedona slots [VERIFIED 33, 34] |
| AAC20 Modbus networks | Total Polls, Timeouts, Errors, Busy Time, Average Poll Time; Reset Stats action | Sedona slots, not BACnet objects [VERIFIED 17] |
| MAC36NL/PRO | Standard Niagara platform/station health | No iSMA-specific BACnet health objects documented [UNVERIFIED] |

**MAC36NL LEDs** [VERIFIED 6, 18]
- RUN solid = Linux up; fast flash = platform up; 1 Hz = station running.
- ALM red = no SD card / SD error; from release 1.4 also station fault/stop.
- Debug console: mini-USB, 115200 8N1 [VERIFIED 6].
- Default I/O-module and FCU object names: see "Programming workflow > Standard application point names".

## Web and other APIs

### MINI/MIX Modbus (DMP262en rev 8) [VERIFIED 14]
- Status: 30001 fw + type, 30002 address, 30003 baud/protocol, 30015 hand status, 30016/30017 DI / UI-as-digital, 30071-30099 UI mV and deg C x10, 30103-30118 resistance.
- Control: 40001 device action (511 reset, 767 reload, 1023 defaults, 1279 bootloader), 40018/40019 DO / AO-as-digital, 40121-40126 AO mV, 40136-40141 serial settings + watchdog, 40143-40150 failsafe states, 40151-40167 UI config.
- Function 0x2B returns VENDOR_NAME, MODEL_NAME, FW_VERSION, HOMEPAGE.
- IP models: HTTP 80, Modbus TCP 502, **web login `platform` / `1000`**.

### AAC20 Modbus [VERIFIED 17]
- Registers 0-999 controller, 1000-2999 user application; 0-based; TCP 502; 16 sockets (3 reserved: Modbus server, SOX, web). Full register table not reviewed.
- Not documented: AAC20 default IP, SOX port, credentials (only LCD menu password `1000` and BACnet password `AAC20BACnet` [VERIFIED 34] found).

### MAC36NL / MAC36PRO
- Default IP 192.168.1.123/24, gw/DNS 192.168.1.1, hostname `MACNL`, platform port 3011, platform login `tridium` / `niagara` [VERIFIED 6, 27]; passphrase resets to `niagara` after N4.8 upgrade on HW 2.1+ [VERIFIED 6].
- MAC36PRO from release 1.3: Device Management Webserver on **port 5580**, local IP over USB2, WireGuard client (with N4.15) [VERIFIED 28].
- Web UI, oBIX, MQTT, SNMP, HTTP are Niagara features, not an iSMA API [LIKELY 8].
- MAC36PRO default IP/credentials assumed same as MAC36NL; not confirmed.

### nano EDGE ENGINE
- BACnet/IP and Modbus RTU client exist; no REST/MQTT API documentation found [UNVERIFIED].
- VAV14-IP app is also mapped to Modbus registers (same object table) [VERIFIED 42].

- **Live reads (Home Assistant BACnet integration telemetry, Dec 2026)** [VERIFIED 60]: `iSMA-B-MIX18-IP` with Firmware_Revision `6.5.3` and Vendor_Name **`Global Control 5 S.A.`** (also `Global Control 5`), and `RAC18-IP` (`1.10.0.10315`) with Vendor_Name `iSMA CONTROLLI S.p.A.`. So iSMA hardware can report the parent company's name; both match the bolt-on.

## Commissioning checklist

**MAC36NL / MAC36PRO**
1. Seat the SD card firmly; login failures trace back to SD seating [VERIFIED 27].
2. Connect Workbench (iC Workbench, or Workbench + iC Niagara Expansion Pack of the **same build**) to 192.168.1.123:3011, platform TLS, `tridium` / `niagara` [VERIFIED 6, 18, 53].
3. Install the licence file; without it the station will not run [VERIFIED 6].
4. Install `PlatDataRecoveryService` (required at commissioning from release 1.5; installed by default from N4.10) [VERIFIED 6, 18].
5. Check that the iSMA_IO JAR is current to avoid a false "points exceeded" [VERIFIED 29].
6. Set RS485 bias/termination: END at trunk ends, BIA on one device only, NONE elsewhere [VERIFIED 6].
7. Check RUN LED flashes at 1 Hz (station running) and ALM is off [VERIFIED 6].
8. Keep Program components below about 10 and make sure a NiagaraNetwork exists [VERIFIED 26].
9. Run CleanDist before a system upgrade. On a MAC36PRO at 4.10.6, go to 4.10.7 before 4.13.2 [VERIFIED 6, 28].
10. On a MAC36NL, plan for end of life: N4.15 is its last Niagara version, last buy 31 Dec 2026 [VERIFIED 52, distributor].

**I/O modules**
1. Set address (S1/S2), baud and protocol (S3) before power-up; changes apply after restart [VERIFIED 10, 14].
2. Configure UI types and outputs in iSMA Configurator; update firmware there (not over BACnet if HW < 2.0 or FW < 6.0) [VERIFIED 16].
3. If a Device ID is written by hand, record it: the switches no longer drive it [VERIFIED 10].
4. Decide the watchdog value (AV1) and failsafe states (40143-40150) with the supervisor's BACnet traffic in mind (it fires when no valid message arrives) [VERIFIED 10, 14].
5. Read frame counters 5101-5104 to confirm clean comms [VERIFIED 10].

**FCU**
1. Set CFG DIP 1 for 2-pipe or 4-pipe [VERIFIED 15].
2. Confirm `App_status` = 0 and `App_version` [VERIFIED 15].
3. Back up with FCU Updater after "Copy ... to NV" [VERIFIED 13].

**nEE (VAV14-IP / RAC18-IP)**
1. Bring nEE OS current with iC Tool (VAV14-IP needs >= 1.7.0; RAC18-IP problems below 1.4.1) [VERIFIED 41, 55].
2. Take a backup before any factory reset: on VAV14-IP a reset erases the built-in application [VERIFIED 42].
3. Set the Device Id (defaults from the serial number) and, on MS/TP, Max Master / Max Info Frames [VERIFIED 44].
4. Read the object list live; on the Universal FCU app rev 1.5 several points are MSV, not AV [VERIFIED 39].

**AAC20**
1. Check FW against the BACnet feature needed (3.4 / 4.5 / 5.0) [VERIFIED 32].
2. Set LocalDevice Object Identifier and change the default `AAC20BACnet` password [VERIFIED 34].
3. Add AV/BV/MSV points with a `BACnet Name` and `Object ID` for everything the supervisor must see [VERIFIED 35].

## Known problems

- MAC36 station crash needing a power cycle -> JAR / baja-rt mismatch (Workbench newer than the controller supports, or old modules copied over new ones on upgrade), "Subordinate schedule not found" after importing controller schedules into a supervisor, EmailService auth failures leading to an engine watchdog timeout, more than ~10 Program components (each adds a thread), or a missing NiagaraNetwork -> cleanDist and install the Workbench version listed for the controller, recreate the schedule import, remove an unused EmailService, reduce Program components [VERIFIED 26, distributor KB].
- Cannot log in to MAC36 platform -> not booted yet (wait at least 2 minutes for a solid RUN LED), SD card fault (red ALARM LED), S3 pin 6 ON (factory reset mode), all S3 ON with both rotaries at 0 (bootloader mode), long uptime (days or weeks), a PuTTY session left open with the default user at first commissioning, or IP discovery -> reseat card, check S3, clear the `sw` folder, close the console session. Default platform user `tridium` / `niagara`. A Turkish Windows locale breaks the Workbench install [VERIFIED 27, distributor KB].
- MAC36PRO upgrade 4.10.6 -> 4.13.2 fails -> no direct path -> upgrade to 4.10.7 first or reflash the golden image (save the station first) [VERIFIED 28].
- iSMA modules missing or mismatched in Workbench -> iC Niagara Expansion Pack version does not match the Workbench build -> install the EP for that exact build [VERIFIED 53].
- Station built on N4.14 (NewControllerStation 1.7 template) will not run on N4.10 or older -> TLS 1.3 -> build on the target version [VERIFIED 18, 28].
- MAC36PRO station fails to start -> RTC capacitor discharged, date mismatch -> check the clock; MAC-4058 fix is in release 1.4 [VERIFIED 28].
- MAC36PRO freezes -> NTP log overflow -> see release notes V1.4 [VERIFIED 28].
- MAC36PRO factory reset does not restore DHCP/TcpIp/802.1X -> known issue -> fixed in release 1.3 [VERIFIED 28].
- MAC36PRO SVG in Px does not show (release 1.3) -> install `svgBatik-wb` [VERIFIED 28].
- M-Bus driver Java exceptions on N4.14.0 (MAC-3438) [VERIFIED 18, 28].
- MAC36NL won't take Niagara 5 -> end of life, N4.15 is the last version -> move licence to a MAC36PRO (active SMA; for an already-purchased licence usually only iSMA-B-LIC-CHG-MAC) [VERIFIED 52, distributor].
- LocalIO values frozen (MAC-2197) -> fixed in iSMA IO Driver 2.4.0.0 [VERIFIED 18].
- False "points exceeded" while points are still free -> outdated iSMA_IO JAR -> install the latest iSMAIO file [VERIFIED 29, distributor blog].
- Unconnected UIs show resistance readings -> artifact noted in MAC36PRO release notes [VERIFIED 28].
- Station copy fails with "bad return code to commit file instance" (N4.6/4.7, bug fixed in 4.8) -> reboot the platform first, or clear the .bog Bog File Protection passphrase [VERIFIED 30].
- SNMP on UDP ports < 1024 failed (MAC-2717) -> fixed in 1.12; MS/TP high CPU fixed in release 1.3 [VERIFIED 18].
- MAC36NL in a hot panel -> rated 0-50 C, but only 0-40 C with HDMI in use [VERIFIED 6].
- MINI/MIX outputs drop to relinquish default -> watchdog fired (no valid BACnet message within AV1 seconds) and nulled all priority arrays -> keep valid BACnet traffic flowing (writes certainly count) or set watchdog 0 [VERIFIED 10].
- MINI/MIX HAND_STATUS IDs collide -> MSV 23-26 are reused across AO/BO/TO; AO HAND objects only on 4U4A-H(-IP) [VERIFIED 10].
- MINI/MIX AV counters lose precision above 16,777,216 -> they are floats. Accumulator objects `BIA-n_COUNTER` also exist; whether they avoid this is not documented [VERIFIED 10].
- Slave-mode module never discovered -> BACnet slave mode has no discovery; IP modules cannot be slaves [VERIFIED 10].
- I/O module never registers with BBMD -> BBMD IP left at default disables registration -> set it [VERIFIED 48].
- Point-name tag rule misses FCU/I/O points -> manuals mix spaces/underscores and typos (`Coolling_Valve`, `Visable`, `HAND_VALE`) -> normalise names and keep aliases [VERIFIED 37, 48; rule UNVERIFIED].
- Universal FCU points "moved" after an app update -> rev 1.5 (nEE 1.9) changed 8 AVs to MSVs -> rediscover the object list [VERIFIED 39].
- VAV14-IP cannot be downgraded / app gone after reset -> OS < 1.7.0 blocked; factory reset erases the built-in app -> restore from backup [VERIFIED 41, 42].
- RAC18-IP Modbus RTU client misbehaves -> typical on OS older than 1.4.1.7340; the ping register must be a "16-bit input or holding type" register and the ping address cannot be changed -> update OS, point the ping at a valid register [VERIFIED 25, 55, distributor KBs].
- RAC18-IP loses its IP after restore -> nEE 1.8 backup restored to a unit on 1.6 or earlier -> fixed in iC Tool 1.8.1 [VERIFIED 21].
- AAC20 BACnet feature missing -> FW below 3.4 (server), 4.5 (IP master) or 5.0 / HW 1.1 (MS/TP master) [VERIFIED 32].
- FCU Updater misses devices -> raise discovery timeout; at 9600 baud set USB-serial latency to 1 ms [VERIFIED 13].
- FCU stuck in bootloader -> upload interrupted -> upload latest firmware [VERIFIED 13].
- iSMA I/O used as expansion for Honeywell Optimizers -> possible Honeywell licensing restriction on that use (one forum thread: one commenter repeats a secondhand plan to block it through Modbus-port licensing, another reports MIX18 working on several jobs) [LIKELY 31].

## Sources

1. dealroom.co, IMI buys iSMA CONTROLLI for EUR 63m - https://dealroom.co/news/160530-imi-buys-building-automation-firm-isma-controlli-for-63m/
2. Memoori, IMI's EUR 63m deal - https://memoori.com/imis-63m-deal-targets-underserved-mid-sized-buildings/?amp=1
3. ControlTrends, Controlli and Global Control 5 merge - https://controltrends.org/hvac-smart-building-controls/building-automation-and-integration/06/controlli-s-p-a-and-global-control-5-s-a-merge-to-build-and-deliver-sustainable-and-complementary-solutions-for-the-bms-industry/
4. BACnet International, assigned vendor IDs - https://bacnet.org/assigned-vendor-ids/
5. BTL Listing 31115, iSMA Master Application Controller - https://bacnetinternational.net/btl/listings/isma%20controlli%20s.p.a./BTL_Listing_31115_iSMACONTROLLI_MasterApplicationController.pdf
6. iSMA-B-MAC36NL Manual (Innon) - https://downloads.innon.com/hubfs/downloads.innon.com/iSMA/iSMA-B-MAC36/Manuals/iSMA_B_MAC36_NL_Manual.pdf
7. iSMA-B-MAC36PRO installation manual - https://manuals.plus/ismacontrolli/isma-b-mac36pro-niagara-controller-manual
8. Innon, iSMA-B-MAC36PRO-250 product page - https://www.innon.com/products/isma-b-mac36pro-250
9. BTL Listing 30607, iSMA-B-AAC20 - https://www.bacnetinternational.net/btl/listings/isma%20controlli%20s.p.a./BTL_Listing_30607_GlobalControl5_iSMABAAC20.pdf
10. iSMA-B-MINI and MIX Series IO Manual BACnet V1.6 - https://arccontrol.ccontrols.com/pdf/io/iSMA-B-MINI_and_MIX_Series_IO_Manual_BACnet_V1.6.pdf
11. BTL product search - https://www.bacnetinternational.net/btl/search.php
12. BTL Listing 31312, nano EDGE ENGINE - https://bacnetinternational.net/btl/listings/isma%20controlli%20s.p.a./BTL_Listing_31312_iSMACONTROLLI_nanoEDGEENGINE.pdf
13. iSMA-B-FCU Updater Manual - https://downloads.innon.com/hubfs/downloads.innon.com/iSMA/iSMA-B-FCU/Manuals/iSMA_B_FCU_Updater_Manual.pdf
14. iSMA-B-MINI/MIX Modbus User Manual DMP262en rev 8 - https://manuals.plus/ismacontrolli/isma-b-minimix-intelligent-building-controls-manual-pdf
15. iSMA-B-FCU Application Manual - https://downloads.innon.com/hubfs/downloads.innon.com/iSMA/iSMA-B-FCU/Manuals/iSMA_B_FCU_Application_Manual.pdf
16. iSMA Configurator Manual V1.0 - https://arccontrol.ccontrols.com/pdf/io/iSMA_Configurator_Manual_V1.0.pdf
17. iSMA-B-AAC20 Modbus manual DMP231en V1.9 - https://downloads.innon.com/hubfs/downloads.innon.com/iSMA/iSMA-B-AAC20/Manuals/iSMA_B_AAC20_Modbus_DMP231en_V1.9_Manual.pdf
18. iSMA-B-MAC36NL Release Notes V1.14 - https://downloads.innon.com/hubfs/downloads.innon/iSMA/iSMA-B-MAC36/Release%20Note/iSMA-B-MAC36NL_Release_Notes_EN_V1.14.pdf
19. Niagara Jar iClib datasheet DBL684en - https://downloads.innon.com/hubfs/downloads.innon.com/iSMA/Niagara%20JAR/IC%20Lib%20Solution%20Library/Datasheet/Niagara_Jar_iClib_DBL684en_V1.0_Datasheet.pdf
20. Tridium Niagara Forum 2025 APAC deck - https://www.tridium.com/content/dam/tridium/en/documents/niagara-forum-2025/apac/tri-niagara-forum-apac-tech-top-down-niagara-system.pdf
21. iC Tool Release Notes V1.8.1 - https://downloads.innon.com/hubfs/downloads.innon/iSMA/iSMA-Tool/Release%20Notes/iC_Tool_Release_Notes_V1.8.1.pdf
22. iSMA-B-AAC20 LCD user manual - https://manuals.online/isma-controlli/controllers/isma-b-aac20/user-manual/z9lz
23. Forest Rock KB, Are RAC18-IP controllers N4 programmable - https://docs.forestrock.co.uk/are-rac18-ip-controllers-n4-programmable
24. Cochrane Supply, Niagara core licence for iSMA-B-MAC36PRO (L-1250) - https://www.cochranesupply.com/building-automation-systems/isma-controlli/accessories/niagara-core-license-for-isma-b-mac36proisma-b-mac36pro-l-1250.html
25. Forest Rock KB, RAC18-IP Modbus RTU client problem - https://docs.forestrock.co.uk/rac18-ip-modbus-problem-with-modbus-rtu-client-communication
26. Forest Rock KB, MAC36 station crash - https://docs.forestrock.co.uk/mac36-station-station-crash-powering-off-and-on
27. Forest Rock KB, MAC36 unable to log in to platform - https://docs.forestrock.co.uk/mac36-unable-to-log-in-to-platform
28. iSMA-B-MAC36PRO Release Notes V1.4 (Innon) - https://downloads.innon.com/hubfs/downloads.innon/iSMA/iSMA-B-MAC36/Release%20Note/iSMA-B-MAC36PRO_Release_Notes_EN_V1.4.pdf?hsLang=en
29. Innon blog, MAC controller exceeding points - https://blog.innon.com/troubleshooting-mac-controller-exceeding-points
30. Innon KB, bad code commit file - https://know.innon.com/bad_code_commit_file
31. r/BuildingAutomation "Honeywell Optimizers" (Redlib mirror) - https://redlib.cypherpunktools.com/r/BuildingAutomation/comments/1k54jx6/honeywell_optimizers/
32. iSMA-B-AAC20 BACnet User Manual V1.7 (firmware gates, object limits) - https://icdocs.ismacontrolli.com/aac20-bacnet/V1.7
33. AAC20 BACnet manual V1.7, BACnet Network - https://icdocs.ismacontrolli.com/aac20-bacnet/V1.7/bacnet-network
34. AAC20 BACnet manual V1.7, LocalDevice - https://icdocs.ismacontrolli.com/aac20-bacnet/V1.7/localdevice
35. AAC20 BACnet manual V1.7, AnalogValue (and Local Device Data Points) - https://icdocs.ismacontrolli.com/aac20-bacnet/V1.7/analogvalue
36. iSMA-B-AAC20 AHU Application User Manual V1.0, Network Variables - https://icdocs.ismacontrolli.com/en/aac20-ahu-app/V1.0/network-variables
37. iSMA-B-FCU Application manual V1.7, FCU Network Variables - https://icdocs.ismacontrolli.com/fcu-application/V1.7/fcu-network-variables
38. Universal FCU Application V1.5, Network Variables - https://icdocs.ismacontrolli.com/universal-fcu-app/V1.5/network-variables
39. Universal FCU Application V1.5 (revision history) - https://icdocs.ismacontrolli.com/universal-fcu-app/V1.5
40. RAC18-IP Software User Manual V1.10.0 - https://icdocs.ismacontrolli.com/rac18-ip/V1.10.0
41. VAV14-IP Software User Manual V1.4.0 - https://icdocs.ismacontrolli.com/vav14-ip/V1.4.0
42. VAV14-IP V1.4.0, BACnet objects / Modbus registers (and Default VAV Application) - https://icdocs.ismacontrolli.com/vav14-ip/V1.4.0/bacnet-objects-modbus-registers
43. nano EDGE ENGINE manual V1.7.0, AnalogDataPoint - https://icdocs.ismacontrolli.com/nee/V1.7.0/analogdatapoint
44. nano EDGE ENGINE manual V1.7.0, BACnet LocalDevice - https://icdocs.ismacontrolli.com/nee/V1.7.0/localdevice
45. RAC18-IP V1.10.0, Quick Start-up of BACnet - https://icdocs.ismacontrolli.com/rac18-ip/V1.10.0/quick-start-up-of-bacnet
46. MAC36 Local I/O manual V1.6, LocalIO Driver - https://icdocs.ismacontrolli.com/mac36-localio/V1.6/localio-driver
47. MAC36 Local I/O manual V1.6 - https://icdocs.ismacontrolli.com/mac36-localio/V1.6
48. Multiprotocol I/O Modules BACnet manual V1.12 (revision history, List of BACnet Objects) - https://icdocs.ismacontrolli.com/multiprotocol-io-bacnet/V1.12
49. iClib manual V1.1.0 - https://icdocs.ismacontrolli.com/en/iclib/V1.1.0
50. Multiprotocol I/O Modules BACnet manual V1.12, Conformance Statement - https://icdocs.ismacontrolli.com/multiprotocol-io-bacnet/V1.12/conformance-statement
51. MAC36 Start-up & Installation manual V1.15 - https://icdocs.ismacontrolli.com/mac36-start-up/V1.15
52. Forest Rock KB, MAC36NL end-of-life announcement - https://docs.forestrock.co.uk/mac36nl-end-of-life-announcement
53. iC Niagara Expansion Pack manual V1.0, System Requirements - https://icdocs.ismacontrolli.com/ic-niagara-exp/V1.0/system-requirements
54. iC Tool manual V1.10.0 (revision history) - https://icdocs.ismacontrolli.com/ic-tool/V1.10.0
55. Forest Rock KB, RAC18-IP OS problems with outdated versions - https://docs.forestrock.co.uk/rac18-ip-os-problems-with-outdated-versions
56. iSMA CONTROLLI documentation portal - https://icdocs.ismacontrolli.com/
57. AJ Bell news, IMI completes acquisition of iSMA CONTROLLI (1 Dec 2026) - https://www.ajbell.co.uk/news/articles/brief-imi-completes-acquisition-italy-based-isma-controlli
58. Tridium Niagara BACnet guide, docBacnet (Cochrane copy; partial read) - https://www.cochranesupply.com/media/assets/product/documents/Tridium/docBacnet.pdf
59. Shodan BACnet banners / product facet for query 'bacnet', retrieved 2026-12-13: https://www.shodan.io/search/facet?query=bacnet&facet=product (a third party's aggregate of what internet-exposed devices report as Model_Name; strings only, no hosts)
60. CervezaStallone/home-assistant-bacnet-integration, .github/tested_devices.json (telemetry from users' installs: Vendor_Name, Model_Name, Firmware_Revision as read), Dec 2026: https://github.com/CervezaStallone/home-assistant-bacnet-integration

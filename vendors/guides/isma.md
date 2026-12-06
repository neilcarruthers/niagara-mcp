iSMA CONTROLLI field guide: MAC36NL / MAC36PRO (Niagara 4 controllers with 36 onboard I/O), AAC20 (Sedona controller),
iSMA-B-FCU (fan coil), I/O modules (MINI, MIX/MAX, COMPACT), nano EDGE ENGINE room/VAV controllers, iSMA-B-LP room panels.
Supervisors: MAC36NL and MAC36PRO run a Niagara station (treat them like a JACE). Field devices: AAC20, FCU, nEE, I/O modules.
Ownership: iSMA CONTROLLI is NOT part of Sauter. It formed in May 2021 when Controlli S.p.A. (Italy) and Global Control 5 (GC5, Poland) merged [LIKELY 3]. IMI plc agreed on 7 Oct 2026 to buy it (EV EUR 63m); completion expected Q4 2026 but not confirmed closed [LIKELY 1, 2].
Naming: older docs/firmware say "Global Control 5 Sp. z o.o.", newer say iSMA CONTROLLI; expect both strings in the field [VERIFIED 10]. iSMA-B-LP is a room panel, not a PLC [VERIFIED 13].

## Identify it on the network

- BACnet vendor ID **826**, listed as `iSMA CONTROLLI S.p.a.` [VERIFIED 4]. It was GC5's ID, renamed; there is no separate GC5 entry [VERIFIED 4, 10].
- Do not match on Sauter (80) or IMI Hydronic (926); those are different vendor IDs [VERIFIED 4].
- MAC36NL/PRO may report Tridium's (or another) vendor ID instead of 826 because they run a Niagara station. Not confirmed; identify by `model-name` and `application-software-version` (Niagara build, e.g. 4.12.2.16) [UNVERIFIED].
- Not documented: exact `model-name` strings for MAC36NL, AAC20, FCU.

| Family | Models | What it is | BACnet profile / BTL |
|---|---|---|---|
| MAC36NL | iSMA-B-MAC36NL, -RS, -M | Niagara 4 controller, 36 I/O; host ID prefix `GC5-MACNL` | B-BC, BTL-31115, fw 4.12.2.16, rev 15 [VERIFIED 5, 6] |
| MAC36PRO | iSMA-B-MAC36PRO, -RS, -M | Newer Niagara controller, 16 UI / 4 DI / 8 DO relay / 8 AO; 64-bit Linux, 8 GB microSD | No BTL listing found [VERIFIED 7, 8]; quad-core 1.6 GHz / 2 GB RAM [LIKELY 8] |
| AAC20 | iSMA-B-AAC20, -D, -M, -LCD... | Sedona programmable controller | B-AAC, BTL-30607 at v6.0 (rev 16) and a v6.5 listing [VERIFIED 9, 11] |
| FCU | iSMA-B-FCU-LL, -HL, -HH | Pre-programmed (also programmable) fan coil | B-ASC, v2.7 [VERIFIED 11] |
| MINI I/O | 8U, 8I, 4I4O-H, 4U4O-H, 4U4A-H, 4O-H, 4TO-H (+ -IP) | Modbus/BACnet I/O | B-SA, v7.1 [VERIFIED 11] |
| MIX/MAX I/O | MIX18, MIX38, 24I, 12O-H (+ -IP) | Modbus/BACnet I/O | B-SA, v7.1 [VERIFIED 11] |
| COMPACT I/O | BMIO-0800, -8000, -0404, -4004, -4040, -0004, -00004, ...ETH | BACnet/Modbus I/O | B-SA, v7.1 [VERIFIED 11] |
| nano EDGE ENGINE | RAC18-IP, VAV14-IP (BTL-31312, v1.7.0); ZAC24-IP-D, UAC28-IP (v1.10.0) | Room/VAV/zone controllers on iSMA's own runtime, not Niagara | B-ASC, rev 19 [VERIFIED 11, 12] |

**Default device instances**
- MINI/MIX: `826 * 1000 + MAC` in MS/TP master mode, plus 128 more in slave mode (MAC 41 -> 826041 master / 826169 slave). Default **826001** [VERIFIED 10, 14].
- Once a Device ID is written, the rotary switches stop changing it; only "restore default settings" brings back MAC-based IDs [VERIFIED 10].
- FCU: 826 + three-digit MAC (MAC 83 -> 826083). Auto-binding derives slave IDs from the master (master 826101 -> slaves 826001..826005) [VERIFIED 15].
- iSMA tools assume a "default BACnet subnet 82600" when suggesting IDs from Modbus addresses [VERIFIED 13, 16].
- Rule of thumb: vendor 826 with instance 826000-826255 is almost certainly an I/O module or FCU at MAC = last three digits (minus 128 if slave) [UNVERIFIED].

**Services / objects worth knowing before you poll**
- MAC36NL: BACnet/IP with BBMD and Foreign Device, MS/TP, BACnet/SC hub, COV (incl. Property), Trend, Schedule, Calendar, router/BBMD config [VERIFIED 5].
- AAC20: objects AV, BV, MSV, Calendar, Schedule, Trend Log, Notification Class, Device only (no AI/AO/BI/BO; physical I/O appears as values). No COV BIBB [VERIFIED 9].
- nEE RAC18-IP / VAV14-IP: AI/AO/AV, BI/BO/BV, MSI/MSO/MSV, Network Port. RP/RPM/WP/WPM, DDB, DOB, DCC, RD only. **No COV, schedule or trend BIBBs: poll them** [VERIFIED 12].
- MINI/MIX: COV on AI, AO, BI, BO (binary on every change, analog on COV Increment) [VERIFIED 10].
- Max APDU and segmentation: not stated anywhere. Read `max-apdu-length-accepted` / `segmentation-supported` live.

## Addressing and MS/TP

### I/O modules (MINI/MIX)
- Address = S2 x 10 + S1 (0-99) [VERIFIED 10, 14].
- S3 bits 1-3 = baud: 000 user register, 001 76800, 010 4800, 011 9600, 100 19200, 101 38400, 110 57600, 111 115200 [VERIFIED 10, 14].
- S3 bits 4-5 = protocol: 00 Modbus RTU, 01 Modbus ASCII, **10 BACnet MS/TP master, 11 BACnet slave** [VERIFIED 10, 14].
- S3 bit 6 ON at power-up = factory reset. Switch changes take effect after restart [VERIFIED 10, 14].
- Serial defaults: user baud register 7680 (= 76800), 8 data bits, 1 stop, no parity, 0 ms delay, watchdog off [VERIFIED 14].
- Bias: Device property 3045 RS485_BIASING on MINI HW >= 2.0 [VERIFIED 10].
- BACnet slave mode has no discovery; IP modules do not support slave mode [VERIFIED 10].
- IP models default 192.168.1.123/24, gw 192.168.1.1, BACnet UDP 47808, Device ID 826001 [VERIFIED 14].

### MAC36NL
- One opto-isolated RS485 (second on -RS), up to 128 devices, Modbus RTU/ASCII and BACnet MS/TP, 2400-115200 baud, address 1-247. M-Bus only on -M [VERIFIED 5, 6].
- BTL lists MS/TP master at 9600-115200 [VERIFIED 5].
- Bias/termination switch: END (120 ohm + 680 ohm bias), BIA (bias only), NONE. Bias on one device per trunk only [VERIFIED 6].
- Two independent 10/100 Ethernet ports (ETH1 = eth0, ETH2 = eth1); acts as BACnet router/BBMD [VERIFIED 5, 6].

### AAC20 and nEE
- AAC20: MS/TP master 2400-115200 baud [VERIFIED 9]. nEE: MS/TP master 9600-115200 [VERIFIED 12].
- Not documented: AAC20 / nEE / FCU MAC setting method, max master, auto-baud.

### FCU
- MAC appears as the last three digits of the device instance (see above) [VERIFIED 15]. CFG DIP 1 = 2-pipe (ON) / 4-pipe (OFF, default) [VERIFIED 15]. Not documented: FCU baud selection.

## Programming workflow

### MAC36NL / MAC36PRO (Niagara)
- Engineer with **iC Workbench** or any Niagara Workbench plus the **iC Niagara Expansion Pack** (replaced `MAC36NL_files_installer` from release 1.11, Jul 2024). Recommended N4.15.2 [VERIFIED 18, 20].
- Connect to 192.168.1.123, platform port 3011 (platform TLS). No default station shipped [VERIFIED 6].
- A licence file is required or the station will not run. Licence software sits on the SD card, so moving the card moves the settings [VERIFIED 6].
- Onboard I/O via the **iSMA IO Driver** (`LocalIO` component, `DigitalUniversalInput` etc.) [VERIFIED 18].
- Upgrade: get the zip from iSMA support, close Workbench, run the included `.bat`, open platform, Commissioning Wizard, "Upgrade All Out of Date", reboot, check Platform Administration. **CleanDist before a system upgrade** [VERIFIED 6].
- MAC36PRO licensing: Niagara core licence by point count (e.g. iSMA-B-MAC36PRO-L-1250) [LIKELY 24].
- Library: "iC Lib" Niagara library of HVAC application blocks; contents not reviewed [LIKELY 19].

### AAC20 (Sedona) and nano EDGE ENGINE
- **iC Tool** (free): wire sheet, Kit Manager, schedules, trends, Multi Device Manager, backups; BACnet discovery from 1.6.0, USB programming from 1.7.0. Successor to "iSMA Tool" [VERIFIED 17, 21, 22].
- Sedona kits are imported into iC Tool / iSMA Tool and uploaded with **Kit Manager** [VERIFIED 17, 22].
- RAC18-IP from Niagara Workbench uses the **nE2 Link** extension; the RAC18-IP does not host a Niagara station [LIKELY 23].

### FCU
- Pre-programmed application; configure/update with **FCU Updater** [VERIFIED 13, 15].
- Before restore: "Copy values from NV to default/User". Before backup: "Copy ... to NV" (FCU FW >= 2.3, Updater >= 2.5.1) [VERIFIED 13].

### I/O modules
- Set address/baud/protocol on the switches, then configure with **iSMA Configurator** [VERIFIED 16].

## Tools and files

| Tool | Targets | Notes |
|---|---|---|
| iC Workbench | MAC36NL/PRO | iSMA-branded Niagara Workbench. Builds 4.10.11.12, 4.13.3.48, 4.14.3.24, 4.15.2.38 [VERIFIED 18, 20] |
| iC Niagara Expansion Pack | Any Niagara Workbench | Adds iSMA modules. 4.10.11.7 / 4.13.3.1 / 4.14.3.1 / 4.15.2.1 [VERIFIED 18, 20] |
| iSMA IO Driver | MAC36NL onboard I/O | v2.4.0.0 fixes frozen LocalIO values [VERIFIED 18] |
| iC Tool | nEE, AAC20 (Sedona) | Latest 1.8.1 (2 Feb 2026) [VERIFIED 21] |
| nE2 Link | RAC18-IP from Workbench | [LIKELY 23] |
| iSMA Configurator (Windows, free) | MIX, MINI (+IP), FCU, LP, 2D1B, 2D, AAC20(-LCD), W0202, MG-IP | Discover/configure over RS485 (Modbus RTU / MS/TP), IP or USB; firmware update except FCU/AAC20; saves a project file, format not documented [VERIFIED 16] |
| FCU Updater (Windows) | FCU, LP | USB, RS485, or IP via gateway (iSMA Modbus Tunnel or MAC36NL). Project file `config.iSMA`; backups in `Backup_<timestamp>` folders. Needs 32-bit Oracle Java [VERIFIED 13] |

- No CSV/Excel point-list export documented for any iSMA tool; MAC36 export uses standard Niagara features [UNVERIFIED].
- Not documented: iC Tool and iSMA Configurator project file formats.

## Priorities and overrides

- MINI/MIX I/O: priority arrays exist on AO, BO, TO and PWM objects [VERIFIED 10].
- **Watchdog**: AV1 `WATCHDOG` (seconds, 0 = off). When it fires, the module **nulls every priority array** and outputs go to Relinquish_Default [VERIFIED 10]. A supervisor that writes once and stops refreshing will see outputs drop [VERIFIED 10].
- Not documented: which priority iSMA tools, FCU logic or nEE logic write at.
- FCU points are all AVs/BVs (setpoint AV1, FCU_Mode AV4 etc.) [VERIFIED 15]; whether they are commandable (priority array) is not documented.
- MAC36NL/PRO: behaves as a Niagara station; priorities follow the Niagara BACnet driver [UNVERIFIED].
- For niagara-mcp (writes at priority 8 by default): before an override on an I/O module, read AV1 `WATCHDOG`. If > 0, the override will vanish when the watchdog fires unless something keeps rewriting it. Release at 8 when done; do not expect the module to hold it across a watchdog event [UNVERIFIED, inferred from 10].

## Diagnostics

| Device | What to read | Notes |
|---|---|---|
| MINI/MIX (BACnet) | AV0 `UP_TIME` (s), AV1 `WATCHDOG`; Device props 5101 valid frames for this device, 5102 valid frames not for it, 5103 error frames, 5104 transmitted frames | ReadProperty on the Device object [VERIFIED 10]. Uptime drop = reboot [UNVERIFIED] |
| MINI/MIX (BACnet) | Device props 3020 HW_VERSION, 3030 VERSION_TYPE, 3045 RS485_BIASING, 3084 BAUD_RATE, 3085 USER_BAUD_RATE, 3101-3105 IP/mask/gw/HTTP/UDP port, 5001 WATCHDOG | [VERIFIED 10] |
| MINI/MIX (Modbus) | 30004/30006/30008 received/error/sent frames (32-bit), 30012 uptime, 30001 firmware + type, 30130 HW x10, 30131 MAC | Reset on power cycle or comm change [VERIFIED 14] |
| FCU | `App_status` (Device prop 5002 / Modbus 99: 0 OK; 253/254/255 yield/restart/hibernate), `Slave1_Active`..`Slave5_Active` (BV96..), `App_version` (AV106), `Dip_Switch_Configuration` (AV105) | [VERIFIED 15] |
| AAC20 Modbus networks | Total Polls, Timeouts, Errors, Busy Time, Average Poll Time; Reset Stats action | Sedona slots, not BACnet objects [VERIFIED 17] |
| MAC36NL/PRO | Standard Niagara platform/station health | No iSMA-specific BACnet health objects documented [UNVERIFIED] |

**MAC36NL LEDs** [VERIFIED 6, 18]
- RUN solid = Linux up; fast flash = platform up; 1 Hz = station running.
- ALM red = no SD card / SD error; from release 1.4 also station fault/stop.

**MAC36NL debug console**: mini-USB, 115200 8N1 [VERIFIED 6].

**Default object names (MINI/MIX)** [VERIFIED 10]: AI0..7 = `UI-1`..`UI-8` (UI1 = AI0), AO0..5 = `AO-1`..`AO-6`, BI0..11 = `BI-1`..`BI-12`, BO0..11 = `BO-1`..`BO-12` (4TO-H: `TO-1`..`TO-4` = BO0..3, PWM = AO0..3), BV0..7 `UI-n_DRY_CONTACT`, AV2..13 `BI-n_COUNTER`, Accumulator 0..11 `BIA-n_COUNTER`, AV14..21 `UI-n_FILTER`, MSV1..8 UI config, MSV9..16 UI resolution, MSV17..22 AO/TO config, MSV23..26 HAND_STATUS. Names are positional, so tags must come from the integrator's mapping.

**FCU application points** [VERIFIED 15]: Occupancy_Mode AV0 (0 Unocc / 1 Occ / 2 Standby), Setpoint AV1, Setpoint_Offset AV2, Fan_Mode AV3, FCU_Mode AV4 (0 Off / 1 Auto / 2 Heat / 3 Cool / 4 Fan), Net_Temperature AV6, FCU_Test_Mode AV37, Effective Setpoint AV100, Occupancy Status AV101 (3 = Forced Occupied), Fan Status AV102, Heating_Valve/Cooling_Valve/Fan Value AV110-112, S1_Return/S2_Supply/S3_Space_Temperature AV113-115, Offset_In_Occupied_Only BV0. Modbus = AV ID + 100; BV coil = ID + 1200. Tag by name, not object type.

## Web and other APIs

### MINI/MIX Modbus (DMP262en rev 8) [VERIFIED 14]
- Status: 30001 fw + type, 30002 address, 30003 baud/protocol, 30015 hand status, 30016/30017 DI / UI-as-digital, 30071-30099 UI mV and deg C x10, 30103-30118 resistance.
- Control: 40001 device action (511 reset, 767 reload, 1023 defaults, 1279 bootloader), 40018/40019 DO / AO-as-digital, 40121-40126 AO mV, 40136-40141 serial settings + watchdog, 40143-40150 failsafe states, 40151-40167 UI config.
- Function 0x2B returns VENDOR_NAME, MODEL_NAME, FW_VERSION, HOMEPAGE.
- IP models: HTTP 80, Modbus TCP 502, **web login `platform` / `1000`**.

### AAC20 Modbus [VERIFIED 17]
- Registers 0-999 controller, 1000-2999 user application; 0-based; TCP 502; 16 sockets (3 reserved: Modbus server, SOX, web). Full register table not reviewed.
- Not documented: AAC20 default IP, SOX port, credentials (only LCD menu password `1000` found).

### MAC36NL / MAC36PRO
- Default IP 192.168.1.123/24, gw/DNS 192.168.1.1, hostname `MACNL`, platform port 3011, platform login `tridium` / `niagara`; passphrase resets to `niagara` after N4.8 upgrade on HW 2.1+ [VERIFIED 6].
- Web UI, oBIX, MQTT, SNMP, HTTP are Niagara features, not an iSMA API [LIKELY 8].
- MAC36PRO default IP/credentials assumed same as MAC36NL; not confirmed.

### nano EDGE ENGINE
- BACnet/IP and Modbus RTU client exist; no REST/MQTT API documentation found [UNVERIFIED].

## Commissioning checklist

**MAC36NL / MAC36PRO**
1. Seat the SD card firmly; login failures trace back to SD seating [VERIFIED 27].
2. Connect Workbench (iC Workbench or Workbench + iC Niagara Expansion Pack matching the station's N4 version) to 192.168.1.123:3011, platform TLS, `tridium` / `niagara` [VERIFIED 6, 18].
3. Install the licence file; without it the station will not run [VERIFIED 6].
4. Install `PlatDataRecoveryService` (required at commissioning from release 1.5; installed by default from N4.10) [VERIFIED 6, 18].
5. Check that the iSMA_IO JAR is current to avoid a false "points exceeded" [VERIFIED 29].
6. Set RS485 bias/termination: END at trunk ends, BIA on one device only, NONE elsewhere [VERIFIED 6].
7. Check RUN LED flashes at 1 Hz (station running) and ALM is off [VERIFIED 6].
8. Keep Program components below about 10 and make sure a NiagaraNetwork exists [VERIFIED 26].
9. Run CleanDist before a system upgrade [VERIFIED 6].

**I/O modules**
1. Set address (S1/S2), baud and protocol (S3) before power-up; changes apply after restart [VERIFIED 10, 14].
2. Configure UI types and outputs in iSMA Configurator; update firmware there (not over BACnet if HW < 2.0 or FW < 6.0) [VERIFIED 16].
3. If a Device ID is written by hand, record it: the switches no longer drive it [VERIFIED 10].
4. Decide the watchdog value (AV1) and failsafe states (40143-40150) with the supervisor's write refresh in mind [VERIFIED 10, 14].
5. Read frame counters 5101-5104 to confirm clean comms [VERIFIED 10].

**FCU**
1. Set CFG DIP 1 for 2-pipe or 4-pipe [VERIFIED 15].
2. Confirm `App_status` = 0 and `App_version` [VERIFIED 15].
3. Back up with FCU Updater after "Copy ... to NV" [VERIFIED 13].

## Known problems

- MAC36 station crash -> JAR vs core version mismatch, broken supervisor schedule links ("Subordinate schedule not found"), EmailService auth failure leading to engine watchdog timeout, more than ~10 Program components, or missing NiagaraNetwork -> cleanDist, reinstall, reduce Program components [VERIFIED 26].
- Cannot log in to MAC36 platform -> SD card seating, DIP S3 pin 6 flipped while powered (factory reset), memory on long-running units, or IP discovery -> reseat card, check S3, clear the `sw` folder [VERIFIED 27].
- MAC36PRO upgrade fails -> there is no direct 4.10.6 to 4.13.2 upgrade path [VERIFIED 28].
- Station built on N4.14 (NewControllerStation 1.7 template) will not run on N4.10 or older -> TLS 1.3 -> build on the target version [VERIFIED 18, 28].
- MAC36PRO station fails to start -> RTC capacitor discharged, date mismatch. Fix not documented in the research; check the clock first [VERIFIED 28].
- MAC36PRO freezes -> NTP log overflow -> see release notes V1.4 [VERIFIED 28].
- MAC36PRO factory reset does not restore DHCP/802.1X -> known issue in release notes [VERIFIED 28].
- M-Bus driver Java exceptions on N4.14.0 (MAC-3438) [VERIFIED 18, 28].
- LocalIO values frozen (MAC-2197) -> fixed in iSMA IO Driver 2.4.0.0 [VERIFIED 18].
- False "points exceeded" on local I/O -> outdated iSMA_IO JAR -> update the JAR [VERIFIED 29].
- Unconnected UIs show resistance readings -> artifact noted in MAC36PRO release notes [VERIFIED 28].
- Station copy fails with "bad return code to commit file instance" (N4.6/4.7) -> reboot or clear the bog passphrase [VERIFIED 30].
- SNMP on UDP ports < 1024 failed (MAC-2717) -> fixed in 1.12; MS/TP high CPU fixed in release 1.3 [VERIFIED 18].
- MAC36NL in a hot panel -> rated 0-50 C, but only 0-40 C with HDMI in use [VERIFIED 6].
- MINI/MIX outputs drop to relinquish default -> watchdog fired and nulled all priority arrays -> keep the supervisor rewriting or set watchdog 0 [VERIFIED 10].
- MINI/MIX HAND_STATUS IDs collide -> MSV 23-26 are reused across AO/BO/TO; AO HAND objects only on 4U4A-H(-IP) [VERIFIED 10].
- MINI/MIX AV counters lose precision above 16,777,216 -> they are floats. Accumulator objects `BIA-n_COUNTER` also exist; whether they avoid this is not documented [VERIFIED 10].
- Slave-mode module never discovered -> BACnet slave mode has no discovery; IP modules cannot be slaves [VERIFIED 10].
- RAC18-IP Modbus RTU client misbehaves -> bugs before nEE OS 1.4.1.7340; ping register must be a 16-bit input or holding register -> update OS [LIKELY 25].
- RAC18-IP loses its IP after restore -> nEE 1.8 backup restored to a unit on 1.6 or earlier -> fixed in iC Tool 1.8.1 [VERIFIED 21].
- FCU Updater misses devices -> raise discovery timeout; at 9600 baud set USB-serial latency to 1 ms [VERIFIED 13].
- FCU stuck in bootloader -> upload interrupted -> upload latest firmware [VERIFIED 13].
- iSMA I/O used as expansion for Honeywell Optimizers -> possible Honeywell licensing restriction on that use (one forum thread) [LIKELY 31].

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

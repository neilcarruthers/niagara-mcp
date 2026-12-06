Distech Controls field guide: ECLYPSE IP controllers (ECY-S1000, APEX, ECY-303, ECY-400, ECY-600, and connected ECY-VAV / ECY-STAT / ECY-CSC / ECY-TU-203), legacy ECB BACnet MS/TP controllers, ECL LonWorks controllers, EC-gfxProgram, EC-Net and its Support Pack, the ECLYPSE REST API, and the Atrius / Facilities link.
Niagara-based: EC-Net (EC-BOS, EC-Net Pro, EC-Net Facilities, which was formerly called EC-Net 4) [VERIFIED 16,18,23,24]. Field controllers: ECLYPSE (BACnet B-BC, routes IP to MS/TP), ECB (B-ASC on MS/TP), ECL (LonWorks, not BACnet) [VERIFIED 12,13,18,19].
Naming notes: "ECY" = ECLYPSE. In the EC-Net Support Pack, "Bcp" devices talk REST, not a "BCP" protocol; the prefix is historical [VERIFIED 18]. Allure sensors use a proprietary RS-485 subnet on RJ-45, not BACnet [VERIFIED 9,19].
Acuity-branded ECLYPSE variants (nLight ECLYPSE, ECLYPSE A1000) still report "Distech Controls Inc." [VERIFIED 13,14]. No Distech "Spaces" product or API was found.

## Identify it on the network

- Vendor IDs: **364 = "Distech Controls Inc."**, **332 = "Distech Controls SAS"** (France) [VERIFIED 1].
- North American ECB and ECY use 364; the default instance formula is built on it [VERIFIED 7,11]. Not documented: whether any EU product reports 332.
- **Default device instance = 364 x 1000 + MAC** (MAC 37 -> 364037) on ECB and ECLYPSE MS/TP; can be changed after commissioning [VERIFIED 7,11]. If an instance is 364000 + n, n is probably the MAC.
- Max APDU: not in the readable PICS; read it from the device [VERIFIED 13,14].

| Family | Models | Profile | Data links / notes | Tag |
|---|---|---|---|---|
| ECLYPSE system | ECY-S1000, APEX, ECY-303 / -303-M3, ECY-400, ECY-600 | B-BC (BTL listed) | S1000: BACnet/IP, BACnet/SC, MS/TP, MQTT, Modbus RTU/TCP, M-Bus, REST; IP-MS/TP-SC routing, BBMD. ECY-303: IP only, REST, Modbus on -M3 | [VERIFIED 10,19,20] |
| ECLYPSE connected | ECY-VAV, ECY-STAT, ECY-CSC, ECY-TU-203 | B-BC per user guides (not BTL-checked per model) | BACnet/IP, Wi-Fi | [VERIFIED 25,26] |
| ECLYPSE A1000 (Acuity) PICS | ECYA1000 24 SVS / 24 BAC SVS | B-BC, rev 14, fw 1.14.17053.1 | Segmentation window 255; MS/TP master 9600-115200; IP-MS/TP router | [VERIFIED 13] |
| nLight ECLYPSE PICS | 701-00092/94/96/98-001 | B-BC, rev 14, fw 1.14.15306.1 | Window 255; MS/TP 9600-115200; BBMD; Annex H tunnelling router | [VERIFIED 14] |
| ECB (legacy) | ECB-VAV, -VAV-N, -VAVS, -VAVS-O, -VVTS, -103, -203, -253 (BTL-30229) | B-ASC, rev 9, fw 1.2.13337.1 (Dec 2013) | MS/TP master 9600/19200/38400/76800 | [VERIFIED 12] |
| ECB AAC / ASC series | BTL-31023, BTL-31024 | Listings exist, not read | | [VERIFIED 15] |
| ECL | ECL-103, ECL-VAV, ECL-PTU | LonWorks; EC-Net reaches them through LONWORKS | | [VERIFIED 18] |

- ECLYPSE BTL-31198 exists; its contents (revision, BACnet/SC) were not read [VERIFIED 15].

### Proprietary properties (ECLYPSE A1000 PICS) [VERIFIED 13]
| ID | Property | ID | Property |
|---|---|---|---|
| 1000 | COV_Min_Send_Time | 1004 | COV_Period |
| 1001 | Time_To_Next_State | 1005 | Ramp_Time |
| 1002 | Next_State | 1006, 1007 | Saturation limit enables |
| 1003 | Saturation_Time | 1011 | LoopDeadband |

- Which objects carry which property: not readable. No proprietary object types seen [VERIFIED 13].
- COV: COV BIBBs are listed as "not required for B-BC", but objects carry COV_Increment, COV_Period and COV_Min_Send_Time and Device has Active_COV_Subscriptions. Confirm DS-COV-B per firmware [VERIFIED 13 for the properties].

### ECB-VAV object counts [VERIFIED 21]
- AV: 25 commandable + 75 non-commandable. BV: 10 + 40. MSV: 10 + 40.
- 8 PID loops, 2 Schedules, 1 Calendar.
- Non-commandable values have no priority array.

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
- ECB-VAV ships with VAV sequences, chosen from an Allure EC-Smart-Vue or from EC-Net via `dcgfxApplications` [VERIFIED 21]. Object names: not published.
- ECY-303 ships with rooftop-unit applications and graphics [VERIFIED 20]. Names not available.
- Distech has a "Preloaded applications" page for selected ECB, ECL and ECLYPSE controllers [VERIFIED 27]; point lists not read.
- For tagging: EC-Net "Create Points" copies the EC-gfxProgram block description into the proxy point description, so block descriptions are the best human-readable source [VERIFIED 16].

## Tools and files

| Tool / item | Notes | Tag |
|---|---|---|
| EC-gfxProgram | Project file extension **not documented**; ".gfx" is a guess | [UNVERIFIED] |
| EC-Net Support Pack (N4) | -wb, -rt, -ux `.jar` modules plus `.dist` files under `C:\Niagara\EC-Net4-[version]\Distech Controls Files`; minimum Niagara 4.1.27.20 | [VERIFIED 18] |
| ECLYPSE web UI | Backup and Restore, Licenses, firmware update (also for I/O extension modules), Export Audit Log, Extensions, IoT Configuration (Docker example), BLE | [VERIFIED 7,10] |
| ECLYPSE backup | File extension and container **not documented** | [UNVERIFIED] |
| Atrius modules | `dcBuildingOS-rt.jar`, `dcBuildingOS-wb.jar`; Niagara 4.4.73.24+ | [VERIFIED 23] |

### EC-Net Support Pack [VERIFIED 18]
- WizardService runs the REST, MS/TP and RADIUS wizards; TLS 1.2/1.3 to ECB/ECL added in v1.1 (Feb 2025).
- BcpBacnetDevice is the recommended device type for Distech gear.
- Proxy sync modes: Disabled, UpdateToDev, Mirror. Synchronizes schedules. BcpWeatherExport broadcasts weather.
- Code sync writes a backup of code and points to the station File space.
- Licensing: none needed when the Niagara brandID is `distech` or `distechEU`; other brandIDs need a Distech licence tied to the Host ID. Going over point or device limits disables WizardService, RestService and RadiusService.

### Points list
- No CSV/Excel points-list export documented for EC-gfxProgram or ECLYPSE. Use the REST object listing (`GET .../local/objects`) instead [VERIFIED 5 that the endpoint exists].

## Priorities and overrides

- EC-Net Support Pack "BcpTuningPolicy" turns off Write On Start, Write On Up and Write On Enabled so the EC-BOS does not overwrite controller values [VERIFIED 18].
- EC-Net reads the whole priority array with read-property-multiple when polling, so field overrides show [VERIFIED 18].
- Not documented: which priority EC-gfxProgram logic writes at.
- ECB non-commandable AV/BV/MSV have no priority array; only the commandable ones (25 AV, 10 BV, 10 MSV on ECB-VAV) take a priority write [VERIFIED 21].
- ECLYPSE REST: how (or whether) a write priority is passed is not documented.
- What this means for niagara-mcp (default priority 8): read the object's Priority_Array before writing. If the property is absent the object is non-commandable (as on ECB non-commandable values [VERIFIED 21]); a write then has no slot to relinquish later [UNVERIFIED general BACnet behaviour]. Because the controller-side priority is unknown, check after writing that 8 is actually the active slot.

## Diagnostics

### ECB status LED [VERIFIED 11]
| Pattern | Meaning |
|---|---|
| Long-long-long | No BACnet token received |
| Short-short-long | Brown-out |
| Short-long | Invalid MAC (0 or above Max Master) |
| Continuous fast | Firmware upgrade in progress |
| Off | Normal |

### ECLYPSE
- Web menus BACnet Settings > Diagnostics and Network Settings > Network Diagnostics exist; contents not read [VERIFIED 10].
- REST info endpoints `GET /info`, `/info/device`, `/info/bacnet` exist; response schema not available [VERIFIED 5].
- Not documented: BACnet objects for CPU, memory or battery. Use the REST `/info` endpoints or Device object properties.

### Trunk check
- A silent trunk with every device on AUTO baud is a known cause; fix one device's baud [VERIFIED 11].

## Web and other APIs

### ECLYPSE REST API
- Docs: public wiki at https://wiki.distech-controls.com/RestAPI [VERIFIED 2]. Page bodies render in JavaScript, so only titles and descriptions were read.
- Base: `https://<controller>/api/rest/v1/...`; Distech's CloudRelay README shows `GET https://10.0.0.1/api/rest/v1/info` [VERIFIED 6].
- Auth: **HTTP Basic** [VERIFIED 3,6]. Users come from web UI User Management (local or RADIUS) [LIKELY 10].
- Responses: "appropriate HTTP status codes for every request" [VERIFIED 4]; JSON body [LIKELY 6].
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
10. EC-Net: install a Support Pack that matches the JACE/EC-Net version (mismatch gives "Not Licensed"); on non-Distech JACEs use the Unified Package; check the JACE 9000 Host ID has the "SD" prefix before ordering licences [VERIFIED 28].
11. EC-Net: use BcpBacnetDevice, keep BcpTuningPolicy (no write on start/up/enabled), and on big ECLYPSE jobs pick UpdateToDev or Mirror sync to cut overreading [VERIFIED 18].
12. VAV startup: the ECLYPSE Commissioning Solution can run VAV/PTU startup automatically, a percentage of boxes at a time so safeties do not trip, and email reports [VERIFIED 29; time savings are a vendor claim].
13. After syncing code, confirm the station and controller hold the same EC-gfxProgram version [VERIFIED 16].

## Known problems

- Whole MS/TP trunk silent -> every ECB set to AUTO baud -> fix the baud on at least one device [VERIFIED 11].
- ECB short-long blink, not on the network -> MAC 0 or above Max Master -> set a MAC 1-127 below Max Master, power-cycle [VERIFIED 11].
- ECLYPSE lost its licence -> 20-second factory reset clears it -> restore from the licence backup made in the web UI [VERIFIED 9].
- EC-gfxProgram asks which program to keep -> station and controller copies of the ECY project differ -> pick the right one; use the backup option to save both first [VERIFIED 16].
- Debug session keeps dropping -> EC-Net load manager interrupts it on a heavily loaded station -> reduce station load or debug off-peak [VERIFIED 16; fix UNVERIFIED].
- REST, Wizard or RADIUS service stopped with no clear alarm -> EC-Net Support Pack licence point/device limit exceeded -> remove points and do a manual licence refresh (removal does not trigger a re-check; checks run at boot, hourly and when points are added) [VERIFIED 18].
- High CPU / overreading on large ECLYPSE jobs -> proxy sync reading too much -> use UpdateToDev or Mirror sync mode [VERIFIED 18].
- "Not Licensed" on a genuine JACE -> Support Pack version does not match the JACE -> install the matching pack [VERIFIED 28].
- Wizard will not launch on GEN2 ECY after installing the Support Pack on a non-Distech JACE -> use the Unified Package [VERIFIED 28].
- Licence will not apply on a JACE 9000 -> Host ID missing the "SD" prefix -> use the full Host ID with "SD" [VERIFIED 28].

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
15. BTL listings 31198 / 31023 / 31024 (titles seen, not read): https://bacnetinternational.net/btl/listings/distech%20controls%20inc./BTL_Listing_31198_DistechControls_ECLYPSE.pdf ; https://bacnetinternational.net/btl/listings/distech%20controls,%20inc./BTL_Listing_31023_DistechControls_ECBAACSeries.pdf ; https://bacnetinternational.net/btl/listings/distech%20controls,%20inc./BTL_Listing_31024_DistechControls_ECBASCSeries.pdf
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

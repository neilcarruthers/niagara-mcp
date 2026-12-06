Phoenix Contact building automation field guide: Emalytics (Phoenix's Niagara-based BMS brand), ILC 2050 BI / BI-L and
ILC 2250 BI / BI-L controllers on Inline I/O, CATAN C1 modular room/building controller, and PLCnext Control (general PLC).
Niagara-based: ILC 2050 BI(-L) and ILC 2250 BI are Niagara 4 controllers engineered in Workbench/Emalytics; treat them like a JACE.
Not Niagara: PLCnext Control (IEC 61131 / Linux PLC, no native BACnet). CATAN C1: whether it runs Niagara on-device is not confirmed.
Naming correction: the ILC 2050 BI is NOT a PC Worx PLC with a BACnet configurator. Its datasheet says "Programming tool: Emalytics",
"Programming languages: Niagara Framework" [VERIFIED 7]. No PC Worx BACnet configurator was found for any current product [UNVERIFIED].
Background: Phoenix bought SYSMIK GmbH Dresden in 2015; that is why the factory login is `sysmik` and the I/O driver is `SysMikScaIo` [VERIFIED 3, 4].

## Identify it on the network

- BACnet vendor ID **226**, listed as `Phoenix Contact GmbH & Co. KG` [VERIFIED 1].
- Do not confuse with **Phoenix Controls** (lab airflow), a different company with its own BTL listings [VERIFIED 2].
- Whether an ILC 2050 BI station reports 226 or Tridium's vendor ID in its Device object: not found [UNVERIFIED]. Identify Niagara-based units by `model-name` and Niagara build, not vendor ID alone [UNVERIFIED].
- Not documented: exact `model-name` string for ILC 2050 BI; default device instance.

| Product | Art. no. | What it is | BACnet |
|---|---|---|---|
| ILC 2050 BI | 2403160 | Niagara 4 controller on Inline I/O. Cortex-A8 1 GHz, 1 GB RAM, 2 GB eMMC, Linux, 4x RJ45 (2 logical IP interfaces), 2x RS-485, USB-A, mini-USB, microSD, RTC. Up to 63 Inline modules | **B-BC**, BTL listed at 4.10.4.34 [VERIFIED 2, 7] |
| ILC 2050 BI-L | 2404671 | Same plus LonMark TP/FT-10 | B-BC (same listing) [VERIFIED 2, 8, 9] |
| ILC 2250 BI | 1541303 | Successor: quad-core, 63 I/O modules, secure boot / signed SW / TPM; retrofit replacement for ILC 2050 BI(-L); engineered with Emalytics / Niagara | No BTL listing found [VERIFIED 5, 10] |
| ILC 2250 BI-L | 1535543 | LON variant of 2250 BI | Not found [LIKELY 11] |
| CATAN C1 EN | 1371432 | Modular building controller (listed under the PLCnext Control family). 14 configurable I/O, 3x Ethernet, 2x RS-485, 2x USB-C, 2x SPE to Catan modules (DALI 4 lines; I/O 24 channels), KNX approved. Niagara licence SKUs `NC4-CATAN-xxx` | Not stated; no BTL listing found [VERIFIED 5, 12] |
| PLCnext Control | AXC F 1152/2152/3152 (e.g. 2404267) | General IEC 61131 / Linux PLC | **No native BACnet**; Phoenix staff say not on the roadmap (2020, 2021, reaffirmed Apr 2025) [LIKELY 13] |
| EMpro energy meters | EEM-MA390-R etc. | Energy meters | B-ASC, v2.0.0 [VERIFIED 2] |

- Max APDU, segmentation, COV: not published for ILC 2050 BI. As a Niagara station it follows the Niagara BACnet driver [UNVERIFIED]. Read `max-apdu-length-accepted` / `segmentation-supported` live.

## Addressing and MS/TP

### ILC 2050 BI / BI-L
- BACnet MS/TP runs on **COM1/COM2 only** (the two RS-485 ports) [VERIFIED 7].
- Factory IP 192.168.1.1 on X21 / LAN1 [LIKELY 16].
- Four RJ45 ports, two logical IP interfaces; switch port allocation 1+3, 2+2, 3+1 or 4+0, with RSTP status shown on the USB service page [VERIFIED 14; detail LIKELY 15].
- Not documented: MS/TP MAC range, baud options, max master, bias/termination switches. These are set in the Niagara MS/TP network as on any Niagara 4 host [UNVERIFIED].

### ILC 2250 BI and CATAN C1
- Not documented: default IP, credentials, MS/TP settings.

### PLCnext Control
- No BACnet MS/TP or BACnet/IP [LIKELY 13].

## Programming workflow

### ILC 2050 BI / 2250 BI (Niagara 4)
- Tool: **Niagara 4 Workbench / Emalytics** plus Phoenix OEM modules ("ILC-2050-BI OEM drivers/add-ons" from the product page) [VERIFIED 7, 16].
- Steps [LIKELY 16]:
  1. Install the Phoenix OEM drivers/add-ons into Workbench.
  2. Workbench > Open Platform with **Platform TLS** to 192.168.1.1, login `sysmik` / `intesa`. You are forced to create a new platform passphrase and account on first login.
  3. Commissioning Wizard: licence (`.license` file or Tridium server), runtime profiles (UX, WB), optional station, LAN1/LAN2 IPs, users, install modules, reboot.
- Inline I/O: Driver Manager > New > `SysmikScaIoNetwork`; Device Manager > Discover reads the connected terminals; add points. I/O appears as network > terminals ("Klemmen") > data points [VERIFIED 4].
- Licensing (Emalytics Controller, by data points): NC4-100, NC4-250 (2404194), NC4-500 (2404195), NC4-1250 (2404196), POINTS-1250 (2404201); each needs an SMA (e.g. NC4-250-SMA-1YR 2404204). Supervisor licences SUP-1, SUP-100 etc. "Pay-per-use" by connected points [VERIFIED 6, 27].
- No Phoenix-standard HVAC application or point naming found [VERIFIED 4]. Emalytics claims to normalise data from all trades (each point defined once); no published tag dictionary [VERIFIED 6].

### PLCnext Control
- Tool: **PLCnext Engineer**. Only PLCnext Engineer, a Software Package via Device and Update Management, or FTP can deploy projects; no CLI for `.pcwex` [LIKELY 21].

## Tools and files

| Tool | Use | Files |
|---|---|---|
| Niagara 4 Workbench / Emalytics + Phoenix OEM modules | ILC 2050/2250 BI, Catan | Standard Niagara (`.bog`, `.dist`, `.jar`) [tool VERIFIED 7, 16; formats UNVERIFIED for Phoenix-specific] |
| `SysMikScaIo` driver kit (`SysmikScaIoNetwork`) | Inline I/O on ILC 2050 BI | Discover terminals in Device Manager [VERIFIED 4] |
| PLCnext Engineer | PLCnext Control | Project `.pcwex` [LIKELY 21]; archive `*.pcweax` and `*.plcnax2` (both in Phoenix help; which version switched is UNVERIFIED); libraries `*.plcnlx2` (current) / `*.pcwlx` (legacy); OPC UA client config `*.opcua` [VERIFIED 17, 18, 19] |
| PLCnext Engineer export/import | PLCnext Control | Export IEC 61131-10 XML, AutomationML, "PLCnext Engineer Software Package" (zip); import PLCopen XML 1.01. No variables CSV import/export documented [VERIFIED 20] |
| PC Worx | Legacy ILC 1xx/3xx PLCs | Not researched; no BACnet relevance found [UNVERIFIED] |

## Priorities and overrides

- ILC 2050/2250 BI: not published. As Niagara 4 stations, priority behaviour follows the Niagara BACnet driver [UNVERIFIED].
- Not documented: which BACnet priorities Phoenix/Emalytics Niagara applications write at.
- PLCnext: no BACnet, so no priority array. REST writes simply set the variable value [VERIFIED 23].
- For niagara-mcp (writes at priority 8 by default): treat an ILC BI like any JACE. Before overriding, read the Priority_Array to see what already holds the point; release at 8 when done [UNVERIFIED].
- USB service page can force Inline DOs ON/OFF/AUTO directly, outside BACnet [VERIFIED 14; detail LIKELY 15]. Check it is back to AUTO when you leave.

## Diagnostics

### ILC 2050 BI USB service page
- Connect mini-USB (USB OTG), browse `http://172.16.0.10:8080`, log in with platform credentials [VERIFIED 14].
- Shows host ID, software versions, Niagara runtime status, port IPs, time source, switch port allocation and RSTP status, and **live Inline I/O** (DI, RTD, AI/AO values, manual DO force ON/OFF/AUTO) [VERIFIED 14; detail LIKELY 15].
- Useful for IP, host ID and I/O test without Workbench [VERIFIED 14].
- Manual also covers a system shell, SFTP server, startup website, Niagara daemon and an "I/O server" [VERIFIED 9].

### Station health
- Standard Niagara platform/station health (CPU, heap) [UNVERIFIED]. No Phoenix-specific BACnet health objects documented.

### Hardware limits
- Operating -25 to 55 C with derating [VERIFIED 7].
- Inline local bus current budget: 8 A (UM + US), 2 A logic. This limits module count before the 63-module cap [VERIFIED 7].

## Web and other APIs

### ILC 2050 BI
- Datasheet protocols: BACnet/IP, BACnet MS/TP (COM1/COM2), Modbus TCP/RTU, KNX IP, DALI/DALI-2, LON IP, EnOcean, SMI, MP-Bus, M-Bus, SNMP, MQTT, OPC UA, Simple OpenADR, LDAP, SMS, CSV, oBIX; web server. These run as Niagara drivers, licensed per driver/point [VERIFIED 7].
- Manual's Niagara chapter lists BACnet IP, MS/TP, LonWorks IP852, TP/FT-10 (BI-L), Modbus TCP/RTU, M-Bus, KNX/IP, SNMP, oBIX [VERIFIED 4].
- Non-BACnet path for niagara-mcp is the same as any JACE (oBIX / Niagara web). No Phoenix-specific REST API found [UNVERIFIED].

### PLCnext Control REST data interface [VERIFIED 22, 23, 24]
- HTTPS only. User authentication **on by default**.
- Auth step 1: `POST https://<plc>/_pxc_api/v1.2/auth/auth-token` body `{"scope":"variables"}` -> `{"code":..., "expires_in":600}` (code tied to caller IP).
- Auth step 2: `POST /_pxc_api/v1.2/auth/access-token` body `{"code":..., "grant_type":"authorization_code", "username":..., "password":...}` -> Bearer token. Send `Authorization: Bearer <token>`. Errors in `WWW-Authenticate` (`invalid_token`, `invalid_grant`).
- Session timeout = WBM "Maximum session time" (from FW 2026.0 LTS).
- Read: `GET https://<plc>/_pxc_api/api/variables?pathPrefix=Arp.Plc.Eclr/&paths=A,B` (POST variant with `text/plain` body for long lists). Response has `apiVersion`, `projectCRC`, `userAuthenticationRequired`, `variables[{path,value}]`.
- Write: `PUT https://<plc>/_pxc_api/api/variables` JSON `{pathPrefix, variables:[{path, value, valueType: "Constant"|"Variable"}]}`.
- Requirements: variables need the **HMI** flag; the project needs at least one (empty) HMI page. Pin a version (e.g. v1.2), not `latest`. Also groups, sessions, reports endpoints. No rate limits documented.
- Doc inconsistency: POST read path shown as `/_pxc_api/variables` (no `/api`). Verify on hardware.

### PLCnext OPC UA server [VERIFIED 25, 26]
- Variables are **not visible by default**: set "Visibility of variables" (all / marked / none) in PLANT > OPC UA.
- Clients log in with WBM users holding roles `DataViewer`, `DataChanger`, `FileReader`, `FileWriter`.
- Deprecated policies (Basic128Rsa15, Basic256, Basic256Sha256) off by default. **An empty trust store trusts all clients.**
- Default port not stated (4840 appears only in an example URL).

### PLCnext and BACnet
- No native BACnet. Community suggests BAC0 / Node-RED workarounds; unsupported, no BTL [LIKELY 13].

## Commissioning checklist

**ILC 2050 BI (from the research; ILC 2250 BI defaults are not documented)**
1. Before touching the site LAN, connect directly: factory IP 192.168.1.1 is often a router's address [LIKELY 16].
2. Optional quick check without Workbench: mini-USB, `http://172.16.0.10:8080`, confirm host ID, software versions and Inline I/O [VERIFIED 14].
3. Install the Phoenix OEM drivers/add-ons from the product page into Workbench [LIKELY 16].
4. Open Platform with Platform TLS, `sysmik` / `intesa`; set the new platform passphrase and account when forced [LIKELY 16].
5. Commissioning Wizard: licence, runtime profiles, station, LAN1/LAN2 IPs (move off 192.168.1.1), users, modules, reboot [LIKELY 16].
6. Confirm licence size (NC4-xxx points) and SMA [VERIFIED 6, 27].
7. Check Inline module count against the bus current budget (8 A UM+US, 2 A logic) and the 63-module cap [VERIFIED 7].
8. Add `SysmikScaIoNetwork`, Discover terminals, add points [VERIFIED 4].
9. Put MS/TP trunks on COM1/COM2 only [VERIFIED 7].
10. On the USB page, set any forced DOs back to AUTO [VERIFIED 14].

**PLCnext REST access (if used)**
1. Flag the needed variables HMI and add at least one HMI page [VERIFIED 23, 24].
2. Create a WBM user; pin API version v1.2 [VERIFIED 22, 24].
3. For OPC UA, set variable visibility and load the trust store (empty trusts everyone) [VERIFIED 25, 26].

## Known problems

- Can't reach a new ILC 2050 BI / it clashes on the LAN -> factory IP 192.168.1.1 matches a router -> change it in the wizard before connecting to site LAN [LIKELY 16].
- Station can't take the full 63 Inline modules -> local bus current budget (8 A UM+US, 2 A logic) runs out first; check the budget before adding modules [VERIFIED 7].
- MS/TP not available on a port -> only COM1/COM2 support MS/TP [VERIFIED 7].
- Can't find BACnet on PLCnext -> not supported, not on roadmap; BAC0/Node-RED workarounds are unsupported [LIKELY 13].
- PLCnext REST returns nothing for a variable -> it lacks the HMI flag, or the project has no HMI page [VERIFIED 23, 24].
- PLCnext REST POST read 404s -> docs show `/_pxc_api/variables` vs `/_pxc_api/api/variables`; verify on hardware [VERIFIED 23].
- OPC UA client sees no variables -> visibility defaults to hidden [VERIFIED 25, 26].
- Can't deploy a `.pcwex` from Linux/CLI -> only PLCnext Engineer, a Software Package, or FTP [LIKELY 21].
- Field experience: no practitioner discussion was found for Emalytics or PLCnext. Expect the generic Niagara station-health issues (point timeouts / {stale}, tool and version mismatches, schedule export faults) plus Inline I/O module status [UNVERIFIED].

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

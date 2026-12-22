# Changelog

## Unreleased

- `run_fault_checks`: four rules that compare several points of one unit: leaking valve, mixed air that does not fit the damper, supply air or plant water off setpoint at full output, and VAV airflow off setpoint. Findings that rest on a stuck sensor are left out, with a note. Limits are under `fdd` in `config.yaml`.
- `list_alarms` and the building report group alarms by likely cause: a lost controller, a lost trunk, or a pump, boiler or fan that is called but not running. A point that is both in alarm and in fault is counted once.
- `get_station_health`, the building report and notifications warn about CPU, Java heap and memory (`health_limits`).
- Overrides can have a time limit: `propose_override(release_after_min=...)`, or `writes.release_after_min` for a site default. The poller releases them, tries again if a release fails, and leaves the level alone if someone else has written it since.
- New `read_controller` tool: read a field controller directly at `network:MAC` or its IP, compare it with the station, and see overrides made at the controller. Read-only.
- New `comfort_report` tool, also in the building report: time in band per zone, and run hours, starts and after-hours running per unit.
- Notifications from the poller by email or Teams (`notify`, off by default; `niagara-mcp-notify --test`).
- An override whose write the station did not acknowledge is now tracked too (marked "write not confirmed"), so it is listed and its time limit still applies.
- Exported Calendar objects are read, so schedule exceptions that refer to one show its dates.
- New virtual JACE bench (`vjace.py`, `niagara-mcp-vjace`, docs/VIRTUAL_JACE.md): a simulated Niagara station that polls twelve simulated field controllers over BACnet on two routed trunks and BACnet/IP, with a building model behind them, station histories, schedules, alarms, a Loop object, a Fox hello, switchable faults and a local bench page. `tests/e2e_vjace.py` runs it with the poller and the MCP server.
- `run_fault_checks`, `infer_sequence`, `cx_run_passive` and `energy_summary` now use the histories copied from the station wherever the poller has no samples (before it was installed, or while it was off). Before, they read only the poller's own samples, so a newly connected site showed "no history" even with years of trends on the JACE. The poller's samples still win where both exist. Values logged on change are held between records; missed interval records stay a gap.
- `run_fault_checks`: starts per hour are counted per hour of data, not per hour of window, so partial data no longer hides short cycling. Equipment can be named loosely (`AHU1`, `ahu-01`), here and in `infer_sequence`.
- `infer_sequence`: `equip='plant'` now returns the water plants, as documented (it matched nothing). Days with no data are no longer reported as "off"; a fan that cycles on demand is described that way instead of with meaningless start times; an outside air lockout is only claimed when it explains the data better than "always on" or "always off"; plant water points with no equipment in their name (`HW_HWS_T`) are used; clearer wording for binary alarms and for points that exist but have no history.
- Tagging: "°C" or "°F" in a description is no longer read as the `_C` of a command. Alarm inputs such as freezestats export to Brick as `Failure_Alarm`, not `Sensor_Failure_Alarm`.

## 1.9.0 (2026-12-14)

- Live Model_Name / Firmware_Revision strings for Siemens, Honeywell, Trane, Schneider, Distech, iSMA, JCI and Reliable added to the guides from published scan data; Siemens PX Modular (`PXC64-U + PXA30-W2`, `PXA40-W2`) and Desigo CC `Insight`, and a bare Schneider `AS`, now match product lines.
- Delta: Model_Name and Firmware_Revision from live current controllers (Home Assistant BACnet integration telemetry): V4 controllers report Firmware_Revision `8.0.0.<family>.1.<build>`, V3 a bare build number; the Wi-Fi thermostat `eZNT-Wi-T304CHM` now matches the eZNT line; new warning for enteliBUS 3.40 builds below 612850 (CVE-2019-9569, Delta SecB0001). V4 controllers keep the release in Application_Software_Version (`4.19.0.266 (4180-001)`, confirmed from scan banners); new warnings for Delta SecB0015 (V4 before 4.21.0.322, O3 before 4.19.1.3) and info for SecB0016 (Red5-PLUS / O3-EDGE Brotli, Node-RED only).
- Honeywell: the Spyder Tool's code gives classic BACnet Spyder Vendor_Identifier 17 and Model_Name `Spyder`, `SpyderRelays` or `Stryker`; `SpyderRelays` now matches the Spyder line.
- Honeywell CIPer Model 30: a Niagara 4.11 station with Tridium's stock BACnet module and no brand-setting step, so expect 36 / `Niagara4 Station` (read from Honeywell's tool package).
- JCI FX-PC: CCT device packages and firmware use `FX-PCA2611-0`-style model names.
- Phoenix Contact: ILC 2250 BI defaults from the 2026 user manual (IP, ports, web management, MS/TP); Phoenix's Niagara add-on package leaves the BACnet Local Device unchanged (expect 36 / `Niagara4 Station`); Emalytics HVAC can export Loop objects.
- New `infer_sequence` tool: drafts the sequence of operations of air handlers and rooftop units, VAV boxes, fan coils, heat pumps, and hot water and chilled water plants from trend history and the controllers' own settings, for sites whose program files are not available. Each statement is Confirmed (Loop objects, alarm limits, command priorities), Observed (with a confidence and its evidence: schedules, interlocks and proof delays, outdoor air resets, lockouts and enable points with hysteresis, economizer limits, minimum positions, heating and cooling start points, heat pump changeover, staging, lead/lag rotation, pump lead/standby) or Unknown (no point, no history, or the condition was not seen). Saved as Markdown under reports; `build_test_plan=true` saves a commissioning plan that checks each observed statement, and setpoint-bump active steps can be added when `seqinfer.active_checks` is on.
- New `read_control_details` tool (read-only): reads every BACnet Loop object and each point's intrinsic alarm limits into a new `control_meta` table.
- Simulator: `--extras` serves a Loop object and alarm limits on the filter pressure.
- Tests: `tests/test_seqinfer.py` (synthetic two-week site with known sequences); `e2e_features.py` covers both new tools.

## 1.8.0 (2026-12-13)

- Docs: Model_Name `ENS-1` identified as Schneider's I/A Series G3 Enterprise Network Server (a Niagara AX supervisor), not a Distech product.
- New `fox_hello` tool (Niagara stations, off by default: `fox: {enabled: true}`): sends the pre-login Fox hello and reports the station's licence brandId, Niagara build, station name, licence host ID, Java VM, OS and time zone; stored, shown in `device_inventory`, and a change of build, brand, host ID or name is recorded as an identity change. Never logs in.
- Devices whose Vendor_Name was not read are listed by their registered ASHRAE name (`vendor_names.py`: the bolt-on vendors plus Trend, Lynxspring, ABB/Cylon/American Auto-Matrix, Saia-Burgess, Alerton, Novar/Honeywell, Viconics).
- Honeywell bolt-on: a station reporting vendor 17 (or Vendor_Name Honeywell) with Model_Name `Niagara4 Station` (an Optimizer Advanced after HMI commissioning) matches the supervisor line; a vendor-36 Tridium station is not claimed.
- Settled from OEM software: an FX80/FX90 (FX Workbench 14.15.4.33) runs Tridium's unmodified Local Device and reports 36 / `Tridium` / `Niagara4 Station`; an Optimizer Advanced switches to 17 / `Honeywell` when its HMI is commissioned (Honeywell's `setBrandInformation`), Model_Name unchanged.
- Settled from Honeywell's IRM tool modules (2.10.0.4): the Irm Bacnet Device Manager only learns devices with vendor ID 17, so Optimizer Unitary / VAV and Spyder 5 / 7 report 17. Honeywell guide adds the IRM FAQ's Fail Detect (periodic re-write needed), COV defaults and Spyder 5 addressing notes.
- Settled from Tridium's own BACnet module (4.15.3.28 Local Device defaults): an N4 station defaults to Vendor_Identifier 36, Model_Name `Niagara4 Station`, segmented both ways (255 segments) and Max APDU 1476, which is configurable (clamped 50 to the largest port maximum; Jake's Honeywell JACE 9000 on 4.14.0.162 used 480); protocol revision is set at start (18 on 4.15.3, 16 on Jake's 4.14); Firmware_Revision and Application_Software_Version come from the BACnet module's version and vendor at station start.
- Docs from the Cochrane Tech Services knowledge base: README troubleshooting rows for devices that need a periodic re-write (TC500), MS/TP trouble after Niagara 4.9 (usageTimeout, txThrottle) and QueueFullException; JCI guide explains "Write access denied" on FX input points (use a CCT Network Input); Honeywell guide gains the IRM tool / Optimizer firmware version table.
- Honeywell bolt-on: a `ciper` product line for CIPer Model 30 (WEB-C3036...) and Model 50 (WEB-EAGLEN..., EAGLEHAWK NX hardware per its data sheet), which previously matched no line. Delta guide adds the O3 Edge PICS (window 1, Weekly_Schedule writable).
- Honeywell bolt-on: product lines for the PEC BACnet IP controller (`PEC BACnet`, vendor ID 17 per its PICS) and the EBI `BACnet Direct` interface, both seen in internet-scan banners.
- Docs: weekly-schedule writes to a Niagara station are documented (Tridium support on Niagara Community; JCI FX80 PICS marks Weekly_Schedule / Exception_Schedule writable). JCI guide adds the FX-PC PICS (LIT-12011658: Vendor Name `Johnson Controls, Inc.`, FW 6.2, window 1) and FX80 PICS (LIT-12013160) from Solution Navigator. README lists the extra Tridium Model_Names seen in banners.
- Fix: Tracer SC / SC+ compat rules compared Trane's two-digit minor as an integer, so `v5.10` (5.1) passed the "before 5.8" check. Thresholds are now 5.80 / 6.00. Found from real SC+ version strings in internet-scan banners, which also confirm the release sits in Application_Software_Version and the firmware field is an OS build (`R24.V5`).
- ALC bolt-on: Carrier-branded i-Vu / TruVu models seen in internet-scan banners (TV-ISO-E2, i-Vu Link, iVu Open Router, iVu-Exp, i-Vu CCN Router, PSM-IO) now match the carrier_ivu line under vendor ID 16 or 36. Vendor_Name "Carrier Corporation" is still not claimed on its own.
- **Niagara 4 identity from real stations:** internet-scan banners show N4 stations report Model_Name `Niagara4 Station`
  (no space), Vendor_Name `Tridium`, firmware the dotted build and software `Tridium <build>`; the simulator profile now
  matches. Phoenix's PICS shows the ILC 2050 BI reports Vendor Name `Tridium` (it is a Niagara station), noted in the guide.
- **Delta models with an underscore are recognised.** Current DSC controllers report `DSC_1616E`, `DSC_633E` and so on (internet-scan banners); the 2011 capture had a hyphen. Every Delta model pattern now accepts `-` or `_`.
- **Siemens APOGEE panels and Trane Tracer Ensemble are detected by what they report.** An APOGEE PXC reports Model_Name `Siemens BACnet Field Panel` (banners and one third-party field report), not only the manuals' `Siemens BACnet EMEC`. A Tracer Ensemble reports `TES Workstation` (field report; it refuses ReadPropertyMultiple, which the client already falls back from).
- **Simulator Niagara model name is `Niagara4 Station`** (no space), as Niagara 4 stations report it in internet-scan banners; the README's station-identity paragraph now gives the N4 strings.
- **Vendor guides updated from internet-scan banners and a third-party field report.** New Model_Name strings for Delta, Reliable, Siemens, Trane, Distech, ALC/Carrier, KMC, iSMA, Schneider and JCI, tagged by evidence tier; documented-only items (iSMA slave-mode instance formula, Carrier vendor 16 and `16101xx`, JCI CCT help vendor 5, Honeywell Optimizer factory reset) are marked as documented, not seen on the wire. The README's open-items list drops what these settle.

## 1.7.1 (2026-12-13)

- **Niagara profile for the simulator, and an end-to-end test for it.** `sim_jace.py --niagara` serves a Niagara 4 export:
  vendor 36 / `Tridium` / `Niagara4 Station` / firmware `4.14.0.162`, Max APDU 480, segmentation both ways; a commandable
  Multi-State Value and a Multi-State Input (states 1..N with State_Text); a commandable AV whose descriptor lists only
  priority 10 under BACnet Writable, so a priority-8 write gets `WRITE_ACCESS_DENIED`; slot-path object names with a meter's
  energy and frequency exported as no-units. `--niagara-no-export` is the same station with the BACnet licence's export
  attribute off (only the Device object). Each behaviour is sourced in the code (Niagara 4.15 BACnet Guide topics, the 4.14
  bench JACE, the AX plugfest capture). New `tests/e2e_niagara.py` (48 checks, in CI) drives the poller and a real MCP client
  through it. A model, not a Niagara station: the N4 device strings are a guess.
- **Multistate overrides check the state.** A state past the station's last State_Text entry (or an unknown name) is refused
  at propose, confirm and in the poller instead of being sent for the station to reject; a state name ("Comfort") is
  accepted as well as a number; the preview and the confirm result show the state's name; `list_points` shows it too.
- **A refused write explains itself.** `WRITE_ACCESS_DENIED` now says the point's descriptor may not list that priority under
  BACnet Writable, the `BACnet` user may lack permission on the category, or the point is not commandable, that nothing was
  changed, and points at the README.
- **No-units meter points are held for review.** The tagger already noted that a point named like energy or frequency had
  no units in the export (as on the bench JACE), but when the name read cleanly the point was still auto-accepted and the
  note was dropped. Such points now go to the review queue with the note (unless the station's own imported tags describe them).
- **A station that exports only its Device object is no longer "0 points".** Discovery notes it, and `poller_status`,
  `list_points`, `get_station_health`, `refresh_points`, a read of an unknown point and `doctor` say so and point at the
  BACnet licence's `export` attribute and the README troubleshooting row.
- **README checked against the Niagara 4 BACnet Guide** shipped with Niagara 4.15 (docBacnet), replacing citations of the
  AX-era guide: write permissions for the `BACnet` user, alarm export prerequisites (matching algorithm, one extension,
  Notification Class per alarm class, no alarms from schedules), enum ranges starting at 1, history ReadRange by time and
  index only (sequence needs a BacnetTrendLogExt), and the "Server capability not licensed" fault cause, now confirmed.
- **PLCnext reads follow Phoenix staff's working trace.** `read_variables` now uses one API version (`v1.2`, or
  `api_version` under `vendors.phoenix.api`) for login and data, reads `/_pxc_api/<ver>/variables`, and on a 401/403
  opens a read session (`POST .../sessions`, the only added POST, creates a read handle and changes nothing) and retries
  once with `sessionID`. The token and session are cached per station instead of logging in on every read. Array
  paths (`Arr[2; 4; 6-8]`) are accepted and more than 200 paths is an error instead of a silent cut. Not tested on hardware.
- **HTTP errors say more.** 400/401/403/408 replies include the controller's `WWW-Authenticate` and JSON
  `error`/`reason`/`message`, and a 401 on a data call is no longer reported as a refused login.
- **ECLYPSE session cookie is kept.** The HTTP client keeps a cookie jar per station, so `ECLYPSERESTSESSIONID` is reused
  instead of opening a controller session on every call. `vendor_api` also reuses one client per station config.
- **Checked against real captured BACnet traffic.** New `tests/test_real_apdus.py` (in CI) replays 39 real APDUs from the
  public captures at kargs.net/captures (fixtures in `tests/fixtures/real_apdus.json`, rebuilt by
  `tools/extract_real_apdus.py`) through the same client code the tools use, for schedules, trend-log ReadRange,
  writes and priority arrays, status flags and event state. The captures are other vendors' devices, not Niagara stations.
  The README now says what that does and does not show.
- **Schedule times with unspecified seconds or hundredths read as `HH:MM`.** A real device returns hundredths = 255;
  niagara-mcp showed `00:00:00.255`, which never compared equal to the `00:00` that was written, so a successful
  exception or weekly write could be reported as a read-back mismatch.
- **Exception dates compare without their weekday.** A real device's exceptions come back with the weekday filled in
  (`2012-11-18 (sun)`); a date written without it did not match, so the "already on the schedule" check missed
  duplicates and a read-back could fail as a mismatch. A weekday on a wildcarded date (`*-*-* (mon)`) still counts.
- **Device strings are cleaned of NUL padding.** A Delta enteliZONE in a public plugfest capture returns
  `"V3.40\x00"`; vendor-name, model, firmware and software strings are now stored without NULs or edge spaces.
- **Vendor guides updated from public captures:** Delta devices do report Model_Name (2011-era DNT and eZ, build
  number in Firmware_Revision); a Metasys NAE45 keeps its release in Firmware_Revision (`5.1.0.4400`), with
  Vendor_Name `JCI`; ALC vendor ID 24 seen in an I-Am. Unit checks now run these real strings through detection.
- **Tracer SC/SC+ version rules read Application_Software_Version only.** A legacy Tracer SC on the wire kept a kernel build
  (`2.6.30_HwVer12A-hydra`) in Firmware_Revision, which the firmware-field rules misread as an old SC+ release.
- **Devices that refuse ReadPropertyMultiple** (an Alerton controller aborting every RPM from a JACE, in a public capture)
  are read with single reads for an hour once a one-object RPM is refused, instead of re-learning it every poll.
- Product-line patterns now marked as matching real strings: Trane UC400, Metasys engines, Delta DSC/DAC and BACstat DNT.
- **Tagger reads Niagara slot-path object names** (`Drivers.BacnetNetwork.<device>.points.<point>`, seen on a real
  4.14 station): it tags the point name and takes the device as the equipment, instead of failing at confidence 0.
- **Tagger flags units missing from the export:** a point whose name reads as energy, frequency, power and so on but
  arrives as `no-units` gets a review note saying where to set the units.
- **README station prep** now covers what the real bench JACE needed: a non-null Fallback on writable points, the
  prioritized descriptors, short Object Names, and the four checks a BACnet write must pass (with the Super User test).
- **`tools/pcap_identity.py`:** prints each device's identity from a Wireshark capture, for field reports.
- **Vendor guides: evidence from the full kargs.net capture sweep (214 captures), BTL listings and PICS.** Reliable
  controllers do report Model_Name (`MACH-ProSys`, `MACH2`, `ETHER-Link`; the ProSys firmware is a composite
  `7.06.14765|01,01|...`); a TAC b3810 keeps its version in Application_Software_Version prefixed `Firmware `;
  Siemens PXC4/5 firmware appears as `FW=02.20.121.18-55`; Honeywell PEC and ComfortPoint PICS print vendor 17 (sibling
  products, Spyder still unconfirmed); Alerton, Delta (`Delta Controls`), ALC (`AutomatedLogic`), FX-PCA (`Johnson
  Controls®`, both version fields populated), ECLYPSE and Symbio string formats added. Each is tagged by its source.
- **Phoenix PLCnext guide corrected:** "HTTPS only" and "authentication on by default" are not in the docs and are now
  UNVERIFIED; the bolt-on's unversioned, session-less read is flagged as a likely 401 (the working traces are versioned
  with a session). Distech guide notes the `ECLYPSERESTSESSIONID` cookie. No HTTP code changed.
- **Model matches marked VERIFIED:** Reliable MACH-ProSys and Continuum b3 (real Model_Name strings seen).
- **JCI detection also matches the vendor name `JCI`** (what an NAE answers), alongside `Johnson Controls` and
  `Facility Explorer`; the vendor ID still decides first.
- **Unit checks** run the real Reliable, TAC, Siemens, Honeywell, Carrier, Distech and Tridium version strings through
  the version parser and the compat rules, and detect devices by the vendor names seen in captures and PICS.
- **README:** what a NiagaraAX station reports (Max APDU 480, `Tridium 3.6.38`), schedules are exported through the
  Export Table (TriggerSchedule cannot be), one alarm extension per exported point, histories answer by time and
  position only (sequence needs a BacnetTrendLogExt), "Server capability not licensed" marked as unconfirmed wording,
  and the null-Fallback and role/category write checks marked as bench findings.

## 1.7.0 (2026-12)

Packaging release: `pip install niagara-mcp` now works. No change to the tools, the database or the safety rules.

- **Package layout.** All modules moved into the `niagara_mcp` package (history kept), with `vendors/` (and its
  `guides/`) as `niagara_mcp/vendors/`, and the example, simulator and multi-station configs in
  `niagara_mcp/configs/`. Imports are package-relative; the `sys.path` tricks are gone.
- **Commands** (installed by pip): `niagara-mcp` (the server), `niagara-mcp-poller`, `niagara-mcp-setup`
  (`init`, `register`, `doctor`), `niagara-mcp-sim`, `niagara-mcp-report`, `niagara-mcp-bacnet`, `niagara-mcp-s223`.
  `python -m niagara_mcp` starts the server too. Pinned dependencies are unchanged; `platformdirs` is new.
- **Where files live** (`niagara_mcp/paths.py`, used by the server, poller, wizard and tools). The home folder
  that holds `config.yaml`, `data/`, `logs/`, `reports/` and `ontology/` is, first match wins:
  1. `NIAGARA_MCP_HOME`;
  2. the current folder, or the git clone the code runs from, if it already has a `config.yaml` or a `data/` folder;
  3. a per-user folder (`%LOCALAPPDATA%\niagara-mcp`, `~/Library/Application Support/niagara-mcp`,
     `~/.local/share/niagara-mcp`).
  A git clone with its `config.yaml` and `data\` behaves as before. `NIAGARA_MCP_CONFIG` still overrides the config
  file, and relative paths in a config are taken from the folder holding that file. The 223P ontology is now
  fetched to `<home>/ontology/223p.ttl` (`NIAGARA_MCP_223P_ONTOLOGY` still overrides it).
- **Git clones keep working.** `server.py`, `poller.py`, `niagara_setup.py`, `sim_jace.py`, `report.py`,
  `bacnet_client.py` and `s223.py` in the top folder are launchers for the package, so existing Claude Desktop
  entries, `.bat` files and scheduled tasks need no change. `setup.bat`, `setup.ps1` and `setup.sh` also install the
  folder as an editable package. A `NIAGARA_MCP_CONFIG` that names `config.sim.yaml` or `config.multi.yaml` in the
  old place now finds the copy shipped in the package.
- `niagara-mcp-setup register` writes the `niagara-mcp` command into Claude Desktop's config when installed from
  PyPI (and `server.py` when run from a clone); `doctor` recognises both and reports the home folder.
- Release automation: CI builds the sdist and wheel and smoke-tests the wheel in a clean virtual environment;
  publishing a GitHub release uploads to PyPI (trusted publishing) and lists the server in the MCP Registry
  (`server.json`).

## 1.6.0 (2026-12)

Six more vendor bolt-ons (twelve in all) and a verification pass over every one of them. Still tested against
simulated controllers only.

- **New bolt-ons**:
  - **Delta Controls**: O3, Red5, enteliBUS, enteliZONE (eZ/eZV, programmable models included), DSC/DAC and
    older families; O3 firmware vs enteliWEB table; derived network addressing (DNA) checks on MS/TP.
  - **Reliable Controls**: MACH-Pro family, RC-FLEX, SMART-Space; sourced priority table (8 operator, 9, 10
    Auto/Control-BASIC; what "return to auto" clears); device ID 0, default IDs and factory IP flagged.
  - **Automated Logic** (WebCTRL, OptiFlex, ZN/SE/ME) and Carrier i-Vu / Open controllers by model name;
    Carrier VAV Zone II point names and alarm points.
  - **Trane**: Tracer SC/SC+, UC210/400/600/800, Symbio 210/400/500/700/800, BCI. The BAS-point write rules
    per line, and the poller leaves a UC600's trend logs alone (reading them can overload it).
  - **Siemens**: Desigo PX, PXC3/DXR, PXC4/5/7, PXC.A, APOGEE panels and PTEC, Desigo CC; the APOGEE and
    Desigo PX priority maps; the 5033 / 47808 port question.
  - **Schneider Electric**: EcoStruxure Building Operation servers, MP/RP, IP-IO, Continuum b3/bCX, SXWTRC
    room controllers; EBO upgrade-path rules; b3 name limits.
- **Johnson Controls now covers Metasys** (same vendor ID): NAE/SNE/SNC engines, CGM/CVM/FEC/VMA field
  controllers, TEC3000, the Open Application Server, release-version rules, and five read-only Metasys REST
  v6 actions (`vendor_api vendor=metasys`). `metasys`, `desigo`, `webctrl`, `tracer`, `ebo` and similar names
  work wherever a bolt-on name is asked for.
- **Verification round** across all twelve: every UNVERIFIED / LIKELY claim was chased against vendor manuals,
  PICS and BTL listings. Corrections include Spyder and old ECB controllers supporting COV, KMC and JCI
  version rules that would have fired on the wrong models, wrong priority advice for APOGEE, Schneider and
  Trane, and many real model strings the patterns missed. What could not be confirmed is still marked.
- **Network scans read each device's firmware revision** as well as its software version, so vendor
  version rules now fire from `network_scan` (database schema 5; existing devices are re-read over the
  next scans).
- Detection is stricter: a device whose vendor ID or vendor name belongs to one bolt-on is not also matched
  by another vendor's model pattern, and a device reporting some other vendor's ID is never matched on a
  model name alone (Tridium's ID, for Niagara-based products, is the exception).
- `histories.skip_trend_logs` (`auto` / `true` / `false`); trend logs are also left alone until the
  controller's identity has been read once.
- Version rules read the dotted version anywhere in the string; one bolt-on's failing check no longer stops
  `vendor_checks`.
- `propose_override` shows vendor caveats that apply at any priority (for example Distech ECB-VAV comm-fail
  logic at priority 14, room controllers that save priority 1-3 writes to EEPROM), and the advice on which
  write priority to use lists only slots the vendor has no stated use for.

## 1.5.0 (2026-12)

Vendor bolt-ons and field tools. Tested against simulated controllers only; vendor facts come from
published manuals, PICS and BTL listings and carry a VERIFIED / LIKELY / UNVERIFIED status.

- **Vendor bolt-ons** (`vendors/`), on automatically when a station's controller is recognised (BACnet vendor
  ID, vendor name or model), or listed in `vendors.enabled`:
  - **Honeywell**: classic Spyder (APDU 206, no segmentation, no COV), Stryker VAV (fixed AV-1xxx map),
    IRM-platform controllers (factory instance 4194302 flagged) and WEBs/Optimizer supervisors.
  - **Johnson Controls Facility Explorer**: FX-PC, FX80/FX90, CCT; JCI's priority table; MS/TP MAC 0-3 and
    the DIP-128 wireless-mode trap flagged in network scans.
  - **KMC**: Conquest, FlexStat, SimplyVAV, BAC-5051E router (duplicate factory instance 5051 flagged),
    Commander priority use.
  - **Distech**: ECLYPSE and ECB, the 364000 + MAC instance rule, and read-only ECLYPSE REST actions.
  - **iSMA CONTROLLI**: MAC36, AAC20, FCU, I/O modules (uptime and watchdog checks, 826000 + MAC rule).
  - **Phoenix Contact**: ILC 2050/2250 BI (Niagara), CATAN, EMpro, and read-only PLCnext REST variables.
  - Each has a field guide by topic (`vendor_guide`): identification, addressing and MS/TP, programming
    workflow, tools and files, priorities, diagnostics, APIs, commissioning checklist, known problems, sources.
- **New tools**: `vendor_info`, `vendor_checks`, `vendor_guide`, `vendor_api` (read-only; credentials from
  environment variables), `import_points_list` / `compare_points_list` (EDE, CSV, Excel), `override_sweep`,
  `network_scan`, `device_inventory`, `check_clock`, `alarm_audit`, `export_points_list` (CSV, Excel, EDE),
  `snapshot_settings` / `compare_settings`.
- Vendor priority use is shown next to every override, and `vendor_info` warns when this tool's write
  priority is a slot the vendor's own tools also use.
- The device object read now includes the vendor ID, max APDU, segmentation and database revision; identity
  changes (firmware, program downloads) are logged.
- `sim_jace.py --vendor-id/--vendor-name/--model/--firmware` to impersonate a vendor's controller.
- **Built-in application point names** feed auto-tagging when the product line is detected (about 120 names):
  KMC SimplyVAV, Distech ECB-VAV/VAVS preloaded VAV, iSMA FCU, AAC20 AHU and VAV14-IP apps, Honeywell IRM
  (Eff/Ext/Hw/Cfg names; IRM's 'Hw' read as hardware input, not hot water) and the JCI CCT naming grammar
  (ZN-T, ZNT-SP, ZN-Q, DAP-SP, SF-C ...). Spyder mandatory diagnostics are kept out of tagging and its alarm and
  configuration-error objects are read as health points.
- **Version rules** checked against what devices report (vendor checks and network scans): Conquest Niagara
  mode (R1.2.0.9), FlexStat low-limit source (R2.1.0.18), MAC36PRO 4.10.6 upgrade path, MAC36NL end of line,
  VAV14-IP nEE OS 1.7.0, AAC20 BACnet firmware.
- PICS/BTL limits per line (IRM segmentation window 4 and 150 COV subscriptions, FX-PC window 1, SimplyVAV and
  nano EDGE ENGINE without COV ...), Distech VPACC fault status as a vendor check, AAC20's own override at
  priority 8, and devices left at instance 4194303 flagged in network scans.
- Vendor web APIs are read-only by construction: GET only (plus POST to a fixed list of login paths),
  no redirects followed, credentials only over https and never in the url or config file.
- Sweeps and network scans run beside the command queue and take the BACnet lock per batch, so an override,
  release or live read is never held up behind one.

## 1.4.0 (2026-12)

Easier install. Tested against the simulator only.

- **Setup wizard** (`niagara_setup.py init`, run by `setup.bat` / `setup.sh` the first time):
  - searches the network for BACnet devices and points out the ones that look like a JACE, or asks one address directly;
  - writes `config.yaml` from the example with its comments kept: station address and instance, this computer's address, a local device instance no device on the network uses, site name, id and time zone, metric or US units and the currency;
  - never replaces an existing config without asking, and keeps a backup when it does.
- **Client registration** (`niagara_setup.py register`):
  - adds the server to Claude Desktop's config (including the Microsoft Store location), keeping every other server and setting, with a backup; a second run changes nothing and broken JSON is left alone;
  - `--client codex` adds it for ChatGPT desktop, Codex CLI and the Codex IDE extension, with approval required for anything that is not read-only;
  - `--client print` prints the snippet for Claude Code, VS Code, Cursor, Gemini CLI and other MCP clients.
- **`doctor`** (`doctor.bat`): one pass over Python, packages, config, time zone, poller heartbeat, UDP port, route, station identity, exported points, allowlist and health points, and client registration, with the fix for each problem. It uses its own UDP port, so it runs while the poller is up.
- `BacnetClient.discover()` for Who-Is searches.

## 1.3.0 (2026-12)

- **Energy for every utility.** `energy_summary` and the building report now cover:
  - electricity
  - thermal energy from BTU meters, heating and cooling separately (kBTU/MBH, tons and ton-hours, with kWh and GJ equivalents)
  - natural gas (m³ or therms)
  - domestic water (m³)
  - steam (kg)
- Each commodity has its own optional rate, and totals are never added across commodities.
- A new `commodity` filter on `energy_summary` (electricity, thermal, heating, cooling, gas, water, steam).
- Meters are detected by units first, then tags and names. BTU-meter temperatures, loop flow and air flow are excluded.
- The simulator gains a chilled-water BTU meter, a heating BTU meter, and gas and domestic water meters.
- **US units:** `energy.units: us` reports gas in CCF and CFH, water in US gallons and gpm, steam in lb, and cooling also in tons and ton-hours.
  - US rates: `rate_per_ccf_gas`, `rate_per_kgal_water`, `rate_per_klb_steam`; unset ones are converted from the metric rates.
  - `energy.currency` accepts any three-letter code (CAD default, USD) and is validated.

## 1.2.0 (2026-12)

Tested against simulated controllers only.

- **Station identity:**
  - Vendor, model, firmware and software version are read at each discovery.
  - For a JACE, the Niagara version is reported with what it means (4.15 LTS, older 4.x, or Niagara 5).
  - Shown in `get_station_health` and `list_stations`.
- **Holiday and special-event exceptions:**
  - `get_schedule` lists them.
  - `propose_schedule_exception` and `confirm_schedule_exception` add a date or date range, or remove an exception by number.
  - Same rules as weekly edits: allowlist, value limits, two steps, compare-before-write, read-back. Untouched exceptions are written back exactly as read.
- **Energy:** `energy_summary` gives kWh per day, peak kW, baseload, after-hours use and an optional cost. Sources are kWh counters, kW points and the station's meter histories. The building report gains an energy section.
- **Alarms:** an alarm that clears and comes back within `alarms.flap_window_s` (120 s) is one alarm with a flap count. A chain is capped at 20 flaps or an hour. The report counts flaps.
- **Config checks:**
  - A port clash is now caught when one station uses `local_ip: auto` (or 0.0.0.0) and another an explicit address.
  - Database and audit-log paths are compared after resolving them.
- **Fixes from an independent safety review:**
  - Exception edits compare and change the same single read, so a removal can never shift to a different entry.
  - Dates outside what BACnet can carry are refused.
  - The poller writes the entry it re-validated.
  - Day-of-week patterns are shown and compared.
  - Value types and hundredths of a second are part of every schedule comparison.
  - The device-information read can never stop polling.
- **Upgrading:** database schema version 3. New columns and tables are added automatically.

## 1.1.0 (2026-12)

New features. All tested against simulated controllers only; try each on a bench JACE before relying on it.

- **Several stations:** a `stations:` section in config.yaml covers several JACEs or other BACnet/IP controllers.
  - `kind: bacnet` marks a controller that is not a JACE.
  - Each station has its own poller, database, audit log, reports folder and UDP port.
  - Every tool takes an optional `station` argument.
  - New tool: `list_stations`.
- **Alarms:** tracked from each point's in-alarm and fault status flags, with event state, start, clear and duration. New tool: `list_alarms`.
- **Schedules:**
  - BACnet Schedule objects are read at each discovery (`list_schedules`, `get_schedule`).
  - Weekly programs can be edited one day at a time with a two-step confirm (`propose_schedule_change`, `confirm_schedule_change`).
  - Edits need an allowlist (`writes.schedules`) and can be limited to allowed values.
  - A change made on the station after the preview is never overwritten.
- **Fault detection:** five rules over stored history (`run_fault_checks`; thresholds under `fdd`).
  - simultaneous heating and cooling
  - command/status mismatch
  - short cycling
  - stuck sensors
  - out-of-range readings
- **Commissioning from a sequence of operations:**
  - Plans of passive and active steps (`cx_save_plan`).
  - Passive checks against history (`cx_run_passive`).
  - Active tests through confirmed, always-released overrides (`cx_propose_test`, `cx_confirm_test`).
  - A commissioning report (`cx_report`).
- **Building health report:** `building_report`, `report.py` and a weekly scheduled task (`install_report_task.ps1`).
- **ASHRAE 223P:** `export_model(format="s223")`, optionally validated against the 223P ontology.
- **Simulator:**
  - `--extras` adds planted faults, alarms, schedules and a proving fan.
  - `--generic` makes it a plain BACnet VAV controller.
  - `config.multi.yaml` describes two stations.
- **Tests:**
  - New suites: `tests/e2e_features.py`, `test_stations_schedules.py`, `test_fdd.py`, `test_cx.py` and `test_s223.py`.
  - CI runs all of them, plus 223P validation.
- **Upgrading:** the database schema moves to version 2. New tables and a new column are added automatically on first start; existing data is kept.

## 1.0.0 (2026-12)

First public release.

- MCP server (stdio) for Claude Desktop with read, history, override, tagging and drawing-graph tools.
- Always-on BACnet/IP poller with SQLite storage (WAL), deadband history, hourly rollups and retention.
- Station history copy from exported Trend Log objects.
- Two-step overrides with allowlist, limits, priority floor of 8, one-time tokens, name re-check, read-back and audit log.
- Haystack 4 tagging with derived Brick classes; Haystack JSON, Brick TTL (SHACL-validated) and CSV exports.
- Simulated JACE and an end-to-end test suite that drives it through a real MCP client.

### Prepared for publication

- Removed site data, logs, audit log, database, virtual environment and caches.
- Example config made generic; default time zone is now `UTC` (set `site.tz`).
- Cached the site time zone lookup in the server; added indexes for audit lookups by point and for command clean-up.
- End-to-end suite now runs in the simulated site's time zone, so it passes wherever the host clock is set (POSIX).
- Linux/macOS setup script, CI workflow, security and contributing guides.

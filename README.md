# niagara-mcp

<!-- mcp-name: io.github.neilcarruthers/niagara-mcp -->

[![neilcarruthers/niagara-mcp MCP server](https://glama.ai/mcp/servers/neilcarruthers/niagara-mcp/badges/score.svg)](https://glama.ai/mcp/servers/neilcarruthers/niagara-mcp)
[![Niagara MCP server](https://mcprush.com/badge/niagara-mcp/card.svg)](https://mcprush.com/to/niagara-mcp?ref=badge)

A local [Model Context Protocol](https://modelcontextprotocol.io) server that lets Claude Desktop (or any other MCP client, see [Other AI clients](#other-ai-clients)) work with Niagara 4 JACEs and other BACnet/IP controllers. Claude can:

- read points, check station health and pull history
- track alarms
- read and edit schedules
- run fault-detection rules
- commission equipment against a sequence of operations
- write a weekly building health report
- tag points to Haystack, Brick and ASHRAE 223P
- place **confirmed** overrides

One setup can cover several stations.

> **Safety first.** This tool can command live building equipment. Writes are limited to an allowlist, priority 8 or lower, and a two-step confirm, but you are responsible for what it is pointed at. Try it on the simulator and a bench JACE before any occupied building. See [SECURITY.md](SECURITY.md).

**Requirements:** Python 3.11+ (tested on 3.13 and 3.14), Claude Desktop or another MCP client, and a Niagara 4 station with BACnet/IP export enabled. Install it with `pip install niagara-mcp` on any OS, or clone the repo to use the Windows `.bat` helpers (`setup.sh` covers Linux and macOS).

```
Claude Desktop ──stdio──> niagara-mcp ──reads──> data\bas.db <──writes── niagara-mcp-poller ──BACnet/IP──> JACE
                              └──────── commands table ────────────────┘   (UDP 47808)
```

The poller is the only process that talks BACnet. It runs all the time and keeps the database live. The MCP server works through the database, and asks the poller for anything that needs the wire (live reads, priority arrays, overrides, releases).

## Why this exists

Most commercial buildings run on BACnet controllers and supervisors such as Niagara, but the people who keep them running (controls techs, integrators, facility staff) have had almost no open tooling that lets an AI assistant work with a live building *safely*. The usual options are vendor-locked cloud analytics or nothing. niagara-mcp is an open, local-first bridge: the data stays on site, every write is allowlisted and confirmed, and the same server works across twelve controller vendors rather than one.

## Get it running

Do these in order. Each step proves one layer before the next depends on it.

**1. Station prep in Workbench**

- BacnetNetwork enabled on UDP 47808, with a Local Device instance.
- Export table: your real points, the health AVs (`Sys_CPU_Pct`, `Sys_Heap_Used_MB`, `Sys_Heap_Max_MB`, `Sys_Mem_Free_MB`), and the two test points `MCP_Test_SP` and `MCP_Test_Cmd` exported as **commandable** AV and BV.
- BACnet has no megabyte unit, so the heap and memory AVs arrive with no units. That is expected.
- Give each writable point (`MCP_Test_SP`, `MCP_Test_Cmd`) a real **Fallback** value, not null. BACnet's Relinquish_Default cannot be null, so a null fallback puts the export descriptor in `{fault}`. (Found on a 4.14 bench station; the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet) does not mention it.)
- Export the two test points with the **Prioritized** descriptors (Bacnet Analog/Binary Value Prioritized Descriptor) and set **BACnet Writable** to 8. Real and health points use plain read-only descriptors.
- Set short **Object Names** in the export table. Left at the default, a station can export the whole slot path (`Drivers.BacnetNetwork.<device>.points.<point>`); niagara-mcp copes, but the names are what Claude and the tagger read.
- Check that units come through. On a real 4.14 station, energy (kWh) and frequency (Hz) points exported as `no-units` until the units were set on the points' facets; the tagger flags such points for review.

**Allow BACnet writes.** A BACnet write must pass four checks on the station, and failing any of them returns `WRITE_ACCESS_DENIED`:

1. **Export descriptor:** BACnet Writable includes 8, and the descriptor itself carries the categories (untick Inherit, tick User and your write category). This is the check most often missed.
2. **User:** the driver-created user named exactly `BACnet`, with only the role below.
3. **Role:** a role such as `BACnet_MCP` with operator read and write on your write category; Super User off.
4. **Category on the points:** a new category in CategoryService (duplicate one and give it an unused index; never rename an existing category), ticked on the folder holding the writable points with Inherit off.

Documented in the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet), topic "Configuring exported objects for write": the driver creates a user named `BACnet` with no permissions, writes (including actions, files and histories) need write permissions for that user on the points' category (its example grants operator write on the Admin category), the point must be BACnet Writable at the priority used, and the `BACnet` user should get a non-blank password. Putting the categories on the export descriptor itself, and using a dedicated role and category, is what a 4.14 bench station needed; the guide does not cover it.

To find which check fails, tick Super User on the role for a moment: if the write then works, a category or the role is wrong; if it is still refused, the priority is not in BACnet Writable. Untick Super User afterwards.

**2. Install**

There are two ways. Pick one; the steps after this work with either.

*Install with pip (any OS).* Use a virtual environment so the pinned packages stay out of your system Python:

```
python -m venv niagara-venv
niagara-venv\Scripts\activate          (Linux / macOS: source niagara-venv/bin/activate)
pip install niagara-mcp
niagara-mcp-setup init
```

This gives you these commands:

| Command | What it does | Same as, in a git clone |
| --- | --- | --- |
| `niagara-mcp` | the MCP server (stdio); Claude Desktop starts it | `python server.py` |
| `niagara-mcp-poller` | the always-on poller | `python poller.py` / `run_poller.bat` |
| `niagara-mcp-setup` | `init` wizard, `register` with Claude Desktop, `doctor` health check | `python niagara_setup.py` / `doctor.bat` |
| `niagara-mcp-bacnet` | command-line BACnet tests (`whois`, `list`, `read`, `write` ...) | `python bacnet_client.py` |
| `niagara-mcp-sim` | simulated JACE | `python sim_jace.py` / `run_sim.bat` |
| `niagara-mcp-vjace` | virtual JACE with field controllers ([docs](docs/VIRTUAL_JACE.md)) | `python vjace.py` / `run_vjace.bat` |
| `niagara-mcp-report` | building health report | `python report.py` |
| `niagara-mcp-notify` | test the email / Teams notifications | `python -m niagara_mcp.notify` |
| `niagara-mcp-s223` | 223P ontology fetch, export and validation | `python s223.py` |

`python -m niagara_mcp` also starts the server. Where the files go (config, database, logs) is described under [Where files live](#where-files-live).

*Install from a git clone (Windows helpers).* Clone or download this repo to a folder with no spaces in its path (the examples use `C:\niagara-mcp`):

```
git clone https://github.com/neilcarruthers/niagara-mcp.git C:\niagara-mcp
```

- **Windows:** double-click `setup.bat`. It creates `.venv`, installs the pinned packages, installs the folder as an editable package and runs the offline checks. It uses `C:\Python314\python.exe` if present; pass `-Python <path>` to `setup.ps1` to choose another.
- **Linux / macOS:** `./setup.sh` does the same. Use `.venv/bin/python` wherever this README says `.venv\Scripts\python.exe`.

The scripts in the clone's top folder (`server.py`, `poller.py`, `niagara_setup.py` ...) are small launchers for the `niagara_mcp` package, so existing Claude Desktop entries and `.bat` files keep working. `config.yaml` and `data\` stay in the clone's folder.

**With pip, the commands below change like this:** wherever a step says `.venv\Scripts\python.exe niagara_setup.py ...`, run `niagara-mcp-setup ...`; `bacnet_client.py ...` is `niagara-mcp-bacnet ...`; `poller.py ...` is `niagara-mcp-poller ...`. There are no `.bat` files: run the poller in a terminal, or see step 9.

**3. Configure (the wizard does this)**

The first time, setup goes straight on to the wizard (`niagara_setup.py init`; with pip, run `niagara-mcp-setup init` yourself). It:

- picks this computer's address on the station network (asks if there is more than one),
- searches the network for BACnet devices and marks the ones that look like a JACE,
- asks which one is the station, the site name and time zone, and metric or US units with the currency,
- writes `config.yaml` from the example, keeping its comments, with a local device instance that no device on the network already uses,
- offers to add the server to Claude Desktop (step 7), then runs `doctor`.

A JACE on another subnet does not hear the network-wide search; type its IP address when asked. If YABE, Workbench's BACnet tools or a running poller holds UDP 47808, close it for the search or type the address. Run the wizard again any time with `.venv\Scripts\python.exe niagara_setup.py init` (it keeps a backup of the old file). To set things by hand instead, copy `niagara_mcp/configs/config.example.yaml` (in the clone, or inside the installed package) to `config.yaml` and fill in the values marked `CHANGE ME`. `config.yaml` is git-ignored, so your site details stay local.

**Check the whole setup with `doctor.bat`** (or `niagara_setup.py doctor`). It checks Python and the packages, the config, the time zone, the poller's heartbeat, the UDP port, the route to the station, whether the station answers with the right instance, how many points it exports, whether the allowlisted and health points exist, and whether Claude Desktop (and Codex / ChatGPT desktop) has the server registered. Each problem comes with the fix. `--offline` skips the network, `--station NAME` checks one station.

**4. Prove the station side.** The command line uses local port 47810, so it can run while YABE or the poller holds 47808. Double-click `terminal.bat` for a command window that is already in this folder with the right Python.

```
.venv\Scripts\python.exe bacnet_client.py whois
.venv\Scripts\python.exe bacnet_client.py list
.venv\Scripts\python.exe bacnet_client.py read MCP_Test_SP
.venv\Scripts\python.exe bacnet_client.py write MCP_Test_SP 22
.venv\Scripts\python.exe bacnet_client.py pa MCP_Test_SP
.venv\Scripts\python.exe bacnet_client.py release MCP_Test_SP
```

After the write, `in8` on `MCP_Test_SP` should read 22 in Workbench. After the release it should be empty.

**5. Start the poller**

```
.venv\Scripts\python.exe poller.py --once     (one discovery and one poll, then exits)
run_poller.bat                                (keeps running in a window)
```

**6. Optional: try every tool in MCP Inspector**

```
npx @modelcontextprotocol/inspector C:\niagara-mcp\.venv\Scripts\python.exe C:\niagara-mcp\server.py
```

With pip: `npx @modelcontextprotocol/inspector niagara-mcp` (from the activated environment).

**7. Register with Claude Desktop**

The wizard offers this. To do it on its own:

```
.venv\Scripts\python.exe niagara_setup.py register
```

It adds the `niagara-bacnet` entry to Claude Desktop's config (`%APPDATA%\Claude\claude_desktop_config.json`, the Microsoft Store copy, or the macOS/Linux location) with this folder's paths (in a git clone) or the full path of the installed `niagara-mcp` command (with pip), keeps every other server and setting, and backs the file up first. A second run changes nothing. If the file is not valid JSON it is left alone and you are told why. `--dry-run` shows the change without making it; `--config` points the server at another config file.

Quit Claude Desktop fully (system tray → Quit) and reopen it. Leave `confirm_override` and `release_override` on "ask every time". To edit the file by hand instead, use `claude_desktop_config.example.json` (git clone) or `claude_desktop_config.pip.example.json` (pip). The pip block is:

```json
{
  "mcpServers": {
    "niagara-bacnet": {
      "command": "C:\\Users\\you\\niagara-venv\\Scripts\\niagara-mcp.exe",
      "args": [],
      "env": { "NIAGARA_MCP_HOME": "C:\\Users\\you\\niagara-data" }
    }
  }
}
```

Use the full path to the `niagara-mcp` command inside your virtual environment (Linux / macOS: `/home/you/niagara-venv/bin/niagara-mcp`); Claude Desktop does not activate environments. The `env` block is optional: `NIAGARA_MCP_HOME` keeps the files somewhere other than the per-user default.

**8. Acceptance prompts**

| Ask Claude | Expect |
| --- | --- |
| List the points on the JACE | the exported objects with their names |
| How hard is the JACE working? | CPU and heap values that match PlatformServices |
| Set the test setpoint to 22 | a preview; it writes only after you agree; `in8` reads 22 in Workbench |
| Release it | `in8` clears and the point falls back to its default |
| Set AHU1_SAT_SP to 15 / set the test setpoint to 40 | both refused |
| (unplug the JACE) Read MCP_Test_SP live | a clean timeout message |
| Show the audit log | a row for every write and release |
| What is the tag coverage? | counts of tagged, excluded, in review and failing |

**9. Make the poller always-on**

```
powershell -ExecutionPolicy Bypass -File install_poller_task.ps1
```

It starts at logon with no window and restarts after a failure. Close the `run_poller.bat` window first. Laptop sleep leaves gaps in history.

With pip there is no task script: run `niagara-mcp-poller` under whatever keeps processes running on your machine (Task Scheduler with the full path to `niagara-mcp-poller.exe`, a systemd unit, launchd). One poller per station, with `--station NAME`.

### Where files live

niagara-mcp keeps `config.yaml`, `data\` (the SQLite databases and exports), `logs\`, `reports\` and the 223P ontology in one "home" folder. It is chosen like this, first match wins:

1. `NIAGARA_MCP_HOME`, if that environment variable is set.
2. The current folder, or the git clone the code was loaded from, if it already has a `config.yaml` or a `data\` folder. This is why a git clone keeps working exactly as before.
3. A per-user folder: `%LOCALAPPDATA%\niagara-mcp` on Windows, `~/Library/Application Support/niagara-mcp` on macOS, `~/.local/share/niagara-mcp` on Linux.

A pip install with nothing set uses the per-user folder. `niagara-mcp-setup init` writes `config.yaml` there, and `niagara-mcp-setup doctor` prints the folder in use. Relative paths inside a config file (`data/bas.db`, `logs`) are taken from the folder that holds that config file. `NIAGARA_MCP_CONFIG` still points the server and poller at a different config file. Claude Desktop starts the server from an arbitrary folder, so with pip set `NIAGARA_MCP_HOME` in its config entry if you want anything other than the per-user folder (`niagara-mcp-setup register` adds it for you when it is set in your shell).

## Try it without a JACE

**Fuller bench:** the [virtual JACE](docs/VIRTUAL_JACE.md) (`vjace.py`, `niagara-mcp-vjace`) is a simulated station with twelve simulated field controllers behind it, two routed trunks, a building that responds to overrides, and faults you can switch on. The rest of this section is the smaller, flat simulator.

`run_sim.bat` starts a simulated JACE (one AHU, two VAVs, a boiler and pump, health AVs and the test points). `run_poller_sim.bat` polls it into a separate database, `data\sim.db`. With pip, run `niagara-mcp-sim` in one terminal and `NIAGARA_MCP_CONFIG=config.sim.yaml niagara-mcp-poller` in another (PowerShell: `$env:NIAGARA_MCP_CONFIG="config.sim.yaml"`); `config.sim.yaml` on its own means the copy shipped in the package. To point Claude Desktop at the simulator, add this to the server entry in the Claude config:

```json
"env": { "NIAGARA_MCP_CONFIG": "config.sim.yaml" }
```

`.venv\Scripts\python.exe tests\e2e_sim.py` runs the whole acceptance list against the simulator through a real MCP client (84 checks, about two and a half minutes).

`sim_jace.py --niagara` makes the simulator behave like a Niagara 4 BACnet export instead of a generic JACE stand-in: Tridium's vendor ID 36 and Niagara-style identity strings, Multi-State Value (commandable) and Multi-State Input objects with 1..N states, a commandable point that refuses writes at any priority but its BACnet Writable one (`WRITE_ACCESS_DENIED`), and objects named by their slot path with the meter's energy and frequency exported as no-units. `--niagara-no-export` is the same station with the BACnet licence's `export` attribute off: it exports only its Device object. Where each behaviour comes from is in the comments of `niagara_mcp/sim_jace.py`. `tests/e2e_niagara.py` runs both through the poller and a real MCP client (it needs `config.niagara.yaml`, which ships in `niagara_mcp/configs`).

## Tools

| Group | Tools |
| --- | --- |
| Read | `list_points`, `read_point`, `read_points`, `get_priority_array`, `get_station_health`, `poller_status`, `refresh_points` |
| History | `get_history`, `list_histories`, `link_history` |
| Overrides | `propose_override`, `confirm_override`, `release_override`, `list_active_overrides`, `get_audit_log` |
| Tagging | `find_points`, `get_equip`, `review_tags`, `approve_tags`, `tag_coverage`, `add_abbreviation`, `retag`, `export_model` (Haystack, Brick, 223P, CSV), `import_niagara_tags` |
| Drawings | `drawing_extract_schema`, `load_drawing_extract`, `crosscheck_drawing_pdf`, `review_graph`, `approve_graph`, `trace`, `get_equip_graph` |
| Stations | `list_stations` (every tool also takes an optional `station`) |
| Alarms | `list_alarms` (grouped by likely cause) |
| Schedules | `list_schedules`, `get_schedule`, `propose_schedule_change`, `confirm_schedule_change`, `propose_schedule_exception`, `confirm_schedule_exception` |
| Faults | `run_fault_checks` |
| Comfort | `comfort_report` |
| Commissioning | `cx_save_plan`, `cx_list_plans`, `cx_get_plan`, `cx_run_passive`, `cx_propose_test`, `cx_confirm_test`, `cx_report` |
| Sequences | `infer_sequence`, `read_control_details` |
| Energy | `energy_summary` |
| Reports | `building_report` |
| Field checks | `override_sweep`, `network_scan`, `read_controller`, `device_inventory`, `fox_hello` (Niagara only, off by default), `check_clock`, `alarm_audit`, `snapshot_settings`, `compare_settings` |
| Points lists | `export_points_list` (CSV, Excel, EDE), `import_points_list`, `compare_points_list` |
| Vendor bolt-ons | `vendor_info`, `vendor_checks`, `vendor_guide`, `vendor_api` |

Values come from the last poll (60 s by default). `read_point` with `live=true` forces a fresh BACnet read.

## Station identity and Niagara version

At each discovery the poller reads the controller's device object: vendor, model, firmware and software version. `get_station_health` and `list_stations` show it.

For a JACE, the Niagara version is picked out and explained:

- whether it is 4.15, the last Niagara 4 release and Tridium's long-term support release
- or an older 4.x that will need an upgrade path
- or Niagara 5, which this tool talks to over plain BACnet but has not yet been tested against

What a Niagara station reports about itself, as seen in a public plugfest capture (Steve Karg's library, plugfest-tridium-1.pcap, NiagaraAX 3.6 and 3.7; Tridium's N4 PICS does not print these strings): vendor ID 36, Vendor_Name `Tridium`, Model_Name `NiagaraAX Station`, Firmware_Revision `3.6.38` and Application_Software_Version `Tridium 3.6.38`, protocol revision 7, segmentation both ways. That AX station advertised a Max APDU of 480 even over IP; the `NiagaraAX BACnet Advanced Workstation` in the same capture advertised 1476 (firmware `3.7.18`, software `Tridium 3.7.18`). The version picker above finds the number inside the `Tridium ` prefix. Niagara 4 stations, as public internet-scan banners show them (Shodan's BACnet banners, releases from 4.3 to 4.14): Vendor_Name `Tridium`, Model_Name `Niagara4 Station` (no space), Firmware_Revision the dotted build (`4.14.0.162`), Application_Software_Version `Tridium 4.14.0.162`, Description `Local BACnet Device object`. Tridium's BTL listing for the EDGE-10 (BTL-31446) prints the same form (`4.14.3.24.6` / `Tridium 4.14.3.24.6`). An OEM-branded station can differ: one reported Vendor_Name `Tridium` but Application_Software_Version `Distech Controls 4.6.18213.1` with Firmware_Revision `4.4.92.2`, and an Alerton Compass (Niagara AX inside) reported Vendor_Name `Alerton`, Model_Name `Compass` and software `1.5.20170510.1 - BACnet: Tridium 3.8.41.32`. The version picker reads Firmware_Revision first, so these give the Niagara release (4.4 and 3.8). Other Model_Names banners show under Vendor_Name `Tridium`: `Niagara4 BACnet Advanced Workstation` and `Niagara4 BACnet Operator Workstation` (a Supervisor exporting as B-AWS or B-OWS), `NiagaraAX Station`, and OEM names such as `ENS-1` (Schneider's I/A Series G3 Enterprise Network Server, a Niagara AX supervisor), `TRD-SUP` and `PCI8000`; niagara-mcp treats any device with Vendor_Name `Tridium` as Niagara, so these get the version note too. What sets these strings is now known from Tridium's own code (the `bacnet-rt` module of Niagara 4.15.3.28, the station's Local Device object, read from a licensed install): Vendor_Name defaults to `Tridium`, Vendor_Identifier to 36, Model_Name to `Niagara4 Station`, Segmentation_Supported to segmented-both with Max_Segments_Accepted 255, APDU_Timeout 3000 ms and APDU_Segment_Timeout 2000 ms. Max_APDU_Length_Accepted defaults to 1476 but is an ordinary Local Device setting: the station clamps whatever is entered to between 50 and the largest maximum of its enabled ports. Jake's Honeywell JACE 9000 (Niagara 4.14.0.162) advertised **480** with segmentation both ways, so read it from the device rather than assuming 1476 (niagara-mcp sizes its ReadPropertyMultiple batches to what the station reports). Protocol_Revision is set when the station starts, to the revision that Niagara build supports: 18 on 4.15.3, and Jake's 4.14 station reported 16. When the station starts, Firmware_Revision is set to the BACnet module's own version and Application_Software_Version to that module's vendor plus version, which is why a Tridium build shows `4.14.0.162` / `Tridium 4.14.0.162` and an OEM build can show its own name (`Distech Controls 4.6...`). OEM builds checked the same way: JCI's FX Workbench 14.15.4.33 ships Tridium's Local Device class byte for byte (module vendor `Tridium` 4.15.4.24) and no JCI module changes these values, so an FX80 on that build reports 36, `Tridium` and `Niagara4 Station` despite JCI's PICS naming "Johnson Controls". Honeywell's Optimizer Advanced 4.13.2 does change them: the `honPlantControllerHMI-rt` module's HMI commissioning job calls `setBrandInformation`, which sets Vendor_Name `Honeywell` and Vendor_Identifier 17 (Model_Name is left as `Niagara4 Station`). So an Optimizer Advanced reports 17 / `Honeywell` once its HMI is commissioned and 36 / `Tridium` before; WEBs, Optimizer Supervisor and CIPer stations report 36 unless a Honeywell module does the same, and the version note follows the BACnet module, which normally matches the Niagara build. (The AX station in the plugfest capture also advertised 480.)


### Fox hello (optional, Niagara stations)

BACnet cannot tell a Honeywell WEBs station from a Vykon one when both report vendor ID 36. Niagara's own protocol, Fox, can: the first message a station sends on Fox, before anyone logs in, carries its licence **brandId** (the OEM brand), the exact Niagara build, the station name, the **licence host ID** (what Niagara Central and an SMA renewal are keyed on), the Java VM, the operating system and architecture, the time zone and the login scheme.

`fox_hello` sends that one hello (the same message Nmap's `fox-info` script sends) to the station's Fox port, reads the reply and disconnects. It never logs in and writes nothing. The result is stored, shown by `device_inventory`, and a later change of build, brand, host ID or station name is recorded as an identity change, so a Niagara upgrade shows up in the change list.

It is off by default because it opens a second protocol to the station. To use it:

```yaml
fox:
  enabled: true
  port: 1911      # 4911 for Fox over TLS (tls is then on by default)
  # verify_tls: false   # stations use self-signed certificates; nothing secret is sent
```

Many sites only allow Fox over TLS (4911), or block it between the office network and the JACE; then the tool says it got no hello. Everything past the hello (the component tree, alarms, histories, licence details) needs a station login, which niagara-mcp does not do: it reads the station over BACnet.

A BACnet device whose own Vendor_Name was not read is listed by its registered ASHRAE name (for example `Novar Corp./Trend Control Systems Ltd. (vendor id 91)`), from a short table of the makers common on Niagara jobs (`niagara_mcp/vendor_names.py`).

## Other AI clients

MCP is an open standard and this is a plain stdio server, so it is not tied to Claude. Anything that can start a local MCP server can use it:

- **ChatGPT desktop, Codex CLI and the Codex IDE extension** share one config. `niagara_setup.py register --client codex` adds the server to `~/.codex/config.toml` with `default_tools_approval_mode = "writes"`, so read-only tools run freely and anything that changes something asks first. ChatGPT on the web only uses remote servers, so it cannot reach this one.
- **Claude Code, VS Code (Copilot), Cursor, Windsurf, Cline, Gemini CLI** and others: `niagara_setup.py register --client print` prints the snippet or command for each, with this folder's paths filled in.

The safety model does not depend on the client. The allowlist, priority floor, one-time confirm tokens and audit log are enforced by the server and the poller. How well the two-step preview and confirm works still depends on the model following the server's instructions, and has only been tried with Claude.

## Vendor bolt-ons

Optional modules in `niagara_mcp/vendors/` that know one manufacturer's controllers:

| Bolt-on | Covers |
|---|---|
| `honeywell` | WEBs/Optimizer, classic Spyder, Stryker, IRM |
| `jci` (also `metasys`) | Metasys engines, field controllers, TEC3000, Facility Explorer (FX-PC, FX80/FX90, CCT); read-only Metasys REST |
| `kmc` | Conquest, FlexStat, SimplyVAV, BAC-5051E |
| `distech` | ECLYPSE, ECB; read-only ECLYPSE REST |
| `isma` | MAC36, AAC20, FCU, I/O modules |
| `phoenix` | ILC BI, CATAN, EMpro; read-only PLCnext REST |
| `delta` | O3, Red5, enteliBUS, enteliZONE, DSC/DAC |
| `reliable` | MACH-Pro family, RC-FLEX, SMART-Space |
| `alc` (also `webctrl`, `i-vu`) | Automated Logic OptiFlex, ZN/SE/ME; Carrier i-Vu / Open by model name |
| `trane` (also `tracer`, `symbio`) | Tracer SC/SC+, UC210/400/600/800, Symbio |
| `siemens` (also `desigo`, `apogee`) | Desigo PX, PXC, DXR, APOGEE, Desigo CC |
| `schneider` (also `ebo`, `continuum`) | EcoStruxure Building Operation, MP/RP, Continuum b3/bCX, SXWTRC |

A bolt-on turns on by itself when the station's controller is recognised by its BACnet vendor ID, vendor name or model (`vendors.enabled: auto`), or you list the ones you want. When on, it:

- names the product line and its BACnet behaviour (APDU size, segmentation, COV, the priorities the vendor's own tools use) in `vendor_info`, and warns when this tool's write priority is one of them
- reads the documented names of the product line's built-in applications (SimplyVAV, ECB-VAV, iSMA FCU/AHU/VAV, Honeywell IRM, JCI CCT naming) for auto-tagging, and leaves its diagnostic objects out
- checks the firmware or software a device reports against known version problems
- adds checks to `vendor_checks` (iSMA watchdog armed, IRM factory instance, Spyder limits) and notes to `network_scan` (duplicate KMC router instances, JCI controllers with DIP 128 left on, Distech/iSMA instances that no longer match the MAC)
- carries a field guide by topic (`vendor_guide distech "MS/TP"`): identification, addressing and MS/TP, programming workflow, tools and files, priorities, diagnostics, APIs, commissioning checklist, known problems and sources
- for Distech ECLYPSE and Phoenix PLCnext, reads the controller's own web API (`vendor_api`), read-only, with credentials in environment variables named in `config.yaml`

Every vendor fact is marked VERIFIED (vendor document, PICS, BTL listing or the ASHRAE vendor ID list), LIKELY (credible secondary source) or UNVERIFIED, and Claude is told to say so. Which vendor ID a device actually reports is often not published, so detection also uses the vendor-name and model strings. The bolt-ons have been tested against a simulator playing each vendor, not against the vendors' hardware; anything odd is more likely the bolt-on than the controller.

A new vendor is one file: subclass `VendorProfile` in `niagara_mcp/vendors/<id>.py` (set `PROFILE`), and add `niagara_mcp/vendors/guides/<id>.md`.

## Field checks

Tools any station gets, built from what techs repeat on every job:

| Tool | What it does |
| --- | --- |
| `override_sweep` | Reads every commandable point's priority array, relinquish default and out-of-service flag in one pass. Shows what is in hand and at which priority (with the ASHRAE or vendor meaning), anything at priorities 1-7, priority-8 overrides not placed through this tool, and setpoints that fall back to 0. |
| `network_scan` | Who-Is across the network, MS/TP trunks included: duplicate instances, MAC gaps and duplicates per trunk, slave-only MACs above 127, devices that stopped answering, and each device's bolt-on. |
| `read_controller` | Reads one field controller directly, past the station (`2001:5` or an IP): points, live values, priority arrays, and how they differ from the station's points of the same name. This is how an override made at the controller shows up. |
| `device_inventory` | Vendor, model, firmware, database revision, max APDU and segmentation, with every change since the poller started watching (a firmware update or program download shows up). |
| `check_clock` | The controller's clock against this computer's, in the site time zone: drift, an hour out (DST or zone), and the BACnet UTC offset and DST flag. |
| `alarm_audit` | The points making most of the alarms, chatter (cleared within a minute), and alarms still open. |
| `snapshot_settings` / `compare_settings` | Save identity and writable values before a controller swap, firmware update or download, then compare after. |
| `export_points_list` / `import_points_list` / `compare_points_list` | Export the station's points (CSV, Excel, or BACnet EDE for other tools); import the engineering points list (EDE, CSV, Excel) and see what is missing, extra, renamed or in different units. |

## Several stations, and controllers that are not JACEs

One config file can list several stations under `stations:` (see the end of `niagara_mcp/configs/config.example.yaml`). Each station gets:

- its own poller
- its own database (`data\<station>.db`)
- its own audit log
- its own reports folder
- its own local UDP port

Sites never mix: a token from one station is refused by another.

- **Station kinds:** `kind: niagara` is a JACE. `kind: bacnet` is any other BACnet/IP controller; it has no Niagara health points, and everything else works the same.
- **Choosing a station:** read tools take an optional `station` argument (the first station is the default). Tools that write must name the station, and every answer says which station and site it came from. `list_stations` shows all stations, with poller and alarm state.
- **Allowlists:** each station must set its own address, and its write allowlists go under that station. This keeps a point allowed at one site from being writable at another.
- **Running the pollers:** run one per station, with `run_poller.bat <station>` or `install_poller_task.ps1 -All` (one scheduled task each).

A controller on MS/TP behind a router can be addressed as `NET:MAC` (for example `2001:5`), with `local_ip` set explicitly. This works against the virtual JACE's simulated trunks; it has not been tried on real MS/TP. To look at one controller now and then, `read_controller` is simpler.

## Alarms

On every poll the poller checks each point's BACnet status flags. A point whose `in-alarm` or `fault` flag sets opens an alarm record; it closes when the flag clears. The record also keeps the event state at the start (`high-limit`, `offnormal`, `fault` and so on).

`list_alarms` shows:

- what is in alarm now
- with `active_only=false`, the history: start, clear, duration and value

Niagara sets `in-alarm` on an exported point whose component has an alarm extension in alarm. Points without alarm extensions never alarm here. (the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet) documents the second half. The first half, an alarm extension in alarm showing up as `in-alarm` on the export, is expected but not stated; check it on a bench station.)

From the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet) (alarm export prerequisites): only exported input, output and value objects alarm, the alarm extension must match the BACnet algorithm (for example an OutOfRangeAlarmExt on an analog point; a StatusAlarmExt is not supported), only one alarm extension per exported point is honoured, each alarm class used must be exported as a Notification Class, and Schedule and Calendar components cannot export alarms, so an alarm on a schedule never shows up here. From 4.14 the analog descriptors also expose fault high and low limits.

**Likely causes.** `list_alarms` also returns `groups`, and the building report lists them:

- every point of one controller in fault at once: the station lost that controller (three or more controllers at once: a trunk, router or power supply)
- a pump, boiler or fan that is commanded on but does not prove, or reports its own alarm: the temperature alarms it would cause are put under it

This is reasoning from what such equipment usually serves, not from the drawings, so it says "likely". A point that is both in alarm and in fault is listed once.

An alarm that clears and comes back within two minutes is kept as one alarm, with a flap count. This stops a flickering point from filling the list. The two minutes are set by `alarms.flap_window_s`.

## Schedules

BACnet Schedule objects in the export table are read at each discovery. In Workbench, export BooleanSchedule / NumericSchedule components as Schedule objects, through the **Export Table** (the Bacnet Export Manager), not the Bacnet Schedule Export Manager, which is the client-side feature that writes a Niagara schedule into someone else's device. EnumSchedule and StringSchedule export as Schedule objects too, and a CalendarSchedule exports as a Calendar. A TriggerSchedule cannot be exported. An exported enum point's range must start at 1 and have no gaps, or the object does not export at all. An exported Schedule's Priority_For_Writing defaults to 16 (all from the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet)). Exported calendars are read too: `list_schedules` shows their dates, and an exception that refers to a calendar shows which dates it covers. Writing the schedule back works the way point writes do: Tridium product support confirmed on Niagara Community that an exported schedule accepts a Weekly_Schedule write from a BACnet client once the station's `BACnet` user has write permission, and that a schedule which is itself imported from another station is read-only; JCI's FX80 PICS (an N4-based controller, LIT-12013160) marks Weekly_Schedule and Exception_Schedule writable. Both are documentation and a support answer, not a capture, so a first write on a new station is still worth checking in the schedule's editor. A station's exported schedule can also carry Null entries for its unscheduled periods (a Niagara Community report on an imported schedule; Niagara itself refuses to push a Null-valued schedule to another device); niagara-mcp reads and writes Null entries as release.

- `list_schedules` and `get_schedule` show the weekly program, Monday to Sunday.
- `propose_schedule_change` and `confirm_schedule_change` change one day at a time. They work like overrides: two steps, allowlisted under `writes.schedules`, optional allowed values, audited.

Before writing, the poller checks two things:

- the schedule's name
- that the station's copy still matches the one the preview was built from

If someone changed the schedule in Workbench in between, nothing is written.

**Holidays and special events.** `get_schedule` lists the schedule's exceptions: dates, date ranges, patterns and calendar references, each with its priority and program. `propose_schedule_exception` and `confirm_schedule_exception` can:

- **Add** a date or date range, for example "closed 2026-12-24 to 2027-01-02", or `*-12-25` for every Christmas.
- **Remove** any exception by its number.

The same rules apply as for the weekly program: allowlist, value limits, two steps, and a check that nothing changed on the station since the preview. Exceptions you don't touch are written back exactly as the station sent them.

## Fault detection

`run_fault_checks` runs nine rules over stored history. Each finding gives the equipment, points, duration and evidence.

- heating and cooling valves open together
- a fan or pump whose status does not follow its command
- short cycling (average rate, or the busiest hour)
- a sensor stuck at one value
- readings outside physical limits
- a coil that heats or cools with its valve commanded shut (leaking or stuck valve), on air handlers and VAV reheat
- mixed air temperature that does not fit the outside air damper command (stuck damper, or a wrong outside, return or mixed air sensor)
- supply air far from setpoint with the valve wide open, or plant water far from setpoint with its pump called to run
- VAV airflow off its setpoint (stuck damper, or not enough duct pressure)

The last four compare several points of one unit. They follow the ideas of the published air handler rules (NIST APAR, ASHRAE Guideline 36) but are not an implementation of Guideline 36. A VAV box is compared with its air handler when a drawing relation says which one feeds it, or when the station has only one. When a sensor is stuck, findings that rest on it are left out and the result says so. They have been tested on the virtual JACE's building (every fault found, no false findings in five kinds of weather), not on a real site, so expect to tune the limits.

Thresholds are under `fdd` in `config.yaml`. The rules go by the point tags, so tag first (`tag_coverage`). Findings are leads for a technician, not diagnoses.

## Comfort and runtime

`comfort_report` shows, per zone, how much of the occupied time it was within tolerance of setpoint, and how long it was too cold or too hot. Per fan, pump, boiler and compressor it shows run hours, starts and hours run outside occupied time. The building report includes it. Occupied time is the zone's own occupancy point, or the occupied hours in `config.yaml`.

## Notifications

The poller can send a message by email or to Teams when something new goes wrong. It is off until you set up `notify:` in `config.yaml` (see `config.example.yaml`).

- **What:** new alarms grouped by likely cause, a station that stops answering, a station short of CPU, heap or memory, overrides left in place for a day, and the weekly report.
- **Teams:** create a workflow from the "when a Teams webhook request is received" template and put its URL in an environment variable.
- **Email:** any SMTP server with TLS. Many Microsoft 365 tenants no longer allow password sign-in for SMTP; use Teams or a relay there.
- **Test it:** `niagara-mcp-notify --test`, or `--dry-run` to see what would go out.

If the computer that runs the poller is off, nothing is sent, not even that.

Alarm and point names leave the building in these messages. The webhook URL and passwords are only ever read from environment variables.

## ASHRAE 223P models

`export_model(format="s223")` writes an [ASHRAE 223P](https://docs.open223.info/) model of the station next to the Haystack and Brick exports. It is built from the same tags and approved drawing relations. It includes:

- **Equipment:** air handlers, terminals, boilers, pumps and fans. Each has inlet and outlet connection points with the right medium.
- **Parts:** the fans, dampers, coils, valves and filters the points reveal, joined inside their unit.
- **Points:** each becomes a sensor-observed or actuatable property, with a QUDT quantity kind and unit, and a `BACnetExternalReference` (device, object id, name, priority for writing).
- **Connections:** approved `feeds` relations from drawings become ducts and pipes.

Validating against the 223P ontology takes a few minutes. Run it from the command line; the ontology is downloaded on first use, into the `ontology` folder of the home folder (set `NIAGARA_MCP_223P_ONTOLOGY` to use a file somewhere else):

```
.venv\Scripts\python.exe s223.py validate data\exports\<file>_s223_<date>.ttl     (with pip: niagara-mcp-s223 validate ...)
```

The simulator's export validates with zero violations. 223P is still a proposed standard, so the ontology may change before it is published.

## Commissioning from a sequence of operations

Paste or attach a sequence of operations and ask Claude to commission the equipment. Claude turns the SOO into a test plan and saves it with `cx_save_plan`. Each step quotes the SOO clause it tests.

**Passive steps** check stored history or current values. Nothing is written. Examples:

- supply air temperature within 1 °C of setpoint while the fan is proven
- status follows command

Run them with `cx_run_passive`.

**Active steps** force a condition with temporary overrides and watch the response. Example: start the exhaust fan and expect status to prove within 15 s.

- `cx_propose_test` previews every write. After the user agrees, `cx_confirm_test` runs the step.
- Overrides use the normal allowlist and the configured write priority.
- They are always released at the end, pass or fail, even if the test errors.

A step is refused before anything is written if:

- this server already overrides one of its points, or
- something else already holds that priority (the release would clear it), or
- it would keep points overridden for more than 10 minutes.

`cx_report` writes the commissioning report: pass/fail per step, evidence, deficiencies and what was not tested. It is saved to `reports\<station>\`.

## Working out a sequence of operations

On an existing site the program files are often out of reach: a locked station, a controller with no tool licence, a previous contractor's job. `infer_sequence` drafts the sequence of operations from what the station does export, so you know what the equipment does before you integrate with it or change it.

It covers air handlers and rooftop units, VAV boxes, fan coils, heat pumps, and the hot water (boiler) and chilled water plants. Points are found by role from their tags and the words in their names (`SF_C`, `SAT_SP`, `CLG_VLV`, `HWS_T`, `BLR1_EN`), so the site does not have to be perfectly tagged.

Every statement in the draft is marked:

- **Confirmed**: stated by the controller itself. `read_control_details` reads, read-only, every BACnet Loop object (the PID loop's controlled point, setpoint, output, direct/reverse action, gains and output limits) and the alarm limits set on each point. Who holds each output's priority array (the station's own logic at 16, or an override) is also stated.
- **Observed**: inferred from trend history, with a confidence and the evidence behind it. It finds run schedules; interlocks and proofs, with the delay (status proves 300 s after the command); setpoints that are fixed or reset from outside air, as a straight-line schedule (16 °C at 10 °C OAT to 13 °C at 21 °C); outdoor air lockouts and plant enable points with their hysteresis; economizer high limits and the outside air minimum; heating and cooling start points around the zone setpoints; heat pump changeover; boiler and chiller staging, lead/lag rotation, pump lead/standby and flow-proof interlocks.
- **Unknown**: what the data cannot show yet: no point for it, no history, or the condition never happened in the window (heating in summer). Run it over a window that spans more weather to fill these in.

Observed statements are patterns in data, not a reading of the program. Treat the draft as a starting point to verify. `build_test_plan=true` saves a commissioning plan whose passive steps check each observed statement against history (run it with `cx_run_passive`). With `seqinfer.active_checks: true` in config.yaml, `include_active=true` also adds setpoint-bump tests for VAV boxes, fan coils and heat pumps; each goes through `cx_propose_test`, needs your agreement, runs at the write priority and is released afterwards. The draft is saved to `reports\<station>\soo_<equip>_<date>.md`.

Niagara exports Loop objects only where the station has a BACnet export for them, so on many sites everything is Observed. That is normal.

Tested on a synthetic site with known sequences (`tests/test_seqinfer.py`: an air handler, a VAV box, a heat pump, a fan coil, a two-boiler plant and a chiller plant over two weeks) and against the simulator's Loop object; not yet on a real site's history.

## Energy

`energy_summary` reports utility use from the station's meters. It reads counters, rate points and the station's own meter histories, and recognises meters by their BACnet units, tags and names.

| Commodity | Counters | Rates | Reported in |
| --- | --- | --- | --- |
| Electricity | kWh (Wh, MWh) | kW | kWh, kW |
| Thermal (BTU meters), heating and cooling apart | kBTU, ton-hours, kWh or GJ on a water loop | MBH, tons | kBTU and kBTU/h, plus kWh and GJ equivalents |
| Natural gas | m³, ft³, CCF, therms | m³/h, cfh | m³ (therms kept apart unless `gas_kbtu_per_m3` is set) |
| Domestic water | m³, L, US/imperial gallons | L/s, gpm | m³, m³/h |
| Steam | kg, lb | kg/h, lb/h | kg, kg/h |

For each meter it gives:

- use per day
- peak rate and when it happened
- baseload (10th percentile of hourly rate)
- how much was used outside occupied hours
- data coverage

It also gives a cost wherever a rate is set (`rate_per_kwh`, `rate_per_kbtu_heating` / `_cooling`, `rate_per_m3_gas`, `rate_per_therm`, `rate_per_m3_water`, `rate_per_kg_steam`).

**US units and currency.** Set `energy.units: us` to report in American units:

- gas in CCF (rates in CFH)
- water in US gallons (rates in gpm)
- steam in lb
- cooling also in tons and ton-hours

Thermal stays in kBTU, and electricity is unchanged. The US rates are `rate_per_ccf_gas`, `rate_per_kgal_water` (per 1000 gal) and `rate_per_klb_steam` (per 1000 lb). If those are unset, the metric rates are converted. `energy.currency` takes any three-letter code: CAD by default, or USD. Totals are kept per commodity and never added across commodities. A BTU meter's supply and return temperatures and loop flow are not treated as meters, and neither is HVAC loop or air flow. Occupied hours are under `energy` in `config.yaml` (default Mon–Fri 07:00–18:00, site time).

- **Counter resets and glitches:** a counter that resets is handled. An impossible jump is dropped, with a note.
- **Gaps:** a value is trusted for at most an hour, so outages are not counted as use.
- **Double counting:** when a rate point and a counter measure the same meter (kW and kWh, tons and ton-hours), only the counter goes in the totals.

The building report includes an energy section.

## Weekly building health report

`building_report` writes one Markdown page per station covering:

- communication, station load and software version
- active and frequent alarms
- fault findings
- energy use
- overrides still in place, and changes made through the tool
- tagging coverage
- commissioning results

To get it every week without asking, run `install_report_task.ps1` (Mondays at 07:00 by default). It writes `reports\<station>\<date>.md` for every station. `python report.py --all` (with pip, `niagara-mcp-report --all`) does the same by hand.

## History: two sources

**The poller's own samples.** From the first poll that sees a point, the poller stores a row whenever the value moves past its deadband, and at least every 15 minutes. Nothing to set up. It only reaches back to the day the poller first saw the point.

**The station's own histories.** A Niagara history can be exported as a BACnet Trend Log object, and the poller copies its records into the same database. That reaches back as far as the station has kept.

To export histories, in Workbench:

1. Open `Config > Drivers > BacnetNetwork > Local Device > Export Table`.
2. Right-click the Export Table and choose **Views > Bacnet Niagara Log Export Manager**. The ordinary Bacnet Export Manager view does not list histories. (That is the view's name in Tridium's BACnet guide; a newer Workbench may word it slightly differently.)
3. Click **Discover**. The station's histories appear in the top pane. Select them and click **Add**. Object Name defaults to the history's path, which works. A short name that starts with the name of the point it logs (`RTU1_SpaceTemp_History`) is easier to read.
4. Save, then ask Claude to refresh the points, or wait up to 15 minutes.

To check from the command line before involving the poller:

```
.venv\Scripts\python.exe bacnet_client.py histories
.venv\Scripts\python.exe bacnet_client.py history RTU1_SpaceTemp_History 10
```

How the copy works:

- New histories start copying as soon as discovery finds them, 18 records per request, one request at a time. After that each history costs one request every 5 minutes.
- The first page is read by position and the rest by time, the two methods every Niagara history export answers. Sequence numbers are not used, because a standard history export does not provide them. Only a history created through a BacnetTrendLogExt also answers by sequence number and includes log events (the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet), topic "History export"); this tool does not use that. Trend Log Multiple is not exported by Niagara, and the poller does not need it.
- A history is linked to its point by the reference the station gives, else by name. `list_histories` shows the links, and `link_history` sets one by hand.
- `get_history` uses the station's history when the window starts before the poller's samples do, and says which source it used. `source="station"` or `source="poller"` forces one.
- Trend log timestamps are the station's local time with no zone attached. They are converted with `site.tz` in `config.yaml`, which must be the station's time zone. `list_histories` warns when the station clock and the laptop disagree by more than two minutes. Time zone rules do change (Alberta, for example, stopped changing clocks in November 2026 and stays at UTC-6). A station or laptop with older zone rules reads an hour off until its zone data is updated.
- Settings are under `histories:` in `config.yaml`: `sync_interval_s`, `backfill_days` (0 = everything the station still holds), `records_per_request`, `retention_days`.

## How overrides are kept safe

- **Allowlist.** Only object names under `writes.allowlist` in `config.yaml` can be written. Analog points need `min` and `max`.
- **Two steps.** `propose_override` writes nothing. It returns a preview and a one-time token that expires in 2 minutes. `confirm_override` needs that token.
- **Priority 8 only.** Priorities 1 to 7 are refused in code (`MIN_WRITE_PRIORITY` in `niagara_mcp/config.py`); config cannot lower it.
- **Checked twice.** The MCP server checks the request, and the poller checks allowlist, limits and priority again before it touches BACnet. A row written straight into the database is refused.
- **Name re-check.** The allowlist is by object name, so the poller reads the object's name from the JACE immediately before writing and refuses if it has changed since discovery.
- **Commandable points only.** A point with no priority array is refused, because an override on it could not be released.
- **Read-back.** After the write the poller reads the priority-8 slot and the present value. If the slot does not hold the requested value the result is a failure. If a higher priority is in control, the result says the override is stored but not in control.
- **Unacknowledged writes are not called failures.** If the JACE does not answer a write, the result says the state is unknown and to check the priority array before retrying.
- **No late writes.** A request the poller has not picked up within 30 seconds is expired, so nothing lands after a restart.
- **No auto-expiry.** An override stays until `release_override`. `list_active_overrides` shows what this server has placed.
- **Audit.** Proposals, refusals, writes and releases go to the `audit` table and to `audit.log`.

## Tagging to 100%

The poller tags points as it discovers them. Haystack 4 tags are the master record; Brick classes are derived from them.

1. `tag_coverage` shows where things stand. `review_tags` lists what needs a decision, with the proposed tags and the reason.
2. Resolve each point with `approve_tags`: `accept` the proposal, `edit` it (tags and equip), or `exclude` it with a reason.
3. If a site uses an abbreviation the tagger does not know, `add_abbreviation` teaches it and re-runs the queue.
4. `export_model` writes Haystack JSON, a Brick `.ttl` (SHACL-validated) and a CSV tag sheet to `data\exports`. Files carry `_INCOMPLETE` until coverage is 100%.

A point counts as resolved only when it has `point` plus exactly one of `sensor`/`cmd`/`sp`, a tag for what it measures or controls, an `equipRef` and `siteRef`, a specific Brick class, units that fit the quantity, a function that fits the object type, and a plausible live value. Exclusion patterns are under `tagging.exclude` in `config.yaml`.

Equipment grouping depends on the name prefix (`AHU1_`, `VAV2_04_`, `BLR1_`, `PM1_`). Points with no recognisable prefix go to review, unless a rule under `tagging.equip_rules` in `config.yaml` says where the equipment sits in the name:

```yaml
tagging:
  equip_rules:
    # "Voltage L1 to N A", "Power Sum Element A" -> equipment PM-A; the matched ending is taken off the name
    - {pattern: '(?i)\s*(?:element\s*|\s)([A-H])$', id: 'PM-\1', name: 'Power Meter Element \1', kind: elecMeter}
```

Electrical metering is tagged with Haystack's `elec` set: `volt`, `current`, `power` (`active`, `reactive`, `apparent`), `energy` (`import`, `export`, `net`), `freq`, `pf`, with `avg`, `total`, `demand` and a `phase` value (`L1`, `L1-N`, `L1-L2`; `L-N` and `L-L` for an average across the phases). A meter channel `CH1` to `CH3` is read as the phase with the same number.

### Tags already in the station

`import_niagara_tags` takes a CSV exported from Workbench, with one row per point: an ord or slot path column, and either one column per tag (`hs:point`, `hs:sensor`...) or a single `tags` column. Pass the BACnet export table as a second CSV (object id and point ord columns) and points join exactly on object type and instance; without it they join by name. Precedence is manual approvals, then Niagara tags, then rules. Disagreements go to review.

## Drawings to graph

1. In Claude Desktop, attach a few sheets and ask Claude to extract them for `load_drawing_extract`. Claude calls `drawing_extract_schema` for the format.
2. For vector PDFs saved on the laptop, `crosscheck_drawing_pdf` compares what Claude read against the PDF text layer.
3. Everything loads as proposed, with its sheet number. `review_graph`, then `approve_graph` (in bulk or line by line; link near-miss point names to the right BACnet point).
4. `trace` follows `feeds` up or downstream with live values. `get_equip_graph` shows one piece of equipment with parts, points and what it serves.

## Files

Top folder:

| File | What it is |
| --- | --- |
| `niagara_mcp/` | The Python package (below). This is what `pip install niagara-mcp` installs. |
| `server.py`, `poller.py`, `niagara_setup.py`, `sim_jace.py`, `report.py`, `bacnet_client.py`, `s223.py` | Small launchers so `python server.py` and the `.bat` files keep working in a git clone. Each just calls the same function as the matching `niagara-mcp-*` command. |
| `pyproject.toml`, `requirements.txt` | Package metadata and the pinned dependencies (`requirements.txt` is the same list, for the `.bat` / `setup.sh` install). |
| `server.json`, `.github/workflows/` | MCP Registry entry; CI (tests, build and install check) and the release workflow that publishes to PyPI and the registry. |
| `setup.bat` / `setup.ps1`, `setup.sh` | One-step install for Windows, and for Linux/macOS; runs the wizard the first time. |
| `doctor.bat`, `terminal.bat` | The health check, and a command window in this folder with the virtual environment active. |
| `run_poller.bat`, `run_sim.bat`, `run_poller_sim.bat`, `install_poller_task.ps1`, `install_report_task.ps1` | Windows helpers: poller in a window, simulator, always-on poller task, weekly report task. |
| `claude_desktop_config.example.json`, `claude_desktop_config.pip.example.json` | The Claude Desktop entry, for a git clone and for a pip install. |
| `tests\` | Offline: `unit_checks.py`, `test_paths.py`, `test_stations_schedules.py`, `test_fdd.py`, `test_cx.py`, `test_energy.py`, `test_s223.py`, `test_setup_tools.py`, `test_vendors.py`. Simulator, through a real MCP client: `e2e_sim.py`, `e2e_features.py`, `e2e_vendors.py`. |

Inside `niagara_mcp/`:

| File | What it is |
| --- | --- |
| `server.py` | MCP server (stdio). Never talks BACnet. |
| `__main__.py` | `python -m niagara_mcp` and the `niagara-mcp` command: starts the server. |
| `paths.py` | Where config, data, logs and the ontology live (see [Where files live](#where-files-live)). |
| `poller.py` | Always-on poller: discovery, polling, history, station history copy, rollups, command execution. |
| `trendlog.py` | Station history logic: time conversion, linking a history to its point, hourly rollup. |
| `bacnet_client.py` | BACnet/IP client, and a command line for testing the station side. |
| `config.py`, `configs/` | Config loading and defaults; `configs/` holds `config.example.yaml`, `config.sim.yaml` and `config.multi.yaml`. |
| `db.py` | SQLite schema and shared queries (`data\bas.db`, WAL mode). |
| `overrides.py` | Write-safety rules used by both the server and the poller. |
| `tagger.py`, `quality.py`, `brick.py`, `model_export.py` | Tagging rules, checks and coverage, Brick derivation, exports. |
| `niagara_import.py` | Niagara tag import (CSV or nHaystack). |
| `graph.py` | Drawing extract schema, graph storage, trace. |
| `schedules.py` | Weekly schedule parsing, checks and comparison. |
| `fdd.py` | Fault-detection rules. |
| `cx.py` | Commissioning plans, passive checks, active test runner, report. |
| `s223.py` | ASHRAE 223P model export and validation. |
| `energy.py` | Meter discovery and energy summaries. |
| `report.py` | Building health report. |
| `sim_jace.py` | Simulated JACE (`--extras`: planted faults, alarms, schedules, a proving fan; `--generic`: a plain BACnet VAV controller; `--niagara`: a Niagara 4 export profile; `--niagara-no-export`: a licence that exports only the Device object). |
| `vendors/` | Vendor bolt-ons (one module per vendor, e.g. `honeywell.py`, `jci.py`, `trane.py`), their field guides (`guides/`), points-list importers and the framework (`base.py`). |
| `fieldtools.py`, `vendor_common.py` | Override sweep, network scan analysis, clock check, alarm audit, exports and snapshots; vendor-neutral checks. |
| `niagara_setup.py` | Setup wizard (`init`), AI-client registration (`register`) and the health check (`doctor`). |

## Troubleshooting

Run `doctor.bat` first: it checks each of these and names the fix.

| Symptom | Likely cause |
| --- | --- |
| `whois` says no response | Wrong `jace_address`, BACnet network not enabled on the JACE, different subnet with no route, or Windows Firewall dropping the reply. If YABE on the same laptop can see the JACE, add an inbound UDP rule: `New-NetFirewallRule -DisplayName "niagara-mcp BACnet" -Direction Inbound -Protocol UDP -LocalPort 47808,47810 -Action Allow -Profile Private,Domain` (elevated PowerShell). |
| "UDP port 47808 ... already in use" | YABE, Workbench's BACnet utilities or a second poller is running on the laptop. |
| "reports instance X, but config.yaml expects Y" | Fix `jace_device_instance`. |
| Write refused by the JACE (`WRITE_ACCESS_DENIED`) | One of the four station checks under "Allow BACnet writes": the descriptor's categories, the `BACnet` user, the role, or the category on the point. Tick Super User on the role briefly to tell a permission problem from a priority one. Otherwise the point is not exported as commandable, or the BACnet licence lacks export (server) write rights. |
| `list_points` shows 0 points with an `export_warning`, or `doctor` says "only the Device object is exported" | The station answers, but its object list holds nothing besides the Device object. If the Export Table has points in it, the BACnet licence's `export` attribute is false: the descriptors show fault with the Fault Cause "Server capability not licensed" (Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet), topic "Limits imposed by the BACnet licenses"). Get a licence with BACnet export enabled, restart the station, then run `refresh_points`. If the table is empty, add the points in Workbench. |
| An override reads back fine, then the field device drifts back to its own value a few minutes later | Some controllers behind the JACE (Honeywell TC500 and others) only hold a value that is re-written regularly and fall back to local control otherwise. The JACE, not niagara-mcp, does the downstream write: give those proxy points their own tuning policy with Max Write Time 1 minute (not the default policy, which would re-write everything). Source: Cochrane Tech Services knowledge base (read Dec 2026 with Neil's login), "Re-Write Policy Setup". |
| Controllers on a JACE's MS/TP trunk go down or fault after an upgrade to Niagara 4.9 or later | 4.9 changed the MS/TP link's hidden `usageTimeout` default from Fast 20 ms to Legacy 85 ms and added `txThrottle`; some devices cope badly with either. On the affected port's Link, unhide them in the Slot Sheet and set usageTimeout to Fast 20 ms or txThrottle to 0, one at a time. Leave both alone on a trunk that is healthy. Source: Cochrane Tech Services knowledge base (read Dec 2026 with Neil's login). |
| The JACE's application output shows QueueFullException (QFE) on BACnet writes | The station's write queue is full, usually from many writable points or tuning policies that write too often. Raise Max Queue Size and the worker pool on the BacnetNetwork's Worker and Write Worker slots. niagara-mcp's own writes are one at a time and do not cause this, but they wait behind the queue. Source: Cochrane Tech Services knowledge base (read Dec 2026 with Neil's login). |
| Export descriptor shows `{fault}` | A writable point with a null Fallback: set a real value. Otherwise read the descriptor's Fault Cause. |
| Claude says the poller is not running | Start `run_poller.bat` or the scheduled task. Check `logs\poller.log`. |
| Server missing in Claude Desktop | Run `niagara_setup.py register`, then quit and reopen Claude Desktop fully. Check `%APPDATA%\Claude\logs\mcp-server-niagara-bacnet.log`. Paths in the config must be absolute with doubled backslashes. |
| Values marked `stale` | The poller is stopped, the JACE is offline, or the laptop slept. |
| `histories` lists nothing | The histories were added in the wrong view. They must be added in the Bacnet Niagara Log Export Manager view of the Export Table. If the BACnet licence's `export` attribute is false, nothing but the Device object is exported and every descriptor goes into fault with the Fault Cause "Server capability not licensed" (the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet), topic "Limits imposed by the BACnet licenses"). |
| A history shows `error:` in `list_histories` | The message is the station's own. Check the descriptor's status in the Export Table, then `bacnet_client.py history NAME` to see the raw reply. |
| History times are an hour out | The station's time zone or clock differs from `site.tz`. Fix whichever is wrong; records already copied keep the times they were stored with. |

## What has been tested, and what has not

Tested: the full stack against simulated controllers on Linux with Python 3.13 and 3.14, through a real MCP client over stdio. `e2e_sim.py` (84 checks) covers the original tools. `e2e_features.py` covers two stations at once: alarms, schedule edits and refusals, per-station overrides, fault rules, passive and active commissioning, sequence inference, and reports. `e2e_vendors.py` (48 checks) covers the vendor bolt-ons and field checks against a simulated ECLYPSE. The offline suites also pass. CI runs all of them on every push.

The alarms, schedules, multi-station support, fault detection, commissioning, reports and 223P export have **only been tested against the simulator**. Before relying on them, try each one on a bench JACE.

Tested on a bench JACE (Niagara 4.14): discovery, polling, the override and release path through Claude Desktop, the allowlist refusal and the audit log.

Tested against a **Niagara profile of the simulator** (`sim_jace.py --niagara`, `tests/e2e_niagara.py`, 48 checks). The profile is modelled on the Niagara 4 BACnet Guide shipped with Niagara 4.15 (docBacnet) and on the 4.14.0.162 bench station; it is **still a simulator, not a Niagara station**, and the N4 device strings it reports (Model_Name `Niagara4 Station`, Vendor_Name `Tridium`, a dotted build and `Tridium <build>`) are the ones internet-scan banners show for real N4 stations. What it adds is end-to-end coverage of paths the generic simulator never reached: reading the station's identity and Niagara version, Multi-State Value and Input objects (State_Text, an override by state name or number, a state past the last one refused before anything is sent, release), a write the station answers with `WRITE_ACCESS_DENIED` (the message, the audit entry, no command left pending), slot-path object names (equipment from the device segment, no-units energy and frequency points held for review), and a station that exports only its Device object (the warning in `poller_status`, `list_points`, `get_station_health`, `refresh_points` and `doctor`). A passing run shows niagara-mcp handles those replies as the guide and the bench station describe them; it does not show a real station sends them that way.

Checked against real captured BACnet traffic (`tests/test_real_apdus.py`, 39 APDUs from the public captures at kargs.net/captures, listed with capture file and frame number in `tests/fixtures/real_apdus.json`). These captures come from other vendors' devices and test tools, **not from Niagara stations**; they show that the bytes niagara-mcp reads and writes are valid BACnet as real devices send and expect it, not that a Niagara station accepts them. What was checked:

- Schedules: two complete real schedule objects (23 and 10 exceptions, weekly parts, reference list) and the weekly or exception parts of three more (a yearly date, date ranges, an empty schedule) decode to the right times, values and priorities. The weekly-schedule write is byte-identical to what a real tester sent (whole 7-day array, and the same day encoding as its per-day writes), and the exception list is written back as the exact bytes read.
- Trend logs: real ReadRange replies (status and failure records, a time change, 42 real values, status flags, first-sequence-number) decode to the right stamps, values and flags, and the by-position and by-time requests are byte-identical to real ones.
- Writes: present-value writes on analog and binary objects at priority 8, 10 and 16, and a release (Null), are byte-identical to real WriteProperty requests; real write-access-denied and value-out-of-range errors and a SimpleACK are handled; priority arrays from real analog and binary outputs decode to the right slots.
- Alarms: in-alarm, fault and out-of-service status flags and event-state from real replies. niagara-mcp has no AcknowledgeAlarm, GetEventInformation or event-notification code, so there is nothing of those to check.

Still not checked against any real bytes: a Niagara schedule (export, weekly write or exception write), a Niagara Trend Log, a ReadRange reply with more-items set and a multi-page history read, multi-state writes, and segmented replies. The captures are also silent on whether a Niagara station fills in a date's weekday or the hundredths of a schedule time (niagara-mcp now copes with either).

Not tested, because it needs your machine or station:

- Anything on Windows itself: `setup.ps1`, the scheduled task, the firewall behaviour.
- Station histories against a real JACE. The copy is tested against simulated Trend Log objects only. Niagara's replies may differ in small ways (which properties a history export serves, how many records it puts in a reply, whether it fills the logged-point reference).
- Segmented replies from a real JACE. Requests are sized to fit one 480-byte frame so that they are not needed. A NiagaraAX station in a public capture advertised Max APDU 480 and segmentation both ways; Tridium's N4 PICS says the station transmits and receives segmented messages but gives no Max APDU.
- nHaystack over HTTP, and real Workbench CSV exports. The parsers go by column shape, but your column names may still need a tweak.
- Drawing extraction accuracy. The graph code is tested with a hand-written extract.
- Alarm flags and event states, and Schedule objects, as Niagara's BACnet export actually serves them (the encoding is checked against other vendors' real traffic, above). In particular, a whole weekly-schedule write to a Niagara station is documented and confirmed by Tridium support (above) but not yet captured.
- Controllers other than the simulator, including MS/TP devices behind a router.
- The vendor bolt-ons against each vendor's hardware: detection strings, the ECLYPSE and PLCnext web APIs (paths are from the vendors' documentation; their JSON has not been seen), and the network-scan rules on real MS/TP trunks.
- Things one read of a real device would settle (each is marked in its guide): the numeric vendor ID of a JCI FX-PC (CCT help documents 5, and the FX-PC PICS prints Vendor Name `Johnson Controls, Inc.`, the name registered to 5); the numeric vendor ID of a Carrier i-Vu / Open controller (the RTU Open guide documents 16, and internet-scan banners show Vendor_Name `Carrier Corporation`, the name registered to 16); whether a live ILC 2050 / 2250 BI answers `Niagara4 Station` and 36 as Phoenix's add-on package implies; the Model_Name and version strings of a Delta O3 room sensor and an eZ/eZV VAV (Red5, O3-DIN, enteliBUS-2 and the eZNT thermostat are now seen on live devices); whether a Symbio keeps its release in Application_Software_Version as the SC+ does; (an N4 station's Max APDU is configurable, default 1476; Jake's Honeywell JACE 9000 used 480); Settled since from live reads published by the Home Assistant BACnet integration: classic Spyder answers Model_Name `Spyder` (as the Spyder Tool's code says, which also gives vendor 17), PXC4/5/7 Firmware_Revision is a plain `02.23.273.19` (no `FW=` prefix), Delta V4 keeps its release in Application_Software_Version. From vendor code, still to be seen on a live device: Phoenix's Niagara add-ons leave the BACnet Local Device alone, so ILC BI and CATAN controllers report as Tridium Niagara stations, and so does a CIPer Model 30 (Tridium's stock BACnet module, no brand step). Settled since: the Model_Name of Reliable controllers (`MACH-ProWebCom`, `MACH-ProWebSys`, `MACH-ProCom`, `MACH-ProSys` in internet-scan banners); PXC4/5/7 (`PXC4.E16`, `PXC5.E24`, `PXC7.E400S` in banners) and APOGEE panels (`Siemens BACnet Field Panel` in banners and one third-party field report, with Vendor_Name `Siemens Schweiz` or `Siemens Building Technologies`); Tracer SC / SC+ version fields (banners: the release in Application_Software_Version as `v6.40.2415 (release)`, an OS build such as `R24.V5` in Firmware_Revision; this exposed the two-digit-minor bug fixed in this release); enteliBUS version fields (banners: `V3.40` or `4.18.0.114` in Application_Software_Version, a build in Firmware_Revision); whether a Niagara station accepts a weekly-schedule write (Tridium support and JCI's FX80 PICS: yes, with the `BACnet` user's write permission); and the instance of an iSMA module in slave mode (the manual's formula is `826000 + MAC + 128`, documented but not seen on a slave). Whether the slave's MS/TP address on the wire includes the 128 is still unread.

## Design notes

- **MCP SDK 2.x.** `FastMCP` was renamed `MCPServer` in mcp 2.0. The code targets mcp 2.3.0.
- **BAC0 starts the stack; bacpypes3 does the I/O.** BAC0's `write()` does not wait for or report the result, so reads and writes call the bacpypes3 application BAC0 wraps.
- **Poller architecture.** The MCP server never opens a BACnet socket; only the poller does, so Claude Desktop restarts never disturb the BACnet stack.
- **Brick classes come from a curated table first.** brickschema's `from_haystack` runs on Brick 1.5 but misclassified common points in testing (a duct static sensor as a differential pressure sensor, a boiler status as a run-time sensor). It is used for tag sets the table does not cover, and its disagreements are reported.
- **Locations are RealEstateCore classes.** Brick 1.5 deprecates its own Site/Floor/Zone classes in favour of REC, so exports use `rec:Site`, `rec:Level`, `rec:HVACZone`. Hydronic loops export as Brick collections (`rec:includes`) with `feeds` between the equipment on either side.
- **VBIS is equipment-only** and uses the Brick 1.3 master list, which is the last one brickschema ships.
- **Abbreviations** are seeded from brickschema's map plus a standard HVAC set. Teach site-specific ones with `add_abbreviation`.

## Maintainers and credits

- **Neil Carruthers** ([@neilcarruthers](https://github.com/neilcarruthers)): maintainer. Journeyman electrician and BAS integrator; owns the design, field testing and releases.
- **Jake**: co-built the server, poller and test suites.

Field reports are the most useful contribution: open an issue with what a real controller returned (model string, vendor ID, firmware format) so a bolt-on's UNVERIFIED claims can be settled.

## Contributing, security and licence

- [CONTRIBUTING.md](CONTRIBUTING.md): how to run the checks and the rules for write-path changes.
- [SECURITY.md](SECURITY.md): safe-use guidance and how to report a safety problem privately.
- [CHANGELOG.md](CHANGELOG.md)
- Licensed under the [MIT License](LICENSE).

Niagara, Workbench and JACE are trademarks of Tridium, Inc. This project is independent and not affiliated with or endorsed by Tridium or Honeywell.

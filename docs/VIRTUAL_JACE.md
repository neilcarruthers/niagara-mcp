# Virtual JACE bench

A simulated Niagara station with twelve simulated BACnet field controllers behind it, running a small office building with a gym. Use it to test niagara-mcp with no hardware.

**It is not Niagara.** There is no Tridium code, no Workbench connection, no station login and no licence. It behaves like a Niagara 4 station as seen from BACnet, which is all niagara-mcp uses. Passing here does not replace a test on a real JACE. The host ID in its Fox hello starts with `SIMULATED`.

## Run it

| | Windows (git clone) | Linux / macOS | pip |
| --- | --- | --- | --- |
| 1. The bench | `run_vjace.bat` | `.venv/bin/python vjace.py` | `niagara-mcp-vjace` |
| 2. The poller | `run_poller_vjace.bat` | `NIAGARA_MCP_CONFIG=config.vjace.yaml .venv/bin/python poller.py` | `NIAGARA_MCP_CONFIG=config.vjace.yaml niagara-mcp-poller` |

Run `setup.bat` or `./setup.sh` first if you have not. Startup takes about 10 seconds while it generates three days of history.

3. In the Claude Desktop entry for the server, set `"env": { "NIAGARA_MCP_CONFIG": "config.vjace.yaml" }`, then quit and reopen Claude Desktop.
4. Open the bench page at http://127.0.0.1:8095. It shows every point at the station, takes overrides, and switches faults on and off.

Stop any other poller first: both use UDP 47808.

### On another computer

Run the bench on one machine and the MCP on another, as with a real JACE:

```
.venv/bin/python vjace.py --ip 192.168.1.60/24 --port 47808
```

Then copy `niagara_mcp/configs/config.vjace.yaml` to `config.yaml` and change three lines: `jace_address: 192.168.1.60`, `bbmd_address: 192.168.1.60:47808`, `local_ip: auto`. Open UDP 47808 and 47820 and TCP 1911 on the bench machine. Keep it on a bench network: anything on that network can write to it, and it shows up in a Who-Is like real equipment. The device instances (1001, 3001, 2001001-2001007, 2002001-2002010) and network numbers (1000, 2001, 2002) must not clash with a live site.

### Options

`--season winter|spring|summer`, `--fast 10` (the building responds ten times faster; the clock stays real), `--fault ID` (repeatable), `--slot-names` (full slot-path object names), `--backfill-days N` (up to 14), `--brand webs`, `--help` for the rest.

## What is on it

| Controller | Address | Plays | Notes |
| --- | --- | --- | --- |
| VAV1_01 to VAV1_06 | 2001:1 to 2001:6 | Honeywell Spyder | 206-byte APDU, no segmentation, AV/BV have no priority array |
| FCU1 (and EF1) | 2001:7 | KMC BAC-9301C | lobby fan coil, washroom exhaust fan |
| AHU1 | 2002:1 | Distech ECB-650 | |
| HWPLANT | 2002:4 | JCI FX-PCA | two boilers, one pump, gas meter |
| CHWPLANT | 2002:5 | JCI FX-PCG | one chiller, one pump |
| PM1 | 2002:10 | power meter | exported under slot paths, energy and frequency with no units |
| RTU2 | port 47820 | KMC BAC-9311CE | gym rooftop, BACnet/IP |

The vendor names, models and firmware strings are there to exercise the vendor bolt-ons. They are chosen from what this repo documents, not recorded from devices, and the point lists are invented.

The station polls the controllers over real BACnet messages and exports 128 points, 101 histories, 3 schedules, a Holidays calendar and a Loop object. It is also a BACnet router and a BBMD, so `network_scan` reaches the trunks. The trunks are in memory: there is no RS-485 timing, token passing or baud rate.

### Writes

- Most setpoints and commands are BACnet Writable at priority 8.
- Refused with `WRITE_ACCESS_DENIED`: `BLR1_Ena`, `BLR2_Ena` and the VAV occupancy commands (nothing writable), `MCP_Test_P10` (priority 10 only), and the `Lobby_SP_Sched` schedule.
- An override goes station, then field controller, then building. For example, `AHU1_HW_Vlv` at 100% warms `AHU1_SAT` within a minute or two.

## The sequence it runs

This is the known answer to compare with `infer_sequence` and commissioning tests.

- **Occupancy:** office Mon-Fri 07:00-18:00, closed December 25. Gym Mon-Fri 08:00-21:00, closed on the dates in the Holidays calendar.
- **AHU1:** runs when occupied, or as a night cycle when a zone drops below 16 °C until all are above 18 °C. Supply air setpoint resets from 16 °C at 0 °C outside to 13 °C at 18 °C. Heating valve, then economizer (below 18 °C outside), then chilled water. Minimum outside air 20% occupied, 0% unoccupied. Chilled water locked out below 12 °C outside. Mixed air low limit starts at 9 °C. A separate duct high limit closes the heating valve between 35 and 38 °C. Freezestat trips below 2 °C mixed air for 60 s and latches. Fan speed holds 250 Pa.
- **VAV boxes:** occupied heating setpoint 21.5 °C, cooling 1 °C above. Unoccupied 17 °C and 28 °C. Airflow 60 to 300 L/s, up to 130 L/s in reheat.
- **Hot water:** the station enables the plant below 16 °C outside and disables it above 18 °C. Supply setpoint resets from 80 °C at -20 °C to 55 °C at 10 °C. The lag boiler starts when supply is more than 4 °C low for 5 minutes, or when the lead locks out. The station's own loop drives pump speed to hold 60 kPa.
- **Chilled water:** enabled when occupied and above 16 °C outside, off below 14 °C. Supply 7 °C.
- **Lobby fan coil:** 21 °C occupied and 18 °C otherwise, from `Lobby_SP_Sched`. Fan cycles on demand at night.
- **RTU2:** 20 °C, set back 4 °C. One gas stage, one compressor.

## Faults

Switch these on from the bench page or with `--fault`: `AHU1:fan_fail`, `AHU1:hw_valve_leak`, `AHU1:sat_frozen`, `AHU1:filter`, `AHU1:freeze_trip`, `AHU1:oat_bad`, `VAV1_03:damper_stuck`, `VAV1_05:sensor_open`, `BLR1:lockout`, `BLR2:lockout`, `HWP1:pump_fail`, `EF1:fan_fail`, `RTU2:short_cycle`, `JACE:cpu_high`, and `offline:<controller>`. Add `--fault-history` to run them through the generated history too, so `run_fault_checks` has days of the fault to find.

## Assumed, not confirmed

Check these on a real station before relying on them:

- A proxy point whose controller is down exports with the BACnet `fault` flag set.
- The station writes to a controller at the priority of its own active level, and releases the old level when that changes.
- An output the field controller drives itself shows the controller's value as its relinquish default.
- The station's alarm class sends no event notifications. niagara-mcp reads status flags instead.

## Test

`python tests/e2e_vjace.py` runs the bench, the poller and the MCP server together (59 checks, about two minutes). Some checks read the field controllers directly to prove a write arrived.

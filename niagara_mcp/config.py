"""Configuration loading for niagara-mcp.

One YAML file (config.yaml in the niagara-mcp home folder, see paths.py, or the path in the
NIAGARA_MCP_CONFIG environment variable) is shared by the poller, the MCP
server and the command-line tools.

A file can describe one station (the original layout) or several, under a
`stations:` mapping. Each station is the top-level settings with its own
section merged over them, and gets its own database, audit log, poller and
BACnet port, so sites never mix:

    stations:
      office:  {bacnet: {jace_address: 192.168.1.140}}
      plant:   {kind: bacnet, bacnet: {device_address: 192.168.1.60}}

`kind: niagara` (the default) is a JACE; `kind: bacnet` is any other BACnet/IP
controller, which has no Niagara health points.
"""

from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import Any

import yaml

from . import paths

# Priorities 1-7 are life safety / critical equipment. This floor is enforced in
# code and cannot be lowered from config.yaml.
MIN_WRITE_PRIORITY = 8

STATION_KINDS = ("niagara", "bacnet")

DEFAULTS: dict[str, Any] = {
    # niagara: a JACE / Niagara station. bacnet: any other BACnet/IP controller.
    "kind": "niagara",
    "site": {
        "id": "site",
        "name": "Site",
        "tz": "UTC",  # set site.tz in config.yaml to the station's zone
    },
    "paths": {
        "db": "data/bas.db",
        "exports": "data/exports",
        "audit_log": "audit.log",
        "logs": "logs",
        "reports": "reports",
    },
    "bacnet": {
        # Laptop address facing the JACE, with mask, e.g. "192.168.1.50/24".
        # "auto" picks the interface that routes to the JACE and assumes /24.
        "local_ip": "auto",
        "local_port": 47808,
        "local_device_instance": 3056001,
        "jace_address": "192.168.1.140",
        "jace_device_instance": None,
        "apdu_timeout_ms": 3000,
        "apdu_retries": 1,
        "bbmd_address": None,
        "bbmd_ttl": 900,
    },
    "health_points": {
        "cpu_pct": "Sys_CPU_Pct",
        "heap_used_mb": "Sys_Heap_Used_MB",
        "heap_max_mb": "Sys_Heap_Max_MB",
        "mem_free_mb": "Sys_Mem_Free_MB",
        "ru_used": "Sys_RU_Used",
    },
    "poller": {
        "poll_interval_s": 60,
        "heartbeat_s": 900,
        "object_list_refresh_s": 900,
        "command_check_s": 1.0,
        "retention_days": 90,
        "rpm_batch": 15,  # 15 points per request fits a 480-byte APDU unsegmented
        # Change needed before a new history row is stored, by BACnet unit.
        # "default" covers any analog unit not listed. Binary and multistate
        # points store every change.
        "deadband": {
            "default": 0.5,
            "degrees-celsius": 0.2,
            "degrees-fahrenheit": 0.4,
            "percent": 1.0,
            "percent-relative-humidity": 1.0,
            "pascals": 5.0,
            "kilopascals": 0.5,
            "liters-per-second": 5.0,
            "parts-per-million": 20.0,
            "megabytes": 5.0,
            # electrical metering
            "kilowatts": 0.05,
            "kilovolt-amperes": 0.05,
            "kilovolt-amperes-reactive": 0.05,
            "amperes": 0.1,
            "volts": 0.5,
            "hertz": 0.01,
            "kilowatt-hours": 0.1,
            "power-factor": 0.01,
        },
    },
    # Station histories: Niagara histories exported as BACnet Trend Log objects.
    "histories": {
        "enabled": True,
        # "auto": leave trend logs alone where a vendor bolt-on says reading them can overload the
        # controller (Trane UC600). true / false forces it either way.
        "skip_trend_logs": "auto",
        "sync_interval_s": 300,
        # How far back to read the first time a history is seen. 0 = everything
        # still in the station's buffer.
        "backfill_days": 0,
        # Records asked for per request. 18 fit in one 480-byte reply; the
        # station sends fewer when they do not fit.
        "records_per_request": 18,
        # Ceiling on history requests per sync pass, so a long backfill never
        # crowds out polling or overrides. A pass that hits it resumes at once.
        "max_requests_per_pass": 200,
        "retention_days": 730,
    },
    "writes": {
        "enabled": True,
        "priority": 8,
        "token_ttl_s": 120,
        # Minutes until the poller releases an override by itself, when the request does not say. None = it stays
        # until someone releases it.
        "release_after_min": None,
        "command_timeout_s": 15,
        # object name -> limits. Analog points need min and max.
        "allowlist": {},
        # Schedule object names Claude may edit (two-step confirm, like overrides).
        # name -> {} or {values: [allowed values]}. Empty = no schedule edits.
        "schedules": {},
        # Most time/value entries allowed in one day of a weekly schedule.
        "max_periods_per_day": 6,
    },
    # Alarms: tracked from each point's status flags (in-alarm, fault) on every poll.
    "alarms": {
        "enabled": True,
        "retention_days": 365,
        # an alarm that clears and comes back within this many seconds is counted as a flap of the
        # same alarm, not a new one
        "flap_window_s": 120,
    },
    # Energy summaries (energy_summary, building_report). Occupied hours are site local time.
    "energy": {
        "occupied_days": [0, 1, 2, 3, 4],  # Monday = 0
        "occupied_start": "07:00",
        "occupied_end": "18:00",
        "rate_per_kwh": None,  # e.g. 0.11 for an estimated cost
        "rate_per_kbtu": None,  # thermal, both services (heating/cooling below override it)
        "rate_per_kbtu_heating": None,
        "rate_per_kbtu_cooling": None,
        "rate_per_m3_gas": None,
        "rate_per_therm": None,
        "rate_per_m3_water": None,
        "rate_per_kg_steam": None,
        "gas_kbtu_per_m3": None,  # heat content, to relate therms and m³ (about 36.6 for natural gas)
        # "metric" (m³, kg) or "us" (CCF, US gallons, lb, tons). Thermal is kBTU in both.
        "units": "metric",
        # US-unit rates, used when units is "us" (the metric rates above are converted if these are unset)
        "rate_per_ccf_gas": None,
        "rate_per_kgal_water": None,  # per 1000 US gallons
        "rate_per_klb_steam": None,  # per 1000 lb
        "currency": "CAD",  # any currency code, e.g. USD
        "baseload_percentile": 10,
    },
    # BACnet Schedule objects in the export table.
    "schedules": {
        "enabled": True,
    },
    # Fault detection rules over stored history. Thresholds can be tuned per site.
    "fdd": {
        "window_hours": 24,
        "min_duration_min": 15,
        "sample_min": 5,
        "valve_open_pct": 10.0,
        "flatline_hours": 6,
        "max_starts_per_hour": 6,
        # a stored value is trusted for this long after its last row (longer gaps are treated as no data)
        "stale_min": 60,
        "temp_c_range": [-45.0, 130.0],
        "humidity_range": [0.0, 100.0],
        # rules that compare several points of one unit (fddrules.py)
        "settle_min": 15,
        "leak_dt_c": 3.0,
        "fan_heat_c": 1.5,
        "oa_fraction_error": 0.4,
        "min_oat_rat_split_c": 6.0,
        "off_setpoint_min": 60,
        "air_off_setpoint_c": 3.0,
        "hot_water_off_setpoint_c": 8.0,
        "chilled_water_off_setpoint_c": 3.0,
        "airflow_error_pct": 25.0,
    },
    # Warnings about the station itself (health.py), judged over the last half hour.
    "health_limits": {"cpu_pct": 80.0, "cpu_critical_pct": 95.0, "heap_pct": 85.0, "heap_critical_pct": 95.0, "mem_free_mb": 50.0},
    # comfort_report: how far a zone may be from setpoint and still count as comfortable.
    "comfort": {"tolerance_c": 1.5, "min_coverage_pct": 25.0},
    # Messages by email or Teams (notify.py). Off by default; secrets come from environment variables.
    "notify": {"enabled": False},
    # Sequence inference (infer_sequence): draft a sequence of operations from trends and controller settings.
    # active_checks lets infer_sequence add active steps (setpoint bumps) to the test plan it builds; each
    # still goes through cx_propose_test and the user's confirmation, at the write priority, and is released.
    "seqinfer": {
        "days": 14,
        "sample_min": 5,
        "stale_min": 60,
        "valve_open_pct": 5.0,
        "active_checks": False,
    },
    # Vendor bolt-ons (niagara_mcp/vendors/): auto uses the ones whose devices answer; none; or a list of ids
    "vendors": {"enabled": "auto"},
    # Niagara Fox hello (fox.py): before login a station tells who built it (licence brandId), its Niagara build,
    # licence host ID, Java VM, OS and time zone. Off by default: it opens a second protocol (TCP 1911, or 4911
    # with TLS) to the station. Nothing is logged in or written. Only for kind: niagara stations.
    "fox": {"enabled": False, "port": 1911, "tls": None, "verify_tls": False, "timeout_s": 5},
    "tagging": {
        # Points matching these patterns are resolved as excluded, with the
        # reason given. Checked against the BACnet object name.
        "exclude": [
            {"pattern": r"^MCP_Test_", "reason": "MCP override test point"},
            {"pattern": r"^Sys_", "reason": "JACE health diagnostic, not a building point"},
            {"pattern": r"^Spare", "reason": "spare point"},
        ],
        "auto_accept_confidence": 0.85,
    },
    "nhaystack": {
        "url": None,
        "user": None,
        # Name of the environment variable holding the password.
        "password_env": "NHAYSTACK_PASSWORD",
        "resync_hours": 0,
    },
}


class ConfigError(Exception):
    """Raised when config.yaml is missing something the code cannot default."""


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    """Thin wrapper over the merged config dict with resolved paths."""

    def __init__(self, data: dict, path: Path, station: str = "default"):
        self.data = data
        self.path = path
        # relative paths (data/, logs/ ...) sit beside the config file; a config shipped inside the package
        # (config.sim.yaml, config.multi.yaml) keeps its data in the home folder instead
        self.root = paths.home() if paths.is_bundled_config(path) else path.parent
        self.station = station

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def _resolve(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (self.root / p)

    @property
    def db_path(self) -> Path:
        return self._resolve(self.data["paths"]["db"])

    @property
    def exports_dir(self) -> Path:
        return self._resolve(self.data["paths"]["exports"])

    @property
    def audit_log_path(self) -> Path:
        return self._resolve(self.data["paths"]["audit_log"])

    @property
    def logs_dir(self) -> Path:
        return self._resolve(self.data["paths"]["logs"])

    @property
    def reports_dir(self) -> Path:
        return self._resolve(self.data["paths"]["reports"])

    @property
    def kind(self) -> str:
        return str(self.data.get("kind") or "niagara")

    @property
    def is_niagara(self) -> bool:
        return self.kind == "niagara"

    @property
    def schedule_allowlist(self) -> dict[str, dict]:
        return self.data["writes"].get("schedules") or {}

    @property
    def write_priority(self) -> int:
        return int(self.data["writes"]["priority"])

    @property
    def allowlist(self) -> dict[str, dict]:
        return self.data["writes"].get("allowlist") or {}

    def allow_entry(self, object_name: str) -> dict | None:
        """Allowlist entry for an object name (case-sensitive exact match)."""
        entry = self.allowlist.get(object_name)
        if entry is None and object_name in self.allowlist:
            return {}
        return entry

    def health_names(self) -> dict[str, str]:
        if not self.is_niagara:
            return {}
        return {k: v for k, v in (self.data.get("health_points") or {}).items() if v}


def config_path() -> Path:
    return paths.default_config_path()


def _read_raw(p: Path) -> dict:
    if not p.exists():
        raise ConfigError(
            f"Config file not found: {p}. Run niagara-mcp-setup init "
            "(or python niagara_setup.py init in a git clone) to create it."
        )
    with open(p, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{p.name} must be a YAML mapping")
    return raw


def _station_data(raw: dict, name: str, index: int) -> dict:
    """Top-level settings with one station's section merged over them."""
    base = {k: v for k, v in raw.items() if k != "stations"}
    own = (raw.get("stations") or {}).get(name) or {}
    if not isinstance(own, dict):
        raise ConfigError(f"stations.{name} must be a mapping")
    own = copy.deepcopy(own)
    bac = own.get("bacnet") or {}
    if not (bac.get("jace_address") or bac.get("device_address")):
        raise ConfigError(f"stations.{name}: set bacnet.jace_address (or device_address) for this station. "
                          "Each station must name its own controller.")
    # friendlier names for a controller that is not a JACE
    for alias, key in (("device_address", "jace_address"), ("device_instance", "jace_device_instance")):
        if alias in bac:
            bac.setdefault(key, bac.pop(alias))
    data = _deep_merge(_deep_merge(DEFAULTS, base), own)
    paths = data["paths"]
    own_paths = own.get("paths") or {}
    # each station keeps its own database, audit log, exports and reports unless told otherwise
    if "db" not in own_paths:
        paths["db"] = f"data/{name}.db"
    if "audit_log" not in own_paths:
        paths["audit_log"] = f"audit.{name}.log"
    if "exports" not in own_paths:
        paths["exports"] = f"{str(paths['exports']).rstrip('/')}/{name}"
    if "reports" not in own_paths:
        paths["reports"] = f"{str(paths['reports']).rstrip('/')}/{name}"
    # one poller per station, so each needs its own local UDP port
    if "local_port" not in bac:
        data["bacnet"]["local_port"] = int(data["bacnet"]["local_port"]) + index
    # and its own BACnet device instance on the network
    if "local_device_instance" not in bac:
        data["bacnet"]["local_device_instance"] = int(data["bacnet"]["local_device_instance"]) + index * 10
    site = data["site"]
    if "id" not in (own.get("site") or {}):
        site["id"] = name
    if "name" not in (own.get("site") or {}):
        site["name"] = name
    return data


def station_names(path: str | os.PathLike | None = None) -> list[str]:
    """Station names in the config file, in file order (['default'] for a one-station file)."""
    p = paths.resolve_config(path)
    raw = _read_raw(p)
    stations = raw.get("stations")
    return list(stations) if stations else ["default"]


def load_stations(path: str | os.PathLike | None = None) -> dict[str, Config]:
    """Every station in the config file, validated together."""
    p = paths.resolve_config(path)
    raw = _read_raw(p)
    stations = raw.get("stations")
    if stations is None:
        data = _deep_merge(DEFAULTS, raw)
        cfg = Config(data, p, "default")
        validate(cfg)
        return {"default": cfg}
    if not isinstance(stations, dict) or not stations:
        raise ConfigError("stations must be a mapping of station name -> settings")
    shared_writes = raw.get("writes") or {}
    for key in ("allowlist", "schedules"):
        if shared_writes.get(key):
            raise ConfigError(f"writes.{key} is set at the top level of a file with stations. Put it under each "
                              f"station (stations.<name>.writes.{key}), so a point can only be written at the "
                              "station it belongs to.")
    out: dict[str, Config] = {}
    for i, name in enumerate(stations):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}", str(name)):
            raise ConfigError(f"Station name {name!r}: use letters, digits, - and _ only")
        cfg = Config(_station_data(raw, str(name), i), p, str(name))
        validate(cfg)
        out[str(name)] = cfg
    for attr, label in (("db_path", "paths.db"), ("audit_log_path", "paths.audit_log")):
        seen: dict[Path, str] = {}
        for name, cfg in out.items():
            v = getattr(cfg, attr).resolve()
            if v in seen:
                raise ConfigError(f"Stations {seen[v]} and {name} share {label}; each station needs its own")
            seen[v] = name
    devices: dict[tuple, str] = {}
    for name, cfg in out.items():
        key = (str(cfg["bacnet"]["jace_address"]), cfg["bacnet"].get("jace_device_instance"))
        if key in devices:
            raise ConfigError(f"Stations {devices[key]} and {name} point at the same controller ({key[0]}).")
        devices[key] = name
    used: list[tuple[str, int, str]] = []
    for name, cfg in out.items():
        ip = str(cfg["bacnet"].get("local_ip") or "auto").split("/")[0].strip().lower()
        port = int(cfg["bacnet"]["local_port"])
        for other_ip, other_port, other in used:
            # "auto" may pick the same interface as an explicit address, so it clashes with anything on that port
            if port == other_port and (ip == other_ip or {"auto", "0.0.0.0"} & {ip, other_ip}):
                raise ConfigError(
                    f"Stations {other} and {name} both use local UDP port {port}. Each station's poller "
                    "needs its own bacnet.local_port."
                )
        used.append((ip, port, name))
    return out


def load_config(path: str | os.PathLike | None = None, station: str | None = None) -> Config:
    """One station's settings. Without a name: NIAGARA_MCP_STATION, else the first station."""
    stations = load_stations(path)
    name = station or os.environ.get("NIAGARA_MCP_STATION") or next(iter(stations))
    if name not in stations:
        raise ConfigError(f"No station named {name!r} in the config. Stations: {', '.join(stations)}")
    return stations[name]


def validate(cfg: Config) -> None:
    prio = cfg.data["writes"].get("priority")
    if not isinstance(prio, int) or not (MIN_WRITE_PRIORITY <= prio <= 16):
        raise ConfigError(
            f"writes.priority must be an integer from {MIN_WRITE_PRIORITY} to 16 "
            f"(got {prio!r}). Priorities 1-7 are never written."
        )
    allow = cfg.data["writes"].get("allowlist") or {}
    if not isinstance(allow, dict):
        raise ConfigError("writes.allowlist must be a mapping of object name -> limits")
    for name, entry in allow.items():
        if entry is None:
            allow[name] = {}
            continue
        if not isinstance(entry, dict):
            raise ConfigError(f"writes.allowlist.{name} must be a mapping (or empty)")
        lo, hi = entry.get("min"), entry.get("max")
        if (lo is None) != (hi is None):
            raise ConfigError(f"writes.allowlist.{name} needs both min and max, or neither")
        if lo is not None and not (float(lo) < float(hi)):
            raise ConfigError(f"writes.allowlist.{name}: min must be below max")
    if not cfg.data["bacnet"].get("jace_address"):
        raise ConfigError(f"{_where(cfg)}bacnet.jace_address (or device_address) is required")
    if cfg.kind not in STATION_KINDS:
        raise ConfigError(f"{_where(cfg)}kind must be one of {', '.join(STATION_KINDS)} (got {cfg.kind!r})")
    units = str((cfg.data.get("energy") or {}).get("units") or "metric").lower()
    if units not in ("metric", "us"):
        raise ConfigError(f"{_where(cfg)}energy.units must be metric or us (got {units!r})")
    cur = str((cfg.data.get("energy") or {}).get("currency") or "CAD")
    if not re.fullmatch(r"[A-Za-z]{3}", cur):
        raise ConfigError(f"{_where(cfg)}energy.currency must be a three-letter currency code such as CAD or USD")
    from . import vendors

    problem = vendors.validate(cfg)
    if problem:
        raise ConfigError(f"{_where(cfg)}{problem}")
    from . import notify

    problem = notify.validate(cfg)
    if problem:
        raise ConfigError(f"{_where(cfg)}{problem}")
    after = cfg.data["writes"].get("release_after_min")
    if after is not None and (isinstance(after, bool) or not isinstance(after, (int, float)) or not 1 <= after <= 10080):
        raise ConfigError(f"{_where(cfg)}writes.release_after_min must be 1 to 10080 minutes, or empty")
    sched = cfg.data["writes"].get("schedules") or {}
    if not isinstance(sched, dict):
        raise ConfigError(f"{_where(cfg)}writes.schedules must be a mapping of schedule name -> options")
    for name, entry in list(sched.items()):
        if entry is None:
            sched[name] = {}
        elif not isinstance(entry, dict):
            raise ConfigError(f"{_where(cfg)}writes.schedules.{name} must be a mapping (or empty)")
        elif "values" in entry and not isinstance(entry["values"], list):
            raise ConfigError(f"{_where(cfg)}writes.schedules.{name}.values must be a list")
        else:
            lo, hi = entry.get("min"), entry.get("max")
            if (lo is None) != (hi is None):
                raise ConfigError(f"{_where(cfg)}writes.schedules.{name} needs both min and max, or neither")
            if lo is not None and not float(lo) < float(hi):
                raise ConfigError(f"{_where(cfg)}writes.schedules.{name}: min must be below max")


def _where(cfg: Config) -> str:
    return "" if cfg.station == "default" else f"stations.{cfg.station}: "

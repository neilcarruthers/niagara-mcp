"""Configuration loading for niagara-mcp.

One YAML file (config.yaml next to this module, or the path in the
NIAGARA_MCP_CONFIG environment variable) is shared by the poller, the MCP
server and the command-line tools.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent

# Priorities 1-7 are life safety / critical equipment. This floor is enforced in
# code and cannot be lowered from config.yaml.
MIN_WRITE_PRIORITY = 8

DEFAULTS: dict[str, Any] = {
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
        "command_timeout_s": 15,
        # object name -> limits. Analog points need min and max.
        "allowlist": {},
    },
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

    def __init__(self, data: dict, path: Path):
        self.data = data
        self.path = path
        self.root = path.parent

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
        return {k: v for k, v in (self.data.get("health_points") or {}).items() if v}


def config_path() -> Path:
    env = os.environ.get("NIAGARA_MCP_CONFIG")
    return Path(env).resolve() if env else ROOT / "config.yaml"


def load_config(path: str | os.PathLike | None = None) -> Config:
    p = Path(path).resolve() if path else config_path()
    if not p.exists():
        raise ConfigError(
            f"Config file not found: {p}. Copy config.example.yaml to config.yaml "
            "and fill in the JACE address."
        )
    with open(p, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    data = _deep_merge(DEFAULTS, raw)
    cfg = Config(data, p)
    validate(cfg)
    return cfg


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
        raise ConfigError("bacnet.jace_address is required")

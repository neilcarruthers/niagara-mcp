"""Vendor bolt-ons: optional modules that know one manufacturer's controllers.

Each module in this package defines one VendorProfile subclass named PROFILE. Which
profiles a station uses is set by vendors.enabled in config.yaml:

    vendors:
      enabled: auto            # auto (default): profiles whose devices answer; none; or a list
      distech:                 # per-vendor settings, e.g. a read-only web API
        api: {url: https://10.0.0.30, user_env: ECLYPSE_USER, password_env: ECLYPSE_PASSWORD}

A profile that is not enabled adds nothing: no tags, no checks, no tools output.
"""

from __future__ import annotations

import importlib
import json
import threading
import os
import pkgutil
import re
from importlib import resources
from typing import Any

from .base import ApiError, CheckContext, Finding, HttpApi, ProductLine, VendorProfile

_REGISTRY: dict[str, VendorProfile] | None = None


def registry() -> dict[str, VendorProfile]:
    """Every bolt-on shipped with this copy, by id."""
    global _REGISTRY
    if _REGISTRY is None:
        found: dict[str, VendorProfile] = {}
        for mod in pkgutil.iter_modules(__path__):
            if mod.name.startswith("_") or mod.name in ("base", "importers"):
                continue
            module = importlib.import_module(f"{__name__}.{mod.name}")
            prof = getattr(module, "PROFILE", None)
            if isinstance(prof, VendorProfile) and prof.id:
                found[prof.id] = prof
        _REGISTRY = dict(sorted(found.items()))
    return _REGISTRY


def ids() -> list[str]:
    return list(registry())


def resolve(name: Any) -> str | None:
    """A bolt-on id from its id or one of its aliases ('metasys' -> 'jci')."""
    key = str(name or "").strip().lower()
    reg = registry()
    if key in reg:
        return key
    for pid, prof in reg.items():
        if key in (a.lower() for a in prof.aliases):
            return pid
    return None


def settings(cfg: Any) -> dict:
    return cfg.get("vendors") or {}


def enabled_setting(cfg: Any) -> Any:
    return settings(cfg).get("enabled", "auto")


def detect(info: dict | None) -> list[dict]:
    """Profiles that recognise this device, best first."""
    out = []
    for prof in registry().values():
        score, why, line = prof.match(info or {})
        if score > 0:
            out.append({"id": prof.id, "score": score, "reason": why, "line": line})
    # A device whose BACnet vendor ID or vendor name one bolt-on claims belongs to that vendor: drop other bolt-ons that
    # matched on the model string alone (e.g. Reliable "MP-C" vs Schneider "MP-C-24A").
    if any(d["score"] >= 0.85 for d in out):
        out = [d for d in out if d["score"] >= 0.85]
    return sorted(out, key=lambda d: -d["score"])


def active(cfg: Any, info: dict | None) -> list[tuple[VendorProfile, ProductLine | None, str]]:
    """(profile, product line, why) for every bolt-on this station uses."""
    setting = enabled_setting(cfg)
    reg = registry()
    if setting in (None, False, "none", "off", []):
        return []
    hits = {d["id"]: d for d in detect(info)}
    if isinstance(setting, str) and setting.lower() == "auto":
        return [(reg[d["id"]], d["line"], d["reason"]) for d in hits.values() if d["score"] >= 0.6]
    chosen = [setting] if isinstance(setting, str) else list(setting)
    out = []
    for vid in chosen:
        prof = reg.get(resolve(vid) or "")
        if prof is None or any(p is prof for p, _, _ in out):  # unknown, or named twice (jci and metasys)
            continue
        d = hits.get(prof.id)
        out.append((prof, d["line"] if d else None, d["reason"] if d else "enabled in config.yaml"))
    return out


def validate(cfg: Any) -> str | None:
    """A config error message, or None."""
    setting = enabled_setting(cfg)
    known = set(ids())
    if isinstance(setting, str):
        if setting.lower() in ("auto", "none", "off"):
            pass
        elif resolve(setting) is None:
            return f"vendors.enabled: unknown bolt-on {setting!r}. Known: auto, none, {', '.join(sorted(known))}"
    elif isinstance(setting, list):
        bad = [s for s in setting if resolve(s) is None]
        if bad:
            return f"vendors.enabled: unknown bolt-on(s) {bad}. Known: {', '.join(sorted(known))}"
    elif setting not in (None, False):
        return "vendors.enabled must be auto, none, or a list of bolt-on ids"
    for vid, opts in settings(cfg).items():
        if vid == "enabled":
            continue
        if resolve(vid) is None:
            return f"vendors.{vid}: no such bolt-on. Known: {', '.join(sorted(known))}"
        api = (opts or {}).get("api") if isinstance(opts, dict) else None
        if api:
            if not isinstance(api, dict) or not re.match(r"^https?://", str(api.get("url") or "")):
                return f"vendors.{vid}.api.url must start with http:// or https://"
            if re.match(r"^https?://[^/]*@", str(api.get("url"))):
                return f"vendors.{vid}.api.url: no user or password in the url; use user_env / password_env"
            for k in ("user", "password", "token"):
                if api.get(k):
                    return (f"vendors.{vid}.api.{k}: do not put credentials in config.yaml. Name an environment "
                            f"variable with {k}_env instead.")
    return None


def hint_key(name: str) -> str:
    """'S3_Space_Temperature', 's3 space temperature', 'AV115 S3 Space Temperature' -> one key.

    Vendor manuals mix spaces and underscores, and some list names with the object id in front.
    """
    s = re.sub(r"^(AI|AO|AV|BI|BO|BV|MSI|MSO|MSV|MI|MO|MV)\d+\s+", "", str(name or "").strip(), flags=re.I)
    return re.sub(r"[\s_\-]+", " ", s).strip().lower()


def tagging_extras(cfg: Any, info: dict | None) -> dict:
    """Abbreviations, equipment rules and exclusions contributed by the station's bolt-ons."""
    abbrev: dict[str, list[str]] = {}
    rules: list[dict] = []
    exclude: list[dict] = []
    hints: dict[str, tuple[str, str]] = {}
    override: dict[str, list[str]] = {}
    for prof, line, _why in active(cfg, info):
        abbrev.update({k.lower(): list(v) for k, v in prof.abbrev.items()})
        rules += [dict(r) for r in prof.equip_rules]
        exclude += [dict(e) for e in prof.exclude]
        if line is not None:
            override.update({k.lower(): list(v) for k, v in line.abbrev.items()})
            for name, text in line.name_hints.items():
                hints[hint_key(name)] = (text, f"{prof.name}: {line.name}")
    return {"abbrev": abbrev, "abbrev_override": override, "equip_rules": rules, "exclude": exclude,
            "name_hints": hints}


_API_CACHE: dict = {}
_API_LOCK = threading.Lock()


def api_client(cfg: Any, prof: VendorProfile) -> HttpApi:
    sect: dict = {}
    for k, v in settings(cfg).items():  # the section may sit under the id or an alias (jci / metasys)
        if k != "enabled" and isinstance(v, dict) and resolve(k) == prof.id and (v.get("api") or not sect):
            sect = v
    opts = sect.get("api") or {}
    if not opts.get("url"):
        raise ApiError("config", f"No API set up for {prof.name}. Add vendors.{prof.id}.api.url to config.yaml, with "
                                 "user_env / password_env (or token_env) naming environment variables.")

    def env(key: str) -> str | None:
        name = opts.get(key)
        if not name:
            return None
        val = os.environ.get(str(name))
        if val is None:
            raise ApiError("config", f"Environment variable {name} (vendors.{prof.id}.api.{key}) is not set.")
        return val

    key = (prof.id, json.dumps(opts, sort_keys=True, default=str))
    secrets = (env("user_env"), env("password_env"), env("token_env"))
    with _API_LOCK:  # one client per station config, so cookies and cached logins survive between tool calls
        cached = _API_CACHE.get(key)
        if cached is not None and cached[0] == secrets:
            return cached[1]
        api = HttpApi(str(opts["url"]), user=secrets[0], password=secrets[1], token=secrets[2],
                      verify_tls=bool(opts.get("verify_tls", True)), ca_file=opts.get("ca_file"),
                      timeout=float(opts.get("timeout_s", 10)), allow_http=bool(opts.get("allow_http", False)),
                      options=opts)
        _API_CACHE[key] = (secrets, api)
        return api


def guide_sections(vendor_id: str) -> dict[str, str]:
    """The vendor guide split by '## ' headings: {title: text}."""
    path = resources.files(__name__).joinpath("guides", f"{vendor_id}.md")
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"(?m)^## ", text)
    out = {"Overview": parts[0].strip()} if parts[0].strip() else {}
    for chunk in parts[1:]:
        title, _, body = chunk.partition("\n")
        out[title.strip()] = body.strip()
    return out


__all__ = ["ApiError", "CheckContext", "Finding", "HttpApi", "ProductLine", "VendorProfile", "active", "api_client",
           "detect", "guide_sections", "ids", "registry", "tagging_extras", "validate"]

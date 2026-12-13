"""Vendor-neutral field checks every station gets through vendor_checks, plus the
health-point check each bolt-on's diagnostic points feed.

Each check uses only what the poller already stores (no extra BACnet traffic).
"""

from __future__ import annotations

import re
from collections import Counter

from .vendors.base import CheckContext, Finding, VendorProfile


def _flags(ctx: CheckContext, pid: int) -> set[str]:
    cur = ctx.current.get(pid) or {}
    return {f for f in str(cur.get("status_flags") or "").split(",") if f}


def run(ctx: CheckContext) -> list[Finding]:
    out: list[Finding] = []
    oos = [p["name"] for p in ctx.points if "out-of-service" in _flags(ctx, p["id"])]
    if oos:
        out.append(Finding("warn", "out_of_service",
                           f"{len(oos)} point(s) are out of service: their value is frozen and ignores the field.",
                           oos, "Put them back in service in the controller once testing is done."))
    ovr = [p["name"] for p in ctx.points if "overridden" in _flags(ctx, p["id"])]
    if ovr:
        out.append(Finding("warn", "overridden_flag",
                           f"{len(ovr)} point(s) report the overridden status flag (a local or hand override "
                           "the BACnet priority array may not show, e.g. an HOA switch).",
                           ovr, "Check the hand/auto switches and local overrides at the controller."))
    flt = [p["name"] for p in ctx.points if "fault" in _flags(ctx, p["id"])]
    if flt:
        out.append(Finding("fault", "fault_flag", f"{len(flt)} point(s) report a fault (open/shorted sensor, "
                                                  "comm loss to the field device, or a reliability problem).", flt,
                           "Read the point's reliability property at the controller and check the wiring."))
    errs = [p["name"] for p in ctx.points if (ctx.current.get(p["id"]) or {}).get("error")]
    if errs:
        out.append(Finding("warn", "read_errors", f"{len(errs)} point(s) failed their last read.", errs,
                           "If they are behind a router (MS/TP), check that controller's comms."))
    dupes = [n for n, c in Counter(p["name"] for p in ctx.points).items() if c > 1]
    if dupes:
        out.append(Finding("warn", "duplicate_names", f"{len(dupes)} object name(s) are used more than once; "
                                                      "supervisors and tagging can mix them up.", dupes))
    unnamed = [f"{p['object_type']}:{p['instance']}" for p in ctx.points
               if re.fullmatch(r"(?i)(analog|binary|multi.?state)[ _-]?(input|output|value)[ _-]?\d+|[ABM][IOV]\d+",
                               str(p["name"] or ""))]
    if unnamed:
        out.append(Finding("info", "default_names", f"{len(unnamed)} point(s) still have default object names "
                                                    "(e.g. 'AV12'), so nothing can tell what they are.", unnamed,
                           "Name them in the engineering tool, or import the points list to map them."))
    return out


def health(prof: VendorProfile, ctx: CheckContext) -> list[Finding]:
    """Read the bolt-on's diagnostic points and report any outside their limits."""
    out: list[Finding] = []
    seen = []
    for hp in prof.health:
        for p in ctx.find(hp.pattern):
            val = (ctx.current.get(p["id"]) or {}).get("value")
            if val is None:
                continue
            seen.append(f"{hp.label}: {p['name']} = {val:g}")
            if hp.warn_above is not None and val > hp.warn_above:
                out.append(Finding("warn", f"health_{hp.key}", f"{hp.label} is {val:g} (above {hp.warn_above:g}).",
                                   [p["name"]]))
            if hp.warn_below is not None and val < hp.warn_below:
                out.append(Finding("warn", f"health_{hp.key}", f"{hp.label} is {val:g} (below {hp.warn_below:g}).",
                                   [p["name"]]))
    if seen:
        out.append(Finding("info", "health_points", f"{prof.name} diagnostics read: " + "; ".join(seen[:12])))
    return out

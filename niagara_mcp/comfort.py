"""Comfort and runtime: were the zones where they should be while people were in, and how hard did the equipment run?

Read from stored history (the poller's and the station's own). Occupied time comes from the zone's own occupancy point
when it has one, otherwise from the occupied hours in config.yaml (energy.occupied_*).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from . import energy, fdd, seqinfer, tagger
from .fddrules import _c

DEFAULTS = {"tolerance_c": 1.5, "min_coverage_pct": 25.0}


def report(conn: sqlite3.Connection, cfg, start: float, end: float, tz, equip: str | None = None) -> dict:
    s = {**DEFAULTS, **{k: v for k, v in dict(cfg.data.get("comfort") or {}).items() if v is not None}}
    ctx = fdd.Context(conn, fdd._settings(dict(cfg["fdd"])), start, end)
    es = energy.DEFAULTS | dict(cfg["energy"]) if hasattr(energy, "DEFAULTS") else dict(cfg["energy"])
    cal = energy.Calendar(es, tz, start, end)
    n = len(ctx.grid)
    hours = ctx.step_s / 3600.0
    config_occ = [any(o > 0 for _, _, o in cal.split(t, t + 1.0)) for t in ctx.grid]
    notes: list[str] = []
    tol = float(s["tolerance_c"])
    zones, short = [], []
    for g in seqinfer.groups(conn):
        if equip and tagger.norm_key(g["id"]) != tagger.norm_key(equip):
            continue
        zt = seqinfer.find(g["points"], "zone_t")
        if zt is None or g["kind"] in ("hwPlant", "chwPlant"):
            continue
        temp = _c(ctx.samples({"id": zt.id}), zt.units)
        hsp, csp = seqinfer.find(g["points"], "zone_hsp"), seqinfer.find(g["points"], "zone_csp")
        sp = seqinfer.find(g["points"], "zone_sp")
        lo = _c(ctx.samples({"id": (hsp or sp).id}), (hsp or sp).units) if hsp or sp else None
        hi = _c(ctx.samples({"id": (csp or sp).id}), (csp or sp).units) if csp or sp else None
        occ_p = seqinfer.find(g["points"], "occ")
        occ_v = ctx.samples({"id": occ_p.id}) if occ_p else None
        if temp is None or lo is None or hi is None:
            short.append(g["id"])
            continue
        occ = [occ_v[i] > 0.5 if occ_v is not None and occ_v[i] is not None else config_occ[i] for i in range(n)]
        rows = [(i, temp[i] - lo[i], temp[i] - hi[i]) for i in range(n) if occ[i] and None not in (temp[i], lo[i], hi[i])]
        occupied = sum(1 for x in occ if x)
        if not rows or not occupied or 100.0 * len(rows) / occupied < float(s["min_coverage_pct"]):
            short.append(g["id"])
            continue
        cold = [-a for _, a, _ in rows if a < -tol]
        hot = [b for _, _, b in rows if b > tol]
        zones.append({"equip": g["id"], "occupied_hours": round(len(rows) * hours, 1),
                      "in_band_pct": round(100.0 * (len(rows) - len(cold) - len(hot)) / len(rows), 1),
                      "too_cold_hours": round(len(cold) * hours, 1), "too_hot_hours": round(len(hot) * hours, 1),
                      "worst_below_c": round(max(cold), 1) if cold else 0.0, "worst_above_c": round(max(hot), 1) if hot else 0.0,
                      "occupancy_from": occ_p.name if occ_v is not None else "occupied hours in config.yaml"})
    zones.sort(key=lambda z: (z["in_band_pct"], z["equip"]))
    if short:
        notes.append(f"Not enough temperature, setpoint or occupied-time history for: {', '.join(sorted(short))}.")

    runs = []
    points = fdd._load_points(conn, equip)
    paired = {}
    for pts in fdd._by_equip(points).values():
        paired.update({c["id"]: st for c, st in fdd._pair_run_points(pts)})
    stems = {p["name"].rsplit("_", 1)[0] for p in points if fdd._is_binary(p) and {"run", "sensor"} <= p["m"]}
    seen: set[int] = set()
    for p in points:
        if not (fdd._is_binary(p) and "run" in p["m"] and p["equip_id"]) or p["id"] in seen:
            continue
        if "cmd" in p["m"]:
            if p["id"] in paired or p["name"].rsplit("_", 1)[0] in stems:   # the status says what really ran
                continue
        elif "sensor" not in p["m"]:
            continue
        seen.add(p["id"])
        vals = ctx.samples(p)
        if vals is None:
            continue
        known = [i for i, v in enumerate(vals) if v is not None]
        on = [i for i in known if vals[i] > 0.5]
        after = [i for i in on if not config_occ[i]]
        rows = [(t, v) for t, v in ctx.series(p["id"]).rows if v is not None]
        starts = sum(1 for (_, a), (t, b) in zip(rows, rows[1:], strict=False) if a <= 0.5 < b and t >= start)
        runs.append({"equip": p["equip_id"], "point": p["name"], "run_hours": round(len(on) * hours, 1),
                     "run_pct": round(100.0 * len(on) / len(known), 1), "starts": starts,
                     "after_hours": round(len(after) * hours, 1), "data_coverage_pct": round(100.0 * len(known) / n, 1) if n else 0.0})
    runs.sort(key=lambda r: (-r["after_hours"], r["equip"], r["point"]))
    total = sum(z["occupied_hours"] for z in zones)
    out: dict[str, Any] = {
        "tolerance_c": tol, "after_hours_means": f"outside {cal.describe(es)}", "zones": zones, "runtime": runs, "notes": notes,
        "overall_in_band_pct": round(sum(z["in_band_pct"] * z["occupied_hours"] for z in zones) / total, 1) if total else None}
    return out


def summarize(r: dict) -> str:
    lines = []
    if r["zones"]:
        lines += [f"Zones were within {r['tolerance_c']:g} °C of setpoint for **{r['overall_in_band_pct']:g}%** of occupied time.", "",
                  "| Zone | In band | Too cold | Too hot | Worst below | Worst above |", "|---|---|---|---|---|---|"]
        lines += [f"| {z['equip']} | {z['in_band_pct']:g}% | {z['too_cold_hours']:g} h | {z['too_hot_hours']:g} h | "
                  f"{z['worst_below_c']:g} °C | {z['worst_above_c']:g} °C |" for z in r["zones"]]
        lines.append("")
    if r["runtime"]:
        lines += [f"After hours means {r['after_hours_means']}.", "", "| Equipment | Point | Run hours | Running | Starts | After hours |",
                  "|---|---|---|---|---|---|"]
        lines += [f"| {x['equip']} | {x['point']} | {x['run_hours']:g} | {x['run_pct']:g}% | {x['starts']} | {x['after_hours']:g} h |"
                  for x in r["runtime"]]
        lines.append("")
    lines += [f"- {n}" for n in r["notes"]]
    return "\n".join(lines) or "No zones or run points with history."

"""Fault rules that compare several points of one unit: leaking valves, stuck dampers, wrong sensors, lost capacity.

fdd.py holds the single-point and command/status rules and runs these too. They follow the ideas behind the published
air handler rules (NIST's APAR, ASHRAE Guideline 36 AFDD) but are written for the points a site usually exports, with
wider margins and simpler conditions. They are not an implementation of Guideline 36. Every finding names the
measurements it rests on, because a wrong sensor looks the same as a wrong valve.

Points are found the way infer_sequence finds them (seqinfer.groups / find): from tags, names and descriptions.
"""

from __future__ import annotations

from typing import Any

from . import tagger

DEFAULTS: dict[str, Any] = {
    "settle_min": 15,             # a valve must have been shut (and the fan on) this long before a leak counts
    "leak_dt_c": 3.0,             # temperature change across a shut coil that counts as a leak
    "fan_heat_c": 1.5,            # allowance for fan heat in the supply air
    "oa_fraction_error": 0.4,     # mixed air implies this much more or less outside air than the damper command
    "min_oat_rat_split_c": 6.0,   # below this outside/return split the mixed air says nothing
    "off_setpoint_min": 60,       # how long off setpoint with the valve at its limit
    "air_off_setpoint_c": 3.0,
    "hot_water_off_setpoint_c": 8.0,
    "chilled_water_off_setpoint_c": 3.0,
    "airflow_error_pct": 25.0,    # of setpoint, and at least 10% of the largest flow seen
}


def _c(vals, units: str):
    """Temperatures in °C whatever the point uses."""
    if vals is None:
        return None
    if units == "degrees-fahrenheit":
        return [None if v is None else (v - 32) / 1.8 for v in vals]
    if units == "degrees-kelvin":
        return [None if v is None else v - 273.15 for v in vals]
    return vals


class Units:
    """The equipment groups of one run, with their series; built once per Context."""

    def __init__(self, ctx):
        from . import seqinfer

        self.ctx, self.find = ctx, seqinfer.find
        self.groups = seqinfer.groups(ctx.conn)
        self.s = {**DEFAULTS, **{k: v for k, v in ctx.s.items() if k in DEFAULTS and v is not None}}
        self.settle = max(1, int(-(-float(self.s["settle_min"]) * 60 // ctx.step_s)))
        self.long = max(1, int(-(-float(self.s["off_setpoint_min"]) * 60 // ctx.step_s)))

    def v(self, p):
        return None if p is None else self.ctx.samples({"id": p.id})

    def t(self, p):
        return None if p is None else _c(self.v(p), p.units)

    def on(self, p):
        vals = self.v(p)
        cut = 0.5 if p is None or not p.analog else 5.0
        return None if vals is None else [None if x is None else x > cut for x in vals]

    def fan(self, pts):
        return self.on(self.find(pts, "sf_sts")) or self.on(self.find(pts, "sf_cmd"))

    def held(self, flags, n: int):
        """True where the flag has been true for the last n samples too."""
        out, run = [], 0
        for f in flags:
            run = run + 1 if f else 0
            out.append(run > n)
        return out

    def ahu_for(self, equip: str):
        """The air handler that feeds a terminal unit: from an approved drawing relation, else the only one there is."""
        ahus = [g for g in self.groups if g["kind"] == "ahu" and self.find(g["points"], "zone_t") is None]
        rows = self.ctx.conn.execute(
            "SELECT a.equip_id AS src, b.equip_id AS dst FROM relations r JOIN entities a ON a.id=r.subject "
            "JOIN entities b ON b.id=r.object WHERE r.predicate='feeds' AND r.status='approved'").fetchall()
        key = tagger.norm_key(equip)
        fed_by = {tagger.norm_key(r["src"]) for r in rows if r["src"] and r["dst"] and tagger.norm_key(r["dst"]) == key}
        named = [g for g in ahus if tagger.norm_key(g["id"]) in fed_by]
        return named[0] if len(named) == 1 else ahus[0] if len(ahus) == 1 and not fed_by else None


def units(ctx) -> Units:
    if getattr(ctx, "_units", None) is None:
        ctx._units = Units(ctx)
    return ctx._units


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2]


def _wanted(points, u: Units, kinds):
    ids = {p["id"] for p in points}
    for g in u.groups:
        if g["kind"] in kinds and any(p.id in ids for p in g["points"]):
            yield g


def _emit(ctx, u, out, rule, severity, equip, pts, flags, need, message, evidence):
    from .fdd import _finding

    n, first, last = ctx.spells(flags)
    if n < need:
        return
    minutes = n * ctx.step_s / 60
    out.append(_finding(rule, severity, equip, [p.name for p in pts if p is not None], message(minutes),
                        {**evidence(), "samples": n}, first, last, minutes))


def _dur(minutes):
    from .fdd import _fmt_min

    return _fmt_min(minutes)


def _shut(vals, p):
    return None if vals is None else [None if v is None else (v <= 0.5 if not p.analog else v <= 2.0) for v in vals]


def check_leaking_valve(ctx, points):
    """A coil whose valve is commanded shut still changes the air temperature."""
    u, out, checked = units(ctx), [], 0
    lim, fan_heat = float(u.s["leak_dt_c"]), float(u.s["fan_heat_c"])
    for g in _wanted(points, u, ("ahu", "vav")):
        pts = g["points"]
        after = u.find(pts, "dat")
        hv, cv = u.find(pts, "htg"), u.find(pts, "clg")
        if g["kind"] == "ahu":
            before, fan = u.find(pts, "mat"), u.fan(pts)
        else:
            src = u.ahu_for(g["id"])
            before = u.find(src["points"], "dat") if src else None
            fan = u.fan(src["points"]) if src else None
            flow = u.v(u.find(pts, "flow"))
            if fan is not None and flow is not None:   # no airflow, no coil temperature worth reading
                fan = [f and q is not None and q > 0 for f, q in zip(fan, flow, strict=True)]
            cv = None
        a, b, h = u.t(after), u.t(before), _shut(u.v(hv), hv)
        c = _shut(u.v(cv), cv)
        if a is None or b is None or fan is None or (h is None and c is None):
            continue
        checked += 1
        allow = fan_heat if g["kind"] == "ahu" else 0.0
        n = len(a)
        steady = u.held([bool(fan[i]) and (h is None or h[i]) and (c is None or c[i]) for i in range(n)], u.settle)
        diff = [a[i] - b[i] if a[i] is not None and b[i] is not None else None for i in range(n)]
        for valve, sign, word in ((hv if h is not None else None, 1, "heating"), (cv if c is not None else None, -1, "cooling")):
            if valve is None:
                continue
            flags = [steady[i] and diff[i] is not None and sign * diff[i] - (allow if sign > 0 else 0) > lim for i in range(n)]
            _emit(ctx, u, out, "leaking_valve", "medium", g["id"], [valve, after, before], flags, ctx.min_samples,
                  lambda m, f=flags, w=word, v=valve: (
                      f"{g['id']}: {after.name} was {abs(_median([diff[i] for i in range(n) if f[i]])):.1f} °C "
                      f"{'above' if w == 'heating' else 'below'} {before.name} for {_dur(m)} with {v.name} commanded shut. "
                      f"The {w} valve is probably leaking by or stuck open; check it by hand, and check both sensors."),
                  lambda f=flags: {"median_change_c": round(_median([diff[i] for i in range(n) if f[i]]), 2), "limit_c": lim})
    return _one_sensor(out), checked


def _one_sensor(found: list[dict]) -> list[dict]:
    """Three or more boxes that all disagree with the same supply air sensor: blame the sensor, not every valve."""
    by_ref: dict[str, list[dict]] = {}
    for f in found:
        by_ref.setdefault(f["points"][-1], []).append(f)
    out = []
    for ref, fs in by_ref.items():
        if len(fs) < 3:
            out += fs
            continue
        worst = max(fs, key=lambda f: f["duration_min"])
        units_ = ", ".join(sorted(f["equip"] for f in fs))
        out.append({**worst, "equip": None, "points": [ref] + [f["points"][1] for f in fs],
                    "message": f"{len(fs)} units ({units_}) all read warmer than {ref} with their valves commanded shut. "
                               f"That many leaking valves is unlikely: check the {ref} sensor first.",
                    "evidence": {"units": sorted(f["equip"] for f in fs), "samples": worst["evidence"]["samples"]}})
    return out


def check_mixed_air(ctx, points):
    """Mixed air temperature does not fit the outside air damper position: a damper or one of three sensors is wrong."""
    u, out, checked = units(ctx), [], 0
    err, split = float(u.s["oa_fraction_error"]), float(u.s["min_oat_rat_split_c"])
    for g in _wanted(points, u, ("ahu",)):
        pts = g["points"]
        roles = [u.find(pts, r) for r in ("mat", "rat", "oat", "oad")]
        m, r, o, d, fan = u.t(roles[0]), u.t(roles[1]), u.t(roles[2]), u.v(roles[3]), u.fan(pts)
        if None in (m, r, o, d, fan):
            continue
        checked += 1
        n = len(m)
        ok = u.held([bool(f) for f in fan], u.settle)
        frac = [None if None in (m[i], r[i], o[i], d[i]) or abs(o[i] - r[i]) < split else (m[i] - r[i]) / (o[i] - r[i])
                for i in range(n)]
        flags = [ok[i] and frac[i] is not None and abs(frac[i] - d[i] / 100) > err for i in range(n)]

        def message(minutes, flags=flags, frac=frac, d=d):
            f, c = _median([frac[i] for i in range(n) if flags[i]]), _median([d[i] for i in range(n) if flags[i]])
            what = (f"works out to about {100 * f:.0f}% outside air" if -0.1 <= f <= 1.1 else
                    "lies outside the range between return and outside air, which is not possible")
            return (f"{g['id']}: the mixed air temperature {what} while {roles[3].name} was at {c:.0f}%, for {_dur(minutes)}. "
                    f"Either the damper is not where it is commanded, or one of {roles[0].name}, {roles[1].name} and "
                    f"{roles[2].name} reads wrong. Compare the outside air sensor with a known reading first.")
        _emit(ctx, u, out, "mixed_air_mismatch", "medium", g["id"], roles, flags, max(ctx.min_samples, u.long // 2), message,
              lambda f=flags, fr=frac: {"implied_oa_pct": round(100 * _median([fr[i] for i in range(n) if f[i]])),
                                        "damper_pct": round(_median([d[i] for i in range(n) if f[i]]))})
    return out, checked


def check_off_setpoint(ctx, points):
    """Supply air or plant water far from setpoint with the valve, or the plant, already flat out."""
    u, out, checked = units(ctx), [], 0
    lim = float(u.s["air_off_setpoint_c"])
    for g in _wanted(points, u, ("ahu",)):
        pts = g["points"]
        pv, sp = u.find(pts, "dat"), u.find(pts, "dat_sp")
        a, b, fan = u.t(pv), u.t(sp), u.fan(pts)
        if a is None or b is None or fan is None:
            continue
        checked += 1
        n = len(a)
        for role, sign, word, src in (("htg", -1, "below", "hot water or gas supply"), ("clg", 1, "above", "chilled water or compressor")):
            valve = u.find(pts, role)
            vv = u.v(valve)
            if vv is None or not valve.analog:
                continue
            flags = [bool(fan[i]) and None not in (a[i], b[i], vv[i]) and vv[i] >= 95 and sign * (a[i] - b[i]) > lim for i in range(n)]
            _emit(ctx, u, out, "off_setpoint", "high", g["id"], [pv, sp, valve], flags, u.long,
                  lambda m, f=flags, v=valve, w=word, s=src: (
                      f"{g['id']}: {pv.name} stayed {abs(_median([a[i] - b[i] for i in range(n) if f[i]])):.1f} °C {w} "
                      f"{sp.name} for {_dur(m)} with {v.name} fully open. The coil is not getting enough: check the {s}, "
                      "the valve and the coil."),
                  lambda f=flags: {"median_error_c": round(_median([a[i] - b[i] for i in range(n) if f[i]]), 2)})
    for g in _wanted(points, u, ("hwPlant", "chwPlant")):
        hot, pts = g["kind"] == "hwPlant", g["points"]
        pv, sp = u.find(pts, "hws" if hot else "chws"), u.find(pts, "hws_sp" if hot else "chws_sp")
        word = "pump"
        runs = [p for p in pts if word in p.words and not p.analog and not ({"alarm", "status"} & p.words)]
        a, b, run = u.t(pv), u.t(sp), u.on(runs[0]) if runs else None
        if a is None or b is None or run is None:
            continue
        checked += 1
        n, sign = len(a), -1 if hot else 1
        limit = float(u.s["hot_water_off_setpoint_c" if hot else "chilled_water_off_setpoint_c"])
        flags = [f and None not in (a[i], b[i]) and sign * (a[i] - b[i]) > limit
                 for i, f in enumerate(u.held([bool(x) for x in run], u.long))]
        _emit(ctx, u, out, "off_setpoint", "high", g["id"], [pv, sp], flags, u.long,
              lambda m, f=flags: (
                  f"{pv.name} stayed {abs(_median([a[i] - b[i] for i in range(n) if f[i]])):.1f} °C {'below' if hot else 'above'} "
                  f"{sp.name} for {_dur(m)} with the plant called to run ({runs[0].name}). Check the "
                  f"{'boilers' if hot else 'chillers'}, the pump and the flow."),
              lambda f=flags: {"median_error_c": round(_median([a[i] - b[i] for i in range(n) if f[i]]), 2)})
    return out, checked


def check_airflow(ctx, points):
    """A terminal box that does not deliver its airflow setpoint."""
    u, out, checked = units(ctx), [], 0
    for g in _wanted(points, u, ("vav",)):
        pts = g["points"]
        pf, ps, pd = u.find(pts, "flow"), u.find(pts, "flow_sp"), u.find(pts, "vav_dmp")
        q, sp = u.v(pf), u.v(ps)
        if q is None or sp is None:
            continue
        src = u.ahu_for(g["id"])
        fan = u.fan(src["points"]) if src else None
        steady = u.held([bool(f) for f in fan], u.settle) if fan is not None else None
        checked += 1
        n = len(q)
        top = max((x for x in q + sp if x is not None), default=0.0)
        tol = [None if s is None else max(float(u.s["airflow_error_pct"]) / 100 * s, 0.1 * top) for s in sp]
        # too little air only means something when the air handler is known to be running
        flags = [None not in (q[i], sp[i]) and (steady is None or steady[i])
                 and (q[i] - sp[i] > tol[i] or (steady is not None and sp[i] - q[i] > tol[i])) for i in range(n)]

        def message(minutes, flags=flags, q=q, sp=sp):
            have, want = _median([q[i] for i in range(n) if flags[i]]), _median([sp[i] for i in range(n) if flags[i]])
            unit = tagger.unit_symbol(pf.units)
            text = (f"{g['id']}: airflow was about {have:.0f} {unit} against a setpoint of {want:.0f} {unit} for {_dur(minutes)}.")
            dv = u.v(pd)
            if dv is not None:
                cmd = [dv[i] for i in range(n) if flags[i] and dv[i] is not None]
                if cmd:
                    text += f" {pd.name} was commanded to about {_median(cmd):.0f}%."
            return text + (" The damper is probably stuck or its actuator has slipped."
                           if have > want else " Check the damper, the duct static pressure and the flow sensor.")
        _emit(ctx, u, out, "airflow_off_setpoint", "medium", g["id"], [pf, ps, pd], flags, max(ctx.min_samples, u.long // 2), message,
              lambda f=flags: {"median_flow": round(_median([q[i] for i in range(n) if f[i]]), 1),
                               "median_setpoint": round(_median([sp[i] for i in range(n) if f[i]]), 1)})
    return out, checked


CHECKS = {"leaking_valve": check_leaking_valve, "mixed_air_mismatch": check_mixed_air,
          "off_setpoint": check_off_setpoint, "airflow_off_setpoint": check_airflow}

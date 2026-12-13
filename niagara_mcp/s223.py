"""ASHRAE 223P (s223) semantic model export.

Builds a 223P model from the same tables the Haystack and Brick exports use:

* each equip becomes an s223 Equipment subclass by kind (AirHandlingUnit,
  SingleDuctTerminal, Boiler, Pump, Fan, Chiller, FanCoilUnit, else Equipment)
  with inlet/outlet connection points of the right medium;
* the parts the points reveal (supply/return fan, outside-air damper, filter,
  heating/cooling coil, valves, the VAV damper and reheat coil) become contained
  Equipment, joined inside their container by internal Ducts and mapsTo links;
* each point becomes a Property with qudt:hasQuantityKind/hasUnit (analog) or
  s223:hasEnumerationKind (binary/multistate) and a BACnetExternalReference;
  analog sensors get a typed Sensor with an observation location;
* approved drawing 'feeds' relations become Ducts/Pipes between equipment.

The ontology (223p.ttl, the develop build from NREL BuildingMOTIF with the QUDT
pieces it needs) is only needed for validate(); build_graph() needs rdflib.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
import urllib.request
from pathlib import Path
from typing import Any

import rdflib
from rdflib import RDF, RDFS, XSD, Literal, Namespace, URIRef

from . import paths

S223 = Namespace("http://data.ashrae.org/standard223#")
BACNET = Namespace("http://data.ashrae.org/bacnet/2020#")
QUDT = Namespace("http://qudt.org/schema/qudt/")
QK = Namespace("http://qudt.org/vocab/quantitykind/")
UNIT = Namespace("http://qudt.org/vocab/unit/")
SH = Namespace("http://www.w3.org/ns/shacl#")

ONTOLOGY_URL = "https://raw.githubusercontent.com/NREL/BuildingMOTIF/main/libraries/ashrae/223p/ontology/223p.ttl"

# BACnet engineering units -> (QUDT unit, QUDT quantity kind)
UNITS: dict[str, tuple[str, str]] = {
    "degrees-celsius": ("DEG_C", "Temperature"), "degrees-fahrenheit": ("DEG_F", "Temperature"),
    "degrees-kelvin": ("K", "Temperature"), "delta-degrees-fahrenheit": ("DEG_F", "Temperature"),
    "delta-degrees-kelvin": ("K", "Temperature"),
    "pascals": ("PA", "Pressure"), "kilopascals": ("KiloPA", "Pressure"),
    "inches-of-water": ("IN_H2O", "Pressure"), "pounds-force-per-square-inch": ("PSI", "Pressure"),
    "percent": ("PERCENT", "DimensionlessRatio"), "percent-relative-humidity": ("PERCENT_RH", "RelativeHumidity"),
    "parts-per-million": ("PPM", "DimensionlessRatio"),
    "liters-per-second": ("L-PER-SEC", "VolumeFlowRate"), "liters-per-minute": ("L-PER-MIN", "VolumeFlowRate"),
    "cubic-feet-per-minute": ("FT3-PER-MIN", "VolumeFlowRate"), "cubic-meters-per-second": ("M3-PER-SEC", "VolumeFlowRate"),
    "us-gallons-per-minute": ("GAL_US-PER-MIN", "VolumeFlowRate"),
    "meters-per-second": ("M-PER-SEC", "Speed"), "feet-per-minute": ("FT-PER-MIN", "Velocity"),
    "watts": ("W", "Power"), "kilowatts": ("KiloW", "Power"), "megawatts": ("MegaW", "Power"),
    "watt-hours": ("W-HR", "Energy"), "kilowatt-hours": ("KiloW-HR", "Energy"), "megawatt-hours": ("MegaW-HR", "Energy"),
    "hertz": ("HZ", "Frequency"), "amperes": ("A", "ElectricCurrent"), "milliamperes": ("MilliA", "ElectricCurrent"),
    "volts": ("V", "Voltage"), "kilovolts": ("KiloV", "Voltage"), "millivolts": ("MilliV", "Voltage"),
}
# quantity kind implied by Haystack markers (wins over the unit when both are present)
TAG_QK = [("temp", "Temperature"), ("humidity", "RelativeHumidity"), ("pressure", "Pressure"),
          ("flow", "VolumeFlowRate"), ("co2", "DimensionlessRatio"), ("power", "Power"), ("energy", "Energy"),
          ("current", "ElectricCurrent"), ("volt", "Voltage"), ("freq", "Frequency")]
DIMENSIONLESS = {"DimensionlessRatio", "RelativeHumidity", "Dimensionless"}

AIR_HANDLERS = {"ahu", "rtu", "mau", "doas"}
VAV_KINDS = {"vav", "vavreheat", "vavcooling", "terminal"}
WATER_KINDS = {"boiler": "Water-HotWater", "chiller": "Water-ChilledWater"}
# markers that say what is measured where; used to pair a setpoint with its sensor
SP_KEY = {"air", "water", "hot", "chilled", "condenser", "discharge", "supply", "return", "mixed", "outside", "exhaust",
          "zone", "entering", "leaving", "temp", "pressure", "flow", "humidity", "co2", "delta", "filter"}


def _markers(text: str | None) -> set[str]:
    try:
        tags = json.loads(text or "{}")
    except ValueError:
        return set()
    return {k for k, v in tags.items() if v is True or v == "m:"} if isinstance(tags, dict) else set()


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(text))


class _Equip:
    def __init__(self, eid: str, kind: str, node: URIRef, label: str):
        self.id, self.kind, self.node, self.label = eid, kind, node, label
        self.ports: dict[str, URIRef] = {}  # name -> connection point of this equipment
        self.medium: dict[str, URIRef] = {}  # port name -> medium
        self.parts: dict[str, URIRef] = {}  # part key -> contained equipment
        self.part_ports: dict[str, tuple[URIRef | None, URIRef | None]] = {}
        self.part_medium: dict[str, URIRef] = {}
        self.mixed: URIRef | None = None  # mixing junction outlet (AHU)
        self.zone: URIRef | None = None  # DomainSpace served
        self.zone_port: URIRef | None = None
        self.air = False


class _Builder:
    def __init__(self, base_uri: str, site_name: str, device_instance: int | None, write_priority: int):
        if not base_uri.endswith(("#", "/", ":")):
            base_uri += "#"
        self.ns = Namespace(base_uri)
        self.site_name = site_name
        self.device_instance = device_instance
        self.write_priority = write_priority
        g = rdflib.Graph()
        for p, n in (("s223", S223), ("bacnet", BACNET), ("qudt", QUDT), ("quantitykind", QK), ("unit", UNIT),
                     ("model", self.ns)):
            g.bind(p, n)
        self.g = g
        self.stats: dict[str, Any] = {"equipment": 0, "parts": 0, "properties": 0, "sensors": 0, "connection_points": 0,
                                      "connections": 0, "spaces": 0, "unassigned_points": 0, "setpoint_links": 0,
                                      "skipped": [], "notes": []}
        self._cp_parent: dict[URIRef, URIRef] = {}
        self._cp_medium: dict[URIRef, URIRef] = {}
        self._cp_dir: dict[URIRef, str] = {}

    # ------------------------------------------------------------ primitives
    def node(self, *parts: Any) -> URIRef:
        return self.ns[_slug(".".join(str(p) for p in parts))]

    def concept(self, n: URIRef, cls: URIRef, label: str) -> URIRef:
        self.g.add((n, RDF.type, cls))
        self.g.add((n, RDFS.label, Literal(label)))
        return n

    def cp(self, owner: URIRef, name: str, direction: str, medium: URIRef, label: str, role: URIRef | None = None) -> URIRef:
        n = self.node(str(owner).rsplit("#", 1)[-1].rsplit("/", 1)[-1], name)
        cls = S223.InletConnectionPoint if direction == "in" else S223.OutletConnectionPoint
        self.concept(n, cls, label)
        self.g.add((n, S223.hasMedium, medium))
        self.g.add((owner, S223.hasConnectionPoint, n))
        self.g.add((n, S223.isConnectionPointOf, owner))
        if role is not None:
            self.g.add((n, S223.hasRole, role))
        self._cp_parent[n], self._cp_medium[n], self._cp_dir[n] = owner, medium, direction
        self.stats["connection_points"] += 1
        return n

    def maps_to(self, child_cp: URIRef, parent_cp: URIRef) -> None:
        self.g.add((child_cp, S223.mapsTo, parent_cp))

    def connection(self, cps: list[URIRef], medium: URIRef, label: str, key: str) -> URIRef:
        water = medium != S223["Fluid-Air"]
        n = self.concept(self.node("cnx", key), S223.Pipe if water else S223.Duct, label)
        self.g.add((n, S223.hasMedium, medium))
        for cp in cps:
            self.g.add((n, S223.cnx, cp))
            self.g.add((cp, S223.cnx, n))
            self.g.add((n, S223.connectsAt, cp))
            self.g.add((cp, S223.connectsThrough, n))
            owner = self._cp_parent[cp]
            self.g.add((n, S223.connectsFrom if self._cp_dir[cp] == "out" else S223.connectsTo, owner))
        self.stats["connections"] += 1
        return n

    # ------------------------------------------------------------ equipment
    def part(self, eq: _Equip, key: str, cls: URIRef, label: str, medium: URIRef | None = None,
             role: URIRef | None = None) -> URIRef:
        """A piece of equipment contained in eq; created once. Air/water parts get an inlet and an outlet."""
        if key in eq.parts:
            return eq.parts[key]
        n = self.concept(self.node(eq.id, key), cls, f"{eq.label} {label}")
        self.g.add((eq.node, S223.contains, n))
        if role is not None:
            self.g.add((n, S223.hasRole, role))
        eq.parts[key] = n
        if medium is not None:
            eq.part_ports[key] = (self.cp(n, "in", "in", medium, f"{eq.label} {label} inlet"),
                                  self.cp(n, "out", "out", medium, f"{eq.label} {label} outlet"))
            eq.part_medium[key] = medium
        if cls in (S223.HeatingCoil, S223.CoolingCoil, S223.Coil):
            # 223P coils carry the water side too (two more connection points)
            wm = S223["Water-HotWater"] if cls == S223.HeatingCoil else \
                S223["Water-ChilledWater"] if cls == S223.CoolingCoil else S223["Fluid-Water"]
            eq.part_ports[key + ".w"] = (self.cp(n, "w_in", "in", wm, f"{eq.label} {label} water inlet"),
                                         self.cp(n, "w_out", "out", wm, f"{eq.label} {label} water outlet"))
        self.stats["parts"] += 1
        return n

    def series(self, elements: list[tuple[URIRef | None, URIRef | None]], start_map: URIRef | None,
               end_map: URIRef | None, key: str, label: str) -> None:
        """Join (inlet, outlet) pairs in order with internal ducts; the first inlet maps to the
        container's inlet, the last outlet to the container's outlet."""
        air = S223["Fluid-Air"]
        prev_out = None
        for i, (cin, cout) in enumerate(elements):
            if i == 0:
                if cin is not None and start_map is not None:
                    self.maps_to(cin, start_map)
            elif prev_out is not None and cin is not None:
                self.connection([prev_out, cin], air, f"{label} internal duct {i}", f"{key}.{i}")
            prev_out = cout
        if prev_out is not None and end_map is not None:
            self.maps_to(prev_out, end_map)

    def water_port(self, eq: _Equip, direction: str, medium: URIRef) -> URIRef:
        """Water inlet/outlet on air-side equipment (for a coil fed by a boiler, chiller or pump)."""
        name = f"{'hw' if medium == S223['Water-HotWater'] else 'chw' if medium == S223['Water-ChilledWater'] else 'w'}_{direction}"
        if name in eq.ports:
            return eq.ports[name]
        port = self.cp(eq.node, name, direction, medium, f"{eq.label} water {'inlet' if direction == 'in' else 'outlet'}")
        eq.ports[name], eq.medium[name] = port, medium
        coil = "hc" if medium == S223["Water-HotWater"] else "cc" if medium == S223["Water-ChilledWater"] else None
        if coil and coil + ".w" in eq.part_ports:
            cin, cout = eq.part_ports[coil + ".w"]
            self.maps_to(cin if direction == "in" else cout, port)
        return port


def _point_features(m: set[str]) -> dict[str, bool]:
    heat = bool(m & {"hot", "heat", "heating", "reheat"}) and "chilled" not in m
    cool = bool(m & {"chilled", "cool", "cooling"})
    return {
        "filter": "filter" in m,
        "heat": heat, "cool": cool,
        "valve": "valve" in m,
        "damper": "damper" in m,
        "fan": "fan" in m,
        "pump": "pump" in m,
    }


def build_graph(conn: sqlite3.Connection, *, base_uri: str, site_name: str, device_instance: int | None,
                write_priority: int = 8) -> tuple[rdflib.Graph, dict]:
    """Build the 223P model. Returns (graph, stats)."""
    if device_instance is None:
        try:
            row = conn.execute("SELECT device_instance FROM poller_status WHERE id=1").fetchone()
            device_instance = row["device_instance"] if row else None
        except sqlite3.OperationalError:
            device_instance = None
    b = _Builder(base_uri, site_name, device_instance, write_priority)
    g, st = b.g, b.stats
    AIR = S223["Fluid-Air"]

    points = [p for p in conn.execute("SELECT * FROM points WHERE present=1 ORDER BY name")]
    by_equip: dict[str, list] = {}
    for p in points:
        if p["tag_status"] == "excluded":
            st["skipped"].append({"point": p["name"], "reason": "excluded"})
            continue
        by_equip.setdefault(p["equip_id"] or "", []).append(p)

    # site-level system: groups every exported equipment and holds points with no equipment
    system = b.concept(b.node("system", "hvac"), S223.System, f"{site_name} HVAC system")
    space = None

    def physical_space() -> URIRef:
        nonlocal space
        if space is None:
            space = b.concept(b.node("space", "site"), S223.PhysicalSpace, site_name)
            st["spaces"] += 1
        return space

    # ------------------------------------------------------------ equipment and parts
    equips: dict[str, _Equip] = {}
    for e in conn.execute("SELECT * FROM equips ORDER BY id").fetchall():
        kind = (e["kind"] or "").strip()
        k = kind.lower()
        label = e["dis"] or e["id"]
        n = b.node("equip", e["id"])
        eq = _Equip(e["id"], k, n, label)
        pts = by_equip.get(e["id"], [])
        feats = {f: False for f in ("filter", "heat", "cool", "valve", "damper", "fan", "pump")}
        hv = cv = False
        fans: set[str] = set()
        dampers: set[str] = set()
        zone = False
        for p in pts:
            m = _markers(p["tags"])
            f = _point_features(m)
            for key, v in f.items():
                feats[key] = feats[key] or v
            if f["valve"] and f["heat"]:
                hv = True
            if f["valve"] and f["cool"]:
                cv = True
            if f["fan"]:
                fans.add("rf" if "return" in m else "ef" if "exhaust" in m else "sf")
            if f["damper"]:
                dampers.add("ra" if "return" in m else "oa" if ("outside" in m or k in AIR_HANDLERS) else "d")
            zone = zone or "zone" in m
        equips[e["id"]] = eq
        st["equipment"] += 1
        g.add((system, S223.hasMember, n))

        if k in AIR_HANDLERS:
            eq.air = True
            b.concept(n, S223.AirHandlingUnit, label)
            eq.ports["oa"] = b.cp(n, "oa", "in", AIR, f"{label} outside air inlet", S223["Role-OutdoorAirIntake"])
            if k not in {"mau", "doas"}:
                eq.ports["ra"] = b.cp(n, "ra", "in", AIR, f"{label} return air inlet", S223["Role-Return"])
            eq.ports["sa"] = b.cp(n, "sa", "out", AIR, f"{label} supply air outlet", S223["Role-Supply"])
            oa_branch, ra_branch, supply = [], [], []
            if "oa" in dampers or "d" in dampers:
                b.part(eq, "oad", S223.Damper, "outside air damper", AIR, S223["Role-OutdoorAirIntake"])
                oa_branch.append(eq.part_ports["oad"])
            if "ra" in dampers:
                b.part(eq, "rad", S223.Damper, "return air damper", AIR, S223["Role-Return"])
                ra_branch.append(eq.part_ports["rad"])
            if "rf" in fans:
                b.part(eq, "rf", S223.Fan, "return fan", AIR, S223["Role-Return"])
                ra_branch.append(eq.part_ports["rf"])
            if feats["filter"]:
                b.part(eq, "flt", S223.Filter, "filter", AIR)
                supply.append(eq.part_ports["flt"])
            if feats["cool"]:
                b.part(eq, "cc", S223.CoolingCoil, "cooling coil", AIR, S223["Role-Cooling"])
                supply.append(eq.part_ports["cc"])
            if feats["heat"]:
                b.part(eq, "hc", S223.HeatingCoil, "heating coil", AIR, S223["Role-Heating"])
                supply.append(eq.part_ports["hc"])
            if "sf" in fans:
                b.part(eq, "sf", S223.Fan, "supply fan", AIR, S223["Role-Supply"])
                supply.append(eq.part_ports["sf"])
            if "ef" in fans:
                b.part(eq, "ef", S223.Fan, "exhaust fan", AIR, S223["Role-Exhaust"])
            if "ra" in eq.ports:
                j = b.concept(b.node(eq.id, "mix"), S223.Junction, f"{label} mixing plenum")
                g.add((j, S223.hasMedium, AIR))
                g.add((n, S223.contains, j))
                j_oa = b.cp(j, "in_oa", "in", AIR, f"{label} mixing plenum outside air inlet")
                j_ra = b.cp(j, "in_ra", "in", AIR, f"{label} mixing plenum return air inlet")
                j_out = b.cp(j, "out", "out", AIR, f"{label} mixed air")
                eq.mixed = j_out
                b.series(oa_branch + [(j_oa, None)], eq.ports["oa"], None, f"{eq.id}.oa", label)
                b.series(ra_branch + [(j_ra, None)], eq.ports["ra"], None, f"{eq.id}.ra", label)
                b.series([(None, j_out)] + supply, None, eq.ports["sa"], f"{eq.id}.sa", label)
            else:
                b.series(oa_branch + supply, eq.ports["oa"], eq.ports["sa"], f"{eq.id}.sa", label)
        elif k in VAV_KINDS or k.startswith("vav"):
            eq.air = True
            b.concept(n, S223.SingleDuctTerminal, label)
            eq.ports["in"] = b.cp(n, "in", "in", AIR, f"{label} air inlet")
            eq.ports["out"] = b.cp(n, "out", "out", AIR, f"{label} discharge air outlet", S223["Role-Supply"])
            b.part(eq, "dmp", S223.Damper, "damper", AIR)  # 223P: a single duct terminal contains a damper
            chain = [eq.part_ports["dmp"]]
            if feats["heat"]:
                b.part(eq, "hc", S223.HeatingCoil, "reheat coil", AIR, S223["Role-Heating"])
                chain.append(eq.part_ports["hc"])
            if "sf" in fans:
                b.part(eq, "sf", S223.Fan, "fan", AIR)
                chain.append(eq.part_ports["sf"])
            b.series(chain, eq.ports["in"], eq.ports["out"], f"{eq.id}.air", label)
        elif k == "fcu":
            eq.air = True
            b.concept(n, S223.FanCoilUnit, label)
            eq.ports["in"] = b.cp(n, "in", "in", AIR, f"{label} air inlet", S223["Role-Return"])
            eq.ports["out"] = b.cp(n, "out", "out", AIR, f"{label} supply air outlet", S223["Role-Supply"])
            chain = []
            if feats["filter"]:
                b.part(eq, "flt", S223.Filter, "filter", AIR)
                chain.append(eq.part_ports["flt"])
            if feats["cool"]:
                b.part(eq, "cc", S223.CoolingCoil, "cooling coil", AIR, S223["Role-Cooling"])
                chain.append(eq.part_ports["cc"])
                g.add((n, S223.hasRole, S223["Role-Cooling"]))
            if feats["heat"]:
                b.part(eq, "hc", S223.HeatingCoil, "heating coil", AIR, S223["Role-Heating"])
                chain.append(eq.part_ports["hc"])
                g.add((n, S223.hasRole, S223["Role-Heating"]))
            if not (feats["cool"] or feats["heat"]):
                # 223P requires a fan coil unit to contain a coil and have a heating or cooling role
                b.part(eq, "coil", S223.Coil, "coil", AIR)
                chain.append(eq.part_ports["coil"])
                g.add((n, S223.hasRole, S223["Role-Heating"]))
                g.add((n, S223.hasRole, S223["Role-Cooling"]))
                st["notes"].append(f"{eq.id}: no heating/cooling points, modelled with a generic coil and both roles")
            b.part(eq, "sf", S223.Fan, "fan", AIR)
            chain.append(eq.part_ports["sf"])
            b.series(chain, eq.ports["in"], eq.ports["out"], f"{eq.id}.air", label)
        elif "fan" in k:
            eq.air = True
            b.concept(n, S223.Fan, label)
            role = S223["Role-Exhaust"] if "exhaust" in k else S223["Role-Return"] if "return" in k else \
                S223["Role-Supply"] if "supply" in k else None
            if role is not None:
                g.add((n, S223.hasRole, role))
            eq.ports["in"] = b.cp(n, "in", "in", AIR, f"{label} air inlet")
            eq.ports["out"] = b.cp(n, "out", "out", AIR, f"{label} air outlet")
        elif k in WATER_KINDS or "pump" in k:
            if "pump" in k:
                cls = S223.Pump
                medium = S223["Water-HotWater"] if (k.startswith("hw") or "hot" in k) else \
                    S223["Water-ChilledWater"] if (k.startswith("chw") or "chilled" in k) else S223["Fluid-Water"]
            else:
                cls = S223.Boiler if k == "boiler" else S223.Chiller
                medium = S223[WATER_KINDS[k]]
            b.concept(n, cls, label)
            eq.ports["in"] = b.cp(n, "in", "in", medium, f"{label} water inlet", S223["Role-Return"])
            eq.ports["out"] = b.cp(n, "out", "out", medium, f"{label} water outlet", S223["Role-Supply"])
            eq.medium["in"] = eq.medium["out"] = medium
            if "pump" not in k and feats["pump"]:
                b.part(eq, "pmp", S223.Pump, "pump", medium)
        else:
            b.concept(n, S223.Equipment, label)
            if kind:
                st["notes"].append(f"{eq.id}: kind '{kind}' has no 223P class here, exported as s223:Equipment")
        for name in ("in", "out", "oa", "ra", "sa"):
            if name in eq.ports and name not in eq.medium:
                eq.medium[name] = AIR
        # parts the points name that are not on the air path
        if hv:
            b.part(eq, "hv", S223.Valve, "heating valve", None, S223["Role-Heating"])
        if cv:
            b.part(eq, "cv", S223.Valve, "cooling valve", None, S223["Role-Cooling"])
        if zone and eq.air:
            ds = b.concept(b.node("zone", eq.id), S223.DomainSpace, f"{label} served space")
            g.add((ds, S223.hasDomain, S223["Domain-HVAC"]))
            g.add((physical_space(), S223.encloses, ds))
            z = b.concept(b.node("hvaczone", eq.id), S223.Zone, f"{label} zone")
            g.add((z, S223.hasDomain, S223["Domain-HVAC"]))
            g.add((z, S223.hasDomainSpace, ds))
            eq.zone = ds
            eq.zone_port = b.cp(ds, "in", "in", AIR, f"{label} served space air inlet")
            st["spaces"] += 1

    # ------------------------------------------------------------ connections (union of connection points)
    parent: dict[URIRef, URIRef] = {}

    def find(x: URIRef) -> URIRef:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return x

    def union(a: URIRef, c: URIRef) -> None:
        parent.setdefault(a, a)
        parent.setdefault(c, c)
        ra, rc = find(a), find(c)
        if ra != rc:
            parent[rc] = ra

    def compatible(m1: URIRef, m2: URIRef) -> bool:
        if m1 == m2:
            return True
        water = S223["Fluid-Water"]
        return (m1 == water and m2 != AIR) or (m2 == water and m1 != AIR)

    for eq in equips.values():
        if eq.zone_port is not None:
            out = eq.ports.get("sa") or eq.ports.get("out")
            if out is not None:
                union(out, eq.zone_port)

    feeds: list[tuple[str, str]] = []
    try:
        ent_equip: dict[str, str] = {}
        ent_kind: dict[str, str] = {}
        for ent in conn.execute("SELECT id, kind, equip_id FROM entities WHERE status='approved'"):
            ent_kind[ent["id"]] = ent["kind"]
            if ent["kind"] == "equip" and ent["equip_id"]:
                ent_equip[ent["id"]] = ent["equip_id"]
        into: dict[str, set] = {}
        out_of: dict[str, set] = {}

        def resolve(x: str) -> str | None:
            if x in ent_equip:
                return ent_equip[x]
            return x if x in equips else None

        for rel in conn.execute("SELECT subject, object FROM relations WHERE status='approved' AND predicate='feeds'"):
            s, o = rel["subject"], rel["object"]
            s_loop, o_loop = ent_kind.get(s) == "loop", ent_kind.get(o) == "loop"
            if o_loop and not s_loop and resolve(s):
                into.setdefault(o, set()).add(resolve(s))
            elif s_loop and not o_loop and resolve(o):
                out_of.setdefault(s, set()).add(resolve(o))
            elif resolve(s) and resolve(o):
                feeds.append((resolve(s), resolve(o)))
            else:
                st["skipped"].append({"relation": f"{s} feeds {o}", "reason": "not between exported equipment"})
        for loop in set(into) & set(out_of):
            feeds += [(a, c) for a in into[loop] for c in out_of[loop]]
    except sqlite3.OperationalError:
        pass

    for s_id, o_id in sorted(set(feeds)):
        a, c = equips[s_id], equips[o_id]
        if s_id == o_id:
            continue
        a_water = a.medium.get("out") if a.medium.get("out", AIR) != AIR else None
        c_water = c.medium.get("in") if c.medium.get("in", AIR) != AIR else None
        if a_water is None and c_water is None:
            out = a.ports.get("sa") or a.ports.get("out")
            inp = c.ports.get("in") or c.ports.get("oa")
            if out is None or inp is None:
                st["skipped"].append({"relation": f"{s_id} feeds {o_id}", "reason": "no air connection points to join"})
                continue
            union(out, inp)
            continue
        medium = a_water or c_water
        if a_water is not None and c_water is not None and not compatible(a_water, c_water):
            st["skipped"].append({"relation": f"{s_id} feeds {o_id}", "reason": "different water media"})
            continue
        out = a.ports["out"] if a_water is not None else b.water_port(a, "out", medium)
        inp = c.ports["in"] if c_water is not None else b.water_port(c, "in", medium)
        union(out, inp)

    groups: dict[URIRef, list[URIRef]] = {}
    for cp in list(parent):
        groups.setdefault(find(cp), []).append(cp)
    for i, cps in enumerate(sorted(groups.values(), key=lambda v: sorted(map(str, v)))):
        cps = sorted(cps, key=str)
        media = [b._cp_medium[x] for x in cps]
        medium = next((m for m in media if m not in (S223["Fluid-Water"],)), media[0])
        owners = sorted({str(b._cp_parent[x]).rsplit("#", 1)[-1].split(".", 1)[-1] for x in cps})
        b.connection(cps, medium, f"{'Pipe' if medium != AIR else 'Duct'} {' - '.join(owners)}", f"{i + 1}")

    # ------------------------------------------------------------ properties
    obs_props: dict[tuple[str, frozenset], URIRef] = {}
    setpoints: list[tuple[str, frozenset, URIRef]] = []

    def ext_ref(p, prop: URIRef, commandable: bool) -> None:
        r = b.concept(b.node("ref", p["object_type"], p["instance"]), S223.BACnetExternalReference,
                      f"BACnet {p['object_type']},{p['instance']}")
        g.add((prop, S223.hasExternalReference, r))
        if b.device_instance is not None:
            g.add((r, BACNET["device-identifier"], Literal(f"device,{b.device_instance}")))
        g.add((r, BACNET["object-identifier"], Literal(f"{p['object_type']},{p['instance']}")))
        g.add((r, BACNET["object-name"], Literal(p["name"])))
        g.add((r, BACNET["property-identifier"], Literal("present-value")))
        if commandable:
            g.add((r, BACNET["priority-for-writing"], Literal(b.write_priority, datatype=XSD.nonNegativeInteger)))
        if p["instance"] == 0:
            st["notes"].append(f"{p['name']}: instance 0 does not match the 223P object-identifier pattern")

    def medium_of(m: set[str]) -> URIRef | None:
        if "air" in m:
            return AIR
        if "water" in m or m & {"hot", "chilled", "condenser"} and not m & {"fan", "damper"}:
            if "chilled" in m:
                return S223["Water-ChilledWater"]
            if "hot" in m:
                return S223["Water-HotWater"]
            return S223["Fluid-Water"]
        return None

    def quantity(m: set[str], units: str) -> tuple[str, str | None]:
        u = UNITS.get(units or "")
        qk = next((q for tag, q in TAG_QK if tag in m), None)
        if qk is None and m & {"valve", "damper", "speed", "position"} and (not u or u[1] in DIMENSIONLESS):
            qk = "DimensionlessRatio"
        if qk is None:
            return (u[1], u[0]) if u else ("Dimensionless", None)
        if u and (u[1] == qk or (u[1] in DIMENSIONLESS and qk in DIMENSIONLESS)):
            unit = u[0]
            if qk == "RelativeHumidity" and unit == "PPM":
                unit = None
            return qk, unit
        if u is None and qk == "DimensionlessRatio":
            return qk, "PERCENT" if units == "percent" else None
        return qk, None

    def location(eq: _Equip, m: set[str], medium: URIRef | None) -> URIRef | None:
        """Connection point (or space) a measured property belongs to, or None for the equipment itself."""
        cand = None
        if "zone" in m and eq.zone is not None:
            return eq.zone
        if "mixed" in m:
            cand = eq.mixed
        elif m & {"discharge", "supply", "leaving"}:
            cand = eq.ports.get("sa") or eq.ports.get("out")
        elif "outside" in m:
            cand = eq.ports.get("oa")
        elif m & {"return", "entering"}:
            cand = eq.ports.get("ra") or eq.ports.get("in")
        if cand is None or medium is None:
            return None
        cm = b._cp_medium.get(cand)
        if cm is None or not (cm == medium or compatible(cm, medium) and cm != AIR and medium != AIR):
            return None
        return cand

    def target_part(eq: _Equip, m: set[str]) -> URIRef:
        """Contained equipment a command/status belongs to (the equipment itself if none fits)."""
        if "valve" in m:
            for key in ("hv", "cv"):
                if key in eq.parts and ((key == "hv") == bool(m & {"hot", "heat", "heating", "reheat"})):
                    return eq.parts[key]
        if "damper" in m:
            for key in (("rad",) if "return" in m else ("oad", "dmp")):
                if key in eq.parts:
                    return eq.parts[key]
        if "fan" in m and eq.node is not None:
            key = "rf" if "return" in m else "ef" if "exhaust" in m else "sf"
            if key in eq.parts:
                return eq.parts[key]
        if "pump" in m and "pmp" in eq.parts:
            return eq.parts["pmp"]
        return eq.node

    for equip_id, pts in sorted(by_equip.items()):
        eq = equips.get(equip_id) if equip_id else None
        for p in pts:
            m = _markers(p["tags"])
            otype = p["object_type"]
            analog = otype.startswith("analog")
            binary = otype.startswith("binary")
            multistate = otype.startswith("multi-state")
            if not (analog or binary or multistate):
                st["skipped"].append({"point": p["name"], "reason": f"object type {otype} not modelled"})
                continue
            writable = otype.endswith("output") or (otype.endswith("value") and (bool(p["commandable"]) or bool(m & {"cmd", "sp"})))
            if "sensor" in m and not otype.endswith("output"):
                writable = False
            prop = b.node("prop", p["name"]) if not g.value(b.node("prop", p["name"]), RDF.type) \
                else b.node("prop", p["name"], p["object_type"], p["instance"])
            label = p["name"]
            medium = medium_of(m)
            if analog:
                cls = S223.QuantifiableActuatableProperty if writable else S223.QuantifiableObservableProperty
                b.concept(prop, cls, label)
                qk, unit = quantity(m, p["units"])
                g.add((prop, QUDT.hasQuantityKind, QK[qk]))
                if unit:
                    g.add((prop, QUDT.hasUnit, UNIT[unit]))
            else:
                cls = S223.EnumeratedActuatableProperty if writable else S223.EnumeratedObservableProperty
                b.concept(prop, cls, label)
                if binary:
                    kind = "OnOff" if writable and m & {"run", "enable"} else "RunStatus" if "run" in m else \
                        "OnOff" if "enable" in m else "Occupancy" if "occupied" in m or "occ" in m else "Binary"
                else:
                    kind = "HVACOperatingMode" if "mode" in m else None
                g.add((prop, S223.hasEnumerationKind, S223[f"EnumerationKind-{kind}"] if kind else S223.EnumerationKind))
            if medium is not None:
                g.add((prop, S223.ofMedium, medium))
            if p["description"]:
                g.add((prop, RDFS.comment, Literal(p["description"])))
            ext_ref(p, prop, bool(p["commandable"]) or otype.endswith("output"))
            st["properties"] += 1

            if eq is None:
                g.add((system, S223.hasProperty, prop))
                st["unassigned_points"] += 1
                continue

            key = (eq.id, frozenset(m & SP_KEY))
            if analog and not writable:
                loc = location(eq, m, medium)
                holder = loc if loc is not None else eq.node
                sensing = otype == "analog-input" or "sensor" in m
                diff = "filter" in m and ("delta" in m or "pressure" in m) and "flt" in eq.parts
                if diff:
                    holder = eq.parts["flt"]
                g.add((holder, S223.hasProperty, prop))
                obs_props.setdefault(key, prop)
                if sensing:
                    qk = str(g.value(prop, QUDT.hasQuantityKind)).rsplit("/", 1)[-1]
                    if diff:
                        scls = S223.DifferentialSensor
                    elif qk == "Temperature":
                        scls = S223.TemperatureSensor
                    elif qk == "RelativeHumidity":
                        scls = S223.HumiditySensor
                    elif "co2" in m:
                        scls = S223.ConcentrationSensor
                    elif qk == "VolumeFlowRate":
                        scls = S223.FlowSensor
                    elif qk == "Pressure":
                        scls = S223.PressureSensor
                    else:
                        scls = S223.Sensor
                    sn = b.concept(b.node("sensor", p["name"]), scls, f"{label} sensor")
                    g.add((sn, S223.observes, prop))
                    g.add((eq.node, S223.contains, sn))
                    if diff:
                        fin, fout = eq.part_ports["flt"]
                        g.add((sn, S223.hasObservationLocationHigh, fin))
                        g.add((sn, S223.hasObservationLocationLow, fout))
                    else:
                        g.add((sn, S223.hasObservationLocation, holder))
                    st["sensors"] += 1
            else:
                holder = target_part(eq, m)
                if analog and "sp" in m:
                    setpoints.append((eq.id, frozenset(m & SP_KEY), prop))
                    holder = eq.zone if ("zone" in m and eq.zone is not None) else eq.node
                elif not writable and medium is not None:
                    # an enumerated status at a port (e.g. flow switch) stays on the equipment
                    pass
                g.add((holder, S223.hasProperty, prop))

    for eq_id, k, sp in setpoints:
        sensed = obs_props.get((eq_id, k))
        if sensed is not None:
            g.add((sensed, S223.hasSetpoint, sp))
            st["setpoint_links"] += 1

    st["skipped_count"] = len(st["skipped"])
    st["device_instance"] = b.device_instance
    if b.device_instance is None:
        st["notes"].append("no device instance known, so bacnet:device-identifier was left out")
    st["triples"] = len(g)
    return g, st


def export(conn: sqlite3.Connection, path: str | Path, **kwargs) -> dict:
    """Build the model and write it as Turtle. kwargs go to build_graph()."""
    g, stats = build_graph(conn, **kwargs)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(path), format="turtle")
    return {**stats, "file": str(path)}


_ONT_CACHE: dict[str, rdflib.Graph] = {}


def _load_ontology(ontology_path: str | Path) -> rdflib.Graph:
    key = str(Path(ontology_path).resolve())
    if key not in _ONT_CACHE:
        ont = rdflib.Graph()
        ont.parse(key, format="turtle")
        _ONT_CACHE[key] = ont
    return _ONT_CACHE[key]


_SKIP_CONTEXT = {RDFS.comment, QUDT.applicableUnit, QUDT.informativeReference, QUDT.exactMatch, RDFS.seeAlso}


def _with_context(data: rdflib.Graph, ont: rdflib.Graph, depth: int = 3) -> rdflib.Graph:
    """The model plus the slice of the ontology it needs: the whole class hierarchy and the
    descriptions of the ontology individuals it uses (media, roles, enumerations, units, quantity
    kinds), followed a few links deep.

    pyshacl's ont_graph mix-in copies only RDFS/OWL class axioms, not 223P's enumeration
    individuals (s223:Fluid-Air a s223:Fluid-Air ...), so sh:class checks on them fail; merging the
    whole 5.6 MB ontology works but makes every ontology node a validation and rule target, which
    takes many minutes. This slice keeps validation to well under a minute.
    """
    out = rdflib.Graph()
    seen: set = set()
    frontier = {o for s_, p, o in data if p != RDF.type and isinstance(o, URIRef) and (o, None, None) in ont}
    for _ in range(depth):
        nxt: set = set()
        for n in frontier:
            if n in seen:
                continue
            seen.add(n)
            for p, o in ont.predicate_objects(n):
                if p in _SKIP_CONTEXT or str(p).startswith(str(SH)):
                    continue
                out.add((n, p, o))
                if isinstance(o, (URIRef, rdflib.BNode)) and p != RDF.type:
                    nxt.add(o)
        frontier = nxt
    for t in data:
        out.add(t)
    # superclass chains of every class in use (the full hierarchy makes class targeting slow)
    classes = set(out.objects(None, RDF.type))
    todo = list(classes)
    while todo:
        c = todo.pop()
        for sup in ont.objects(c, RDFS.subClassOf):
            out.add((c, RDFS.subClassOf, sup))
            if sup not in classes:
                classes.add(sup)
                todo.append(sup)
    return out


def _short(x: Any) -> str:
    s = str(x)
    for sep in ("#", "/"):
        if sep in s:
            s = s.rsplit(sep, 1)[-1]
    return s


def validate(graph_or_path: rdflib.Graph | str | Path, ontology_path: str | Path, inference: str = "none") -> dict:
    """SHACL-validate a 223P model against the 223P ontology (shapes + ontology mixed in).

    'violations' counts sh:Violation results; warnings and infos are counted
    separately and do not affect 'conforms'. SHACL rules in the ontology run
    first (advanced=True), which adds the inverse and inferred relations 223P
    expects.
    """
    import pyshacl

    t0 = time.monotonic()
    if isinstance(graph_or_path, rdflib.Graph):
        data = graph_or_path
    else:
        data = rdflib.Graph()
        data.parse(str(graph_or_path), format="turtle")
    ont = _load_ontology(ontology_path)
    ours = {n for n in data.subjects() if isinstance(n, URIRef)}
    merged = _with_context(data, ont)
    t1 = time.monotonic()
    _conforms, results, _text = pyshacl.validate(
        merged, shacl_graph=ont, advanced=True, inference=inference, inplace=True,
        allow_warnings=True, allow_infos=True, abort_on_first=False,
    )
    t2 = time.monotonic()
    counts = {"Violation": 0, "Warning": 0, "Info": 0}
    other = 0
    messages: list[str] = []
    for res in results.subjects(RDF.type, SH.ValidationResult):
        focus_node = results.value(res, SH.focusNode)
        if focus_node not in ours:
            other += 1  # about the ontology's own nodes, not this model
            continue
        sev = _short(results.value(res, SH.resultSeverity))
        counts[sev] = counts.get(sev, 0) + 1
        if sev == "Violation" and len(messages) < 20:
            focus = _short(focus_node)
            path = results.value(res, SH.resultPath)
            msg = " ".join(str(results.value(res, SH.resultMessage) or "").split())
            messages.append(f"{focus}{' ' + _short(path) if path is not None and not isinstance(path, rdflib.BNode) else ''}: "
                            f"{msg[:200]}")
    return {
        "conforms": counts["Violation"] == 0,
        "violations": counts["Violation"],
        "warnings": counts["Warning"],
        "infos": counts["Info"],
        "messages": messages,
        "ontology_internal_results_ignored": other,
        "seconds": {"load": round(t1 - t0, 1), "validate": round(t2 - t1, 1)},
    }


def fetch_ontology(dest_path: str | Path) -> Path:
    """Download the 223P ontology (BuildingMOTIF develop build, includes the QUDT parts it needs)."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(ONTOLOGY_URL, headers={"User-Agent": "niagara-mcp"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            fh.write(chunk)
    tmp.replace(dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    """Command line: fetch the ontology, export a station, or validate an export.

        niagara-mcp-s223 fetch                    download the 223P ontology to <home>/ontology/223p.ttl
        niagara-mcp-s223 export [--station NAME]  write the model to the station's exports folder
        niagara-mcp-s223 validate FILE            validate a model (fetches the ontology if missing)

    (python -m niagara_mcp.s223 ... does the same.) NIAGARA_MCP_223P_ONTOLOGY names another ontology file.
    """
    import argparse
    import sys

    ap = argparse.ArgumentParser(description="ASHRAE 223P export for niagara-mcp")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch")
    ex = sub.add_parser("export")
    ex.add_argument("--station")
    ex.add_argument("--config")
    va = sub.add_parser("validate")
    va.add_argument("file")
    va.add_argument("--ontology", default=str(paths.ontology_path()))
    args = ap.parse_args(argv)
    if args.cmd == "fetch":
        print(fetch_ontology(paths.ontology_path()))
        return 0
    if args.cmd == "export":
        from contextlib import closing

        from . import db
        from . import model_export
        from .config import load_config

        cfg = load_config(args.config, args.station)
        with closing(db.connect(cfg.db_path)) as conn:
            db.init(conn, cfg)
            result = model_export.export_s223(conn, cfg)
        print(json.dumps(result, indent=2, default=str))
        return 0
    ont = Path(args.ontology)
    if not ont.exists():
        print(f"Downloading the 223P ontology to {ont} ...", file=sys.stderr)
        fetch_ontology(ont)
    print("Validating (this takes a few minutes) ...", file=sys.stderr)
    result = validate(args.file, ont)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("conforms") else 1


if __name__ == "__main__":
    raise SystemExit(main())

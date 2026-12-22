"""Brick classes derived from the Haystack tags.

Haystack is the master record. Each tag set is looked up in a curated table
first. Tag sets the table does not cover go to brickschema's from_haystack
inference, and its answer is used only when it settles on a single class
(for common HVAC tag sets it often offers several, e.g. velocity pressure for
a duct static sensor). Every class name is checked against the Brick ontology
that brickschema ships, so a typo here cannot reach an export.
"""

from __future__ import annotations

import copy
import re
import sqlite3
from typing import Any

from . import db
from .quality import GENERIC_BRICK
from .tagger import EQUIP_DEFS

BRICK_VERSION = "1.5"

# (required markers, Brick class). The entry with the most markers that all
# appear on the point wins. "@vav" style entries apply only on that equip kind.
FALLBACK: list[tuple[set[str], str]] = [
    ({"discharge", "air", "temp", "sensor"}, "Supply_Air_Temperature_Sensor"),
    ({"discharge", "air", "temp", "sp"}, "Supply_Air_Temperature_Setpoint"),
    ({"discharge", "air", "temp", "sensor", "@vav"}, "Discharge_Air_Temperature_Sensor"),
    ({"discharge", "air", "temp", "sp", "@vav"}, "Discharge_Air_Temperature_Setpoint"),
    ({"return", "air", "temp", "sensor"}, "Return_Air_Temperature_Sensor"),
    ({"return", "air", "temp", "sp"}, "Return_Air_Temperature_Setpoint"),
    ({"mixed", "air", "temp", "sensor"}, "Mixed_Air_Temperature_Sensor"),
    ({"mixed", "air", "temp", "sp"}, "Mixed_Air_Temperature_Setpoint"),
    ({"outside", "air", "temp", "sensor"}, "Outside_Air_Temperature_Sensor"),
    ({"exhaust", "air", "temp", "sensor"}, "Exhaust_Air_Temperature_Sensor"),
    ({"zone", "air", "temp", "sensor"}, "Zone_Air_Temperature_Sensor"),
    ({"zone", "air", "temp", "sp"}, "Zone_Air_Temperature_Setpoint"),
    ({"discharge", "air", "pressure", "sensor"}, "Supply_Air_Static_Pressure_Sensor"),
    ({"discharge", "air", "pressure", "sp"}, "Supply_Air_Static_Pressure_Setpoint"),
    ({"air", "pressure", "sensor"}, "Static_Pressure_Sensor"),
    ({"air", "pressure", "sp"}, "Static_Pressure_Setpoint"),
    ({"filter", "air", "pressure", "delta", "sensor"}, "Filter_Differential_Pressure_Sensor"),
    ({"filter", "pressure", "delta", "sensor"}, "Filter_Differential_Pressure_Sensor"),
    ({"discharge", "air", "flow", "sensor"}, "Supply_Air_Flow_Sensor"),
    ({"discharge", "air", "flow", "sp"}, "Supply_Air_Flow_Setpoint"),
    ({"discharge", "air", "flow", "sensor", "@vav"}, "Discharge_Air_Flow_Sensor"),
    ({"discharge", "air", "flow", "sp", "@vav"}, "Discharge_Air_Flow_Setpoint"),
    ({"outside", "air", "flow", "sensor"}, "Outside_Air_Flow_Sensor"),
    ({"return", "air", "flow", "sensor"}, "Return_Air_Flow_Sensor"),
    ({"exhaust", "air", "flow", "sensor"}, "Exhaust_Air_Flow_Sensor"),
    ({"zone", "air", "humidity", "sensor"}, "Zone_Air_Humidity_Sensor"),
    ({"zone", "air", "humidity", "sp"}, "Zone_Air_Humidity_Setpoint"),
    ({"return", "air", "humidity", "sensor"}, "Return_Air_Humidity_Sensor"),
    ({"outside", "air", "humidity", "sensor"}, "Outside_Air_Humidity_Sensor"),
    ({"discharge", "air", "humidity", "sensor"}, "Supply_Air_Humidity_Sensor"),
    ({"humidity", "sensor"}, "Humidity_Sensor"),
    ({"humidity", "sp"}, "Humidity_Setpoint"),
    ({"zone", "air", "co2", "sensor"}, "Zone_CO2_Level_Sensor"),
    ({"return", "air", "co2", "sensor"}, "Return_Air_CO2_Sensor"),
    ({"co2", "sensor"}, "CO2_Sensor"),
    ({"co2", "sp"}, "CO2_Setpoint"),
    ({"hot", "water", "leaving", "temp", "sensor"}, "Leaving_Hot_Water_Temperature_Sensor"),
    ({"hot", "water", "leaving", "temp", "sp"}, "Leaving_Hot_Water_Temperature_Setpoint"),
    ({"hot", "water", "entering", "temp", "sensor"}, "Entering_Hot_Water_Temperature_Sensor"),
    ({"hot", "water", "entering", "temp", "sp"}, "Entering_Hot_Water_Temperature_Setpoint"),
    ({"chilled", "water", "leaving", "temp", "sensor"}, "Leaving_Chilled_Water_Temperature_Sensor"),
    ({"chilled", "water", "leaving", "temp", "sp"}, "Leaving_Chilled_Water_Temperature_Setpoint"),
    ({"chilled", "water", "entering", "temp", "sensor"}, "Entering_Chilled_Water_Temperature_Sensor"),
    ({"condenser", "water", "leaving", "temp", "sensor"}, "Leaving_Condenser_Water_Temperature_Sensor"),
    ({"condenser", "water", "entering", "temp", "sensor"}, "Entering_Condenser_Water_Temperature_Sensor"),
    ({"hot", "water", "pressure", "delta", "sensor"}, "Hot_Water_Differential_Pressure_Sensor"),
    ({"chilled", "water", "pressure", "delta", "sensor"}, "Chilled_Water_Differential_Pressure_Sensor"),
    ({"fan", "speed", "cmd"}, "Fan_Speed_Command"),
    ({"fan", "speed", "sensor"}, "Speed_Sensor"),
    ({"fan", "run", "cmd"}, "Fan_Command"),
    ({"fan", "run", "sensor"}, "Fan_On_Off_Status"),
    ({"fan", "enable", "cmd"}, "Enable_Command"),
    ({"pump", "run", "cmd"}, "Pump_Command"),
    ({"pump", "run", "sensor"}, "Pump_On_Off_Status"),
    ({"pump", "speed", "cmd"}, "Speed_Command"),
    ({"valve", "cmd"}, "Valve_Position_Command"),
    ({"valve", "sensor"}, "Valve_Position_Sensor"),
    ({"damper", "cmd"}, "Damper_Position_Command"),
    ({"damper", "sensor"}, "Damper_Position_Sensor"),
    ({"damper", "sp"}, "Damper_Position_Setpoint"),
    ({"speed", "cmd"}, "Speed_Command"),
    ({"speed", "sensor"}, "Speed_Sensor"),
    ({"speed", "sp"}, "Speed_Setpoint"),
    ({"run", "cmd"}, "Start_Stop_Command"),
    ({"run", "sensor"}, "On_Off_Status"),
    ({"run", "cmd", "@hwPump"}, "Pump_Command"), ({"run", "sensor", "@hwPump"}, "Pump_On_Off_Status"),
    ({"run", "cmd", "@chwPump"}, "Pump_Command"), ({"run", "sensor", "@chwPump"}, "Pump_On_Off_Status"),
    ({"run", "cmd", "@cwPump"}, "Pump_Command"), ({"run", "sensor", "@cwPump"}, "Pump_On_Off_Status"),
    ({"run", "cmd", "@pump"}, "Pump_Command"), ({"run", "sensor", "@pump"}, "Pump_On_Off_Status"),
    ({"run", "cmd", "@exhaustFan"}, "Fan_Command"), ({"run", "sensor", "@exhaustFan"}, "Fan_On_Off_Status"),
    ({"run", "cmd", "@supplyFan"}, "Fan_Command"), ({"run", "sensor", "@supplyFan"}, "Fan_On_Off_Status"),
    ({"run", "cmd", "@returnFan"}, "Fan_Command"), ({"run", "sensor", "@returnFan"}, "Fan_On_Off_Status"),
    ({"enable", "cmd"}, "Enable_Command"),
    ({"enable", "sensor"}, "Enable_Status"),
    ({"enable", "cmd", "@boiler"}, "Boiler_Command"),
    ({"occupied", "sensor"}, "Occupancy_Status"),
    ({"occupied", "cmd"}, "Occupancy_Command"),
    ({"filter", "alarm", "sensor"}, "Change_Filter_Alarm"),
    ({"alarm", "sensor"}, "Failure_Alarm"),
    # electrical metering
    ({"volt", "sensor"}, "Voltage_Sensor"),
    ({"current", "sensor"}, "Current_Sensor"),
    ({"freq", "sensor"}, "Frequency_Sensor"),
    ({"pf", "sensor"}, "Power_Factor_Sensor"),
    ({"power", "sensor"}, "Power_Sensor"),
    ({"elec", "power", "sensor"}, "Electric_Power_Sensor"),
    ({"elec", "power", "active", "sensor"}, "Active_Power_Sensor"),
    ({"elec", "power", "reactive", "sensor"}, "Reactive_Power_Sensor"),
    ({"elec", "power", "apparent", "sensor"}, "Apparent_Power_Sensor"),
    ({"elec", "power", "demand", "sensor"}, "Demand_Sensor"),
    ({"elec", "power", "active", "demand", "sensor"}, "Demand_Sensor"),
    ({"energy", "sensor"}, "Energy_Sensor"),
    ({"elec", "energy", "sensor"}, "Electric_Energy_Sensor"),
    ({"elec", "energy", "active", "sensor"}, "Electric_Energy_Sensor"),
    ({"elec", "energy", "reactive", "sensor"}, "Reactive_Energy_Sensor"),
    ({"elec", "energy", "apparent", "sensor"}, "Apparent_Energy_Sensor"),
]


def ref_id(prefix: str, text: str) -> str:
    """A Haystack-safe id: 'p', 'AHU1 SAT' -> 'p.AHU1_SAT'."""
    return f"{prefix}.{re.sub(r'[^A-Za-z0-9_.~-]', '_', text)}"


def haystack_rows(conn: sqlite3.Connection, cfg, resolved_only: bool = True) -> list[dict]:
    """Site, equips and tagged points as Haystack JSON rows (marker = 'm:', ref = 'r:id')."""

    def encode(tags: dict[str, Any]) -> dict[str, Any]:
        out = {}
        for k, v in tags.items():
            if k.startswith("_"):
                continue
            out[k] = "m:" if v is True else v
        return out

    site = cfg["site"]
    site_ref = ref_id("s", site["id"])
    rows: list[dict] = [{"id": f"r:{site_ref}", "dis": site["name"], "site": "m:", "tz": site["tz"].split("/")[-1]}]
    used: set[str] = set()
    states = ("auto", "approved") if resolved_only else ("auto", "approved", "review")
    points = conn.execute(
        f"SELECT * FROM points WHERE present=1 AND tag_status IN ({','.join('?' * len(states))}) ORDER BY name",
        states,
    ).fetchall()
    for p in points:
        if p["equip_id"]:
            used.add(p["equip_id"])
    for e in conn.execute("SELECT * FROM equips ORDER BY id"):
        if e["id"] not in used:
            continue
        row = {"id": f"r:{ref_id('e', e['id'])}", "dis": e["dis"] or e["id"], "siteRef": f"r:{site_ref}"}
        row.update(encode(db.jl(e["tags"])))
        rows.append(row)
    for p in points:
        tags = db.jl(p["tags"]) if p["tag_status"] != "review" else (db.jl(p["proposed"]).get("tags") or {})
        row = {"id": f"r:{ref_id('p', p['name'])}", "siteRef": f"r:{site_ref}"}
        if p["equip_id"]:
            row["equipRef"] = f"r:{ref_id('e', p['equip_id'])}"
        row.update(encode(tags))
        rows.append(row)
    return rows


def fallback_class(markers: set[str], equip_kind: str | None) -> str | None:
    have = set(markers)
    if equip_kind:
        have.add(f"@{equip_kind}")
    best: tuple[int, str] | None = None
    for required, cls in FALLBACK:
        if required <= have and (best is None or len(required) > best[0]):
            best = (len(required), cls)
    return best[1] if best else None


class Ontology:
    """The Brick ontology via brickschema, loaded once per call that needs it."""

    def __init__(self):
        import brickschema
        import rdflib
        from brickschema.namespaces import BRICK

        self.brickschema = brickschema
        self.rdflib = rdflib
        self.BRICK = BRICK
        self.graph = brickschema.Graph(load_brick=True, brick_version=BRICK_VERSION)
        self._classes = {
            str(s)[len(str(BRICK)):]
            for s in self.graph.subjects(rdflib.RDF.type, rdflib.OWL.Class)
            if str(s).startswith(str(BRICK))
        }

    def exists(self, cls: str | None) -> bool:
        return bool(cls) and cls in self._classes

    def current(self, cls: str | None) -> str | None:
        """Follow brick:isReplacedBy when a class is deprecated, so exports use live classes."""
        seen = set()
        while cls and cls not in seen:
            seen.add(cls)
            node = self.BRICK[cls]
            deprecated = (node, self.rdflib.OWL.deprecated, None) in self.graph
            replacement = self.graph.value(node, self.BRICK.isReplacedBy)
            if not deprecated or replacement is None or not str(replacement).startswith(str(self.BRICK)):
                return cls
            cls = str(replacement)[len(str(self.BRICK)):]
        return cls

    def deprecated(self, cls: str) -> bool:
        return (self.BRICK[cls], self.rdflib.OWL.deprecated, None) in self.graph

    def is_subclass(self, child: str, parent: str) -> bool:
        target = self.BRICK[parent]
        return target in self.graph.transitive_objects(self.BRICK[child], self.rdflib.RDFS.subClassOf)

    def leaves(self, classes: set[str]) -> set[str]:
        """Drop generic classes and any class that is a superclass of another in the set."""
        classes = {c for c in classes if self.exists(c) and c not in GENERIC_BRICK}
        return {c for c in classes if not any(o != c and self.is_subclass(o, c) for o in classes)}

    def from_haystack(self, namespace: str, rows: list[dict]) -> dict[str, set[str]]:
        """Haystack row id (without 'r:') -> the specific Brick classes brickschema inferred."""
        model = {"meta": {"ver": "3.0"}, "cols": [], "rows": copy.deepcopy(rows)}
        g = self.brickschema.Graph(load_brick=True, brick_version=BRICK_VERSION)
        out = g.from_haystack(namespace, model)
        found: dict[str, set[str]] = {}
        for s, o in out.subject_objects(self.rdflib.RDF.type):
            s, o = str(s), str(o)
            if not s.startswith(namespace) or not o.startswith(str(self.BRICK)):
                continue
            local = re.sub(r"^r:", "", s[len(namespace):])
            local = re.sub(r"_(point|equip)$", "", local)
            found.setdefault(local, set()).add(o[len(str(self.BRICK)):])
        return {k: self.leaves(v) for k, v in found.items()}


def derive(conn: sqlite3.Connection, cfg) -> dict:
    """Store a Brick class on every tagged point and equip."""
    summary: dict[str, Any] = {"engine": "table", "points": 0, "from_table": 0, "from_brickschema": 0,
                               "unclassified": 0, "brickschema_agrees": 0, "brickschema_differs": []}
    onto: Ontology | None = None
    inferred: dict[str, set[str]] = {}
    try:
        onto = Ontology()
        inferred = onto.from_haystack(f"urn:niagara-mcp:{cfg['site']['id']}#", haystack_rows(conn, cfg))
        summary["engine"] = f"curated table, then brickschema from_haystack (Brick {BRICK_VERSION})"
    except ImportError:
        summary["note"] = "brickschema is not installed; used the built-in table only"
    except Exception as exc:
        summary["note"] = f"brickschema inference failed ({exc.__class__.__name__}); used the built-in table only"

    kinds = {e["id"]: e["kind"] for e in conn.execute("SELECT id, kind FROM equips")}
    with db.transaction(conn):
        for p in conn.execute(
            "SELECT * FROM points WHERE present=1 AND tag_status IN ('auto','approved')"
        ).fetchall():
            src = db.jl(p["tag_src"])
            if src.get("_brick") == "manual" and p["brick_class"]:
                continue
            markers = {k for k, v in db.jl(p["tags"]).items() if v is True}
            table = fallback_class(markers, kinds.get(p["equip_id"]))
            if table and onto is not None and not onto.exists(table):
                table = None
            bs = inferred.get(ref_id("p", p["name"]), set())
            cls, origin = None, None
            if table:
                cls, origin = table, "table"
                # take brickschema's answer when it is one class that refines the table's
                if len(bs) == 1 and onto is not None:
                    only = next(iter(bs))
                    # "sensor" on an alarm only says it is an input; it is not an alarm about a failed sensor
                    if only not in (table, "Sensor_Failure_Alarm") and onto.is_subclass(only, table):
                        cls, origin = only, "brickschema"
                if bs:
                    if cls in bs or table in bs:
                        summary["brickschema_agrees"] += 1
                    else:
                        if len(summary["brickschema_differs"]) < 25:
                            summary["brickschema_differs"].append(
                                {"point": p["name"], "used": cls, "brickschema": sorted(bs)})
                        summary["brickschema_differs_count"] = summary.get("brickschema_differs_count", 0) + 1
            elif len(bs) == 1:
                cls, origin = next(iter(bs)), "brickschema"
            summary["points"] += 1
            if origin == "table":
                summary["from_table"] += 1
            elif origin == "brickschema":
                summary["from_brickschema"] += 1
            else:
                summary["unclassified"] += 1
            if cls and onto is not None:
                cls = onto.current(cls)
            src["_brick"] = origin
            conn.execute("UPDATE points SET brick_class=?, tag_src=? WHERE id=?", (cls, db.jd(src), p["id"]))
        for e in conn.execute("SELECT * FROM equips").fetchall():
            bs = inferred.get(ref_id("e", e["id"]), set())
            table = EQUIP_DEFS.get(e["kind"] or "", {}).get("brick")
            if table and onto is not None and not onto.exists(table):
                table = None
            cls = table or (next(iter(bs)) if len(bs) == 1 else None) or e["brick_class"]
            if cls and onto is not None:
                cls = onto.current(cls)
            conn.execute("UPDATE equips SET brick_class=?, updated_ts=? WHERE id=?", (cls, db.now(), e["id"]))
    return summary


def validate_table() -> list[str]:
    """Names in FALLBACK / EQUIP_DEFS that the Brick ontology does not define (should be empty)."""
    onto = Ontology()
    names = [cls for _, cls in FALLBACK] + [d["brick"] for d in EQUIP_DEFS.values() if d.get("brick")]
    bad = [cls for cls in names if not onto.exists(cls)]
    # a deprecated class is fine only if Brick names its replacement
    bad += [f"{cls} (deprecated, no replacement)" for cls in names
            if onto.exists(cls) and onto.deprecated(cls) and onto.current(cls) == cls]
    return sorted(set(bad))


if __name__ == "__main__":
    missing = validate_table()
    print("All built-in Brick class names exist in Brick", BRICK_VERSION if not missing else f"- MISSING: {missing}")

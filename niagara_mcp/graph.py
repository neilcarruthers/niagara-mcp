"""Equipment graph built from drawings.

BACnet and Niagara tags say what a point is. Drawings say what it belongs to
and what feeds what. Claude reads the drawings into the JSON described by
EXTRACT_SCHEMA; this module loads that as proposed entities and relations,
each with its sheet reference, for review before anything relies on it.
"""

from __future__ import annotations

import difflib
import re
import sqlite3
from collections import deque
from typing import Any

from . import db
from .tagger import EQUIP_DEFS, norm_key, split_equip, tokenize, unit_symbol

# relations stored in one direction; inverses are flipped on load
PREDICATES = ("feeds", "hasPart", "hasPoint", "hasLocation")
INVERSE = {"isFedBy": "feeds", "isPartOf": "hasPart", "isPointOf": "hasPoint", "isLocationOf": "hasLocation"}
# kept in the graph but not part of the Brick export
EXTRA_PREDICATES = ("hostedBy", "connectsTo")

# Brick 1.4+ takes its location classes from RealEstateCore, hence the rec: prefix.
KIND_BRICK = {
    "site": "rec:Site", "building": "rec:Building", "floor": "rec:Level", "zone": "rec:HVACZone",
    "room": "rec:Room", "controller": "Controller", "loop": None, "network": None, "equip": None,
    "part": None, "point": None,
}
LOCATION_KINDS = ("site", "building", "floor", "zone", "room")
PART_BRICK = {
    "supply_fan": "Supply_Fan", "return_fan": "Return_Fan", "exhaust_fan": "Exhaust_Fan", "fan": "Fan",
    "heating_coil": "Heating_Coil", "cooling_coil": "Cooling_Coil", "hot_water_coil": "Hot_Water_Coil",
    "chilled_water_coil": "Chilled_Water_Coil", "filter": "Filter", "outside_damper": "Outside_Damper",
    "damper": "Damper", "hot_water_valve": "Hot_Water_Valve", "chilled_water_valve": "Chilled_Water_Valve",
    "valve": "Valve", "pump": "Pump", "vfd": "VFD", "humidifier": "Humidifier",
}
LOOP_BRICK = {"hot_water": "Hot_Water_Loop", "chilled_water": "Chilled_Water_Loop",
              "condenser_water": "Condenser_Water_Loop"}

EXTRACT_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Drawing extract for load_drawing_extract",
    "type": "object",
    "required": ["drawing_set", "entities"],
    "properties": {
        "drawing_set": {"type": "string", "description": "Name and revision of the set, e.g. 'Controls IFC rev 2'"},
        "sheets": {
            "type": "array",
            "items": {"type": "object", "required": ["sheet"], "properties": {
                "sheet": {"type": "string"}, "title": {"type": "string"},
                "type": {"enum": ["points_list", "controls_schematic", "network_riser",
                                  "equipment_schedule", "flow_diagram", "floor_plan", "other"]},
            }},
        },
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["kind", "name"],
                "properties": {
                    "kind": {"enum": ["site", "building", "floor", "zone", "room", "equip", "part",
                                      "point", "controller", "loop", "network"]},
                    "name": {"type": "string", "description": "Tag exactly as drawn, e.g. 'AHU-1', 'VAV-2-04', 'AHU1_SAT'"},
                    "type": {"type": "string", "description": "equip: ahu, vav, boiler, pump...; part: supply_fan, heating_coil, "
                                                              "filter, outside_damper, hot_water_valve...; loop: hot_water, chilled_water"},
                    "sheet": {"type": "string"},
                    "of": {"type": "string", "description": "part or point: the equipment it belongs to"},
                    "part": {"type": "string", "description": "point: the part of the equipment it sits on"},
                    "controller": {"type": "string", "description": "point or equip: the controller that hosts it"},
                    "io_type": {"type": "string", "description": "point: AI, AO, BI, BO, AV, BV"},
                    "description": {"type": "string"},
                    "floor": {"type": "string"}, "location": {"type": "string"},
                    "serves": {"description": "equip: zone(s) or area(s) served", "type": ["string", "array"]},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "attrs": {"type": "object", "description": "capacity, address, model, anything else worth keeping"},
                },
            },
        },
        "relations": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["subject", "predicate", "object"],
                "properties": {
                    "subject": {"type": "string"},
                    "predicate": {"enum": list(PREDICATES) + list(INVERSE) + list(EXTRA_PREDICATES)},
                    "object": {"type": "string"},
                    "sheet": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "note": {"type": "string"},
                },
            },
        },
    },
}

EXTRACT_GUIDE = (
    "Read each sheet and report only what is drawn. Use the equipment and point tags exactly as "
    "printed. Give every entity and relation its sheet number. Use 'feeds' for air and water paths "
    "(AHU-1 feeds VAV-2-04; Boiler-1 feeds the hot water loop; the loop feeds the AHU-1 heating coil), "
    "'hasPart' for components of equipment, 'hasPoint' for points, and 'hasLocation' for where "
    "equipment sits. Set confidence below 0.7 for anything hard to read, and leave out what you "
    "cannot read. Load a few sheets at a time."
)


class GraphError(Exception):
    pass


def canonical_equip(name: str) -> tuple[str, str | None]:
    """'Boiler-1', 'BLR 1', 'blr_01' -> ('BLR-1', 'boiler'). Unknown prefixes keep a normalised key."""
    equip, rest = split_equip(tokenize(name))
    if equip and not rest:
        return norm_key(equip["id"]), equip["kind"]
    return norm_key(name), None


def entity_id(kind: str, name: str, parent: str | None = None) -> str:
    if kind == "equip":
        return f"equip:{canonical_equip(name)[0]}"
    if kind == "part":
        return f"part:{canonical_equip(parent or '?')[0]}/{norm_key(name)}"
    if kind == "point":
        return f"point:{norm_key(name)}"
    return f"{kind}:{norm_key(name)}"


def _match_point(conn: sqlite3.Connection, name: str) -> tuple[int | None, list[str]]:
    """Exact (separator-insensitive) match -> point id; otherwise close candidates for review."""
    rows = conn.execute("SELECT id, name FROM points WHERE present=1").fetchall()
    key = norm_key(name)
    exact = [r for r in rows if r["name"].lower() == name.lower()] or [r for r in rows if norm_key(r["name"]) == key]
    if len(exact) == 1:
        return exact[0]["id"], []
    keys = {norm_key(r["name"]): r["name"] for r in rows}
    close = difflib.get_close_matches(key, list(keys), n=3, cutoff=0.72)
    return None, [keys[c] for c in close]


def _upsert_entity(conn, eid, kind, name, brick_class, source, sheet, confidence, attrs,
                   point_id=None, equip_id=None) -> bool:
    row = conn.execute("SELECT status, attrs FROM entities WHERE id=?", (eid,)).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO entities(id, kind, name, brick_class, point_id, equip_id, source, sheet, status, "
            "confidence, attrs, created_ts) VALUES (?,?,?,?,?,?,?,?, 'proposed', ?,?,?)",
            (eid, kind, name, brick_class, point_id, equip_id, source, sheet, confidence, db.jd(attrs), db.now()),
        )
        return True
    merged = db.jl(row["attrs"])
    merged.update(attrs)
    conn.execute(
        "UPDATE entities SET attrs=?, sheet=COALESCE(sheet, ?), brick_class=COALESCE(brick_class, ?), "
        "point_id=COALESCE(point_id, ?), equip_id=COALESCE(equip_id, ?) WHERE id=?",
        (db.jd(merged), sheet, brick_class, point_id, equip_id, eid),
    )
    return False


def _add_relation(conn, subject, predicate, obj, source, sheet, confidence, note=None) -> bool:
    if predicate in INVERSE:
        predicate, subject, obj = INVERSE[predicate], obj, subject
    if predicate not in PREDICATES and predicate not in EXTRA_PREDICATES:
        raise GraphError(f"Unknown predicate {predicate!r}. Use one of: {', '.join(PREDICATES + EXTRA_PREDICATES)}.")
    if subject == obj:
        return False
    cur = conn.execute(
        "INSERT OR IGNORE INTO relations(subject, predicate, object, source, sheet, status, confidence, note, created_ts) "
        "VALUES (?,?,?,?,?, 'proposed', ?,?,?)",
        (subject, predicate, obj, source, sheet, confidence, note, db.now()),
    )
    return cur.rowcount > 0


def load_extract(conn: sqlite3.Connection, cfg, extract: dict) -> dict:
    """Load a drawing extract. Everything arrives as 'proposed' with its sheet reference."""
    if not isinstance(extract, dict) or not isinstance(extract.get("entities"), list):
        raise GraphError("The extract needs an 'entities' list. Call drawing_extract_schema for the format.")
    source = str(extract.get("drawing_set") or "drawings")
    report = {"drawing_set": source, "entities_new": 0, "entities_seen": 0, "relations_new": 0,
              "points_linked": 0, "points_unmatched": [], "equips_matched": [], "equips_not_in_bacnet": [],
              "skipped": []}
    known_equips = {norm_key(r["id"]): r["id"] for r in conn.execute("SELECT id FROM equips")}
    names: dict[str, str] = {}  # normalised drawn name -> entity id, for resolving relations

    def remember(name: str, eid: str) -> None:
        names.setdefault(norm_key(name), eid)
        names.setdefault(eid.split(":", 1)[1], eid)

    def resolve(name: str) -> str | None:
        key = norm_key(name)
        if key in names:
            return names[key]
        ckey = canonical_equip(name)[0]
        if ckey in names:
            return names[ckey]
        row = conn.execute("SELECT id FROM entities WHERE id LIKE ? OR id LIKE ?",
                           (f"%:{key}", f"%:{ckey}")).fetchone()
        return row["id"] if row else None

    with db.transaction(conn):
        pending: list[tuple[str, dict]] = []
        for item in extract["entities"]:
            kind, name = item.get("kind"), str(item.get("name") or "").strip()
            if kind not in KIND_BRICK or not name:
                report["skipped"].append({"item": item, "why": "needs a known kind and a name"})
                continue
            sheet = item.get("sheet")
            conf = float(item.get("confidence", 0.8))
            attrs = dict(item.get("attrs") or {})
            for extra in ("description", "io_type", "type"):
                if item.get(extra):
                    attrs[extra] = item[extra]
            brick_class, point_id, equip_id = KIND_BRICK[kind], None, None
            eid = entity_id(kind, name, item.get("of"))
            if kind == "equip":
                key, ekind = canonical_equip(name)
                ekind = ekind or EQUIP_KIND_ALIASES.get(str(item.get("type") or "").lower())
                brick_class = EQUIP_DEFS.get(ekind or "", {}).get("brick")
                if key in known_equips:
                    equip_id = known_equips[key]
                    report["equips_matched"].append(name)
                else:
                    report["equips_not_in_bacnet"].append(name)
            elif kind == "part":
                brick_class = PART_BRICK.get(str(item.get("type") or "").lower())
            elif kind == "loop":
                brick_class = LOOP_BRICK.get(str(item.get("type") or "").lower())
            elif kind == "point":
                point_id, candidates = _match_point(conn, name)
                if point_id:
                    report["points_linked"] += 1
                else:
                    attrs["candidates"] = candidates
                    report["points_unmatched"].append({"drawing_point": name, "sheet": sheet, "candidates": candidates})
            new = _upsert_entity(conn, eid, kind, name, brick_class, source, sheet, conf, attrs, point_id, equip_id)
            report["entities_new" if new else "entities_seen"] += 1
            remember(name, eid)
            pending.append((eid, item))

        def link(subject: str | None, predicate: str, obj: str | None, sheet, conf, note=None) -> None:
            if subject and obj and _add_relation(conn, subject, predicate, obj, source, sheet, conf, note):
                report["relations_new"] += 1

        for eid, item in pending:
            sheet, conf, kind = item.get("sheet"), float(item.get("confidence", 0.8)), item["kind"]
            if kind == "part" and item.get("of"):
                link(resolve(item["of"]), "hasPart", eid, sheet, conf)
            if kind == "point":
                if item.get("part") and item.get("of"):
                    part = names.get(f"{canonical_equip(item['of'])[0]}/{norm_key(item['part'])}")
                    link(part or resolve(item["of"]), "hasPoint", eid, sheet, conf)
                elif item.get("of"):
                    link(resolve(item["of"]), "hasPoint", eid, sheet, conf)
            if item.get("controller"):
                link(eid, "hostedBy", resolve(item["controller"]), sheet, conf)
            if kind == "room" and item.get("floor"):
                link(resolve(item["floor"]), "hasPart", eid, sheet, conf)
            if kind in ("equip", "zone", "controller") and (item.get("location") or item.get("floor")):
                link(eid, "hasLocation", resolve(item.get("location") or item.get("floor")), sheet, conf)
            serves = item.get("serves")
            for target in ([serves] if isinstance(serves, str) else serves or []):
                tid = resolve(target)
                if tid is None:
                    tid = entity_id("zone", target)
                    _upsert_entity(conn, tid, "zone", target, KIND_BRICK["zone"], source, sheet, conf, {})
                    remember(target, tid)
                    report["entities_new"] += 1
                link(eid, "feeds", tid, sheet, conf, "from the 'serves' column")

        for rel in extract.get("relations") or []:
            s, o = resolve(str(rel.get("subject", ""))), resolve(str(rel.get("object", "")))
            if not s or not o:
                missing = rel.get("subject") if not s else rel.get("object")
                report["skipped"].append({"item": rel, "why": f"{missing!r} is not an entity in this extract or the graph"})
                continue
            try:
                link(s, rel["predicate"], o, rel.get("sheet"), float(rel.get("confidence", 0.8)), rel.get("note"))
            except GraphError as exc:
                report["skipped"].append({"item": rel, "why": str(exc)})
        db.audit(conn, "drawing_extract_loaded", obj=source,
                 detail={k: report[k] for k in ("entities_new", "relations_new", "points_linked")})
    report["next"] = "Everything loaded as proposed. Use review_graph, then approve_graph."
    return report


EQUIP_KIND_ALIASES = {
    "ahu": "ahu", "air handling unit": "ahu", "air handler": "ahu", "rtu": "rtu", "rooftop unit": "rtu",
    "mau": "mau", "vav": "vav", "vav box": "vav", "fcu": "fcu", "fan coil": "fcu", "boiler": "boiler",
    "chiller": "chiller", "cooling tower": "coolingTower", "pump": "pump", "hot water pump": "hwPump",
    "chilled water pump": "chwPump", "exhaust fan": "exhaustFan", "heat exchanger": "heatExchanger",
    "unit heater": "unitHeater", "hrv": "hrv", "erv": "hrv",
}


# ------------------------------------------------------------------ review
def review(conn: sqlite3.Connection, kind: str | None = None, sheet: str | None = None, limit: int = 100) -> dict:
    where, params = ["status='proposed'"], []
    if kind:
        where.append("kind=?")
        params.append(kind)
    if sheet:
        where.append("sheet=?")
        params.append(sheet)
    ents = conn.execute(
        f"SELECT * FROM entities WHERE {' AND '.join(where)} ORDER BY kind, name LIMIT ?", (*params, limit)
    ).fetchall()
    rwhere, rparams = ["status='proposed'"], []
    if sheet:
        rwhere.append("sheet=?")
        rparams.append(sheet)
    rels = conn.execute(
        f"SELECT * FROM relations WHERE {' AND '.join(rwhere)} ORDER BY predicate, subject LIMIT ?", (*rparams, limit)
    ).fetchall()
    unmatched = conn.execute(
        "SELECT * FROM entities WHERE kind='point' AND point_id IS NULL AND status != 'rejected' ORDER BY name LIMIT ?",
        (limit,),
    ).fetchall()
    counts = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) AS n FROM entities GROUP BY status")}
    rcounts = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) AS n FROM relations GROUP BY status")}
    return {
        "counts": {"entities": counts, "relations": rcounts},
        "proposed_entities": [
            {"id": e["id"], "kind": e["kind"], "name": e["name"], "brick_class": e["brick_class"],
             "sheet": e["sheet"], "source": e["source"], "confidence": e["confidence"],
             "linked_bacnet": bool(e["point_id"] or e["equip_id"])}
            for e in ents if not kind or e["kind"] == kind
        ],
        "proposed_relations": [
            {"id": r["id"], "relation": f"{r['subject']} {r['predicate']} {r['object']}",
             "sheet": r["sheet"], "confidence": r["confidence"], "note": r["note"]}
            for r in rels
        ],
        "unmatched_points": [
            {"entity": e["id"], "drawing_point": e["name"], "sheet": e["sheet"],
             "candidates": db.jl(e["attrs"]).get("candidates", [])}
            for e in unmatched
        ],
    }


def approve(conn: sqlite3.Connection, *, approve_all: bool = False, sheet: str | None = None,
            entity_ids: list[str] | None = None, relation_ids: list[int] | None = None,
            reject_entity_ids: list[str] | None = None, reject_relation_ids: list[int] | None = None,
            link_points: list[dict] | None = None) -> dict:
    out = {"entities_approved": 0, "relations_approved": 0, "entities_rejected": 0,
           "relations_rejected": 0, "points_linked": 0, "errors": []}
    with db.transaction(conn):
        for item in link_points or []:
            ent = conn.execute("SELECT id FROM entities WHERE id=? AND kind='point'", (item.get("entity"),)).fetchone()
            try:
                point = db.resolve_point(conn, item.get("point"))
            except db.PointNotFound as exc:
                out["errors"].append(str(exc))
                continue
            if ent is None:
                out["errors"].append(f"No drawing point entity {item.get('entity')!r}.")
                continue
            conn.execute("UPDATE entities SET point_id=?, status='approved' WHERE id=?", (point["id"], ent["id"]))
            out["points_linked"] += 1
        for eid in reject_entity_ids or []:
            out["entities_rejected"] += conn.execute(
                "UPDATE entities SET status='rejected' WHERE id=?", (eid,)).rowcount
            out["relations_rejected"] += conn.execute(
                "UPDATE relations SET status='rejected' WHERE subject=? OR object=?", (eid, eid)).rowcount
        for rid in reject_relation_ids or []:
            out["relations_rejected"] += conn.execute(
                "UPDATE relations SET status='rejected' WHERE id=?", (rid,)).rowcount
        if approve_all:
            cond, params = "status='proposed'", []
            if sheet:
                cond += " AND sheet=?"
                params.append(sheet)
            # unmatched drawing points stay in review until linked or rejected
            out["entities_approved"] += conn.execute(
                f"UPDATE entities SET status='approved' WHERE {cond} AND NOT (kind='point' AND point_id IS NULL)",
                params).rowcount
            out["relations_approved"] += conn.execute(
                f"UPDATE relations SET status='approved' WHERE {cond} "
                "AND subject IN (SELECT id FROM entities WHERE status='approved') "
                "AND object IN (SELECT id FROM entities WHERE status='approved')", params).rowcount
        for eid in entity_ids or []:
            n = conn.execute("UPDATE entities SET status='approved' WHERE id=?", (eid,)).rowcount
            if not n:
                out["errors"].append(f"No entity {eid!r}.")
            out["entities_approved"] += n
        for rid in relation_ids or []:
            row = conn.execute(
                "SELECT r.id, s.status AS ss, o.status AS os FROM relations r "
                "LEFT JOIN entities s ON s.id=r.subject LEFT JOIN entities o ON o.id=r.object WHERE r.id=?", (rid,)
            ).fetchone()
            if row is None:
                out["errors"].append(f"No relation {rid}.")
            elif row["ss"] != "approved" or row["os"] != "approved":
                out["errors"].append(f"Relation {rid}: approve both of its entities first.")
            else:
                conn.execute("UPDATE relations SET status='approved' WHERE id=?", (rid,))
                out["relations_approved"] += 1
        db.audit(conn, "graph_approval", detail=out)
    out["still_proposed"] = {
        "entities": conn.execute("SELECT COUNT(*) AS n FROM entities WHERE status='proposed'").fetchone()["n"],
        "relations": conn.execute("SELECT COUNT(*) AS n FROM relations WHERE status='proposed'").fetchone()["n"],
    }
    return out


# ----------------------------------------------------------------- queries
def find_entity(conn: sqlite3.Connection, ref: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM entities WHERE id=?", (ref,)).fetchone()
    if row:
        return row
    key, ckey = norm_key(ref), canonical_equip(ref)[0]
    rows = conn.execute(
        "SELECT * FROM entities WHERE status != 'rejected' AND (id LIKE ? OR id LIKE ?) "
        "ORDER BY CASE kind WHEN 'equip' THEN 0 WHEN 'zone' THEN 1 ELSE 2 END", (f"%:{key}", f"%:{ckey}")
    ).fetchall()
    if rows:
        return rows[0]
    names = [r["name"] for r in conn.execute("SELECT name FROM entities WHERE status != 'rejected'")]
    close = difflib.get_close_matches(ref, names, n=4, cutoff=0.5)
    hint = f" Did you mean: {', '.join(close)}?" if close else " Load a drawing extract first (load_drawing_extract)."
    raise GraphError(f"Nothing in the graph is called {ref!r}.{hint}")


def _live_points(conn: sqlite3.Connection, where: str, params: tuple, limit: int = 12) -> list[dict]:
    rows = conn.execute(
        "SELECT p.*, c.value, c.value_text, c.ts, c.status_flags FROM points p "
        f"LEFT JOIN current c ON c.point_id = p.id WHERE p.present=1 AND {where} "
        "ORDER BY CASE WHEN p.object_type LIKE '%input' THEN 0 ELSE 1 END, p.name LIMIT ?", (*params, limit)
    ).fetchall()
    out = []
    for r in rows:
        value = r["value_text"] if r["value_text"] else r["value"]
        out.append({"point": r["name"], "value": value, "units": unit_symbol(r["units"]) or None,
                    "brick_class": r["brick_class"], "age_s": None if r["ts"] is None else round(db.now() - r["ts"])})
    return out


def entity_summary(conn: sqlite3.Connection, ent: sqlite3.Row, with_values: bool = True) -> dict:
    out: dict[str, Any] = {"id": ent["id"], "kind": ent["kind"], "name": ent["name"],
                           "brick_class": ent["brick_class"], "status": ent["status"], "sheet": ent["sheet"]}
    if not with_values:
        return out
    if ent["kind"] == "equip" and ent["equip_id"]:
        out["live"] = _live_points(conn, "p.equip_id = ?", (ent["equip_id"],))
    elif ent["kind"] == "point" and ent["point_id"]:
        out["live"] = _live_points(conn, "p.id = ?", (ent["point_id"],), 1)
    elif ent["kind"] in ("zone", "room"):
        feeders = [r["subject"] for r in conn.execute(
            "SELECT subject FROM relations WHERE object=? AND predicate='feeds' AND status='approved'", (ent["id"],))]
        equip_ids = [r["equip_id"] for r in conn.execute(
            f"SELECT equip_id FROM entities WHERE id IN ({','.join('?' * len(feeders))}) AND equip_id IS NOT NULL",
            feeders)] if feeders else []
        if equip_ids:
            out["live"] = _live_points(
                conn, f"p.equip_id IN ({','.join('?' * len(equip_ids))}) AND p.tags LIKE '%\"zone\":true%'",
                tuple(equip_ids))
    return out


def trace(conn: sqlite3.Connection, start: str, direction: str = "downstream", predicate: str = "feeds",
          include_proposed: bool = False, max_depth: int = 12) -> dict:
    """Follow a relation from one entity: downstream = what it feeds, upstream = what feeds it."""
    if direction not in ("downstream", "upstream"):
        raise GraphError("direction must be 'downstream' or 'upstream'.")
    root = find_entity(conn, start)
    statuses = ("approved", "proposed") if include_proposed else ("approved",)
    marks = ",".join("?" * len(statuses))
    col_from, col_to = ("subject", "object") if direction == "downstream" else ("object", "subject")
    seen = {root["id"]: 0}
    order: list[tuple[str, int, str | None]] = []
    queue = deque([root["id"]])
    while queue:
        node = queue.popleft()
        depth = seen[node]
        if depth >= max_depth:
            continue
        for r in conn.execute(
            f"SELECT {col_to} AS nxt, status, sheet FROM relations WHERE {col_from}=? AND predicate=? "
            f"AND status IN ({marks})", (node, predicate, *statuses),
        ):
            if r["nxt"] not in seen:
                seen[r["nxt"]] = depth + 1
                order.append((r["nxt"], depth + 1, node))
                queue.append(r["nxt"])
    nodes = []
    for eid, depth, via in order:
        ent = conn.execute("SELECT * FROM entities WHERE id=?", (eid,)).fetchone()
        if ent is None:
            continue
        item = entity_summary(conn, ent)
        item["depth"] = depth
        item["via"] = via
        nodes.append(item)
    result: dict[str, Any] = {"start": entity_summary(conn, root), "direction": direction,
                              "predicate": predicate, "count": len(nodes), "nodes": nodes}
    if not nodes:
        pending = conn.execute(
            f"SELECT COUNT(*) AS n FROM relations WHERE {col_from}=? AND predicate=? AND status='proposed'",
            (root["id"], predicate)).fetchone()["n"]
        result["note"] = (
            f"{pending} proposed '{predicate}' relation(s) from here are waiting for approve_graph."
            if pending else f"No approved '{predicate}' relations {direction} of {root['name']}.")
    return result


def equip_graph(conn: sqlite3.Connection, equip: str) -> dict:
    """An equip with its parts, points, live values, what feeds it and what it serves."""
    ent = None
    try:
        ent = find_entity(conn, equip)
    except GraphError:
        pass
    key = canonical_equip(equip)[0]
    erow = None
    for r in conn.execute("SELECT * FROM equips"):
        if norm_key(r["id"]) == key or (ent is not None and r["id"] == ent["equip_id"]):
            erow = r
            break
    if ent is None and erow is None:
        raise GraphError(f"No equipment called {equip!r} in the tagged model or the drawing graph.")
    out: dict[str, Any] = {"equip": erow["id"] if erow else ent["name"],
                           "brick_class": (erow["brick_class"] if erow else None) or (ent["brick_class"] if ent else None)}
    if erow:
        out["haystack"] = sorted(k for k, v in db.jl(erow["tags"]).items() if v is True)
        out["points"] = _live_points(conn, "p.equip_id = ?", (erow["id"],), 60)
    if ent is None:
        out["note"] = "Not in the drawing graph yet, so parts and feeds are unknown."
        return out
    out["drawing"] = {"entity": ent["id"], "status": ent["status"], "sheet": ent["sheet"], "attrs": db.jl(ent["attrs"])}

    def rel(col_match: str, col_other: str, predicate: str) -> list[dict]:
        rows = conn.execute(
            f"SELECT r.{col_other} AS other, r.status, r.sheet, e.name, e.kind, e.brick_class FROM relations r "
            f"LEFT JOIN entities e ON e.id = r.{col_other} WHERE r.{col_match}=? AND r.predicate=? "
            "AND r.status != 'rejected' ORDER BY e.name", (ent["id"], predicate)).fetchall()
        return [{"id": r["other"], "name": r["name"], "kind": r["kind"], "brick_class": r["brick_class"],
                 "status": r["status"], "sheet": r["sheet"]} for r in rows]

    out["parts"] = rel("subject", "object", "hasPart")
    for part in out["parts"]:
        pts = conn.execute(
            "SELECT e.name, e.point_id FROM relations r JOIN entities e ON e.id=r.object "
            "WHERE r.subject=? AND r.predicate='hasPoint' AND r.status != 'rejected'", (part["id"],)).fetchall()
        part["points"] = [p["name"] for p in pts]
    out["feeds"] = rel("subject", "object", "feeds")
    out["fed_by"] = rel("object", "subject", "feeds")
    out["location"] = rel("subject", "object", "hasLocation")
    out["drawing_points"] = rel("subject", "object", "hasPoint")
    return out


# ------------------------------------------------------- PDF cross-checking
_TAG_RE = re.compile(r"\b(?:AHU|RTU|MAU|VAV|FCU|EF|SF|RF|BLR|B|CH|CT|HWP|CHWP|CWP|P|HX|UH|HRV|ERV)[-_ ]?\d+(?:[-_.]\d+)*\b")


def crosscheck_pdf(pdf_path: str, extract: dict) -> dict:
    """Compare what Claude read with the PDF's own text layer (vector PDFs only)."""
    try:
        import pdfplumber
    except ImportError:
        return {"error": "pdfplumber is not installed. Run: pip install pdfplumber"}
    try:
        with pdfplumber.open(pdf_path) as pdf:
            pages = [(page.extract_text() or "") for page in pdf.pages]
    except FileNotFoundError:
        return {"error": f"File not found: {pdf_path}"}
    except Exception as exc:
        return {"error": f"Could not read the PDF: {exc.__class__.__name__}: {exc}"}
    total_chars = sum(len(t) for t in pages)
    if total_chars < 40 * max(1, len(pages)):
        return {"pages": len(pages), "text_layer": False,
                "note": "No usable text layer (scanned sheets). Nothing to cross-check; review these by eye."}

    def squash(text: str) -> str:
        return re.sub(r"[^A-Z0-9]", "", text.upper())

    whole = squash(" ".join(pages))
    missing = []
    checked = 0
    for item in extract.get("entities") or []:
        name = str(item.get("name") or "")
        if item.get("kind") not in ("equip", "point", "controller") or len(squash(name)) < 3:
            continue
        checked += 1
        if squash(name) not in whole:
            missing.append({"kind": item.get("kind"), "name": name, "sheet": item.get("sheet")})
    extracted = {squash(str(i.get("name") or "")) for i in extract.get("entities") or []}
    in_text = sorted({m.group(0) for t in pages for m in _TAG_RE.finditer(t)})
    not_extracted = [t for t in in_text if squash(t) not in extracted]
    return {
        "pages": len(pages), "text_layer": True, "names_checked": checked,
        "read_but_not_in_text_layer": missing,
        "in_text_layer_but_not_extracted": not_extracted[:80],
        "note": "Names missing from the text layer may be misreads. Tags found only in the text layer may have been skipped.",
    }

"""Exports of the tagged model: Haystack JSON, Brick Turtle and a CSV tag sheet.

Files go to data/exports/. Until every point is resolved (tagged and passing
every check, or excluded with a reason) file names carry _INCOMPLETE and the
result says what is still open.
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from . import brick
from . import db
from . import quality
from .tagger import unit_symbol

# BACnet units -> QUDT unit local names, for brick:hasUnit
QUDT_UNITS = {
    "degrees-celsius": "DEG_C", "degrees-fahrenheit": "DEG_F", "pascals": "PA", "kilopascals": "KiloPA",
    "percent": "PERCENT", "percent-relative-humidity": "PERCENT_RH", "liters-per-second": "L-PER-SEC",
    "cubic-feet-per-minute": "FT3-PER-MIN", "parts-per-million": "PPM", "kilowatts": "KiloW",
    "kilowatt-hours": "KiloW-HR", "hertz": "HZ", "amperes": "A", "volts": "V",
    "watts": "W", "megawatts": "MegaW", "watt-hours": "W-HR", "megawatt-hours": "MegaW-HR",
    "kilovolt-amperes": "KiloV-A", "kilovolt-amperes-reactive": "KiloV-A_Reactive",
    "kilovolts": "KiloV", "millivolts": "MilliV", "milliamperes": "MilliA",
}


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _path(cfg, stem: str, ext: str, complete: bool) -> Path:
    cfg.exports_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if complete else "_INCOMPLETE"
    return cfg.exports_dir / f"{cfg['site']['id']}_{stem}_{_stamp()}{suffix}.{ext}"


def export_haystack(conn: sqlite3.Connection, cfg, hayson: bool = False) -> dict:
    cov = quality.coverage(conn)
    rows = brick.haystack_rows(conn, cfg)
    cols = sorted({k for r in rows for k in r})
    if hayson:
        def conv(v: Any) -> Any:
            if v == "m:":
                return {"_kind": "marker"}
            if isinstance(v, str) and v.startswith("r:"):
                return {"_kind": "ref", "val": v[2:]}
            return v

        grid: dict[str, Any] = {
            "_kind": "grid",
            "meta": {"ver": "3.0", "complete": cov["complete"]},
            "cols": [{"name": c} for c in cols],
            "rows": [{k: conv(v) for k, v in r.items()} for r in rows],
        }
    else:
        grid = {
            "meta": {"ver": "3.0", "complete": cov["complete"]},
            "cols": [{"name": c} for c in cols],
            "rows": rows,
        }
    path = _path(cfg, "haystack", "json", cov["complete"])
    path.write_text(json.dumps(grid, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"file": str(path), "rows": len(rows), "format": "hayson" if hayson else "haystack-json",
            "complete": cov["complete"]}


def export_csv(conn: sqlite3.Connection, cfg) -> dict:
    cov = quality.coverage(conn)
    path = _path(cfg, "tags", "csv", cov["complete"])
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["point", "bacnet_object", "description", "units", "state", "equip", "haystack_tags",
                    "brick_class", "tag_sources", "confidence", "notes"])
        for p in conn.execute("SELECT * FROM points WHERE present=1 ORDER BY name"):
            state, reasons = quality.classify(conn, p)
            tags = db.jl(p["tags"])
            equip = p["equip_id"]
            if state == "review" and p["proposed"]:
                proposed = db.jl(p["proposed"])
                tags = proposed.get("tags") or {}
                equip = (proposed.get("equip") or {}).get("id")
            src = db.jl(p["tag_src"])
            sources = sorted({v for k, v in src.items() if not k.startswith("_") and isinstance(v, str)})
            w.writerow([
                p["name"], db.short_id(p["object_type"], p["instance"]), p["description"],
                unit_symbol(p["units"]), state, equip or "",
                " ".join(sorted(k for k, v in tags.items() if v is True)),
                p["brick_class"] or "", "+".join(sources),
                "" if p["tag_confidence"] is None else p["tag_confidence"], "; ".join(reasons),
            ])
    return {"file": str(path), "complete": cov["complete"]}


def build_brick_graph(conn: sqlite3.Connection, cfg):
    """Brick model as an rdflib graph: site, equips, points, and approved drawing relations."""
    import rdflib
    from rdflib import RDF, RDFS, Literal, Namespace

    BRICK = Namespace("https://brickschema.org/schema/Brick#")
    UNIT = Namespace("http://qudt.org/vocab/unit/")
    QUDT = Namespace("http://qudt.org/schema/qudt/")
    REC = Namespace("https://w3id.org/rec#")

    def cls_uri(name: str):
        return REC[name[4:]] if name.startswith("rec:") else BRICK[name]
    site = cfg["site"]
    NS = Namespace(f"urn:niagara-mcp:{site['id']}#")
    g = rdflib.Graph()
    g.bind("brick", BRICK)
    g.bind("unit", UNIT)
    g.bind("qudt", QUDT)
    g.bind("rec", REC)
    g.bind("site", NS)

    def node(prefix: str, text: str):
        return NS[re.sub(r"[^A-Za-z0-9_.-]", "_", f"{prefix}.{text}")]

    site_node = node("s", site["id"])
    g.add((site_node, RDF.type, REC.Site))
    g.add((site_node, RDFS.label, Literal(site["name"])))
    equip_nodes: dict[str, Any] = {}
    used = {r["equip_id"] for r in conn.execute(
        "SELECT DISTINCT equip_id FROM points WHERE present=1 AND tag_status IN ('auto','approved') AND equip_id IS NOT NULL")}
    for e in conn.execute("SELECT * FROM equips"):
        if e["id"] not in used or not e["brick_class"]:
            continue
        n = node("e", e["id"])
        equip_nodes[e["id"]] = n
        g.add((n, RDF.type, cls_uri(e["brick_class"])))
        g.add((n, RDFS.label, Literal(e["dis"] or e["id"])))
        g.add((n, BRICK.hasLocation, site_node))
    count = 0
    for p in conn.execute("SELECT * FROM points WHERE present=1 AND tag_status IN ('auto','approved')"):
        if not p["brick_class"]:
            continue
        n = node("p", p["name"])
        g.add((n, RDF.type, BRICK[p["brick_class"]]))
        g.add((n, RDFS.label, Literal(p["name"])))
        if p["description"]:
            g.add((n, RDFS.comment, Literal(p["description"])))
        if p["units"] in QUDT_UNITS:
            unit = UNIT[QUDT_UNITS[p["units"]]]
            g.add((n, BRICK.hasUnit, unit))
            g.add((unit, RDF.type, QUDT.Unit))  # Brick does not bundle QUDT, so say what the node is
        if p["equip_id"] in equip_nodes:
            g.add((equip_nodes[p["equip_id"]], BRICK.hasPoint, n))
        count += 1

    # approved entities and relations from drawings
    ent_nodes: dict[str, Any] = {}
    ent_kind: dict[str, str] = {}
    relations = 0
    try:
        from . import graph as graphmod

        for ent in conn.execute("SELECT * FROM entities WHERE status='approved'"):
            ent_kind[ent["id"]] = ent["kind"]
            if ent["kind"] == "point":
                if ent["point_id"]:
                    prow = conn.execute("SELECT name FROM points WHERE id=?", (ent["point_id"],)).fetchone()
                    if prow:
                        ent_nodes[ent["id"]] = node("p", prow["name"])
                continue
            if ent["kind"] == "equip" and ent["equip_id"] in equip_nodes:
                ent_nodes[ent["id"]] = equip_nodes[ent["equip_id"]]
                continue
            cls = ent["brick_class"] or graphmod.KIND_BRICK.get(ent["kind"])
            if not cls:
                continue
            n = node("g", ent["id"])
            ent_nodes[ent["id"]] = n
            g.add((n, RDF.type, cls_uri(cls)))
            g.add((n, RDFS.label, Literal(ent["name"])))

        # Brick models a loop as a collection: equipment is included in it, and
        # 'feeds' runs between the equipment on either side of the loop.
        into: dict[str, set] = {}
        out_of: dict[str, set] = {}
        for rel in conn.execute("SELECT * FROM relations WHERE status='approved'"):
            s_id, o_id, pred = rel["subject"], rel["object"], rel["predicate"]
            s, o = ent_nodes.get(s_id), ent_nodes.get(o_id)
            if s is None or o is None or pred not in graphmod.PREDICATES:
                continue
            s_loop, o_loop = ent_kind.get(s_id) == "loop", ent_kind.get(o_id) == "loop"
            if pred == "feeds" and (s_loop or o_loop):
                if o_loop and not s_loop:
                    into.setdefault(o_id, set()).add(s_id)
                elif s_loop and not o_loop:
                    out_of.setdefault(s_id, set()).add(o_id)
            elif pred == "hasPart" and ent_kind.get(s_id) in graphmod.LOCATION_KINDS:
                g.add((s, REC.hasPart, o))
            else:
                g.add((s, BRICK[pred], o))
            relations += 1
        for loop in set(into) | set(out_of):
            for member in into.get(loop, set()) | out_of.get(loop, set()):
                g.add((ent_nodes[loop], REC.includes, ent_nodes[member]))
            for a in into.get(loop, set()):
                for b in out_of.get(loop, set()):
                    g.add((ent_nodes[a], BRICK.feeds, ent_nodes[b]))
    except sqlite3.OperationalError:
        pass
    return g, {"points": count, "equips": len(equip_nodes), "drawing_relations": relations}


def export_brick(conn: sqlite3.Connection, cfg, validate: bool = True) -> dict:
    cov = quality.coverage(conn)
    try:
        g, stats = build_brick_graph(conn, cfg)
    except ImportError:
        return {"error": "rdflib/brickschema is not installed. Run: pip install brickschema"}
    path = _path(cfg, "brick", "ttl", cov["complete"])
    g.serialize(destination=str(path), format="turtle")
    result: dict[str, Any] = {"file": str(path), "triples": len(g), **stats, "complete": cov["complete"],
                              "brick_version": brick.BRICK_VERSION}
    if validate:
        result["shacl"] = shacl_validate(path)
    return result


def export_s223(conn: sqlite3.Connection, cfg) -> dict:
    """ASHRAE 223P model as Turtle. Validation is slow (minutes), so it runs from the command line:
    python -m niagara_mcp.s223 validate <file>."""
    from . import s223

    cov = quality.coverage(conn)
    st = conn.execute("SELECT device_instance FROM poller_status WHERE id=1").fetchone()
    inst = (st["device_instance"] if st else None) or cfg["bacnet"].get("jace_device_instance")
    path = _path(cfg, "s223", "ttl", cov["complete"])
    result = s223.export(conn, path, base_uri=f"urn:niagara-mcp:{cfg['site']['id']}#", site_name=cfg["site"]["name"],
                         device_instance=inst, write_priority=cfg.write_priority)
    result["complete"] = cov["complete"]
    result["validate_with"] = f"niagara-mcp-s223 validate \"{path}\"  (downloads the 223P ontology on first use)"
    return result


def shacl_validate(ttl_path: str | Path) -> dict:
    """Validate a Brick .ttl against the Brick ontology's SHACL shapes.

    Only results about this model's own nodes count. Brick 1.5 refers to QUDT
    terms it does not bundle, so validating the ontology together with the model
    always reports a few dozen results about Brick's own nodes; those are
    counted separately and ignored.
    """
    try:
        import brickschema
        import rdflib
    except ImportError:
        return {"valid": None, "note": "brickschema is not installed, so SHACL validation was skipped"}
    try:
        g = brickschema.Graph(load_brick=True, brick_version=brick.BRICK_VERSION)
        g.load_file(str(ttl_path))
        _, results, _ = g.validate()
        SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
        ours, other = [], 0
        for res in results.subjects(rdflib.RDF.type, SH.ValidationResult):
            focus = results.value(res, SH.focusNode)
            if str(focus).startswith("urn:niagara-mcp:"):
                ours.append({
                    "node": str(focus).split("#", 1)[-1],
                    "path": str(results.value(res, SH.resultPath) or "").split("#")[-1] or None,
                    "value": str(results.value(res, SH.value) or "").split("#")[-1] or None,
                    "message": str(results.value(res, SH.resultMessage) or "")[:300],
                })
            else:
                other += 1
        out: dict[str, Any] = {"valid": not ours, "violations_in_model": len(ours)}
        if ours:
            out["violations"] = ours[:40]
        if other:
            out["ontology_internal_results_ignored"] = other
        return out
    except Exception as exc:
        return {"valid": None, "note": f"SHACL validation could not run: {exc.__class__.__name__}: {exc}"}


def vbis_tags(conn: sqlite3.Connection, cfg) -> dict:
    """VBIS asset tags for equipment, through brickschema's Brick/VBIS alignment (best effort)."""
    try:
        from brickschema.inference import VBISTagInferenceSession
        from brickschema.namespaces import BRICK
    except ImportError:
        return {"error": "brickschema is not installed"}
    try:
        session = VBISTagInferenceSession(brick_version="1.3")  # last Brick release that ships the VBIS master list
    except Exception as exc:
        return {"error": f"VBIS alignment could not be loaded: {exc.__class__.__name__}: {exc}"}
    out: dict[str, Any] = {"equips": {}, "unmapped": []}
    for e in conn.execute("SELECT * FROM equips ORDER BY id").fetchall():
        tag = None
        if e["brick_class"]:
            pattern = session._class2pattern.get(BRICK[e["brick_class"]])
            candidates = session._pattern2vbistag.get(pattern, []) if pattern is not None else []
            if len(candidates) == 1:
                tag = candidates[0]
            elif candidates:
                import os

                tag = os.path.commonprefix(candidates).rstrip("-") or None
        if tag:
            out["equips"][e["id"]] = tag
            tags = db.jl(e["tags"])
            tags["vbisTag"] = tag
            conn.execute("UPDATE equips SET tags=? WHERE id=?", (db.jd(tags), e["id"]))
        else:
            out["unmapped"].append(e["id"])
    out["note"] = "VBIS covers equipment only, and the alignment uses the Brick 1.3 VBIS master list."
    return out

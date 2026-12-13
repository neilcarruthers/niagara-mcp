"""Import Haystack tags that already exist in the Niagara station.

Two sources:
  * a CSV exported from Workbench (NEQL/BQL tag query), ideally with a second
    CSV of the BACnet export table so points join on object type + instance
  * nHaystack, read as Haystack JSON over HTTP

Niagara tags win over name-based rules; manual approvals win over both.
Where Niagara and the rules disagree, the point goes to the review queue.

Column names differ between Niagara versions, so the CSV readers go by what a
column looks like and not by a fixed header list.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

from . import db
from . import tagger

_MARKER_TRUE = {"m", "m:", "marker", "true", "x", "yes", "y", "✓", "✔", "1"}
_EMPTY = {"", "-", "false", "null", "none", "n/a", "0"}
_SKIP_TAGS = {"id", "mod", "curval", "curstatus", "curerr", "writeval", "writelevel", "writestatus",
              "hisstatus", "hiserr", "actions", "axtype", "axstatus", "axannotated", "navnameformat"}


def norm_ord(text: str) -> str:
    """'station:|slot:/Drivers/Foo$20Bar/' -> '/drivers/foo bar'."""
    t = (text or "").strip()
    t = re.sub(r"^(local:\|)?(station:\|)?", "", t)
    t = re.sub(r"^slot:", "", t)
    t = re.sub(r"\$([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), t)
    return t.rstrip("/").lower()


def _last_segment(ord_text: str) -> str:
    t = re.sub(r"\$([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), ord_text or "")
    return t.rstrip("/").split("/")[-1]


def _read_csv(text: str) -> list[dict[str, str]]:
    text = text.lstrip("﻿")
    header = text.splitlines()[0] if text.strip() else ""
    delimiter = max(",;\t", key=header.count)  # whichever separates the header row
    rows = []
    for r in csv.DictReader(io.StringIO(text), delimiter=delimiter):
        # None keys hold cells beyond the header row; None values are short rows
        rows.append({k: (v or "") for k, v in r.items() if isinstance(k, str) and k.strip()})
    return rows


def _find_col(headers: list[str], *tests) -> str | None:
    for test in tests:
        for h in headers:
            if test(re.sub(r"[\s_]", "", h.lower())):
                return h
    return None


def _clean_tag(name: str) -> str | None:
    """'hs:discharge' -> 'discharge'; Niagara's own n: tags are dropped."""
    n = name.strip()
    if n.lower().startswith("n:"):
        return None
    n = re.sub(r"^(hs|haystack|h4):", "", n, flags=re.I)
    if not re.match(r"^[A-Za-z][A-Za-z0-9_]*$", n) or n.lower() in _SKIP_TAGS:
        return None
    return n


def _tag_value(cell: Any) -> Any:
    if cell is True:
        return True
    text = str(cell).strip()
    if text.lower() in _MARKER_TRUE:
        return True
    if text.lower() in _EMPTY:
        return None
    if text.startswith("r:") or text.startswith("@"):
        body = text[2:] if text.startswith("r:") else text[1:]
        parts = body.split(" ", 1)
        return parts[1].strip() if len(parts) > 1 else _last_segment(parts[0].replace(".", "/"))
    if text.startswith("s:"):
        return text[2:]
    if text.startswith("n:"):
        return None
    return text


def _keep(tags: dict[str, Any]) -> dict[str, Any]:
    """Markers and equipRef are what carry meaning; other value tags are rebuilt locally."""
    return {k: v for k, v in tags.items() if v is True or (k == "equipRef" and isinstance(v, str) and v)}


def parse_tags_csv(text: str) -> list[dict]:
    """Rows of a Workbench tag export -> [{'ord', 'name', 'object', 'tags'}]."""
    rows = _read_csv(text)
    if not rows:
        return []
    headers = list(rows[0].keys())
    ord_col = _find_col(headers, lambda h: h in ("ord", "slotpath", "navord", "path", "axslotpath"),
                        lambda h: "slotpath" in h or h.endswith("ord"))
    name_col = _find_col(headers, lambda h: h in ("name", "n:name", "displayname", "navname", "dis"))
    obj_col = _find_col(headers, lambda h: h in ("objectid", "bacnetobject", "bacnetcur", "bacnetobjectid"))
    tags_col = _find_col(headers, lambda h: h in ("tags", "taglist", "haystacktags"))
    used = {c for c in (ord_col, name_col, obj_col, tags_col) if c}
    out = []
    for row in rows:
        tags: dict[str, Any] = {}
        if tags_col and row.get(tags_col):
            for piece in re.split(r"[;,\s]+", row[tags_col]):
                if not piece:
                    continue
                key, _, val = piece.partition("=")
                clean = _clean_tag(key)
                if clean:
                    tags[clean] = _tag_value(val) if val else True
        for h in headers:
            if h in used:
                continue
            clean = _clean_tag(h)
            if not clean:
                continue
            value = _tag_value(row.get(h) or "")
            if value is not None:
                tags[clean] = value
        tags = _keep(tags)
        out.append({
            "ord": row.get(ord_col, "") if ord_col else "",
            "name": (row.get(name_col) or "").strip() if name_col else "",
            "object": (row.get(obj_col) or "").strip() if obj_col else "",
            "tags": tags,
        })
    return out


def parse_export_table_csv(text: str) -> dict[str, tuple[str, int]]:
    """BACnet export table CSV -> {normalised point ord: (object type, instance)}."""
    rows = _read_csv(text)
    if not rows:
        return {}
    headers = list(rows[0].keys())
    obj_col = _find_col(headers, lambda h: h in ("objectid", "bacnetobjectid", "object"), lambda h: "objectid" in h)
    type_col = _find_col(headers, lambda h: h in ("objecttype", "type"))
    inst_col = _find_col(headers, lambda h: h in ("instance", "instancenumber", "objectinstance"))
    ord_col = _find_col(headers, lambda h: h in ("exportord", "pointord", "targetord", "sourceord", "ord", "target"),
                        lambda h: h.endswith("ord"))
    mapping: dict[str, tuple[str, int]] = {}
    for row in rows:
        parsed = None
        if obj_col and row.get(obj_col):
            parsed = db.parse_object_ref(row[obj_col])
        if parsed is None and type_col and inst_col and row.get(inst_col, "").strip().isdigit():
            parsed = db.parse_object_ref(f"{row[type_col]}:{row[inst_col]}")
        if parsed and ord_col and row.get(ord_col):
            mapping[norm_ord(row[ord_col])] = parsed
    return mapping


def parse_nhaystack(payload: str | dict) -> list[dict]:
    """A Haystack JSON grid from nHaystack -> the same records parse_tags_csv returns."""
    grid = json.loads(payload) if isinstance(payload, str) else payload
    out = []
    for row in grid.get("rows") or []:
        tags: dict[str, Any] = {}
        for key, raw in row.items():
            clean = _clean_tag(key)
            if not clean or clean in ("axSlotPath",):
                continue
            if isinstance(raw, dict):  # Hayson
                kind = raw.get("_kind")
                value: Any = True if kind == "marker" else raw.get("dis") or raw.get("val") if kind == "ref" else None
            else:
                value = _tag_value(raw)
            if value is not None:
                tags[clean] = value
        slot = row.get("axSlotPath") or ""
        slot = slot.get("val", "") if isinstance(slot, dict) else str(slot)
        name = row.get("navName") or row.get("dis") or ""
        name = name.get("val", "") if isinstance(name, dict) else str(name)
        out.append({"ord": re.sub(r"^s:", "", slot), "name": re.sub(r"^s:", "", name), "object": "", "tags": _keep(tags)})
    return out


def apply_records(conn: sqlite3.Connection, cfg, records: list[dict],
                  export_map: dict[str, tuple[str, int]] | None, source: str) -> dict:
    """Match tag records to BACnet points, store them, and re-run the tagger on those points."""
    export_map = export_map or {}
    points = conn.execute("SELECT id, object_type, instance, name FROM points WHERE present=1").fetchall()
    by_obj = {(p["object_type"], p["instance"]): p for p in points}
    by_name: dict[str, list] = {}
    for p in points:
        by_name.setdefault(p["name"].lower(), []).append(p)
    report: dict[str, Any] = {"source": source, "records": len(records), "matched": 0,
                              "matched_by_export_table": 0, "matched_by_name": 0,
                              "unmatched": [], "no_haystack_tags": 0, "conflicts": []}
    matched_ids: list[int] = []
    with db.transaction(conn):
        for rec in records:
            markers = {k for k, v in rec["tags"].items() if v is True}
            if "point" not in markers and not (markers & set(tagger.FUNCTIONS)):
                report["no_haystack_tags"] += 1
                continue
            point, how = None, None
            if rec.get("object"):
                parsed = db.parse_object_ref(rec["object"])
                if parsed and parsed in by_obj:
                    point, how = by_obj[parsed], "export_table"
            if point is None and rec.get("ord") and norm_ord(rec["ord"]) in export_map:
                point, how = by_obj.get(export_map[norm_ord(rec["ord"])]), "export_table"
            if point is None:
                for candidate in (rec.get("name"), _last_segment(rec.get("ord") or "")):
                    hits = by_name.get((candidate or "").lower(), [])
                    if len(hits) == 1:
                        point, how = hits[0], "name"
                        break
            if point is None:
                report["unmatched"].append(rec.get("ord") or rec.get("name") or "(no ord or name)")
                continue
            conn.execute(
                "INSERT INTO niagara_tags(point_id, ord, tags, match, imported_ts) VALUES (?,?,?,?,?) "
                "ON CONFLICT(point_id) DO UPDATE SET ord=excluded.ord, tags=excluded.tags, "
                "match=excluded.match, imported_ts=excluded.imported_ts",
                (point["id"], rec.get("ord"), db.jd(rec["tags"]), how, db.now()),
            )
            matched_ids.append(point["id"])
            report["matched"] += 1
            report["matched_by_export_table" if how == "export_table" else "matched_by_name"] += 1
        db.audit(conn, "niagara_tags_imported", obj=source,
                 detail={k: report[k] for k in ("records", "matched", "matched_by_name")})
    if matched_ids:
        report["tagger"] = tagger.run(conn, cfg, point_ids=matched_ids, force=True)
        marks = ",".join("?" * len(matched_ids))
        for row in conn.execute(
            f"SELECT name, review_reason FROM points WHERE id IN ({marks}) AND tag_status='review' "
            "AND review_reason LIKE '%Niagara says%'", matched_ids):
            report["conflicts"].append({"point": row["name"], "why": row["review_reason"]})
    tagged = {r["point_id"] for r in conn.execute("SELECT point_id FROM niagara_tags")}
    report["bacnet_points_without_niagara_tags"] = sum(1 for p in points if p["id"] not in tagged)
    report["unmatched"] = report["unmatched"][:50]
    if report["matched_by_name"]:
        report["note"] = ("Some points were matched by name only. Export the BACnet export table as well "
                          "and pass it as export_table_file for an exact join on object type and instance.")
    return report


def import_from_file(conn: sqlite3.Connection, cfg, path: str, export_table_path: str | None = None) -> dict:
    p = Path(path)
    if not p.exists():
        return {"error": f"File not found: {path}"}
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    records = parse_nhaystack(text) if text.lstrip().startswith("{") else parse_tags_csv(text)
    export_map = None
    if export_table_path:
        ep = Path(export_table_path)
        if not ep.exists():
            return {"error": f"File not found: {export_table_path}"}
        export_map = parse_export_table_csv(ep.read_text(encoding="utf-8-sig", errors="replace"))
        if not export_map:
            return {"error": "Could not find an object id column and an ord column in the export table CSV."}
    if not records:
        return {"error": "No rows found in the tag file."}
    return apply_records(conn, cfg, records, export_map, source=p.name)


def import_from_url(cfg, conn: sqlite3.Connection | None = None, url: str | None = None) -> dict:
    """Read tags from nHaystack. The password comes from the env var named in config.yaml."""
    nh = cfg["nhaystack"]
    url = url or nh.get("url")
    if not url:
        return {"error": "No URL given and nhaystack.url is not set in config.yaml."}
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    user = nh.get("user")
    password = os.environ.get(nh.get("password_env") or "", "")
    if user:
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        req.add_header("Authorization", f"Basic {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return {"error": f"Could not read {url}: {exc.__class__.__name__}: {exc}"}
    try:
        records = parse_nhaystack(payload)
    except (ValueError, AttributeError):
        return {"error": "The URL did not return a Haystack JSON grid. Check that nHaystack is installed "
                         "and that the URL ends in something like /haystack/read?filter=point"}
    own = conn is None
    conn = conn or db.connect(cfg.db_path)
    try:
        return apply_records(conn, cfg, records, None, source=url)
    finally:
        if own:
            conn.close()

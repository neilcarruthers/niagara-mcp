"""Checks for the ASHRAE 223P export (s223.py). No network.

    python tests/test_s223.py

SHACL validation runs when the 223P ontology is found (env NIAGARA_MCP_223P_ONTOLOGY,
then ontology/223p.ttl in the repo (python -m niagara_mcp.s223 fetch downloads it)); it takes a few minutes.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["NIAGARA_MCP_HOME"] = str(ROOT)  # data/, logs/ and config.yaml live in the repo folder for tests
os.chdir(ROOT)

from rdflib import RDF, RDFS, Literal  # noqa: E402

from niagara_mcp import db  # noqa: E402
from niagara_mcp import s223  # noqa: E402
from niagara_mcp.s223 import BACNET, QK, QUDT, S223, UNIT  # noqa: E402

FAILS: list[str] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def ontology_path() -> Path | None:
    for cand in (os.environ.get("NIAGARA_MCP_223P_ONTOLOGY"), str(ROOT / "ontology" / "223p.ttl")):
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


def tags(*markers: str) -> str:
    return json.dumps({m: True for m in markers})


tmp = Path(tempfile.mkdtemp(prefix="niagara_s223_"))
conn = db.connect(tmp / "t.db")
db.init(conn, None)
for eid, kind in (("AHU-1", "ahu"), ("VAV-1", "vav"), ("BLR-1", "boiler"), ("HWP-1", "hwPump")):
    conn.execute("INSERT INTO equips(id, kind, dis, tags) VALUES (?,?,?,?)", (eid, kind, eid, tags("equip", kind)))
PTS = [
    ("analog-input", 1, "AHU1_SAT", "degrees-celsius", 0, "AHU-1", ("air", "discharge", "temp", "sensor")),
    ("analog-value", 2, "AHU1_SAT_SP", "degrees-celsius", 1, "AHU-1", ("air", "discharge", "temp", "sp")),
    ("binary-output", 3, "AHU1_SF_SS", "", 1, "AHU-1", ("cmd", "discharge", "fan", "run")),
    ("binary-input", 4, "AHU1_SF_S", "", 0, "AHU-1", ("discharge", "fan", "run", "sensor")),
    ("analog-output", 5, "AHU1_HTG_VLV", "percent", 1, "AHU-1", ("cmd", "hot", "water", "valve")),
    ("analog-output", 6, "AHU1_CLG_VLV", "percent", 1, "AHU-1", ("cmd", "chilled", "water", "valve")),
    ("analog-input", 7, "VAV1_ZNT", "degrees-celsius", 0, "VAV-1", ("air", "zone", "temp", "sensor")),
    ("analog-output", 8, "VAV1_DMPR", "percent", 1, "VAV-1", ("cmd", "damper")),
    ("analog-input", 9, "VAV1_FLOW", "liters-per-second", 0, "VAV-1", ("air", "discharge", "flow", "sensor")),
    ("analog-input", 10, "BLR1_HWST", "degrees-celsius", 0, "BLR-1", ("hot", "water", "leaving", "temp", "sensor")),
    ("binary-output", 11, "BLR1_EN", "", 1, "BLR-1", ("cmd", "enable")),
    ("binary-output", 12, "HWP1_SS", "", 1, "HWP-1", ("cmd", "hot", "water", "pump", "run")),
    ("analog-value", 13, "SPARE_AV", "no-units", 0, None, ()),
    ("analog-value", 14, "SYS_CPU", "percent", 0, None, ()),
]
for ot, inst, name, units, cmd, eq, mk in PTS:
    conn.execute("INSERT INTO points(object_type, instance, name, units, commandable, equip_id, tags, tag_status) "
                 "VALUES (?,?,?,?,?,?,?,?)", (ot, inst, name, units, cmd, eq, tags(*mk), "auto"))
conn.execute("UPDATE points SET tag_status='excluded' WHERE name='SYS_CPU'")
for ent in ("AHU-1", "VAV-1", "BLR-1", "HWP-1"):
    conn.execute("INSERT INTO entities(id, kind, name, equip_id, status) VALUES (?,?,?,?,?)", (f"e:{ent}", "equip", ent, ent, "approved"))
conn.execute("INSERT INTO relations(subject, predicate, object, status) VALUES ('e:AHU-1','feeds','e:VAV-1','approved')")
conn.execute("INSERT INTO relations(subject, predicate, object, status) VALUES ('e:HWP-1','feeds','e:BLR-1','approved')")

print("Build and export")
out = tmp / "model.ttl"
stats = s223.export(conn, out, base_uri="urn:niagara-mcp:test", site_name="Test site", device_instance=1234)
g, _ = s223.build_graph(conn, base_uri="urn:niagara-mcp:test#", site_name="Test site", device_instance=1234)
NS = "urn:niagara-mcp:test#"
check(out.is_file() and out.stat().st_size > 0, "turtle file written")
check(stats["equipment"] == 4, "four equipment", str(stats["equipment"]))
check(stats["properties"] == 13, "13 properties (excluded point skipped)", str(stats["properties"]))
check(any(s["reason"] == "excluded" for s in stats["skipped"]), "excluded point reported as skipped")
check(stats["unassigned_points"] == 1, "point with no equip goes to the system", str(stats["unassigned_points"]))
check(stats["connections"] >= 2, "feeds relations become connections", str(stats["connections"]))


def node(local: str):
    from rdflib import URIRef
    return URIRef(NS + local)


def typed(local: str, cls) -> bool:
    return (node(local), RDF.type, cls) in g


check(typed("equip.AHU-1", S223.AirHandlingUnit), "AHU -> AirHandlingUnit")
check(typed("equip.VAV-1", S223.SingleDuctTerminal), "VAV -> SingleDuctTerminal")
check(typed("equip.BLR-1", S223.Boiler) and typed("equip.HWP-1", S223.Pump), "boiler and pump classes")
check((node("equip.VAV-1"), S223.contains, node("VAV-1.dmp")) in g and typed("VAV-1.dmp", S223.Damper), "VAV contains a damper")
check(typed("AHU-1.sf", S223.Fan) and typed("AHU-1.hc", S223.HeatingCoil) and typed("AHU-1.cc", S223.CoolingCoil),
      "AHU contains fan and coils")
check(typed("sensor.AHU1_SAT", S223.TemperatureSensor), "SAT sensor is a TemperatureSensor")
check((node("sensor.AHU1_SAT"), S223.hasObservationLocation, node("equip.AHU-1.sa")) in g, "SAT observed at the supply outlet")
check(typed("sensor.VAV1_FLOW", S223.FlowSensor), "airflow sensor is a FlowSensor")
check(typed("sensor.VAV1_ZNT", S223.TemperatureSensor)
      and g.value(node("sensor.VAV1_ZNT"), S223.hasObservationLocation) == node("zone.VAV-1")
      and typed("zone.VAV-1", S223.DomainSpace), "zone temp observed in a DomainSpace")
sat = node("prop.AHU1_SAT")
check(typed("prop.AHU1_SAT", S223.QuantifiableObservableProperty), "SAT is a QuantifiableObservableProperty")
check(g.value(sat, QUDT.hasQuantityKind) == QK.Temperature and g.value(sat, QUDT.hasUnit) == UNIT.DEG_C, "SAT temperature / DEG_C")
check((sat, S223.hasSetpoint, node("prop.AHU1_SAT_SP")) in g
      and typed("prop.AHU1_SAT_SP", S223.QuantifiableActuatableProperty), "SAT setpoint linked with hasSetpoint")
flow = node("prop.VAV1_FLOW")
check(g.value(flow, QUDT.hasQuantityKind) == QK.VolumeFlowRate and g.value(flow, QUDT.hasUnit) == UNIT["L-PER-SEC"], "airflow L/s")
vlv = node("prop.AHU1_HTG_VLV")
check(g.value(vlv, QUDT.hasQuantityKind) == QK.DimensionlessRatio and g.value(vlv, QUDT.hasUnit) == UNIT.PERCENT, "valve percent")
check((node("AHU-1.hv"), S223.hasProperty, vlv) in g, "heating valve command on the heating valve")
check(typed("prop.AHU1_SF_SS", S223.EnumeratedActuatableProperty)
      and g.value(node("prop.AHU1_SF_SS"), S223.hasEnumerationKind) == S223["EnumerationKind-OnOff"], "fan command OnOff")
check(typed("prop.AHU1_SF_S", S223.EnumeratedObservableProperty)
      and g.value(node("prop.AHU1_SF_S"), S223.hasEnumerationKind) == S223["EnumerationKind-RunStatus"], "fan status RunStatus")
ref = g.value(sat, S223.hasExternalReference)
check(ref is not None and (ref, RDF.type, S223.BACnetExternalReference) in g, "BACnet external reference")
check(ref is not None and g.value(ref, BACNET["device-identifier"]) == Literal("device,1234")
      and g.value(ref, BACNET["object-identifier"]) == Literal("analog-input,1")
      and g.value(ref, BACNET["property-identifier"]) == Literal("present-value"), "reference identifiers")
cref = g.value(vlv, S223.hasExternalReference)
check(cref is not None and int(g.value(cref, BACNET["priority-for-writing"])) == 8, "write priority on commandable points")
check(g.value(ref, BACNET["priority-for-writing"]) is None, "no write priority on read-only points")
unlabelled = [s for s in set(g.subjects(RDF.type, None)) if g.value(s, RDFS.label) is None]
check(not unlabelled, "every node has rdfs:label", str(unlabelled[:3]))

print("SHACL validation against 223P")
ont = ontology_path()
if ont is None:
    print("  SKIP  223P ontology not found (set NIAGARA_MCP_223P_ONTOLOGY or put it at ontology/223p.ttl)")
else:
    v = s223.validate(out, ont)
    print(f"  ... {v['violations']} violations, {v['warnings']} warnings, {v['infos']} infos in {v['seconds']}")
    check(v["conforms"] and v["violations"] == 0, "model conforms to 223P", "; ".join(v["messages"][:5]))

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("ALL PASSED")

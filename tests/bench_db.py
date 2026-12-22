"""Run the virtual JACE's building straight into a database: no BACnet, no poller. For offline tests."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from niagara_mcp import db, tagger  # noqa: E402
from niagara_mcp.config import load_config  # noqa: E402
from niagara_mcp.vjace.bacnet import WIRE  # noqa: E402
from niagara_mcp.vjace.plant import Plant  # noqa: E402
from niagara_mcp.vjace.station import Station  # noqa: E402

TZ = ZoneInfo("America/Winnipeg")
END = 1_797_962_400.0        # Tuesday 2026-12-22 13:00 in Winnipeg
UNITS = {"degreesCelsius": "degrees-celsius", "percent": "percent", "pascals": "pascals", "kilopascals": "kilopascals",
         "litersPerSecond": "liters-per-second", "kilowatts": "kilowatts", "amperes": "amperes", "volts": "volts",
         "cubicMeters": "cubic-meters", "noUnits": "no-units", None: ""}


def build(faults=(), offset: float = 0.0, days: float = 2.0, lost=(), end: float = END):
    """(conn, cfg, station). lost: controllers whose points are all in fault at the end."""
    cfg = load_config(ROOT / "niagara_mcp" / "configs" / "config.vjace.yaml")
    home = Path(tempfile.mkdtemp(prefix="niagara_bench_"))
    cfg.data["paths"].update(db=str(home / "t.db"), reports=str(home / "reports"), audit_log=str(home / "audit.log"),
                             logs=str(home / "logs"), exports=str(home / "exports"))
    conn = db.connect(cfg.db_path)
    db.init(conn, cfg)
    st = Station(Plant(TZ, offset), name="Bench", tz_name="America/Winnipeg")
    st.plant.faults |= set(faults)
    st.backfill(end, days)
    st.health()
    for _ in range(3):
        st.alarms(10)
    counters: dict[str, int] = {}
    with db.transaction(conn):
        for pid, (name, p) in enumerate(st.points.items(), 1):
            counters[p.kind] = inst = counters.get(p.kind, 0) + 1
            fault = p.fault or (name in st.proxies and st.proxies[name].c.name in lost)
            conn.execute("INSERT INTO points(id, object_type, instance, name, description, units, commandable, extra, present) "
                         "VALUES (?,?,?,?,?,?,?,?,1)", (pid, WIRE[p.kind], inst, name, p.desc, UNITS[p.units], int(p.commandable),
                                                        db.jd({"state_text": p.states} if p.states else {})))
            flags = ",".join(k for k, on in (("in-alarm", p.alarm or fault), ("fault", fault)) if on)
            conn.execute("INSERT INTO current(point_id, value, status_flags, ts) VALUES (?,?,?,?)", (pid, p.value, flags, end))
            for kind in filter(None, flags.split(",")):
                state = "fault" if fault else ("low-limit" if p.kind[0] == "A" and p.limits and p.limits[0] is not None
                                               and p.value < p.limits[0] + 1 else "high-limit" if p.kind[0] == "A" else "offnormal")
                conn.execute("INSERT INTO alarms(point_id, kind, start_ts, start_value, event_state) VALUES (?,?,?,?,?)",
                             (pid, kind, end - 60, p.value, state))
            if name in st.records:
                conn.execute("INSERT INTO trendlogs(id, instance, name, point_id, present, enabled, log_interval_s, last_sync_ts, "
                             "sync_state) VALUES (?,?,?,?,1,1,?,?,'ok')", (pid, pid, f"/Bench/{name}", pid, p.his, end))
                conn.executemany("INSERT OR IGNORE INTO station_history(log_id, ts, value) VALUES (?,?,?)",
                                 [(pid, t, None if k == "null" else v) for t, k, v in st.records[name]])
    tagger.run(conn, cfg)
    return conn, cfg, st

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read-only acceptance checks for the D14 autonomous cold fixture."""
import argparse
import json
from pathlib import Path
import sqlite3
from contextlib import closing

NAME = "Monitor104Cold.gcode"
PHONE = "Monitor104Phone.gcode"


def inspect(db, name=NAME, after=0):
    runs = db.execute("SELECT run_id,state,raw_status FROM runs WHERE filename=? AND run_id>?",
                      (name, after)).fetchall()
    if len(runs) != 1:
        return {"runs": len(runs), "pass": False}
    run, state, history = runs[0]
    finals = db.execute("SELECT state FROM events WHERE run_id=? AND kind='final'", (run,)).fetchall()
    rows = db.execute("SELECT boot,mono,state,nozzle_target,bed_target,used,file_position "
                      "FROM samples WHERE run_id=? ORDER BY id", (run,)).fetchall()
    active = [r for r in rows if r[2] == "printing"]
    if len(active) < 2:
        return {"run":run, "state":state, "active":len(active), "pass":False}
    start, end = active[0][1], active[-1][1]
    gaps = [b[1]-a[1] for a,b in zip(active,active[1:])]
    issues = db.execute("SELECT count(*) FROM events WHERE boot=? AND mono BETWEEN ? AND ? "
                        "AND (kind IN ('gap','storage_gap','storage_recovered') OR "
                        "(kind='source' AND state!='online'))", (active[0][0],start,end)).fetchone()[0]
    checks = dict(complete=state=="complete" and finals==[("complete",)],
                  history=history=="completed", one_boot=len({r[0] for r in rows})==1,
                  span=end-start>=175, continuous=min(gaps)>0 and max(gaps)<=5 and not issues,
                  cold=all(r[3:6]==(0,0,0) for r in rows),
                  progress=all(r[6] is not None for r in active) and active[-1][6]>active[0][6])
    return {"run":run,"active":len(active),"span_s":round(end-start,2),
            "max_gap_s":round(max(gaps),2),"checks":checks,"pass":all(checks.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path("/var/lib/s1-monitor/monitor.sqlite3"))
    parser.add_argument("--phone", action="store_true", help="Check Monitor104Phone.gcode only")
    parser.add_argument("--after-run", type=int, help="Exclusive run ID before the test")
    args = parser.parse_args()
    if args.phone and args.after_run is None:
        parser.error("--phone requires --after-run")
    if args.after_run is not None and args.after_run < 0:
        parser.error("negative run ID")
    with closing(sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        result = inspect(db, PHONE if args.phone else NAME, args.after_run or 0)
    print(json.dumps(result))
    raise SystemExit(0 if result["pass"] else 1)

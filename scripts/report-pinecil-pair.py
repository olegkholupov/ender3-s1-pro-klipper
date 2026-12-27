# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Summarize the read-only pair print trace by original G-code byte offset."""
from pathlib import Path
import bisect
import csv
import hashlib
import re
import sys
import datetime

root = Path(__file__).resolve().parents[1]
gcode = (root/"orca/d11/pinecil-r04/combined/pinecil_r04_pair.gcode").read_bytes()
assert hashlib.sha256(gcode).hexdigest()=="120bf53a2459906ce60883b6395ee21741c537003dbce0d4571cbc697c366fbb"
layers = [m.start() for m in re.finditer(rb"(?m)^;LAYER_CHANGE",gcode)]
assert len(layers)==103
with Path(sys.argv[1]).open(newline="", encoding="ascii") as f:
    rows = list(csv.DictReader(f))
rows = [r for r in rows if r.get("total")]
last = rows[-1]
def layer(row):
    return bisect.bisect_left(layers,int(row["position"]))
def instant(row):
    return datetime.datetime.fromisoformat(row["local"])
print(last["local"],last["job"],"layer",layer(last),"file %",round(int(last["position"])*100/len(gcode),1),
      "used mm",last["used"],"print s",last["seconds"],"total s",last["total"])
print("records",len(rows),"max gap s",round(max((instant(b)-instant(a)).total_seconds() for a,b in zip(rows,rows[1:])),2))
printing = [r for r in rows if layer(r)>0 and r["job"]=="printing" and float(r["target_e"])==240]
if printing:
    for key in ["nozzle","bed"]:
        vals=[float(r[key]) for r in printing]
        print(key,min(vals),max(vals),round(sum(vals)/len(vals),3))
    print("first layer",printing[0]["local"],"sampled layers",len(set(map(layer,printing))))
    print("unexpected mesh, sensor or fan",sum(r["mesh"]!="ABS_100_11" or r["pc15"]!="True" or float(r["fan"])<.99 for r in printing))
print("states",set((r["state"],r["job"]) for r in rows))

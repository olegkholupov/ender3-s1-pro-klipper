# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
import statistics
import argparse
from pathlib import Path

def elapsed(r):
    return float(r["elapsed_s"])

def values(rows,key):
    return [float(r[key]) for r in rows]

def report(rows):
    t = values(rows,"nozzle_C")
    print(rows[0]["utc"],rows[-1]["utc"],len(rows),"s",round(elapsed(rows[-1])-elapsed(rows[0]),2),
          "first/last",t[0],t[-1],"min/max",min(t),max(t),"mean",round(statistics.mean(t),3),
          "sigma",round(statistics.pstdev(t),3),"PWM",round(statistics.mean(values(rows,"nozzle_power")),4))

parser = argparse.ArgumentParser()
parser.add_argument("--settle", type=int, choices=[20,50], required=True)
parser.add_argument("paths", nargs="+")
args = parser.parse_args()
settle = args.settle
for path in args.paths:
    with open(path,newline="") as stream:
        data=list(csv.DictReader(stream))
    print("Total",len(data))
    for key in ("bed_C","bed_target","bed_power","PA0","retransmit","invalid"):
        v=values(data,key)
        print(key,min(v),max(v))
    prev=None
    for row in data:
        if row["PC0"]!=prev:
            print("PC0",row["utc"],row["PC0"],row["nozzle_C"])
            prev=row["PC0"]
    for phase in ("60","120","200","cool"):
        rows=[r for r in data if r["phase"]==phase]
        if not rows:
            continue
        print(phase)
        report(rows)
        if phase=="cool":
            print("Max power/target",max(values(rows,"nozzle_power")),max(values(rows,"nozzle_target")))
            continue
        threshold=next((r for r in rows if float(r["nozzle_C"])>=float(phase)-0.5),None)
        if threshold:
            window=[r for r in rows if elapsed(r)-elapsed(threshold)>=settle]
            if window:
                report(window)
        above=next((r for r in rows if float(r["nozzle_C"])>=float(phase)),None)
        if above:
            print("First at target",above["utc"],above["nozzle_C"],elapsed(above))

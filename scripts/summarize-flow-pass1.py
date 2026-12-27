# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Summarize selected measurements during material deposition, excluding preheat."""
import csv
from pathlib import Path
import sys
from statistics import mean
from datetime import datetime

def read(path):
    with path.open(encoding="ascii", newline="") as stream:
        return list(csv.DictReader(stream))

path = Path(sys.argv[1])
samples = read(path)
start = read(path.with_name("abs-flow-pass1-20261223.csv"))
for r in samples:
    r["time"] = r["local"][:19]
start = [r for r in start if r["time"] < samples[0]["time"] and float(r["used"]) > 3 and float(r["progress"]) > 0]
for r in start:
    r["queued_layer"] = "1"
all_rows = start + samples
active = [r for r in all_rows if r["job"]=="printing" and float(r["bed_target"])==100 and float(r["nozzle_target"])==240]
def stats(group, field):
    values = [float(r[field]) for r in group]
    return " / ".join(f"{v:.2f}".replace(".",",") for v in (min(values),mean(values),max(values)))

print("| Слой в очереди | Первый отсчёт | Отсчётов | Сопло, °C | Стол, °C |")
print("|---:|---|---:|---|---|")
for i in range(1,11):
    group = [r for r in active if int(r["queued_layer"])==i]
    if group:
        print(f"| {i} | {group[0]['time'][11:]} | {len(group)} | {stats(group,'nozzle')} | {stats(group,'bed')} |")
print(f"| Все | | {len(active)} | {stats(active,'nozzle')} | {stats(active,'bed')} |")
print()
print("Отсчётов без ABS_100 во время печати с целями 240/100 —",sum(r["mesh"]!="ABS_100" for r in active))
print("Отсчётов без филамента —",sum(r["pc15"]!="True" for r in active))
print("Состояния задания —",sorted(set(r["job"] for r in all_rows)))
times = [datetime.fromisoformat(r["time"]) for r in all_rows]
print("Максимальный интервал по меткам времени, с —",max((b-a).total_seconds() for a,b in zip(times,times[1:])))

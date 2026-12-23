# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
import statistics
import sys

with open(sys.argv[1], newline="") as f:
    data = list(csv.DictReader(f))

def series(rows, key):
    return [float(r[key]) for r in rows]

def elapsed(row):
    return float(row["elapsed_s"])

def report(group, rows):
    t = series(rows, "bed_C")
    print(group, rows[0]["utc"], rows[-1]["utc"], len(rows),
          "duration", round(elapsed(rows[-1])-elapsed(rows[0]),2),
          "start/end", t[0], t[-1], "min/max", min(t), max(t),
          "mean", round(statistics.mean(t),3), "sigma", round(statistics.pstdev(t),3),
          "power mean", round(statistics.mean(series(rows,"bed_power")),4))

for phase in ("start","40","60","cool"):
    rows = [r for r in data if r["phase"] == phase]
    if not rows:
        continue
    report(phase, rows)
    if phase in ("40","60"):
        reached = next((r for r in rows if float(r["bed_C"]) >= float(phase)-0.5), None)
        if reached:
            print("threshold after first reading",round(elapsed(reached)-elapsed(rows[0]),2))
            window = [r for r in rows if elapsed(r) >= elapsed(reached)+20]
            if window:
                report("hold",window)
    if phase == "cool":
        print("peak cooling power/target",max(series(rows,"bed_power")),max(series(rows,"bed_target")))
for key in ("nozzle_C","nozzle_target","nozzle_power","retransmit","invalid"):
    v = series(data,key)
    print(key,min(v),max(v))

# Optional SVG uses only numerical measurements, never the API log.
if len(sys.argv) == 3:
    from pathlib import Path
    from math import ceil
    if data[-1]["phase"] != "cool":
        raise SystemExit("Complete the cooling phase first")
    width = 60 * ceil(elapsed(data[-1]) / 60)
    def x(t):
        return 64 + 830*t/width
    def y(temp):
        return 350 - 6*(temp-20)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 930 438" role="img">',
           '<title>Нагрев и остывание стола, 22.12.2026</title>',
           '<rect width="930" height="438" fill="#ffffff"/>',
           '<g font-family="Arial,sans-serif" fill="#253952" font-size="14">',
           '<text x="30" y="32" font-weight="bold" font-size="20">Стол Ender-3 S1 Pro · 22.12.2026</text>',
           '<text x="25" y="65">°C</text>']
    for temp in range(20,66,5):
        h = y(temp)
        svg.append(f'<path d="M64 {h}h830" stroke="#dee6ec"/><text x="50" y="{h+5}" text-anchor="end">{temp}</text>')
    for sec in range(0,width+1,60):
        svg.append(f'<text x="{x(sec)}" y="375" text-anchor="middle">{sec//60}</text>')
    svg.append('<text x="896" y="402" text-anchor="end">минуты</text>')
    for phase in ("40","60"):
        rows = [r for r in data if r["phase"] == phase]
        h = y(int(phase))
        svg.append(f'<path d="M{x(elapsed(rows[0])):.1f} {h} H{x(elapsed(rows[-1])):.1f}" stroke="#485774" stroke-width="2" stroke-dasharray="6 4"/>')
    cut = x(elapsed(next(r for r in data if r["phase"]=="cool")))
    svg.append(f'<path d="M{cut:.1f} 75V350" stroke="#667688" stroke-dasharray="3 4"/><text x="{cut:.1f}" y="66" text-anchor="middle">Нагрев отключён</text>')
    for key,color,label,lx in (("bed_C","#c84b18","Стол",65),("nozzle_C","#006f7b","Хотэнд",205)):
        points = " ".join(f"{x(elapsed(r)):.1f},{y(float(r[key])):.2f}" for r in data)
        svg.append(f'<polyline points="{points}" stroke="{color}" fill="none" stroke-width="2.6"/>')
        svg.append(f'<path d="M{lx} 407h30" stroke="{color}" stroke-width="3"/><text x="{lx+38}" y="412">{label}</text>')
    svg.append('<path d="M360 407h30" stroke="#485774" stroke-width="2" stroke-dasharray="6 4"/><text x="398" y="412">Цель нагрева стола</text></g></svg>')
    Path(sys.argv[2]).write_text("\n".join(svg)+"\n", encoding="utf-8")

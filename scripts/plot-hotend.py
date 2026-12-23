# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
from datetime import datetime
import math
from pathlib import Path
import sys

def read(path):
    with open(path, newline="") as stream:
        return list(csv.DictReader(stream))

runs = [read(p) for p in sys.argv[1:-1]]
def stamp(r):
    return datetime.fromisoformat(r["utc"]).timestamp()

origin = stamp(runs[0][0])
minutes = math.ceil((stamp(runs[-1][-1])-origin)/60)
def x(r):
    return 62 + 840*(stamp(r)-origin)/(60*minutes)

def y(temp):
    return 367-1.42*float(temp)

svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 492" role="img">',
       '<title>Хотэнд Ender-3 S1 Pro, 22.12.2026</title>',
       '<rect width="940" height="492" fill="white"/>',
       '<g font-family="Arial,sans-serif" fill="#243751" font-size="14">',
       '<text x="30" y="32" font-weight="bold" font-size="20">Хотэнд и вентилятор радиатора · 22.12.2026</text>',
       '<text x="25" y="62">°C</text>']
for temp in (0,50,100,150,200):
    h = y(temp)
    svg.append(f'<path d="M62 {h}h840" stroke="#dee6ec"/><text x="50" y="{h+5}" text-anchor="end">{temp}</text>')
for minute in range(0,minutes+1,2):
    svg.append(f'<text x="{62+840*minute/minutes}" y="420" text-anchor="middle">{minute}</text>')
svg.append('<text x="904" y="443" text-anchor="end">минуты</text>')
svg.append('<text x="50" y="392" text-anchor="end">PC0</text>')
for data in runs:
    for key,color in (("nozzle_target","#485774"),("bed_C","#077c8b"),("nozzle_C","#c84b18")):
        points = " ".join(f"{x(r):.2f},{y(r[key]):.2f}" for r in data)
        dash = 'stroke-dasharray="5 4"' if key=="nozzle_target" else ""
        svg.append(f'<polyline points="{points}" stroke="{color}" fill="none" stroke-width="2.4" {dash}/>')
    active = [r for r in data if float(r["PC0"])>0]
    svg.append(f'<path d="M{x(active[0]):.2f} 387 H{x(active[-1]):.2f}" stroke="#7353a6" stroke-width="9"/>')
for left, color, label in ((62,"#c84b18","Хотэнд"),(205,"#077c8b","Стол"),(340,"#485774","Цель хотэнда"),(530,"#7353a6","Команда PC0 100%")):
    svg.append(f'<path d="M{left} 464h30" stroke="{color}" stroke-width="4"/><text x="{left+38}" y="469">{label}</text>')
svg.append('</g></svg>')
Path(sys.argv[-1]).write_text("\n".join(svg)+"\n",encoding="utf-8")

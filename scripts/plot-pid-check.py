# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
import math
import statistics
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

src = Path(sys.argv[1])
with src.open(newline="") as stream:
    rows = list(csv.DictReader(stream))
bed = "nozzle_target_C" in rows[0]
target = 100 if bed else 240
time_key, temp_key = ("seconds", "bed_C") if bed else ("s", "nozzle_C")
points = [(float(r[time_key]), float(r[temp_key]), r["phase"]) for r in rows]
hold = [(s, v) for s, v, p in points if p == "hold"]
start, end = hold[0][0], hold[-1][0]
assert end - start >= 300 and points[-1][2] == "cool"
assert all(float(r["target_C"]) == target for r in rows if r["phase"] == "hold")
peak = max(hold, key=lambda a: a[1])
print("samples/start/end/duration/peak", len(rows), start, end, end-start, peak)
for skip in (0, 60, 180):
    values = [v for s, v in hold if s-start >= skip]
    print("skip/count/min/mean/max/std", skip, len(values), min(values),
          statistics.mean(values), max(values), statistics.pstdev(values))
print("max sample gap", max(b[0]-a[0] for a,b in zip(points,points[1:])))
if bed:
    assert all(float(r["nozzle_target_C"]) == float(r["nozzle_power"]) == 0 for r in rows)
    assert float(rows[-1]["power"]) == float(rows[-1]["target_C"]) == 0
else:
    print("bed targets, fan commands", {tuple(r[k] for k in ("bed_target_C","heatsink_fan","part_fan")) for r in rows})
print("final", rows[-1])

img = Image.new("RGB", (1440, 940), "#f4f7fb")
d = ImageDraw.Draw(img)
ink, soft, blue, red = "#132d47", "#48627a", "#006e86", "#b74721"
def label(x, y, value, size=20, color=ink, bold=False, anchor="lm"):
    font = ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    d.text((x,y), value, font=font, fill=color, anchor=anchor)

def fmt(v):
    return f"{v:.2f}".replace(".", ",")

label(55, 53, "Ender-3 S1 Pro   /   Проверка PID " + ("стола" if bed else "хотэнда"), 36, bold=True)
label(55, 103, f"Начало при {fmt(points[0][1])} °C     •     До {target} °C за {fmt(start)} с     •     Выдержка {fmt(end-start)} с", 23, soft)
label(1380, 53, "23.12.2026", 22, soft, anchor="rm")

def panel(top, title, series, limit, lo, hi, ystep, detail):
    left, right, bottom = 115, 1360, top+250
    d.rounded_rectangle((40, top-65, 1400, bottom+58), 16, fill="white")
    label(67, top-34, title, 23, bold=True)
    label(1360, top-34, f"Цель {target} °C", 20, red, anchor="rm")
    def x(s):
        return left+(right-left)*s/limit
    def y(v):
        return bottom-(bottom-top)*(v-lo)/(hi-lo)
    for tick in range(round((hi-lo)/ystep)+1):
        v = lo + tick * ystep
        d.line((left,y(v),right,y(v)), "#dce5ed", 1)
        label(left-14,y(v),f"{v:g}".replace(".", ","),18,soft,anchor="rm")
    for s in range(0, int(limit)+1, 60):
        d.line((x(s),top,x(s),bottom), "#e5ebf1", 1)
        label(x(s),bottom+26,f"{s} с",18,soft,anchor="mm")
    for a in range(left, right if detail else int(x(end)), 15):
        d.line((a,y(target),a+8,y(target)),red,2)
    if not detail:
        d.line((x(end),top,x(end),bottom),soft,2)
        label(x(end)-12,bottom-26,"Нагрев отключён",18,soft,anchor="rm")
    d.line([(x(s),y(v)) for s,v in series],blue,4,joint="curve")
    if detail:
        px, py = x(peak[0]-start), y(peak[1])
        d.ellipse((px-6,py-6,px+6,py+6),fill=red)
        label(px+16,py-18 if bed else py,f"Пик {fmt(peak[1])} °C",20,red,True)

if bed:
    lower = 5 * math.floor((min(v for _,v,_ in points)-1)/5)
    overview = (lower, 105, 5 if lower >= 60 else 10)
    detail = (min(99.8, math.floor(min(v for _,v in hold)*10)/10-0.1),
              math.ceil(peak[1]*10)/10+0.1, 0.1)
    if detail[1] - detail[0] > 0.9:
        detail = (math.floor(detail[0]), math.ceil(detail[1]), 0.5)
else:
    overview = (140, 260, 20)
    detail = (min(238, math.floor(min(v for _,v in hold))-1), math.ceil(peak[1])+1, 1)

panel(205, "Температура от запуска до начала остывания, °C",
      [(s,v) for s,v,_ in points], math.ceil(points[-1][0]/60)*60, *overview, False)
panel(600, "Выдержка от первого достижения цели, °C",
      [(s-start,v) for s,v in hold], end-start, *detail, True)
img.save(src.with_suffix(".png"))

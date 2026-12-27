# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Render active samples from S1 Monitor's run-specific export."""
import csv
from datetime import datetime, timedelta, timezone
from math import ceil, floor
from pathlib import Path
from statistics import median
import sys
from PIL import Image, ImageDraw, ImageFont

with Path(sys.argv[1]).open(encoding="utf-8-sig", newline="") as src:
    all_rows = list(csv.DictReader(src))
assert len({(r["boot"],r["run_id"]) for r in all_rows}) == 1
rows = [r for r in all_rows if r["state"] == "printing"]
assert len(rows) >= 2 and all_rows[len(rows)]["state"] == "complete"
assert all(float(r[k]) == 0 for r in all_rows for k in
           ("used","bed_target","nozzle_target","nozzle_power","bed_power"))
def values(k):
    return [float(r[k]) for r in rows]

mono = values("mono")
t = [v-mono[0] for v in mono]
gaps = [b-a for a,b in zip(t,t[1:])]
assert min(gaps)>0
tz = timezone(timedelta(hours=3))
for r in (rows[0],rows[-1],all_rows[len(rows)]):
    print(r["state"],datetime.fromtimestamp(float(r["utc"]),tz),r["elapsed"],r["file_position"])
print("samples/span/min/mean/median/p95/max",len(rows),t[-1],min(gaps),t[-1]/len(gaps),
      median(gaps),sorted(gaps)[ceil(.95*len(gaps))-1],max(gaps))
for k in ("bed_temperature","nozzle_temperature","file_position","x","y","z"):
    v = values(k)
    print(k,min(v),max(v),sum(v)/len(v))
assert values("file_position")==sorted(values("file_position"))

def fmt(v,n=2):
    return f"{v:.{n}f}".replace(".",",")

img=Image.new("RGB",(1520,1340),"#eef3f8")
d=ImageDraw.Draw(img)
ink,gray,grid,blue,teal,orange="#102d48","#455d72","#dbe5ed","#2165ad","#007c75","#bc4a14"
def label(x,y,text,size=22,color=ink,bold=False,anchor="lm"):
    font=ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf",size)
    d.text((x,y),text,font=font,fill=color,anchor=anchor)

label(55,52,f"S1 MONITOR     /     10.4     •     Monitor104Cold.gcode     /     RUN {rows[0]['run_id']}",22,blue,True)
label(55,114,"Холодное задание с компьютера",46,ink,True)
label(55,170,f"{len(rows)} активных снимков     •     {fmt(t[-1])} с между первым и последним     •     Расход филамента 0 мм",25)
end=ceil(t[-1]/30)*30
def x(v):
    return 156+v*1240/end

def panel(top,title,summary,ticks):
    d.rounded_rectangle((40,top,1480,top+332),22,fill="white")
    label(76,top+44,title,28,ink,True)
    label(1435,top+44,summary,21,gray,False,"rm")
    def y(v):
        return top+255-156*(v-ticks[0])/(ticks[-1]-ticks[0])
    for v in ticks:
        label(134,y(v),str(v).replace(".",","),19,gray,False,"rm")
        d.line((155,y(v),1397,y(v)),fill=grid,width=2)
    for sec in range(0,end+1,30):
        label(x(sec),top+291,f"{sec} с",19,gray,False,"mm")
    return y

def draw(times,series,color,step=False):
    pts=[]
    for a,b in zip(times,series):
        if step and pts:
            pts.append((x(a),pts[-1][1]))
        pts.append((x(a),y(b)))
    d.line(pts,fill=color,width=3)
    for a,b in pts:
        d.ellipse((a-3,b-3,a+3,b+3),fill=color)

pos=values("file_position")
y=panel(213,"Позиция в файле, байт",f"{int(pos[0])} → {int(pos[-1])} байт за время наблюдения",[0,225,450,675,900])
draw(t,pos,blue,True)
low=min(1.95,min(gaps)-.01)
high=max(2.05,max(gaps)+.01)
span=ceil(max(2-low,high-2)*100)/100
y=panel(568,"Интервал между снимками, с",f"Медиана {fmt(median(gaps),3)} с     /     максимум {fmt(max(gaps),3)} с",
        [round(2-span,2),2,round(2+span,2)])
draw(t[1:],gaps,blue)
hot=values("nozzle_temperature")
bed=values("bed_temperature")
base = floor(2*min(hot+bed))/2
top = ceil(2*max(hot+bed))/2+.5
ticks = [base+i*.5 for i in range(round(2*(top-base))+1)]
y=panel(923,"Температура, °C","Обе цели нагрева и мощности равны нулю",ticks)
draw(t,hot,orange)
draw(t,bed,teal)
label(166,y(max(hot))-22,f"Сопло  {fmt(min(hot))}–{fmt(max(hot))}",19,orange,True)
label(166,y(max(bed))-22,f"Стол  {fmt(min(bed))}–{fmt(max(bed))}",19,teal,True)
label(55,1296,"Время от первого снимка printing по монотонным часам Orange Pi. Позиция файла отражает чтение команд.",21,gray)
img.save(sys.argv[2])

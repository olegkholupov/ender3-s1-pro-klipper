# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Plot the retained standby window for the first 10.4 check."""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont

with Path(sys.argv[1]).open(encoding="utf-8-sig", newline="") as src:
    rows = list(csv.DictReader(src))
assert 3 <= len(rows) <= 10
assert all(r["state"] == "standby" and not r["run_id"] for r in rows)
assert all(float(r[k]) == 0 for r in rows for k in
           ("used","elapsed","file_position","nozzle_target","bed_target","nozzle_power","bed_power"))
t = [float(r["mono"]) for r in rows]
dt = [b-a for a,b in zip(t,t[1:])]
assert min(dt)>0
times = [datetime.fromtimestamp(float(r["utc"]), timezone(timedelta(hours=3))) for r in rows]
image = Image.new("RGB",(1480,950),"#f3f6fa")
d = ImageDraw.Draw(image)
ink, sub, grid = "#132b45","#455e77","#d9e3eb"
def label(x,y,s,size=22,color=ink,bold=False,anchor="lm"):
    font = ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf",size)
    d.text((x,y),s,font=font,fill=color,anchor=anchor)
def fmt(x):
    return f"{x:.2f}".replace(".",",")

label(55,51,"S1 MONITOR    /    10.4      •      27.12.2026      •      UTC+3",21,sub,True)
label(55,109,"Во всех сохранённых точках принтер в режиме ожидания",40,ink,True)
label(55,164,f"Снимков: {len(rows)}      •      Цели нагрева 0 °C      •      Расход 0 мм      •      Позиция файла 0 байт",25)
xs = [int(153+1210*(v-t[0])/(t[-1]-t[0])) for v in t]
for top in (208,565):
    d.rounded_rectangle((45,top,1435,top+326),22,fill="white")
    for x,stamp in zip(xs,times):
        label(x,top+287,stamp.strftime("%H:%M:%S"),19,sub,anchor="mm")
def axis(top, ticks):
    def y(v):
        return top+249-158*(v-ticks[0])/(ticks[-1]-ticks[0])
    for val in ticks:
        d.line((143,y(val),1380,y(val)),fill=grid,width=2)
        label(125,y(val),str(val).replace(".",","),19,sub,anchor="rm")
    return y
label(80,250,"Температура, °C",27,ink,True)
y=axis(208,[24.5,25,25.5,26,26.5,27])
for k,color,name,legend in [("nozzle_temperature","#c75720","Сопло",1000),("bed_temperature","#007b85","Стол",1200)]:
    label(legend,250,name,23,color,True)
    points=[(x,y(float(r[k]))) for x,r in zip(xs,rows)]
    d.line(points,fill=color,width=3)
    for (x,v),r in zip(points,rows):
        d.ellipse((x-6,v-6,x+6,v+6),fill=color)
        label(x,v-20,fmt(float(r[k])),18,color,True,"mm")
label(80,606,"Интервал между записями, с",27,ink,True)
y=axis(565,[0,20,40,60,80])
for a,b,gap in zip(xs,xs[1:],dt):
    mid=(a+b)//2
    d.rectangle((mid-42,y(gap),mid+42,y(0)),fill="#4168a5")
    label(mid,y(gap)-14,fmt(gap),19,ink,True,"mm")
label(55,919,"Время по часам Orange Pi. Линии соединяют наблюдения. Активных выборок Monitor104Cold.gcode нет.",20,sub)
image.save(sys.argv[2])

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont

src = Path(sys.argv[1])
with src.open(newline="") as stream:
    rows = list(csv.DictReader(stream))
data = [(float(r["seconds"]), float(r["bed_C"]), float(r["target_C"])) for r in rows]
assert rows[-1]["phase"] == "cool" and not float(rows[-1]["power"])
assert all(float(r["nozzle_power"]) == float(r["nozzle_target_C"]) == 0 for r in rows)
peak = max(data, key=lambda a:a[1])
first = next(t for t,v,_ in data if v>=100)
off = next(t for t,_,target in data if t>first and target==0)
print("rows, first, peak, off, end:",len(rows), first, peak, off, data[-1])
print("cycles",[(t,v,target) for (t,v,target),prev in zip(data[1:],data) if target!=prev[2]])
img = Image.new("RGB",(1320,800),"white")
d = ImageDraw.Draw(img)
ink, teal, orange = "#183451","#007575","#bd4c13"
def text(x,y,value,size=20,color=ink,anchor="lm"):
    d.text((x,y),value,font=ImageFont.truetype("arial.ttf",size),fill=color,anchor=anchor)
text(60,45,"Ender-3 S1 Pro   /   Автоподбор PID стола при 100 °C",34)
text(60,93,f"Первое достижение цели за {first:.1f} с     •     Пик {peak[1]:.2f} °C     •     Выбег +{peak[1]-100:.2f} °C".replace(".",","),23)
def panel(top,start,low,high,step,title):
    text(55,top-30,title,22)
    x=lambda t: 95+1160*(t-start)/(data[-1][0]-start)
    y=lambda v: top+225*(high-v)/(high-low)
    for v in range(low,high+1,step):
        d.line((95,y(v),1255,y(v)),"#dce5ed")
        text(81,y(v),str(v),18,ink,"rm")
    for t in range(int(start//60+1)*60,int(data[-1][0])+1,60):
        d.line((x(t),top,x(t),top+225),"#dce5ed")
        text(x(t),top+247,f"{t//60} мин",16,ink,"mm")
    d.line((95,y(100),x(off),y(100)),orange,2)
    d.line((x(off),top,x(off),top+225),ink,2)
    d.line([(x(t),y(v)) for t,v,_ in data if t>=start],teal,4)
    if start>0:
        for (t,v,target),(tn,_,_) in zip(data,data[1:]):
            if t>=start and target==97.5:
                d.line((x(t),y(target),x(tn),y(target)),orange,2)
panel(175,0,20,110,15,"Температура стола, °C")
panel(515,first-5,94,102,1,"Циклы около цели, °C    /    Вертикальная отметка — конец автоподбора")
img.save(src.with_suffix(".png"))

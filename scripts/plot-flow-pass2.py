# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Draw the actual top layer and labels, viewed from the front of the bed."""
from pathlib import Path
import math
import statistics
from PIL import Image,ImageDraw,ImageFont

folder=Path(__file__).resolve().parents[1]/"orca/flow-pass2"
image=Image.new("RGB",(1370,1480),"#f3f6fa")
draw=ImageDraw.Draw(image)
def label(x,y,t,size=25,color="#20364d"):
    draw.text((x,y),t,font=ImageFont.truetype("arialbd.ttf",size),fill=color,anchor="mm")
label(685,47,"ABS   /   Flow Ratio   ·   Второй проход",34)
label(685,91,"Задняя сторона   ·   маркировка на детали  /  Flow Ratio",21)
x=y=z=0
samples={}
for c in (folder/"abs_black_flow_pass2.gcode").read_text().splitlines():
    if not c.startswith("G1 "):
        continue
    a={w[0]:float(w[1:]) for w in c.split()[1:]}
    X,Y,Z=a.get("X",x),a.get("Y",y),a.get("Z",z)
    length=math.hypot(X-x,Y-y)
    if Z==2 and length and a.get("E",0)>0:
        i,j=round((X-68)/42),round((Y-62)/32)
        assert i in range(3) and j in range(4) and (j!=3 or i==1)
        def project(u,v):
            return 255+430*i+8*(u-68-42*i),250+323*(3-j)-8*(v-62-32*j)
        draw.line([project(x,y),project(X,Y)],fill="#21364a",width=4)
        if length>10:
            samples.setdefault((i,j),[]).append(a["E"]/length)
    x,y,z=X,Y,Z
assert len(samples)==10
for (i,j),values in samples.items():
    ratio=statistics.median(values)/statistics.median(samples[1,1])
    mark=3*j+i-9 if j<3 else 0
    assert len(values)>=50 and abs(ratio-(105+mark)/100)<0.0005
    label(255+430*i,395+323*(3-j),f"{mark}   /   {ratio:.2f}".replace(".",","),26,"#006d66")
label(685,1430,"Передняя сторона стола  ·  ручка",23)
image.save(folder/"layout.png")

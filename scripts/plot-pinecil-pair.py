# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Render first-layer XY extrusion segments from the checked G-code."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import Rectangle

folder = Path(__file__).resolve().parents[1]/"orca/d11/pinecil-r04/combined"
x=y=z=0
segments=[]
with (folder/"pinecil_r04_pair.gcode").open(encoding="utf8") as g:
    for line in g:
        if not line.startswith("G1 "):
            continue
        v={s[0]:float(s[1:]) for s in line.split(";")[0].split()[1:]}
        a,b,z=v.get("X",x),v.get("Y",y),v.get("Z",z)
        if z>.24:
            break
        if v.get("E",0)>0 and (x,y)!=(a,b):
            segments.append([(x,y),(a,b)])
        x,y=a,b
assert segments
fig,ax=plt.subplots(figsize=(7,7),layout="constrained")
ax.set(xlim=(0,230),ylim=(0,230),aspect="equal",xlabel="X, мм   ·   передняя кромка",ylabel="Y, мм")
ax.add_patch(Rectangle((5,5),220,220,fc="#ffebce",ec="#915b19",label="Поле D11"))
ax.add_patch(Rectangle((5,5),205,180,fc="#dff2f0",ec="#197d75",label="Сетка CR Touch"))
ax.add_collection(LineCollection(segments,colors="#233a56",linewidths=.8))
ax.add_patch(Rectangle((9.43,37.58),211.14,121.99,fill=False,ls="--",ec="#ad352d",label="AREA"))
ax.legend(loc="upper center",ncol=3,fontsize=9)
ax.text(115,97,"Крышка ↑     ·     Корпус ↓",ha="center",va="center")
ax.set_title("Pinecil R04   /   Первый слой 0,24 мм",loc="left",weight="bold")
fig.savefig(folder/"first-layer.png",dpi=150)
print(len(segments))

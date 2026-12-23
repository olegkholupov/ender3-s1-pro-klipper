# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Compare the actual 81 probe readings with the non-interpolated Klipper matrix."""
import json
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import TwoSlopeNorm

d=Path(sys.argv[1])
lines=(d/"cold.txt").read_text(encoding="ascii").splitlines()
mesh,=[json.loads(s[5:]) for s in lines if s.startswith("MESH ")]
p=np.loadtxt(d/"points.csv",delimiter=",",skiprows=1)
assert p.shape==(81,4) and np.array_equal(p[:,0],np.arange(1,82))
grid=p[:,1:].reshape(9,9,3).copy()
grid[1::2]=grid[1::2,::-1]
x,y,z=grid.transpose(2,0,1)
assert np.all(np.diff(x,axis=1)>0) and np.all(np.diff(y,axis=0)>0)
assert np.max(abs(x-(25+np.arange(9)*20.62)))<.02
assert np.max(abs(y-(33+np.arange(9)[:,None]*18.37)))<.02
diff=z-np.array(mesh["probed_matrix"])
print("raw minus matrix",float(diff.min()),float(diff.max()))
assert np.max(abs(diff))<1e-5
a,b,c=np.linalg.lstsq(np.c_[x.ravel(),y.ravel(),np.ones(81)],z.ravel(),rcond=None)[0]
res=z-(a*x+b*y+c)
def stats(v):
    lo=np.unravel_index(v.argmin(),v.shape)
    hi=np.unravel_index(v.argmax(),v.shape)
    return dict(min_xyz=grid[lo][:2].tolist()+[float(v[lo])],max_xyz=grid[hi][:2].tolist()+[float(v[hi])],
                span=float(np.ptp(v)),mean=float(v.mean()),std=float(v.std()),rms=float(np.sqrt((v*v).mean())))
result=dict(raw=stats(z),plane_mm=[a,b,c],delta_x=a*np.ptp(x),delta_y=b*np.ptp(y),residual=stats(res),
            center=float(z[4,4]),corners=[float(z[i,j]) for i,j in [(0,0),(0,8),(8,8),(8,0)]])
print(json.dumps(result,indent=2))
(d/"metrics.json").write_text(json.dumps(result,indent=2)+"\n",encoding="ascii")
np.savetxt(d/"surface.csv",np.c_[grid.reshape(-1,3),res.ravel()],delimiter=",",fmt="%.6f",
           header="x_mm,y_mm,z_mm,residual_mm",comments="")
plt.rcParams.update({"font.family":"DejaVu Sans","text.color":"#182b42","axes.labelcolor":"#182b42",
                     "xtick.color":"#374b61","ytick.color":"#374b61","axes.spines.top":False,"axes.spines.right":False})
def save(fig,name):
    fig.savefig(d/(name+".png"),dpi=165,bbox_inches="tight",pad_inches=.22)
    plt.close(fig)
for v,key,title in [(z,"cold-map","Высоты по данным CR Touch"),(res,"residual","Отклонения от плоскости МНК")]:
    fig,ax=plt.subplots(figsize=(11,9))
    limit=max(abs(v.min()),abs(v.max()),.001)
    norm=TwoSlopeNorm(0,-limit,limit)
    im=ax.imshow(v,origin="lower",cmap="RdBu_r",norm=norm,aspect=18.37/20.62)
    for (i,j),val in np.ndenumerate(v):
        ax.text(j,i,f"{val:+.4f}",ha="center",va="center",fontsize=9.5,
                color="white" if abs(val)>.56*limit else "#162338")
    ax.set_xticks(range(9),[f"{u:.2f}" for u in x.mean(axis=0)])
    ax.set_yticks(range(9),[f"{u:.2f}" for u in y.mean(axis=1)])
    ax.set(xlabel="X щупа, мм    ·    передняя сторона стола",ylabel="Y щупа, мм")
    ax.set_title(title+"\n",loc="left",weight="bold",fontsize=19)
    ax.text(0,1.015,f"Ender-3 S1 Pro   /   9 × 9   /   без нагрева   /   перепад {np.ptp(v):.4f} мм",transform=ax.transAxes)
    fig.colorbar(im,ax=ax,shrink=.8,label="Z, мм" if key=="cold-map" else "Остаток, мм")
    save(fig,key)
fig=plt.figure(figsize=(11,8))
ax=fig.add_subplot(111,projection="3d")
limit=max(abs(z.min()),abs(z.max()))
surf=ax.plot_surface(x,y,z,cmap="RdBu_r",vmin=-limit,vmax=limit,edgecolor="#273c53",linewidth=.45,alpha=.9)
ax.scatter(x,y,z,s=9,color="#102234",depthshade=False)
ax.set(xlabel="X, мм",ylabel="Y, мм",zlabel="Z, мм")
ax.set_box_aspect((165,147,60))
ax.view_init(33,-65)
ax.set_title("Холодный стол   /   81 точка CR Touch",weight="bold",fontsize=17)
fig.text(.5,.06,"Вертикальный масштаб увеличен. Грани соединяют соседние измерения.",ha="center")
save(fig,"surface-3d")
fig,axes=plt.subplots(2,1,figsize=(11,8),sharey=True,layout="constrained")
for ax,coords,vals,label in [(axes[0],x,z,"X"),(axes[1],y.T,z.T,"Y")]:
    for row,h in zip(coords,vals):
        ax.plot(row,h,lw=1,color="#8ca7bc",alpha=.7)
    ax.plot(coords.mean(axis=0),vals.mean(axis=0),lw=2.6,color="#006d77",marker="o",ms=5)
    ax.axhline(0,color="#485774",ls=":",lw=.9)
    ax.grid(axis="y",alpha=.22)
    ax.set_xticks(coords.mean(axis=0),[f"{u:.2f}" for u in coords.mean(axis=0)])
    ax.set(xlabel=label+" щупа, мм",ylabel="Z, мм")
fig.suptitle("Профили вдоль X и Y   /   выделено среднее по 9 сечениям",weight="bold",fontsize=15)
save(fig,"sections")
print("column means",z.mean(axis=0).round(4))
print("row means",z.mean(axis=1).round(4))

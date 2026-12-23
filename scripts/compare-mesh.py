# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline comparison of cold and heated bed measurements."""
import json
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize

d=Path(sys.argv[1])
def read_grid(filename, log, count):
    lines=(d/log).read_text(encoding="ascii").splitlines()
    m,=[json.loads(s[5:]) for s in lines if s.startswith("MESH ")]
    p=np.loadtxt(d/filename,delimiter=",",skiprows=1)
    if p.shape!=(81*count,4) or not np.array_equal(p[:,0],np.arange(1,81*count+1)):
        raise ValueError("Incomplete series")
    g=p[:,1:].reshape(9,9,count,3).copy()
    g[1::2]=g[1::2,::-1]
    xy=g[:,:,0,:2]
    taps=g[:,:,:,2]
    z=np.median(taps,axis=2)
    if (np.max(abs(g[:,:,:,:2]-xy[:,:,None,:]))>.015 or
        np.max(abs(xy[:,:,0]-(25+np.arange(9)*20.62)))>.02 or
        np.max(abs(xy[:,:,1]-(33+np.arange(9)[:,None]*18.37)))>.02):
        raise ValueError("Unexpected XY")
    if np.max(abs(z-np.array(m["probed_matrix"])))>1e-6:
        raise ValueError("Mismatch with Klipper")
    return xy,taps,z

hot = sys.argv[2:]==["--hot"]
clean = hot or sys.argv[2:]==["--clean"]
if sys.argv[2:] and not clean:
    raise SystemExit("Unknown comparison")
stem="thermal" if hot else "cleaning" if clean else "comparison"
if hot:
    xy,prior,first=read_grid("clean.csv","clean.txt",3)
    xy2,taps,second=read_grid("hot.csv","hot.txt",3)
elif clean:
    xy,prior,first=read_grid("triple.csv","median.txt",3)
    xy2,taps,second=read_grid("clean.csv","clean.txt",3)
else:
    xy,prior,first=read_grid("points.csv","cold.txt",1)
    xy2,taps,second=read_grid("triple.csv","median.txt",3)
if np.max(abs(xy2-xy))>.015:
    raise ValueError("Different grids")
x,y=xy2.transpose(2,0,1)
delta=second-first
span=np.ptp(taps,axis=2)
design=np.c_[x.ravel(),y.ravel(),np.ones(81)]
def fit(v):
    coeff=np.linalg.lstsq(design,v.ravel(),rcond=None)[0]
    return v-(design@coeff).reshape(9,9),coeff
def rms(v):
    return float(np.sqrt(np.mean(v*v)))
def at(v,i):
    return [float(a.flat[i]) for a in (x,y,v)]
def stats(v):
    residual,coef=fit(v)
    return dict(min_xyz=at(v,v.argmin()),max_xyz=at(v,v.argmax()),mean=v.mean(),std=v.std(),
        span=np.ptp(v),rms=rms(v),plane=coef.tolist(),dx=coef[0]*np.ptp(x),dy=coef[1]*np.ptp(y),
        residual_span=np.ptp(residual),residual_rms=rms(residual),center=v[4,4],
        corners=[v[0,0],v[0,-1],v[-1,-1],v[-1,0]])
out=dict(first=stats(first),median=stats(second),delta=stats(delta),
         mean_abs_delta=np.abs(delta).mean(),max_abs_delta=at(delta,np.abs(delta).argmax()),
         centered_rms=rms(delta-delta.mean()),corr=np.corrcoef(first.ravel(),second.ravel())[0,1],
         residual_corr=np.corrcoef(fit(first)[0].ravel(),fit(second)[0].ravel())[0,1],
         span_median=np.median(span),span_max=at(span,span.argmax()),
         span_over_025=int((span>.025001).sum()),within_025=int((abs(delta)<=.025001).sum()),
         max_xy_difference=np.max(abs(xy2-xy)),old_peak_repeat=at(second,first.argmax()),
         old_min_repeat=at(second,first.argmin()))
if clean:
    out.update(before_span_median=float(np.median(np.ptp(prior,axis=2))),
               before_span_max=at(np.ptp(prior,axis=2),np.ptp(prior,axis=2).argmax()),
               span_change_pct=100*(np.ptp(second)/np.ptp(first)-1),
               old_peak_vs_left_mm=[float(z[6,7]-z[6,6]) for z in (first,second)],
               after_profile="cold9clean",before_profile="cold9median")
if hot:
    centered=delta-delta.mean()
    shape=fit(delta)[0]
    out.update(before_profile="cold9clean",after_profile="hot9clean",
               centered_delta=stats(centered),shape_delta=stats(shape),
               abs_centered_max=at(centered,abs(centered).argmax()))
(d/f"{stem}.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n",encoding="ascii")
data=np.c_[xy2.reshape(81,2),first.ravel(),taps.reshape(81,3),second.ravel(),delta.ravel(),
           span.ravel(),fit(second)[0].ravel()]
columns="x_mm,y_mm,first_mm,tap1_mm,tap2_mm,tap3_mm,median_mm,delta_mm,span_mm,residual_mm"
if clean:
    data=np.c_[data,prior.reshape(81,3),np.ptp(prior,axis=2).ravel()]
    columns="x_mm,y_mm,before_median,after_1,after_2,after_3,after_median,after_minus_before,after_span,after_residual,before_1,before_2,before_3,before_span"
if hot:
    data=np.c_[data,centered.ravel(),shape.ravel()]
    columns=columns.replace("before","cold").replace("after","hot")+",centered_delta,shape_delta"
np.savetxt(d/f"{stem}.csv",data,delimiter=",",fmt="%.6f",comments="",header=columns)
plt.rcParams.update({"font.family":"DejaVu Sans","text.color":"#17314a","axes.labelcolor":"#17314a",
    "xtick.color":"#40576c","ytick.color":"#40576c","axes.spines.top":False,"axes.spines.right":False})
both=max(abs(first).max(),abs(second).max(),.001)
fig,axes=plt.subplots(2,2,figsize=(17,14),layout="constrained")
for ax,v,title,lim in zip(axes.flat,[first,second,delta,span],
    ["Холодный стол  ·  медиана","Стол 100 °C  ·  медиана","Изменение  ·  горячий минус холодный","Стол 100 °C  ·  размах трёх касаний"] if hot else
    ["До очистки  ·  медиана","После очистки  ·  медиана","Изменение  ·  после минус до","После очистки  ·  разброс трёх касаний"] if clean else
    ["Первый проход  ·  1 касание","Повтор  ·  медиана 3 касаний","Изменение  ·  повтор минус первый","Разброс в точке  ·  максимум минус минимум"],
    [both,both,max(abs(delta).max(),.001),max(span.max(),.001)]):
    amplitude=v is span
    im=ax.imshow(v*1000,origin="lower",aspect=18.37/20.62,cmap="YlOrRd" if amplitude else "RdBu_r",
                 norm=Normalize(0 if amplitude else -1000*lim,1000*lim))
    for (i,j),val in np.ndenumerate(v):
        label=f"{val*1000:.1f}".removesuffix(".0")
        ax.text(j,i,label,ha="center",va="center",fontsize=9.6,
                color="white" if abs(val)>(.65 if amplitude else .55)*lim else "#162338")
    ax.set_xticks(range(9),[f"{u:.1f}" for u in x.mean(axis=0)])
    ax.set_yticks(range(9),[f"{u:.1f}" for u in y.mean(axis=1)])
    ax.set(xlabel="X, мм   ·   передняя сторона",ylabel="Y, мм")
    ax.set_title(title,loc="left",weight="bold",fontsize=14,pad=12)
    fig.colorbar(im,ax=ax,shrink=.8,label="мкм",pad=.025)
fig.suptitle("Ender-3 S1 Pro    /    Нагрев стола    /    Высоты в мкм" if hot else "Ender-3 S1 Pro    /    Холодная сетка 9 × 9    /    Высоты в мкм",fontsize=21,weight="bold")
fig.savefig(d/f"{stem}.png",dpi=165,bbox_inches="tight")
plt.close(fig)
fig=plt.figure(figsize=(16,7),layout="constrained")
for i,v in enumerate([first,second],1):
    ax=fig.add_subplot(1,2,i,projection="3d")
    ax.plot_surface(x,y,v,cmap="RdBu_r",vmin=-both,vmax=both,edgecolor="#324657",linewidth=.45,alpha=.92)
    ax.scatter(x,y,v,s=8,color="#0f2438",depthshade=False)
    ax.set(xlabel="X, мм",ylabel="Y, мм",zlabel="Z, мм",zlim=(-both,both))
    ax.set_box_aspect((165,147,65))
    ax.view_init(33,-65)
    ax.set_title(((["Холодный стол","Стол 100 °C"] if hot else ["До очистки","После очистки"] if clean else ["Первый проход","Медиана трёх касаний"])[i-1])+f"    /    перепад {np.ptp(v):.4f} мм",weight="bold")
fig.suptitle("Одинаковые шкалы   ·   вертикальный масштаб увеличен",fontsize=16)
fig.savefig(d/f"{stem}-3d.png",dpi=160,bbox_inches="tight")
plt.close(fig)

template=Path(__file__).with_name("mesh-view.html").read_text(encoding="utf-8-sig")
if hot:
    for old,new in [
        ("Сравнение холодных карт","Влияние нагрева стола"),
        ("До и после очистки","Холодный стол и 100 °C"),
        ("К пику до очистки","К пику холодной карты"),
        ("Изменение включает эффект повторной установки пластины.","Базирование и Z-offset различаются. Карта без сдвига вычитает среднюю разницу."),
        ("До очистки","Холодный стол"),("После очистки","Стол 100 °C"),
        ("После минус до","Горячий минус холодный"),("После, мкм","100 °C, мкм"),("До, мкм","Холодный, мкм")]:
        template=template.replace(old,new)
    template=template.replace("function select(i){",'modes.push([14,"Без сдвига","Разность за вычетом среднего"],[15,"Форма","Разность после вычитания плоскости МНК"]);\nfunction select(i){')
    fig,axes=plt.subplots(1,2,figsize=(16,7),layout="constrained")
    bound=max(abs(centered).max(),abs(shape).max(),.001)*1000
    for ax,v,title in zip(axes,[centered,shape],["Вычтен общий сдвиг","Вычтены сдвиг и наклон"]):
        im=ax.imshow(v*1000,origin="lower",aspect=18.37/20.62,cmap="RdBu_r",vmin=-bound,vmax=bound)
        for (i,j),val in np.ndenumerate(v):
            ax.text(j,i,f"{val*1000:+.1f}",ha="center",va="center",fontsize=9,
                    color="white" if abs(val*1000)>.55*bound else "#162338")
        ax.set_xticks(range(9),[f"{u:.1f}" for u in x.mean(axis=0)])
        ax.set_yticks(range(9),[f"{u:.1f}" for u in y.mean(axis=1)])
        ax.set(xlabel="X, мм   ·   передняя сторона",ylabel="Y, мм")
        ax.set_title(title,weight="bold")
    fig.colorbar(im,ax=axes,shrink=.75,label="мкм")
    fig.suptitle("100 °C минус холодная карта    /    Изменение высоты в мкм",fontsize=17)
    fig.savefig(d/"thermal-shape.png",dpi=165,bbox_inches="tight")
    plt.close(fig)
(d/f"{stem}.html").write_text(template.replace("__CLEAN__",json.dumps(clean)).replace("__ROWS__",json.dumps(data.round(6).tolist(),allow_nan=False)),encoding="utf8")

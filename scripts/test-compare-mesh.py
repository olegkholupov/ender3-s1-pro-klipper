# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline regression: serpentine order, median, offsets and missing taps."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np

def run(d,*args):
    return subprocess.run([sys.executable,str(Path(__file__).with_name("compare-mesh.py")),str(d),*args],
                          capture_output=True,text=True)

with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    y,x=np.mgrid[0:9,0:9]
    z=(x*x-y)*.001
    for csv,log,base,noise in [("points","cold",z,[0]),("triple","median",z+.02,[.05,0,-.01])]:
        a=np.array([np.stack([25+20.62*x,33+18.37*y,base+n],axis=-1) for n in noise]).transpose(1,2,0,3)
        a[1::2]=a[1::2,::-1]
        p=np.c_[np.arange(1,81*len(noise)+1),a.reshape(-1,3)]
        np.savetxt(d/(csv+".csv"),p,header="order,x,y,z",delimiter=",")
        (d/(log+".txt")).write_text("MESH "+json.dumps(dict(probed_matrix=base.tolist())),encoding="ascii")
    proc=run(d)
    assert proc.returncode==0,proc.stderr
    m=json.loads((d/"comparison.json").read_text())
    assert abs(m["delta"]["mean"]-.02)<1e-8 and m["centered_rms"]<1e-8
    assert abs(m["span_median"]-.06)<1e-8 and m["span_over_025"]==81
    assert m["residual_corr"]>.999999
    clean=p.copy()
    clean[:,3]-=.03
    np.savetxt(d/"clean.csv",clean,header="order,x,y,z",delimiter=",")
    (d/"clean.txt").write_text("MESH "+json.dumps(dict(probed_matrix=(base-.03).tolist())),encoding="ascii")
    proc=run(d,"--clean")
    assert proc.returncode==0,proc.stderr
    m=json.loads((d/"cleaning.json").read_text())
    assert abs(m["delta"]["mean"]+.03)<1e-8 and m["centered_rms"]<1e-8
    assert abs(m["before_span_median"]-.06)<1e-8
    assert np.loadtxt(d/"cleaning.csv",delimiter=",",skiprows=1).shape==(81,14)
    assert "__CLEAN__" not in (d/"cleaning.html").read_text(encoding="utf8")
    hot=clean.copy()
    hot[:,3]+=.04+.0002*hot[:,1]
    np.savetxt(d/"hot.csv",hot,header="order,x,y,z",delimiter=",")
    (d/"hot.txt").write_text("MESH "+json.dumps(dict(probed_matrix=(base+.01+.0002*(25+x*20.62)).tolist())),encoding="ascii")
    proc=run(d,"--hot")
    assert proc.returncode==0,proc.stderr
    m=json.loads((d/"thermal.json").read_text())
    assert abs(m["delta"]["dx"]-.0002*164.96)<1e-8
    assert abs(m["delta"]["mean"]-(.04+.0002*107.48))<1e-8
    assert m["shape_delta"]["rms"]<1e-8
    assert np.loadtxt(d/"thermal.csv",delimiter=",",skiprows=1).shape==(81,16)
    assert "modes.push" in (d/"thermal.html").read_text(encoding="utf8")
    np.savetxt(d/"triple.csv",p[:-1],header="order,x,y,z",delimiter=",")
    assert "Incomplete series" in run(d).stderr
    p[1,3]+=.02
    np.savetxt(d/"triple.csv",p,header="order,x,y,z",delimiter=",")
    assert "Mismatch with Klipper" in run(d).stderr
    print("OK")

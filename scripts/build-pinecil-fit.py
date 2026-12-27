# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Build and validate the Pinecil R04 fit test on plate 3 offline."""
from pathlib import Path
import tempfile, os, re, subprocess, zipfile, json
from xml.etree import ElementTree as ET

import hashlib, math, shutil

if not __debug__:
    raise RuntimeError("Run without -O")
src = Path(__file__).resolve().parents[1]/"orca/d11/pinecil-r04/Pinecil-R04-D11.3mf"
dest = src.parent/"fit"
dest.mkdir(exist_ok=True)
job = "pinecil_r04_fit"
exe = Path(os.environ["ProgramFiles"])/"OrcaSlicer/orca-slicer.exe"
with tempfile.TemporaryDirectory() as tmp:
    w = Path(tmp)
    project = w/"Pinecil-R04-Fit-D11.3mf"
    # Preserve the three plates and match the production pair's flow cap.
    with zipfile.ZipFile(src) as source, zipfile.ZipFile(project,"w",zipfile.ZIP_DEFLATED) as out:
        for name in source.namelist():
            data=source.read(name)
            if name=="Metadata/project_settings.config":
                cfg=json.loads(data)
                cfg["filament_max_volumetric_speed"]=["7.5"]
                data=json.dumps(cfg,indent=2)
            out.writestr(name,data)
    with zipfile.ZipFile(project) as archive:
        assert archive.testzip() is None
        root = ET.fromstring(archive.read("Metadata/model_settings.config"))
        ids = {x.find("metadata[@key='object_id']").get("value")
               for x in root.findall("plate")[2].findall("model_instance")}
        assert ids == {"6", "8"}
        d=json.loads(archive.read("Metadata/project_settings.config"))
        assert d["curr_bed_type"]=="Textured PEI Plate" and d["filament_type"]==["ABS"]
        for key in ["nozzle_temperature","nozzle_temperature_initial_layer","textured_plate_temp","textured_plate_temp_initial_layer"]:
            assert d[key]==(["240"] if key.startswith("nozzle") else ["100"])
        assert d["filament_flow_ratio"]==["1"] and d["print_sequence"]=="by layer"
    result = subprocess.run([exe,"--strict","--datadir",w/"data","--outputdir",w,
                             "--slice","3",project],cwd=w,capture_output=True,timeout=140)
    if result.returncode:
        print((result.stdout+result.stderr).decode(errors="replace")[-500:])
        result.check_returncode()
    g = next(w.glob("*.gcode")).read_text().splitlines()
    print([l for l in g if l.startswith(("START_PRINT","; filament used [g]","; estimated printing"))])
    for a in "XY":
        coords = [float(t[1:]) for line in g if line.startswith("G1 ") for t in line.split(";")[0].split() if t.startswith(a)]
        print(a,min(coords),max(coords))

    active=[c for line in g if (c:=line.split(";")[0].strip())]
    print(active[:4],active[-3:],sorted(set(l for l in active[4:-1] if not l.startswith("G1 ")))[:20])
    print([l[:90] for l in g if "printing object" in l][:4])
    assert active[:4]==["START_PRINT MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A AREA=36.5665,88.5668,185.838,141.434 MESH=PROFILE PROFILE=ABS_100_11","G90","G21","M83"]
    assert active[-1]=="END_PRINT" and active.count("M140 S100")==1
    assert {l.split()[3] for l in g if l.startswith("; printing object ")}=={"Fit.stl","Plug.stl"}
    allowed={"G92 E0","M106 S0","SET_VELOCITY_LIMIT ACCEL=250","SET_VELOCITY_LIMIT ACCEL=300","SET_VELOCITY_LIMIT ACCEL=500"}
    x=y=None
    z=f=peak=0
    layers=[set(),set()]
    near=[0,999]
    for line in active[4:-1]:
        if line in allowed:
            continue
        if line=="M140 S100":
            assert z in (.24,.44)
            continue
        assert line.startswith("G1 "),line
        args=line.split()[1:]
        v={t[0]:float(t[1:]) for t in args}
        assert len(args)==len(v) and v.keys()<=set("XYZEF") and all(map(math.isfinite,v.values()))
        X,Y,Z,F,E=[v.get(k,old) for k,old in zip("XYZFE",(x,y,z,f,0))]
        assert (X is None or 36.5665<=X<=185.838) and (Y is None or 88.5668<=Y<=141.434),line
        assert z<=Z<=13.1 and 0<F<=6000 and (abs(E)<=.81 or (E>0 and (X,Y)!=(x,y))),line
        if E>0 and (X,Y)!=(x,y):
            assert None not in (x,y,X,Y) and Z>=.24
            i=int(X>157)
            assert i==int(x>157)
            layers[i].add(Z)
            near[i]=(min if i else max)(near[i],x,X)
            assert math.pi*.875**2*E/math.hypot(X-x,Y-y) <= .64,line
            rate=math.pi*.875**2*E*F/60/math.hypot(X-x,Y-y)
            if rate>peak: peak=rate; worst=(x,y,F,line)
        x,y,z,f=X,Y,Z,F
    print(len(active),[len(s) for s in layers],z,near,peak,worst)
    assert [len(s) for s in layers]==[58,65] and near[1]-near[0]>2 and peak<=8.0
    gfile=next(w.glob("*.gcode"))
    ticket=active[0].replace("START_PRINT","MESH_SELECT JOB="+job+".gcode")
    (dest/"MESH_SELECT.txt").write_text(ticket+"\n",encoding="ascii")
    shutil.copyfile(gfile,dest/(job+".gcode"))
    shutil.copyfile(project,dest/project.name)
    (dest/"SHA256SUMS.txt").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+("../" if p==src else "")+p.name+"\n" for p in (src,dest/project.name,dest/(job+".gcode"),dest/"MESH_SELECT.txt")),encoding="ascii")

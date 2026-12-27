# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Build and validate the combined Pinecil R04 plate offline."""
from pathlib import Path
import tempfile, os, re, subprocess, zipfile, json
from xml.etree import ElementTree as ET

import hashlib, math, shutil

if not __debug__:
    raise RuntimeError("Run without -O")
src = Path(__file__).resolve().parents[1]/"orca/d11/pinecil-r04/Pinecil-R04-D11.3mf"
dest = src.parent/"combined"
dest.mkdir(exist_ok=True)
job = "pinecil_r04_pair"
exe = Path(os.environ["ProgramFiles"])/"OrcaSlicer/orca-slicer.exe"
with tempfile.TemporaryDirectory() as tmp:
    w = Path(tmp)
    project = w/"layout.3mf"
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(project,"w",zipfile.ZIP_DEFLATED) as out:
        for name in z.namelist():
            data = z.read(name)
            if name.startswith(("3D/Objects/Fit.", "3D/Objects/Plug.")) or name.endswith(".png"):
                continue
            if name=="Metadata/filament_sequence.json":
                data=json.dumps({"plate_1":json.loads(data)["plate_1"]})
            if name.endswith(".rels"):
                data=re.sub(r' <Relationship Target="/(?:3D/Objects/(?:Fit|Plug)|Metadata/)[^>]+/>', '', data.decode())
            if name=="Metadata/project_settings.config":
                settings=json.loads(data)
                # Allow for coordinate rounding on very short gyroid segments.
                settings["filament_max_volumetric_speed"]=["7.5"]
                settings["filename_format"]=job+".gcode"
                data=json.dumps(settings,indent=2)
            if name=="Metadata/model_settings.config":
                root = ET.fromstring(data)
                first,second,third = root.findall("plate")
                obj = second.find("model_instance")
                second.remove(obj)
                first.append(obj)
                for child in [second,third,*root.findall("object")[2:]]:
                    root.remove(child)
                for field in first.findall("metadata"):
                    if field.get("key")=="plater_name":
                        field.set("value","Pinecil R04 Tray + Lid")
                    if field.get("value","").endswith(".png"):
                        first.remove(field)
                data = ET.tostring(root, encoding="utf-8")
            if name=="3D/3dmodel.model":
                data = data.decode()
                data = re.sub(r'<object id="[68]".*?</object>|<item objectid="[68]"[^>]+/>|<metadata name="Thumbnail_[^"]+">.*?</metadata>', '', data, flags=re.S)
                for obj,y in [(2,64),(4,131)]:
                    pattern = f'(<item objectid="{obj}" [^>]+transform=")[^"]+ ([-.0-9]+)"'
                    data,n = re.subn(pattern,rf'\g<1>0 1 0 -1 0 0 0 0 1 115 {y} \2"',data)
                    assert n==1
            out.writestr(name,data)
    # Re-export to let Orca rebuild plate metadata.
    r=subprocess.run([exe,"--strict","--datadir",w/"data","--outputdir",w,
                      "--export-3mf",job+".3mf",project],cwd=w,capture_output=True,timeout=140)
    if r.returncode:
        print((r.stdout+r.stderr).decode(errors="replace")[-500:])
        r.check_returncode()
    project=w/(job+".3mf")
    with zipfile.ZipFile(project) as verify:
        assert verify.testzip() is None
        obj=ET.fromstring(verify.read("Metadata/model_settings.config"))
        assert len(obj.findall("plate"))==1 and len(obj.findall("object"))==2
        assert len(obj.findall("plate/model_instance"))==2
        print([i for i in verify.namelist() if i.endswith(".png")])
    result = subprocess.run([exe,"--strict","--datadir",w/"data","--outputdir",w,
                             "--slice","0",project],cwd=w,capture_output=True,timeout=140)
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
    assert active[:4]==["START_PRINT MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A AREA=9.43,37.58,220.57,159.57 MESH=PROFILE PROFILE=ABS_100_11","G90","G21","M83"]
    assert active[-1]=="END_PRINT" and active.count("M140 S100")==1
    assert {l.split()[3] for l in g if l.startswith("; printing object ")}=={"Tray.stl","Lid.stl"}
    with zipfile.ZipFile(project) as verify:
        d=json.loads(verify.read("Metadata/project_settings.config"))
        for k in ("machine_start_gcode","machine_end_gcode","nozzle_temperature","nozzle_temperature_initial_layer",
                  "textured_plate_temp","textured_plate_temp_initial_layer","filament_flow_ratio","printable_area",
                  "layer_height","initial_layer_print_height","wall_loops","brim_type","brim_width","enable_support",
                  "sparse_infill_density","sparse_infill_pattern","print_sequence","filament_max_volumetric_speed"):
            assert d[k]==settings[k],(k,d[k],settings[k])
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
        assert (X is None or 9.43<=X<=220.57) and (Y is None or 37.58<=Y<=159.57),line
        assert z<=Z<=21 and 0<F<=6000 and (abs(E)<=.81 or (E>0 and (X,Y)!=(x,y))),line
        if E>0 and (X,Y)!=(x,y):
            assert None not in (x,y,X,Y) and Z>=.24
            i=int(Y>96)
            assert i==int(y>96)
            layers[i].add(Z)
            near[i]=(min if i else max)(near[i],y,Y)
            assert math.pi*.875**2*E/math.hypot(X-x,Y-y) <= .64,line
            rate=math.pi*.875**2*E*F/60/math.hypot(X-x,Y-y)
            if rate>peak: peak=rate; worst=(x,y,F,line)
        x,y,z,f=X,Y,Z,F
    print(len(active),[len(s) for s in layers],z,near,peak,worst)
    assert [len(s) for s in layers]==[103,58] and near[1]-near[0]>2 and peak<=8.0
    gfile=next(w.glob("*.gcode"))
    ticket=active[0].replace("START_PRINT","MESH_SELECT JOB="+job+".gcode")
    (dest/"MESH_SELECT.txt").write_text(ticket+"\n",encoding="ascii")
    for path in (project,gfile):
        shutil.copyfile(path,dest/(job+path.suffix))
    (dest/"SHA256SUMS.txt").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n" for p in (dest/(job+".3mf"),dest/(job+".gcode"),dest/"MESH_SELECT.txt")),encoding="ascii")

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Build standalone D11 presets and verify the three Pinecil plates in OrcaSlicer."""
import importlib
import json
import math
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run with assertions enabled")

base = importlib.import_module("export-orca")
base.OUT = base.OUT / "pinecil-r04"
base.OUT.mkdir(exist_ok=True)
base.NAME += " ABS_100_11"
src = base.ROOT.parent / "kompas3d-mpc/outputs/Pinecil-R04/Pinecil-R04-ABS-SonicPad.3mf"
base.machine.update(machine_start_gcode=base.START.replace("MESH=ASK","MESH=PROFILE PROFILE=ABS_100_11"),
                    emit_machine_limits_to_gcode="0")
base.filament.update(filament_colour=["#101010"], enable_pressure_advance=["0"],
                     overhang_fan_speed=["0"], internal_bridge_fan_speed=["0"])
base.process.update(initial_layer_print_height="0.24", wall_loops="4", brim_type="brim_ears",
                    brim_width="4", sparse_infill_pattern="gyroid", sparse_infill_density="12%",
                    top_shell_layers="4", bottom_shell_layers="4", enable_support="0",
                    elefant_foot_compensation="0.15", filename_format="{input_filename_base}_D11.gcode")
presets = [base.profile("machine",base.NAME,base.machine),
           base.profile("process","0.20mm Pinecil R04 D11",base.process),
           base.profile("filament","Black ABS 240-100 Pinecil D11",base.filament)]
with tempfile.TemporaryDirectory() as tmp:
    w = Path(tmp)
    def run(*args):
        p = subprocess.run([base.EXE,"--strict","--datadir",w/"data","--outputdir",w,*args],
                           cwd=w, capture_output=True, timeout=160)
        if p.returncode:
            print((p.stdout+p.stderr).decode(errors="replace")[-600:])
            p.check_returncode()
    run("--load-settings",str(presets[0])+";"+str(presets[1]),"--load-filaments",presets[2],
        "--export-3mf","test.3mf",base.OUT.parent/"coupon.stl")
    project = w/"Pinecil-R04-D11.3mf"
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(project,"w",zipfile.ZIP_DEFLATED) as out:
        key = "Metadata/project_settings.config"
        with zipfile.ZipFile(w/"test.3mf") as clean:
            d = json.loads(clean.read(key))
        for path in presets:
            for k,v in json.loads(path.read_text()).items():
                if k in d and k not in ("name","type","version","inherits","from","compatible_printers"):
                    d[k] = [v] if isinstance(d[k],list) and isinstance(v,str) else v
        for item in z.namelist():
            data = z.read(item)
            if item == key:
                data = json.dumps(d,indent=2)
            if item == "3D/3dmodel.model":
                data = data.decode()
                a = math.radians(50)
                c,s = math.cos(a),math.sin(a)
                rot = f"{c} {s} 0 {-s} {c} 0 0 0 1"
                for old,new in zip(["110 110","374 110","93 -154","168 -154"],
                                   [rot+" 107.5 95",rot+" 371.5 95","1 0 0 0 1 0 0 0 1 98 -149","1 0 0 0 1 0 0 0 1 173 -149"]):
                    token = 'transform="1 0 0 0 1 0 0 0 1 '+old+' '
                    assert data.count(token)==1
                    data = data.replace(token,'transform="'+new+' ')
            out.writestr(item,data)
    run("--slice","0",project)
    files = sorted(w.glob("*.gcode"))
    print([p.name for p in files])
    assert len(files)==3
    tickets = []
    for path, part in zip(files, ["tray","lid","fit"]):
        cmds = [l.split(";")[0].strip() for l in path.read_text(encoding="utf8").splitlines()]
        starts = [l for l in cmds if l.startswith("START_PRINT")]
        print(starts,[l for l in cmds if l][:5],[l for l in cmds if l][-3:])
        assert len(starts)==1 and "BED=100 NOZZLE=240 PLATE=PEI_A" in starts[0]
        assert starts[0].endswith("MESH=PROFILE PROFILE=ABS_100_11")
        bounds = list(map(float,re.search(r"AREA=(\S+)",starts[0])[1].split(",")))
        assert 5<=bounds[0]<bounds[2]<=210 and 5<=bounds[1]<bounds[3]<=185
        active = [l for l in cmds if l]
        assert active[:4]==[starts[0],"G90","G21","M83"] and active[-1]=="END_PRINT"
        allowed = {"M106 S0","G92 E0","M140 S100","SET_VELOCITY_LIMIT ACCEL=250",
                   "SET_VELOCITY_LIMIT ACCEL=300","SET_VELOCITY_LIMIT ACCEL=500"}
        assert active.count("M140 S100")==1
        for line in active[4:-1]:
            if line in allowed:
                continue
            assert line.startswith("G1 "), line
            for token in line.split()[1:]:
                v = float(token[1:])
                assert token[0] in "XYZEF" and math.isfinite(v)
                if token[0]=="X":
                    assert 5<=v<=210, line
                if token[0]=="Y":
                    assert 5<=v<=185, line
                if token[0]=="Z":
                    assert 0<v<=22, line
        tickets.append(starts[0].replace("START_PRINT",f"MESH_SELECT JOB=pinecil_r04_{part}.gcode"))
        print([l for l in path.read_text(encoding="utf8").splitlines() if l.startswith(("; estimated printing","; filament used [g]","; total layer number"))][:4])
    print({k:d[k] for k in ("wall_loops","brim_type","brim_width","initial_layer_print_height","sparse_infill_density","sparse_infill_pattern","textured_plate_temp","nozzle_temperature","filament_flow_ratio")})
    (base.OUT/"MESH_SELECT.txt").write_text("\n".join(tickets)+"\n", encoding="ascii")
    (base.OUT/project.name).write_bytes(project.read_bytes())
    with zipfile.ZipFile(base.OUT/"D11-Pinecil-presets.zip","w",zipfile.ZIP_DEFLATED) as z:
        for path in presets:
            z.write(path,path.name)

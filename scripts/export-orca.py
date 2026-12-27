# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Build isolated OrcaSlicer profiles and slice a two-layer coupon."""
from pathlib import Path
import json
import os
import re
import sys
import zipfile
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "orca" / "d11"
EXE = Path(os.environ["ProgramFiles"]) / "OrcaSlicer/orca-slicer.exe"
NAME = "Creality Ender-3 S1 Pro 0.4 nozzle - Orange Pi Klipper D11"
START = ("START_PRINT MATERIAL={filament_type[0]} BED={bed_temperature_initial_layer_single} "
         "NOZZLE={first_layer_temperature[0]} PLATE={if curr_bed_type==\"Textured PEI Plate\"}PEI_A{else}INVALID{endif} "
         "AREA={first_layer_print_min[0]},{first_layer_print_min[1]},"
         "{first_layer_print_max[0]},{first_layer_print_max[1]} MESH=ASK")
machine = dict(disable_m73="1", support_multi_bed_types="1", curr_bed_type="Textured PEI Plate", printer_model="Creality Ender-3 S1 Pro", printer_variant="0.4",
               printable_area=["5x5","225x5","225x225","5x225"], printable_height="270",
               nozzle_diameter=["0.4"], gcode_flavor="klipper", use_relative_e_distances="1",
               machine_start_gcode=START, machine_end_gcode="END_PRINT",
               machine_pause_gcode="PAUSE", change_filament_gcode="M600",
               retraction_length=["0.8"], retraction_speed=["30"], z_hop=["0"],
               before_layer_change_gcode="G92 E0", layer_change_gcode="",
               machine_max_acceleration_extruding=["500","500"])
process = dict(accel_to_decel_enable="0", layer_height="0.2", initial_layer_print_height="0.2",
               initial_layer_speed="20", initial_layer_infill_speed="20",
               outer_wall_speed="30", inner_wall_speed="40", top_surface_speed="30",
               travel_speed="100", default_acceleration="500", skirt_loops="0",
               brim_type="no_brim", enable_arc_fitting="0", print_sequence="by layer",
               filename_format="s1_test.gcode")
filament = dict(filament_density=["1.04"], filament_type=["ABS"], filament_diameter=["1.75"],
                nozzle_temperature_initial_layer=["240"], nozzle_temperature=["240"],
                filament_max_volumetric_speed=["8"], filament_flow_ratio=["1"],
                filament_start_gcode=[""], filament_end_gcode=[""],
                fan_min_speed=["0"], fan_max_speed=["0"])
for plate in ("textured_plate",):
    for suffix in ("","_initial_layer"):
        filament[plate+"_temp"+suffix] = ["100"]


def profile(kind, name, data):
    key = dict(machine="printer", process="print", filament="filament")[kind]+"_settings_id"
    obj = {"type":kind, "name":name, "from":"User", "version":"2.5.4.0",
           "is_custom_defined":"1", "inherits":"", "instantiation":"true",
           key:[name] if kind=="filament" else name, **data}
    if kind != "machine":
        obj["compatible_printers"] = [NAME]
    path = OUT / (name+".json")
    path.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf8")
    return path


def coupon(path):
    vertices = [(x,y,z) for z in (0,0.4) for y in (0,20) for x in (0,20)]
    with path.open("w",encoding="ascii") as f:
        print("solid coupon",file=f)
        for a,b,c,d in [(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)]:
            for tri in [(a,b,c),(a,c,d)]:
                print("facet normal 0 0 0\nouter loop",file=f)
                for i in tri:
                    print("vertex",*vertices[i],file=f)
                print("endloop\nendfacet",file=f)
        print("endsolid coupon",file=f)


def validate(commands):
    """Strict contract for this specific two-layer coupon only."""
    first = ("START_PRINT MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A "
             "AREA=103,103,127,127 MESH=ASK")
    if commands[:4] != [first, "G90", "G21", "M83"] or commands[-1:] != ["END_PRINT"]:
        raise ValueError("Check first-layer contract or terminator")
    layers = set()
    clean = commands[:4]
    repeats = 0
    x = y = z = None
    for cmd in commands[4:-1]:
        if cmd == "M140 S100" and layers == {0.2} and not repeats:
            repeats += 1
            continue
        if cmd.startswith("G1 "):
            words = cmd.split()[1:]
            if not all(re.fullmatch(r"[XYZEF]-?(?:\d+(?:\.\d*)?|\.\d+)", w) for w in words):
                raise ValueError(cmd)
            a = {w[0]:float(w[1:]) for w in words}
            if len(a) != len(words) or not (0 < a.get("F",1) <= 6000 and abs(a.get("E",0)) <= 2):
                raise ValueError(cmd)
            x,y,z = a.get("X",x), a.get("Y",y), a.get("Z",z)
            if any(v is not None and not 103 <= v <= 127 for v in (x,y)):
                raise ValueError(cmd)
            if z is not None and z not in (0.2,0.4):
                raise ValueError(cmd)
            if a.get("E",0)>0 and ("X" in a or "Y" in a):
                if None in (x,y,z):
                    raise ValueError(cmd)
                layers.add(z)
        elif cmd not in {"G92 E0","M106 S0","SET_VELOCITY_LIMIT ACCEL=300",
                         "SET_VELOCITY_LIMIT ACCEL=500"}:
            raise ValueError(cmd)
        clean.append(cmd)
    if layers != {0.2,0.4}:
        raise ValueError("Expected two extruded layers")
    return clean + ["END_PRINT"]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if len(sys.argv) != 2:
            raise SystemExit("Pass one exported coupon G-code path")
        src = Path(sys.argv[1])
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.gcode", src.name) or len(src.name) > 96:
            raise ValueError("Use a simple root file name")
        lines = [s for l in src.read_text(encoding="utf-8-sig").splitlines()
                 if (s := l.partition(";")[0].strip())]
        reference = (OUT/"checked.gcode.txt").read_text(encoding="ascii").splitlines()
        if validate(lines) != reference:
            raise ValueError("Toolpath differs from checked coupon")
        print("MESH_SELECT JOB="+src.name, reference[0].split(" ",1)[1])
        sys.exit(0)
    OUT.mkdir(exist_ok=True)
    m = profile("machine",NAME,machine)
    p = profile("process","0.20mm S1 Klipper D11 Test",process)
    f = profile("filament","ABS 240-100 S1 Klipper D11 Test",filament)
    coupon(OUT/"coupon.stl")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run([EXE,"--strict","--datadir",work/"data","--load-settings",str(m)+";"+str(p),
                        "--load-filaments",f,"--outputdir",work,
                        "--export-3mf","coupon.3mf","--export-settings",work/"settings.json",OUT/"coupon.stl"],
                       cwd=work,timeout=90,check=True)
        subprocess.run([EXE,"--datadir",work/"data","--strict","--slice","0","--outputdir",work,work/"coupon.3mf"],cwd=work,timeout=90,check=True)
        with zipfile.ZipFile(work/"coupon.3mf") as archive:
            for n in archive.namelist():
                if n.endswith(".gcode") or any(b in archive.read(n).lower() for b in
                        (b'users/',b'users\\',b'192.168',b'c:/',b'd:/',b'c:\\',b'd:\\')):
                    raise ValueError("Unexpected path or toolpath in 3MF")
        text = (work/"plate_1.gcode").read_text(encoding="utf8")
        commands = [s for line in text.splitlines() if (s := line.partition(";")[0].strip())]
        clean = validate(commands)
        (OUT/"S1-Klipper-Test.3mf").write_bytes((work/"coupon.3mf").read_bytes())
        for name, lines in [("raw",commands),("checked",clean)]:
            (OUT/(name+".gcode.txt")).write_text("\n".join(lines)+"\n",encoding="ascii",newline="\n")
        print(text.splitlines()[1].split(" on ")[0],len(commands),len(clean))
        print("MESH_SELECT JOB=s1_test.gcode",clean[0].split(" ",1)[1])


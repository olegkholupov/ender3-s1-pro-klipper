# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Slice a disposable combined plate only to check XY clearance."""
from pathlib import Path
import tempfile, os, re, subprocess, zipfile, json
from xml.etree import ElementTree as ET

src = Path(__file__).resolve().parents[1]/"orca/d11/pinecil-r04/Pinecil-R04-D11.3mf"
exe = Path(os.environ["ProgramFiles"])/"OrcaSlicer/orca-slicer.exe"
with tempfile.TemporaryDirectory() as tmp:
    w = Path(tmp)
    project = w/"layout.3mf"
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(project,"w",zipfile.ZIP_DEFLATED) as out:
        for name in z.namelist():
            data = z.read(name)
            if name=="Metadata/model_settings.config":
                root = ET.fromstring(data)
                first,second,third = root.findall("plate")
                obj = second.find("model_instance")
                second.remove(obj)
                first.append(obj)
                data = ET.tostring(root, encoding="utf-8")
            if name=="3D/3dmodel.model":
                data = data.decode()
                for obj,y in [(2,64),(4,131)]:
                    pattern = f'(<item objectid="{obj}" [^>]+transform=")[^"]+ ([-.0-9]+)"'
                    data,n = re.subn(pattern,rf'\g<1>0 1 0 -1 0 0 0 0 1 115 {y} \2"',data)
                    assert n==1
            out.writestr(name,data)
    result = subprocess.run([exe,"--strict","--datadir",w/"data","--outputdir",w,
                             "--slice","1",project],cwd=w,capture_output=True,timeout=140)
    if result.returncode:
        print((result.stdout+result.stderr).decode(errors="replace")[-500:])
        result.check_returncode()
    g = next(w.glob("*.gcode")).read_text().splitlines()
    print([l for l in g if l.startswith(("START_PRINT","; filament used [g]","; estimated printing"))])
    for a in "XY":
        coords = [float(t[1:]) for line in g if line.startswith("G1 ") for t in line.split(";")[0].split() if t.startswith(a)]
        print(a,min(coords),max(coords))

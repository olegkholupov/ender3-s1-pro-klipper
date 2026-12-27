# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Generate versioned D11 presets and exercise Orca offline on private copies."""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1] / "orca"
EXE = Path(r"C:\Program Files\OrcaSlicer\orca-slicer.exe")
END = "END_PRINT HEIGHT={max_layer_z}"


def check(source, project):
    target = ROOT / "stage9" / source.name
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf8"))
        # Keep archived IDs and dependencies intact.
        for key in ("name", "printer_settings_id", "filament_settings_id",
                    "print_settings_id", "compatible_printers"):
            if key in data:
                v = data[key]
                data[key] = [s+" Park9" for s in v] if isinstance(v, list) else v+" Park9"
        if "machine_end_gcode" in data:
            data["machine_end_gcode"] = END
        (target / (data["name"]+".json")).write_bytes((json.dumps(data, indent=2)+"\n").encode())
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        m = next(target.glob("Creality*.json"))
        proc = next(target.glob("0.*.json"))
        fil = next(f for f in target.glob("*.json") if f not in (m,proc))
        subprocess.run([EXE, "--strict", "--datadir", w/"data", "--outputdir", w,
                        "--load-settings", str(m)+";"+str(proc), "--load-filaments", fil,
                        "--export-3mf", "presets.3mf", ROOT/"d11/coupon.stl"],
                       cwd=w, timeout=90, check=True, stdout=subprocess.DEVNULL)
        model = w/"presets.3mf"
        if project:
            model = w/"test.3mf"
            key = "Metadata/project_settings.config"
            with zipfile.ZipFile(w/"presets.3mf") as clean:
                settings = clean.read(key)
                assert json.loads(settings)["print_sequence"] == "by layer"
            with zipfile.ZipFile(source/project) as src, zipfile.ZipFile(model, "w", zipfile.ZIP_DEFLATED) as out:
                for name in src.namelist():
                    out.writestr(name, settings if name == key else src.read(name))
        result = subprocess.run([EXE, "--strict", "--datadir", w/"data", "--slice", "0",
                                 "--outputdir", w, model], cwd=w, capture_output=True, timeout=180)
        assert not result.returncode, (result.returncode, result.stdout[-1500:],result.stderr[-500:],[(f.name,f.read_bytes()[-900:]) for f in w.rglob("*.log")])
        files = list(w.glob("*.gcode"))
        assert len(files) == 1
        text = files[0].read_text(encoding="utf8")
        cmds = [line.split(";")[0].strip() for line in text.splitlines()]
        cmds = [c for c in cmds if c]
        heights = list(map(float, re.findall(r"^;Z:\s*([\d.]+)", text, re.M)))
        print(project or "coupon.stl", cmds[0], cmds[-1], len(heights), max(heights, default=None))
        assert cmds[0].startswith("START_PRINT ") and "BED=100" in cmds[0] and "NOZZLE=240" in cmds[0]
        assert ("MESH=PROFILE PROFILE=ABS_100_11" if project else "MESH=ASK") in cmds[0]
        assert [c for c in cmds if c.startswith("END_PRINT")] == [cmds[-1]]
        assert re.fullmatch(r"END_PRINT HEIGHT=[0-9.]+", cmds[-1])
        assert 0 < float(cmds[-1].split("=")[1]) == max(heights) <= 270


if __name__ == "__main__":
    check(ROOT/"d11", None)
    check(ROOT/"d11/pinecil-r04", "combined/pinecil_r04_pair.3mf")

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read the pinned snapshot without connecting to a printer."""
import ast
import hashlib
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import jinja2

root = Path(__file__).resolve().parents[1]
repo = Path(sys.argv[1]).resolve()
rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
if rev != "9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247":
    raise ValueError("Unexpected upstream revision")
sys.path.insert(0, str(repo / "klippy"))
import configfile

snap = root / "backup/sonic-pad/2026-12-22"
manifest = (snap / "SHA256SUMS.txt").read_text().splitlines()
for line in manifest:
    digest, filename = line.split("  ", 1)
    if hashlib.sha256((snap / filename).read_bytes()).hexdigest() != digest.lower():
        raise ValueError(filename)
printer = Mock()
printer.get_start_args.return_value = {"config_file": str(snap / "config/printer.cfg")}
cfg, saved = configfile.ConfigAutoSave(printer).load_main_config()
profile = repo / "config/printer-creality-ender3-s1-2021.cfg"
ref = configfile.ConfigFileReader().build_fileconfig_with_includes(profile.read_text(), str(profile))
env = jinja2.Environment("{%", "%}", "{", "}")
templates = {}
pins = variables = 0
for section in cfg.sections():
    if cfg.has_option(section, "gcode"):
        templates[section] = env.from_string(cfg.get(section, "gcode"))
    for key, value in cfg.items(section):
        if key.startswith("variable_"):
            ast.literal_eval(value)
            variables += 1
        if key.endswith("_pin") or key == "pin":
            target = {"heater_fan my_nozzle_fan": "heater_fan hotend_fan",
                      "filament_switch_sensor filament_sensor": "filament_switch_sensor e0_sensor"}.get(section, section)
            other = ref.get(target, key)
            pins += 1
            if value != other:
                print("Pin difference:", section, key, value, other)
print(rev, "Jinja", jinja2.__version__, "files", len(manifest), "sections", len(cfg.sections()),
      "templates", len(templates), "variables", variables, "pins", pins)
print("Auto-save:", saved.sections())
print("Sections:", ", ".join(cfg.sections()))
for axes in ("xyz", ""):
    state = {"toolhead": {"homed_axes": axes, "axis_maximum": {"y": 230}}}
    code = templates["gcode_macro CANCEL_PRINT"].render(printer=state, action_respond_info=lambda msg: "")
    print("CANCEL", repr(axes), " ".join(code.split()))
x, y = map(float, cfg.get("bed_mesh", "mesh_max").split(","))
for axis, value in (("x", x), ("y", y)):
    nozzle = value - cfg.getfloat("bltouch", axis + "_offset")
    print(axis, nozzle, "limit", cfg.getfloat("stepper_" + axis, "position_max"))


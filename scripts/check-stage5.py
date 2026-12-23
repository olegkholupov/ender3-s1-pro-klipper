# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import configparser
from pathlib import Path
import jinja2

base = Path(__file__).resolve().parent / "klipper"
if not base.is_dir():
    base = base.parent.parent / "klipper"
if not (base / "printer.cfg").is_file():
    raise FileNotFoundError(base)
cfg = configparser.RawConfigParser()
cfg.read(sorted(base.rglob("*.cfg")))
env = jinja2.Environment(variable_start_string="{", variable_end_string="}", undefined=jinja2.StrictUndefined)
state = dict(pause_resume=dict(is_paused=True), toolhead=dict(homed_axes="xyz"),
             idle_timeout=dict(state="Ready"), extruder=dict(can_extrude=True, target=210),
             print_stats=dict(state="paused"))


class Blocked(Exception):
    pass


def reject(reason):
    raise Blocked(reason)


def render(name, **params):
    template = env.from_string(cfg["gcode_macro " + name]["gcode"])
    return template.render(printer=state, params=params, action_raise_error=reject).strip()


def blocked(name, **params):
    try:
        render(name, **params)
    except Blocked:
        return
    raise AssertionError(name)


if "gcode_macro _S_ONE_SETTINGS" in cfg:
    import ast
    settings = {k[9:]: ast.literal_eval(v) for k, v in cfg["gcode_macro _S_ONE_SETTINGS"].items()
                if k.startswith("variable_")}
    state["gcode_macro _S_ONE_SETTINGS"] = settings
    state["gcode_macro PAUSE"] = dict(phase="parked", dry_e=None, job="/job", park=[10, 210, 12],
                                     frame=[10, 210, 12], mesh="", origin=[100, 100, 2],
                                     offset=[0, 0, 0], targets=[210, 60], debt=0.8, park_e=0,
                                     runout=False, change_pending=False, confirmed_e=None, fan=0.3)
    state["virtual_sdcard"] = dict(file_path="/job", is_active=False)
    state["bed_mesh"] = dict(profile_name="")
    state["filament_switch_sensor filament_sensor"] = dict(enabled=True, filament_detected=True)
    state["extruder"]["temperature"] = 210
    state["heater_bed"] = dict(target=60, temperature=60)

    class Position(list):
        x, y, e = 10, 210, 0

    state["gcode_move"] = dict(position=Position([10, 210, 12, 0]),
                               gcode_position=[10, 210, 12, 0], homing_origin=[0, 0, 0, 0])
    resume = render("RESUME")
    assert resume.index("G1 X") < resume.index("RESUME_BASE") < resume.index("_S_ONE_RESET_PAUSE")
    assert render("CANCEL_PRINT").split() == ["TURN_OFF_HEATERS", "M107",
                                              "_S_ONE_RESET_PAUSE", "CANCEL_PRINT_BASE", "_S_ONE_FINISH"]
else:
    assert render("RESUME").startswith("RESUME_BASE")
    assert render("CANCEL_PRINT").split() == ["TURN_OFF_HEATERS", "CANCEL_PRINT_BASE", "M107"]
blocked("RESUME", VELOCITY="-1")
state["extruder"]["can_extrude"] = False
blocked("RESUME")
state["extruder"]["can_extrude"] = True
state["toolhead"]["homed_axes"] = ""
if "gcode_macro _S_ONE_SETTINGS" in cfg:
    locked = render("RESUME")
    assert "locked" in locked and "G1 " not in locked and "RESUME_BASE" not in locked
else:
    blocked("RESUME")
for name in ("G29", "HOME_AND_CENTER"):
    code = render(name)
    assert code.index("G90") < code.index("G28") < code.index("RESTORE_GCODE_STATE")
state["toolhead"]["homed_axes"] = "xyz"
state["pause_resume"]["is_paused"] = False
state["print_stats"]["state"] = "standby"
for mode in ("LOAD", "UNLOAD"):
    command = render(mode + "_FILAMENT").split()
    args = dict(token.split("=") for token in command[1:])
    service = render(command[0], **args)
    if command[0] == "_S_ONE_FILAMENT":
        feed = service.splitlines()[-1].split()
        assert "M109 S210" in service and feed[0] == "_S_ONE_FEED"
        service = render(feed[0], **dict(token.split("=") for token in feed[1:]))
    assert "RESTORE_GCODE_STATE" in service
    blocked(command[0], MODE=mode, SPEED=301, NOZZLE=210)
    blocked(command[0], MODE=mode, SPEED=180, NOZZLE=300)
state["print_stats"]["state"] = "printing"
blocked(command[0], MODE="LOAD", SPEED=180, NOZZLE=210)
blocked("HEAT_BED_AND_NOZZLE", BED=110)
assert "M109" in render("HEAT_BED_AND_NOZZLE")
for key in ("mesh_min", "mesh_max"):
    for axis, pos in zip("xy", cfg["bed_mesh"][key].split(",")):
        step = cfg["stepper_" + axis]
        nozzle = float(pos) - cfg["bltouch"].getfloat(axis + "_offset")
        assert step.getfloat("position_min") <= nozzle <= step.getfloat("position_max")
print("PASS template rendering, rejection paths, mesh bounds")

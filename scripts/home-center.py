# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import datetime
import json
import sys
import time
import urllib.request

def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:7125/printer/" + path,
                                 body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=130) as response:
        return json.load(response)["result"]

def status():
    s = api("objects/query?gcode_move=homing_origin,gcode_position,speed_factor&stepper_enable=steppers&bed_mesh=profile_name&webhooks=state&print_stats=state&toolhead=homed_axes,position&extruder=temperature,target,power&heater_bed=temperature,target,power&configfile=settings&mcu=last_stats")["status"]
    c = s.pop("configfile")["settings"]
    stats = s.pop("mcu")["last_stats"]
    ends = api("query_endstops/status")
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          s, ends, "retransmit/invalid", stats["bytes_retransmit"], stats["bytes_invalid"], flush=True)
    if (s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby"
            or any(s[h]["target"] or s[h]["power"] or s[h]["temperature"] > 40
                   for h in ("extruder","heater_bed"))):
        raise SystemExit("Printer not idle and cold")
    return s, ends, c

state, ends, c = status()
if sys.argv[1:] in (["--home-only"], ["--home-and-raise-clear"]):
    h, p = c["safe_z_home"], c["bltouch"]
    if (state["toolhead"]["homed_axes"] or state["bed_mesh"]["profile_name"]
            or any(ends["stepper_"+a] != "open" for a in "xyz")
            or any(key in c for key in ("homing_override","gcode_macro g28","gcode_macro g1"))
            or h["home_xy_position"] != [145,155] or h["z_hop"] != 10
            or h["z_hop_speed"] != 5 or h["speed"] != 50 or h["move_to_previous"]
            or p["control_pin"] != "PC13" or p["sensor_pin"] != "^PC14"
            or [p[k+"_offset"] for k in "xyz"] != [-30,-40,3.52]
            or state["gcode_move"]["homing_origin"][:3] != [0,0,0]
            or state["gcode_move"]["speed_factor"] != 1):
        raise SystemExit("Check homing conditions")
    for axis, pin, speed in (("x","!PA5",40),("y","!PA6",40),("z","probe:z_virtual_endstop",4)):
        a = c["stepper_"+axis]
        if a["endstop_pin"] != pin or a["homing_speed"] != speed or a["homing_positive_dir"]:
            raise SystemExit("Unexpected axis settings")

    def verify(expected):
        s, switches, _ = status()
        if (s["toolhead"]["homed_axes"] != "xyz" or any(v != "open" for v in switches.values())
                or s["bed_mesh"]["profile_name"] or s["gcode_move"]["speed_factor"] != 1
                or any(abs(v-w)>0.01 for pos in (s["toolhead"]["position"],s["gcode_move"]["gcode_position"])
                       for v,w in zip(pos,expected+[state["toolhead"]["position"][3]]))):
            raise SystemExit("Check position before further motion")

    # Never repeat a motion request automatically.
    print(api("gcode/script", b'{"script":"G28"}'),flush=True)
    time.sleep(3)
    verify([145,155,10])
    if sys.argv[1:] == ['--home-only']:
        sys.exit(0)
    move = "SAVE_GCODE_STATE NAME=s1_raise_center\nG90\nG1 Z100 F300\nG1 X110 Y110 F3000\nM400\nRESTORE_GCODE_STATE NAME=s1_raise_center MOVE=0"
    print(api("gcode/script",json.dumps({"script":move}).encode()),flush=True)
    time.sleep(1)
    verify([110,110,100])

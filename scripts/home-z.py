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
    s = api("objects/query?stepper_enable=steppers&bed_mesh=profile_name&webhooks=state&print_stats=state&toolhead=homed_axes,position&extruder=temperature,target,power&heater_bed=temperature,target,power&configfile=settings&mcu=last_stats")["status"]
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
if sys.argv[1:] == ["--home-z-clear"]:
    h, z, p = c["safe_z_home"], c["stepper_z"], c["bltouch"]
    if (state["toolhead"]["homed_axes"] != "xy" or state["bed_mesh"]["profile_name"]
            or not all(state["stepper_enable"]["steppers"]["stepper_"+a] for a in "xyz")
            or ends != {"stepper_x":"TRIGGERED","stepper_y":"TRIGGERED","stepper_z":"open"}
            or "homing_override" in c or "gcode_macro g28" in c
            or h["home_xy_position"] != [145,155] or h["z_hop"] != 10
            or h["z_hop_speed"] != 5 or h["speed"] != 50 or h["move_to_previous"]
            or z["endstop_pin"] != "probe:z_virtual_endstop" or z["homing_positive_dir"]
            or z["homing_speed"] != 4 or z["second_homing_speed"] != 1
            or z["homing_retract_dist"] != 2 or p["sensor_pin"] != "^PC14"
            or p["control_pin"] != "PC13" or [p[k+"_offset"] for k in "xyz"] != [-30,-40,3.52]):
        raise SystemExit("Unexpected Z homing conditions")
    # One request only. Never retry motion on a lost response.
    print(api("gcode/script", b'{"script":"G28 Z"}'), flush=True)
    time.sleep(3)
    state, ends, c = status()
    head = state["toolhead"]
    if (head["homed_axes"] != "xyz" or any(v != "open" for v in ends.values())
            or any(abs(v-w)>0.01 for v,w in zip(head["position"], [145,155,10]))):
        raise SystemExit("Review Z homing result")

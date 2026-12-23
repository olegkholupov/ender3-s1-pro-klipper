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
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)["result"]

def status():
    s = api("objects/query?webhooks=state&print_stats=state&toolhead=homed_axes,position&extruder=temperature,target,power&heater_bed=temperature,target,power&configfile=settings&mcu=last_stats")["status"]
    c = s.pop("configfile")["settings"]
    stats = s.pop("mcu")["last_stats"]
    ends = api("query_endstops/status")
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          s, ends, "retransmit/invalid", stats["bytes_retransmit"], stats["bytes_invalid"], flush=True)
    if (s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby"
            or any(s[h]["target"] or s[h]["power"] or s[h]["temperature"] > 40
                   for h in ("extruder","heater_bed"))):
        raise SystemExit("Printer not idle and cold")
    return s["toolhead"], ends, c

head, ends, c = status()
if sys.argv[1:] == ["--home-xy-clear"]:
    if (head["homed_axes"] or any(ends["stepper_"+a] != "open" for a in "xyz")
            or "homing_override" in c or "gcode_macro g28" in c
            or c["safe_z_home"]["z_hop"] != 10 or c["safe_z_home"]["z_hop_speed"] != 5):
        raise SystemExit("Unexpected initial state")
    for axis, pin, pos in (("x","!PA5",-5), ("y","!PA6",-2)):
        a = c["stepper_"+axis]
        if (a["endstop_pin"] != pin or a["position_endstop"] != pos
                or a["homing_speed"] != 40 or a["homing_positive_dir"]):
            raise SystemExit("Unexpected homing configuration")
    # Never retry automatically: each invocation may lift Z again.
    print(api("gcode/script", b'{"script":"G28 X Y"}'), flush=True)
    time.sleep(2)
    head, ends, c = status()
if sys.argv[1:] in (["--home-xy-clear"], ["--verify-xy"]):
    if head["homed_axes"] != "xy" or ends != {"stepper_x":"TRIGGERED", "stepper_y":"TRIGGERED", "stepper_z":"open"}:
        raise SystemExit("Check homing result and switches")
    # Klipper reports the halt position, including steps after the trigger.
    for index, axis in enumerate(("stepper_x", "stepper_y")):
        a = c[axis]
        step = a["rotation_distance"] / (a["microsteps"] * a["full_steps_per_rotation"])
        delta = head["position"][index] - a["position_endstop"]
        print(axis, "halt offset in microsteps", round(delta/step, 4))
        if not -step-1e-8 <= delta <= 1e-8:
            raise SystemExit("Review halt offset")

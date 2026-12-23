# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import datetime
import json
import sys
import time
import urllib.request

def api(path, data=None):
    req = urllib.request.Request("http://127.0.0.1:7125/printer/" + path,
                                 data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)["result"]

def check():
    s = api("objects/query?webhooks=state&print_stats=state&extruder=temperature,target,power&heater_bed=temperature,target,power&stepper_enable=steppers&toolhead=homed_axes&mcu=last_stats&configfile=settings")["status"]
    c = s["configfile"]["settings"]
    z = c["stepper_z"]
    if (z["rotation_distance"] != 8 or z["endstop_pin"] != "probe:z_virtual_endstop" or
            z["step_pin"] != "PB6" or z["dir_pin"] != "!PB5" or
            "gcode_macro stepper_buzz" in c or s["webhooks"]["state"] != "ready"
            or s["print_stats"]["state"] != "standby" or s["toolhead"]["homed_axes"]
            or any(s["stepper_enable"]["steppers"].values())
            or any(s[h]["target"] or s[h]["power"] or s[h]["temperature"] > 40
                   for h in ("extruder", "heater_bed"))):
        raise SystemExit("Check printer state and Z configuration")
    ends = api("query_endstops/status")
    if any(ends["stepper_" + axis] != "open" for axis in "xyz"):
        raise SystemExit("Endstop not open")
    stats = s["mcu"]["last_stats"]
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          "ready standby unhomed disabled open", s["extruder"], s["heater_bed"],
          "retransmit/invalid", stats["bytes_retransmit"], stats["bytes_invalid"], flush=True)

check()
if sys.argv[1:] == ["--z-clear"]:
    # Never retry a motion request automatically, even on timeout.
    print(api("gcode/script", json.dumps({"script":"STEPPER_BUZZ STEPPER=stepper_z"}).encode()), flush=True)
    time.sleep(10)
    check()

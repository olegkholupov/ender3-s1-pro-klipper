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
import statistics

if sys.argv[1:] == ["--run-cold-10"]:
    head = state["toolhead"]
    p = c["bltouch"]
    if (head["homed_axes"] != "xyz" or state["bed_mesh"]["profile_name"]
            or not all(state["stepper_enable"]["steppers"]["stepper_"+a] for a in "xyz")
            or any(ends["stepper_"+a] != "open" for a in "xyz")
            or any(abs(v-w)>0.01 for v,w in zip(head["position"], [145,155,10]))
            or "gcode_macro probe_accuracy" in c
            or [p[k+"_offset"] for k in "xyz"] != [-30,-40,3.52]
            or p["speed"] != 5 or p["lift_speed"] != 5 or p["sample_retract_dist"] != 2):
        raise SystemExit("Unexpected probing conditions")
    # Never retry automatically after a timeout.
    print(api("gcode/script", b'{"script":"PROBE_ACCURACY SAMPLES=10"}'), flush=True)
    time.sleep(2)
    state, ends, c = status()
samples = api("objects/query?probe_accuracy=samples")["status"]["probe_accuracy"]["samples"]
print("samples",samples)
if len(samples) != 10:
    raise SystemExit("Expected 10 samples")
values = [p[2] for p in samples]
print("min max range mean median sigma", min(values), max(values),
      max(values)-min(values), statistics.mean(values),
      statistics.median(values), statistics.pstdev(values))

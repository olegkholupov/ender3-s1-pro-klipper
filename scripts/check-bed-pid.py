# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
import json
import sys
import time
import urllib.request as u

def api(path, body=None, timeout=4):
    req = u.Request("http://127.0.0.1:7125/printer/" + path,
                    None if body is None else json.dumps(body).encode(),
                    {"Content-Type": "application/json"})
    return json.load(u.urlopen(req, timeout=timeout))["result"]

def read():
    return api("objects/query?webhooks=state&print_stats=state&heater_bed=temperature,target,power&extruder=temperature,target,power&idle_timeout=state&configfile=save_config_pending,save_config_pending_items&gcode_move=position")["status"]

def stop():
    # Use only if normal heater shutdown fails.
    for attempt in range(3):
        try:
            api("emergency_stop", {})
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("Emergency stop unconfirmed")

if sys.argv[1:] != ["--hold-bed-100"]:
    sys.exit("Explicit run flag required")
s = read()
b, e = s["heater_bed"], s["extruder"]
cfg = api("objects/query?configfile=settings")["status"]["configfile"]["settings"]["heater_bed"]
if (s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby"
        or s["idle_timeout"]["state"] not in ("Ready","Idle")
        or s["configfile"]["save_config_pending"] or b["target"] or b["power"]
        or e["target"] or e["power"] or not 10 < b["temperature"] < 100
        or [cfg[k] for k in ("control","max_temp","pid_kp","pid_ki","pid_kd")]
        != ["pid",110,72.965,3.630,366.650]):
    sys.exit("Preflight failed")
pos = s["gcode_move"]["position"]
with open("check.csv","x",newline="") as stream:
    w = csv.writer(stream)
    w.writerow(["seconds","phase","bed_C","target_C","power","nozzle_C","nozzle_target_C","nozzle_power"])
    start = time.monotonic()
    hold = None
    def record(state,t,phase):
        b, e = state["heater_bed"], state["extruder"]
        w.writerow([round(t,3),phase,b["temperature"],b["target"],b["power"],
                    e["temperature"],e["target"],e["power"]])
        stream.flush()
    record(s,0,"before")
    try:
        api("gcode/script",{"script":"M140 S100"})
        while True:
            state = read()
            b, e = state["heater_bed"], state["extruder"]
            t = time.monotonic()-start
            if hold is None and b["temperature"] >= 100:
                hold = t
            record(state,t,"heat" if hold is None else "hold")
            if (state["webhooks"]["state"] != "ready" or b["temperature"] >= 105
                    or b["target"] != 100 or e["target"] or e["power"]
                    or state["gcode_move"]["position"] != pos or (hold is None and t>480)):
                raise RuntimeError("Safety limit")
            if hold is not None and t-hold>=300:
                break
            time.sleep(0.75)
    finally:
        try:
            api("gcode/script",{"script":"M140 S0"})
            for i in range(21):
                state = read()
                record(state,time.monotonic()-start,"cool")
                b = state["heater_bed"]
                if b["target"] or (i>2 and b["power"]):
                    raise RuntimeError("Heating still active")
                time.sleep(0.75)
        except BaseException:
            stop()
            raise
    print("Completed")

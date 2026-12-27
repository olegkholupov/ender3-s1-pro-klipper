# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import concurrent.futures as cf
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
    # Normal G-code can queue behind a blocking PID_CALIBRATE.
    for attempt in range(3):
        try:
            api("emergency_stop", {})
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("Emergency stop unconfirmed")

if sys.argv[1:] != ["--run-bed-100"]:
    sys.exit("Explicit run flag required")
s = read()
b = s["heater_bed"]
e = s["extruder"]
if (s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby"
        or s["idle_timeout"]["state"] not in ("Ready", "Idle")
        or s["configfile"]["save_config_pending"] or b["target"] or b["power"]
        or e["target"] or e["power"] or not 10 < b["temperature"] < 50):
    sys.exit("Preflight failed")
settings = api("objects/query?configfile=settings")["status"]["configfile"]["settings"]
if settings["heater_bed"]["max_temp"] != 110 or settings["heater_bed"]["control"] != "pid":
    sys.exit("Bed configuration changed")
pos = s["gcode_move"]["position"]
with open("bed.csv", "x", newline="") as stream, cf.ThreadPoolExecutor(1) as pool:
    w = csv.writer(stream)
    w.writerow(["seconds","bed_C","target_C","power","nozzle_C","nozzle_target_C","nozzle_power","phase"])
    start = time.monotonic()
    def sample(phase):
        state = read()
        b, e = state["heater_bed"], state["extruder"]
        t = round(time.monotonic()-start, 3)
        w.writerow([t,b["temperature"],b["target"],b["power"],e["temperature"],e["target"],e["power"],phase])
        stream.flush()
        if (b["temperature"] >= 105 or b["target"] > 100 or t > 1800 or e["power"]
                or e["target"] or state["webhooks"]["state"] != "ready"
                or state["gcode_move"]["position"] != pos):
            raise RuntimeError("Safety stop")
        return state
    sample("before")
    job = pool.submit(api, "gcode/script", {"script":"PID_CALIBRATE HEATER=heater_bed TARGET=100"}, 1850)
    try:
        while not job.done():
            sample("tune")
            cf.wait([job],timeout=1)
        print(job.result())
        print(api("gcode/script", {"script":"M140 S0"}))
        for i in range(31):
            s = sample("cool")
            if s["heater_bed"]["target"] or (i > 3 and s["heater_bed"]["power"]):
                raise RuntimeError("Heating still enabled")
            time.sleep(1)
        print(s["configfile"]["save_config_pending_items"].get("heater_bed"))
    except BaseException:
        stop()
        raise

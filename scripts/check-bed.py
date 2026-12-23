# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import csv
import datetime
import json
import statistics
import subprocess
import sys
import time
import urllib.request

def api(path, cmd=None):
    data = json.dumps({"script": cmd}).encode() if cmd else None
    req = urllib.request.Request("http://127.0.0.1:7125/printer/" + path,
                                 data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=4) as response:
        return json.load(response)["result"]

def off():
    for _ in range(3):
        try:
            api("gcode/script", "M140 S0")
            time.sleep(2)
            bed = api("objects/query?heater_bed")["status"]["heater_bed"]
            if bed["target"] == bed["power"] == 0:
                print("OFF verified", bed, flush=True)
                return
        except Exception as exc:
            print("Off check failed", type(exc).__name__, flush=True)
        time.sleep(1)
    raise RuntimeError("Cannot verify bed off")

def sample(stage, target):
    global last_event
    r = api("objects/query?webhooks=state&print_stats=state&heater_bed&extruder=temperature,target,power&toolhead=position&mcu=last_stats")
    s = r["status"]
    b, e, m = s["heater_bed"], s["extruder"], s["mcu"]["last_stats"]
    now = time.monotonic()
    t = b["temperature"]
    row = [datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           round(now-start,2), stage, t, b["target"], b["power"], e["temperature"],
           e["target"], e["power"], m["bytes_retransmit"], m["bytes_invalid"]]
    writer.writerow(row)
    stream.flush()
    if (r["eventtime"] <= last_event or s["webhooks"]["state"] != "ready"
            or s["print_stats"]["state"] != "standby" or e["target"] or e["power"]
            or not 10 < e["temperature"] < 38 or s["toolhead"]["position"] != position
            or b["target"] != target or not 10 < t < (target+4 if target else 65)
            or (not target and b["power"])):
        raise RuntimeError("Unexpected printer state " + str(row))
    last_event = r["eventtime"]
    return now, t

def heat(target):
    phase = time.monotonic()
    print("Setting", target, flush=True)
    api("gcode/script", "M140 S%d" % target)
    reached = None
    stable = []
    tick = 0
    while True:
        time.sleep(1)
        now, t = sample(str(target), target)
        elapsed = now-phase
        if elapsed > 215 or now-start > 430:
            raise RuntimeError("Heating timeout")
        if elapsed >= tick:
            print(target, round(elapsed), t, flush=True)
            tick += 20
        if reached is None and t >= target-0.5:
            reached = now
            print("Within 0.5 from below", round(elapsed,1), t, flush=True)
        if reached and now-reached >= 20:
            stable.append((now, t))
            if now-stable[0][0] >= 60:
                v = [x[1] for x in stable]
                print("Window", target, len(v), min(v), max(v), round(statistics.mean(v),3), flush=True)
                if max(abs(x-target) for x in v) > 2:
                    raise RuntimeError("Unstable temperature")
                return t

if __name__ == "__main__" and sys.argv[1:] == ["--watchdog-off"]:
    time.sleep(460)
    off()
elif __name__ == "__main__" and sys.argv[1:] == ["--cold-bed-test"]:
    s = api("objects/query?configfile=settings&toolhead=position")["status"]
    c = s["configfile"]["settings"]
    position = s["toolhead"]["position"]
    if (c["heater_bed"]["heater_pin"] != "PA7" or c["heater_bed"]["sensor_pin"] != "PC4"
            or "gcode_macro m140" in c or c["heater_bed"]["control"] != "pid"
            or not c["verify_heater heater_bed"]):
        raise SystemExit("Check bed configuration")
    start = time.monotonic()
    last_event = -1
    with open("bed.csv","x",newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("utc elapsed_s phase bed_C bed_target bed_power nozzle_C nozzle_target nozzle_power retransmit invalid".split())
        if sample("start",0)[1] > 32:
            raise SystemExit("Cold start required")
        # Independent local off request if the test process stops unexpectedly.
        guard = subprocess.Popen([sys.executable, __file__, "--watchdog-off"],
                                 start_new_session=True, stdin=subprocess.DEVNULL)
        try:
            heat(40)
            end_temp = heat(60)
        finally:
            off()
            guard.terminate()
            guard.wait()
        cool = time.monotonic()
        while True:
            now, t = sample("cool",0)
            if now-cool >= 120 and t <= end_temp-5:
                print("Cooling confirmed", round(now-cool), t, flush=True)
                break
            if now-cool >= 600:
                raise RuntimeError("Check cooling")
            time.sleep(2)

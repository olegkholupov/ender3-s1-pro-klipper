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

FAN = "heater_fan my_nozzle_fan"

def api(path, cmd=None):
    data = json.dumps({"script": cmd}).encode() if cmd else None
    req = urllib.request.Request("http://127.0.0.1:7125/printer/" + path,
                                 data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=4) as response:
        return json.load(response)["result"]

def off():
    for _ in range(3):
        try:
            api("gcode/script", "M104 S0")
            time.sleep(2)
            h = api("objects/query?extruder=temperature,target,power")["status"]["extruder"]
            if h["target"] == h["power"] == 0:
                print("OFF verified", h, flush=True)
                return
        except Exception as exc:
            print("Off check failed", type(exc).__name__, flush=True)
        time.sleep(1)
    raise RuntimeError("Cannot verify heater off")

def sample(phase, target, age):
    global last_event, last_fan
    r = api("objects/query?webhooks=state&print_stats=state&heater_bed&extruder=temperature,target,power&toolhead=position&mcu=last_stats&heater_fan%20my_nozzle_fan&fan=speed")
    s = r["status"]
    b, e, m = s["heater_bed"], s["extruder"], s["mcu"]["last_stats"]
    now = time.monotonic()
    t, fan = e["temperature"], s[FAN]["speed"]
    row = [datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           round(now-start,2), phase, t, e["target"], e["power"], fan,
           b["temperature"], b["target"], b["power"], s["fan"]["speed"],
           m["bytes_retransmit"], m["bytes_invalid"]]
    writer.writerow(row)
    stream.flush()
    if fan != last_fan:
        print("PC0",row[0], fan, t, flush=True)
        last_fan = fan
    if (r["eventtime"] <= last_event or s["webhooks"]["state"] != "ready"
            or s["print_stats"]["state"] != "standby" or b["target"] or b["power"]
            or not 10 < b["temperature"] < 55 or s["toolhead"]["position"] != position
            or e["target"] != target or not 10 < t < (target+10 if target else 210)
            or (not target and e["power"]) or s["fan"]["speed"]
            or (age > 3 and (target or t > 52) and fan != 1)):
        raise RuntimeError("Unexpected printer state " + str(row))
    last_event = r["eventtime"]
    return now, t, fan

def heat(target):
    phase = time.monotonic()
    print("Setting", target, flush=True)
    api("gcode/script", "M104 S%d" % target)
    reached = None
    window = []
    tick = 0
    while True:
        time.sleep(0.75)
        now, t, fan = sample(str(target),target,time.monotonic()-phase)
        elapsed = now-phase
        if elapsed > 180:
            raise RuntimeError("Heating timeout")
        if elapsed >= tick:
            print(target, round(elapsed,1), t, flush=True)
            tick += 15
        if reached is None and t >= target-0.5:
            reached = now
            print("Threshold",round(elapsed,1),t,flush=True)
        if reached and now-reached >= settle:
            window.append((now,t))
            if now-window[0][0] >= 60:
                v = [x[1] for x in window]
                print("Window",target,len(v),min(v),max(v),statistics.mean(v),flush=True)
                if max(abs(x-target) for x in v)>3:
                    raise RuntimeError("Check thermal regulation")
                return

if __name__ == "__main__" and sys.argv[1:] in (["--off-210"],["--off-390"]):
    time.sleep(int(sys.argv[1].split("-")[-1]))
    off()
elif __name__ == "__main__" and sys.argv[1:] in (["--test-60"],["--fan-confirmed-120-200"],["--settled-120-200"]):
    low = sys.argv[1]=="--test-60"
    settle = 50 if sys.argv[1]=="--settled-120-200" else 20
    s = api("objects/query?configfile=settings&toolhead=position")["status"]
    c = s["configfile"]["settings"]
    position = s["toolhead"]["position"]
    if (c["extruder"]["heater_pin"]!="PA1" or c["extruder"]["sensor_pin"]!="PC5"
            or c[FAN]["pin"]!="PC0" or c[FAN]["heater"]!=["extruder"]
            or c[FAN]["heater_temp"]!=50 or c[FAN]["fan_speed"]!=1
            or "gcode_macro m104" in c or c["extruder"]["control"]!="pid"
            or c["verify_heater extruder"]["check_gain_time"]!=20):
        raise SystemExit("Check heater configuration")
    start = time.monotonic()
    last_event, last_fan = -1, None
    with open("hotend.csv","x",newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("utc elapsed_s phase nozzle_C nozzle_target nozzle_power PC0 bed_C bed_target bed_power PA0 retransmit invalid".split())
        _,initial,fan = sample("start",0,0)
        if settle == 20 and (initial > 50 or fan):
            raise SystemExit("Cold start required")
        if settle == 50 and (initial > 121 or (initial > 50 and fan != 1) or (initial <= 50 and fan)):
            raise SystemExit("Wait for cooling and PC0 off")
        guard = subprocess.Popen([sys.executable,__file__,"--off-210" if low else "--off-390"],
                                 start_new_session=True,stdin=subprocess.DEVNULL)
        try:
            for target in ((60,) if low else (120,200)):
                heat(target)
        finally:
            off()
            guard.terminate()
            guard.wait()
        cool = time.monotonic()
        while True:
            now,t,fan = sample("cool",0,time.monotonic()-cool)
            if t < 50 and fan == 0:
                print("Cooling confirmed",round(now-cool,1),t,flush=True)
                break
            if now-cool > 1200:
                raise RuntimeError("Check cooling")
            time.sleep(1 if t < 60 else 3)

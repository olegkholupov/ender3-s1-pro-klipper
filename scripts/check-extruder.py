# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import datetime
import json
import subprocess
import sys
import time
import urllib.request

FAN = "heater_fan my_nozzle_fan"

def api(path, cmd=None):
    data = json.dumps({"script": cmd}).encode() if cmd else None
    req = urllib.request.Request("http://127.0.0.1:7125/printer/" + path,
                                 data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as response:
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

SENSOR = "filament_switch_sensor filament_sensor"

def snapshot():
    s = api("objects/query?webhooks=state&print_stats=state&toolhead=position&extruder=temperature,target,power,can_extrude&heater_bed=target,power&heater_fan%20my_nozzle_fan&filament_switch_sensor%20filament_sensor&gcode_move=absolute_extrude,speed_factor,extrude_factor")["status"]
    if (s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby"
            or s["heater_bed"]["target"] or s["heater_bed"]["power"]
            or not s[SENSOR]["enabled"] or not s[SENSOR]["filament_detected"]
            or s["gcode_move"]["speed_factor"] != 1 or s["gcode_move"]["extrude_factor"] != 1):
        raise SystemExit("Check printer, filament or overrides")
    return s

def report(s):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          s["extruder"],s["toolhead"],"PC0",s[FAN]["speed"],s[SENSOR],flush=True)

def run(mode, target):
    if mode not in ("--feed-3", "--unload-35") or not 220 <= target <= 260:
        raise SystemExit("Check mode and ABS temperature")
    initial = snapshot()
    report(initial)
    c = api("objects/query?configfile=settings")["status"]["configfile"]["settings"]
    e = c["extruder"]
    if (initial["extruder"]["target"] or initial["extruder"]["power"]
            or e["heater_pin"]!="PA1" or e["step_pin"]!="PB4" or e["dir_pin"]!="PB3"
            or c[FAN]["pin"]!="PC0" or e["sensor_pin"]!="PC5"
            or any("gcode_macro "+cmd in c for cmd in ("m104","g1","m83","m400"))):
        raise SystemExit("Check heater and extruder")
    guard = subprocess.Popen([sys.executable,__file__,"--guard"],start_new_session=True,
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        start = time.monotonic()
        api("gcode/script","M104 S%d" % target)
        stable = None
        tick = 0
        while True:
            time.sleep(1)
            s = snapshot()
            h = s["extruder"]
            elapsed = time.monotonic()-start
            if (h["target"] != target or not 10 < h["temperature"] < target+10
                    or elapsed > 180 or (elapsed>3 and s[FAN]["speed"]!=1)
                    or s["toolhead"]["position"]!=initial["toolhead"]["position"]):
                raise SystemExit("Unexpected thermal or motion state")
            if elapsed >= tick:
                report(s)
                tick += 20
            if h["can_extrude"] and abs(h["temperature"]-target)<=2:
                if stable is None:
                    stable = elapsed
                if elapsed-stable >= 10:
                    break
            else:
                stable = None
        report(s)
        # Relative extrusion only. Do not retry motion if the response is lost.
        move = "G1 E3 F60" if mode == "--feed-3" else "G1 E3 F120\nG1 E-35 F180"
        print(api("gcode/script","SAVE_GCODE_STATE NAME=s1_test_e\nM83\n"+move+
                  "\nM400\nRESTORE_GCODE_STATE NAME=s1_test_e MOVE=0"),flush=True)
        time.sleep(1)
        result = snapshot()
        report(result)
        if (result["toolhead"]["position"][:3]!=initial["toolhead"]["position"][:3]
                or result["gcode_move"]!=initial["gcode_move"]):
            raise SystemExit("Review axis position or extrusion mode")
    finally:
        off()
        guard.terminate()
        guard.wait()

if __name__ == "__main__":
    if sys.argv[1:] == ["--guard"]:
        time.sleep(225)
        off()
    elif len(sys.argv)==3:
        run(sys.argv[1],int(sys.argv[2]))
    else:
        report(snapshot())

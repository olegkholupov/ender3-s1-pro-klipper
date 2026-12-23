# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import datetime, time, urllib.request, json

def api(path, cmd=None):
    data = json.dumps({"script":cmd}).encode() if cmd else None
    req = urllib.request.Request("http://127.0.0.1:7125/printer/"+path,data,{"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=4) as resp:
        return json.load(resp)["result"]

def check():
    s=api("objects/query?webhooks=state&print_stats=state&extruder=target,power,temperature&heater_bed=target,power&probe=name")["status"]
    if s["webhooks"]["state"]!="ready" or s["print_stats"]["state"]!="standby" or s["probe"]["name"]!="bltouch" or s["extruder"]["temperature"]>35 or any(s[h][k] for h in ("extruder","heater_bed") for k in ("power","target")):
        raise RuntimeError("Not idle and cold")

def report(*args):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),*args,flush=True)

check()
initial=api("query_endstops/status")
report(initial)
if initial["stepper_z"]!="open":
    raise SystemExit("Unexpected initial Z")
try:
    api("gcode/script","BLTOUCH_DEBUG COMMAND=pin_down")
    time.sleep(1)
    api("gcode/script","BLTOUCH_DEBUG COMMAND=touch_mode")
    time.sleep(0.6)
    api("gcode/script","QUERY_PROBE")
    if api("objects/query?probe=last_query")["status"]["probe"]["last_query"]:
        raise RuntimeError("Unexpected trigger")
    report("Monitoring Z open")
    start=time.monotonic()
    touched = None
    while time.monotonic()-start < 180 or touched is not None:
        check()
        api("gcode/script","QUERY_PROBE")
        probe=api("objects/query?probe=last_query")["status"]["probe"]["last_query"]
        z=api("query_endstops/status")["stepper_z"]
        if touched is None and (probe or z=="TRIGGERED"):
            touched=time.monotonic()
        if touched is not None:
            elapsed=time.monotonic()-touched
            report(round(elapsed,2),"probe",probe,"Z",z)
            if elapsed>=8:
                break
        time.sleep(0.15)
    else:
        report("Timeout")
finally:
    api("gcode/script","BLTOUCH_DEBUG COMMAND=pin_up")
    time.sleep(1)
    report("pin_up sent",api("query_endstops/status"))

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import datetime
import json
import time
import urllib.request

def api(path, command=None):
    data = json.dumps({"script": command}).encode() if command else None
    req = urllib.request.Request("http://127.0.0.1:7125/printer/" + path,
                                 data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as response:
        return json.load(response)["result"]

def check(expected, first=False):
    path = "objects/query?fan&webhooks=state&print_stats=state&extruder=target,power&heater_bed=target,power&toolhead=homed_axes"
    s = api(path + ("&configfile=settings" if first else ""))["status"]
    if first:
        c = s["configfile"]["settings"]
        if c["fan"]["pin"] != "PA0" or c["fan"]["max_power"] != 1 or any(
                "gcode_macro " + cmd in c for cmd in ("m106", "m107")):
            raise RuntimeError("Unexpected fan configuration")
    if s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby" or any(
            s[h][k] for h in ("extruder", "heater_bed") for k in ("target", "power")):
        raise RuntimeError("Not idle or heater active")
    if abs(s["fan"]["speed"] - expected) > 0.001:
        raise RuntimeError("Unexpected fan speed")
    return s["fan"]

def report(fan):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), fan, flush=True)

report(check(0, True))
try:
    for fraction in (0.30, 0.50, 1.0):
        api("gcode/script", "M106 S%g" % (255 * fraction))
        start = time.monotonic()
        for sec in range(1, 11):
            time.sleep(max(0, start + sec - time.monotonic()))
            fan = check(fraction)
            if sec in (1, 10):
                report(fan)
finally:
    api("gcode/script", "M107")
    time.sleep(1)
    report(check(0))

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
from datetime import datetime, timezone
import json
import time
import sys
from urllib.request import urlopen

url = ("http://127.0.0.1:7125/printer/objects/query?"
       "filament_switch_sensor%20filament_sensor&print_stats=state&webhooks=state"
       "&extruder=temperature,target,power&heater_bed=temperature,target,power")
# Passive sensor checks can run during cooldown with both heaters off.
cooling = sys.argv[1:] == ["--cooling"]
start = time.monotonic()
previous = None
absent = False
while time.monotonic() - start < 600:
    with urlopen(url, timeout=4) as response:
        s = json.load(response)["result"]["status"]
    sensor = s["filament_switch_sensor filament_sensor"]
    if (s["webhooks"]["state"] != "ready" or s["print_stats"]["state"] != "standby"
            or not sensor["enabled"] or any(s[h]["target"] or s[h]["power"]
            or s[h]["temperature"] > (250 if cooling and h == "extruder" else 40) for h in ("extruder","heater_bed"))):
        raise SystemExit("Stopped: check printer state")
    present = sensor["filament_detected"]
    if present != previous:
        print(datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
              "present" if present else "absent", "ready standby enabled",
              s["extruder"]["temperature"], s["heater_bed"]["temperature"], flush=True)
        previous = present
        changed = time.monotonic()
    if time.monotonic() - changed >= 2:
        if not present:
            absent = True
        elif absent:
            print("Stable return", flush=True)
            break
    time.sleep(0.25)
else:
    print("Timeout")

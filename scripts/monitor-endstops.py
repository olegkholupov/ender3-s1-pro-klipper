# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import urllib.request, json, time, datetime

def get(path):
    with urllib.request.urlopen("http://127.0.0.1:7125/printer/"+path,timeout=3) as r:
        return json.load(r)["result"]

last = None
start = time.monotonic()
while time.monotonic()-start < 300:
    s = get("objects/query?webhooks=state&print_stats=state&extruder=target,power&heater_bed=target,power")["status"]
    if s["webhooks"]["state"]!="ready" or s["print_stats"]["state"]!="standby" or any(s[h][k] for h in ("extruder","heater_bed") for k in ("power","target")):
        raise SystemExit("Stopped: printer not idle and cold")
    r = get("query_endstops/status")
    state = tuple(r["stepper_"+a] for a in "xyz")
    if last != state:
        print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),"XYZ",*state,flush=True)
        last = state
    time.sleep(0.2)

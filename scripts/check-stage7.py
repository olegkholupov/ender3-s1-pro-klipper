# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import time
from datetime import datetime, timezone
import urllib.request,json
def get(path):
    with urllib.request.urlopen("http://127.0.0.1:7125/printer/"+path,timeout=4) as response:
        return json.load(response)["result"]
path="objects/query?mcu=last_stats&extruder=temperature,target,power&heater_bed=temperature,target,power&print_stats=state&webhooks=state&toolhead=homed_axes&filament_switch_sensor%20filament_sensor&probe&bltouch"

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

print(now(), flush=True)
start = time.monotonic()
rows = []
heaters = ("extruder", "heater_bed")
for i in range(25):
    time.sleep(max(0, start + 5*i - time.monotonic()))
    reply = get(path)
    r = reply["status"]
    if r["webhooks"]["state"] != "ready" or r["print_stats"]["state"] != "standby":
        raise SystemExit("Stopped: not ready and idle")
    if any(r[h][k] != 0 for h in heaters for k in ("power","target")):
        raise SystemExit("Stopped: heater target or power nonzero")
    s = r["mcu"]["last_stats"]
    f = r["filament_switch_sensor filament_sensor"]
    row = dict(event=reply["eventtime"], axes=r["toolhead"]["homed_axes"],
               enabled=f["enabled"], detected=f["filament_detected"])
    row.update(get("query_endstops/status"))
    row.update({h:r[h]["temperature"] for h in heaters})
    row.update({k:s[k] for k in ("bytes_write","bytes_read","bytes_retransmit","bytes_invalid","srtt")})
    rows.append(row)
print(now(), len(rows), "ready standby, zero targets and power")
for k in rows[0]:
    values = [row[k] for row in rows]
    print(k, "first last min max", repr(values[0]), repr(values[-1]), repr(min(values)), repr(max(values)))
if any(b["bytes_read"] <= a["bytes_read"] or b["event"] <= a["event"] for a,b in zip(rows,rows[1:])):
    raise SystemExit("Check sample freshness and MCU counters")

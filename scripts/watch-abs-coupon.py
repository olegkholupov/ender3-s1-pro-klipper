# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Sample selected Moonraker fields without sending printer commands."""
import csv
import sys
import datetime
import json
from pathlib import Path
import time
import urllib.request

fields = ("webhooks=state&print_stats=state,filament_used&virtual_sdcard=progress"
          "&extruder=temperature,target&heater_bed=temperature,target&bed_mesh=profile_name"
          "&motion_report=live_position&heater_fan%20my_nozzle_fan=speed"
          "&filament_switch_sensor%20filament_sensor=filament_detected")
path = Path(__file__).resolve().parents[1]/"docs/audits/abs-coupon-20261223.csv"
if '--repeat' in sys.argv:
    path = path.with_name('abs-coupon-repeat-20261223.csv')
last = None
with path.open("a",encoding="ascii",newline="") as stream:
    writer = csv.writer(stream)
    if not stream.tell():
        writer.writerow("time state job progress bed bed_target nozzle nozzle_target mesh x y z e used pc15 fan".split())
    for i in range(600):
        with urllib.request.urlopen("http://192.168.37.21/printer/objects/query?"+fields,timeout=6) as r:
            s = json.load(r)["result"]["status"]
        b,e = s["heater_bed"],s["extruder"]
        job = s["print_stats"]["state"]
        row = [datetime.datetime.now().isoformat(timespec="seconds"),s["webhooks"]["state"],job,
               round(s["virtual_sdcard"]["progress"],4),b["temperature"],b["target"],
               e["temperature"],e["target"],s["bed_mesh"]["profile_name"],
               *[round(x,3) for x in s["motion_report"]["live_position"]],
               s["print_stats"]["filament_used"],s["filament_switch_sensor filament_sensor"]["filament_detected"],
               s.get("heater_fan my_nozzle_fan",{}).get("speed")]
        writer.writerow(row)
        stream.flush()
        key = (job,b["target"],e["target"],row[8],row[3]>0.01)
        if key != last or i%12==0:
            print(*row,flush=True)
        last = key
        if job != "printing" or row[1] != "ready":
            break
        time.sleep(2)


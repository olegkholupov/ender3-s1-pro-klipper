# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read only selected Klipper fields. Never send G-code."""
import datetime
import json
import urllib.request

fields = ("webhooks=state&print_stats=state&virtual_sdcard=file_position,file_size,is_active"
          "&pause_resume=is_paused&gcode_macro%20PAUSE=phase,dry_e,debt,origin,park"
          "&toolhead=homed_axes&gcode_move=position&extruder=temperature,target"
          "&heater_bed=temperature,target")
with urllib.request.urlopen("http://192.168.37.21/printer/objects/query?"+fields,timeout=5) as r:
    s = json.load(r)["result"]["status"]
p = s["gcode_macro PAUSE"]
sd = s["virtual_sdcard"]
print(datetime.datetime.now().isoformat(timespec="seconds"),
      s["webhooks"]["state"],s["print_stats"]["state"],p["phase"],
      "paused",s["pause_resume"]["is_paused"],"SD",sd["file_position"],sd["file_size"],
      "active",sd["is_active"],"axes",s["toolhead"]["homed_axes"],
      "XYZE",[round(x,4) for x in s["gcode_move"]["position"]],
      "origin",p["origin"],"debt",p["debt"],"dry_e",p["dry_e"],
      "nozzle",s["extruder"]["temperature"],s["extruder"]["target"],
      "bed",s["heater_bed"]["temperature"],s["heater_bed"]["target"])


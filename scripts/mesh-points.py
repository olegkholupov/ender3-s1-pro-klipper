# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read only the latest cold9x9 series from local Moonraker."""
import csv
import json
import re
import sys
import urllib.request

with urllib.request.urlopen("http://127.0.0.1:7125/server/gcode_store?count=500",timeout=8) as r:
    history=json.load(r)["result"]["gcode_store"]
start=max(i for i,row in enumerate(history) if row["type"]=="command" and
          "BED_MESH_CALIBRATE PROFILE=cold9x9 " in row["message"])
points=[]
for row in history[start+1:]:
    m=re.search(r"probe: at ([-.\d]+),([-.\d]+) bed will contact at z=([-.\d]+)",row["message"])
    if m:
        points.append((len(points)+1,*m.groups()))
if len(points)!=81:
    raise SystemExit("Available samples: %s"%len(points))
w=csv.writer(sys.stdout,lineterminator="\n")
w.writerow(["order","x_mm","y_mm","z_mm"])
w.writerows(points)

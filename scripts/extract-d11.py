# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Extract only numeric D11 data from Moonraker on the printer host."""
import csv
import json
import re
import sys
import urllib.request


def query(path):
    with urllib.request.urlopen("http://127.0.0.1:7125/" + path, timeout=8) as response:
        return json.load(response)["result"]


history = query("server/gcode_store?count=1000")["gcode_store"]
start = max(i for i, item in enumerate(history) if item["type"] == "command"
            and "MESH_CREATE NAME=ABS_100_11 " in item["message"])
points = []
for item in history[start+1:]:
    for match in re.finditer(r"probe: at ([-.\d]+),([-.\d]+) bed will contact at z=([-.\d]+)", item["message"]):
        points.append(tuple(map(float, match.groups())))
profile = query("printer/objects/query?bed_mesh=profiles")["status"]["bed_mesh"]["profiles"]["ABS_100_11"]
rows = profile["points"]
assert len(rows) == 11 and all(len(row) == 11 for row in rows)
out = csv.writer(sys.stdout, lineterminator="\n")
out.writerows(rows)
if len(points) != 363:
    raise SystemExit(f"Unexpected sample count {len(points)}")
out.writerow(["order", "x_mm", "y_mm", "z_mm"])
for order, point in enumerate(points, 1):
    out.writerow([order, *point])

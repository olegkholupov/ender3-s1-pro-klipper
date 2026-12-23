#!/bin/bash
# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
set -eu
date -u
python3 - <<'PY'
import json,urllib.request
def get(path):
 return json.load(urllib.request.urlopen('http://127.0.0.1:7125/'+path,timeout=4))['result']
print(get('printer/info')['software_version'])
r=get('printer/objects/query?mcu&extruder=temperature,target,power&heater_bed=temperature,target,power&toolhead=homed_axes&print_stats=state&bed_mesh=profile_name&webhooks=state&configfile=warnings')['status']
m=r.pop('mcu')
print(r.pop('configfile')['warnings']);print(r)
print({k:m['last_stats'].get(k) for k in ('bytes_write','bytes_read','bytes_retransmit','bytes_invalid')})
PY
systemctl show klipper -p NRestarts -p ActiveEnterTimestamp

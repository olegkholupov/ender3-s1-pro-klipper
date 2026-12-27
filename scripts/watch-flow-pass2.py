# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read only. Monitor the current ABS job without invoking printer commands."""
import csv
import datetime
import json
from pathlib import Path
import time
import urllib.request

URL = "http://192.168.37.21/printer/objects/query?webhooks=state&print_stats=state,filename,filament_used,print_duration,total_duration&virtual_sdcard=progress,file_position&extruder=temperature,target,power&heater_bed=temperature,target,power&bed_mesh=profile_name&toolhead=homed_axes&filament_switch_sensor%20filament_sensor=filament_detected&motion_report=live_position&heater_fan%20my_nozzle_fan=speed&pause_resume=is_paused"
JOB = "abs_black_flow_pass2.gcode"
ROOT = Path(__file__).resolve().parents[1]
gcode = (ROOT / 'orca/flow-pass2' / JOB).read_bytes()
path = ROOT / 'docs/audits' / ('flow2-monitor-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '.csv')
print(path.name, flush=True)
last = None
fail = 0
with path.open('x', newline='', encoding='ascii') as f:
    w = csv.writer(f)
    w.writerow('local state job fraction queued_layer bed bed_target bed_power nozzle nozzle_target nozzle_power mesh x y z used_mm pc15 heatsink print_s total_s'.split())
    while True:
        try:
            with urllib.request.urlopen(URL, timeout=6) as reply:
                s = json.load(reply)['result']['status']
            p, sd = s['print_stats'], s['virtual_sdcard']
            b, e = s['heater_bed'], s['extruder']
            # File position may lead physical motion by several seconds.
            layer = max(0,gcode[:sd['file_position']].count(b' Z')-1)
            if p['filename'] != JOB:
                print('Job changed', flush=True)
                break
            row = [datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                   s['webhooks']['state'],p['state'],round(sd['progress'],6),layer,
                   b['temperature'],b['target'],b['power'],e['temperature'],e['target'],e['power'],
                   s['bed_mesh']['profile_name'], *[round(v,3) for v in s['motion_report']['live_position'][:3]],
                   round(p['filament_used'],2),s['filament_switch_sensor filament_sensor']['filament_detected'],
                   s['heater_fan my_nozzle_fan']['speed'],round(p['print_duration'],1),round(p['total_duration'],1)]
            fail = 0
        except (OSError,ValueError,KeyError,TypeError) as err:
            fail += 1
            if fail in (1,3,10) or fail%60==0:
                print('Read failure',fail,type(err).__name__,flush=True)
            time.sleep(5)
            continue
        w.writerow(row)
        f.flush()
        abnormal = (row[1]!='ready' or row[2]!='printing' or not row[16] or row[11]!='ABS_100'
                    or abs(row[5]-100)>2 or abs(row[8]-240)>5 or row[6]!=100 or row[9]!=240 or row[17]!=1)
        key = (row[1],row[2],abnormal,layer,row[6],row[9],row[16],row[11])
        if key != last:
            print(*row,flush=True)
            last = key
        if row[2] in ('complete','cancelled','error') or row[1]!='ready':
            break
        time.sleep(5)

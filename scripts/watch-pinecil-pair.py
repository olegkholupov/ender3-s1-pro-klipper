# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read only. Monitor the Pinecil R04 pair job."""
import csv, datetime, json, time
from pathlib import Path
import urllib.request as u

url = "http://192.168.37.21/printer/objects/query?webhooks=state&print_stats=state,filename,filament_used,print_duration,total_duration&virtual_sdcard=progress,file_position&extruder=pressure_advance,smooth_time,temperature,target,power&heater_bed=temperature,target,power&bed_mesh=profile_name&toolhead=homed_axes,max_accel&filament_switch_sensor%20filament_sensor=filament_detected,enabled&motion_report=live_position&heater_fan%20my_nozzle_fan=speed&pause_resume=is_paused&configfile=save_config_pending&gcode_move=homing_origin,extrude_factor"
path = Path(__file__).resolve().parents[1]/"docs/audits"/datetime.datetime.now().strftime("pinecil-pair-%Y%m%d-%H%M%S.csv")
print(path.name, flush=True)
last = None
count = 0
with path.open("x", encoding="ascii", newline="") as f:
    w = csv.writer(f)
    w.writerow("local state job position bed target_b bed_power nozzle target_e nozzle_power pa mesh x y z used pc15 fan seconds total".split())
    while True:
        try:
            with u.urlopen(url,timeout=6) as response:
                s=json.load(response)["result"]["status"]
            p=s["print_stats"]
            if p["filename"]!="pinecil_r04_pair.gcode":
                print("Job changed")
                break
            b,e=s["heater_bed"],s["extruder"]
            row=[datetime.datetime.now().astimezone().isoformat(timespec="milliseconds"),s["webhooks"]["state"],p["state"],s["virtual_sdcard"]["file_position"],
                 b["temperature"],b["target"],b["power"],e["temperature"],e["target"],e["power"],e["pressure_advance"],
                 s["bed_mesh"]["profile_name"],*[round(x,3) for x in s["motion_report"]["live_position"][:3]],
                 round(p["filament_used"],3),s["filament_switch_sensor filament_sensor"]["filament_detected"],
                 s["heater_fan my_nozzle_fan"]["speed"],round(p["print_duration"],2),round(p["total_duration"],2)]
        except (OSError,ValueError,KeyError,TypeError) as err:
            print(type(err).__name__,flush=True)
            time.sleep(3)
            continue
        w.writerow(row)
        count += 1
        f.flush()
        key=(row[1],row[2],row[5],row[8],row[10],row[11],row[16],row[4]>103,row[7]>249,row[15]>0,row[8]==240 and row[17]<.99,row[8]==240 and row[11]!="ABS_100_11")
        if key!=last or count % 12 == 0:
            print(*row,flush=True)
            last=key
        if row[2] in ("complete","cancelled","error") or row[1]!="ready":
            break
        time.sleep(5)

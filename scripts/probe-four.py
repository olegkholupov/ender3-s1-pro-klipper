# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import datetime
import json
import statistics
import sys
import time
import urllib.request

POINTS = [(25,33), (190,33), (190,180), (25,180)]

def api(path, cmd=None):
    data = json.dumps({"script":cmd}).encode() if cmd else None
    req = urllib.request.Request("http://127.0.0.1:7125/printer/"+path, data,
                                 {"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=140 if cmd and cmd!="M140 S0" else 12) as response:
        return json.load(response)["result"]

def command(cmd):
    # A timeout must not cause another homing or probe cycle.
    if api("gcode/script",cmd) != "ok":
        raise RuntimeError("Review motion result")
    time.sleep(0.65)

def state(hot=False, restart=False):
    s = api("objects/query?webhooks=state&print_stats=state&heater_bed=temperature,target,power"
            "&extruder=temperature,target,power&toolhead=position,homed_axes&bed_mesh=profile_name"
            "&gcode_move=homing_origin,gcode_position,absolute_coordinates,speed_factor"
            "&heater_fan%20my_nozzle_fan=speed&mcu=last_stats")["status"]
    m = s["mcu"]["last_stats"]
    h, g = s["toolhead"], s["gcode_move"]
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          h["homed_axes"],[round(v,5) for v in h["position"]],
          s["extruder"]["temperature"],s["heater_bed"]["temperature"],
          m["bytes_retransmit"],m["bytes_invalid"],flush=True)
    if (s["webhooks"]["state"]!="ready" or s["print_stats"]["state"]!="standby"
            or s["bed_mesh"]["profile_name"] or (not hot and not restart and s["heater_fan my_nozzle_fan"]["speed"])
            or (hot and (s["heater_bed"]["target"]!=100 or not 97<=s["heater_bed"]["temperature"]<=103))
            or any(s[k]["target"] or s[k]["power"] or not 10<s[k]["temperature"]<=((100 if k=="heater_bed" else 65) if restart else (65 if hot else 40))
                   for k in (("extruder",) if hot else ("extruder","heater_bed")))
            or g["homing_origin"][:3]!=[0,0,0] or not g["absolute_coordinates"]
            or g["speed_factor"]!=1 or any(abs(v-w)>0.01 for v,w in zip(
                h["position"][:3],g["gcode_position"][:3]))):
        raise SystemExit("Check temperature, mesh, motion mode and printer state")
    ends = api("query_endstops/status")
    if any(ends["stepper_"+a]!="open" for a in "xyz"):
        raise SystemExit("Endstop not open")
    return h

def verify(point):
    h = state(hot_mode)
    if (h["homed_axes"]!="xyz" or h["position"][3]!=initial_e
            or any(abs(v-w)>0.01 for v,w in zip(h["position"],point))):
        raise SystemExit("Check XYZ and E")
    return h["position"]

def check_config():
    c = api("objects/query?configfile=settings")["status"]["configfile"]["settings"]
    h,p = c["safe_z_home"], c["bltouch"]
    if (any(k in c for k in ("homing_override","gcode_macro g28","gcode_macro g1","gcode_macro probe_accuracy"))
            or h["home_xy_position"]!=[145,155] or h["z_hop"]!=10 or h["z_hop_speed"]!=5
            or h["speed"]!=50 or h["move_to_previous"]
            or [p[k+"_offset"] for k in "xyz"]!=[-30,-40,3.52]
            or p["control_pin"]!="PC13" or p["sensor_pin"]!="^PC14"
            or not p["stow_on_each_sample"] or p["speed"]!=5 or p["sample_retract_dist"]!=2):
        raise SystemExit("Check probe geometry")
    for axis,pin,speed in (("x","!PA5",40),("y","!PA6",40),("z","probe:z_virtual_endstop",4)):
        a = c["stepper_"+axis]
        if a["endstop_pin"]!=pin or a["homing_positive_dir"] or a["homing_speed"]!=speed:
            raise SystemExit("Check homing configuration")
    for x,y in POINTS:
        for a,v in (("stepper_x",x+30),("stepper_y",y+40)):
            if not c[a]["position_min"]<=v<=c[a]["position_max"]:
                raise SystemExit("Probe point unreachable")

hot_mode = False

def measure():
    global initial_e
    check_config()
    initial = state(hot_mode)
    initial_e = initial["position"][3]
    if sys.argv[1:] not in (["--measure"],["--measure-home-if-needed"]):
        raise SystemExit(0)
    if initial["homed_axes"]=="" and sys.argv[1:] == ["--measure-home-if-needed"]:
        print("G28",flush=True)
        command("G28\nM400")
        verify([145,155,10])
    elif initial["homed_axes"]!="xyz":
        raise SystemExit("XYZ required")
    command("SAVE_GCODE_STATE NAME=s1_four\nG90")
    for x,y in POINTS:
        pos = verify([])
        if pos[2]<10:
            command("G1 Z10 F240\nM400")
        command("G1 X%d Y%d F2400\nM400" % (x+30,y+40))
        pos = verify([x+30,y+40])
        if pos[2]<9.99:
            raise SystemExit("Check clearance")
        if pos[2]>10.01:
            command("G1 Z10 F240\nM400")
        verify([x+30,y+40,10])
        command("PROBE_ACCURACY SAMPLES=3\nM400")
        samples = api("objects/query?probe_accuracy=samples")["status"]["probe_accuracy"]["samples"]
        if len(samples)!=3 or any(abs(v[0]-x)>0.01 or abs(v[1]-y)>0.01 for v in samples):
            raise SystemExit("Check probe output")
        values = [round(v[2],6) for v in samples]
        span = max(values)-min(values)
        print("POINT",x,y,values,"median",statistics.median(values),"span",round(span,6),flush=True)
        pos = verify([x+30,y+40])
        if not 3<pos[2]<9:
            raise SystemExit("Review post-probe Z")
        command("G1 Z10 F240\nM400")
        if span>0.025001:
            raise SystemExit("Review repeatability")
    command("RESTORE_GCODE_STATE NAME=s1_four MOVE=0")
    verify([55,220,10])

if __name__=="__main__" and not any(a.startswith(("--stage82-","--stage83-")) for a in sys.argv[1:]):
    measure()

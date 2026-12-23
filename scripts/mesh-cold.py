# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
# Prepend the shared checks from probe-four.py.
import math
import threading
def sample():
    s=api("objects/query?heater_bed=temperature,target,power&extruder=temperature,target,power&toolhead=position,homed_axes&webhooks=state")["status"]
    b,e=s["heater_bed"],s["extruder"]
    if s["webhooks"]["state"]!="ready" or any(h["target"] or h["power"] or not 10<h["temperature"]<35 for h in (b,e)):
        raise RuntimeError("Check thermal state")
    print("S",datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),b["temperature"],e["temperature"],*[round(v,4) for v in s["toolhead"]["position"]],flush=True)

check_config()
s=api("objects/query?manual_probe&configfile=settings,save_config_pending&bed_mesh=profiles")["status"]
c=s["configfile"]["settings"]
h=state()
initial_e=h["position"][3]
name="cold9x9"
if (s["manual_probe"]["is_active"] or s["configfile"]["save_config_pending"] or h["homed_axes"]
    or name in s["bed_mesh"]["profiles"] or "gcode_macro bed_mesh_calibrate" in c
    or c["bltouch"]["samples"]!=1 or c["bed_mesh"]["horizontal_move_z"]!=5
    or c["bed_mesh"]["speed"]!=60 or c["bed_mesh"]["algorithm"]!="bicubic"):
    raise SystemExit("Check initial conditions")
sample()
if sys.argv[1:]!=["--cold9"]:
    raise SystemExit(0)
command("G28\nM400")
verify([145,155,10])
sample()
def scan():
    try:
        cmd="BED_MESH_CALIBRATE PROFILE=cold9x9 MESH_MIN=25,33 MESH_MAX=190,180 PROBE_COUNT=9,9 ALGORITHM=bicubic ADAPTIVE=0\nM400"
        req=urllib.request.Request("http://127.0.0.1:7125/printer/gcode/script",json.dumps({"script":cmd}).encode(),{"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=900) as r:
            if json.load(r)["result"]!="ok": raise RuntimeError("Check mesh")
        done.append(True)
    finally:
        event.set()
event=threading.Event()
done=[]
threading.Thread(target=scan).start()
while not event.wait(10):
    sample()
if not done: raise SystemExit("Review result, do not repeat automatically")
time.sleep(1)
sample()
s=api("objects/query?bed_mesh=profile_name,mesh_min,mesh_max,probed_matrix&configfile=save_config_pending_items&mcu=last_stats")["status"]
m=s["bed_mesh"]
a=m["probed_matrix"]
assert m["profile_name"]==name and len(a)==9 and all(len(r)==9 and all(math.isfinite(v) for v in r) for r in a)
print("MESH",json.dumps(m))
print("PENDING",list(s["configfile"]["save_config_pending_items"]))
print("MCU",*[s["mcu"]["last_stats"][k] for k in ("bytes_retransmit","bytes_invalid")])

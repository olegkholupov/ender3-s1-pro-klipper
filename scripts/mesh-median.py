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
s=api("objects/query?manual_probe&configfile=settings,save_config_pending_items&bed_mesh=profiles,profile_name&toolhead=position,homed_axes&print_stats=state")["status"]
c=s["configfile"]["settings"]
h=s["toolhead"]
initial_e=h["position"][3]
clean = sys.argv[1:] in (["--clean9"], ["--check-clean9"])
name = "cold9clean" if clean else "cold9median"
allowed = {"bed_mesh cold9x9", "bed_mesh cold9median"} if clean else {"bed_mesh cold9x9"}
if (s["manual_probe"]["is_active"] or s["print_stats"]["state"]!="standby" or h["homed_axes"] not in ("xyz","")
    or set(s["configfile"]["save_config_pending_items"])-allowed
    or s["bed_mesh"]["profile_name"] not in (("cold9median","") if clean else ("cold9x9",""))
    or "gcode_macro bed_mesh_clear" in c
    or name in s["bed_mesh"]["profiles"] or "gcode_macro bed_mesh_calibrate" in c
    or c["bltouch"]["samples"]!=1 or c["bed_mesh"]["horizontal_move_z"]!=5
    or c["bed_mesh"]["speed"]!=60 or c["bed_mesh"]["algorithm"]!="bicubic"):
    raise SystemExit("Check initial conditions")
sample()
if sys.argv[1:] not in (["--median9"],["--clean9"]):
    raise SystemExit(0)
if s["bed_mesh"]["profile_name"]:
    command("BED_MESH_CLEAR")
h=state()
if not h["homed_axes"]:
    print("G28",flush=True)
    command("G28\nM400")
    verify([145,155,10])
elif h["homed_axes"]!="xyz" or h["position"][2]<4.9:
    raise SystemExit("Check homing or clearance")
sample()
def scan():
    try:
        cmd=f"BED_MESH_CALIBRATE PROFILE={name} SAMPLES=3 SAMPLES_RESULT=median SAMPLES_TOLERANCE=0.1 SAMPLES_TOLERANCE_RETRIES=0 MESH_MIN=25,33 MESH_MAX=190,180 PROBE_COUNT=9,9 ALGORITHM=bicubic ADAPTIVE=0\nM400"
        req=urllib.request.Request("http://127.0.0.1:7125/printer/gcode/script",json.dumps({"script":cmd}).encode(),{"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=1500) as r:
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

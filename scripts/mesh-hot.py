# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
# Prepend shared checks from probe-four.py and thermal helpers from stage82.py.
import threading
import math

check_config()
s=api("objects/query?configfile=settings,save_config_pending&manual_probe&bed_mesh=profiles")["status"]
c=s["configfile"]["settings"]
b=c["heater_bed"]
name="hot9clean"
if (s["manual_probe"]["is_active"] or s["configfile"]["save_config_pending"]
    or name in s["bed_mesh"]["profiles"] or b["max_temp"]!=110 or b["control"]!="pid"
    or b["heater_pin"]!="PA7" or b["sensor_pin"]!="PC4"
    or any("gcode_macro "+x in c for x in ("m140","g4","bed_mesh_calibrate"))
    or "TURN_OFF_HEATERS" not in c["idle_timeout"]["gcode"]
    or c["bed_mesh"]["horizontal_move_z"]!=5 or c["bed_mesh"]["speed"]!=60):
    raise SystemExit("Check configuration")
initial_e=state()["position"][3]
pos=verify([145,155,10])
thermal(0)
if sys.argv[1:]!=["--hot9"]:
    raise SystemExit(0)

def stop(*args):
    raise SystemExit("Interrupted")

def scan():
    try:
        cmd="BED_MESH_CALIBRATE PROFILE=hot9clean SAMPLES=3 SAMPLES_RESULT=median SAMPLES_TOLERANCE=0.1 SAMPLES_TOLERANCE_RETRIES=0 MESH_MIN=25,33 MESH_MAX=190,180 PROBE_COUNT=9,9 ALGORITHM=bicubic ADAPTIVE=0\nM400"
        req=urllib.request.Request("http://127.0.0.1:7125/printer/gcode/script",json.dumps({"script":cmd}).encode(),{"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=1400) as response:
            if json.load(response)["result"]=="ok":
                done.append(True)
    finally:
        event.set()

signal.signal(signal.SIGHUP,stop)
signal.signal(signal.SIGTERM,stop)
event=threading.Event()
done=[]
start=pulse=time.monotonic()
hold=None
temps=[]
try:
    command("M140 S100")
    while True:
        t,n,p=thermal(100)
        now=time.monotonic()
        if p!=pos or now-start>1200 or (hold is None and now-start>840):
            raise RuntimeError("Movement or heat timeout")
        if hold is None and t>=100:
            hold=now
            report("REACHED",t,n)
        if hold is not None:
            if not 97<=t<=103:
                raise RuntimeError("Hold limit")
            temps.append(t)
            if now-hold>=300:
                report("HOLD",round(now-hold,2),len(temps),min(temps),max(temps),round(statistics.mean(temps),4))
                break
        if now-pulse>=60:
            report("HEAT",t,n,int(now-hold) if hold else 0)
            command("G4 P100")
            pulse=now
        time.sleep(2 if hold is None else min(2,max(.05,300-(time.monotonic()-hold))))
    hot_mode=True
    verify([145,155,10])
    command("G28\nM400")
    verify([145,155,10])
    report("START",*thermal(100)[:2])
    threading.Thread(target=scan).start()
    while not event.wait(10):
        t,n,p=thermal(100)
        report("M",t,n,*[round(a,4) for a in p])
        if not 97<=t<=103:
            raise RuntimeError("Mesh temperature")
    if not done:
        raise RuntimeError("Review scan result")
    report("END")
finally:
    off()
s=api("objects/query?bed_mesh=profile_name,mesh_min,mesh_max,probed_matrix&configfile=save_config_pending_items&mcu=last_stats&toolhead=position,homed_axes")["status"]
m=s["bed_mesh"]
a=m["probed_matrix"]
assert m["profile_name"]==name and len(a)==9 and all(len(r)==9 and all(math.isfinite(v) for v in r) for r in a)
print("MESH",json.dumps(m))
print("PENDING",list(s["configfile"]["save_config_pending_items"]))
print("MCU",*[s["mcu"]["last_stats"][k] for k in ("bytes_retransmit","bytes_invalid")])
print("FINAL",s["toolhead"])

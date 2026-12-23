# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
# Append to probe-four.py for execution over SSH.
import signal

def report(*args):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),*args,flush=True)

def thermal(target):
    s = api("objects/query?webhooks=state&print_stats=state&heater_bed&extruder=temperature,target,power&toolhead=position")["status"]
    b,e = s["heater_bed"],s["extruder"]
    t = b["temperature"]
    if (s["webhooks"]["state"]!="ready" or s["print_stats"]["state"]!="standby"
        or e["target"] or e["power"] or not 10<e["temperature"]<65
        or b["target"]!=target or not 10<t<104 or (not target and b["power"])):
        raise RuntimeError("Temperature or printer state")
    return t,e["temperature"],s["toolhead"]["position"]

def off():
    for _ in range(5):
        try:
            api("gcode/script","M140 S0")
            time.sleep(1)
            t,n,_ = thermal(0)
            report("OFF verified",t,n)
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError("Check heater shutdown immediately")

def run_hot():
    global hot_mode
    resume = sys.argv[1:] in (["--stage82-resume"],["--stage82-resume-check"])
    check_config()
    c = api("objects/query?configfile=settings")["status"]["configfile"]["settings"]
    b = c["heater_bed"]
    h = state(restart=True) if resume else state()
    if (h["homed_axes"] not in ("xyz","") or h["position"][:3]!=([220,73,10] if resume else [55,220,10])
        or b["max_temp"]!=110 or b["control"]!="pid" or b["heater_pin"]!="PA7"
        or b["sensor_pin"]!="PC4" or any("gcode_macro "+x in c for x in ("m140","g4"))
        or "TURN_OFF_HEATERS" not in c["idle_timeout"]["gcode"]):
        raise SystemExit("Check configuration and clearance")
    t,n,pos = thermal(0)
    report("Preflight",t,n,pos)
    if sys.argv[1:] not in (["--stage82-100"],["--stage82-resume"]):
        return
    def stop(*args):
        raise SystemExit("Interrupted")
    signal.signal(signal.SIGHUP,stop)
    signal.signal(signal.SIGTERM,stop)
    start = pulse = time.monotonic()
    hold = None
    samples = []
    try:
        command("M140 S100")
        while True:
            t,n,p = thermal(100)
            now = time.monotonic()
            if p!=pos or now-start>1800 or (hold is None and now-start>840):
                raise RuntimeError("Unexpected movement or heating timeout")
            if hold is None and t>=100:
                hold=now
                report("Reached",t,n)
            if hold is not None:
                if not 97<=t<=103:
                    raise RuntimeError("Outside hold limits")
                samples.append(t)
                if now-hold>=900:
                    report("Hold complete",round(now-hold,1),len(samples),min(samples),max(samples),round(statistics.mean(samples),3))
                    break
            if now-pulse>=60:
                report("Bed/nozzle",t,n,"hold_s",int(now-hold) if hold else 0)
                command("G4 P100")
                pulse=now
            time.sleep(2)
        hot_mode=True
        sys.argv[1:]=["--measure-home-if-needed"]
        measure()
    finally:
        off()
    end=time.monotonic()
    while True:
        t,n,_=thermal(0)
        report("Cooling",round(time.monotonic()-end),t,n)
        if t<=40 or time.monotonic()-end>3600:
            return
        time.sleep(30)

if __name__=="__main__" and sys.argv[1:] in (["--stage82-100"],["--stage82-check"],["--stage82-resume"],["--stage82-resume-check"]):
    run_hot()

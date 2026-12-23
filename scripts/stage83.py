# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
# Append to probe-four.py. No TESTZ, ACCEPT or SAVE_CONFIG here.
def calibration_status():
    return api("objects/query?manual_probe&extruder=temperature&heater_bed=temperature"
               "&configfile=save_config_pending")["status"]

def prepare_calibration():
    global initial_e
    check_config()
    c = api("objects/query?configfile=settings")["status"]["configfile"]["settings"]
    h = state()
    s = calibration_status()
    initial_e = h["position"][3]
    if ("gcode_macro probe_calibrate" in c or s["manual_probe"]["is_active"]
        or s["configfile"]["save_config_pending"] or h["homed_axes"] not in ("","xyz")
        or h["position"][:3]!=[55,220,10]):
        raise SystemExit("Check initial state")
    print("Predicted probe point and final nozzle XY: 115 115",flush=True)
    if sys.argv[1:]!=["--stage83-start"]:
        return
    if max(s[k]["temperature"] for k in ("extruder","heater_bed"))>29:
        raise SystemExit("Review cooling before movement")
    if not h["homed_axes"]:
        command("G28\nM400")
    verify([145,155,10] if not h["homed_axes"] else [55,220,10])
    if h["homed_axes"]:
        command("G1 X145 Y155 F2400\nM400")
        verify([145,155,10])
    command("PROBE_CALIBRATE\nM400")
    pos = verify([115,115])
    m = calibration_status()["manual_probe"]
    if not m["is_active"] or not 5<pos[2]<12:
        raise SystemExit("Review manual probe before continuing")
    print("Manual probe active. Waiting for paper.",m,flush=True)

if __name__=="__main__" and sys.argv[1:] in (["--stage83-check"],["--stage83-start"]):
    prepare_calibration()

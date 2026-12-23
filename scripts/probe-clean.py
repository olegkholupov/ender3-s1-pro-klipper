# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
# Append to the shared checks in probe-four.py before its main block.
check_config()
s=api("objects/query?configfile=settings,save_config_pending_items&manual_probe&bed_mesh=profile_name&toolhead=position,homed_axes&print_stats=state&webhooks=state&heater_bed&extruder=temperature,target,power")["status"]
c=s["configfile"]["settings"]
h=s["toolhead"]
initial_e=h["position"][3]
if (s["manual_probe"]["is_active"] or s["print_stats"]["state"]!="standby"
    or s["webhooks"]["state"]!="ready" or h["homed_axes"] not in ("","xyz")
    or any(abs(v-w)>.01 for v,w in zip(h["position"],[219.9625,219.9625,5,0]))
    or any("gcode_macro "+cmd in c for cmd in ("probe_calibrate","bed_mesh_clear"))
    or s["bed_mesh"]["profile_name"]!="cold9clean"
    or set(s["configfile"]["save_config_pending_items"])!={"bed_mesh cold9x9","bed_mesh cold9median","bed_mesh cold9clean"}
    or any(s[k]["power"] or s[k]["target"] or not 10<s[k]["temperature"]<35 for k in ("extruder","heater_bed"))):
    raise SystemExit("Check initial conditions")
if sys.argv[1:]!=["--clean-calibrate"]:
    raise SystemExit(0)
command("BED_MESH_CLEAR")
state()
command("G28\nM400")
verify([145,155,10])
command("PROBE_CALIBRATE\nM400")
pos=verify([115,115])
m=api("objects/query?manual_probe")["status"]["manual_probe"]
print(m,flush=True)
if not m["is_active"] or not 5<pos[2]<12 or abs(m["z_position"]-pos[2])>.001:
    raise SystemExit("Review position and manual probe status")

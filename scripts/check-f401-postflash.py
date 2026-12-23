# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import json,urllib.request,time,datetime
def get(path):
 return json.load(urllib.request.urlopen('http://127.0.0.1:7125/printer/'+path,timeout=5))['result']
info=get('info')
print(info['state'],info['software_version'])
if info['state']!='ready':
 print(info['state_message'][:450])
 raise SystemExit(1)
def read():
 return get('objects/query?mcu&heater_bed=temperature,target,power&extruder=temperature,target,power&webhooks=state&print_stats=state&toolhead=homed_axes&motion_report=live_velocity,live_extruder_velocity&configfile=settings,save_config_pending&bed_mesh=profiles')['status']
s=read()
m=s['mcu']
print(m['mcu_version'],m['mcu_build_versions'])
print({k:m['mcu_constants'].get(k) for k in ('MCU','CLOCK_FREQ','SERIAL_BAUD','RESERVE_PINS_serial')})
print(s['configfile']['settings']['bltouch']['z_offset'],s['configfile']['save_config_pending'],list(s['bed_mesh']['profiles']))
print('UTC state print axes V VE bed target power nozzle target power tx rx retransmit invalid srtt')
for i in range(13):
 if i:time.sleep(5)
 s=read()
 t=s['mcu']['last_stats']
 print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),s['webhooks']['state'],s['print_stats']['state'],s['toolhead']['homed_axes'] or '-',*[s['motion_report'][k] for k in ('live_velocity','live_extruder_velocity')],*[s[h][k] for h in ('heater_bed','extruder') for k in ('temperature','target','power')],*[t.get(k) for k in ('bytes_write','bytes_read','bytes_retransmit','bytes_invalid','srtt')])

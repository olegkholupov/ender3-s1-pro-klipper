# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import sys,subprocess,pathlib
pid=int(subprocess.check_output(["systemctl","show","-p","MainPID","--value","moonraker"]))
# PolKit requires a trusted caller for action details.
ssh_pid=int(sys.argv[1])
if pathlib.Path(f'/proc/{ssh_pid}').stat().st_uid != 1000:
    raise SystemExit('Expected klipper SSH process')
def check(proc,action,allowed,unit=None,verb=None):
    path=pathlib.Path(f"/proc/{proc}")
    ticks=(path/"stat").read_text().split()[21]
    args=["pkcheck","--process",f"{proc},{ticks},{path.stat().st_uid}","--action-id","org.freedesktop."+action]
    if unit:
        args+=["--detail","unit",unit,"--detail","verb",verb]
    result=subprocess.run(args,capture_output=True)
    print("moonraker" if proc==pid else "ssh",action,unit,verb,result.returncode)
    if result.returncode not in ([0] if allowed else [1,2]):
        raise SystemExit("Unexpected permission result")
for unit in ("klipper.service","moonraker.service"):
    for verb in ("start","stop","restart"):
        check(pid,"systemd1.manage-units",True,unit,verb)
check(pid,"systemd1.manage-units",False,"ssh.service","restart")
check(pid,"systemd1.manage-units",False,"klipper.service","reload")
for action in ("reboot","power-off","reboot-multiple-sessions","power-off-multiple-sessions"):
    check(pid,"login1."+action,True)
check(ssh_pid,"login1.reboot",False)
check(ssh_pid,"systemd1.manage-units",False,"klipper.service","restart")

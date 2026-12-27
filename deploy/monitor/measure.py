# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read the running systemd service's counters over one idle window."""
import json
from pathlib import Path
import subprocess
import time


def snapshot():
    unit = "s1-monitor.service"
    fields = ("MainPID", "NRestarts", "CPUUsageNSec", "MemoryCurrent", "IOWriteBytes")
    output = subprocess.check_output(["systemctl", "show", unit, "-p", ",".join(fields)], text=True)
    data = dict(line.split("=", 1) for line in output.splitlines())
    status = Path("/proc", data["MainPID"], "status").read_text().splitlines()
    data["rss"] = next(int(line.split()[1])*1024 for line in status if line.startswith("VmRSS:"))
    return {k:int(v) for k,v in data.items()}


start = time.monotonic()
samples = [snapshot()]
for i in range(1, 13):
    time.sleep(max(0, start+5*i-time.monotonic()))
    samples.append(snapshot())
duration = time.monotonic()-start
if len({(s["MainPID"],s["NRestarts"]) for s in samples}) != 1:
    raise RuntimeError("Service restarted during measurement")
cpu = (samples[-1]["CPUUsageNSec"]-samples[0]["CPUUsageNSec"])/1e9
print(json.dumps(dict(seconds=duration, cpu_seconds=cpu, cpu_percent=100*cpu/duration,
                      max_rss=max(s["rss"] for s in samples),
                      max_cgroup=max(s["MemoryCurrent"] for s in samples),
                      write_bytes=samples[-1]["IOWriteBytes"]-samples[0]["IOWriteBytes"],
                      restarts=samples[-1]["NRestarts"])))

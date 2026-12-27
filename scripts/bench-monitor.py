# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Accelerated local I/O benchmark. No sockets or real printer required."""
import io
import json
from pathlib import Path
import platform
import sqlite3
import sys
import tempfile
import time

import psutil

from monitor.s1_monitor import MoonrakerReader, ProtectedCollector, footprint


class Clock:
    elapsed = 0

    def time(self):
        return 1700000000+self.elapsed

    def monotonic(self):
        return self.elapsed


class Fixture:
    def __init__(self, clock, printing):
        self.clock, self.printing = clock, printing

    def open(self, url, timeout):
        t = self.clock.elapsed
        jobs = [dict(job_id="1", start_time=1700000000, filename="test.gcode",
                     status="in_progress")] if self.printing else []
        if "/server/info" in url:
            result = dict(klippy_state="ready")
        elif "/server/history/list" in url:
            result = dict(jobs=jobs)
        else:
            hot = self.printing
            result = {"status":{
                "webhooks":{"state":"ready"},
                "print_stats":dict(state="printing" if hot else "standby",
                                   filename="test.gcode" if hot else "",
                                   print_duration=t, total_duration=t, filament_used=t*.2,
                                   info=dict(current_layer=t//60,total_layer=60)),
                "virtual_sdcard":dict(progress=t/3600,file_position=t*50),
                "motion_report":dict(live_position=[t%210,t%160,t/300,0]),
                "extruder":dict(temperature=240.12 if hot else 24,target=240 if hot else 0,power=.35),
                "heater_bed":dict(temperature=100.15 if hot else 24,target=100 if hot else 0,power=.7),
                "bed_mesh":dict(profile_name="ABS_100_11"),
                "fan":dict(speed=0), "heater_fan my_nozzle_fan":dict(speed=1),
                "filament_switch_sensor filament_sensor":dict(enabled=True,filament_detected=True)}}
        return io.BytesIO(json.dumps(dict(result=result)).encode())


def bench(path, printing):
    clock = Clock()
    reader = MoonrakerReader()
    reader.http = Fixture(clock,printing)
    proc = psutil.Process()
    collector = ProtectedCollector(path,"00000000-0000-0000-0000-000000000001",reader,clock)
    peak = proc.memory_info().rss
    size = 0
    count = 0
    written = proc.io_counters().write_bytes
    start, cpu = time.perf_counter(),time.process_time()
    try:
        while clock.elapsed < 3600:
            dt = collector.poll()
            count += 1
            if count % 10 == 1:
                peak = max(peak,proc.memory_info().rss)
                size = max(size,footprint(path))
            end = clock.elapsed+dt
            if collector.j.pending and collector.monitor.next_commit < end:
                clock.elapsed = collector.monitor.next_commit
                collector.j.flush()
                collector.monitor.next_commit = clock.elapsed+15
            clock.elapsed = end
        collector.j.flush()
        db = collector.j.db
        samples = db.execute("SELECT count(*) FROM samples").fetchone()[0]
        health = db.execute("SELECT count(*) FROM host_health").fetchone()[0]
        assert samples == (1800 if printing else 60) and health == 60
    finally:
        collector.close()
    print(dict(printing=printing, polls=count, samples=samples, health=health,
               seconds=round(time.perf_counter()-start,3), cpu_s=round(time.process_time()-cpu,4),
               rss_peak=peak, peak_bytes=size, db_bytes=footprint(path),
               write_bytes=proc.io_counters().write_bytes-written))


if __name__ == "__main__":
    print(platform.system(),sys.version.split()[0],sqlite3.sqlite_version,psutil.__version__)
    with tempfile.TemporaryDirectory() as tmp:
        for mode in (False,True):
            bench(Path(tmp)/f"{mode}.db",mode)

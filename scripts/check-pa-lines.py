# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Validate the actual output file without sending commands."""
import math
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run without -O")
p = Path(__file__).resolve().parents[1]/"orca/d11/pa-black/abs_black_pa_lines_d11.gcode"
lines = p.read_text(encoding="ascii").splitlines()
assert lines[:5] == ["START_PRINT MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A AREA=53,65,177,165 MESH=PROFILE PROFILE=ABS_100_11",
                     "G90","M83","M107","SET_VELOCITY_LIMIT ACCEL=500"]
assert lines[-3:] == ["M400","SET_PRESSURE_ADVANCE ADVANCE=0.000","END_PRINT"]
assert len(lines)==178
peak = total = 0
for i in range(17):
    a = lines[5+i*10:15+i*10]
    assert a[:2] == ["M400", "SET_PRESSURE_ADVANCE ADVANCE=%.3f"%(i/200)]
    assert a[2:5] == ["G1 X55 Y%d F4800"%(67+6*i),"G1 Z0.2 F240","G1 E0.8 F1800" if i else "G92 E0"]
    assert a[8:] == ["G1 E-0.8 F1800","G1 Z2 F240"]
    x=55
    for cmd,end,speed in zip(a[5:8],(80,150,175),(20,80,20)):
        g,u,v,f = cmd.split()
        assert (g,u,v[0],f)==("G1","X%d"%end,"E","F%d"%(60*speed))
        length=end-x
        total+=float(v[1:])
        section=float(v[1:])*math.pi*1.75**2/4/length
        assert abs(section-0.081416)<0.000002
        peak=max(peak,section*speed)
        x=end
assert peak<8
print("17 lines, 51 segments, peak %.3f mm3/s, deposited %.3f mm"%(peak,total))

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline PA line test for the S1 Pro, stock Sprite and black ABS."""
from pathlib import Path
import math
import hashlib

root = Path(__file__).resolve().parents[1]
folder = root / "orca/d11/pa-black"
folder.mkdir(exist_ok=True)
job = folder / "abs_black_pa_lines_d11.gcode"
start = ("START_PRINT MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A "
         "AREA=53,65,177,165 MESH=PROFILE PROFILE=ABS_100_11")
# Rounded bead cross section, 0.45 mm width and 0.20 mm height.
ratio = (0.20 * (0.45 - 0.20) + math.pi * 0.10**2) / (math.pi * 0.875**2)
commands = [start, "G90", "M83", "M107", "SET_VELOCITY_LIMIT ACCEL=500"]
for i in range(17):
    y = 67 + i * 6
    commands.extend([
        "M400", f"SET_PRESSURE_ADVANCE ADVANCE={i * 0.005:.3f}",
        f"G1 X55 Y{y} F4800", "G1 Z0.2 F240", "G1 E0.8 F1800" if i else "G92 E0",
        f"G1 X80 E{25*ratio:.5f} F1200", f"G1 X150 E{70*ratio:.5f} F4800",
        f"G1 X175 E{25*ratio:.5f} F1200", "G1 E-0.8 F1800", "G1 Z2 F240"
    ])
commands.extend(["M400", "SET_PRESSURE_ADVANCE ADVANCE=0.000", "END_PRINT"])
data = ("\n".join(commands) + "\n").encode("ascii")
job.write_bytes(data)
print(len(commands), hashlib.sha256(data).hexdigest())

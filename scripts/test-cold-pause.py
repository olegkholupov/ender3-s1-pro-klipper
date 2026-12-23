# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline test of the exact virtual SD fixture."""
import importlib
import logging
from pathlib import Path

stand = importlib.import_module("test-print-macros")
p = stand.FakePrinter()
p.state["extruder"].update(target=0,temperature=25,can_extrude=False)
p.state["heater_bed"].update(target=0,temperature=24)
p.state["bed_mesh"]["profile_name"] = ""
path = Path(__file__).resolve().parents[1]/"tests"/"s1_cold_pause.gcode"
p.state["virtual_sdcard"]["file_path"] = "/home/klipper/printer_data/gcodes/"+path.name
for line in path.read_text().splitlines():
    if not line.startswith(";"):
        p.run(line)
    if p.native.is_paused:
        break
assert p.pause["origin"] == [110,110,20]
assert p.pause["park"] == [10,210,30] and p.pause["debt"] == 0
count = len(p.moves)
logging.disable(logging.CRITICAL)
try:
    p.run("RESUME")
except stand.gcode.CommandError as error:
    assert "Cold extrusion protection" in str(error)
else:
    raise AssertionError("Cold resume accepted")
assert p.native.is_paused and p.pause["phase"] == "parked"
p.run("CANCEL_PRINT")
assert not p.native.is_paused and p.pause["phase"] == "idle"
assert p.state["print_stats"]["state"] == "cancelled"
assert len(p.moves) == count and not p.heat_requests
assert all(pos[3] == 20 for pos, speed in p.moves)
print("PASS: cold park, blocked resume, cancel, unchanged E")


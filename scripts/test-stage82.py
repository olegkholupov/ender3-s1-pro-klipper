# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline regression checks. Never contact Moonraker."""
import contextlib
import io
from pathlib import Path
import unittest

class ProbeSafety(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).parent
        ns = {"__name__": "offline"}
        for file in ("probe-four.py", "stage82.py"):
            exec(compile((root / file).read_bytes(), file, "exec"), ns)
        s = self.status = {
            "webhooks": {"state": "ready"}, "print_stats": {"state": "standby"},
            "toolhead": {"position": [55,220,10,0], "homed_axes": "xyz"},
            "mcu": {"last_stats": {"bytes_retransmit": 9, "bytes_invalid": 0}},
            "extruder": {"temperature": 50.01, "target": 0, "power": 0},
            "heater_bed": {"temperature": 100, "target": 100, "power": .4},
            "bed_mesh": {"profile_name": ""},
            "heater_fan my_nozzle_fan": {"speed": 1},
            "gcode_move": {"homing_origin": [0,0,0], "absolute_coordinates": True,
                           "speed_factor": 1, "gcode_position": [55,220,10,0]}}
        ns["api"] = lambda path: ({"stepper_"+a:"open" for a in "xyz"}
                                  if path=="query_endstops/status" else {"status":s})
        self.state = ns["state"]

    def test_hot_fan(self):
        for speed in (0,1):
            self.status["heater_fan my_nozzle_fan"]["speed"] = speed
            self.assertEqual(self.state(hot=True)["homed_axes"], "xyz")
        self.assertRaises(SystemExit, self.state)

    def test_hot_rejections(self):
        for key, field, value in (("extruder","target",1),("extruder","power",.1),
                                  ("heater_bed","temperature",104),("heater_bed","target",0)):
            obj = self.status[key]
            old, obj[field] = obj[field], value
            self.assertRaises(SystemExit, self.state, hot=True)
            obj[field] = old

    def test_cold(self):
        self.status["extruder"]["temperature"] = 35
        self.status["heater_bed"].update(temperature=29,target=0,power=0)
        self.assertRaises(SystemExit, self.state)
        self.status["heater_fan my_nozzle_fan"]["speed"] = 0
        self.assertEqual(self.state()["homed_axes"], "xyz")

if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()

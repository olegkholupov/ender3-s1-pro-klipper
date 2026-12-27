# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Replay a real OrcaSlicer export using the stage 4 memory printer."""
import importlib
import logging
import unittest

cycle = importlib.import_module("test-start-print")
export = importlib.import_module("export-orca")
raw = (export.OUT/"raw.gcode.txt").read_text().splitlines()
checked = (export.OUT/"checked.gcode.txt").read_text().splitlines()


class Integration(unittest.TestCase):
    def test_artifacts(self):
        self.assertEqual(export.validate(raw), checked)
        self.assertEqual(export.validate(checked), checked)
        self.assertEqual(raw.count("M140 S100"), 1)

    def test_rejections(self):
        for command in ["G28", "G29", "M109 S240", "M140 S105", "M82",
                        "BED_MESH_CLEAR", "G1 X128 E1", "START_PRINT", "END_PRINT"]:
            with self.subTest(command=command), self.assertRaises(ValueError):
                export.validate(raw[:10]+[command]+raw[10:])
        self.assertRaises(ValueError, export.validate, ["M104 S240"]+raw)
        self.assertRaises(ValueError, export.validate, raw[:-1])

    def test_without_confirmation(self):
        fixture = cycle.Cycle()
        fixture.setUp()
        with self.assertRaises(cycle.Error):
            fixture.start(checked[0][len("START_PRINT"):], "s1_test.gcode")
        self.assertFalse(fixture.p.moves or fixture.p.heat_requests)

    def replay(self, lines):
        fixture = cycle.Cycle()
        fixture.setUp()
        p = fixture.p
        p.dispatch.register_command("SET_VELOCITY_LIMIT", fixture.emulate)
        def bed(cmd):
            self.assertEqual(p.state["heater_bed"]["target"],cmd.get_float("S"))
        p.dispatch.register_command("M140",bed)
        args = lines[0][len("START_PRINT"):]
        p.run("MESH_SELECT JOB=s1_test.gcode"+args)
        button = next(x for x in p.messages if " USE=ABS_100_11|" in x)
        p.run(button.split("|")[1])
        fixture.start(args, "s1_test.gcode")
        self.assertEqual(fixture.mesh["profile_name"],"ABS_100_11")
        self.assertEqual(p.heat_requests,[240])
        count = len(p.moves)
        for cmd in lines[1:-1]:
            p.run(cmd)
        self.assertFalse(p.motion.get_status(0)["absolute_extrude"])
        path = [pos for pos,speed in p.moves[count:]]
        self.assertTrue(all(103 <= pos[0] <= 127 and 103 <= pos[1] <= 127
                            for pos in path if pos[2] <= .4))
        self.assertEqual({pos[2] for pos in path if pos[2] <= .4},{.2,.4})
        p.run(lines[-1])
        self.assertFalse(fixture.mesh["profile_name"])
        self.assertFalse(p.state["heater_bed"]["target"] or p.state["extruder"]["target"])
        self.assertFalse(fixture.pending)

    def test_raw(self):
        self.replay(raw)

    def test_checked(self):
        self.replay(checked)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)


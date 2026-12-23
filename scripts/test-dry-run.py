# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Exercise the actual virtual SD worker, dispatcher and pause macros in memory."""
import importlib
import io
import logging
import unittest
from types import SimpleNamespace

stand = importlib.import_module("test-print-macros")
from extras.virtual_sdcard import VirtualSD

FILE = stand.ROOT / "tests/s1_dry_run.gcode"
Error = stand.gcode.CommandError


class Cold(stand.FakePrinter):
    def hardware(self, cmd):
        if cmd.get_command() in ("M104", "M109") and cmd.get_float("S") != 0:
            raise AssertionError("Unexpected heat")
        super().hardware(cmd)

    def move(self, pos, speed):
        if pos[3] != 20:
            raise AssertionError("E changed")
        super().move(pos, speed)


class Tests(unittest.TestCase):
    def setUp(self):
        p = self.p = Cold()
        p.state["extruder"].update(target=0,temperature=25,can_extrude=False)
        p.state["heater_bed"].update(target=0,temperature=24)
        p.state["bed_mesh"]["profile_name"] = ""
        p.run("G90\nG1 X145 Y155 Z10")
        p.moves.clear()
        p.dispatch.mutex.test = lambda: False
        p.objects["aio_executor"] = SimpleNamespace(allocate_executor=lambda name: None)
        sd = self.sd = VirtualSD(p.cfg.getsection("virtual_sdcard"))
        p.objects["virtual_sdcard"] = sd
        p.native.handle_connect()
        sd.reactor.NOW = 0
        sd.reactor.pause = sd.reactor.unregister_timer = lambda t: None
        stats = sd.print_stats
        stats.note_start = lambda: p.job("printing")
        stats.note_pause = lambda: p.job("paused")
        stats.note_cancel = lambda: p.job("cancelled")
        stats.note_complete = lambda: p.job("complete")
        stats.note_error = lambda msg: self.fail(msg)
        sd.current_file = io.StringIO(FILE.read_bytes().decode("ascii"))
        sd.current_file.name = "/home/klipper/printer_data/gcodes/"+FILE.name
        sd.file_size = FILE.stat().st_size
        sd.do_resume()

    def park(self):
        self.sd.work_handler(0)
        self.assertEqual(self.p.pause["phase"], "parked")
        self.assertEqual(self.p.pause["dry_e"],20)
        self.assertEqual(self.p.pause["debt"],0)
        self.assertEqual(self.p.pause["park"],[10,210,30])

    def test_roundtrip(self):
        self.park()
        p = self.p
        p.run("PAUSE")
        p.run("RESUME")
        self.assertIsNone(p.pause["dry_e"])
        self.assertEqual([x[:3] for x,v in p.moves], [
            (145,155,20),(110,110,20),(110,110,30),(10,210,30),
            (110,110,30),(110,110,20)])
        self.sd.work_handler(0)
        self.assertTrue(p.native.is_paused)
        self.assertEqual(p.pause["park"],[10,210,30])
        self.assertIsNone(p.pause["dry_e"])
        with self.assertRaisesRegex(Error,"Cold extrusion protection"):
            p.run("RESUME DRY_RUN=1 FILAMENT_READY=1")
        p.run("CANCEL_PRINT")
        self.assertEqual(len(p.moves),8)
        self.assertFalse(p.native.is_paused)
        self.assertIsNone(self.sd.current_file)
        self.assertEqual(p.state["print_stats"]["state"],"cancelled")
        self.assertEqual(p.timer,0)
        self.assertFalse(p.heat_requests)

    def test_unrelated_file(self):
        self.sd.file_position = 142
        self.sd.current_file.name = "/home/klipper/printer_data/gcodes/part.gcode"
        self.assertRaises(Error,self.p.run,"DRY_RUN")
        self.assertFalse(self.p.moves)

    def test_preconditions(self):
        self.sd.file_position = 142
        for key,field,value in [
            ("extruder","target",240),("heater_bed","temperature",50),
            ("toolhead","homed_axes","xy"),(stand.SENSOR,"filament_detected",False),
            ("bed_mesh","profile_name","ABS_100")]:
            obj = self.p.state[key]
            old = obj[field]
            obj[field] = value
            self.assertRaises(Error,self.p.run,"DRY_RUN")
            obj[field] = old
        self.assertFalse(self.p.moves)

    def test_cancel_first(self):
        self.park()
        self.assertRaises(Error,self.p.run,"LOAD_FILAMENT")
        self.p.run("CANCEL_PRINT")
        self.assertIsNone(self.p.pause["dry_e"])
        self.assertEqual(len(self.p.moves),4)

    def test_interlocks(self):
        for fault in ("target","lost","pc15","seek","debt","change","mesh","e"):
            with self.subTest(fault=fault):
                self.setUp()
                self.park()
                p = self.p
                if fault == "target":
                    p.state["heater_bed"]["target"] = 60
                elif fault == "lost":
                    p.state["toolhead"]["homed_axes"] = ""
                elif fault == "pc15":
                    p.state[stand.SENSOR]["filament_detected"] = False
                elif fault == "seek":
                    self.sd.file_position += 1
                elif fault == "debt":
                    p.pause["debt"] = 0.8
                elif fault == "change":
                    p.run("M600")
                elif fault == "mesh":
                    p.state["bed_mesh"]["profile_name"] = "other"
                else:
                    p.pause["park_e"] += 1
                p.run("RESUME FILAMENT_READY=1")
                self.assertEqual(len(p.moves),4)
                self.assertTrue(p.native.is_paused)
                if fault == "lost":
                    self.assertTrue(any("Position lost" in m for m in p.messages))

    def test_filament_message(self):
        p = stand.FakePrinter()
        p.run("PAUSE")
        p.state[stand.SENSOR]["filament_detected"] = False
        p.run("RESUME")
        self.assertTrue(any("Load filament and confirm replacement" in m for m in p.messages))
        self.assertTrue(p.native.is_paused)

    def test_heated_pause_message(self):
        p = stand.FakePrinter()
        p.run("PAUSE")
        p.state["extruder"]["target"] = 0
        with self.assertRaisesRegex(Error,"Restore nozzle to 240.0 C and bed to 100.0 C"):
            p.run("RESUME")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)


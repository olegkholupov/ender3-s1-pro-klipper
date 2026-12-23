# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline integration of the S1 filament macros with Klipper's RunoutHelper."""
import importlib
import logging
import unittest
from types import SimpleNamespace

stand = importlib.import_module("test-print-macros")
from extras.filament_switch_sensor import RunoutHelper

Error = stand.gcode.CommandError
SENSOR = stand.SENSOR


class Tests(unittest.TestCase):
    def setUp(self):
        self.p = stand.FakePrinter()

    def sensor(self):
        p = self.p
        p.objects.pop(SENSOR)
        # Drive callbacks synchronously with a deterministic clock.
        self.clock = SimpleNamespace(now=0.)
        reactor = p.get_reactor()
        reactor.NEVER = float("inf")
        reactor.monotonic = lambda: self.clock.now
        reactor.register_callback = lambda cb: cb(self.clock.now)
        reactor.pause = lambda end: setattr(self.clock, "now", end)
        p.get_reactor = lambda: reactor
        sensor = RunoutHelper(p.cfg.getsection(SENSOR))
        p.objects[SENSOR] = sensor
        sensor._handle_ready()
        sensor.note_filament_present(0, True)
        self.clock.now = 4.
        self.addCleanup(lambda: self.assertLess(sensor.min_event_systime, float("inf")))
        return sensor

    def test_native_pc15(self):
        p = self.p
        sensor = self.sensor()
        sensor.note_filament_present(self.clock.now, False)
        self.assertTrue(p.native.is_paused)
        self.assertTrue(p.pause['change_pending'])
        self.assertTrue(p.pause['runout'])
        self.assertEqual(len(p.moves), 2)
        self.assertEqual(p.heat_requests, [])
        self.assertRaises(Error, p.run, "LOAD_FILAMENT")
        self.assertRaises(Error, p.run, "FILAMENT_CHANGE_DONE")
        p.run("UNLOAD_FILAMENT")
        self.assertEqual(p.heat_requests, [240])
        p.state['idle_timeout']['state'] = "Ready"
        self.clock.now += 4
        sensor.note_filament_present(self.clock.now, True)
        self.assertFalse(p.active)
        self.assertRaises(Error, p.run, "RESUME")
        p.run("LOAD_FILAMENT\nPURGE_FILAMENT LENGTH=10\nFILAMENT_CHANGE_DONE")
        self.assertFalse(p.active)
        self.assertEqual(p.heat_requests, [240]*3)
        self.assertEqual(p.pause['debt'], 0)
        self.assertEqual(p.timer, 300)
        p.run("RESUME")
        self.assertTrue(p.active)
        self.assertEqual(len(p.moves), 9)
        self.assertEqual(p.moves[-1][0], (110,115,2,33))
        self.assertEqual(p.motion.get_status()['gcode_position'].e, 20)
        self.assertIsNone(p.pause['confirmed_e'])

    def test_m600_and_repeated_purge(self):
        p = self.p
        p.run("M600\nM600")
        self.assertEqual(len(p.moves), 3)
        self.assertEqual(p.pause["debt"], .8)
        self.assertRaises(Error, p.run, "RESUME")
        p.run("PURGE_FILAMENT\nFILAMENT_CHANGE_DONE")
        self.assertFalse(p.active)
        p.run("PURGE_FILAMENT LENGTH=1 SPEED=60")
        self.assertRaises(Error, p.run, "RESUME")
        p.run("FILAMENT_CHANGE_DONE\nRESUME")
        self.assertEqual(len(p.moves),7)
        self.assertAlmostEqual(p.moves[-1][0][3],25.2)

    def test_new_runout_invalidates_confirmation(self):
        p = self.p
        sensor = self.sensor()
        p.run("M600\nFILAMENT_CHANGE_DONE")
        sensor.note_filament_present(self.clock.now, False)
        self.assertIsNone(p.pause['confirmed_e'])
        self.assertEqual(len(p.moves),3)
        self.clock.now += 4
        p.state['idle_timeout']['state'] = 'Ready'
        sensor.note_filament_present(self.clock.now, True)
        self.assertRaises(Error,p.run,"RESUME")
        p.run("CANCEL_PRINT")
        self.assertFalse(p.pause['change_pending'])
        self.assertFalse(p.native.is_paused)

    def test_idle_service_modes(self):
        for command, delta, speeds in [('LOAD_FILAMENT',35,[3,2]),('UNLOAD_FILAMENT',-32,[2,3]),
                                       ('PURGE_FILAMENT',5,[2])]:
            for mode in ('G90\nM82','G91\nM83'):
                p = stand.FakePrinter()
                p.job('standby')
                p.state['extruder'].update(temperature=22, target=0, can_extrude=False)
                p.run(mode+"\nG92 E9\nM220 S70\nM221 S95")
                before = p.motion.get_status()
                p.run(command)
                after = p.motion.get_status()
                self.assertEqual(p.heat_requests,[210])
                self.assertEqual([v for _,v in p.moves],speeds)
                self.assertEqual(p.moves[-1][0],(110,115,2,20+delta))
                self.assertEqual(before['gcode_position'][:3], after['gcode_position'][:3])
                self.assertAlmostEqual(before['gcode_position'].e, after['gcode_position'].e, places=9)
                for key in ('absolute_coordinates','absolute_extrude','extrude_factor','speed_factor',
                            'speed'):
                    self.assertEqual(before[key],after[key])

    def test_active_job_and_parameters(self):
        p = self.p
        for cmd in ('LOAD_FILAMENT','UNLOAD_FILAMENT','PURGE_FILAMENT','FILAMENT_CHANGE_DONE'):
            self.assertRaises(Error,p.run,cmd)
        p.job("standby")
        for cmd in ('M600','LOAD_FILAMENT NOZZLE=-1','UNLOAD_FILAMENT NOZZLE=286',
                    'LOAD_FILAMENT SPEED=301','PURGE_FILAMENT LENGTH=0',
                    'PURGE_FILAMENT LENGTH=11','PURGE_FILAMENT LENGTH=nan',
                    'PURGE_FILAMENT SPEED=59','PURGE_FILAMENT NOZZLE=bad'):
            self.assertRaises(Error,p.run,cmd)
        self.assertFalse(p.moves)
        self.assertFalse(p.heat_requests)
        p.run("PURGE_FILAMENT LENGTH=10 SPEED=300 NOZZLE=245")
        self.assertEqual(p.heat_requests,[245])
        self.assertEqual(p.moves,[((110,115,2,30),5)])

    def test_pause_no_automatic_reheat(self):
        p = self.p
        p.run("M600")
        self.assertRaises(Error,p.run,"LOAD_FILAMENT NOZZLE=210")
        p.delay._gcode_timer_event(300.)
        self.assertRaises(Error,p.run,"LOAD_FILAMENT")
        self.assertRaises(Error,p.run,"FILAMENT_CHANGE_DONE")
        self.assertEqual(len(p.moves),3)
        self.assertFalse(p.heat_requests)

    def test_safety_after_wait(self):
        for key, update in [(SENSOR,dict(filament_detected=False)),(SENSOR,dict(enabled=False)),
                            ('extruder',dict(can_extrude=False)),('extruder',dict(temperature=219)),
                            ('extruder',dict(target=0))]:
            p = stand.FakePrinter()
            p.job("standby")
            p.after_wait = lambda: p.state[key].update(update)
            self.assertRaises(Error,p.run,"PURGE_FILAMENT NOZZLE=240")
            self.assertEqual(p.heat_requests,[240])
            self.assertFalse(p.moves)
            self.assertEqual(p.state['extruder']['target'], 0)

    def test_cancel_during_wait(self):
        p = self.p
        p.run("M600")
        p.after_wait = lambda: p.run('CANCEL_PRINT')
        self.assertRaises(Error,p.run,"LOAD_FILAMENT")
        self.assertEqual(len(p.moves),3)
        self.assertFalse(p.native.is_paused)
        self.assertEqual(p.timer,0)

    def test_moved_or_unhomed(self):
        p = self.p
        p.run("M600\nG91\nG1 X1")
        self.assertRaises(Error,p.run,"UNLOAD_FILAMENT")
        self.assertRaises(Error,p.run,"FILAMENT_CHANGE_DONE")
        p.run("G1 X-1")
        p.state["toolhead"]["homed_axes"] = ""
        self.assertRaises(Error,p.run,"PURGE_FILAMENT")
        self.assertFalse(p.heat_requests)

    def test_idle_pc15(self):
        p = self.p
        p.job("standby")
        sensor = self.sensor()
        sensor.note_filament_present(self.clock.now,False)
        self.assertFalse(p.native.is_paused)
        self.assertFalse(p.native.pause_command_sent)
        self.assertFalse(p.moves)
        self.assertFalse(p.heat_requests)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)


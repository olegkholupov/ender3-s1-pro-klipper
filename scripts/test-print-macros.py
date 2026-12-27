# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Run the actual Klipper macro dispatcher against a memory-only printer."""
import contextlib
import logging
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
DEPS = ROOT / 'downloads/armbian'
sys.path[:0] = [str(DEPS/'build-f401/klippy'), str(DEPS/'audit-deps')]
import gcode, configfile
from extras import gcode_macro, gcode_move, pause_resume, delayed_gcode

SENSOR = 'filament_switch_sensor filament_sensor'


class FakePrinter:
    command_error = gcode.CommandError
    config_error = ValueError

    def __init__(self):
        self.events = {}
        self.objects = {}
        self.moves = []
        self.heat_requests = []
        self.after_wait = lambda: None
        self.timer = None
        self.active = True
        self.state = {
            'toolhead': dict(homed_axes='xyz', position=gcode.Coord([110, 115, 2, 20]),
                             axis_minimum=gcode.Coord([-5,-2,-4]), axis_maximum=gcode.Coord([245,230,275])),
            'print_stats': dict(state='printing'),
            'virtual_sdcard': dict(file_path="/gcodes/тест #1; O'Neil.gcode", is_active=True),
            'bed_mesh': dict(profile_name='ABS_100'),
            'heater_fan my_nozzle_fan': dict(speed=1.), 'fan': dict(speed=0.4), SENSOR: dict(enabled=True, filament_detected=True),
            'extruder': dict(target=240., temperature=240., can_extrude=True),
            'heater_bed': dict(target=100., temperature=100.),
            'idle_timeout': dict(state='Printing')
        }
        for k, v in self.state.items():
            self.objects[k] = SimpleNamespace(get_status=lambda now, v=v: v)
        self.objects['webhooks'] = SimpleNamespace(register_endpoint=lambda *a: None)
        self.objects['toolhead'].move = self.move
        self.objects['toolhead'].get_position = lambda: list(self.state['toolhead']['position'])
        sd = self.objects['virtual_sdcard']
        sd.is_active = lambda: self.active
        sd.do_pause = lambda: self.job('paused')
        sd.do_resume = lambda: self.job('printing')
        sd.do_cancel = lambda: self.job('cancelled')
        self.dispatch = self.objects['gcode'] = gcode.GCodeDispatch(self)
        self.run = self.dispatch.run_script_from_command
        self.dispatch.register_output_handler(self.output)
        config = self.objects['configfile'] = configfile.PrinterConfig(self)
        self.cfg = config.read_main_config()
        from extras.respond import HostResponder
        self.messages = []
        self.objects['respond'] = HostResponder(self.cfg.getsection('respond'))
        section = self.cfg.getsection('pause_resume')
        self.motion = self.objects['gcode_move'] = gcode_move.GCodeMove(section)
        self.native = self.objects['pause_resume'] = pause_resume.PauseResume(section)
        self.engine = self.objects['gcode_macro'] = gcode_macro.PrinterGCodeMacro(section)
        for key in self.cfg.fileconfig.sections():
            if key.startswith('gcode_macro '):
                self.objects[key] = gcode_macro.GCodeMacro(self.cfg.getsection(key))
            if key.startswith('delayed_gcode '):
                self.delay = delayed_gcode.DelayedGcode(self.cfg.getsection(key))
        for cmd in ('TURN_OFF_HEATERS','M104','M109','M106','M107','M400','M84','BED_MESH_CLEAR'):
            self.dispatch.register_command(cmd, self.hardware)
        self.send_event('klippy:connect')
        self.send_event('klippy:ready')

    def get_start_args(self):
        return {'config_file': str(ROOT/'klipper/printer.cfg')}

    def output(self, message):
        self.messages.append(message)
        if 'Unknown command' in message:
            raise AssertionError(message)

    def update_timer(self, timer, when):
        if timer == self.delay._gcode_timer_event:
            self.timer = when

    def get_reactor(self):
        return SimpleNamespace(mutex=contextlib.nullcontext, monotonic=lambda: 0., NEVER=0.,
                               register_timer=lambda fn,t: fn, update_timer=self.update_timer,
                               assert_no_pause=contextlib.nullcontext)

    def register_event_handler(self, event, callback):
        self.events.setdefault(event, []).append(callback)

    def send_event(self, event, *args):
        for callback in self.events.get(event, []):
            callback(*args)

    def lookup_object(self, name, default=None):
        return self.objects.get(name, default)

    def load_object(self, config, name):
        return self.objects[name]

    def invoke_shutdown(self, msg):
        raise AssertionError(msg)

    def job(self, state):
        self.active = state == 'printing'
        self.state['virtual_sdcard']['is_active'] = self.active
        self.state['print_stats']['state'] = state

    def move(self, pos, speed):
        self.moves.append((tuple(pos), speed))
        self.state['toolhead']['position'] = gcode.Coord(pos)

    def hardware(self, cmd):
        name = cmd.get_command()
        if name == 'M106':
            self.state['fan']['speed'] = cmd.get_float('S') / 255.
        if name == 'M107':
            self.state['fan']['speed'] = 0.
        if name == 'TURN_OFF_HEATERS':
            self.state['heater_bed']['target'] = self.state['extruder']['target'] = 0.
        if name == 'M109':
            target = cmd.get_float('S')
            self.heat_requests.append(target)
            self.state['extruder'].update(target=target, temperature=target, can_extrude=True)
            self.after_wait()
        if name == 'M104':
            self.state['extruder']['target'] = cmd.get_float('S')
        if name == 'BED_MESH_CLEAR':
            self.state['bed_mesh']['profile_name'] = ''
        if name == 'M84':
            self.state['toolhead']['homed_axes'] = ''

    def hook(self, section, key='gcode'):
        self.engine.load_template(self.cfg.getsection(section), key).run_gcode_from_command()

    @property
    def pause(self):
        return self.objects['gcode_macro PAUSE'].variables


class Tests(unittest.TestCase):
    def setUp(self):
        self.p = FakePrinter()

    def test_roundtrip(self):
        for xyz in ('G90','G91'):
            for ext in ('M82','M83'):
                p = FakePrinter()
                p.run('G92 X25 Y17 E9\nM220 S70\nM221 S95\n'+xyz+'\n'+ext)
                original = p.motion.get_status()
                p.run('PAUSE')
                self.assertEqual(p.pause['phase'], 'parked')
                self.assertEqual(p.timer, 300)
                self.assertEqual(p.moves, [((110,115,2,19.2),5),((110,115,12,19.2),4),
                                           ((10,210,12,19.2),50)])
                p.run('PAUSE')
                self.assertEqual(len(p.moves), 3)
                p.run('RESUME VELOCITY=22')
                self.assertEqual(p.moves[3:], [((10,210,12,20),5),((110,115,12,20),22),
                                              ((110,115,2,20),4)])
                self.assertEqual(original, p.motion.get_status())
                self.assertEqual(p.state['fan']['speed'], .4)
                self.assertTrue(p.active)
                self.assertEqual(p.timer, 0)
                self.assertRaises(gcode.CommandError,p.run,'RESUME')
                self.assertEqual(len(p.moves),6)


    def test_runout_order(self):
        p = self.p
        p.state[SENSOR]['filament_detected'] = False
        p.native.send_pause_command()
        p.run("PAUSE")
        self.assertEqual(len(p.moves), 2)
        self.assertTrue(p.pause['runout'])
        p.run('RESUME')
        self.assertFalse(p.active)
        p.state[SENSOR]['filament_detected'] = True
        self.assertRaises(gcode.CommandError, p.run, 'RESUME')
        p.run('RESUME FILAMENT_READY=1')
        self.assertTrue(p.active)
        self.assertTrue(all(pos[3] == 20 for pos, _ in p.moves))

    def test_manual_purge_and_sensor(self):
        p = self.p
        p.run("PAUSE")
        p.state[SENSOR]['enabled'] = False
        p.run('RESUME')
        self.assertFalse(p.active)
        p.state[SENSOR]['enabled'] = True
        p.run('M83\nG1 E5 F120')
        self.assertRaises(gcode.CommandError, p.run, 'RESUME')
        p.run('RESUME FILAMENT_READY=1')
        self.assertEqual(len(p.moves), 6)
        self.assertEqual(p.moves[-1][0][3], 24.2)

    def test_cold_no_retract(self):
        p = self.p
        p.state['extruder'].update(temperature=25,can_extrude=False)
        p.run('PAUSE')
        self.assertEqual(len(p.moves),2)
        self.assertRaises(gcode.CommandError,p.run,'RESUME')
        self.assertEqual(p.pause['debt'],0)
        self.assertFalse(p.active)

    def test_return_guards(self):
        for key, change in [('extruder',dict(target=220)), ('extruder',dict(temperature=234)),
                            ('heater_bed',dict(target=0)),('extruder',dict(can_extrude=False))]:
            p = FakePrinter()
            p.run('PAUSE')
            p.state[key].update(change)
            self.assertRaises(gcode.CommandError,p.run,'RESUME')
            self.assertEqual(len(p.moves),3)
        p = self.p
        p.run('PAUSE')
        for speed in ('nan','abc','0','-1','51'):
            self.assertRaises(gcode.CommandError,p.run,'RESUME VELOCITY='+speed)
        self.assertEqual(len(p.moves),3)

    def test_position_loss(self):
        for cmd in ('move','home','offset','job','bed','frame','mesh','idle','timeout'):
            p = FakePrinter()
            p.run('PAUSE')
            if cmd == 'move':
                p.run('G90\nG1 X12')
            elif cmd == 'home':
                p.state['toolhead']['homed_axes']='xy'
            elif cmd == 'offset':
                p.run('SET_GCODE_OFFSET Z=0.1')
            elif cmd == 'frame':
                p.run('G92 X25')
            elif cmd == 'mesh':
                p.state['bed_mesh']['profile_name']=''
            elif cmd == 'job':
                p.state['virtual_sdcard']['file_path']='other'
            elif cmd == 'bed':
                p.state['heater_bed']['temperature']=80
            elif cmd == 'idle':
                p.state['idle_timeout']['state']='Idle'
            else:
                p.hook('idle_timeout')
                self.assertEqual(p.state['toolhead']['homed_axes'],'')
                p.state['toolhead']['homed_axes']='xyz'
            count = len(p.moves)
            if cmd != 'timeout':
                p.run('RESUME')
            self.assertEqual(p.pause['phase'],'locked')
            self.assertRaises(gcode.CommandError,p.run,'RESUME')
            self.assertEqual(count,len(p.moves))
            self.assertFalse(p.active)

    def test_lift_limits_and_unhomed(self):
        for z, axes in ((272,'xyz'),(275,'xyz'),(1,'xy')):
            p = FakePrinter()
            p.state['toolhead'].update(homed_axes=axes,position=gcode.Coord([110,115,z,20]))
            p.motion.reset_last_position()
            p.run('PAUSE')
            self.assertEqual(p.pause['phase'],'locked')
            self.assertEqual(p.moves,[])
            self.assertTrue(p.native.is_paused)
        p = self.p
        p.state['toolhead']['position'] = gcode.Coord([10,115,271,20])
        p.motion.reset_last_position()
        p.run('PAUSE')
        self.assertEqual(p.moves[-1][0][:3],(10,210,274))
        p.run('RESUME')
        self.assertEqual(p.moves[-1][0],(10,115,271,20))

    def test_cancel(self):
        for step in ('playing','paused','idle'):
            p = FakePrinter()
            if step == 'paused':
                p.run('PAUSE')
            elif step == 'idle':
                p.job('standby')
                p.run('PAUSE')
                self.assertFalse(p.native.is_paused)
                self.assertFalse(p.moves)
            n = len(p.moves)
            p.run('CANCEL_PRINT\nCANCEL_PRINT')
            self.assertFalse(p.native.is_paused)
            self.assertFalse(p.active)
            self.assertEqual(p.timer,0)
            self.assertEqual(p.pause['phase'],'idle')
            self.assertEqual(p.state['fan']['speed'],0)
            self.assertEqual(len(p.moves),n)
            for h in ('extruder','heater_bed'):
                self.assertEqual(p.state[h]['target'],0)

    def test_timer(self):
        p = self.p
        p.run('PAUSE')
        p.delay._gcode_timer_event(300.)
        self.assertEqual(p.state['extruder']['target'],0)
        self.assertEqual(p.state['heater_bed']['target'],100)
        self.assertRaises(gcode.CommandError,p.run,'RESUME')
        p.state['extruder']['target']=240
        p.run('RESUME')
        p.run('_S_ONE_CHECK_COOL')
        self.assertEqual(p.state['extruder']['target'],240)
        self.assertTrue(p.active)

    def test_file_error(self):
        p = self.p
        p.run('PAUSE')
        p.hook('virtual_sdcard','on_error_gcode')
        self.assertEqual(p.pause['phase'],'idle')
        self.assertEqual(p.timer,0)
        self.assertEqual(p.state['extruder']['target'],0)
        self.assertRaises(gcode.CommandError,p.run,'RESUME')

    def test_abort_after_prime(self):
        p = self.p
        p.run('PAUSE')
        def fault(pos, speed):
            if pos[0] != 10:
                raise gcode.CommandError("Simulated XY fault")
            p.move(pos,speed)
        p.motion.move_with_transform=fault
        self.assertRaises(gcode.CommandError,p.run,'RESUME')
        self.assertEqual(p.pause['phase'],'locked')
        self.assertEqual(p.pause['debt'],0)
        self.assertEqual(p.moves[-1][0][3],20)
        self.assertRaises(gcode.CommandError,p.run,'RESUME')
        self.assertEqual(len(p.moves),4)
        p.run('CANCEL_PRINT')
        self.assertFalse(p.native.is_paused)

    def test_manual_prime_without_sensor_event(self):
        p = self.p
        p.run("PAUSE\nM83\nG1 E5 F120")
        self.assertRaises(gcode.CommandError, p.run, "RESUME")
        p.run("RESUME FILAMENT_READY=1")
        self.assertEqual(p.moves[-1][0][3],24.2)

    def test_delayed_runout_after_cancel(self):
        p = self.p
        p.native.send_pause_command()
        p.run("CANCEL_PRINT\nPAUSE")
        self.assertFalse(p.native.is_paused)
        self.assertEqual(p.moves, [])
        self.assertEqual(p.pause['phase'], 'idle')

    def test_duplicate_runout(self):
        p = self.p
        p.run("PAUSE")
        p.state[SENSOR]['filament_detected'] = False
        p.run("PAUSE")
        p.state[SENSOR]['filament_detected'] = True
        self.assertRaises(gcode.CommandError,p.run,'RESUME')
        self.assertEqual(len(p.moves),3)
        self.assertEqual(p.pause['origin'],[110,115,2])

    def test_outside_park_and_velocity(self):
        for key, value in (('park_y',231), ('z_speed',6), ('e_speed',11), ('park_x',-6)):
            p = FakePrinter()
            p.run(f'SET_GCODE_VARIABLE MACRO=_S_ONE_SETTINGS VARIABLE={key} VALUE={value}')
            p.run('PAUSE')
            self.assertEqual(p.moves,[])
            self.assertEqual(p.pause['phase'],'locked')

if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)


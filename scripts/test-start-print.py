# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Exercise stage 4 via the real Klipper dispatcher without a serial link."""
import copy
import importlib
import json
import logging
import unittest

stand = importlib.import_module("test-print-macros")
Error = stand.gcode.CommandError
ARGS = " MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A AREA=40,40,150,160"
ROOT = "/home/klipper/printer_data/gcodes/"
CREATE = "MESH_CREATE NAME=ABS_NEW MATERIAL=ABS BED=100 PLATE=PEI_A READY=YES"


class Cycle(unittest.TestCase):
    def setUp(self):
        p = self.p = stand.FakePrinter()
        self.log = []
        self.pending = {}
        self.sd = p.state["virtual_sdcard"]
        self.sd.update(file_path=None)
        p.job("standby")
        p.run("TURN_OFF_HEATERS")
        p.state["extruder"].update(temperature=25, can_extrude=False)
        self.mesh = p.state["bed_mesh"]
        # Synthetic values stay exclusively in the test fixture.
        self.points = [[(i+j)/1000 for i in range(11)] for j in range(11)]
        self.geometry = dict(mesh_min=(5,5), mesh_max=(210,185), probe_count=(11,11))
        self.catalog = p.objects['gcode_macro MESH_SELECT'].variables
        self.catalog['catalog'] = {'ABS_100_11': dict(points=copy.deepcopy(self.points),
            material='ABS', bed=100, plate='PEI_A', count=11, bounds=[5,5,210,185],
            date='fixture', sha256='fixture', soak=300)}
        self.params = dict(min_x=5, min_y=5, max_x=210, max_y=185,
                           x_count=11, y_count=11, algo="bicubic")
        self.profiles = {"ABS_100_11": dict(points=tuple(map(tuple, self.points)),
                                         mesh_params=self.params)}
        self.mesh.update(profile_name="", profiles=self.profiles)
        p.objects["configfile"].get_status = lambda now: dict(save_config_pending_items=self.pending, settings=dict(bed_mesh=self.geometry))
        p.dispatch.register_command("SAVE_CONFIG", None)
        p.dispatch.register_command("BED_MESH_CLEAR", None)
        for cmd in ("M190 G4 G28 BED_MESH_CLEAR BED_MESH_CALIBRATE BED_MESH_PROFILE SAVE_CONFIG").split():
            p.dispatch.register_command(cmd, self.emulate)
        p.state["toolhead"]["estimated_print_time"] = 200.
        self.clip = False

    def emulate(self, cmd):
        name = cmd.get_command()
        self.log.append(cmd.get_commandline())
        if name == "M190":
            target = cmd.get_float("S")
            self.p.state["heater_bed"].update(target=target, temperature=target)
        if name == "BED_MESH_CLEAR":
            self.mesh.update(profile_name="", probed_matrix=[[]])
        if name == "BED_MESH_CALIBRATE":
            key = cmd.get("PROFILE")
            self.assertNotIn(key, self.profiles)
            self.profiles[key] = dict(points=copy.deepcopy(self.points), mesh_params=self.params)
            self.pending["bed_mesh "+key] = {"points": "measured"}
        elif name == "BED_MESH_PROFILE":
            key = cmd.get("LOAD", None)
            if not key:
                key = cmd.get("REMOVE")
                del self.profiles[key]
                self.pending["bed_mesh "+key] = None
                return
        else:
            return
        self.mesh.update(profile_name=key, mesh_min=(5, 5),
                         mesh_max=(180 if self.clip else 210, 185),
                         probed_matrix=list(map(list, self.profiles[key]["points"])))

    def select(self, key="ABS_100_11", args=ARGS):
        self.p.run("MESH_SELECT JOB=part.gcode"+args)
        button = next(x for x in reversed(self.p.messages) if " USE="+key+"|" in x)
        self.p.run(button.split("|")[1])

    def start(self, args=ARGS, job="part.gcode"):
        self.sd.update(file_path=ROOT+job)
        self.p.job("printing")
        try:
            self.p.run("START_PRINT"+args)
        except Error:
            self.p.hook("virtual_sdcard", "on_error_gcode")
            raise

    def warm_plan(self, temperature=140, fan=1):
        self.p.state["extruder"].update(temperature=temperature, power=0.)
        self.p.state["heater_bed"]["power"] = 0.
        self.p.state["heater_fan my_nozzle_fan"]["speed"] = fan
        self.p.run("MESH_SELECT JOB=part.gcode"+ARGS+" FORCE=1")
        return next(x.split("|")[1] for x in reversed(self.p.messages) if " CONFIRM=WARM|" in x)

    def test_warm_confirm(self):
        choice = self.warm_plan(150)
        self.assertRaises(Error,self.p.run,choice.split(" CONFIRM")[0])
        self.assertRaises(Error,self.p.run,choice.replace("ABS_100_11","FULL"))
        self.p.run(choice)
        self.p.state["extruder"]["temperature"] = 145
        self.start()
        self.assertRaises(Error,self.p.run,choice)
        self.assertFalse(self.p.objects["gcode_macro MESH_SELECT"].variables["ticket"])

    def test_warm_rejections(self):
        for temp, fan in [(150.01,1),(60,1),(120,0)]:
            self.assertRaises(Error,self.warm_plan,temp,fan)
        self.p.state["extruder"]["target"] = 240.
        self.assertRaises(Error,self.warm_plan)
        self.p.state["extruder"]["target"] = 0.
        self.p.state["heater_bed"]["target"] = 100.
        self.assertRaises(Error,self.warm_plan)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_warm_recheck_pc0(self):
        self.p.run(self.warm_plan())
        self.p.state["heater_fan my_nozzle_fan"]["speed"] = 0.
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_warm_recheck_temperature(self):
        self.p.run(self.warm_plan())
        self.p.state["extruder"]["temperature"] = 141
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_no_implicit_warm(self):
        self.select()
        self.p.state["extruder"]["temperature"] = 100
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_d11_limits(self):
        for box in ('4.99,5,210,185','5,4.99,210,185','5,5,225.01,225','5,5,225,225.01'):
            self.catalog['edges_verified'] = True
            self.assertRaises(Error,self.p.run,'MESH_SELECT JOB=part.gcode'+ARGS.replace('40,40,150,160',box))
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_d11_edges(self):
        args = ARGS.replace('40,40,150,160','5,5,225,225')
        self.assertRaises(Error,self.p.run,'MESH_SELECT JOB=part.gcode'+args)
        self.catalog['edges_verified'] = True
        self.select(args=args)
        self.assertTrue(any("Вне сетки" in x for x in self.p.messages))
        self.start(args)

    def test_mesh_boundary(self):
        args = ARGS.replace('40,40,150,160','5,5,210,185')
        self.select(args=args)
        self.start(args)

    def test_empty_catalog_full(self):
        self.catalog['catalog'].clear()
        self.profiles.clear()
        self.select('FULL')
        self.start()
        self.assertTrue(any('ADAPTIVE=0' in x for x in self.log))
        self.assertEqual(self.p.heat_requests,[240])

    def test_old_profile(self):
        self.assertRaises(Error,self.p.run,'MESH_SELECT JOB=part.gcode'+ARGS+' MESH=PROFILE PROFILE=ABS_100')
        self.assertRaises(Error,self.p.run,CREATE.replace('ABS_NEW','ABS_100'))
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_wrong_count(self):
        self.params['x_count'] = 9
        self.select()
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_short_row(self):
        self.points[1].pop()
        self.profiles['ABS_100_11']['points'] = self.points
        self.catalog['catalog']['ABS_100_11']['points'] = self.points
        self.select()
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_profile(self):
        self.p.run("MESH_LIST")
        self.select()
        self.start()
        self.assertIn("G4 P300000", self.log)
        self.assertEqual(self.log.count("G28"), 2)
        self.assertEqual(self.mesh["profile_name"], "ABS_100_11")
        self.assertEqual(self.p.heat_requests, [240])
        self.assertTrue(any(pos[0:2] == (2.5, 100) for pos, speed in self.p.moves))
        self.p.run("END_PRINT")
        self.assertEqual(self.mesh["profile_name"], "")
        self.assertFalse(self.p.state["extruder"]["target"])
        self.assertRaises(Error, self.start)

    def test_missing(self):
        self.profiles.clear()
        self.p.run("MESH_SELECT JOB=part.gcode"+ARGS)
        self.assertFalse(any(" USE=ABS_100_11" in x for x in self.p.messages))
        self.assertRaises(Error, self.start)
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_wrong_job(self):
        self.select()
        self.assertRaises(Error, self.start, job="other.gcode")
        self.assertFalse(self.p.moves or self.p.heat_requests)

    def test_wrong_bed(self):
        self.select()
        self.assertRaises(Error, self.start, ARGS.replace("100", "99"))
        self.assertFalse(self.p.moves)

    def test_expire(self):
        self.select()
        self.p.hook("delayed_gcode _S_ONE_EXPIRE")
        self.assertRaises(Error, self.start)

    def test_blocked(self):
        for args in [ARGS.replace("PEI_A","PEI_B"), ARGS.replace("150","226"),
                     ARGS+" MESH=ADAPTIVE", ARGS+" MESH=OFF", ARGS+" MESH=AUTO"]:
            self.assertRaises(Error,self.p.run,"MESH_SELECT JOB=part.gcode"+args)
        self.assertFalse(self.log)

    def test_clipped(self):
        self.select()
        self.clip = True
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.state["heater_bed"]["target"] or self.p.heat_requests)

    def test_tamper(self):
        self.select()
        self.params["max_x"] = 170
        self.assertRaises(Error,self.start)
        self.assertNotIn("M190 S100.0",self.log)

    def test_full(self):
        self.select("FULL")
        self.start()
        self.assertTrue(any("SAMPLES=3 SAMPLES_RESULT=median" in x for x in self.log))
        self.p.run("CANCEL_PRINT")
        self.assertEqual(list(self.profiles), ["ABS_100_11"])
        self.assertNotIn("SAVE_CONFIG",self.log)
        self.assertEqual(list(self.pending.values()),[None])

    def test_create(self):
        self.p.run(CREATE)
        self.assertFalse(self.p.state["heater_bed"]["target"])
        save = "MESH_COMMIT CONFIRM=ABS_NEW BACKUP=YES"
        self.assertRaises(Error,self.p.run,save)
        self.p.run("MESH_REVIEW")
        self.pending["probe"] = {}
        self.assertRaises(Error,self.p.run,save)
        del self.pending["probe"]
        self.p.run(save)
        self.assertEqual(self.log[-1],"SAVE_CONFIG")

    def test_delete(self):
        self.assertRaises(Error,self.p.run,"MESH_DELETE NAME=ABS_100_11 CONFIRM=ABS_100_11 BACKUP=YES")
        self.profiles["OLD"] = self.profiles["ABS_100_11"]
        self.assertRaises(Error,self.p.run,"MESH_DELETE NAME=OLD CONFIRM=OLD")
        self.p.run("MESH_DELETE NAME=OLD CONFIRM=OLD BACKUP=YES")
        self.assertEqual(self.log[-1],"SAVE_CONFIG")

    def test_deadline_even_if_callback_delayed(self):
        self.select()
        self.p.state["toolhead"]["estimated_print_time"] += 121
        self.assertRaises(Error, self.start)
        self.assertFalse(self.p.moves)

    def test_sensor_after_wait(self):
        self.select()
        self.p.after_wait = lambda: self.p.state[stand.SENSOR].update(filament_detected=False)
        self.assertRaises(Error, self.start)
        self.assertFalse(self.p.state["extruder"]["target"])
        self.assertFalse(any(pos[0] == 2.5 for pos, speed in self.p.moves))

    def test_point_change(self):
        self.select()
        self.points[1][1] += .01
        self.profiles["ABS_100_11"]["points"] = self.points
        self.assertRaises(Error, self.start)
        self.assertFalse(self.p.moves)

    def test_explicit(self):
        args = ARGS+" MESH=PROFILE PROFILE=ABS_100_11"
        self.select(args=args)
        self.start(args)
        self.assertEqual(self.mesh["profile_name"], "ABS_100_11")
        self.p.run("_S_ONE_CHECK_GUARD")
        self.assertEqual(self.p.state["extruder"]["target"], 240)

    def test_cancel_selection(self):
        self.select("CANCEL")
        self.assertRaises(Error,self.start)
        self.assertFalse(self.p.moves)

    def test_guard(self):
        self.p.dispatch.register_command("G4",None)
        def fail(cmd):
            raise cmd.error("simulated failure")
        self.p.dispatch.register_command("G4",fail)
        self.assertRaises(Error,self.p.run,CREATE)
        self.p.hook("delayed_gcode _S_ONE_FAILSAFE")
        self.assertFalse(self.p.state["heater_bed"]["target"])


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)


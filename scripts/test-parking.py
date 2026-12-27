# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Exercise stage 9 through Klipper's dispatcher with simulated hardware."""
import importlib
import unittest

cycle = importlib.import_module("test-start-print")


class Parking(unittest.TestCase):
    def prepare(self, z):
        c = cycle.Cycle()
        c.setUp()
        c.select()
        c.start()
        p = c.p
        p.run(f"G90\nG1 X110 Y115 Z{z}\nG91\nM83\nM220 S70")
        p.moves.clear()
        return c, p

    def test_matrix(self):
        for h, z, goal, xy in [(0.2,.2,100,True),(13.04,13.04,100,True),
                (20.64,20.64,100,True),(150,150,160,True),(150,20,160,True),
                (20,155,165,True),(264,264,274,True),(270,270,274,False),
                (270,274,274,False),(270,275,275,False)]:
            with self.subTest(h=h,z=z):
                c,p = self.prepare(z)
                e = p.state["toolhead"]["position"].e
                p.run(f"END_PRINT HEIGHT={h}\nEND_PRINT HEIGHT={h}\nSMART_PARK\n_S_ONE_PRESENT_XY")
                path = [((110,115,goal,e),4)] if z < goal else []
                if xy:
                    path.extend([((10,115,goal,e),30),((10,210,goal,e),30)])
                self.assertEqual(p.moves,path)
                self.assertFalse(c.mesh["profile_name"])
                self.assertFalse(p.motion.absolute_coord or p.motion.allow_absolute_extrude)
                self.assertAlmostEqual(p.motion.speed_factor, .7/60)
                for k in ("extruder","heater_bed"):
                    self.assertFalse(p.state[k]["target"])

    def test_legacy(self):
        for arg in (""," HEIGHT=nan"," HEIGHT=inf"," HEIGHT=-1"," HEIGHT=271"," HEIGHT=bad"):
            c,p = self.prepare(12)
            p.run("END_PRINT"+arg)
            self.assertEqual([v[:3] for v,s in p.moves],[(110,115,17)])

    def test_block(self):
        for case in ("pause","lost","offset","origin","other","cancel"):
            c,p = self.prepare(10)
            if case == "pause":
                p.native.is_paused=True
            if case == "lost":
                p.state["toolhead"]["homed_axes"]="xy"
            if case == "origin":
                p.run("G92 X20")
            if case == "offset":
                p.run("SET_GCODE_OFFSET Z=0.1")
            if case == "other":
                c.sd["file_path"]="other"
            if case == "cancel":
                p.run("CANCEL_PRINT")
                p.job("printing")
                p.moves.clear()
            p.run("END_PRINT HEIGHT=10")
            self.assertFalse(p.moves,case)
            if case == "pause":
                self.assertTrue(c.mesh["profile_name"])

    def test_manual(self):
        c,p = self.prepare(12)
        p.run("PRESENT_PRINT HEIGHT=12\nEND_PRINT")
        p.job("complete")
        c.sd.update(file_path=None)
        p.moves.clear()
        p.run("END_PRINT HEIGHT=12\nPRESENT_PRINT\nPRESENT_PRINT HEIGHT=bad")
        self.assertFalse(p.moves)
        p.run("PRESENT_PRINT HEIGHT=120\nPRESENT_PRINT HEIGHT=120")
        self.assertEqual([v[:3] for v,s in p.moves],[(110,115,130),(10,115,130),(10,210,130)])

    def test_mesh_and_motion_failure(self):
        c,p = self.prepare(1)
        t = p.state["toolhead"]
        t["position"] = cycle.stand.gcode.Coord([110,115,1.2,t["position"].e])
        p.run("END_PRINT HEIGHT=1")
        self.assertEqual([v[:3] for v,s in p.moves],[(110,115,100),(10,115,100),(10,210,100)])
        c,p = self.prepare(20)
        def fail(pos, speed):
            raise cycle.Error("injected Z failure")
        p.motion.move_with_transform = fail
        self.assertRaises(cycle.Error,p.run,"END_PRINT HEIGHT=20")
        p.run("END_PRINT HEIGHT=20")
        self.assertFalse(p.moves)
        self.assertFalse(p.state["extruder"]["target"])

    def test_recheck(self):
        for case in ("bounds","drift","error"):
            c,p = self.prepare(30)
            old = p.dispatch.register_command("BED_MESH_CLEAR",None)
            def clear(cmd):
                old(cmd)
                t = p.state["toolhead"]
                if case == "bounds":
                    t["axis_maximum"]=cycle.stand.gcode.Coord([245,205,275])
                elif case == "drift":
                    t["position"]=cycle.stand.gcode.Coord([110,115,99,0])
                else:
                    raise cycle.Error("injected failure")
            p.dispatch.register_command("BED_MESH_CLEAR",clear)
            if case == "error":
                self.assertRaises(cycle.Error,p.run,"END_PRINT HEIGHT=30")
                p.run("END_PRINT HEIGHT=30")
            else:
                p.run("END_PRINT HEIGHT=30")
            self.assertEqual(len(p.moves),1)


if __name__ == "__main__":
    unittest.main()

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Run real Klipper commands and the pinned Mainsail prompt getters offline."""
import hashlib
import importlib
import json
import logging
import subprocess
import unittest
import zipfile

stand = importlib.import_module("test-print-macros")
stage2 = importlib.import_module("test-filament-macros")


def parser():
    path = stand.DEPS / "stage3/mainsail.zip"
    if hashlib.sha256(path.read_bytes()).hexdigest().upper() != (
        "D221290D60CCC4DC7E9DE95588C853D9488F5C4534D688E628C4EE41EE1247DB"
    ):
        raise ValueError("Check Mainsail archive before running its getters")
    with zipfile.ZipFile(path) as archive:
        src = archive.read("assets/index-C7jMhr-u.js").decode()
    i = src.index("this.promptMessageExp=")
    init = src[i:src.index("}get events()", i)]
    getters = src[src.index("get macroPromptEvents()", i):src.index("closePrompt(){", i)]
    j = src.rindex("get splits(){return this.event.message.split(`|`)}", 0, i)
    button = src[j:src.index("get rawColor()", j)]
    return """
    const events=JSON.parse(require('fs').readFileSync(0,'utf8')).map(message=>
        ({message,type:'action',date:new Date()}));
    class Prompt {
        constructor(){this.events=events;this.internalCloseCommand=null;
            this.currentPrompt=[];""" + init + """}
        """ + getters + """
    }
    class Button {constructor(event){this.event=event} """ + button + """}
    const p=new Prompt();
    const commands=[...p.activePromptContent,...p.footerButtons]
        .filter(x=>x.type.endsWith('button')).map(x=>new Button(x).command);
    console.log(JSON.stringify({title:p.headline, commands}));
    """


class Dialogs(unittest.TestCase):
    sensor = stage2.Tests.sensor

    @classmethod
    def setUpClass(cls):
        cls.js = parser()

    def setUp(self):
        self.p = stand.FakePrinter()

    def ui(self):
        result = subprocess.run(["node", "-e", self.js], check=True, timeout=10,
                                input=json.dumps(self.p.messages), capture_output=True,
                                encoding="utf-8")
        return json.loads(result.stdout)

    def button(self, key):
        matches = [c for c in self.ui()["commands"] if "ACTION="+key+" " in c]
        self.assertEqual(len(matches), 1, key)
        return matches[0]

    def click(self, key):
        self.p.run(self.button(key))

    def test_change(self):
        p = self.p
        p.run("M600")
        self.assertEqual(self.ui()["title"], "Замена филамента")
        old = self.button("LOAD")
        p.run(old)
        with self.assertRaises(stand.gcode.CommandError):
            p.run(old)
        for key in ["FIVE", "TEN", "UNLOAD", "DONE"]:
            self.click(key)
        self.assertTrue(p.native.is_paused)
        p.run("FILAMENT_DIALOG")
        self.click("GO")
        self.assertFalse(p.native.is_paused)
        self.assertFalse(self.ui()["title"])

    def test_sensor(self):
        sensor = self.sensor()
        sensor.note_filament_present(self.clock.now, False)
        self.assertEqual(self.ui()["title"], "Закончился филамент")
        self.assertEqual(len(self.ui()["commands"]), 3)
        self.click("UNLOAD")
        self.p.state["idle_timeout"]["state"] = "Ready"
        self.clock.now += 10
        sensor.note_filament_present(self.clock.now, True)
        self.button("LOAD")
        self.assertTrue(self.p.native.is_paused)

    def test_refresh_after_suppressed_insert(self):
        sensor = self.sensor()
        sensor.note_filament_present(self.clock.now, False)
        self.clock.now += 10
        sensor.note_filament_present(self.clock.now, True)
        self.click("REFRESH")
        self.button("LOAD")
        self.assertTrue(self.p.native.is_paused)

    def test_cancel(self):
        p = self.p
        p.run("M600")
        old = self.button("LOAD")
        self.click("CANCEL")
        self.click("BACK")
        self.assertTrue(p.native.is_paused)
        self.click("CANCEL")
        self.click("YES")
        self.assertEqual(p.state["print_stats"]["state"], "cancelled")
        with self.assertRaises(stand.gcode.CommandError):
            p.run(old)
        self.assertFalse(p.heat_requests)

    def test_lost_position(self):
        p = self.p
        p.run("M600")
        p.state["toolhead"]["homed_axes"] = ""
        self.click("TEN")
        self.assertEqual(p.pause["phase"], "locked")
        self.assertFalse(p.heat_requests)
        self.assertEqual(len(self.ui()["commands"]), 2)

    def test_cool(self):
        p = self.p
        p.run("M600")
        old = self.button("FIVE")
        p.delay._gcode_timer_event(300.)
        self.assertEqual(len(self.ui()["commands"]), 2)
        with self.assertRaises(stand.gcode.CommandError):
            p.run(old)

    def test_mesh(self):
        p = self.p
        with self.assertRaises(stand.gcode.CommandError):
            p.run("MESH_DIALOG")
        p.job("standby")
        mesh = p.state["bed_mesh"]
        mesh.update(profiles={}, profile_name="")
        p.run("MESH_DIALOG")
        self.assertEqual(len(self.ui()["commands"]), 3)
        mesh["profiles"]["ABS_100_11"] = {}
        p.run("MESH_DIALOG MATERIAL=PLA BED=60")
        self.assertEqual(len(self.ui()["commands"]), 3)
        p.run("MESH_DIALOG")
        choices = self.ui()["commands"]
        self.assertEqual(len(choices), 4)
        for cmd in choices[:-1]:
            p.run(cmd)
            self.assertEqual(self.ui()["commands"], choices[-1:])
            p.run(choices[-1])
            self.assertFalse(self.ui()["title"])
        self.assertFalse(mesh["profile_name"] or p.moves or p.heat_requests)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    unittest.main(verbosity=2)

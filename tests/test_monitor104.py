# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Check isolation of the phone fixture from the PC run."""
from pathlib import Path
import runpy
import sqlite3
import unittest

from monitor.s1_monitor import SCHEMA

ROOT = Path(__file__).resolve().parents[1]
checker = runpy.run_path(str(ROOT/"scripts/check-monitor104.py"))
inspect = checker["inspect"]
phone = checker["PHONE"]


class PhoneFixture(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        self.add_run(2, checker["NAME"])

    def add_run(self, run, name):
        self.db.execute("INSERT INTO runs(run_id,filename,state,raw_status) VALUES(?,?,'complete','completed')",
                        (run, name))
        self.db.execute("INSERT INTO events(run_id,kind,state) VALUES(?,'final','complete')", (run,))
        self.db.executemany("INSERT INTO samples(run_id,boot,mono,state,nozzle_target,bed_target,used,"
                            "file_position) VALUES(?,'boot',?,'printing',0,0,0,?)",
                            [(run, i, 3*i) for i in range(0,180,2)])

    def test_pc_only(self):
        self.assertTrue(inspect(self.db)["pass"])
        self.assertFalse(inspect(self.db,phone,2)["pass"])

    def test_nonconsecutive_and_exclusive(self):
        self.add_run(3,"other.gcode")
        self.add_run(4,phone)
        result = inspect(self.db,phone,2)
        self.assertTrue(result["pass"])
        self.assertEqual(result["run"],4)
        self.assertFalse(inspect(self.db,phone,4)["pass"])

    def test_duplicate(self):
        self.add_run(3,phone)
        self.add_run(4,phone)
        self.assertEqual(inspect(self.db,phone,2),{"runs":2,"pass":False})

    def test_only_waits_and_messages(self):
        lines = (ROOT/"tests"/phone).read_text().splitlines()
        expected = ['RESPOND MSG="Monitor104 PHONE START"']
        for label in ("30s","60s","90s","120s","150s","END"):
            expected += ["G4 P5000","M400"]*6 + [f'RESPOND MSG="Monitor104 PHONE {label}"']
        self.assertEqual([s for s in lines if not s.startswith(";")], expected)

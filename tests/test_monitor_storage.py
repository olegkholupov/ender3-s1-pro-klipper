# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""D14 storage faults on disposable local databases only."""
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from monitor.s1_monitor import DAY, MIB, HostProbe, ProtectedCollector, footprint, rotate, report
from test_monitor import Clock


class Probe:
    free = 8000*MIB
    ro = 0
    count = 0

    def storage(self):
        return self.free, self.ro

    def read(self, free, ro):
        return dict(load=.2, ram_available=MIB, soc=42, free_bytes=free, ro=ro, errors=self.count)


class Reader:
    def snapshot(self, connecting):
        return "printing", "part.gcode", dict(elapsed=None, nozzle_target=240, x=42)

    def history(self, cursor):
        return {}


class Storage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root/"data.db"
        self.clock = Clock()
        self.probe = Probe()
        self.c = ProtectedCollector(self.path,"boot",Reader(),self.clock,self.probe)
        self.addCleanup(self.c.close)

    def tick(self, dt=2):
        self.clock.advance(dt)
        self.c.poll()

    def rows(self, sql):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(sql).fetchall()

    def test_capacity_hysteresis_and_replay(self):
        self.tick()
        self.tick()
        self.probe.free = 2047*MIB
        for _ in range(130):
            self.tick()
        self.assertEqual(len(self.c.buffer),120)
        self.assertEqual(self.c.lost,11)
        self.assertEqual(self.rows("select count(*) from samples"),[(1,)])
        self.probe.free = 3072*MIB
        self.tick(60)
        self.assertEqual(self.c.reason,"low_space")
        self.probe.free += 1
        self.tick(60)
        self.assertIsNone(self.c.reason)
        self.assertEqual(self.rows("select state from events where kind='storage_recovered'"),
                         [("saved=120 dropped=12",)])
        self.assertEqual(self.rows("select count(*) from samples where run_id is null"),[(120,)])
        self.assertEqual(self.rows("select count(*) from runs"),[(1,)])

    def test_budget_and_read_only(self):
        self.probe.ro = 1
        self.tick()
        self.assertFalse(self.path.exists())
        self.probe.ro = 0
        with patch("monitor.s1_monitor.footprint",return_value=449*MIB):
            self.tick(60)
        for size in (512,450,449):
            with patch("monitor.s1_monitor.footprint",return_value=size*MIB):
                self.tick(60)
            self.assertEqual(self.c.reason, "budget" if size >= 450 else None)

    def test_real_sqlite_full(self):
        self.tick()
        db = self.c.j.db
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        db.execute(f"PRAGMA max_page_count={pages}")
        for _ in range(500):
            self.tick()
            if self.c.reason:
                break
        self.assertEqual(self.c.reason,"SQLITE_FULL")
        self.assertTrue(self.c.buffer)
        db.execute("PRAGMA max_page_count=100000")
        self.tick(60)
        self.assertIsNone(self.c.reason)
        self.assertEqual(self.rows("pragma integrity_check"),[("ok",)])
        self.assertEqual(self.rows("pragma foreign_key_check"),[])

    def test_locked(self):
        self.tick()
        self.c.j.db.execute("PRAGMA busy_timeout=1")
        with closing(sqlite3.connect(self.path)) as blocker:
            blocker.execute("BEGIN IMMEDIATE")
            self.tick(60)
            self.assertEqual(self.c.reason,"SQLITE_BUSY")
        self.tick(60)
        self.assertIsNone(self.c.reason)

    def test_health_interval(self):
        self.tick()
        self.probe.count = 3
        self.tick(59)
        self.tick(1)
        self.tick(60)
        self.assertEqual(self.rows("select errors from host_health order by id"),[(0,),(3,),(3,)])
        self.assertEqual(self.rows("select state from events where kind='ext4_errors'"),[("3",)])

    def test_linux_fixture(self):
        p = HostProbe(self.path,self.root)
        for f,v in {"proc/loadavg":"0.51 0 0", "proc/meminfo":"MemAvailable: 100 kB",
                    "sys/class/thermal/thermal_zone0/type":"cpu-thermal",
                    "sys/class/thermal/thermal_zone0/temp":"39500",
                    "sys/dev/block/test":"", "sys/fs/ext4/test/errors_count":"4"}.items():
            file = self.root/f
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(v)
        health = p.read(400,0)
        self.assertEqual((health["load"],health["ram_available"],health["soc"]),(.51,102400,39.5))
        self.assertEqual(p.errors("test"),4)
        self.assertIsNone(p.errors("missing"))
        self.assertIsNone(HostProbe(self.path,self.root/"missing").read(400,None)["soc"])

    def test_rotation(self):
        self.tick()
        db = self.c.j.db
        now = self.clock.wall
        with db:
            db.execute("INSERT INTO runs(filename,state,started) VALUES('expired','complete',?)",(now-91*DAY,))
            db.execute("INSERT INTO events(run_id,utc,kind) VALUES(2,?,'final')",(now-91*DAY,))
            db.execute("INSERT INTO samples(run_id,utc) VALUES(2,?)",(now-15*DAY,))
            db.execute("INSERT INTO host_health(utc) VALUES(?)",(now-15*DAY,))
            db.execute("INSERT INTO samples(utc) VALUES(?)",(now-14*DAY,))
        rotate(db,now,False)
        for table,count in (("samples",2),("runs",1),("host_health",1)):
            self.assertEqual(self.rows("select count(*) from "+table),[(count,)])
        self.assertEqual(self.rows("pragma foreign_key_check"),[])
        with db:
            db.executemany("insert into samples(utc) values(?)",[(now,)]*600)
        rotate(db,now,True,low_water=1)
        self.assertEqual(self.rows("select count(*) from samples"),[(90,)])
        self.assertEqual(self.rows("select state from runs"),[("printing",)])

    def test_wal_accounting(self):
        self.tick()
        self.assertGreater(footprint(self.path), self.path.stat().st_size)
        self.assertEqual(footprint(self.path),sum(f.stat().st_size for f in self.root.glob("data.db*")))

    def test_corrupt_database(self):
        raw = b"bad sqlite file"*200
        self.path.write_bytes(raw)
        with self.assertRaises(sqlite3.DatabaseError):
            self.tick()
        self.assertEqual(self.path.read_bytes(),raw)

    def test_slow_export_releases_wal(self):
        self.tick()
        db = self.c.j.db
        with db:
            db.executemany("INSERT INTO samples(run_id,utc) VALUES(1,?)",[(1000,)]*600)
        db.execute("PRAGMA busy_timeout=0")
        result = []
        class Sink:
            def write(self, text):
                if not result:
                    with db:
                        db.execute("INSERT INTO samples(run_id,utc) VALUES(1,1001)")
                    result.append(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0])
                result.append(text)
        report(self.path,"export",1,"boot",Sink())
        self.assertEqual(result[0],0)
        self.assertEqual(len(result),603)

    def test_killed_writer(self):
        code = """
import sys, time
from pathlib import Path
from monitor.s1_monitor import Journal
j = Journal(Path(sys.argv[1]), "boot")
j.stamp = (1000,"boot",30)
j.event("committed","ok")
j.flush()
j.event("uncommitted","lost")
print("ready",flush=True)
time.sleep(60)
"""
        with subprocess.Popen([sys.executable,"-B","-c",code,str(self.path)],
                              stdout=subprocess.PIPE,text=True) as proc:
            try:
                self.assertEqual(proc.stdout.readline().strip(),"ready")
            finally:
                proc.kill()
                proc.wait(timeout=10)
        self.tick()
        self.assertEqual(self.rows("SELECT kind FROM events WHERE kind LIKE '%committed'"),[("committed",)])
        self.assertEqual(self.rows("pragma integrity_check"),[("ok",)])


if __name__ == "__main__":
    unittest.main()

# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline D14 contract tests. Only the ephemeral loopback server is reachable."""
from contextlib import closing
import io
import json
import sqlite3
import tempfile
import threading
import unittest
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from monitor.s1_monitor import Journal, Monitor, MoonrakerReader, ProtectedCollector, main, report


class Clock:
    mono = 100
    wall = 1000

    def time(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds


def job(i, status="in_progress", start=1000):
    return dict(job_id=str(i), status=status, filename="private/test.gcode", start_time=start)


class Collector(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/"test.db"
        self.clock = Clock()
        self.stats = dict(state="standby", filename="")
        self.data = {"print_stats": self.stats, "webhooks":{"state":"ready"}}
        self.jobs = []
        self.requests = []
        self.fault = None
        self.ready = True
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                u = urlsplit(self.path)
                fixture.requests.append(u.path)
                if fixture.fault == u.path:
                    self.send_error(503)
                    return
                if fixture.fault == "redirect":
                    self.send_response(302)
                    self.send_header("Location", "/forbidden")
                    self.end_headers()
                    return
                if u.path == "/server/info":
                    result = {"klippy_state":"ready" if fixture.ready else "startup"}
                elif u.path == "/printer/objects/query":
                    result = {"status":fixture.data}
                elif u.path == "/server/history/list":
                    offset = int(parse_qs(u.query)["start"][0])
                    result = {"jobs":fixture.jobs[offset:offset+25]}
                else:
                    self.send_error(400)
                    return
                raw = json.dumps({"result":result}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = HTTPServer(("127.0.0.1",0), Handler)
        thread = threading.Thread(target=server.serve_forever,args=(.01,),daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.reader = MoonrakerReader()
        original = self.reader.http.open

        def local(url, timeout):
            self.assertEqual(timeout, 2)
            self.assertTrue(url.startswith("http://127.0.0.1:7125/"))
            self.assertIn(urlsplit(url).path, ("/printer/objects/query","/server/info","/server/history/list"))
            request = urllib.request.Request(url.replace(":7125/",f":{server.server_port}/"))
            self.assertEqual(request.get_method(), "GET")
            if self.fault == "timeout":
                raise TimeoutError
            return original(request,timeout=timeout)

        self.reader.http.open = local
        self.restart()
        self.addCleanup(lambda: self.j.close())

    def restart(self, boot="A"):
        if hasattr(self, "j"):
            self.j.close()
        self.j = Journal(self.path,boot)
        self.m = Monitor(self.j,self.reader,self.clock)

    def rows(self, sql):
        with closing(sqlite3.connect(self.path)) as conn:
            return conn.execute(sql).fetchall()

    def tick(self, dt=2):
        self.clock.advance(dt)
        return self.m.poll()

    def start(self):
        self.stats.update(state="printing",filename="private/test.gcode",total_duration=0)
        self.jobs.insert(0, job(len(self.jobs)+1,start=self.clock.wall))
        self.assertEqual(self.tick(0),2)

    def test_lifecycle_and_csv(self):
        self.data.update(extruder={"temperature":240,"target":240,"power":.6},
                         motion_report={"live_position":[10,20,30,99]},
                         bed_mesh={"profile_name":"ABS_100_11"})
        self.start()
        for state in ("paused","printing","complete"):
            self.stats["state"] = state
            if state == "complete":
                self.jobs[0]["status"]="completed"
            self.tick()
        self.restart()
        self.tick()
        self.assertEqual(self.rows("SELECT filename,state FROM runs"),[("test.gcode","complete")])
        self.assertEqual(self.rows("SELECT state FROM events WHERE kind='final'"),[("complete",)])
        self.assertEqual(self.rows("SELECT count(*) FROM events WHERE state='paused'"),[(1,)])
        self.assertEqual(self.rows("SELECT z,nozzle_target,layer,mesh FROM samples LIMIT 1"),
                         [(30,240,None,"ABS_100_11")])
        for cmd in ("status","jobs","export"):
            out = io.StringIO()
            report(self.path,cmd,1,"A",out)
            self.assertNotIn("private/",out.getvalue())
            self.assertTrue(out.getvalue())

    def test_repeat(self):
        self.start()
        self.clock.advance(30)
        self.jobs[0]["status"]="completed"
        self.start()
        self.assertEqual(self.rows("SELECT state FROM runs ORDER BY run_id"),[("complete",),("printing",)])

    def test_short_jobs_and_pagination(self):
        self.tick()
        self.jobs = [job(i,"completed",1000+i) for i in range(31,0,-1)]
        self.tick(60)
        self.tick(60)
        self.assertEqual(self.rows("SELECT count(*) FROM runs"),[(31,)])
        self.assertEqual(self.rows("SELECT count(*) FROM events WHERE kind='final'"),[(31,)])

    def test_timeout_and_reboot(self):
        self.start()
        self.fault = "timeout"
        self.assertEqual([self.tick() for _ in range(6)],[2,4,8,16,30,30])
        self.assertEqual(self.rows("SELECT state FROM runs"),[("printing",)])
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(1,)])
        self.restart("B")
        self.fault = None
        self.stats.update(state="standby",filename="")
        self.jobs.clear()
        self.tick()
        self.assertEqual(self.rows("SELECT state FROM runs"),[("unknown",)])
        self.assertEqual(self.rows("SELECT count(*) FROM events WHERE state='reboot'"),[(1,)])

    def test_history_error(self):
        self.fault = "/server/history/list"
        self.start()
        self.assertEqual(self.j.checkpoint()["history_ok"],0)
        self.fault = None
        self.tick(10)
        self.assertEqual(self.rows("SELECT count(history_key) FROM runs"),[(1,)])

    def test_restart_and_clock_jump(self):
        self.start()
        self.restart()
        self.clock.wall -= 600
        self.tick()
        self.assertEqual(self.rows("SELECT count(*) FROM runs"),[(1,)])
        self.assertEqual(self.rows("SELECT utc,mono FROM samples ORDER BY id"),[(1000,100),(402,102)])

    def test_idle_hot_and_batch(self):
        self.assertEqual(self.tick(),5)
        self.tick(55)
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(1,)])
        self.tick(5)
        self.data["heater_bed"]={"temperature":51}
        self.assertEqual(self.tick(2),2)
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(2,)])
        self.tick(13)
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(4,)])

    def test_readiness_and_redirect(self):
        self.ready = False
        self.tick()
        self.assertEqual(self.j.checkpoint()["source"],"not_ready")
        self.ready = True
        self.fault = "redirect"
        self.tick()
        self.assertNotIn("/forbidden",self.requests)
        self.assertEqual(self.j.checkpoint()["source"],"offline")
        self.fault = None
        self.tick()
        self.assertEqual(self.j.checkpoint()["source"],"online")

    def test_transaction(self):
        self.start()
        self.stats.update(state="cancelled")
        with patch.object(self.j,"flush",side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.tick()
        self.assertEqual(self.rows("SELECT state FROM runs"),[("printing",)])
        self.assertEqual(self.rows("SELECT count(*) FROM events WHERE kind='final'"),[(0,)])
        self.restart()
        self.jobs[0]["status"]="cancelled"
        self.tick()
        self.assertEqual(self.rows("SELECT state FROM runs"),[("cancelled",)])

    def test_no_backfill(self):
        self.jobs = [job(1,"completed",100)]
        self.tick()
        self.tick(60)
        self.assertEqual(self.rows("SELECT count(*) FROM runs"),[(0,)])
        self.jobs.insert(0,job(2,"completed",1020))
        self.tick(60)
        self.assertEqual(self.rows("SELECT started FROM runs"),[(1020,)])

    def test_reboot_without_history_does_not_resume(self):
        self.fault = "/server/history/list"
        self.start()
        self.restart("B")
        self.tick(30)
        self.assertEqual(self.rows("SELECT state FROM runs ORDER BY run_id"),[("unknown",),("printing",)])

    def test_recovery_with_history(self):
        self.start()
        self.fault = "timeout"
        self.tick()
        self.restart("B")
        self.jobs[0]["status"]="completed"
        self.stats.update(state="standby",filename="")
        self.fault = None
        self.tick(60)
        self.tick(60)
        self.assertEqual(self.rows("SELECT state FROM events WHERE kind='final'"),[("complete",)])

    def test_stale_after_outage(self):
        self.start()
        self.fault = "timeout"
        self.tick()
        buf = io.StringIO()
        report(self.path,"status",None,"A",buf)
        self.assertTrue(json.loads(buf.getvalue())["stale"])
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(1,)])

    def test_service_loop_and_final_flush(self):
        self.stats.update(state="printing",filename="private/test.gcode")
        self.jobs = [job(1)]
        clock = self.clock
        class Stop:
            def is_set(self):
                return clock.mono >= 119

            def wait(self, seconds):
                clock.advance(seconds)
                return self.is_set()

        from unittest.mock import Mock
        probe = Mock()
        probe.storage.return_value = (10**10,0)
        probe.read.return_value = dict.fromkeys("load ram_available soc free_bytes ro errors".split())
        collector = ProtectedCollector(self.path,"A",self.reader,clock,probe)
        collector.j = self.j
        collector.serve(Stop())
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(8,)])
        self.assertEqual(len(self.j.pending),2)
        self.restart()
        self.assertEqual(self.rows("SELECT count(*) FROM samples"),[(10,)])
        self.assertEqual(self.rows("PRAGMA integrity_check"),[("ok",)])
        self.assertEqual(self.rows("PRAGMA foreign_key_check"),[])

    def test_cli(self):
        self.start()
        for cmd in (["status"],["jobs"],["export","--run-id","1"]):
            with patch.object(sys,"argv",["s1-monitor","--db",str(self.path),*cmd]), \
                 patch.object(sys,"stdout",new_callable=io.StringIO) as stdout:
                main()
                out = stdout.getvalue()
                if cmd[0] == "export":
                    self.assertIn("run_id,utc,boot,mono",out)
                else:
                    self.assertEqual(json.loads(out)["run_id"],1)

    def test_delayed_history_and_same_name(self):
        self.fault = "/server/history/list"
        self.start()
        self.stats.update(state="complete",total_duration=20)
        self.jobs[0]["status"]="completed"
        self.tick(20)
        self.fault = None
        self.tick(10)
        self.start()
        self.assertEqual(self.rows("SELECT state FROM runs ORDER BY run_id"),[("complete",),("printing",)])

    def test_initial_completed_snapshot_is_not_a_second_run(self):
        self.stats.update(state="complete",filename="private/test.gcode",total_duration=61.8)
        self.jobs = [job(1,"completed",100)]
        self.tick()
        self.tick(60)
        self.restart()
        self.tick(60)
        self.assertEqual(self.rows("SELECT started,state FROM runs"),[(100,"complete")])
        self.assertEqual(self.rows("SELECT count(*) FROM events WHERE kind='final'"),[(1,)])

    def test_missing_fields(self):
        self.tick()
        self.assertEqual(self.rows("SELECT x,nozzle_temperature,enabled FROM samples"),[(None,None,None)])
        self.stats.clear()
        self.tick()
        self.assertEqual(self.j.checkpoint()["source"],"offline")


if __name__ == "__main__":
    unittest.main()

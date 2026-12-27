# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""D14. Local, read-only Moonraker collector for a single printer."""
import argparse
from collections import deque
from contextlib import suppress
import logging
import os
import shutil
import csv
import json
import math
import signal
import sqlite3
import sys
import time
import urllib.request
from http.client import HTTPException
from pathlib import Path
from threading import Event

ACTIVE = {"printing", "paused"}
FINAL = {"complete", "cancelled", "error", "interrupted"}
HISTORY = {"completed": "complete", "cancelled": "cancelled", "error": "error",
           "klippy_shutdown": "error", "klippy_disconnect": "interrupted",
           "interrupted": "interrupted", "in_progress": "printing"}
QUERY = ("/printer/objects/query?webhooks=state&print_stats=state,filename,info,"
         "print_duration,total_duration,filament_used&virtual_sdcard=progress,file_position"
         "&motion_report=live_position&extruder=temperature,target,power"
         "&heater_bed=temperature,target,power&bed_mesh=profile_name&fan=speed"
         "&heater_fan%20my_nozzle_fan=speed&filament_switch_sensor%20filament_sensor="
         "filament_detected,enabled")
BOOT = Path("/proc/sys/kernel/random/boot_id")
DEFAULT = Path("/var/lib/s1-monitor/monitor.sqlite3")


def number(x):
    return x if type(x) in (float, int) and abs(x) < 2**63 and math.isfinite(x) else None


def basename(value):
    return value.replace(chr(92), "/").split("/")[-1][:255] if isinstance(value, str) else ""


def obj(d, name):
    v = d.get(name)
    return v if isinstance(v, dict) else {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class NotReady(Exception):
    pass


class MoonrakerReader:
    def __init__(self):
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def _get(self, path):
        with self.http.open("http://127.0.0.1:7125" + path, timeout=2) as reply:
            raw = reply.read(4_194_305)
        if len(raw) > 4_194_304:
            raise ValueError("oversized response")
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get("result"), dict):
            raise ValueError("missing result")
        return data["result"]

    def snapshot(self, connecting):
        if connecting and self._get("/server/info").get("klippy_state") != "ready":
            raise NotReady
        s = obj(self._get(QUERY), "status")
        if obj(s, "webhooks").get("state") != "ready":
            raise NotReady
        p = obj(s, "print_stats")
        state = p.get("state")
        if not isinstance(state, str) or state not in ACTIVE | FINAL | {"standby"}:
            raise ValueError("missing job state")
        name = basename(p.get("filename"))
        if state in ACTIVE and not name:
            raise ValueError("missing active filename")
        sd = obj(s, "virtual_sdcard")
        pos = obj(s, "motion_report").get("live_position")
        xyz = pos[:3] if isinstance(pos, list) and len(pos) >= 3 else [None]*3
        sensor = obj(s, "filament_switch_sensor filament_sensor")
        info = obj(p, "info")
        values = dict(duration=p.get("print_duration"), elapsed=p.get("total_duration"),
                      used=p.get("filament_used"), layer=info.get("current_layer"),
                      layers=info.get("total_layer"), progress=sd.get("progress"),
                      file_position=sd.get("file_position"), x=xyz[0], y=xyz[1], z=xyz[2],
                      fan=obj(s, "fan").get("speed"),
                      pc0=obj(s, "heater_fan my_nozzle_fan").get("speed"))
        for key, prefix in (("extruder", "nozzle"), ("heater_bed", "bed")):
            for field in ("temperature", "target", "power"):
                values[prefix+"_"+field] = obj(s, key).get(field)
        row = {k: number(v) for k, v in values.items()}
        for key in ("filament_detected", "enabled"):
            row[key] = sensor.get(key) if type(sensor.get(key)) is bool else None
        row["mesh"] = basename(obj(s, "bed_mesh").get("profile_name")) or None
        return state, name, row

    def history(self, cursor):
        # Include the cursor itself: its in_progress status can change in place.
        records = {}
        offset = 0
        while True:
            result = self._get(f"/server/history/list?limit=25&start={offset}&order=desc")
            jobs = result.get("jobs")
            if not isinstance(jobs, list):
                raise ValueError("missing history")
            before = len(records)
            for job in jobs:
                if not isinstance(job, dict):
                    raise ValueError("invalid history")
                start = number(job.get("start_time"))
                name = basename(job.get("filename"))
                jid = job.get("job_id")
                status = job.get("status")
                if not name or start is None or not isinstance(jid, str) or not isinstance(status, str):
                    raise ValueError("incomplete history")
                key = json.dumps([jid, start, name], separators=(",", ":"))
                records[key] = (name, start, HISTORY.get(status, "unknown"), status[:64])
                if key == cursor or cursor is None:
                    return records
            if len(jobs) < 25:
                return records
            if before == len(records) or offset >= 2500:
                raise ValueError("history pagination stalled")
            offset += len(jobs)


SCHEMA = """
BEGIN;
CREATE TABLE runs(
 run_id INTEGER PRIMARY KEY AUTOINCREMENT, history_key TEXT UNIQUE,
 filename TEXT NOT NULL, started REAL, state TEXT NOT NULL, raw_status TEXT,
 observed REAL, elapsed REAL);
CREATE TABLE samples(
 id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs, utc REAL, boot TEXT, mono REAL,
 state TEXT, duration REAL, elapsed REAL, used REAL, layer INTEGER, layers INTEGER,
 progress REAL, file_position INTEGER, x REAL, y REAL, z REAL, fan REAL, pc0 REAL,
 nozzle_temperature REAL, nozzle_target REAL, nozzle_power REAL,
 bed_temperature REAL, bed_target REAL, bed_power REAL,
 filament_detected INTEGER, enabled INTEGER, mesh TEXT);
CREATE INDEX samples_run ON samples(run_id,id);
CREATE TABLE events(
 event_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER REFERENCES runs,
 utc REAL, boot TEXT, mono REAL, kind TEXT, state TEXT, source TEXT);
CREATE UNIQUE INDEX one_final ON events(run_id) WHERE kind='final';
CREATE TABLE host_health(id INTEGER PRIMARY KEY, utc REAL, boot TEXT, mono REAL,
 load REAL, ram_available INTEGER, soc REAL, free_bytes INTEGER, ro INTEGER, errors INTEGER);
CREATE TABLE checkpoint(
 id INTEGER PRIMARY KEY CHECK(id=1), boot TEXT, mono REAL, utc REAL, source TEXT,
 run_id INTEGER REFERENCES runs, cursor TEXT, history_ok INTEGER);
INSERT INTO checkpoint(id,source,history_ok) VALUES(1,'starting',1);
PRAGMA user_version=1;
COMMIT;
"""


class Journal:
    def __init__(self, path, boot):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = db = sqlite3.connect(path, timeout=1)
        try:
            self._initialize(db, boot)
        except BaseException:
            db.close()
            raise

    def _initialize(self, db, boot):
        db.row_factory = sqlite3.Row
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1) or (not version and db.execute(
                "SELECT 1 FROM sqlite_master LIMIT 1").fetchone()):
            raise ValueError("unsupported database")
        db.execute("PRAGMA foreign_keys=ON")
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise ValueError("WAL required")
        db.execute("PRAGMA synchronous=FULL")
        if not version:
            db.executescript(SCHEMA)
        db.executescript("""
            CREATE INDEX IF NOT EXISTS samples_time ON samples(utc);
            CREATE INDEX IF NOT EXISTS events_time ON events(utc);
            CREATE INDEX IF NOT EXISTS events_run ON events(run_id);
            CREATE INDEX IF NOT EXISTS health_time ON host_health(utc);
        """)
        db.execute("PRAGMA journal_size_limit=4194304")
        self.failed = []
        self.boot = boot
        self.pending = []
        self.changed = False

    def checkpoint(self):
        return self.db.execute("SELECT * FROM checkpoint").fetchone()

    def event(self, kind, state, source="monitor", run=None):
        self.db.execute("INSERT INTO events(run_id,utc,boot,mono,kind,state,source)"
                        " VALUES(?,?,?,?,?,?,?)", (run, *self.stamp, kind, state, source))
        self.changed = True

    def insert_samples(self, rows):
        if rows:
            keys = ",".join(rows[0])
            self.db.executemany(f"INSERT INTO samples({keys}) VALUES("
                                + ",".join(":"+k for k in rows[0]) + ")", rows)

    def flush(self):
        if self.pending:
            self.insert_samples(self.pending)
            self.db.executemany("UPDATE runs SET elapsed=:elapsed,observed=:utc WHERE run_id=:run_id",
                                self.pending)
            self.db.execute("UPDATE checkpoint SET utc=:utc,mono=:mono,boot=:boot", self.pending[-1])
        self.db.commit()
        self.pending.clear()
        self.changed = False

    def close(self):
        try:
            self.flush()
        finally:
            self.db.close()


class JobTracker:
    def __init__(self, journal):
        self.j = journal
        self.db = journal.db

    def get(self, run):
        return self.db.execute("SELECT * FROM runs WHERE run_id=?", (run,)).fetchone()

    def transition(self, run, state, source):
        old = self.get(run)["state"]
        if old == state or old in FINAL:
            return
        self.db.execute("UPDATE runs SET state=? WHERE run_id=?", (state, run))
        self.j.event("final" if state in FINAL else "state", state, source, run)

    def create(self, name, start, state, source):
        run = self.db.execute("INSERT INTO runs(filename,started,state) VALUES(?,?,'new')",
                              (name, start)).lastrowid
        self.transition(run, state, source)
        return run

    def reconcile(self, records, name, state, start, current):
        for key, (filename, when, status, raw) in reversed(records.items()):
            row = self.db.execute("SELECT * FROM runs WHERE history_key=?", (key,)).fetchone()
            if row is None:
                # Bind only an unambiguous time match, never a filename alone.
                matches = self.db.execute("SELECT * FROM runs WHERE history_key IS NULL"
                                          " AND filename=? AND abs(started-?)<=3", (filename, when)).fetchall()
                if len(matches) == 1 and sum(n == filename and abs(t-matches[0]["started"]) <= 3
                                             for n,t,_,_ in records.values()) == 1:
                    run = matches[0]["run_id"]
                else:
                    run = self.create(filename, when, status if status in FINAL else "unknown", "history")
                self.db.execute("UPDATE runs SET history_key=? WHERE run_id=?", (key, run))
            else:
                run = row["run_id"]
            self.db.execute("UPDATE runs SET raw_status=? WHERE run_id=? AND raw_status IS NOT ?",
                            (raw, run, raw))
            if status in FINAL:
                self.transition(run, status, "history")
        if not records:
            return None
        latest = next(iter(records))
        filename, when, status, _ = records[latest]
        if filename != name:
            return None
        linked = self.db.execute("SELECT run_id,state FROM runs WHERE history_key=?", (latest,)).fetchone()
        # A previous completion can still be the newest history entry during a new start.
        if current != linked["run_id"] and start is not None and abs(when-start) > 3:
            return None
        if state in ACTIVE and status == "printing" and linked["state"] not in FINAL:
            return linked["run_id"]
        if state in FINAL and status == state:
            return linked["run_id"]
        return None

    def observe(self, current, state, name, elapsed, records, reboot=False):
        now = self.j.stamp[0]
        # On cold start a terminal snapshot may be hours old. Only a live job
        # has an elapsed duration relative to the observation time.
        start = now-elapsed if elapsed is not None and state in ACTIVE else None
        candidate = self.reconcile(records, name, state, start, current)
        old = self.get(current)
        if reboot and old and state in ACTIVE:
            if old["state"] not in FINAL:
                self.transition(current, "unknown", "monitor")
            if candidate == current:
                candidate = None
            current = old = None
        if old and old["state"] not in FINAL:
            if (state == "standby" or name != old["filename"] or
                    (candidate and candidate != current) or
                    (state in ACTIVE and elapsed is not None and old["elapsed"] is not None
                     and elapsed + 0.1 < old["elapsed"])):
                self.transition(current, "unknown", "monitor")
                current = None
        if state == "standby" or not name:
            return None
        if candidate:
            current = candidate
        elif not current or old["filename"] != name or (old["state"] in FINAL and state in ACTIVE):
            current = self.create(name, start, state, "snapshot")
        self.transition(current, state, "snapshot")
        return current

READ_ERRORS = (OSError, HTTPException, ValueError, RecursionError)


class Monitor:
    def __init__(self, journal, reader, clock=time):
        self.j = journal
        self.reader = reader
        self.clock = clock
        self.tracker = JobTracker(journal)
        self.first = True
        self.reboot = journal.checkpoint()["boot"] not in (None, journal.boot)
        self.backoff = 2
        self.next_history = self.next_sample = self.next_commit = 0
        self.last = self.previous = None

    def poll(self):
        try:
            return self._poll()
        except BaseException:
            with suppress(sqlite3.Error):
                self.j.db.rollback()
            self.j.failed = self.j.pending[:]
            self.j.pending.clear()
            raise

    def _poll(self):
        j = self.j
        cp = j.checkpoint()
        current = cp["run_id"]
        old = self.tracker.get(current)
        connecting = self.first or cp["source"] != "online"
        try:
            state, name, data = self.reader.snapshot(connecting)
            source = "online"
        except NotReady:
            source = "not_ready"
        except READ_ERRORS:
            source = "offline"
        now = self.clock.monotonic()
        j.stamp = (self.clock.time(), j.boot, now)
        if self.first:
            j.event("session", "start" if not cp["boot"] else
                    ("restart" if cp["boot"] == j.boot else "reboot"), run=current)
            if cp["boot"] and cp["source"] == "online":
                j.event("gap", "session_break", run=current)
            self.first = False
        if source != cp["source"] or (connecting and source == "online"):
            j.event("source", source, run=current)
        if source != "online":
            if j.changed:
                j.db.execute("UPDATE checkpoint SET source=?", (source,))
                j.flush()
            delay = self.backoff
            self.backoff = min(delay*2, 30)
            return delay

        self.backoff = 2
        signature = (state, name)
        elapsed = data["elapsed"]
        reset = (old and old["elapsed"] is not None and elapsed is not None
                 and elapsed + 0.1 < old["elapsed"])
        if self.previous and state == 'printing' and self.last == (state, name):
            previous_time, previous_elapsed = self.previous
            if previous_elapsed is not None and elapsed is not None:
                reset = reset or elapsed < previous_elapsed + now-previous_time - 3
        self.previous = (now, elapsed)
        changed = connecting or self.last != signature or reset
        records = {}
        history_ok = cp["history_ok"]
        cursor = cp["cursor"]
        if changed or now >= self.next_history:
            try:
                records = self.reader.history(cursor)
                cursor = next(iter(records), cursor if cursor is not None else "")
                history_ok = True
            except READ_ERRORS:
                history_ok = False
            if history_ok != cp["history_ok"]:
                j.event("history", "online" if history_ok else "unavailable", run=current)
            self.next_history = now + (60 if history_ok else 10)

        # Do not backfill jobs that ended before monitoring was installed.
        if cp["cursor"] is None and state == "standby" and not current:
            records = {}
        elif cp["cursor"] in records and not j.db.execute(
                "SELECT 1 FROM runs WHERE history_key=?", (cp["cursor"],)).fetchone():
            records.pop(cp["cursor"])
        if changed or records:
            current = self.tracker.observe(current, state, name, elapsed, records, self.reboot)
            self.reboot = False
        self.last = signature
        fast = fast_poll(state, data)
        if changed or fast or now >= self.next_sample or j.changed:
            j.pending.append(dict(utc=j.stamp[0], boot=j.boot, mono=now, state=state,
                                  run_id=current, **data))
            self.next_sample = now+60
        if changed or j.changed or cursor != cp["cursor"]:
            j.db.execute("UPDATE checkpoint SET source=?,run_id=?,cursor=?,history_ok=?",
                         (source,current,cursor,history_ok))
        if (changed or j.changed or records or cursor != cp["cursor"]
                or (not fast and j.pending) or now >= self.next_commit):
            j.flush()
            self.next_commit = now+15
        return 2 if fast else 5


MIB = 1024**2
DAY = 86400


def footprint(path):
    total = 0
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            total += Path(str(path)+suffix).stat().st_size
        except FileNotFoundError:
            pass
    return total


class HostProbe:
    def __init__(self, path, root=Path("/")):
        self.directory = path.resolve().parent
        self.root = root

    def storage(self):
        free = shutil.disk_usage(self.directory).free
        ro = None
        if hasattr(os, "statvfs"):
            fs = os.statvfs(self.directory)
            ro = int(bool(fs.f_flag & os.ST_RDONLY))
        return free, ro

    def read(self, free, ro):
        data = dict(load=None, ram_available=None, soc=None, free_bytes=free, ro=ro, errors=None)
        with suppress(OSError, IndexError, ValueError):
            data["load"] = number(float((self.root/"proc/loadavg").read_text().split()[0]))
        with suppress(OSError, IndexError, ValueError):
            for line in (self.root/"proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    data["ram_available"] = number(int(line.split()[1])*1024)
                    break
        for zone in sorted((self.root/"sys/class/thermal").glob("thermal_zone*")):
            with suppress(OSError, ValueError):
                label = (zone/"type").read_text().lower()
                if "cpu" in label or "soc" in label:
                    data["soc"] = number(float((zone/"temp").read_text())/1000)
                    break
        # Resolve the actual backing partition, including bind mounts.
        if hasattr(os, "major"):
            dev = self.directory.stat().st_dev
            name = f"{os.major(dev)}:{os.minor(dev)}"
            data["errors"] = self.errors(name)
        return data

    def errors(self, device):
        with suppress(OSError, ValueError):
            partition = (self.root/"sys/dev/block"/device).resolve(strict=True).name
            return number(int((self.root/"sys/fs/ext4"/partition/"errors_count").read_text()))
        return None


def rotate(db, utc, pressure, low_water=390*MIB):
    # Keep transactions bounded and reuse freed pages instead of full VACUUM.
    page = db.execute("PRAGMA page_size").fetchone()[0]
    used = page*(db.execute("PRAGMA page_count").fetchone()[0] -
                 db.execute("PRAGMA freelist_count").fetchone()[0])
    with db:
        if pressure and used >= low_water:
            db.execute("DELETE FROM samples WHERE id IN (SELECT id FROM samples ORDER BY id LIMIT 512)")
        for table, key, days in (("samples","id",14), ("host_health","id",14), ("events","event_id",90)):
            db.execute(f"DELETE FROM {table} WHERE {key} IN "
                       f"(SELECT {key} FROM {table} WHERE utc < ? ORDER BY utc LIMIT 512)",
                       (utc-days*DAY,))
        db.execute("""DELETE FROM runs WHERE run_id IN (
            SELECT run_id FROM runs r WHERE coalesce(observed,started) < ?
            AND state NOT IN ('printing','paused')
            AND run_id IS NOT (SELECT run_id FROM checkpoint)
            AND NOT EXISTS(SELECT 1 FROM samples s WHERE s.run_id=r.run_id)
            AND NOT EXISTS(SELECT 1 FROM events e WHERE e.run_id=r.run_id) LIMIT 64)""",
                   (utc-90*DAY,))
    if pressure:
        # A long reader must not stall monitoring.
        db.execute("PRAGMA busy_timeout=0")
        try:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        finally:
            db.execute("PRAGMA busy_timeout=1000")


class ProtectedCollector:
    """Own the connection lifecycle and isolate storage failures from sampling."""
    def __init__(self, path, boot, reader, clock=time, probe=None):
        self.path, self.boot, self.reader, self.clock = path, boot, reader, clock
        self.probe = probe or HostProbe(path)
        self.j = self.monitor = None
        self.buffer = deque(maxlen=120)
        self.lost = 0
        self.reason = None
        self.started = False
        self.retry = self.health = self.warn = self.next_read = 0
        self.delay = 2
        self.previous_errors = None

    def keep(self, row):
        if len(self.buffer) == self.buffer.maxlen:
            self.lost += 1
        self.buffer.append(dict(row, run_id=None))

    def suspend(self, reason):
        now = self.clock.monotonic()
        if self.j:
            with suppress(sqlite3.Error):
                self.j.db.rollback()
            for row in self.j.failed + self.j.pending:
                self.keep(row)
            self.j.failed.clear()
            self.j.pending.clear()
            self.j.changed = False
        self.monitor = None
        self.retry = now+60
        if self.reason is None:
            self.gap_start = (self.clock.time(), self.boot, now)
        self.reason = reason
        if now >= self.warn:
            logging.warning("Storage suspended: %s, dropped=%d", reason, self.lost)
            self.warn = now+300

    def sample_only(self):
        now = self.clock.monotonic()
        if now >= self.next_read:
            try:
                state, _, values = self.reader.snapshot(False)
                self.keep(dict(values, utc=self.clock.time(), mono=now, boot=self.boot, state=state))
                self.delay = 2 if fast_poll(state, values) else 5
            except (NotReady, *READ_ERRORS):
                self.delay = min(30, self.delay*2)
            self.next_read = self.clock.monotonic()+self.delay
        return max(0, min(self.retry, self.next_read)-self.clock.monotonic())

    def recover(self):
        j = self.j
        j.stamp = self.gap_start
        j.event("storage_gap", self.reason)
        j.stamp = (self.clock.time(), self.boot, self.clock.monotonic())
        j.event("storage_recovered", f"saved={len(self.buffer)} dropped={self.lost}")
        # Replay observations only. Do not advance the last confirmed job or cursor.
        j.insert_samples(self.buffer)
        j.flush()
        self.buffer.clear()
        self.lost = 0
        self.reason = None
        self.health = 0

    def check_limits(self):
        free, ro = self.probe.storage()
        size = footprint(self.path)
        reason = None
        if ro:
            reason = "read_only"
        elif free < 2048*MIB or (self.reason and free <= 3072*MIB):
            reason = "low_space"
        elif size >= (450 if self.reason else 512)*MIB:
            reason = "budget"
        return free, ro, size, reason

    def poll(self):
        now = self.clock.monotonic()
        if self.reason and now < self.retry:
            return self.sample_only()
        try:
            free, ro, size, reason = self.check_limits()
            if reason:
                self.suspend(reason)
                return self.sample_only()
            if self.j is None:
                self.j = Journal(self.path, self.boot)
            j = self.j
            if self.reason:
                self.recover()
            if now >= self.health:
                health = self.probe.read(free, ro)
                j.flush()
                j.stamp = (self.clock.time(), self.boot, now)
                j.db.execute("INSERT INTO host_health(utc,boot,mono,load,ram_available,soc,"
                             "free_bytes,ro,errors) VALUES(?,?,?,?,?,?,?,?,?)",
                             (*j.stamp, *(health[k] for k in ("load","ram_available","soc",
                                                             "free_bytes","ro","errors"))))
                count = health["errors"]
                if count and count != self.previous_errors:
                    j.event("ext4_errors", str(count))
                j.flush()
                self.previous_errors = count
                rotate(j.db, self.clock.time(), size >= 400*MIB)
                self.health = now+60
            if self.monitor is None:
                self.monitor = Monitor(j, self.reader, self.clock)
                if self.started:
                    self.monitor.first = False
            delay = self.monitor.poll()
            self.started = True
            return delay
        except (sqlite3.OperationalError, OSError) as exc:
            self.suspend(getattr(exc, "sqlite_errorname", None) or type(exc).__name__)
            return self.sample_only()
        except (sqlite3.DatabaseError, ValueError):
            logging.critical("Database requires inspection. Automatic replacement disabled.")
            raise

    def serve(self, stop):
        while not stop.is_set():
            start = self.clock.monotonic()
            delay = self.poll()
            now = self.clock.monotonic()
            deadline = now+delay if not self.monitor or self.monitor.backoff > 2 else start+delay
            if self.monitor and self.j.pending and self.monitor.next_commit < deadline:
                if stop.wait(max(0, self.monitor.next_commit-now)):
                    break
                try:
                    reason = self.check_limits()[-1]
                    if reason:
                        self.suspend(reason)
                    else:
                        self.j.flush()
                        self.monitor.next_commit = self.clock.monotonic()+15
                except (sqlite3.OperationalError, OSError):
                    self.suspend("flush_failed")
            stop.wait(max(0, deadline-self.clock.monotonic()))

    def close(self):
        if self.j:
            if self.j.pending:
                try:
                    reason = self.check_limits()[-1]
                    if reason:
                        self.suspend(reason)
                except OSError:
                    self.suspend("storage_unavailable")
            self.j.close()
        if self.reason:
            logging.warning("Stopping with %d volatile samples, dropped=%d", len(self.buffer), self.lost)


def fast_poll(state, data):
    return state in ACTIVE or any((data[k+"_target"] or 0) > 0 or
                                  (data[k+"_temperature"] or 0) > 50 for k in ("bed","nozzle"))



def report(path, command, run, boot, output):
    db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("unsupported schema")
        if command == "export":
            # Release each read transaction before writing to a possibly slow pipe.
            last_id = 0
            limit = db.execute("SELECT max(id) FROM samples WHERE run_id=?", (run,)).fetchone()[0]
            writer = csv.writer(output, lineterminator="\n")
            while True:
                cursor = db.execute("SELECT * FROM samples WHERE run_id=? AND id>? AND id<=?"
                                    " ORDER BY id LIMIT 256", (run, last_id, limit))
                page = cursor.fetchall()
                if not last_id:
                    writer.writerow([d[0] for d in cursor.description])
                if not page:
                    break
                last_id = page[-1]["id"]
                writer.writerows(page)
        elif command == "jobs":
            for row in db.execute("SELECT * FROM runs ORDER BY run_id DESC LIMIT 100").fetchall():
                print(json.dumps(dict(row)), file=output)
        else:
            cp = dict(db.execute("SELECT * FROM checkpoint").fetchone())
            age = time.monotonic()-cp["mono"] if cp["boot"] == boot and cp["mono"] is not None else None
            cp.update(age=age, stale=age is None or not 0 <= age < 15 or cp["source"] != "online")
            last = db.execute("SELECT * FROM samples ORDER BY id DESC LIMIT 1").fetchone()
            cp["sample"] = dict(last) if last else None
            health = db.execute("SELECT * FROM host_health ORDER BY id DESC LIMIT 1").fetchone()
            cp["health"] = dict(health) if health else None
            cp["storage_bytes"] = footprint(path)
            print(json.dumps(cp), file=output)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("collect", "status", "jobs", "export"):
        sub = commands.add_parser(name)
        if name == "export":
            sub.add_argument("--run-id", type=int, required=True)
    args = parser.parse_args()
    boot = BOOT.read_text().strip() if BOOT.exists() else None
    if args.command != "collect":
        report(args.db, args.command, getattr(args, "run_id", None), boot, sys.stdout)
        return
    if not boot:
        parser.error("Linux boot_id required")
    import fcntl
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with args.db.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop = Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
        collector = ProtectedCollector(args.db, boot, MoonrakerReader())
        try:
            collector.serve(stop)
        finally:
            collector.close()


if __name__ == "__main__":
    main()

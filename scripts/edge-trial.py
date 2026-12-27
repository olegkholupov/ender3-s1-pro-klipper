# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Build a temporary allowlist in an isolated copy and test it without a printer."""
import logging
import importlib
import shutil
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
stage = Path(sys.argv[1]).resolve()
if not __debug__ or stage.exists():
    raise SystemExit("Use a new staging folder and enable assertions")
shutil.copytree(root / "klipper", stage / "klipper")
jobs = {"D11_2_Right.gcode": "196,8,225,180", "D11_3_Rear.gcode": "10,170,198,225",
        "D11_4_Corner.gcode": "196,170,225,225"}


def patch(source):
    def edit(old, new):
        nonlocal source
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    edit("{% if edge and not s.edges_verified %}", """{% set allowed = """ + repr(jobs) + """ %}
    {% set trial = params.EDGE_TEST|default('') == 'YES' %}
    {% if trial and (not edge or job not in allowed or allowed.get(job) != box or mat != 'ABS' or bed != 100 or nozzle != 240 or mode != 'ASK') %}
        {action_raise_error("D11 edge trial mismatch")}
    {% endif %}
    {% if edge and not s.edges_verified and not trial %}""")
    edit("estimated_print_time+120,warm]","estimated_print_time+120,warm,trial]")
    edit("if (not warm or key == 'ABS_100_11') and key != 'ABS_100' and mode", "if (not trial and not warm or key == 'ABS_100_11') and key != 'ABS_100' and mode")
    edit("{% if not warm and mode != 'PROFILE' %}", "{% if not trial and not warm and mode != 'PROFILE' %}")
    edit("{% elif (k == 'FULL'", """{% elif t[9] and k != 'ABS_100_11' %}
        {action_raise_error("D11 trial requires ABS_100_11")}
    {% elif (k == 'FULL'""")
    edit("or not s.choice or printer.gcode_move", "or not s.choice or (t[9] and s.choice != 'ABS_100_11') or printer.gcode_move")
    return source


macro = stage / "klipper/macros/start.cfg"
macro.write_bytes(patch(macro.read_text(encoding="utf8")).encode())
test = importlib.import_module("test-start-print")
test.stand.ROOT = stage
logging.disable(logging.CRITICAL)
result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(test))
if not result.wasSuccessful():
    raise SystemExit(1)
for job, area in jobs.items():
    cycle = test.Cycle()
    cycle.setUp()
    args = test.ARGS.replace("40,40,150,160", area) + " MESH=ASK"
    select = "MESH_SELECT JOB=" + job + args
    trial = select + " EDGE_TEST=YES"
    for bad in (select, trial.replace(job, "part.gcode"), trial.replace(area, "5,5,225,225"),
                trial.replace("BED=100", "BED=99"), trial.replace("240", "245"),
                trial.replace("ABS", "PLA"), trial.replace("ASK", "FULL")):
        cycle.assertRaises(test.Error, cycle.p.run, bad)
    cycle.p.run(trial)
    cmd = "_S_ONE_CHOOSE TOKEN=" + str(cycle.p.objects["gcode_macro MESH_SELECT"].variables["seq"]) + " USE="
    cycle.assertRaises(test.Error, cycle.p.run, cmd+"FULL")
    cycle.p.run(cmd+"ABS_100_11")
    cycle.start(args,job)
    state = cycle.p.objects["gcode_macro MESH_SELECT"].variables
    assert not state["ticket"] and not state["edges_verified"]
    print("PASS",job)
if len(sys.argv) == 3:
    live = Path(sys.argv[2]).read_text(encoding="utf8")
    original = (root/"klipper/macros/start.cfg").read_text(encoding="utf8")
    assert [l for l in live.splitlines() if not l.startswith("variable_catalog:")] == [
        l for l in original.splitlines() if not l.startswith("variable_catalog:")]
    (stage/"start-trial.cfg").write_bytes(patch(live).encode())

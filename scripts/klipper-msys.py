# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Normalize Windows tool version lines when building Klipper via MSYS2."""
from pathlib import Path
import runpy
import sys

sys.argv.pop(0)
script = Path(sys.argv[0])
sys.path[0] = str(script.resolve().parent)
if script.name == "buildcommands.py":
    source = script.read_bytes()
    target = b"""check_output("%s --version" % (tool,)).split('\\n')[0]"""
    if source.count(target) != 1:
        raise RuntimeError("Review upstream tool_versions before using this adapter")
    source = source.replace(target, target + b".rstrip('\\r')")
    exec(compile(source, str(script), "exec"), {"__name__": "__main__", "__file__": str(script)})
else:
    runpy.run_path(str(script), run_name="__main__")

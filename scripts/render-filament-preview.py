# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Generate prompt messages in memory, never send printer commands."""
import importlib
import json

fixture = importlib.import_module("test-print-macros")
result = []
for command in ("M600","PAUSE\nFILAMENT_RUNOUT"):
    p = fixture.FakePrinter()
    if "RUNOUT" in command:
        p.state[fixture.SENSOR]["filament_detected"] = False
    p.run(command)
    result.append([msg for msg in p.messages if msg.startswith("// action:prompt_")])
print(json.dumps(result))


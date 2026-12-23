#!/bin/bash
# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
set -eu
cd "$(dirname "$0")"
test -f klipper.dict
test -f klipper/printer.cfg
grep -qx 'serial: /dev/serial/by-id/UNCONFIGURED-S1-PRO' klipper/overrides/mcu.cfg
test -d /home/klipper/printer_data/gcodes
"$HOME/klippy-env/bin/python" check-stage5.py
printf '%s\n' M115 STATUS HELP GET_POSITION BED_MESH_OUTPUT >input.gcode
timeout 35 "$HOME/klippy-env/bin/python" "$HOME/klipper/klippy/klippy.py" klipper/printer.cfg -i input.gcode -o output.bin -d klipper.dict -l offline.log >console.txt 2>&1 || { tail -15 offline.log; exit 1; }
test -s output.bin
grep -q 'Exiting (print time' offline.log
if grep -Ei 'Traceback|Config error|Unknown command|Error loading|Internal error|Printer is shutdown|^!!' offline.log console.txt; then exit 1; fi
echo "PASS Klipper file output: $(stat -c %s output.bin) bytes"

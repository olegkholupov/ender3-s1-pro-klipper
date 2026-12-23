# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Prepare an overlay from a verified live backup, retaining the autosave block."""
from pathlib import Path
import hashlib
import sys
import tarfile

root = Path(__file__).resolve().parents[1]
folder = root / "backup" / sys.argv[1]
archive = folder / "config.tar"
if hashlib.sha256(archive.read_bytes()).hexdigest() != sys.argv[2]:
    raise ValueError("Backup digest mismatch")
stage = folder / "overlay"
stage.mkdir(exist_ok=True)
with tarfile.open(archive) as tar:
    def live(name):
        return tar.extractfile("config/"+name).read()

    def patch(data, before, after):
        if data.count(before) != 1:
            raise ValueError(before)
        return data.replace(before, after)

    original = live("printer.cfg")
    data = patch(original,b"[include macros/print.cfg]",
                 b"[include macros/start.cfg]\n[include macros/mesh.cfg]\n[include macros/print.cfg]")
    data = patch(data,b"[include macros/service.cfg]",
                 b"[include macros/service.cfg]\n[include macros/dialogs.cfg]")
    for section in ("virtual_sdcard","idle_timeout"):
        start = ("["+section+"]").encode()
        target = (root/"klipper/printer.cfg").read_bytes().replace(b"\r\n",b"\n")
        def block(buf):
            return buf[buf.index(start):buf.index(b"\n\n",buf.index(start))]
        if not block(target).startswith(block(data)):
            raise ValueError("Unexpected live section")
        data = patch(data,block(data),block(target))
    assert data[data.index(b"#*#"):]==original[original.index(b"#*#"):]
    hardware = patch(live("hardware/s1-pro.cfg"),b"switch_pin: ^!PC15\n",
                     b"switch_pin: ^!PC15\nrunout_gcode:\n    FILAMENT_RUNOUT\ninsert_gcode:\n    _S_ONE_INSERT\n")
    assert hardware == (root/"klipper/hardware/s1-pro.cfg").read_bytes().replace(b"\r\n",b"\n")
    files = {"printer.cfg":data,"hardware/s1-pro.cfg":hardware}
    for name in ("start","mesh","print","service","dialogs"):
        path = "macros/"+name+".cfg"
        files[path] = (root/"klipper"/path).read_bytes().replace(b"\r\n",b"\n")
    for path, content in files.items():
        dest = stage/path
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(content)
    (folder/"overlay.sha256").write_text("".join(
        hashlib.sha256(content).hexdigest()+"  "+path+"\n" for path,content in files.items()
    ),encoding="ascii",newline="\n")
    print("Overlay files",len(files),"autosave SHA256",hashlib.sha256(data[data.index(b"#*#"):]).hexdigest())


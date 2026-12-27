# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Build a separate D11 candidate from the verified pre-D11 snapshot."""
import hashlib
from pathlib import Path
import re
import sys
import tarfile

root = Path(__file__).resolve().parents[1]
source = root / 'backup/pre-d11-20261226-165411/config.tar'
if hashlib.sha256(source.read_bytes()).hexdigest() != 'a11424b4c01d4167dd4b297e811a26cb15bd7b57f17bf90a976e14eacd7cf927':
    raise ValueError('Snapshot mismatch')
dest = Path(sys.argv[1])
files = {}
with tarfile.open(source) as archive:
    for name in ['printer.cfg', 'overrides/mcu.cfg']:
        files[name] = archive.extractfile('config/' + name).read()
# Do not leave obsolete calibration profiles selectable from the UI.
parts = re.split(rb'(?m)(?=^#\*# \[)', files['printer.cfg'])
removed = [p for p in parts if p.startswith(b'#*# [bed_mesh ')]
if len(removed) != 2 or not all(any(p.startswith(b'#*# [bed_mesh '+k+b']') for p in removed)
                                for k in (b'default', b'ABS_100')):
    raise ValueError('Unexpected stored meshes')
files['printer.cfg'] = b''.join(p for p in parts if p not in removed)
for key in (b'bltouch', b'extruder', b'heater_bed', b'input_shaper'):
    if b'#*# ['+key+b']' not in files['printer.cfg']:
        raise ValueError('Missing saved section')
for name in ['hardware/s1-pro.cfg', 'macros/start.cfg', 'macros/mesh.cfg',
             'macros/print.cfg', 'macros/service.cfg', 'macros/dialogs.cfg']:
    files[name] = (root/'klipper'/name).read_bytes().replace(b'\r\n', b'\n')
dest.mkdir(parents=True, exist_ok=False)
for name, data in files.items():
    path = dest/'klipper'/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
(dest/'manifest.sha256').write_text(''.join(hashlib.sha256(data).hexdigest()+'  klipper/'+name+'\n'
                                           for name, data in files.items()), encoding='ascii', newline='\n')
print('Prepared',len(files),'files in',dest)

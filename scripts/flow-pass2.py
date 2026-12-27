# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
from pathlib import Path
import subprocess as sp, json, zipfile, os, re, tempfile
import xml.etree.ElementTree as ET
if not __debug__:
    raise RuntimeError("Run without -O so validation is enabled")
root=Path(__file__).resolve().parents[1]
base=root/'orca'/'d11'
out=base/'flow-pass2'
out.mkdir(exist_ok=True)
exe=Path(os.environ['ProgramFiles'])/'OrcaSlicer/orca-slicer.exe'
model=exe.parent/'resources/calib/filament_flow/flowrate-test-pass2.3mf'
tmp=tempfile.TemporaryDirectory()
work=Path(tmp.name)
def run(*a):
    p=sp.run([exe,'--strict','--datadir',work/'data','--outputdir',work,*a],cwd=work,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=120)
    if p.returncode:
        print(p.stdout.decode(errors='replace')[-1000:])
        p.check_returncode()
m=base/'Creality Ender-3 S1 Pro 0.4 nozzle - Orange Pi Klipper D11.json'
f=base/'ABS 240-100 S1 Klipper D11 Test.json'
machine=json.loads(m.read_text())
machine["machine_start_gcode"]=machine["machine_start_gcode"].replace("MESH=ASK","MESH=PROFILE PROFILE=ABS_100_11")
m=work/'machine.json'
m.write_text(json.dumps(machine))
fil=json.loads(f.read_text())
fil.update(overhang_fan_speed=["0"],internal_bridge_fan_speed=["0"],filament_colour=["#101010"])
f=work/'black.json'
f.write_text(json.dumps(fil))
p=json.loads((base/'0.20mm S1 Klipper D11 Test.json').read_text())
p.update(wall_loops="3",bottom_shell_layers="2",top_shell_layers="5",top_shell_thickness="0",bottom_shell_thickness="0",sparse_infill_density="35%",top_surface_pattern="monotonicline",internal_solid_infill_speed="35",sparse_infill_speed="35",bridge_speed="25",internal_bridge_speed="25",top_surface_line_width="0.45",internal_solid_infill_line_width="0.45",ironing_type="no ironing",filename_format="abs_flow_2.gcode")
(work/'process.json').write_text(json.dumps(p))
run('--load-settings',str(m)+';'+str(work/'process.json'),'--load-filaments',f,'--export-3mf','initial.3mf',model)
with zipfile.ZipFile(work/'initial.3mf') as z:
    meta=ET.fromstring(z.read('Metadata/model_settings.config'))
    project=out/'ABS-black-pass2.3mf'
    layout={}
    for o in meta.findall('object'):
        mod=int(o.find('metadata').get('value').split('_')[-1].replace('m','-'))
        layout[o.get('id')]=mod
        o.insert(2,ET.Element('metadata',key='print_flow_ratio',value=f'{(105+mod)/100:.2f}'))
    assert sorted(layout.values())==list(range(-9,1))
    # The embossed numbers are IDs, not percentages of the previous calibration.
    order=list(range(-9,1))
    coords={(73+42*(i%3),67+32*(i//3)):v for i,v in enumerate(order[:-1])}
    coords[115,163]=0
    def place(match):
        x,y=next(k for k,v in coords.items() if v==layout[match[1]])
        return match[0].split('transform=')[0]+f'transform="1 0 0 0 1 0 0 0 1 {x} {y} 1"'
    data=re.sub(r'<item objectid="(\d+)"[^>]*?transform="[^"]+"',place,z.read('3D/3dmodel.model').decode())
    # Orca may assign different object IDs on each CLI import.
    assert {tuple(map(float,i.get('transform').split()[-3:-1])):layout[i.get('objectid')]
            for i in ET.fromstring(data).findall('.//{*}item')}==coords
    print(coords)
    with zipfile.ZipFile(project,'w',zipfile.ZIP_DEFLATED) as dst:
        for n in z.namelist():
            dst.writestr(n,ET.tostring(meta,encoding='utf-8',xml_declaration=True) if n=='Metadata/model_settings.config' else data.encode() if n=='3D/3dmodel.model' else z.read(n))
run('--slice','0',project)
raw=(work/'plate_1.gcode').read_text(encoding='utf8')
cmds=[c for line in raw.splitlines() if (c:=line.split(';')[0].strip())]

print([l for l in raw.splitlines() if 'estimated printing' in l or 'filament used' in l][:5])
(out/'raw.gcode.txt').write_text(raw,encoding='utf8')
import math,statistics,hashlib
assert len(cmds)>1000
print(cmds[:4])
assert cmds[:4]==['START_PRINT MATERIAL=ABS BED=100 NOZZLE=240 PLATE=PEI_A AREA=51,50,179,180 MESH=PROFILE PROFILE=ABS_100_11','G90','G21','M83']
assert all(cmds.count(c)==1 for c in cmds[:4]+['END_PRINT'])
assert cmds[-1]=='END_PRINT' and cmds.count('M140 S100')==1
clean=[cmds[0],*cmds[1:4]]
layers={v:set() for v in order}
flow={v:[] for v in order}
x=y=z=feed=0
peak=0
obj=None
for line in raw.splitlines():
    if line.startswith('; printing object '):
        obj=int(line.split()[3].split('_')[-1].replace('m','-'))
    if line.startswith(';TYPE:'):
        kind=line[6:]
    c=line.split(';')[0].strip()
    if not c:continue
    if c.startswith('G1 '):
        fields=c.split()[1:]
        assert all(re.fullmatch(r'[XYZEF]-?(?:\d*\.)?\d+',v) for v in fields),c
        a={v[0]:float(v[1:]) for v in fields}
        assert len(a)==len(fields)
        X,Y,Z=a.get('X',x),a.get('Y',y),a.get('Z',z)
        feed=a.get('F',feed)
        assert 0<feed<=6000 and ((not X and not Y and 'X' not in a and 'Y' not in a) or (51<=X<=179 and 50<=Y<=180)) and z<=Z<=2,c
        e=a.get('E',0)
        dist=math.hypot(X-x,Y-y)
        if dist and e>0:
            assert Z>0 and feed<=3000
            center=min(coords,key=lambda p:math.dist(p,(X,Y)))
            assert coords[center]==obj and all(abs(xx-center[0])<=20.1 and abs(yy-center[1])<=15.1 for xx,yy in ((X,Y),(x,y))), (c,obj,center)
            layers[obj].add(Z)
            if dist>0.1:
                peak=max(peak,feed/60*e/dist*math.pi*(1.75/2)**2)
            if kind=='Top surface' and Z==2 and dist>10:flow[obj].append(e/dist)
        elif e:assert not dist and abs(e)<=0.8,c
        x,y,z=X,Y,Z
    elif c=='M140 S100':
        assert z in (0.2,0.4)
        continue
    elif c in cmds[:4] or c=='END_PRINT':continue
    else:assert c in ('SET_VELOCITY_LIMIT ACCEL=250','SET_VELOCITY_LIMIT ACCEL=300','SET_VELOCITY_LIMIT ACCEL=500','G92 E0','M106 S0'),c
    clean.append(c)
assert len(clean)==len(cmds)-2
clean.append('END_PRINT')
print('peak',peak,'top samples',list(map(len,flow.values())))
for v in order:
    assert layers[v]=={i/10 for i in range(2,21,2)},layers[v]
    assert len(flow[v])>=50
    ratio=statistics.median(flow[v])/statistics.median(flow[-5])
    print(v,round(ratio,5))
    assert abs(ratio-(105+v)/100)<0.0005
assert peak<8.01
job=out/'abs_black_flow_pass2.gcode'
job.write_text('\n'.join(clean)+'\n',encoding='ascii',newline='\n')
print(len(clean),hashlib.sha256(job.read_bytes()).hexdigest())

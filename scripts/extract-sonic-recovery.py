# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import hashlib, json, pathlib, struct, subprocess, sys, tempfile, zlib
P = pathlib.Path
rar = P(sys.argv[1]).resolve()
def check(ok):
    if not ok:
        raise ValueError("Unexpected Sonic Pad package or MCU image")
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest().upper()
check(sha(rar) == "C3FE60ABA85CE73B6CFCD98380608097932CAFA54B8819FA40366FE21AB41293")
with tempfile.TemporaryDirectory() as tmp:
    def unpack(*args):
        subprocess.run(args, cwd=tmp, check=True, stdout=subprocess.DEVNULL)
    swu = "t800-sonic_lcd-ab_1.0.6.54.20.swu"
    unpack("7z","x",str(rar),swu)
    unpack("tar","-xf",swu,"rootfs")
    root = P(tmp)/"rootfs"
    with root.open("rb") as stream:
        check(hashlib.file_digest(stream,"md5").hexdigest()=="b31e191b0a2c99330b260d19fefd3170")
    prefix = P(r"usr\share\klipper-brain\printer_config\firmware")
    name = "klipper_401_v02.bin"
    alt = prefix/"STM32F4_UPDATE"/name
    unpack("7z","x","rootfs",str(prefix/name),str(alt))
    src = P(tmp)/alt
    b = src.read_bytes()
    check(b==(P(tmp)/prefix/name).read_bytes() and len(b)==21440)
    check(sha(src)=="CE746DD251402FEC7F999D822C1C9A84994EC555B6344DE8CF34D30F59CC231D")
    check(struct.unpack_from("<II",b)==(0x20010000,0x0801017d))
    for i,byte in enumerate(b):
        if byte!=120:
            continue
        try:
            t=json.loads(zlib.decompress(b[i:]))
        except (zlib.error,ValueError):
            continue
        if isinstance(t,dict) and "config" in t:
            break
    else:
        raise ValueError("No Klipper dictionary")
    check(t["version"]=="v0.10.0-169-g520273e5-dirty-20221027_120237-ubuntu")
    check(all(str(t["config"][k])==v for k,v in dict(MCU="stm32f401xc",CLOCK_FREQ="84000000",SERIAL_BAUD="250000",RESERVE_PINS_serial="PA10,PA9").items()))
    dest=P(__file__).resolve().parents[1]/"firmware/recovery/1.0.6.54.20"/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists():
        with dest.open("xb") as f:
            f.write(b)
    check(sha(dest)==sha(src))
    print(t["version"],sha(dest))

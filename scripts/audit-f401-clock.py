# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Offline regression checks for three pinned images. No device I/O."""
import hashlib
import json
from pathlib import Path
import struct
import zlib

import capstone as cs

ROOT = Path(__file__).resolve().parents[1] / "firmware"
BASE = 0x08010000
IMAGES = [
    ("recovery/1.0.6.54.20/klipper_401_v02.bin",
     "ce746dd251402fec7f999d822c1c9a84994ec555b6344de8cf34d30f59cc231d", 0x630, 0x650, 0x678, 0x694),
    ("klipper/9ef7a5b/s1pro-f401-64k-8mhz-9ef7a5b.bin",
     "06255423e501854c65e0a3cbc85b3f25e6c77c1d4e2a8dfbf2c621ba713564a5", 0x733c, 0x7386, 0x738e, 0x73ac),
    ("klipper/9ef7a5b-opi/klipper.bin",
     "01091865719f4a426937acd463776fa78024d96a585eae4c69beacff239ad443", 0x75a0, 0x75e2, 0x75ea, 0x7608),
]


def dictionary(data):
    for i, byte in enumerate(data):
        if byte == 120:
            try:
                obj = json.loads(zlib.decompress(data[i:]))
            except (ValueError, zlib.error):
                continue
            if isinstance(obj, dict) and "config" in obj:
                return obj
    raise ValueError("Missing dictionary")


def audit(path, digest, start, load, store, switch):
    p = ROOT / path
    b = p.read_bytes()

    def check(ok, label):
        if not ok:
            raise ValueError(f"{path}: {label}")

    def word(offset):
        return struct.unpack_from("<I", b, offset)[0]

    check(hashlib.sha256(b).hexdigest() == digest, "SHA256")
    check(len(b) <= 192 * 1024 and word(0) == 0x20010000, "layout")
    for j in range(4, 216, 4):
        check(word(j) & 1 and BASE+216 <= word(j)-1 < BASE+len(b), f"vector {j}")
    d = dictionary(b)
    if path.startswith("klipper/"):
        check(d == json.loads(p.with_name("klipper.dict").read_bytes()), "sidecar")
        check(d["version"] == "9ef7a5b", "revision")
    for k, v in dict(MCU="stm32f401xc", CLOCK_FREQ=84000000, SERIAL_BAUD=250000,
                     RESERVE_PINS_serial="PA10,PA9").items():
        check(str(d["config"][k]) == str(v), k)
    md = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    md.detail = True
    code = {x.address: x for x in md.disasm(b[start:switch+12], start)}

    def literal(at):
        x = code[at]
        check(x.mnemonic == "ldr" and "[pc," in x.op_str, "literal load")
        return word(((at+4) & ~3) + x.operands[1].mem.disp)

    check(literal(start) == 0x40023800 and code[start].op_str.startswith("r3,"), "RCC")
    pll = literal(load)
    reg = code[load].op_str.split(",")[0]
    check(code[store].mnemonic == "str" and code[store].op_str == reg+", [r3, #4]", "PLL store")
    check(code[switch].mnemonic == "str" and code[switch].op_str.endswith("[r3, #8]"), "CFGR")
    check(code[switch-6].op_str == code[switch].op_str.split(",")[0]+", #0x9002", "prescalers")
    check(pll == 0x07412a04, "PLL")
    m, n, div, q = pll & 63, (pll >> 6) & 511, 2*((pll >> 16 & 3)+1), pll >> 24 & 15
    check((pll >> 22 & 1, m, n, div, q) == (1, 4, 168, 4, 7), "HSE")
    print(path, len(b), hex(word(4)), d["version"], "HSE Hz", 84000000*div*m//n)
    for x in code.values():
        print(f"{BASE+x.address:08x} {x.mnemonic} {x.op_str}")


if __name__ == "__main__":
    for image in IMAGES:
        audit(*image)

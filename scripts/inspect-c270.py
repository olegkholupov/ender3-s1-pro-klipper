# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
"""Read V4L2 capabilities on Linux arm64 without streaming or setting controls."""
from pathlib import Path
import errno
import fcntl
import struct
import os


def query(fd, code, *args):
    data = bytearray((code >> 16) & 0x3fff)
    struct.pack_into("="+"I"*len(args), data, 0, *args)
    try:
        fcntl.ioctl(fd, code, data)
    except OSError as err:
        if err.errno == errno.EINVAL:
            return None
        raise
    return data


def enum(fd, code, *args):
    i = 0
    while (data := query(fd, code, i, *args)) is not None:
        yield data
        i += 1


def inspect(fd):
    cap = query(fd, 0x80685600)
    flags = struct.unpack_from("I", cap, 88)[0]
    print("Capture", bool(flags & 1), "metadata", bool(flags & (1<<23)),
          "streaming", bool(flags & (1<<26)))
    if not flags & 1:
        return
    for fmt in enum(fd, 0xc0405602, 1):
        fourcc = struct.unpack_from("I", fmt, 44)[0]
        print(fmt[44:48].decode())
        for size in enum(fd, 0xc02c564a, fourcc):
            kind, w, h = struct.unpack_from("III", size, 8)
            if kind != 1:
                print("Non-discrete size")
                continue
            rates = []
            for interval in enum(fd, 0xc034564b, fourcc, w, h):
                kind, num, den = struct.unpack_from("III", interval, 16)
                if kind == 1 and num:
                    rates.append(f"{den/num:g}")
            print(f"{w}x{h}", ",".join(rates))
    ctrl = 0
    while (data := query(fd, 0xc0445624, ctrl | 0x80000000)) is not None:
        ctrl, kind = struct.unpack_from("II", data)
        if kind != 6:
            print(data[8:40].split(bytes(1))[0].decode(), *struct.unpack_from("iiii", data, 40))


for path in sorted(Path("/dev/v4l/by-id").glob("*C270*")):
    print(path, path.resolve())
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        inspect(fd)
    finally:
        os.close(fd)


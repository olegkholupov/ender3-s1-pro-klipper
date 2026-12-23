#!/bin/bash
# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
set -euo pipefail
rev=9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247
cd "$(dirname "$0")"
test ! -e src
git init -q src
git -C src fetch -q --depth 1 https://github.com/Klipper3d/klipper.git "$rev"
git -C src checkout -q --detach FETCH_HEAD
test "$(git -C src rev-parse HEAD)" = "$rev"
for dir in src klippy; do
    diff -qr --strip-trailing-cr --exclude=c_helper.so --exclude=.version --exclude=__pycache__ --exclude='*.pyc' "$HOME/klipper/$dir" "src/$dir"
done
diff -q --strip-trailing-cr "$HOME/klipper/Makefile" src/Makefile
mkdir toolchain
apt-get download gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-dev libnewlib-arm-none-eabi
for pkg in ./*.deb; do dpkg-deb -x "$pkg" toolchain; done
# Recreate Debian's alternatives link in the private toolchain.
ln -s newlib toolchain/usr/lib/arm-none-eabi/lib
export PATH="$PWD/toolchain/usr/bin:$PATH"
export C_INCLUDE_PATH="$PWD/toolchain/usr/include/newlib"
arm-none-eabi-gcc --version | head -1
for n in 1 2; do
    cp s1pro-f401.config src/.config
    (cd src && make olddefconfig && make -j2)
    mv src/out "build$n"
    cp src/.config "build$n/resolved.config"
    arm-none-eabi-size "build$n/klipper.elf"
    sha256sum "build$n/klipper.bin"
done
cmp build1/klipper.bin build2/klipper.bin
python3 - <<'PY'
import json,struct,pathlib
b=pathlib.Path("build1/klipper.bin").read_bytes()
sp,pc=struct.unpack_from("<II",b)
d=json.loads(pathlib.Path("build1/klipper.dict").read_text())
print(d["version"],hex(sp),hex(pc),len(b))
print({k:v for k,v in d["config"].items() if k in ("MCU","CLOCK_FREQ","SERIAL_BAUD","RESERVE_PINS_serial")})
assert d["config"]["MCU"]=="stm32f401xc" and d["config"]["CLOCK_FREQ"]==84000000
assert d["config"]["SERIAL_BAUD"]==250000 and d["config"]["RESERVE_PINS_serial"]=="PA10,PA9"
assert sp==0x20010000 and pc&1 and 0x08010000<=pc<0x08010000+len(b) and len(b)<=192*1024
PY

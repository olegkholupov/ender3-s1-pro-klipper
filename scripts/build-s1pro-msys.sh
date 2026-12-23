# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
# Run in a clean LF checkout under downloads/armbian, with the documented tools.
set -eu
test "$(git rev-parse HEAD)" = 9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247
test -z "$(git status --porcelain)"
test ! -e out
test ! -e .config
export PYTHONUTF8=1
cp ../../../firmware/klipper/s1pro-f401.config .config
# Resolve defaults before make creates its board directory copies on MSYS.
KCONFIG_CONFIG="$PWD/.config" python lib/kconfiglib/olddefconfig.py src/Kconfig
make -j4 "PYTHON=python ../../../scripts/klipper-msys.py"
arm-none-eabi-size out/klipper.elf
sha256sum out/klipper.bin

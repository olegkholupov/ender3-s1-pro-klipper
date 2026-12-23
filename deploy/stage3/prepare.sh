#!/bin/bash
# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
set -e
cd "$HOME"
mkdir klipper moonraker
mkdir -p printer_data/{config,logs,comms,gcodes,systemd}
for n in klipper moonraker; do tar xzf stage3/$n.tar.gz -C $n; done
echo 9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247 >klipper/klippy/.version
echo 73e8d797660c157ba5740820bef4238c5537e731 >moonraker/moonraker/.version
python3 -m venv klippy-env
python3 -m venv moonraker-env
install_deps() {
 (cd "${1/klippy/klipper}/scripts"; "$HOME/$2-env/bin/pip" install -r "$1-requirements.txt" && "$HOME/$2-env/bin/pip" check) >"stage3/$1.log" 2>&1 || { tail -8 "stage3/$1.log"; return 1; }
 tail -1 "stage3/$1.log"
}
install_deps moonraker moonraker &
pid=$!
install_deps klippy klippy
wait "$pid"

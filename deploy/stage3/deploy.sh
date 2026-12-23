#!/bin/bash
# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
set -eu
cd /home/klipper/stage3
echo "d221290d60ccc4dc7e9de95588c853d9488f5c4534d688e628c4ee41ee1247db  mainsail.zip" | sha256sum -c -
for f in /etc/systemd/system/{klipper,moonraker}.service /var/www/mainsail /etc/nginx/sites-{available,enabled}/mainsail ../printer_data/config/{printer.cfg,moonraker.conf}; do
    test ! -e "$f" || { echo "Already exists: $f"; exit 1; }
done
install -o klipper -g klipper -m 644 printer.cfg moonraker.conf ../printer_data/config/
install -o klipper -g klipper -m 644 moonraker.env ../printer_data/systemd/
install -m 644 klipper.service moonraker.service /etc/systemd/system/
unzip -q mainsail.zip -d /var/www/mainsail
test -s /var/www/mainsail/index.html
install -m 644 mainsail.nginx /etc/nginx/sites-available/mainsail
cd /etc/nginx/sites-enabled
test "$(readlink -f default)" = /etc/nginx/sites-available/default
unlink default
ln -s ../sites-available/mainsail mainsail
if ! nginx -t; then
    unlink mainsail
    ln -s ../sites-available/default default
    exit 1
fi
systemctl daemon-reload
systemctl enable --now klipper moonraker nginx
systemctl reload nginx

# Этап 6. Подключение исходного MCU

22.12.2026 UTC. Orange Pi 192.168.37.21, пользователь klipper. Подтверждена связь в покое с исходной прошивкой Sonic Pad. Служба активна. Печать, движение, homing, нагрев, запись прошивки и испытания защит не выполнялись.

## Активация

До включения принтера USB-устройство отсутствовало. В 14:13:32 ядро зарегистрировало 1a86:7523, ch341 на 4-1. Пользователь klipper имеет права чтения и записи /dev/ttyUSB0. У адаптера нет уникального серийного номера. При появлении второго такого устройства заново проверить соответствие, при необходимости использовать физическую привязку /dev/serial/by-path/platform-5200400.usb-usb-0:1:1.0-port0.

Пять SHA-256 исходных файлов в ~/stage5.bNK7f9IK/klipper сверены с проектом. Автоматических delayed_gcode нет. Действующие printer.cfg и moonraker.conf сохранены в /home/klipper/pre-stage6.4ORbzfRf. Активная конфигурация в ~/printer_data/config. Только в рабочем overrides/mcu.cfg заменён serial, 250000 бод и restart_method command сохранены. SHA-256 рабочего overrides/mcu.cfg a03be2a6f92547f067e6f9c24d7d95088fd3f40e65fab7f17a3781ba5c923bb6. Локальный шаблон остаётся с заглушкой для автономных тестов.

Воспроизведение только с исходного этапа 3, после сверки каталога этапа 5, USB и разрешения на перезапуск. Не повторять поверх рабочей системы. Путь src при новом развёртывании заменить на фактический. В отдельном Bash от пользователя klipper выполнено следующее.

```bash
set -eu
cd ~/printer_data/config
src=$HOME/stage5.bNK7f9IK/klipper
dev=/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
test -c "$dev" && test -w "$dev" || exit 1
grep -qx 'serial: /dev/serial/by-id/UNCONFIGURED-STAGE3' printer.cfg
save=$(mktemp -d "$HOME/pre-stage6.XXXXXXXX")
echo "$save"
cp -a printer.cfg moonraker.conf "$save/"
cmp "$save/printer.cfg" printer.cfg
mkdir hardware macros overrides
cp "$src"/hardware/*.cfg hardware/
cp "$src"/macros/*.cfg macros/
sed "s|^serial: .*|serial: $dev|" "$src/overrides/mcu.cfg" > overrides/mcu.cfg
cp "$src/printer.cfg" printer.cfg.new
mv printer.cfg.new printer.cfg
cmp moonraker.conf "$save/moonraker.conf"
sha256sum overrides/mcu.cfg
date -u
sudo systemctl restart klipper
```

Перезапущена только служба klipper. Moonraker и nginx не перезапускались. Состояние прочитано HTTP GET через localhost:7125, без отправки G-code. Для повторного чтения с ПК из PowerShell в корне проекта выполнить

```powershell
Get-Content -Raw scripts/check-stage6.sh | ssh.exe -F "$HOME/.ssh/ender3-s1-pro/config" ender3-s1-pro 'tr -d "\015" | bash -se'
```

## Результаты

- С 14:15:12 служба active, автоматических перезапусков 0. Klipper 9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247 загрузил 100 команд MCU v0.10.0-169-g520273e5-dirty-20221027_120237-ubuntu. Версия совпала со [снимком](audits/sonic-pad-audit.md). Получены ready и standby. Оси не базированы, профиль сетки не загружен, как и предусмотрено на этапе 5.
- В 14:15:31 и 14:15:46 сопло 26,10 и 26,09 °C, стол 25,27 °C. Цели и мощность обоих нагревателей 0. bytes_read 6139 → 7918, bytes_retransmit 9 → 9, bytes_invalid 0 → 0. Причина первых 9 байт не установлена. Нагрузочный тест не проводился.
- Единственное предупреждение Klipper deprecated_mcu_code связано с отсутствием STEPPER_STEP_BOTH_EDGE. [Код установленной версии](https://github.com/Klipper3d/klipper/blob/9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247/klippy/stepper.py#L81-L107) регистрирует предупреждение и продолжает конфигурирование. Klipper рекомендует обновление. Для получения ready оно не понадобилось. Совместимость при движении и с будущими ревизиями не установлена. До [проверки возврата](recovery.md) не прошивать.
- Далее этап 7. Сначала статусы датчиков и концевиков. Движение и нагрев требуют отдельного согласования. До проверки хода Y не запускать G29.

## Возврат конфигурации

Для возврата на этап 3 при остановленной работе и с разрешением на перезапуск сохранить текущие файлы, восстановить только printer.cfg из ~/pre-stage6.4ORbzfRf в ~/printer_data/config и перезапустить klipper. Файл этапа 3 не включает подкаталоги этапа 5. Moonraker.conf не менялся. Возврат кабеля и хоста описан в [сценарии A](recovery.md). Откат не выполнялся.

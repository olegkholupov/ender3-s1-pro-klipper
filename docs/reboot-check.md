# Контрольная перезагрузка Orange Pi Zero 3

22.12.2026, время UTC. Проверялся один штатный программный перезапуск на основной карте 64 ГБ с Armbian Debian 13 Minimal 26.11.0-trunk.130. Отключение питания и принтер в проверку не входили.

**Проверка пройдена.** В 13:49:34 UTC при uptime 397,13 с зафиксированы NTPSynchronized=yes, clock_sync, leap=00, stratum 2 и offset −0,182251 мс. systemd running, отказавших служб нет. Это подтверждает восстановление синхронизации после одного перезапуска.

SHA-256 журнала COM10 — 00A2D22435D84308D1067455DA135CCC30A52DA654C4116A3EB5002F9D3DF9C9.

## Последовательность и доказательства

- Перед перезагрузкой SSH и ntpd активны, NTPSynchronized=yes. Проверены имя, MAC end0 и исходный boot_id. Монитор UART запущен до команды перезагрузки. В 13:42:44 через SSH выполнен один sudo systemctl reboot.
- Пассивный захват Waveshare CH347 M0, 3,3 В, 115200 8N1. Каталог backup/uart/20261222-164224-523 исключён из Git. uart-COM10.log содержит 3460 байт, uart-COM9.log пуст. После приглашения входа захват остановлен через STOP, процесс завершился с кодом 0.
- UART подтвердил Restarting system, SPL от 12.11, 4096 МиБ DRAM, MMC1, BL31, основной U-Boot, Starting kernel и ender3-s1-pro login. Паника EL3 из trunk.137 не повторилась. Дежурная консоль запросила имя пользователя, автоматического входа root не было.
- Идентификатор /proc/sys/kernel/random/boot_id изменился с d50cb203-0066-439d-b575-75a76f3f8fdf на 3309fb58-2cb4-4284-9ba0-2317f6a52fd9. Первый запрос SSH во время загрузки завершился тайм-аутом. В 13:43:24 уже получен ответ команд через SSH с закреплённым ключом хоста и BatchMode=yes. Это время наблюдения, а не точная длительность старта.
- Подтверждены прежние MAC и IPv4 на end0, пользователь klipper (sudo, dialout), команда через sudo, Linux 6.18.63-current-sunxi64, корень /dev/mmcblk0p1 ext4 в режиме чтения и записи. Размер 58 ГиБ, свободно 56 ГиБ. systemd running, отказавших служб нет. ssh и ntpsec активны и включены, NRestarts=0.
- При первом входе ntpd сообщил no_sys_peer и stratum 16. Затем появился выбранный источник. Критерий подтверждения времени — NTPSynchronized=yes вместе с clock_sync, а не только запущенный процесс или символ *.

## Наблюдения вне задачи

- При выключении systemd-shutdown не смог выставить 10 минут для watchdog. RebootWatchdogUSec=10min, sysfs sunxi-wdt сообщает диапазон 1–16 с, фактическое значение 16 с. RuntimeWatchdogUSec=0. Перезагрузка завершилась. Не рассчитывать на 10 минут при зависании выключения. Перед изменением параметров отдельно проверить требуемое поведение и поддерживаемый диапазон.
- В начале загрузки ядро сообщило Error applying setting для UART, SPI и двух MMC. Затем MMC и SDIO инициализировались, SDXC распознана, ext4 смонтирована. При повторной проверке нет сообщений I/O error, EXT4-fs error или mmcblk0 с error. Отдельно проверить pinctrl и Device Tree перед использованием SPI. Это не тест всей ёмкости.
- В журнале также есть сообщения драйверов Wi-Fi и Bluetooth, udev 90-alsa-restore.rules (строки 18 и 22) и установки флагов /var/log/journal. При использовании этих функций проверить соответствующие драйверы, правила и хранение журнала. Ethernet и SSH прошли проверку. Настройки не изменялись.

## Повторная проверка без перезапуска

Из PowerShell на рабочем ПК с настроенным [профилем SSH](armbian-setup.md)

```powershell
ssh.exe -F "$HOME/.ssh/ender3-s1-pro/config" -o BatchMode=yes ender3-s1-pro 'cat /proc/sys/kernel/random/boot_id; uptime; ip -br -4 addr show end0; systemctl is-system-running; systemctl --failed; systemctl is-active ssh ntpd; timedatectl show -p NTPSynchronized; ntpq -c "rv 0"; ntpq -pn'
```

Для отдельного согласованного теста перезапуска сначала запустить scripts/Receive-OrangePiBoot.ps1, дождаться READY и записать исходный boot_id. После перезапуска повторить проверку и сравнить идентификаторы. Не передавать секреты по UART. Не отключать проверку ключа хоста.

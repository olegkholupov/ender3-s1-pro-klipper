# Этап 3. Хост без принтера

Orange Pi Zero 3 4 ГБ, Armbian Debian 13 trunk.130, microSD 64 ГБ. Сохранить Sonic Pad для возврата. Питание и USB принтера на этом этапе не переключать.

## Исходники

- [Klipper](https://github.com/Klipper3d/klipper/tree/9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247) совпадает с ревизией [кандидата MCU](firmware-f401.md).
- [Moonraker](https://github.com/Arksine/moonraker/tree/73e8d797660c157ba5740820bef4238c5537e731).
- [Mainsail v2.20.0](https://github.com/mainsail-crew/mainsail/releases/tag/v2.20.0). SHA-256 zip проверен на ПК и на плате, значение в deploy.sh.

Установка вручную из архивов Git, без .git и автоматической смены версий. Справка по [Klipper](https://www.klipper3d.org/Installation.html) и [Moonraker](https://moonraker.readthedocs.io/en/latest/installation/). Два venv нужны в том числе из-за разных версий Jinja2. Не выполнять общее обновление системы в рамках этой процедуры из-за истории отказа BL31.

## Повторение на чистой плате

После [настройки доступа](armbian-setup.md) выполнить на плате под klipper. APT дополнительно обновил libc6, libc-bin, libc-l10n и locales. Ядро и загрузчик не обновлялись.

```bash
mkdir -p ~/stage3
sudo apt-get update
sudo apt-get -y --no-install-recommends --no-remove install git python3-venv python3-dev build-essential libffi-dev libopenjp2-7 libsodium-dev zlib1g-dev libjpeg-dev wireless-tools curl nginx unzip
```

В PowerShell из корня проекта в пустом рабочем каталоге загрузок подготовить материалы. При первом развёртывании использованы уже имевшиеся локальные клоны. Для нового развёртывания проверить доступность точных ревизий.

```powershell
$cfg = "$HOME/.ssh/ender3-s1-pro/config"
$d = "$PWD/downloads/armbian/stage3-replay"
New-Item -ItemType Directory -Path $d -ErrorAction Stop
foreach ($item in @(
    @('Klipper3d','klipper','9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247'),
    @('Arksine','moonraker','73e8d797660c157ba5740820bef4238c5537e731')
)) {
    $org,$name,$rev = $item
    git init "$d/$name"
    git -C "$d/$name" fetch --depth 1 "https://github.com/$org/$name.git" $rev
    if ($LASTEXITCODE) { throw $name }
    git -C "$d/$name" archive -o "$d/$name.tar.gz" $rev
    if ($LASTEXITCODE) { throw $name }
}
curl.exe -fL https://github.com/mainsail-crew/mainsail/releases/download/v2.20.0/mainsail.zip -o "$d/mainsail.zip"
Get-FileHash "$d/*.gz","$d/*.zip"
scp.exe -F $cfg "$d/klipper.tar.gz" "$d/moonraker.tar.gz" "$d/mainsail.zip" deploy/stage3/* ender3-s1-pro:stage3/
ssh.exe -F $cfg ender3-s1-pro
```

На Orange Pi сравнить SHA-256 перед распаковкой. Первая установка выполнялась по шагам, команды для повторения сохранены в [deploy/stage3](../deploy/stage3). Скрипты рассчитаны на чистую систему со стандартным сайтом Debian nginx. Повторно поверх рабочей конфигурации не запускать.

```bash
cd ~/stage3
sha256sum *.gz *.zip
bash prepare.sh
sudo bash deploy.sh
systemctl is-enabled nginx klipper moonraker
systemctl is-active nginx klipper moonraker
curl -fsS http://127.0.0.1/server/info
```

## Границы доступа

[Интерфейс](http://192.168.37.21/) обслуживает nginx из /var/www/mainsail. HTTP и WebSocket идут через порт 80 на Moonraker 127.0.0.1:7125, далее через ~/printer_data/comms/klippy.sock. Временный printer.cfg использует несуществующий путь UNCONFIGURED-STAGE3, без двигателей и нагревателей. Не использовать для печати. До замены файла на этапе 5 исключить случайное подключение MCU.

Без TLS и индивидуальной авторизации. Доступ доверен localhost и ПК 192.168.37.16. Закрепить адрес ПК за ним, иначе при смене DHCP другой клиент может получить доступ. При изменении адреса согласованно поменять mainsail.nginx и moonraker.conf. Не публиковать в Интернет. Журналы остаются в ~/printer_data/logs и ~/stage3 на плате.

## Откат до переключения принтера

На свободной плате остановить и отключить автозапуск через `sudo systemctl disable --now moonraker klipper nginx`. Для возврата стандартного сайта удалить только ссылку /etc/nginx/sites-enabled/mainsail и восстановить ссылку default на /etc/nginx/sites-available/default. Проверить sudo nginx -t. Сохранить данные и окружения для диагностики. Sonic Pad и прошивка MCU на этом этапе не менялись.


## Результат 22.12.2026

- Python 3.13.5, nginx 1.26.3-3+deb13u12. В обоих окружениях pip check прошёл. В deploy/stage3 сохранены klippy.freeze и moonraker.freeze. Для повторения точных версий добавить к pip install в prepare.sh параметр `-c "$HOME/stage3/$1.freeze"`. Без ограничений версии транзитивных зависимостей могут измениться.
- nginx -t и bash -n обоих установочных скриптов прошли. Службы nginx, klipper, moonraker активны и включены. Хост после установки не перезагружался. На момент проверки у Klipper и Moonraker ноль автоматических перезапусков.
- С ПК выполнен [check.ps1](../deploy/stage3/check.ps1). Получены HTML, JavaScript HTTP 200 (1 755 263 байта), server/info и WebSocket server.info с Origin. Чужой Host вернул 403. Визуальный рендер в браузере не проверялся.
- Moonraker сообщил klippy_connected=true, failed_components пуст. API printer/info вернул ожидаемую ревизию и startup. Журнал подтвердил ожидание UNCONFIGURED-STAGE3. Позже возможна ошибка соединения с MCU. Готовность к печати и датчики не проверялись.
- Предупреждение Moonraker об отсутствии интерфейса PolKit. Права на управление системой из веб-интерфейса не выдавались, команды питания и управления службами через UI не проверялись. Для администрирования использовать SSH. Системные разрешения рассмотреть отдельно.

## 23.12.2026 · PolKit для Moonraker

Armbian Debian 13, Moonraker 73e8d797660c157ba5740820bef4238c5537e731, пользователь klipper (UID 1000). Исходно polkitd отсутствовал, server/info сообщал Unable to find DBus PolKit Interface. Установлен polkitd 126-2 и пять зависимостей без обновления остальных пакетов. После запуска интерфейс появился, но пять проверок авторизации получили отказ. Владелец согласовал постоянные права, включая управление питанием при нескольких сеансах. Через авторизованный API можно прервать печать и сеансы.

[Правило](../scripts/49-moonraker.rules) для пользователя klipper проверяет точную cgroup v2 0::/system.slice/moonraker.service через /proc/PID/cgroup. Первая версия с одной проверкой system_unit не прошла проверку Moonraker. При наличии отличающегося system_unit доступ правилом не выдаётся. После смены unit или cgroup повторить тест. Разрешены start/stop/restart klipper.service и moonraker.service, power-off и reboot с вариантами multiple-sessions. Пустой запрос manage-units разрешён для проверки Moonraker при старте. Запросы с параметрами ограничены списком. PackageKit, halt и изменение групп пользователя не добавлялись. SHA-256 установленного файла 13a8945331635c1a1f5180d66468c68cdd211e802c3ad7fa60135d61cb3febd0.

Повторение при отсутствии печати. Перенести оба файла из scripts на Orange Pi, проверить их содержимое, убедиться, что целевой файл отсутствует или принадлежит проекту. Из интерактивного SSH-сеанса klipper в каталоге файлов:

    sudo apt-get install --no-install-recommends --no-remove polkitd
    sudo install -o root -g root -m 0644 49-moonraker.rules /etc/polkit-1/rules.d/49-moonraker.rules
    sudo systemctl start polkit
    sudo systemctl restart moonraker
    systemctl is-active polkit moonraker klipper
    sudo python3 check-moonraker-polkit.py "$$"
    curl -fsS localhost:7125/server/info | python3 -c 'import json,sys;s=json.load(sys.stdin)["result"];print(s["warnings"],s["failed_components"],s["klippy_state"])'

[Тест](../scripts/check-moonraker-polkit.py) использует pkcheck, которому нужен доверенный вызывающий для передачи unit и verb. 14/14 ожидаемых результатов. 10 разрешений, отказ для restart ssh.service и reload klipper.service, из обычного SSH-сеанса reboot и restart klipper.service требуют аутентификации. Реальные выключение, перезагрузка и управление Klipper не выполнялись. Перезапускался Moonraker. Итог API [] [] ready. Предупреждение интерфейса о макросе PAUSE рассматривается отдельно.

Откат прав при отсутствии печати — переместить только установленный проектом файл из /etc/polkit-1/rules.d в отдельный каталог root вне rules.d, перезапустить Moonraker и повторить проверку API. Предупреждения об отсутствии прав ожидаемы. Не удалять системный пакет автоматически.

# Подключение USB-хаба и камеры

23.12.2026, 09:38:54 UTC по часам Orange Pi. Перед переподключением печать complete, файла и паузы нет, ожидающих изменений SAVE_CONFIG нет. Сопло 42,81 °C, стол 49,93 °C, обе цели 0 °C. Вентилятор радиатора уже выключен. Последняя позиция Z100. После перезапуска нельзя полагаться на сохранение базирования.

До подключения принтер CH341 виден как /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0 → /dev/ttyUSB0. Имеющийся /dev/video0 относится к cedrus. В Moonraker камер нет, crowsnest.service отсутствует.

## Остановка и контроль

Через Moonraker выполнен POST /machine/services/stop?service=klipper. Подтверждение systemctl show klipper — ActiveState=inactive, SubState=dead, Result=success, MainPID=0. Команда fuser /dev/ttyUSB0 не показала процессов. Moonraker сообщил klippy_connected=false и klippy_state=disconnected. Службы moonraker и nginx остались active. Автозапуск Klipper не менялся.

## План подключения до проверки

Оставить USB-C для питания Orange Pi и Ethernet для сети. Подключить принтер и камеру через USB-хаб к USB-A. После сообщения оператора проверить lsusb -t, /dev/serial/by-id, /dev/v4l/by-id и имена /sys/class/video4linux/video*/name. Сверить путь MCU до запуска службы. Проверить доступные форматы камеры и стабильность USB. При проблемах вернуть принтер напрямую в USB-A. Запуск Klipper, установка видеосервиса и проверка изображения пока не выполнялись.

## Проверка после подключения · 23.12.2026 09:42–09:43 UTC

Оба опроса lsusb -t показали одну топологию. Huasheng Electronics 214b:7250 подключён к Bus 001, USB 2.0, четыре порта, линия 480 Мбит/с.

| Порт хаба | Устройство | Драйвер | Скорость линии |
|---|---|---|---|
| 3 | Принтер, CH340 1a86:7523 | ch341 | 12 Мбит/с |
| 4 | Logitech C270 HD Webcam 046d:0825 | uvcvideo, snd-usb-audio | 480 Мбит/с |

Путь serial в overrides/mcu.cfg совпадает с существующей ссылкой by-id на ttyUSB0. У пользователя klipper есть доступ к чтению и записи порта через dialout. Порт не открывали. Klipper inactive, Moonraker и nginx active. Связь с прошивкой MCU и устойчивость совместной работы под нагрузкой ещё не проверены.

Для видео использовать /dev/v4l/by-id/usb-046d_C270_HD_WEBCAM_200901010001-video-index0 (сейчас /dev/video1). Индекс 1 на /dev/video2 выдаёт метаданные. /dev/video0 принадлежит cedrus.

### Возможности V4L2

[Полный список режимов и параметров](audits/c270-v4l2-20261223.txt) · [Скрипт](../scripts/inspect-c270.py). Указаны частоты из перечисления драйвера. Реальную частоту кадров не измеряли.

| Разрешение | MJPG, максимум кадров/с | YUYV, максимум кадров/с |
|---|---:|---:|
| 640×480 | 30 | 30 |
| 960×720 | 30 | 10 |
| 1280×720 | 30 | 7,5 |
| 1280×960 | 30 | 7,5 |

Доступны автоматическая экспозиция, баланс белого, яркость, контраст, насыщенность, усиление, резкость и компенсация засветки. Управление фокусом не объявлено. У параметров в отчёте приведены минимум, максимум, шаг и значение по умолчанию. Настройки не изменялись. Для первой проверки рекомендуется MJPG 1280×720 при 15 кадрах/с. Сравнить с 1280×960 для большего охвата по вертикали.

### Права и повторение

Устройства принадлежат root:video с правами 0660. Обычный запуск от klipper получил PermissionError. Повторный запуск с разовой группой video прошёл. Из корня проекта в PowerShell при настроенном SSH и доступе к sudo можно передать скрипт без сохранения на плате

```powershell
Get-Content scripts/inspect-c270.py -Raw | ssh -F "$HOME/.ssh/ender3-s1-pro/config" ender3-s1-pro 'sudo -n -u klipper -g video python3 -B -'
```

Команда с -n требует уже доступного sudo без интерактивного запроса. Для постоянного сервиса предусмотреть доступ к группе video у процесса камеры. Права и группы на плате не менялись. Камера и микрофон не записывали данные. Перед печатью проверить подключение MCU после запуска Klipper, затем видеопоток и стабильность USB одновременно.

## Запуск и проверка · 23.12.2026

Klipper запущен через POST /machine/services/start?service=klipper. Подключение MCU 9ef7a5b через CH340 подтверждено. До запуска камеры в 12:49:43 по ПК bytes_read 7671, bytes_write 1460, bytes_retransmit 9, bytes_invalid 0. В 12:53:43 с видеопотоком 37851, 2918, 9 и 0 соответственно. За четыре минуты счётчики ошибок и повторов не выросли. Klipper ready, standby, homed_axes пусто, обе цели 0 °C. Движение и нагрев не запрашивались. Испытания связи во время печати и после перезагрузки ещё не проведены.

[Crowsnest v5](https://github.com/mainsail-crew/crowsnest/tree/13d772b1ebd43bc872b5a676c2391d181634ae6d) установлен из исходников в ~/crowsnest, Python 3.13.5 из Debian 13. Пакет ustreamer 5.4-1+b2 arm64, аппаратный MJPEG, 1280×720, 15 кадров/с. Обычная учётная запись klipper не добавлена в video. Группа назначена только службе через SupplementaryGroups. Микрофон не использовали. Активны Klipper, Moonraker, nginx и Crowsnest. Автозапуск Crowsnest включён, NRestarts=0.

### Повторение на чистой системе с той же базовой конфигурацией

Проверить свободный порт 8080, отсутствие одноимённых файлов и существующих камер. Скопировать содержимое [deploy/camera](../deploy/camera/) в ~/camera-stage на плате. Сначала сохранить текущий сайт nginx. Для другой камеры проверить постоянный путь устройства в crowsnest.conf.

```bash
set -e
cd ~/camera-stage
cp /etc/nginx/sites-available/mainsail mainsail.before
git clone --branch v5 https://github.com/mainsail-crew/crowsnest.git ~/crowsnest
git -C ~/crowsnest checkout --detach 13d772b1ebd43bc872b5a676c2391d181634ae6d
sudo apt-get install --no-install-recommends ustreamer
install -m 644 crowsnest.conf ~/printer_data/config/crowsnest.conf
sudo install -m 644 crowsnest.service /etc/systemd/system/crowsnest.service
sudo systemctl daemon-reload
sudo systemctl enable --now crowsnest.service
curl -fsS http://127.0.0.1:8080/state
sed '/client_max_body_size/r camera.nginx' mainsail.before > mainsail.new
diff -u mainsail.before mainsail.new || true
```

Убедиться, что добавлен только один location /webcam/ внутри нужного server. Настройки allow и deny оставить прежними. Для HTTP по-прежнему разрешены локальный адрес и ПК 192.168.37.16. Не пробрасывать порт в Интернет. Прямой порт 8080 слушает только 127.0.0.1. В nginx отключена буферизация потока и скрыт заголовок разрешения произвольного источника.

```bash
sudo install -m 644 mainsail.new /etc/nginx/sites-available/mainsail
if sudo nginx -t && sudo systemctl reload nginx; then
    curl -fsS http://127.0.0.1/webcam/state
else
    sudo install -m 644 mainsail.before /etc/nginx/sites-available/mainsail
    exit 1
fi
```

Добавление камеры через Moonraker с ПК при пустом списке камер

```powershell
$base = 'http://192.168.37.21'
if ((Invoke-RestMethod "$base/server/webcams/list").result.webcams.Count -eq 0) {
    Invoke-RestMethod "$base/server/webcams/item" -Method Post -ContentType application/json -InFile deploy/camera/webcam.json
}
node scripts/check-camera-live.cjs
```

[Проверка Chrome](../scripts/check-camera-live.cjs) требует доступного playwright через NODE_PATH. В Mainsail камера Logitech C270 сохранена в базе Moonraker, mjpegstreamer, 16:9, целевые 15 FPS и 5 FPS в простое. Панель отображает canvas.webcamImage. Проверены два разных непустых кадра с интервалом 1,8 с. В /webcam/state источник online, captured_fps и queued_fps 15, два клиента. Это показания сервера в момент проверки.

[Панель](http://192.168.37.21/) · [Снимок](http://192.168.37.21/webcam/?action=snapshot) · [Поток](http://192.168.37.21/webcam/?action=stream). Первый JPEG 1280×720 сохранён только локально в assets/photos/c270-20261223/first.jpg вне Git. Сильный блик и расфокусировка, рабочая область не видна. Требуется подобрать направление камеры.

### Откат

Удалить только запись Logitech C270 в Mainsail. Остановить и отключить автозапуск через sudo systemctl disable --now crowsnest.service. Сравнить /etc/nginx/sites-available/mainsail с ~/camera-stage/mainsail.before. Если других изменений нет, вернуть копию через sudo install -m 644 ~/camera-stage/mainsail.before /etc/nginx/sites-available/mainsail, проверить sudo nginx -t и выполнить sudo systemctl reload nginx. При других правках удалить только добавленный location. Klipper перезапускать для отката видео не требуется.

## Второй ракурс C270 · 23.12.2026, 12:55:05 по ПК

Получен JPEG 1280×720 через /webcam/?action=snapshot, 81 952 байта. Локальный файл assets/photos/c270-20261223/angle-20261223-125505.jpg исключён из Git. Принтер standby, обе уставки 0 °C. После перезапуска оси не базированы, положение по координатам Klipper не оценивалось. Движений не выполняли.

Видны пластина, задний край, правая стойка и серый образец. Центр образца примерно (507, 534) при центре кадра (640, 360), размер в проекции около 100×40 пикселей. Передний край и часть левой стороны обрезаны. Сверху видна только часть поднятой головки. Блик первого кадра больше не закрывает образец. Наклон и мягкая резкость ограничивают оценку отдельных дорожек. Видимость кончика сопла при печати ещё не проверена.

Для общего обзора сначала повернуть объектив немного влево и наклонить вниз, ориентир для образца — центр по горизонтали и 55–60 процентов высоты кадра. Затем при необходимости отодвинуть камеру на 5–10 см и приподнять её, направив на центр под углом около 30–40 градусов вниз от горизонтали. Это стартовые ориентиры. Если требуется видеть больше по вертикали, отдельно испытать MJPEG 1280×960 с соотношением 4:3. Параметры потока не изменялись. Крепление и провод держать вне полного хода стола с ручкой, балки и каретки. После коррекции повторить снимок, при следующей печати проверить видимость свежей линии за соплом.

[Крепление C270 · предложение R0](c270-mount.md). Следующий шаг — замеры опоры и клипсы, согласование сборки.

# Развёртывание макросов · 23.12.2026

Orange Pi 192.168.37.21, Klipper 9ef7a5b018ce7e5c35ea1a5f25ffe332d9bf9247. Этапы макросов 1–4 установлены. [Профиль OrcaSlicer](orca-stage5.md) остаётся локальным. [Результаты браузерной проверки](audits/macros-live-20261223.txt).

## Резерв и восстановление

Полная копия каталога config с историческими cfg, настройками Moonraker и MCU хранится вне Git. Не публиковать архив.

- Orange Pi — ~/printer_data/macros-20261223-111517/config.tar
- ПК — backup/macros-20261223-111517/config.tar
- SHA-256 обеих копий — c53337a373e601d871d492bad9316b0c772ef6e94ec63188caa1161499ac7a3e

Перед откатом согласовать остановку и перезапуск, проверить простой, нулевые цели и отсутствие ожидающих изменений. Сохранить текущее состояние отдельно. В ~/printer_data/macros-20261223-111517 проверить sha256sum config.tar, распаковать tar -xf config.tar -C в новый пустой каталог с указанием его пути после -C. Сравнить с текущими файлами, особенно с более поздними калибровками. Для возврата непосредственно после этой установки восстановить из распакованного config только printer.cfg, hardware/s1-pro.cfg, macros/print.cfg и macros/service.cfg. Новые start.cfg, mesh.cfg и dialogs.cfg старый printer.cfg не подключает. Не заменять overrides и moonraker.conf. После перезапуска проверить ready, нагреватели, MCU, профили и Z-offset. Физический откат не выполнялся.

## Выполненные операции

1. Перед изменениями ready, standby, файл не открыт, оси не базированы, нагреватели выключены, активной карты и ожидающих изменений нет. Создан tar, дважды выполнена сверка tar -df config.tar -C .. из каталога копии.
2. Команда из корня проекта для повторной подготовки файлов из того же архива

```powershell
python -B scripts/prepare-macro-overlay.py macros-20261223-111517 c53337a373e601d871d492bad9316b0c772ef6e94ec63188caa1161499ac7a3e
```

3. В printer.cfg расширены include, обработка ошибки virtual SD и idle_timeout. PC15 дополнен runout_gcode и insert_gcode. Сохранены рабочие PID и байты SAVE_CONFIG с SHA-256 1fa95c092c92e6ca483c43b5db2928a0135d1fb9f376b88585641be6a4e26e07. Файлы overlay и overlay.sha256 переданы по SCP рядом с архивом. В test/config распакована копия и наложены файлы. На Orange Pi проверен разбор с выводом в файл без подключения к MCU.

```sh
cd ~/printer_data/macros-20261223-111517
~/klippy-env/bin/python ~/klipper/klippy/klippy.py test/config/printer.cfg -i /dev/null -o test/debug.out -d ~/fw-s1.enmIx8V0/build2/klipper.dict -l test/debug.log
```

4. После повторной проверки простоя и сверки архива выполнен rsync -r --checksum --chmod=F644 overlay/ ../config/ без удаления. Проверены хеши до и после установки. Один POST /printer/restart через Moonraker. Прошивка не менялась. Контрольные суммы установленных файлов

```text
4dbe8785af9e02c5a0547592c1b70e4d4304a0dfecbf9401a9bb75f69518b0f3  printer.cfg
13cb5188affd79b71a5977c8178f381973de212429953fbd48ac6c613bcff103  hardware/s1-pro.cfg
ec11fb43c148d9a79b342ca2437c497f508a324205376897cb8b3ad1b42e71a4  macros/start.cfg
7a225fd02afd6282296d5675c2c301c148a098fd2fdf75c4b963d95c1e6a191b  macros/mesh.cfg
6d3e868a218f61dd98c25d36688624fb009d5559fa54ee30dfa1b73a5afd6b4c  macros/print.cfg
6b5e67d35faed2bfb85cf8ce72d0b0612d76782d85d2be3358d9706bce57bfb0  macros/service.cfg
7d70776fffcbc0512c0f3de0e5ec06b163668522026bad4d0d46fe7e68c3b9f2  macros/dialogs.cfg
```

## Приёмка

Klipper ready, Moonraker без предупреждений, klipper, moonraker и nginx active. Все 25 публичных макросов присутствуют в printer/gcode/help. PC15 включён и видит нить. Z-offset 3,520 мм, default и ABS_100 сохранены. Все 81 значение ABS_100 совпали с hot.txt и каталогом. Активной сетки нет.

[Сценарий Chrome](../scripts/check-mainsail-live.cjs) требует Node, Playwright 1.62.1 в NODE_PATH, Chrome и локального Python со стендом этапа 4. В простое node scripts/check-mainsail-live.cjs открывает реальные общие диалоги Mainsail, поэтому запускать только при отсутствии других операций. Проверены MESH_DIALOG и Закрыть, MESH_SELECT для s1_test.gcode и Отмена. Доступны ABS_100 и замер 9×9. Выбор и билет очищены. В предварительных запусках ожидание инициализации клиента истекало, итоговый сценарий ждёт готовности панели.

Для смены и обрыва нити [генератор](../scripts/render-filament-preview.py) исполняет макросы на модели в памяти. События передаются только вкладке Chrome. Проверена отрисовка, кнопки обслуживания не нажимались. На принтер не отправлялись M600, PAUSE, START_PRINT, команды перемещения или нагрева. Последний снимок — standby, XYZ не базированы, сопло 25,28 °C, стол 24,31 °C, цели нулевые. Снимки состояния не являются непрерывной телеметрией.

До печати отдельно проверить физическую парковку, возврат, прайм и обработку PC15 при реальной паузе. Прямой запуск файла сейчас не рекомендован.

## Испытание PAUSE и отмены

[Холодная парковка](cold-pause.md) 23.12.2026. PAUSE и CANCEL_PRINT проверены на принтере, холодный RESUME заблокирован штатно. Возврат к детали не испытан.

## Холодное испытание на Orange Pi

[Физический DRY_RUN](dry-run-live.md) пройден 23.12.2026. Установлены три обновлённых макрофайла, проверены возврат, повторная парковка и отмена без нагрева и экструзии.

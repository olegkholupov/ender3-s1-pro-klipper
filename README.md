# Ender-3 S1 Pro · Klipper

Миграция конкретного принтера с Creality Sonic Pad на Orange Pi Zero 3. [Orange Pi подключён к исходному MCU](docs/stage6.md). Получен ready. [Проверены показания датчиков в покое](docs/stage7.md). Испытания движения и нагрева впереди.

Начать с [текущего состояния](TASK_STATUS.md) и [плана работ](docs/roadmap.md).

- [Установка и проверка хоста](docs/stage3.md) и [шаблоны](deploy/stage3)
- [Аудит Sonic Pad](docs/audits/sonic-pad-audit.md) и [оборудование](docs/hardware.md)
- [Архитектура](docs/architecture.md) и [решения](docs/decisions.md)
- [Перенос](docs/migration.md), [возврат](docs/recovery.md) и [калибровки](docs/calibration.md)
- [История изменений](CHANGELOG.md)

Локальный снимок хранится в `backup/sonic-pad/2026-12-22/`, фото платы и увеличенный фрагмент — в `assets/photos/`. Git их игнорирует. При клонировании эти материалы нужно переносить отдельно.

## Миграция на upstream

- [Совместимость конфигурации Sonic Pad](docs/audits/upstream-klipper.md) и [результаты разбора](docs/audits/sonic-pad-parser.txt).
- [Кандидат прошивки STM32F401](docs/firmware-f401.md). Сборка проверена, аппаратного допуска нет.
- [Доступ к Orange Pi по SSH и первичная настройка](docs/armbian-setup.md)

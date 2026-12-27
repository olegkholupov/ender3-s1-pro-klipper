# Ender-3 S1 Pro · Klipper

> [D11](docs/mesh-11x11.md) установлен на Orange Pi. [ABS_100_11](docs/abs-100-11-20261226.md) измерена и зарегистрирована на нашем экземпляре. Перед установкой на другой экземпляр измерьте смещение щупа и проверьте доступность точек. Профиль ABS_100_11 создаётся на конкретном принтере.

Переход с Sonic Pad на Orange Pi Zero 3 выполнен. Хост и STM32F401 работают на Klipper 9ef7a5b. [Результаты печати R06](docs/cableguard-r06.md).

**[Пошаговое руководство для второго Ender-3 S1 Pro](docs/second-printer.md)**

Начать с [текущего состояния](TASK_STATUS.md) и [плана работ](docs/roadmap.md).

- [Установка и проверка хоста](docs/stage3.md) и [шаблоны](deploy/stage3)
- [Аудит Sonic Pad](docs/audits/sonic-pad-audit.md) и [оборудование](docs/hardware.md)
- [Архитектура](docs/architecture.md) и [решения](docs/decisions.md)
- [Перенос](docs/migration.md), [возврат](docs/recovery.md) и [калибровки](docs/calibration.md)
- [История изменений](CHANGELOG.md)

Локальный снимок хранится в `backup/sonic-pad/2026-12-22/`, фото платы и увеличенный фрагмент — в `assets/photos/`. Git их игнорирует. При клонировании эти материалы нужно переносить отдельно.

## Миграция на upstream

- [Совместимость конфигурации Sonic Pad](docs/audits/upstream-klipper.md) и [результаты разбора](docs/audits/sonic-pad-parser.txt).
- [Сборка, запись и проверка STM32F401](docs/firmware-f401.md). Возврат на исходную прошивку физически не испытан.
- [Доступ к Orange Pi по SSH и первичная настройка](docs/armbian-setup.md)

26.12.2026 · На проверенном экземпляре включена D11, X/Y 5…225, edges_verified=True. [Pinecil R04 на одном столе](orca/d11/pinecil-r04/combined/README.md) нарезан и проверен без печати. Пределы механики и сетка 11×11 не изменены.

# Оборудование

| Узел | Источник и состояние |
|---|---|
| Ender-3 S1 Pro | Фото в assets/photos/mainboard.png и mcu-detail.png |
| MCU | Прошивка сообщает stm32f401xc, 84 МГц, USART1 PA10/PA9, 250000 бод |
| USB | Путь Sonic Pad /dev/serial/by-id/usb_serial_1 специфичен для хоста |
| Датчики | В конфигурации CR Touch и датчик филамента PC15 |
| Orange Pi Zero 3 | Целевой хост. RAM, питание и носитель предстоит проверить |

[Профиль Klipper](https://github.com/Klipper3d/klipper/blob/master/config/printer-creality-ender3-s1-2021.cfg) для F401 указывает загрузчик 64 KiB. Фактическое смещение на этой плате пока не проверено. Фото не позволяет уверенно определить полный суффикс микросхемы.

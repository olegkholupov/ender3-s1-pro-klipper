# Архитектура

Сейчас Sonic Pad выполняет функции Linux-хоста. В целевой схеме эти функции переходят на Orange Pi. В каждый момент к плате подключён только один управляющий хост.

```mermaid
sequenceDiagram
    participant UI as Браузер с Mainsail
    participant API as Moonraker
    participant Host as Klipper на Orange Pi
    participant MCU as STM32F401
    UI->>API: Запрос состояния
    API->>Host: Запрос объектов Klipper
    MCU-->>Host: Показания датчиков по USB Serial
    Host-->>API: Состояние принтера
    API-->>UI: Обновление по WebSocket
```

Mainsail отображает состояние, Moonraker предоставляет API и доступ к файлам. Klipper Host планирует движения. MCU исполняет команды по времени и опрашивает датчики. Слайсер взаимодействует с Moonraker. Камера, экран и Prometheus Forge остаются опциями.

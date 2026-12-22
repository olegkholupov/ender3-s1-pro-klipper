# Возврат на Sonic Pad

## Пока MCU не менялся

Остановить работу нового хоста. При выключенном принтере вернуть USB на исходный порт Sonic Pad. Проверить ready, температуры и нулевые цели нагрева. При расхождениях сохранить логи и сравнить конфигурацию с архивом. Не перезаписывать настройки автоматически.

## До перепрошивки MCU

Получить совместимый с исходным Sonic Pad образ для точной ревизии платы. Зафиксировать источник, SHA-256, загрузчик, носитель, имя файла и процедуру восстановления в firmware/recovery. Проверить доступность исходного хоста и сохранить независимую копию архива. Пока этих данных нет, возврат после прошивки не подтверждён.

## Контроль целостности

Из корня проекта в PowerShell 7 выполнить проверку распакованного снимка.

```powershell
$root = 'backup/sonic-pad/2026-12-22'
$entries = Get-Content "$root/SHA256SUMS.txt" -ErrorAction Stop
if ($entries.Count -ne 21) { throw 'Unexpected manifest size' }
foreach ($entry in $entries) {
    $hash, $name = $entry -split '  ', 2
    if ((Get-FileHash -LiteralPath "$root/$name" -ErrorAction Stop).Hash -ne $hash) { throw $name }
}
```

Хеш архива приведён в [аудите](audits/sonic-pad-audit.md).

<#
.SYNOPSIS
  Резервна копія бази даних PostgreSQL з Docker Compose.

.DESCRIPTION
  Створює копію у форматі pg_dump (custom, стиснутий) всередині контейнера db, переносить її в теку backups,
  перевіряє, що файл можна прочитати (pg_restore --list), і залишає лише останні копії.
  Копія містить усі таблиці (користувачі, сповіщення, журнал аудиту, версію міграцій), тому зберігайте її як секрет.
  Тека backups не потрапляє в Git.

.PARAMETER OutDir
  Тека для копій (відносно кореня проєкту). За замовчуванням backups.

.PARAMETER Keep
  Скільки останніх копій залишати (старіші cybersec-*.dump видаляються). За замовчуванням 10.

.EXAMPLE
  PowerShell -ExecutionPolicy Bypass -File .\scripts\backup-db.ps1
#>
param(
    [string]$OutDir = "backups",
    [ValidateRange(1, 1000)][int]$Keep = 10
)

try {
    Set-Location (Split-Path -Parent $PSScriptRoot)   # корінь проєкту (там docker-compose.yml і .env)
    . (Join-Path $PSScriptRoot "db-common.ps1")

    $settings = Get-EnvSettings
    $user = $settings["POSTGRES_USER"]
    $database = $settings["POSTGRES_DB"]
    Assert-DatabaseRunning -User $user -Database $database

    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    $folder = (Resolve-Path $OutDir).Path
    $name = "cybersec-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".dump"
    $target = Join-Path $folder $name
    $relativeTarget = Join-Path $OutDir $name   # docker compose cp не любить літеру диска (C:) у шляху, тому відносний шлях

    try {
        Write-Host "1/3 Створення копії бази '$database' всередині контейнера..."
        Invoke-Compose exec -T db pg_dump -U $user -d $database -Fc -f "/tmp/$name"

        Write-Host "2/3 Копіювання файлу на комп'ютер..."
        Invoke-Compose cp "db:/tmp/$name" $relativeTarget

        Write-Host "3/3 Перевірка, що копію можна прочитати..."
        $entries = @(Invoke-Compose exec -T db pg_restore --list "/tmp/$name" | Where-Object { $_ -and -not $_.StartsWith(";") })
    }
    finally {
        & docker compose exec -T db rm -f "/tmp/$name" | Out-Null
    }

    $file = Get-Item $target -ErrorAction Stop
    if ($file.Length -eq 0 -or $entries.Count -eq 0) {
        throw "Копія порожня або пошкоджена: $target"
    }

    $old = @(Get-ChildItem -Path $folder -Filter "cybersec-*.dump" | Sort-Object LastWriteTime -Descending | Select-Object -Skip $Keep)
    foreach ($item in $old) {
        Remove-Item -Path $item.FullName
        Write-Host "Видалено стару копію: $($item.Name)"
    }

    $megabytes = [math]::Round($file.Length / 1MB, 2)
    Write-Host ""
    Write-Host "Готово: $target" -ForegroundColor Green
    Write-Host "Розмір: $megabytes МБ, об'єктів у копії: $($entries.Count)"
    Write-Host "Перевірити відновлення, не чіпаючи робочу БД:"
    Write-Host "  PowerShell -ExecutionPolicy Bypass -File .\scripts\restore-db.ps1 -File `"$target`" -VerifyOnly"
}
catch {
    Write-Host "ПОМИЛКА: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

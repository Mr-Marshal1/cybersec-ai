<#
.SYNOPSIS
  Відновлення бази даних PostgreSQL з копії, створеної backup-db.ps1.

.DESCRIPTION
  З параметром -VerifyOnly відновлює копію в тимчасову базу cybersec_verify, показує кількість рядків у ключових
  таблицях і видаляє тимчасову базу. Робоча БД не змінюється: так перевіряють, що копію справді можна відновити.

  Без -VerifyOnly ЗАМІНЮЄ дані робочої БД даними з копії (після підтвердження YES): зупиняє backend, виконує
  pg_restore --clean --if-exists і знову запускає backend.

.PARAMETER File
  Шлях до файлу копії (*.dump).

.PARAMETER VerifyOnly
  Лише перевірка відновлення в тимчасову базу.

.EXAMPLE
  PowerShell -ExecutionPolicy Bypass -File .\scripts\restore-db.ps1 -File .\backups\cybersec-20261114-120000.dump -VerifyOnly
#>
param(
    [Parameter(Mandatory = $true)][string]$File,
    [switch]$VerifyOnly
)

$remote = "/tmp/restore.dump"
$copied = $false

try {
    Set-Location (Split-Path -Parent $PSScriptRoot)   # корінь проєкту
    . (Join-Path $PSScriptRoot "db-common.ps1")

    if (-not (Test-Path $File)) { throw "Файл копії не знайдено: $File" }
    $source = (Resolve-Path $File).Path
    # docker compose cp не любить літеру диска (C:) у шляху, тому передаємо шлях відносно кореня проєкту
    $relativeSource = (Resolve-Path $File -Relative)
    if ($relativeSource.Contains(":")) {
        throw "Покладіть файл копії в теку проєкту (наприклад, у backups) і повторіть команду."
    }

    $settings = Get-EnvSettings
    $user = $settings["POSTGRES_USER"]
    $database = $settings["POSTGRES_DB"]
    Assert-DatabaseRunning -User $user -Database $database

    Write-Host "Копіювання файлу в контейнер..."
    Invoke-Compose cp $relativeSource "db:$remote"
    $copied = $true

    if ($VerifyOnly) {
        $temp = "cybersec_verify"
        Invoke-Compose exec -T db dropdb -U $user --if-exists $temp
        Invoke-Compose exec -T db createdb -U $user $temp
        try {
            Write-Host "Відновлення в тимчасову базу '$temp'..."
            Invoke-Compose exec -T db pg_restore -U $user -d $temp --no-owner --no-privileges $remote
            $sql = "SELECT 'users', count(*) FROM users UNION ALL SELECT 'traffic_flows', count(*) FROM traffic_flows UNION ALL SELECT 'phishing_checks', count(*) FROM phishing_checks UNION ALL SELECT 'alerts', count(*) FROM alerts UNION ALL SELECT 'alert_decisions', count(*) FROM alert_decisions UNION ALL SELECT 'audit_log', count(*) FROM audit_log;"
            Write-Host "Кількість рядків у відновленій копії:"
            Invoke-Compose exec -T db psql -U $user -d $temp -t -A -F " = " -c $sql
        }
        finally {
            & docker compose exec -T db dropdb -U $user --if-exists $temp | Out-Null
        }
        Write-Host ""
        Write-Host "Копію відновлено успішно, робочу базу не змінено." -ForegroundColor Green
    }
    else {
        Write-Host "УВАГА: дані бази '$database' буде ЗАМІНЕНО даними з копії:" -ForegroundColor Yellow
        Write-Host "  $source"
        $answer = Read-Host "Щоб продовжити, введіть YES великими літерами"
        if ($answer -ne "YES") {
            Write-Host "Скасовано, нічого не змінено."
            exit 1
        }
        Write-Host "Зупинка backend (щоб не було відкритих підключень до БД)..."
        Invoke-Compose stop backend
        try {
            Write-Host "Відновлення бази '$database'..."
            Invoke-Compose exec -T db pg_restore -U $user -d $database --clean --if-exists --no-owner --no-privileges $remote
        }
        finally {
            Write-Host "Запуск backend..."
            & docker compose start backend
        }
        Write-Host ""
        Write-Host "База відновлена з копії." -ForegroundColor Green
    }
}
catch {
    Write-Host "ПОМИЛКА: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    if ($copied) { & docker compose exec -T db rm -f $remote | Out-Null }
}

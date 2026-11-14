# Спільні функції скриптів резервного копіювання. Підключається командою: . (Join-Path $PSScriptRoot "db-common.ps1")

function Get-EnvSettings {
    # Читає .env у корені проєкту (поточна тека має бути коренем проєкту) і перевіряє потрібні змінні
    $path = Join-Path (Get-Location).Path ".env"
    if (-not (Test-Path $path)) {
        throw "Не знайдено файл .env у корені проєкту. Створіть його: Copy-Item .env.example .env"
    }
    $values = @{}
    foreach ($line in Get-Content -Path $path -Encoding UTF8) {
        $text = $line.Trim()
        if ($text -eq "" -or $text.StartsWith("#")) { continue }
        $index = $text.IndexOf("=")
        if ($index -lt 1) { continue }
        $values[$text.Substring(0, $index).Trim()] = $text.Substring($index + 1).Trim()
    }
    foreach ($name in @("POSTGRES_USER", "POSTGRES_DB")) {
        if (-not $values.ContainsKey($name) -or $values[$name] -eq "") {
            throw "У файлі .env не задано $name"
        }
    }
    return $values
}

function Invoke-Compose {
    # Запускає docker compose й зупиняє скрипт, якщо команда завершилась з помилкою
    & docker compose @args
    if ($LASTEXITCODE -ne 0) {
        throw "Помилка команди: docker compose $($args -join ' ') (код $LASTEXITCODE)"
    }
}

function Assert-DatabaseRunning {
    param([string]$User, [string]$Database)
    & docker compose exec -T db pg_isready -U $User -d $Database | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "База даних не відповідає. Запустіть її: docker compose up -d db"
    }
}

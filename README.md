# Cybersecurity AI Platform

ІС кібербезпеки з AI: веб-платформа для виявлення аномалій у мережевому трафіку та фішингових атак
(курсова робота з дисципліни «Інноваційні інформаційні технології»).

## Структура

```
backend/    FastAPI, контракт OpenAPI, бізнес-логіка, ML-модулі
frontend/   React (Vite)
ml/         експерименти та навчання моделей (далі)
data/       датасети (не потрапляють у Git)
docs/       схеми, діаграми, матеріали для пояснювальної записки
```

## Запуск (Windows 11, PowerShell)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Після запуску:

- Frontend: http://localhost:5173
- Swagger UI (документація API): http://localhost:8000/docs
- Перевірка стану: http://localhost:8000/api/v1/health

Зупинка: `Ctrl+C`, потім `docker compose down`. Разом зі стиранням даних БД: `docker compose down -v`.

## Тести backend

```powershell
docker compose run --rm backend pytest
```

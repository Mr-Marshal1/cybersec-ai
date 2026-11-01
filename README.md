# Cybersecurity AI Platform

ІС кібербезпеки з AI: веб-платформа для виявлення аномалій у мережевому трафіку та фішингових атак
(курсова робота з дисципліни «Інноваційні інформаційні технології»).

## Структура

```
backend/    FastAPI, контракт OpenAPI, автентифікація, моделі даних, міграції Alembic, ML-модулі (app/ml)
frontend/   React (Vite)
ml/         навчені моделі (artifacts/, не в Git)
data/       датасети (не потрапляють у Git), інструкція: data/README.md
docs/       схеми, діаграми, метрики й графіки моделей (docs/ml) для пояснювальної записки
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

## База даних і міграції

Схему БД створює Alembic. Моделі описані в `backend/app/models/`, ER-діаграма — у `docs/er-diagram.png`.

```powershell
docker compose run --rm backend alembic revision --autogenerate -m "опис змін"
docker compose run --rm backend alembic upgrade head
docker compose exec db psql -U cyber -d cybersec -c "\dt"
```

## Початкові дані та автентифікація

Спершу задайте `ADMIN_EMAIL`, `ADMIN_PASSWORD` і власний `JWT_SECRET` у `.env`, потім:

```powershell
docker compose run --rm backend python -m app.seed
```

Вхід: у Swagger UI натисніть **Authorize** і введіть email та пароль. Публічної реєстрації немає:
нових користувачів створює адміністратор через `POST /api/v1/users`.

| Роль | Можливості |
|---|---|
| admin | Усе, включно з керуванням користувачами |
| analyst | Робота зі сповіщеннями (з наступних кроків) |
| user | Подання URL і листів на перевірку (з наступних кроків) |

## AI-модуль виявлення аномалій у трафіку

Порівнюються три моделі: baseline (порогове правило), Isolation Forest (без учителя) і Random Forest
(з учителем). Датасет: UNSW-NB15, інструкція з завантаження — `data/README.md`.

```powershell
# швидка перевірка на малій вибірці (1–2 хвилини)
docker compose run --rm backend python -m app.ml.train_traffic --sample 20000 --trees 50

# повне навчання
docker compose run --rm backend python -m app.ml.train_traffic
```

Результат: `docs/ml/metrics_traffic.json` та графіки `docs/ml/traffic_*.png` (комітяться),
моделі `ml/artifacts/*.joblib` (не комітяться).

## Тести backend

```powershell
docker compose run --rm backend pytest
```

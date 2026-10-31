# Cybersecurity AI Platform

ІС кібербезпеки з AI: веб-платформа для виявлення аномалій у мережевому трафіку та фішингових атак
(курсова робота з дисципліни «Інноваційні інформаційні технології»).

## Структура

```
backend/    FastAPI, контракт OpenAPI, автентифікація, моделі даних, міграції Alembic, ML-модулі
frontend/   React (Vite)
ml/         експерименти та навчання моделей (далі)
data/       датасети (не потрапляють у Git)
docs/       схеми, діаграми, матеріали для пояснювальної записки (ER-діаграма тощо)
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
# створити міграцію за змінами в моделях (після змін у backend/app/models)
docker compose run --rm backend alembic revision --autogenerate -m "опис змін"

# застосувати всі міграції до БД
docker compose run --rm backend alembic upgrade head

# переглянути таблиці
docker compose exec db psql -U cyber -d cybersec -c "\dt"
```

## Початкові дані та автентифікація

Спершу задайте `ADMIN_EMAIL`, `ADMIN_PASSWORD` і власний `JWT_SECRET` у `.env`, потім:

```powershell
docker compose run --rm backend python -m app.seed
```

Створюється адміністратор і початкові пороги Decision Engine (повторний запуск нічого не дублює).

Вхід: у Swagger UI (http://localhost:8000/docs) натисніть **Authorize** і введіть email та пароль.
Публічної реєстрації немає: нових користувачів створює адміністратор через `POST /api/v1/users`.

| Роль | Можливості |
|---|---|
| admin | Усе, включно з керуванням користувачами |
| analyst | Робота зі сповіщеннями (з наступних кроків) |
| user | Подання URL і листів на перевірку (з наступних кроків) |

## Тести backend

```powershell
docker compose run --rm backend pytest
```

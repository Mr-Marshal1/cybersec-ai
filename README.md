# Cybersecurity AI Platform

ІС кібербезпеки з AI: веб-платформа для виявлення аномалій у мережевому трафіку та фішингових атак
(курсова робота з дисципліни «Інноваційні інформаційні технології»).

## Структура

```
backend/    FastAPI, контракт OpenAPI, автентифікація, Decision Engine, моделі даних, міграції Alembic, ML-модулі (app/ml)
frontend/   React (Vite)
ml/         навчені моделі (artifacts/, не в Git)
data/       датасети (не потрапляють у Git), інструкція: data/README.md
docs/       схеми, діаграми (ER, стани сповіщення), метрики й графіки моделей (docs/ml) для пояснювальної записки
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
| admin | Усе, включно з керуванням користувачами та журналом аудиту |
| analyst | Завантаження трафіку, сповіщення, рішення щодо них, метрики |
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

## Конвеєр обробки трафіку (Decision Engine)

Після навчання моделі її потрібно зареєструвати (створюється запис у БД і встановлюються рекомендовані пороги):

```powershell
docker compose run --rm backend python -m app.ml.register_traffic_model
```

Далі в Swagger UI (увійдіть як admin або analyst):

1. `POST /api/v1/traffic/batches`: завантажте CSV з потоками (формат як у UNSW-NB15). Відповідь `202` з `id` завдання.
   Необов'язковий заголовок `Idempotency-Key` захищає від дублів при повторному надсиланні.
2. `GET /api/v1/traffic/batches/{id}`: статус (`queued` → `processing` → `done` або `failed`), кількість сповіщень, `automation_rate`.
3. `GET /api/v1/alerts`: черга сповіщень (найвища оцінка першою), фільтри `status`, `severity`, `module`.

Маршрутизація за порогами `low` / `high` з таблиці `detection_thresholds`:

| Оцінка моделі | Зона | Що відбувається |
|---|---|---|
| < low | AUTO | Потік зберігається в журналі, сповіщення немає |
| low … high | REVIEW | Сповіщення в черзі аналітика (severity medium або high) |
| ≥ high | CRITICAL | Критичне сповіщення, `requires_approval`: дію виконує лише людина |

Оцінка роботи Decision Engine на тестовій вибірці (automation rate, manual intervention rate, пропущені атаки):

```powershell
docker compose run --rm backend python -m app.ml.evaluate_routing
```

Результат: `docs/ml/routing_traffic.json` і `docs/ml/traffic_routing.png`.

## Рішення аналітика, метрики та журнал аудиту

Стани сповіщення описує скінченний автомат (`docs/alert-state-machine.png`, код: `backend/app/services/workflow.py`).
У БД сповіщення створюється одразу в стані `needs_review`; етапи `new → scored → auto_logged` для потоків із низькою
оцінкою відповідають кроку конвеєра (потік зберігається без сповіщення).

У Swagger UI (увійдіть як admin або analyst):

1. `POST /api/v1/alerts/{id}/decision`: `{"decision": "confirmed" | "false_positive", "comment": "..."}`.
   Можливе лише зі стану `needs_review` і лише один раз (повторне рішення: `409`).
   Для критичних сповіщень (`requires_approval`) коментар обов'язковий (`422`): AI рекомендує, дозвіл дає людина.
2. `POST /api/v1/alerts/{id}/resolve`: закриття після реагування (`confirmed` або `false_positive` → `resolved`).
3. `GET /api/v1/metrics/summary`: automation rate, manual intervention rate, **override rate** (частка відхилених
   аналітиком сповіщень серед усіх рішень, окремо за рівнями severity), середній час до рішення.
4. `GET /api/v1/audit-log` (лише admin): хто, що і коли зробив; фільтри `action`, `entity_type`, `entity_id`, `actor_id`.

Помилки всіх захищених ендпоінтів мають єдиний формат `{code, message, details}`, він описаний у Swagger.

## Тести backend

```powershell
docker compose run --rm backend pytest
```

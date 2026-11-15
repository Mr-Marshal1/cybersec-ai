# Cybersecurity AI Platform

ІС кібербезпеки з AI: веб-платформа для виявлення аномалій у мережевому трафіку та фішингових атак
(курсова робота з дисципліни «Інноваційні інформаційні технології»).

## Структура

```
backend/    FastAPI, контракт OpenAPI, автентифікація, Decision Engine, моделі даних, міграції Alembic, ML-модулі (app/ml)
frontend/   React (Vite): вхід, ролі, навігація (12.1), перевірка URL / листа (12.2), сповіщення та рішення аналітика (12.3); метрики й адміністрування (12.4–12.5)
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
| user | Подання URL і листів на перевірку фішингу та перегляд власних перевірок |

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

## AI-модуль виявлення фішингових URL

Оцінка ґрунтується лише на рядку URL (40 лексичних ознак; сторінку за посиланням не завантажуємо). Порівнюються
три моделі: baseline (порогове правило), логістична регресія та Random Forest. Датасет: PhiUSIIL (UCI, CC BY 4.0),
інструкція з завантаження: `data/README.md`.

```powershell
# швидка перевірка на малій вибірці
docker compose run --rm backend python -m app.ml.train_phishing --sample 20000 --trees 50

# повне навчання
docker compose run --rm backend python -m app.ml.train_phishing

# перевірити довільні посилання навченою моделлю
docker compose run --rm backend python -m app.ml.check_url "https://www.wikipedia.org" "http://paypal.com@secure-check.example.top/login"
```

Дані розділяються двома способами: «випадково» та «домени не перетинаються» (жоден домен не потрапляє
і в навчання, і в тест). Основними вважаються результати другого способу, бо він чесніше показує якість на нових сайтах.
Протокол `https`, початкове `www.` і кінцеві `/` модель навмисно не бачить (див. `normalize_url` у `backend/app/ml/phishing.py`).

**Зміщення датасету.** У PhiUSIIL легітимні URL майже завжди «голі» (лише домен, без шляху), а фішингові часто мають шлях.
Тому ознаки шляху дають моделі шорткат «є шлях = фішинг». Щоб оцінити його вплив, навчаються дві версії Random Forest
(усі ознаки та лише ознаки хоста), а якість додатково вимірюється на URL без шляху, де є обидва класи.
Яку модель зберегти для сервісу, задає параметр `--served-model full|host`. У сервісі використовується `host`.

Поверх моделі працюють **правила** (`backend/app/ml/phishing_rules.py`): `@` у посиланні, IP замість домену, чужий бренд,
скорочувач тощо. Оцінка URL = `1 - (1 - модель) * (1 - правила)`, тобто правила лише підвищують підозру, а «безпечним»
посилання вважає лише модель. Ваги правил задано експертно (не навчено), а внесок правил вимірюється на тестовій вибірці:
навчання друкує блок «Правила поверх моделі» та зберігає його в `metrics_phishing.json` (ключ `hybrid`).

Результат: `docs/ml/metrics_phishing.json` та графіки `docs/ml/phishing_*.png` (комітяться),
модель `ml/artifacts/phishing_random_forest.joblib` (не комітиться).

## Перевірка URL і листів на фішинг (API)

Після навчання модель реєструється (запис у БД і рекомендовані пороги для модуля `phishing`):

```powershell
docker compose run --rm backend python -m app.ml.register_phishing_model
```

Схема БД отримала нове поле `phishing_checks.details` (пояснення оцінки), тому потрібна міграція:

```powershell
docker compose run --rm backend alembic revision --autogenerate -m "phishing_checks details"
docker compose run --rm backend alembic upgrade head
```

Ендпоінти (доступні будь-якому авторизованому користувачу, зокрема ролі `user`):

| Метод | Шлях | Призначення |
|---|---|---|
| POST | `/api/v1/phishing/checks` | `{"url": "..."}` або `{"email_text": "..."}` (рівно одне поле): вердикт із поясненням, `201` |
| GET | `/api/v1/phishing/checks` | Історія: користувач бачить свої, аналітик і admin усі; фільтр `verdict`, `limit`, `offset` |
| GET | `/api/v1/phishing/checks/{id}` | Одна перевірка (чужа для звичайного користувача: `404`) |

Вердикт визначає той самий Decision Engine за порогами `detection_thresholds` для модуля `phishing`:

| Оцінка | Вердикт | Що відбувається |
|---|---|---|
| < low | `legitimate` | Завершено автоматично, сповіщення немає |
| low … high | `suspicious` | Сповіщення в спільній черзі (`GET /alerts?module=phishing`), severity medium або high |
| ≥ high | `phishing` | Критичне сповіщення, `requires_approval`: блокування лише після підтвердження аналітиком |

Для листа оцінюється кожне посилання з тексту (`http://`, `https://`, `www.`; до 20 шт.) і береться найпідозріліше;
ознаки соціальної інженерії в тексті (терміновість, прохання пароля, погроза блокування тощо; укр. та англ.) підвищують
оцінку за тим самим правилом. Правила для тексту є евристиками: відкритого датасету листів у проєкті немає, тому їхню
якість не виміряно. Сторінку за посиланням система не відкриває. Перевірка з командного рядка тією ж логікою:

```powershell
docker compose run --rm backend python -m app.ml.check_url "http://paypal.com@secure-check.example.top/login"
```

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
3. `GET /api/v1/metrics/summary`: automation rate, manual intervention rate (для трафіку в блоці `flows`, для перевірок
   фішингу в блоці `checks`), **override rate** (частка відхилених аналітиком сповіщень серед усіх рішень, окремо за рівнями
   severity), середній час до рішення.
4. `GET /api/v1/audit-log` (лише admin): хто, що і коли зробив; фільтри `action`, `entity_type`, `entity_id`, `actor_id`.

Помилки всіх захищених ендпоінтів мають єдиний формат `{code, message, details}`, він описаний у Swagger.

## Пороги Decision Engine (налаштування)

Пороги `low` / `high` для кожного модуля (`traffic`, `phishing`) зберігаються в БД, їх можна змінювати без перезапуску.
Нові пороги діють одразу: трафік читає їх при створенні завдання, фішинг при кожній перевірці. Уже створені
сповіщення не перераховуються.

| Метод | Шлях | Хто | Призначення |
|---|---|---|---|
| GET | `/api/v1/settings/thresholds` | analyst, admin | Поточні пороги всіх модулів |
| GET | `/api/v1/settings/thresholds/{module}/preview?low=&high=` | analyst, admin | Як збережені оцінки розподілилися б за зонами (скільки автоматично, скільки до аналітика). Без параметрів показує поточні пороги. Нічого не змінює |
| PUT | `/api/v1/settings/thresholds/{module}` | admin | `{"low": 0.3, "high": 0.64, "comment": "причина"}`: нові пороги; умова 0 ≤ low < high ≤ 1 |

Кожна зміна пишеться в журнал аудиту (`threshold.update`: старі й нові значення, причина, хто змінив). Команда
`register_traffic_model` / `register_phishing_model` після повторного навчання знову виставляє рекомендовані пороги.

## Резервне копіювання БД

Скрипти в теці `scripts/` (PowerShell, Docker Compose; БД має бути запущена: `docker compose up -d db`):

```powershell
# створити копію в backups\cybersec-РРРРММДД-ГГххсс.dump (залишаються останні 10)
PowerShell -ExecutionPolicy Bypass -File .\scripts\backup-db.ps1

# перевірити, що копію можна відновити, не чіпаючи робочу БД (тимчасова база cybersec_verify)
PowerShell -ExecutionPolicy Bypass -File .\scripts\restore-db.ps1 -File .\backups\cybersec-РРРРММДД-ГГххсс.dump -VerifyOnly

# відновити робочу БД з копії (ЗАМІНЮЄ дані, просить підтвердження YES, на час відновлення зупиняє backend)
PowerShell -ExecutionPolicy Bypass -File .\scripts\restore-db.ps1 -File .\backups\cybersec-РРРРММДД-ГГххсс.dump
```

Копія створюється `pg_dump -Fc` (стиснутий формат), перевіряється `pg_restore --list` і містить версію міграцій Alembic.
Тека `backups/` не потрапляє в Git: у копії є користувачі, сповіщення й журнал аудиту.

## Веб-інтерфейс (frontend)

Відкрийте http://localhost:5173 і увійдіть обліковим записом, створеним командою `python -m app.seed`
(за замовчуванням `admin@example.com`, пароль із `ADMIN_PASSWORD` у `.env`). Інші облікові записи створює адміністратор
через `POST /api/v1/users` (Swagger). Запити до API йдуть на `/api/v1/...`: у режимі розробки Vite проксує їх на backend,
тому CORS для браузера не потрібен.

| Роль | Розділи меню |
|---|---|
| Користувач | Огляд, Перевірка URL / листа |
| Аналітик безпеки | + Сповіщення, Метрики, Аналіз трафіку, Пороги |
| Адміністратор | + Журнал аудиту, Користувачі |

Структура `frontend/src`:

```
hooks/            useQuery: завантаження даних зі скасуванням застарілих запитів
api/client.js     єдиний клієнт API: токен, формат помилок {code, message, details}, 401 → завершення сесії
auth/             токен у localStorage, AuthContext (вхід, вихід, відновлення сесії), ролі
router/           мінімальний маршрутизатор на History API без зовнішніх залежностей
routes.js         таблиця маршрутів: з неї будуються меню та перевірка ролей
pages/            сторінки: Вхід, Огляд, Перевірка URL / листа (pages/check), Сповіщення (pages/alerts); решта розділів: заглушки до частин 12.4–12.5
```

Токен зберігається в `localStorage` і діє 60 хвилин; після завершення сесії користувача повертає на сторінку входу.
Перевірка ролей у меню лише зручність інтерфейсу: справжній контроль доступу виконує backend (403).

Сторінка «Перевірка URL / листа» (`/check`, усі ролі): вкладки «Посилання» і «Текст листа», вердикт із шкалою зон
(пороги беруться з відповіді API), оцінка моделі й правил окремо, список правил, що спрацювали, для листа: посилання з
нього та ознаки тиску в тексті. Нижче історія перевірок (користувач бачить свої, аналітик і адмін усі) з фільтром за
вердиктом і пагінацією; клік по рядку показує пояснення тієї перевірки. Аналітик за номером сповіщення переходить у
чергу сповіщень.

Сторінка «Сповіщення» (`/alerts`, аналітик і адміністратор): черга з фільтрами за статусом (типово «Очікують рішення»),
модулем і важливістю; спершу найвища оцінка. Фільтри й номер сторінки зберігаються в адресі
(`/alerts?module=phishing&severity=critical&page=2`): посилання на відфільтрований список можна надіслати колезі, а «Назад»
повертає до попередніх фільтрів. Сторінка сповіщення (`/alerts/:id`) показує етапи обробки (очікує рішення → рішення
ухвалено → закрито), оцінку зі шкалою зон, пояснення джерела (для трафіку адреси, протокол, ознаки потоку; для фішингу URL
або уривок листа та спрацьовані правила) і форму рішення. Рішення («Підтвердити атаку» / «Хибна тривога») ухвалюється один
раз, тому перед збереженням просимо підтвердження; для критичних сповіщень коментар обов'язковий. Підтверджене або
відхилене сповіщення закривається окремою дією. Якщо інший аналітик устиг ухвалити рішення раніше (409), показується
повідомлення й актуальний стан.

Тести логіки frontend (клієнт API, маршрути, права доступу, валідація й форматування перевірки), без додаткових залежностей:

```powershell
docker compose run --rm frontend npm test
```

## Тести backend

```powershell
docker compose run --rm backend pytest
```

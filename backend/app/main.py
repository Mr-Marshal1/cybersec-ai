"""Точка входу backend. OpenAPI-документація доступна за адресою /docs."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import alerts, audit, auth, health, metrics, phishing, settings as settings_api, traffic, users
from app.config import settings
from app.errors import register_error_handlers
from app.schemas.errors import error_response

app = FastAPI(
    title=settings.app_name,
    version="0.6.0",
    description="ІС кібербезпеки з AI: виявлення аномалій у мережевому трафіку та фішингових атак.",
)

register_error_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Помилки, спільні для всіх захищених ендпоінтів. Вони описують реальний формат відповідей
# (app/errors.py), тому Swagger показує {code, message, details}, а не стандартну схему FastAPI.
PROTECTED_ERRORS = {
    401: error_response(
        "unauthorized",
        "Потрібна автентифікація: токен відсутній, недійсний або прострочений",
        "Токен відсутній, недійсний або прострочений",
    ),
    403: error_response("forbidden", "Недостатньо прав для цієї дії", "Недостатньо прав для цієї дії"),
    422: error_response(
        "validation_error",
        "Некоректні вхідні дані",
        "Некоректні вхідні дані",
        details=[{"loc": ["query", "limit"], "msg": "Input should be less than or equal to 200", "type": "less_than_equal"}],
    ),
}

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(auth.router, prefix=settings.api_prefix)
for protected_router in (users.router, traffic.router, alerts.router, metrics.router, audit.router, settings_api.router):
    app.include_router(protected_router, prefix=settings.api_prefix, responses=PROTECTED_ERRORS)

# Перевірку фішингу може виконати будь-який авторизований користувач, тому відповіді 403 тут немає
app.include_router(
    phishing.router, prefix=settings.api_prefix, responses={code: PROTECTED_ERRORS[code] for code in (401, 422)}
)

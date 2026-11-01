"""Точка входу backend. OpenAPI-документація доступна за адресою /docs."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import alerts, auth, health, traffic, users
from app.config import settings
from app.errors import register_error_handlers

app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    description="ІС кібербезпеки з AI: виявлення аномалій у мережевому трафіку та фішингових атак.",
)

register_error_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(users.router, prefix=settings.api_prefix)
app.include_router(traffic.router, prefix=settings.api_prefix)
app.include_router(alerts.router, prefix=settings.api_prefix)

"""Точка входу backend. OpenAPI-документація доступна за адресою /docs."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="ІС кібербезпеки з AI: виявлення аномалій у мережевому трафіку та фішингових атак.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings.api_prefix)

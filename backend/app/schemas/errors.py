"""Схема єдиного формату помилок. Потрібна лише для документації OpenAPI (Swagger):
самі відповіді формує app/errors.py."""
from typing import Any

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Any = None  # для validation_error: список {loc, msg, type}


def error_response(code: str, message: str, description: str, details: Any = None) -> dict:
    """Опис відповіді з помилкою для параметра `responses` у FastAPI:
    схема ErrorResponse плюс приклад саме для цього коду, щоб Swagger не показував той самий приклад для всіх помилок."""
    return {
        "model": ErrorResponse,
        "description": description,
        "content": {"application/json": {"example": {"code": code, "message": message, "details": details}}},
    }

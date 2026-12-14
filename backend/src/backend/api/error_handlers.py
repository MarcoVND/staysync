from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from backend.domain.errors import (
    DomainError,
    InvalidCredentialsError,
    InvalidSessionError,
    ModuleAccessDeniedError,
)

INVALID_CREDENTIALS_MESSAGE = "Correo o contraseña incorrectos"
INVALID_SESSION_MESSAGE = "Tu sesión no es válida o ha expirado"
ACCESS_DENIED_MESSAGE = "No tienes permiso para realizar esta acción"


def _error_response(
    status_code: int, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": message}, headers=headers)


async def _handle_invalid_credentials(_request: Request, _error: DomainError) -> JSONResponse:
    return _error_response(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS_MESSAGE)


async def _handle_invalid_session(_request: Request, _error: DomainError) -> JSONResponse:
    return _error_response(
        status.HTTP_401_UNAUTHORIZED, INVALID_SESSION_MESSAGE, {"WWW-Authenticate": "Bearer"}
    )


async def _handle_access_denied(_request: Request, _error: DomainError) -> JSONResponse:
    return _error_response(status.HTTP_403_FORBIDDEN, ACCESS_DENIED_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(InvalidCredentialsError, _handle_invalid_credentials)
    app.add_exception_handler(InvalidSessionError, _handle_invalid_session)
    app.add_exception_handler(ModuleAccessDeniedError, _handle_access_denied)

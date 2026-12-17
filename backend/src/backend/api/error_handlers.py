import logging
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.api.schemas.cash import CashShiftResponse
from backend.api.schemas.errors import ErrorResponse
from backend.domain.cash import CashShiftAlreadyOpenError
from backend.domain.errors import (
    CannotChangeOwnRoleError,
    CannotDeactivateSelfError,
    ConflictError,
    EmailAlreadyRegisteredError,
    EmailUnavailableError,
    ExpiredAuthTokenError,
    FieldValidationError,
    HotelNotFoundError,
    HotelSlugAlreadyExistsError,
    HotelUnavailableError,
    InvalidAuthTokenError,
    InvalidCredentialsError,
    InvalidReferenceError,
    InvalidSessionError,
    ModuleAccessDeniedError,
    ResourceNotFoundError,
    TooManyLoginAttemptsError,
    UserAlreadyActiveError,
)
from backend.domain.reservations import OutsideValidityError, TotalBelowPaidError

logger = logging.getLogger(__name__)

# Stable machine readable codes of the error envelope `{"code", "message", "details"}`.
SESSION_EXPIRED = "session_expired"
INVALID_CREDENTIALS = "invalid_credentials"
HOTEL_UNAVAILABLE = "hotel_unavailable"
TOO_MANY_ATTEMPTS = "too_many_attempts"
FORBIDDEN = "forbidden"
NOT_FOUND = "not_found"
METHOD_NOT_ALLOWED = "method_not_allowed"
CONFLICT = "conflict"
EMAIL_UNAVAILABLE = "email_unavailable"
USER_ALREADY_ACTIVE = "user_already_active"
CANNOT_CHANGE_OWN_ROLE = "cannot_change_own_role"
CANNOT_DEACTIVATE_SELF = "cannot_deactivate_self"
TOKEN_INVALID = "token_invalid"
TOKEN_EXPIRED = "token_expired"
VALIDATION_ERROR = "validation_error"
HTTP_ERROR = "http_error"
INTERNAL_ERROR = "internal_error"

INVALID_CREDENTIALS_MESSAGE = "Correo o contraseña incorrectos"
SESSION_EXPIRED_MESSAGE = "Tu sesión expiró"
HOTEL_UNAVAILABLE_MESSAGE = "Hotel suspendido, contacta a StaySync"
ACCESS_DENIED_MESSAGE = "No tienes permiso para realizar esta acción"
NOT_FOUND_MESSAGE = "No se encontró el recurso solicitado"
METHOD_NOT_ALLOWED_MESSAGE = "Método no permitido para este recurso"
EMAIL_TAKEN_MESSAGE = "Ya existe un usuario con ese correo"
# Same text for any hotel: it must not reveal that the account belongs to another one.
EMAIL_UNAVAILABLE_MESSAGE = "Este correo ya está en uso. Usa otro correo."
USER_ALREADY_ACTIVE_MESSAGE = "Este usuario ya definió su contraseña"
CANNOT_CHANGE_OWN_ROLE_MESSAGE = "No puedes cambiar tu propio rol"
CANNOT_DEACTIVATE_SELF_MESSAGE = "No puedes desactivar tu propia cuenta"
TOKEN_INVALID_MESSAGE = "El enlace no es válido"
TOKEN_EXPIRED_MESSAGE = "El enlace venció o ya se usó"
SLUG_TAKEN_MESSAGE = "Ya existe un hotel con ese identificador"
VALIDATION_MESSAGE = "Los datos enviados no son válidos"
INVALID_REFERENCE_MESSAGE = "El registro indicado no existe"
INTERNAL_ERROR_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo más tarde"
GENERIC_HTTP_ERROR_MESSAGE = "No se pudo procesar la solicitud"

FIELD_ERROR_MESSAGES = {
    "missing": "Este campo es obligatorio",
    "string_too_long": "El texto es demasiado largo",
    "string_too_short": "El texto es demasiado corto",
    "string_type": "Debe ser un texto",
    "int_type": "Debe ser un número entero",
    "int_parsing": "Debe ser un número entero",
    "bool_type": "Debe ser verdadero o falso",
    "decimal_parsing": "Debe ser un número",
    "decimal_type": "Debe ser un número",
    "finite_number": "Debe ser un número",
    "json_invalid": "El cuerpo de la solicitud no es un JSON válido",
    "enum": "El valor no es una opción válida",
    "greater_than": "El valor es demasiado pequeño",
    "greater_than_equal": "El valor es demasiado pequeño",
    "less_than": "El valor es demasiado grande",
    "less_than_equal": "El valor es demasiado grande",
}
DEFAULT_FIELD_ERROR_MESSAGE = "El valor no es válido"
# The first element of a validation error location says where the value came from.
REQUEST_PARTS = {"body", "query", "path", "header", "cookie"}
BODY_FIELD = "body"

WWW_AUTHENTICATE_BEARER = {"WWW-Authenticate": "Bearer"}

ExceptionHandler = Callable[[Request, Any], Awaitable[JSONResponse]]


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    envelope = ErrorResponse(code=code, message=message, details=details)
    return JSONResponse(status_code=status_code, content=envelope.model_dump(), headers=headers)


def validation_details(errors: list[Any]) -> dict[str, list[str]]:
    """Map FastAPI validation errors to `{field: [messages in Spanish]}`."""
    details: dict[str, list[str]] = {}
    for error in errors:
        location = [str(part) for part in error["loc"]]
        if location and location[0] in REQUEST_PARTS:
            location = location[1:]
        field = ".".join(location) or BODY_FIELD
        message = FIELD_ERROR_MESSAGES.get(error["type"], DEFAULT_FIELD_ERROR_MESSAGE)
        details.setdefault(field, []).append(message)
    return details


async def _handle_invalid_credentials(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(
        status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS, INVALID_CREDENTIALS_MESSAGE
    )


def session_expired_response() -> JSONResponse:
    return error_response(
        status.HTTP_401_UNAUTHORIZED,
        SESSION_EXPIRED,
        SESSION_EXPIRED_MESSAGE,
        headers=WWW_AUTHENTICATE_BEARER,
    )


def hotel_unavailable_response() -> JSONResponse:
    return error_response(status.HTTP_403_FORBIDDEN, HOTEL_UNAVAILABLE, HOTEL_UNAVAILABLE_MESSAGE)


async def _handle_invalid_session(_request: Request, _error: Exception) -> JSONResponse:
    return session_expired_response()


async def _handle_hotel_unavailable(_request: Request, _error: Exception) -> JSONResponse:
    return hotel_unavailable_response()


def _minutes_text(minutes: int) -> str:
    return "1 minuto" if minutes == 1 else f"{minutes} minutos"


async def _handle_too_many_attempts(
    _request: Request, error: TooManyLoginAttemptsError
) -> JSONResponse:
    seconds = int(error.retry_after.total_seconds())
    minutes = seconds // 60
    return error_response(
        status.HTTP_429_TOO_MANY_REQUESTS,
        TOO_MANY_ATTEMPTS,
        f"Demasiados intentos. Intenta de nuevo en {_minutes_text(minutes)}.",
        {"retry_after_seconds": seconds},
        headers={"Retry-After": str(seconds)},
    )


async def _handle_access_denied(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(status.HTTP_403_FORBIDDEN, FORBIDDEN, ACCESS_DENIED_MESSAGE)


async def _handle_not_found(_request: Request, error: ResourceNotFoundError) -> JSONResponse:
    return error_response(
        status.HTTP_404_NOT_FOUND, NOT_FOUND, NOT_FOUND_MESSAGE, {"resource": error.resource}
    )


async def _handle_hotel_not_found(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(status.HTTP_404_NOT_FOUND, NOT_FOUND, NOT_FOUND_MESSAGE)


async def _handle_email_taken(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(status.HTTP_409_CONFLICT, CONFLICT, EMAIL_TAKEN_MESSAGE)


async def _handle_email_unavailable(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(
        status.HTTP_409_CONFLICT,
        EMAIL_UNAVAILABLE,
        EMAIL_UNAVAILABLE_MESSAGE,
        {"email": [EMAIL_UNAVAILABLE_MESSAGE]},
    )


async def _handle_user_already_active(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(
        status.HTTP_409_CONFLICT, USER_ALREADY_ACTIVE, USER_ALREADY_ACTIVE_MESSAGE
    )


async def _handle_cannot_change_own_role(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        CANNOT_CHANGE_OWN_ROLE,
        CANNOT_CHANGE_OWN_ROLE_MESSAGE,
        {"role": [CANNOT_CHANGE_OWN_ROLE_MESSAGE]},
    )


async def _handle_cannot_deactivate_self(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        CANNOT_DEACTIVATE_SELF,
        CANNOT_DEACTIVATE_SELF_MESSAGE,
    )


async def _handle_conflict(_request: Request, error: ConflictError) -> JSONResponse:
    return error_response(status.HTTP_409_CONFLICT, error.code, error.message, error.details)


async def _handle_cash_shift_already_open(
    _request: Request, error: CashShiftAlreadyOpenError
) -> JSONResponse:
    shift = CashShiftResponse.from_shift(error.shift).model_dump(mode="json")
    return error_response(status.HTTP_409_CONFLICT, error.code, error.message, {"shift": shift})


async def _handle_field_validation(_request: Request, error: FieldValidationError) -> JSONResponse:
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        VALIDATION_ERROR,
        VALIDATION_MESSAGE,
        {error.field: [error.message]},
    )


async def _handle_total_below_paid(_request: Request, error: TotalBelowPaidError) -> JSONResponse:
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        TotalBelowPaidError.CODE,
        error.message,
        {"new_total": str(error.new_total), "paid_total": str(error.paid_total)},
    )


async def _handle_outside_validity(_request: Request, error: OutsideValidityError) -> JSONResponse:
    window = error.window
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        OutsideValidityError.CODE,
        error.message,
        {
            "deadline": window.deadline.isoformat(),
            "earliest_check_in": window.earliest_check_in.isoformat(),
            "latest_check_out": window.latest_check_out.isoformat(),
        },
    )


async def _handle_invalid_auth_token(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(status.HTTP_404_NOT_FOUND, TOKEN_INVALID, TOKEN_INVALID_MESSAGE)


async def _handle_expired_auth_token(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(status.HTTP_410_GONE, TOKEN_EXPIRED, TOKEN_EXPIRED_MESSAGE)


async def _handle_slug_taken(_request: Request, _error: Exception) -> JSONResponse:
    return error_response(status.HTTP_409_CONFLICT, CONFLICT, SLUG_TAKEN_MESSAGE)


async def _handle_invalid_reference(
    _request: Request, error: InvalidReferenceError
) -> JSONResponse:
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        VALIDATION_ERROR,
        VALIDATION_MESSAGE,
        {error.field: [INVALID_REFERENCE_MESSAGE]},
    )


async def _handle_request_validation(
    _request: Request, error: RequestValidationError
) -> JSONResponse:
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        VALIDATION_ERROR,
        VALIDATION_MESSAGE,
        validation_details(list(error.errors())),
    )


async def _handle_http_exception(_request: Request, error: StarletteHTTPException) -> JSONResponse:
    code, message = {
        status.HTTP_401_UNAUTHORIZED: (SESSION_EXPIRED, SESSION_EXPIRED_MESSAGE),
        status.HTTP_403_FORBIDDEN: (FORBIDDEN, ACCESS_DENIED_MESSAGE),
        status.HTTP_404_NOT_FOUND: (NOT_FOUND, NOT_FOUND_MESSAGE),
        status.HTTP_405_METHOD_NOT_ALLOWED: (METHOD_NOT_ALLOWED, METHOD_NOT_ALLOWED_MESSAGE),
    }.get(error.status_code, (HTTP_ERROR, GENERIC_HTTP_ERROR_MESSAGE))
    headers = dict(error.headers) if error.headers else None
    return error_response(error.status_code, code, message, headers=headers)


async def _handle_unexpected_error(_request: Request, error: Exception) -> JSONResponse:
    # The details only go to the log: the client never receives a stack trace.
    logger.error("Unhandled error", exc_info=error)
    return error_response(HTTPStatus.INTERNAL_SERVER_ERROR, INTERNAL_ERROR, INTERNAL_ERROR_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    handlers: dict[type[Exception], ExceptionHandler] = {
        InvalidCredentialsError: _handle_invalid_credentials,
        InvalidSessionError: _handle_invalid_session,
        HotelUnavailableError: _handle_hotel_unavailable,
        TooManyLoginAttemptsError: _handle_too_many_attempts,
        ModuleAccessDeniedError: _handle_access_denied,
        ResourceNotFoundError: _handle_not_found,
        HotelNotFoundError: _handle_hotel_not_found,
        EmailAlreadyRegisteredError: _handle_email_taken,
        EmailUnavailableError: _handle_email_unavailable,
        UserAlreadyActiveError: _handle_user_already_active,
        InvalidAuthTokenError: _handle_invalid_auth_token,
        ExpiredAuthTokenError: _handle_expired_auth_token,
        CannotChangeOwnRoleError: _handle_cannot_change_own_role,
        CannotDeactivateSelfError: _handle_cannot_deactivate_self,
        ConflictError: _handle_conflict,
        CashShiftAlreadyOpenError: _handle_cash_shift_already_open,
        FieldValidationError: _handle_field_validation,
        TotalBelowPaidError: _handle_total_below_paid,
        OutsideValidityError: _handle_outside_validity,
        HotelSlugAlreadyExistsError: _handle_slug_taken,
        InvalidReferenceError: _handle_invalid_reference,
        RequestValidationError: _handle_request_validation,
        StarletteHTTPException: _handle_http_exception,
        Exception: _handle_unexpected_error,
    }
    for exception_class, handler in handlers.items():
        app.add_exception_handler(exception_class, handler)

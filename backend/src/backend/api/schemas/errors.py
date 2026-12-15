from typing import Any

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Envelope of every error response of the API."""

    code: str
    message: str
    details: dict[str, Any] | None = None

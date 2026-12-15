from pydantic import BaseModel, Field

from backend.application.passwords import AuthTokenSummary
from backend.domain.enums import AuthTokenPurpose


class ForgotPasswordRequest(BaseModel):
    email: str = Field(max_length=320)


class ForgotPasswordResponse(BaseModel):
    """Always the same body, so the answer never says whether the account exists."""

    message: str = (
        "Si el correo está registrado, te enviamos un enlace para restablecer tu contraseña."
    )


class ResetPasswordRequest(BaseModel):
    token: str = Field(max_length=512)
    # The minimum length is a business rule checked by the use case (422 with its own message).
    password: str = Field(max_length=1024)


class ChangePasswordRequest(BaseModel):
    # Length rules are business rules checked by the use case (422 with their own messages).
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class AuthTokenSummaryResponse(BaseModel):
    purpose: AuthTokenPurpose
    hotel_name: str
    user_full_name: str
    email: str

    @classmethod
    def from_summary(cls, summary: AuthTokenSummary) -> AuthTokenSummaryResponse:
        return cls(
            purpose=summary.purpose,
            hotel_name=summary.hotel_name,
            user_full_name=summary.user_full_name,
            email=summary.email,
        )

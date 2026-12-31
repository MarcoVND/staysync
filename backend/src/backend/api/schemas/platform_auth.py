from typing import Annotated, Literal

from pydantic import BaseModel, Field

from backend.application.platform_auth import (
    MfaCodeRequired,
    MfaSetupRequired,
    PlatformSessionResult,
)
from backend.application.platform_mfa import MfaSetup
from backend.application.platform_passwords import PlatformAuthTokenSummary
from backend.domain.access import PLATFORM_ROLE_ACCESS, PlatformModule
from backend.domain.enums import AuthTokenPurpose, PlatformRole
from backend.domain.platform_users import PlatformUser

MAX_CODE_LENGTH = 16  # the use case decides whether it is right; this only bounds the input


class PlatformUserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    role: PlatformRole
    mfa_enabled: bool
    modules: list[PlatformModule]

    @classmethod
    def from_user(cls, user: PlatformUser) -> PlatformUserResponse:
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            mfa_enabled=user.mfa_enabled,
            modules=list(PLATFORM_ROLE_ACCESS[user.role].modules),
        )


class PlatformSessionResponse(BaseModel):
    """The refresh token is NOT here: it travels in an httpOnly cookie."""

    status: Literal["authenticated"] = "authenticated"
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    # Seconds without requests after which the session closes (the panel warns a minute before).
    idle_timeout: int
    user: PlatformUserResponse

    @classmethod
    def from_result(cls, result: PlatformSessionResult) -> PlatformSessionResponse:
        return cls(
            access_token=result.tokens.access_token,
            expires_in=result.tokens.access_expires_in_seconds,
            idle_timeout=int(result.idle_timeout.total_seconds()),
            user=PlatformUserResponse.from_user(result.user),
        )


class MfaCodeRequiredResponse(BaseModel):
    status: Literal["mfa_required"] = "mfa_required"
    mfa_token: str
    expires_in: int


class MfaSetupRequiredResponse(BaseModel):
    status: Literal["mfa_setup_required"] = "mfa_setup_required"
    setup_token: str
    expires_in: int


PlatformLoginResponse = Annotated[
    PlatformSessionResponse | MfaCodeRequiredResponse | MfaSetupRequiredResponse,
    Field(discriminator="status"),
]


def pending_login_response(
    result: MfaCodeRequired | MfaSetupRequired,
) -> MfaCodeRequiredResponse | MfaSetupRequiredResponse:
    """What the login still needs before it opens a session."""
    if isinstance(result, MfaCodeRequired):
        return MfaCodeRequiredResponse(mfa_token=result.token, expires_in=result.expires_in_seconds)
    return MfaSetupRequiredResponse(setup_token=result.token, expires_in=result.expires_in_seconds)


class VerifyLoginCodeRequest(BaseModel):
    mfa_token: str = Field(max_length=2048)
    code: str = Field(max_length=MAX_CODE_LENGTH)


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str

    @classmethod
    def from_setup(cls, setup: MfaSetup) -> MfaSetupResponse:
        return cls(secret=setup.secret, otpauth_uri=setup.otpauth_uri)


class ActivateMfaRequest(BaseModel):
    code: str = Field(max_length=MAX_CODE_LENGTH)


class ActivateMfaResponse(BaseModel):
    """`session` only during the login; a member who was already signed in keeps their session."""

    session: PlatformSessionResponse | None


class DisableMfaRequest(BaseModel):
    password: str = Field(max_length=1024)
    code: str = Field(max_length=MAX_CODE_LENGTH)


class PlatformAuthTokenSummaryResponse(BaseModel):
    purpose: AuthTokenPurpose
    user_full_name: str
    email: str

    @classmethod
    def from_summary(cls, summary: PlatformAuthTokenSummary) -> PlatformAuthTokenSummaryResponse:
        return cls(
            purpose=summary.token.purpose,
            user_full_name=summary.user.full_name,
            email=summary.user.email,
        )

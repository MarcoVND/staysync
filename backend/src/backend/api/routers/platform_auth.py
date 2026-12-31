from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from backend.api.cookies import PLATFORM_REFRESH_COOKIE_NAME, RefreshCookie
from backend.api.dependencies import get_clock
from backend.api.error_handlers import session_expired_response
from backend.api.platform_dependencies import (
    CurrentPlatformSession,
    get_login_platform_user,
    get_logout_platform_user,
    get_platform_auth_token_resolver,
    get_platform_refresh_cookie,
    get_refresh_platform_session,
    get_request_origin,
    get_set_platform_password,
    get_verify_login_code,
    require_platform_member,
)
from backend.api.schemas.auth import LoginRequest
from backend.api.schemas.passwords import ResetPasswordRequest
from backend.api.schemas.platform_auth import (
    MfaCodeRequiredResponse,
    MfaSetupRequiredResponse,
    PlatformAuthTokenSummaryResponse,
    PlatformLoginResponse,
    PlatformSessionResponse,
    PlatformUserResponse,
    VerifyLoginCodeRequest,
    pending_login_response,
)
from backend.application.auth import LogoutUser
from backend.application.platform_auth import (
    LoginPlatformUser,
    PlatformLoginCommand,
    PlatformSessionResult,
    RefreshPlatformSession,
    RequestOrigin,
    VerifyLoginCode,
)
from backend.application.platform_passwords import PlatformAuthTokenResolver, SetPlatformPassword
from backend.domain.errors import InvalidSessionError
from backend.domain.ports import Clock

router = APIRouter(prefix="/auth", tags=["plataforma"])

Cookies = Annotated[RefreshCookie, Depends(get_platform_refresh_cookie)]
CurrentClock = Annotated[Clock, Depends(get_clock)]
Origin = Annotated[RequestOrigin, Depends(get_request_origin)]


def platform_session_response(
    result: PlatformSessionResult, response: Response, cookie: RefreshCookie, clock: Clock
) -> PlatformSessionResponse:
    """Body with the access token; the refresh token goes out only as the httpOnly cookie."""
    cookie.set(response, result.tokens.refresh_token, result.tokens.refresh_expires_at, clock)
    response.headers["Cache-Control"] = "no-store"
    return PlatformSessionResponse.from_result(result)


@router.post("/login", response_model=PlatformLoginResponse)
async def login(
    body: LoginRequest,
    response: Response,
    login_user: Annotated[LoginPlatformUser, Depends(get_login_platform_user)],
    cookie: Cookies,
    clock: CurrentClock,
    origin: Origin,
) -> PlatformSessionResponse | MfaCodeRequiredResponse | MfaSetupRequiredResponse:
    result = await login_user.execute(PlatformLoginCommand(body.email, body.password, origin))
    if isinstance(result, PlatformSessionResult):
        return platform_session_response(result, response, cookie, clock)
    response.headers["Cache-Control"] = "no-store"
    return pending_login_response(result)


@router.post("/mfa", response_model=PlatformSessionResponse)
async def verify_login_code(
    body: VerifyLoginCodeRequest,
    response: Response,
    verify_code: Annotated[VerifyLoginCode, Depends(get_verify_login_code)],
    cookie: Cookies,
    clock: CurrentClock,
    origin: Origin,
) -> PlatformSessionResponse:
    result = await verify_code.execute(body.mfa_token, body.code, origin)
    return platform_session_response(result, response, cookie, clock)


@router.post("/refresh", response_model=PlatformSessionResponse)
async def refresh(
    response: Response,
    refresh_session: Annotated[RefreshPlatformSession, Depends(get_refresh_platform_session)],
    cookie: Cookies,
    clock: CurrentClock,
    refresh_token: Annotated[str | None, Cookie(alias=PLATFORM_REFRESH_COOKIE_NAME)] = None,
) -> PlatformSessionResponse | Response:
    """Rotate the refresh token (cookie only). Failures are returned, not raised.

    Raising rolls the transaction back, and the revocation of a session whose refresh token was
    reused must be committed.
    """
    try:
        if refresh_token is None:
            raise InvalidSessionError
        result = await refresh_session.execute(refresh_token)
    except InvalidSessionError:
        failure = session_expired_response()
        cookie.clear(failure)
        return failure
    return platform_session_response(result, response, cookie, clock)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_platform_member())],
)
async def logout(
    authenticated: CurrentPlatformSession,
    logout_user: Annotated[LogoutUser, Depends(get_logout_platform_user)],
    cookie: Cookies,
) -> Response:
    await logout_user.execute(authenticated.session)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie.clear(response)
    return response


@router.get(
    "/me", response_model=PlatformUserResponse, dependencies=[Depends(require_platform_member())]
)
async def read_current_member(authenticated: CurrentPlatformSession) -> PlatformUserResponse:
    return PlatformUserResponse.from_user(authenticated.user)


# --- Links of the team: public, the person has no session yet ---


@router.get("/password/token/{token}", response_model=PlatformAuthTokenSummaryResponse)
async def read_token(
    token: str,
    response: Response,
    resolver: Annotated[PlatformAuthTokenResolver, Depends(get_platform_auth_token_resolver)],
) -> PlatformAuthTokenSummaryResponse:
    response.headers["Cache-Control"] = "no-store"
    return PlatformAuthTokenSummaryResponse.from_summary(await resolver.resolve(token))


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def set_password(
    body: ResetPasswordRequest,
    set_platform_password: Annotated[SetPlatformPassword, Depends(get_set_platform_password)],
    origin: Origin,
) -> Response:
    await set_platform_password.execute(body.token, body.password, origin.ip_address)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status

from backend.api.access_control import require_authenticated_role
from backend.api.cookies import HOTEL_REFRESH_COOKIE_NAME, RefreshCookie
from backend.api.dependencies import (
    get_authenticated_session,
    get_client_ip,
    get_clock,
    get_current_user_reader,
    get_login_user,
    get_logout_user,
    get_refresh_cookie,
    get_refresh_session,
    get_user_agent,
)
from backend.api.error_handlers import hotel_unavailable_response, session_expired_response
from backend.api.schemas import CurrentUserResponse, LoginRequest, SessionResponse
from backend.application.auth import (
    AuthenticatedSession,
    GetCurrentUser,
    LoginCommand,
    LoginUser,
    LogoutUser,
    RefreshSession,
    SessionResult,
)
from backend.domain.errors import HotelUnavailableError, InvalidSessionError
from backend.domain.ports import Clock

router = APIRouter(prefix="/auth", tags=["auth"])


def _session_response(
    result: SessionResult, response: Response, cookie: RefreshCookie, clock: Clock
) -> SessionResponse:
    """Body with the access token; the refresh token goes out only as the httpOnly cookie."""
    cookie.set(response, result.tokens.refresh_token, result.tokens.refresh_expires_at, clock)
    # Tokens must never be cached by the browser or a proxy.
    response.headers["Cache-Control"] = "no-store"
    return SessionResponse.from_result(result)


@router.post("/login", response_model=SessionResponse)
async def login(
    body: LoginRequest,
    response: Response,
    login_user: Annotated[LoginUser, Depends(get_login_user)],
    cookie: Annotated[RefreshCookie, Depends(get_refresh_cookie)],
    clock: Annotated[Clock, Depends(get_clock)],
    user_agent: Annotated[str | None, Depends(get_user_agent)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
) -> SessionResponse:
    result = await login_user.execute(
        LoginCommand(
            email=body.email,
            password=body.password,
            user_agent=user_agent,
            ip_address=ip_address,
        )
    )
    return _session_response(result, response, cookie, clock)


@router.post("/refresh", response_model=SessionResponse)
async def refresh(
    request: Request,
    response: Response,
    refresh_session: Annotated[RefreshSession, Depends(get_refresh_session)],
    cookie: Annotated[RefreshCookie, Depends(get_refresh_cookie)],
    clock: Annotated[Clock, Depends(get_clock)],
    refresh_token: Annotated[str | None, Cookie(alias=HOTEL_REFRESH_COOKIE_NAME)] = None,
) -> SessionResponse | Response:
    """Rotate the refresh token (cookie only). Every failure also clears the cookie.

    The failures are returned, not raised: raising rolls the request's transaction back, and the
    revocation of a session whose refresh token was reused must be committed.
    """
    try:
        if refresh_token is None:
            raise InvalidSessionError
        result = await refresh_session.execute(refresh_token)
    except InvalidSessionError:
        failure = session_expired_response()
    except HotelUnavailableError:
        failure = hotel_unavailable_response()
    else:
        return _session_response(result, response, cookie, clock)
    cookie.clear(failure)
    return failure


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_authenticated_role())],
)
async def logout(
    authenticated: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
    logout_user: Annotated[LogoutUser, Depends(get_logout_user)],
    cookie: Annotated[RefreshCookie, Depends(get_refresh_cookie)],
) -> Response:
    await logout_user.execute(authenticated.session)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie.clear(response)
    return response


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    dependencies=[Depends(require_authenticated_role())],
)
async def read_current_user(
    authenticated: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
    current_user_reader: Annotated[GetCurrentUser, Depends(get_current_user_reader)],
) -> CurrentUserResponse:
    return CurrentUserResponse.from_current_user(
        current_user_reader.execute(authenticated.user, authenticated.hotel)
    )

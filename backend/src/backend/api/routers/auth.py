from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.api.dependencies import (
    get_authenticated_session,
    get_client_ip,
    get_current_user,
    get_current_user_reader,
    get_login_user,
    get_logout_user,
    get_user_agent,
)
from backend.api.schemas import CurrentUserResponse, LoginRequest, LoginResponse
from backend.application.auth import (
    AuthenticatedSession,
    GetCurrentUser,
    LoginCommand,
    LoginUser,
    LogoutUser,
)
from backend.domain.users import User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    login_user: Annotated[LoginUser, Depends(get_login_user)],
    user_agent: Annotated[str | None, Depends(get_user_agent)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
) -> LoginResponse:
    result = await login_user.execute(
        LoginCommand(
            email=body.email,
            password=body.password,
            user_agent=user_agent,
            ip_address=ip_address,
        )
    )
    return LoginResponse(
        access_token=result.token,
        user=CurrentUserResponse.from_current_user(result.current_user),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    authenticated: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
    logout_user: Annotated[LogoutUser, Depends(get_logout_user)],
) -> Response:
    await logout_user.execute(authenticated.session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=CurrentUserResponse)
async def read_current_user(
    user: Annotated[User, Depends(get_current_user)],
    current_user_reader: Annotated[GetCurrentUser, Depends(get_current_user_reader)],
) -> CurrentUserResponse:
    return CurrentUserResponse.from_current_user(current_user_reader.execute(user))

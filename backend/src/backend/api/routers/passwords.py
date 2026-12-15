from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.api.access_control import require_authenticated_role
from backend.api.dependencies import (
    get_authenticated_session,
    get_change_password,
    get_client_ip,
    get_describe_auth_token,
    get_request_password_reset,
    get_reset_password,
)
from backend.api.schemas import (
    AuthTokenSummaryResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
)
from backend.application.auth import AuthenticatedSession
from backend.application.passwords import (
    ChangePassword,
    ChangePasswordCommand,
    DescribeAuthToken,
    RequestPasswordReset,
    ResetPassword,
    ResetPasswordCommand,
)

# `forgot`, `token` and `reset` are public: the person has no session, the hotel is found from the
# email or the link. `change` needs a session of any hotel role (HU-44).
router = APIRouter(prefix="/auth/password", tags=["auth"])


@router.post("/forgot", response_model=ForgotPasswordResponse, status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    body: ForgotPasswordRequest,
    request_password_reset: Annotated[RequestPasswordReset, Depends(get_request_password_reset)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
) -> ForgotPasswordResponse:
    await request_password_reset.execute(body.email, ip_address)
    return ForgotPasswordResponse()


@router.get("/token/{token}", response_model=AuthTokenSummaryResponse)
async def read_token(
    token: str,
    response: Response,
    describe_auth_token: Annotated[DescribeAuthToken, Depends(get_describe_auth_token)],
) -> AuthTokenSummaryResponse:
    response.headers["Cache-Control"] = "no-store"
    return AuthTokenSummaryResponse.from_summary(await describe_auth_token.execute(token))


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    body: ResetPasswordRequest,
    reset_password_use_case: Annotated[ResetPassword, Depends(get_reset_password)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
) -> Response:
    await reset_password_use_case.execute(
        ResetPasswordCommand(token=body.token, password=body.password, ip_address=ip_address)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/change",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_authenticated_role())],
)
async def change_password(
    body: ChangePasswordRequest,
    authenticated: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
    change_password_use_case: Annotated[ChangePassword, Depends(get_change_password)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
) -> Response:
    await change_password_use_case.execute(
        ChangePasswordCommand(
            authenticated=authenticated,
            current_password=body.current_password,
            new_password=body.new_password,
            ip_address=ip_address,
        )
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.api.dependencies import (
    get_client_ip,
    get_describe_auth_token,
    get_request_password_reset,
    get_reset_password,
)
from backend.api.schemas import (
    AuthTokenSummaryResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
)
from backend.application.passwords import (
    DescribeAuthToken,
    RequestPasswordReset,
    ResetPassword,
    ResetPasswordCommand,
)

# Public routes: the person has no session, the hotel is found from the email or the link.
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

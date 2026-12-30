from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.api.cookies import RefreshCookie
from backend.api.dependencies import get_clock
from backend.api.platform_dependencies import (
    CurrentPlatformSession,
    get_activate_mfa,
    get_disable_mfa,
    get_mfa_setup_subject,
    get_platform_refresh_cookie,
    get_request_origin,
    get_reset_member_mfa,
    get_start_mfa_setup,
    require_platform_member,
    require_platform_module,
)
from backend.api.routers.platform_auth import platform_session_response
from backend.api.schemas.platform_auth import (
    ActivateMfaRequest,
    ActivateMfaResponse,
    DisableMfaRequest,
    MfaSetupResponse,
)
from backend.application.platform_auth import RequestOrigin
from backend.application.platform_mfa import (
    ActivateMfa,
    DisableMfa,
    MfaSetupSubject,
    ResetMemberMfa,
    StartMfaSetup,
)
from backend.domain.access import PlatformModule
from backend.domain.ports import Clock

router = APIRouter(tags=["plataforma"])

Origin = Annotated[RequestOrigin, Depends(get_request_origin)]
# The two setup routes also accept the setup token of the login: a super admin has no session yet.
SetupSubject = Annotated[MfaSetupSubject, Depends(get_mfa_setup_subject)]


@router.post("/mfa/configurar", response_model=MfaSetupResponse)
async def start_mfa_setup(
    subject: SetupSubject,
    response: Response,
    start_setup: Annotated[StartMfaSetup, Depends(get_start_mfa_setup)],
) -> MfaSetupResponse:
    response.headers["Cache-Control"] = "no-store"
    return MfaSetupResponse.from_setup(await start_setup.execute(subject.user))


@router.post("/mfa/activar", response_model=ActivateMfaResponse)
async def activate_mfa(
    body: ActivateMfaRequest,
    subject: SetupSubject,
    response: Response,
    activate: Annotated[ActivateMfa, Depends(get_activate_mfa)],
    cookie: Annotated[RefreshCookie, Depends(get_platform_refresh_cookie)],
    clock: Annotated[Clock, Depends(get_clock)],
    origin: Origin,
) -> ActivateMfaResponse:
    result = await activate.execute(subject, body.code, origin)
    if result is None:
        return ActivateMfaResponse(session=None)
    return ActivateMfaResponse(session=platform_session_response(result, response, cookie, clock))


@router.post(
    "/mfa/desactivar",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_platform_member())],
)
async def disable_mfa(
    body: DisableMfaRequest,
    authenticated: CurrentPlatformSession,
    disable: Annotated[DisableMfa, Depends(get_disable_mfa)],
    origin: Origin,
) -> Response:
    await disable.execute(authenticated.user, body.password, body.code, origin.ip_address)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/equipo/{member_id}/restablecer-mfa",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_platform_module(PlatformModule.PLATFORM_TEAM))],
)
async def reset_member_mfa(
    member_id: int,
    authenticated: CurrentPlatformSession,
    reset_mfa: Annotated[ResetMemberMfa, Depends(get_reset_member_mfa)],
    origin: Origin,
) -> Response:
    await reset_mfa.execute(authenticated.user, member_id, origin.ip_address)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

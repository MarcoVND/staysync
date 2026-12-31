from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.api.platform_dependencies import (
    CurrentPlatformSession,
    get_change_hotel_status,
    get_create_hotel_with_manager,
    get_get_hotel_detail,
    get_invite_manager,
    get_list_hotels,
    get_request_origin,
    get_resend_manager_invitation,
    get_update_hotel,
    require_platform_module,
)
from backend.api.schemas.platform_hotels import (
    CancelHotelRequest,
    CreatePlatformHotelRequest,
    HotelStatusChangeRequest,
    InviteManagerRequest,
    PlatformHotelDetailResponse,
    PlatformHotelPageResponse,
    UpdatePlatformHotelRequest,
)
from backend.application.platform_auth import RequestOrigin
from backend.application.platform_hotels import (
    ChangeHotelStatus,
    ChangeHotelStatusCommand,
    CreateHotelCommand,
    CreateHotelWithManager,
    GetHotelDetail,
    InviteManager,
    InviteManagerCommand,
    ListHotels,
    ResendManagerInvitation,
    ResendManagerInvitationCommand,
    UpdateHotel,
    UpdateHotelCommand,
)
from backend.domain.access import PlatformModule
from backend.domain.enums import HotelStatus
from backend.domain.hotels import MAX_HOTEL_SEARCH_LENGTH, HotelFilters
from backend.domain.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest

# No route of this router returns reservations, guests or payments: only the support mode (HU-42).
router = APIRouter(
    prefix="/hoteles",
    tags=["plataforma"],
    dependencies=[Depends(require_platform_module(PlatformModule.HOTEL_LIST))],
)


@router.get("", response_model=PlatformHotelPageResponse)
async def list_hotels(
    list_hotels_use_case: Annotated[ListHotels, Depends(get_list_hotels)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    search: Annotated[str | None, Query(max_length=MAX_HOTEL_SEARCH_LENGTH)] = None,
    status_filter: Annotated[HotelStatus | None, Query(alias="status")] = None,
) -> PlatformHotelPageResponse:
    result = await list_hotels_use_case.execute(
        HotelFilters(search=search, status=status_filter), PageRequest(page, page_size)
    )
    return PlatformHotelPageResponse.from_page(result)


@router.post(
    "",
    response_model=PlatformHotelDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_platform_module(PlatformModule.HOTEL_LIFECYCLE))],
)
async def create_hotel(
    body: CreatePlatformHotelRequest,
    authenticated: CurrentPlatformSession,
    create: Annotated[CreateHotelWithManager, Depends(get_create_hotel_with_manager)],
    origin: Annotated[RequestOrigin, Depends(get_request_origin)],
) -> PlatformHotelDetailResponse:
    detail = await create.execute(
        CreateHotelCommand(
            name=body.name,
            slug=body.slug,
            timezone=body.timezone,
            status=body.status,
            contact_email=body.contact_email,
            contact_phone=body.contact_phone,
            manager_full_name=body.manager_full_name,
            manager_email=body.manager_email,
            platform_user_id=authenticated.user.id,
            ip_address=origin.ip_address,
        )
    )
    return PlatformHotelDetailResponse.from_detail(detail)


@router.get("/{hotel_id}", response_model=PlatformHotelDetailResponse)
async def get_hotel(
    hotel_id: int,
    get_detail: Annotated[GetHotelDetail, Depends(get_get_hotel_detail)],
) -> PlatformHotelDetailResponse:
    return PlatformHotelDetailResponse.from_detail(await get_detail.execute(hotel_id))


@router.patch(
    "/{hotel_id}",
    response_model=PlatformHotelDetailResponse,
    dependencies=[Depends(require_platform_module(PlatformModule.HOTEL_LIFECYCLE))],
)
async def update_hotel(
    hotel_id: int,
    body: UpdatePlatformHotelRequest,
    authenticated: CurrentPlatformSession,
    update: Annotated[UpdateHotel, Depends(get_update_hotel)],
    origin: Annotated[RequestOrigin, Depends(get_request_origin)],
) -> PlatformHotelDetailResponse:
    detail = await update.execute(
        UpdateHotelCommand(
            hotel_id=hotel_id,
            platform_user_id=authenticated.user.id,
            name=body.sent_name(),
            contact_email=body.sent_contact("contact_email"),
            contact_phone=body.sent_contact("contact_phone"),
            ip_address=origin.ip_address,
        )
    )
    return PlatformHotelDetailResponse.from_detail(detail)


ChangeStatus = Annotated[ChangeHotelStatus, Depends(get_change_hotel_status)]
Origin = Annotated[RequestOrigin, Depends(get_request_origin)]
_LIFECYCLE = [Depends(require_platform_module(PlatformModule.HOTEL_LIFECYCLE))]


@router.post(
    "/{hotel_id}/suspender", response_model=PlatformHotelDetailResponse, dependencies=_LIFECYCLE
)
async def suspend_hotel(
    hotel_id: int,
    body: HotelStatusChangeRequest,
    authenticated: CurrentPlatformSession,
    change: ChangeStatus,
    origin: Origin,
) -> PlatformHotelDetailResponse:
    return await _change_status(
        change,
        ChangeHotelStatusCommand(
            hotel_id=hotel_id,
            target=HotelStatus.SUSPENDED,
            platform_user_id=authenticated.user.id,
            reason=body.reason,
            ip_address=origin.ip_address,
        ),
    )


@router.post(
    "/{hotel_id}/reactivar", response_model=PlatformHotelDetailResponse, dependencies=_LIFECYCLE
)
async def reactivate_hotel(
    hotel_id: int,
    body: HotelStatusChangeRequest,
    authenticated: CurrentPlatformSession,
    change: ChangeStatus,
    origin: Origin,
) -> PlatformHotelDetailResponse:
    return await _change_status(
        change,
        ChangeHotelStatusCommand(
            hotel_id=hotel_id,
            target=HotelStatus.ACTIVE,
            platform_user_id=authenticated.user.id,
            reason=body.reason,
            ip_address=origin.ip_address,
        ),
    )


@router.post(
    "/{hotel_id}/cancelar", response_model=PlatformHotelDetailResponse, dependencies=_LIFECYCLE
)
async def cancel_hotel(
    hotel_id: int,
    body: CancelHotelRequest,
    authenticated: CurrentPlatformSession,
    change: ChangeStatus,
    origin: Origin,
) -> PlatformHotelDetailResponse:
    return await _change_status(
        change,
        ChangeHotelStatusCommand(
            hotel_id=hotel_id,
            target=HotelStatus.CANCELLED,
            platform_user_id=authenticated.user.id,
            reason=body.reason,
            confirmation=body.confirmation,
            ip_address=origin.ip_address,
        ),
    )


async def _change_status(
    change: ChangeHotelStatus, command: ChangeHotelStatusCommand
) -> PlatformHotelDetailResponse:
    return PlatformHotelDetailResponse.from_detail(await change.execute(command))


@router.post(
    "/{hotel_id}/gerentes",
    response_model=PlatformHotelDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=_LIFECYCLE,
)
async def invite_manager(
    hotel_id: int,
    body: InviteManagerRequest,
    authenticated: CurrentPlatformSession,
    invite: Annotated[InviteManager, Depends(get_invite_manager)],
    origin: Origin,
) -> PlatformHotelDetailResponse:
    detail = await invite.execute(
        InviteManagerCommand(
            hotel_id=hotel_id,
            full_name=body.full_name,
            email=body.email,
            platform_user_id=authenticated.user.id,
            ip_address=origin.ip_address,
        )
    )
    return PlatformHotelDetailResponse.from_detail(detail)


@router.post(
    "/{hotel_id}/gerentes/{user_id}/reenviar-invitacion",
    response_model=PlatformHotelDetailResponse,
    dependencies=[Depends(require_platform_module(PlatformModule.MANAGER_INVITATIONS))],
)
async def resend_manager_invitation(
    hotel_id: int,
    user_id: int,
    authenticated: CurrentPlatformSession,
    resend: Annotated[ResendManagerInvitation, Depends(get_resend_manager_invitation)],
    origin: Origin,
) -> PlatformHotelDetailResponse:
    detail = await resend.execute(
        ResendManagerInvitationCommand(
            hotel_id=hotel_id,
            user_id=user_id,
            platform_user_id=authenticated.user.id,
            ip_address=origin.ip_address,
        )
    )
    return PlatformHotelDetailResponse.from_detail(detail)

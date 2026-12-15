from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_user,
    get_deactivate_user,
    get_list_users,
    get_reactivate_user,
    get_request_context,
    get_resend_invitation,
    get_update_user,
    get_user_detail,
)
from backend.api.schemas import (
    CreateUserRequest,
    UpdateUserRequest,
    UserDetailResponse,
    UserPageResponse,
    UserResponse,
)
from backend.application.users import (
    CreateUser,
    CreateUserCommand,
    DeactivateUser,
    GetUser,
    ListUsers,
    ReactivateUser,
    ResendInvitation,
    UpdateUser,
    UpdateUserCommand,
)
from backend.domain.access import Module
from backend.domain.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest
from backend.domain.users import UserFilters, UserRole, UserStatus

router = APIRouter(
    prefix="/usuarios", tags=["users"], dependencies=[Depends(require_module(Module.USERS))]
)


@router.get("", response_model=UserPageResponse)
async def list_users(
    list_users_use_case: Annotated[ListUsers, Depends(get_list_users)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    role: UserRole | None = None,
    status_filter: Annotated[UserStatus | None, Query(alias="status")] = None,
) -> UserPageResponse:
    result = await list_users_use_case.execute(
        UserFilters(role=role, status=status_filter), PageRequest(page, page_size)
    )
    return UserPageResponse.from_page(result)


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: CreateUserRequest,
    create_user_use_case: Annotated[CreateUser, Depends(get_create_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> UserResponse:
    user = await create_user_use_case.execute(
        CreateUserCommand(
            full_name=body.full_name,
            email=body.email,
            role=body.role,
            location_id=body.location_id,
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return UserResponse.from_user(user)


@router.post("/{user_id}/reenviar-invitacion", status_code=status.HTTP_202_ACCEPTED)
async def resend_invitation(
    user_id: int,
    resend_invitation_use_case: Annotated[ResendInvitation, Depends(get_resend_invitation)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> Response:
    await resend_invitation_use_case.execute(user_id, context.actor, context.ip_address)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get("/{user_id}", response_model=UserDetailResponse)
async def get_user(
    user_id: int, get_user_use_case: Annotated[GetUser, Depends(get_user_detail)]
) -> UserDetailResponse:
    return UserDetailResponse.from_detail(await get_user_use_case.execute(user_id))


@router.patch("/{user_id}", response_model=UserDetailResponse)
async def update_user(
    user_id: int,
    body: UpdateUserRequest,
    update_user_use_case: Annotated[UpdateUser, Depends(get_update_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> UserDetailResponse:
    command = UpdateUserCommand(
        user_id=user_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **body.sent_changes(),  # type: ignore[arg-type]
    )
    return UserDetailResponse.from_detail(await update_user_use_case.execute(command))


@router.post("/{user_id}/desactivar", response_model=UserDetailResponse)
async def deactivate_user(
    user_id: int,
    deactivate_user_use_case: Annotated[DeactivateUser, Depends(get_deactivate_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> UserDetailResponse:
    detail = await deactivate_user_use_case.execute(user_id, context.actor, context.ip_address)
    return UserDetailResponse.from_detail(detail)


@router.post("/{user_id}/reactivar", response_model=UserDetailResponse)
async def reactivate_user(
    user_id: int,
    reactivate_user_use_case: Annotated[ReactivateUser, Depends(get_reactivate_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> UserDetailResponse:
    detail = await reactivate_user_use_case.execute(user_id, context.actor, context.ip_address)
    return UserDetailResponse.from_detail(detail)

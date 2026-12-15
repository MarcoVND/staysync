from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_user,
    get_list_users,
    get_request_context,
    get_resend_invitation,
)
from backend.api.schemas import CreateUserRequest, UserPageResponse, UserResponse
from backend.application.users import CreateUser, CreateUserCommand, ListUsers, ResendInvitation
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

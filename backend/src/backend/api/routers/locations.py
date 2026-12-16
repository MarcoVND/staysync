from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_location,
    get_current_user,
    get_list_locations,
    get_request_context,
    get_update_location,
)
from backend.api.schemas import (
    CreateLocationRequest,
    LocationDetailResponse,
    UpdateLocationRequest,
)
from backend.application.locations import (
    CreateLocation,
    CreateLocationCommand,
    ListLocations,
    UpdateLocation,
    UpdateLocationCommand,
)
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.errors import ModuleAccessDeniedError
from backend.domain.users import User

# Reading is open to every role (`locations`); writing is the manager's (`configuration`).
router = APIRouter(prefix="/locaciones", tags=["locations"])


@router.get(
    "",
    response_model=list[LocationDetailResponse],
    dependencies=[Depends(require_module(Module.LOCATIONS))],
)
async def list_locations(
    list_locations_use_case: Annotated[ListLocations, Depends(get_list_locations)],
    user: Annotated[User, Depends(get_current_user)],
    include_inactive: bool = False,
) -> list[LocationDetailResponse]:
    """Active locations; `include_inactive` (manager only) adds the closed ones for the config screen."""
    if include_inactive and not ROLE_ACCESS[user.role].allows(Module.CONFIGURATION):
        raise ModuleAccessDeniedError
    locations = await list_locations_use_case.execute(include_inactive=include_inactive)
    return [LocationDetailResponse.from_location(location) for location in locations]


@router.post(
    "",
    response_model=LocationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def create_location(
    body: CreateLocationRequest,
    create_location_use_case: Annotated[CreateLocation, Depends(get_create_location)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> LocationDetailResponse:
    location = await create_location_use_case.execute(
        CreateLocationCommand(
            name=body.name,
            address=body.address,
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return LocationDetailResponse.from_location(location)


@router.patch(
    "/{location_id}",
    response_model=LocationDetailResponse,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def update_location(
    location_id: int,
    body: UpdateLocationRequest,
    update_location_use_case: Annotated[UpdateLocation, Depends(get_update_location)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> LocationDetailResponse:
    command = UpdateLocationCommand(
        location_id=location_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **body.sent_changes(),  # type: ignore[arg-type]
    )
    return LocationDetailResponse.from_location(await update_location_use_case.execute(command))

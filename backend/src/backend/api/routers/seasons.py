from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_season,
    get_current_user,
    get_list_seasons,
    get_request_context,
    get_update_season,
)
from backend.api.schemas import (
    CreateSeasonRequest,
    SeasonResponse,
    UpdateSeasonRequest,
)
from backend.application.seasons import (
    CreateSeason,
    CreateSeasonCommand,
    ListSeasons,
    UpdateSeason,
    UpdateSeasonCommand,
)
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.errors import ModuleAccessDeniedError
from backend.domain.users import User

# Reading is open to the roles that quote prices (`seasons`: the manager and the receptionist);
# writing is the manager's (`configuration`).
router = APIRouter(prefix="/temporadas", tags=["seasons"])


@router.get(
    "",
    response_model=list[SeasonResponse],
    dependencies=[Depends(require_module(Module.SEASONS))],
)
async def list_seasons(
    list_seasons_use_case: Annotated[ListSeasons, Depends(get_list_seasons)],
    user: Annotated[User, Depends(get_current_user)],
    include_inactive: bool = False,
) -> list[SeasonResponse]:
    """Active seasons; `include_inactive` (manager only) adds the closed ones for the config screen."""
    if include_inactive and not ROLE_ACCESS[user.role].allows(Module.CONFIGURATION):
        raise ModuleAccessDeniedError
    seasons = await list_seasons_use_case.execute(include_inactive=include_inactive)
    return [SeasonResponse.from_season(season) for season in seasons]


@router.post(
    "",
    response_model=SeasonResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def create_season(
    body: CreateSeasonRequest,
    create_season_use_case: Annotated[CreateSeason, Depends(get_create_season)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> SeasonResponse:
    """Saves the season even when it overlaps another: `overlapping_seasons` lists them."""
    created = await create_season_use_case.execute(
        CreateSeasonCommand(
            name=body.name,
            start_date=body.start_date,
            end_date=body.end_date,
            priority=body.priority,
            rates=tuple(rate.to_rate() for rate in body.rates),
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return SeasonResponse.from_season(created)


@router.patch(
    "/{season_id}",
    response_model=SeasonResponse,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def update_season(
    season_id: int,
    body: UpdateSeasonRequest,
    update_season_use_case: Annotated[UpdateSeason, Depends(get_update_season)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> SeasonResponse:
    command = UpdateSeasonCommand(
        season_id=season_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **body.sent_changes(),  # type: ignore[arg-type]
    )
    return SeasonResponse.from_season(await update_season_use_case.execute(command))

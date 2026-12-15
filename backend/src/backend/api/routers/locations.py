from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.access_control import require_module
from backend.api.dependencies import get_list_active_locations
from backend.api.schemas import LocationResponse
from backend.application.locations import ListActiveLocations
from backend.domain.access import Module

# HU-06 extends this router with the full CRUD of locations.
router = APIRouter(
    prefix="/locaciones",
    tags=["locations"],
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)


@router.get("", response_model=list[LocationResponse])
async def list_locations(
    list_active_locations: Annotated[ListActiveLocations, Depends(get_list_active_locations)],
) -> list[LocationResponse]:
    return [
        LocationResponse.from_location(location)
        for location in await list_active_locations.execute()
    ]

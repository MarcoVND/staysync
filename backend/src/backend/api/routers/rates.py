from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.access_control import require_module
from backend.api.dependencies import get_quote_stay
from backend.api.schemas import StayQuoteResponse
from backend.api.schemas.seasons import NightQuoteResponse
from backend.application.rates import QuoteStay
from backend.domain.access import Module

router = APIRouter(prefix="/tarifas", tags=["rates"])


@router.get(
    "/cotizacion",
    response_model=StayQuoteResponse,
    dependencies=[Depends(require_module(Module.SEASONS))],
)
async def quote_stay(
    quote_stay_use_case: Annotated[QuoteStay, Depends(get_quote_stay)],
    room_type_id: int,
    check_in: date,
    check_out: date,
    guests: int = 1,
) -> StayQuoteResponse:
    """The price of each night of the stay `[check_in, check_out)`, season by season. Saves nothing."""
    quote = await quote_stay_use_case.execute(
        room_type_id=room_type_id, check_in=check_in, check_out=check_out, guests=guests
    )
    return StayQuoteResponse(
        room_type_id=quote.room_type_id,
        check_in=quote.check_in,
        check_out=quote.check_out,
        guests=quote.guests,
        nights=[
            NightQuoteResponse(
                night=night.night,
                room_rate=night.room_rate,
                season_id=night.season_id,
                season_name=night.season_name,
                extra_persons=night.extra_persons,
                extra_person_rate=night.extra_person_rate,
                total=night.total,
            )
            for night in quote.nights
        ],
        total=quote.total,
    )

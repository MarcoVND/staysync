from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from backend.application.seasons import SeasonWithOverlaps
from backend.domain.seasons import Season, SeasonRate


class SeasonRateSchema(BaseModel):
    """The price per night of one room type in the season. A decimal string with two decimals («950.00»)."""

    room_type_id: int
    price_per_night: Decimal = Field(allow_inf_nan=False)

    def to_rate(self) -> SeasonRate:
        return SeasonRate(self.room_type_id, self.price_per_night)


class OverlappingSeasonResponse(BaseModel):
    id: int
    name: str
    start_date: date
    end_date: date
    priority: int

    @classmethod
    def from_season(cls, season: Season) -> OverlappingSeasonResponse:
        return cls(
            id=season.id,
            name=season.name,
            start_date=season.start_date,
            end_date=season.end_date,
            priority=season.priority,
        )


class SeasonResponse(BaseModel):
    """A season with its rates. Both dates are nights of the season; a type without a rate uses its base price.

    `overlapping_seasons` lists the other active seasons whose dates cross this one: a warning, the
    season is saved anyway.
    """

    id: int
    name: str
    start_date: date
    end_date: date
    priority: int
    is_active: bool
    rates: list[SeasonRateSchema]
    overlapping_seasons: list[OverlappingSeasonResponse]

    @classmethod
    def from_season(cls, found: SeasonWithOverlaps) -> SeasonResponse:
        season = found.season
        return cls(
            id=season.id,
            name=season.name,
            start_date=season.start_date,
            end_date=season.end_date,
            priority=season.priority,
            is_active=season.is_active,
            rates=[
                SeasonRateSchema(
                    room_type_id=rate.room_type_id, price_per_night=rate.price_per_night
                )
                for rate in season.rates
            ],
            overlapping_seasons=[
                OverlappingSeasonResponse.from_season(other) for other in found.overlapping
            ],
        )


class CreateSeasonRequest(BaseModel):
    """Shape only; the business rules (dates, priority, prices) live in `SeasonFieldRules`, so the messages are one."""

    name: str = Field(min_length=1)
    start_date: date
    end_date: date
    priority: int = 0
    rates: list[SeasonRateSchema] = Field(default_factory=list)


class UpdateSeasonRequest(BaseModel):
    """A partial update: only the fields sent change. `rates`, when sent, replaces every rate of the season."""

    name: str | None = Field(default=None, min_length=1)
    start_date: date | None = None
    end_date: date | None = None
    priority: int | None = None
    rates: list[SeasonRateSchema] | None = None
    is_active: bool | None = None

    def sent_changes(self) -> dict[str, object]:
        """The fields the client sent; a `null` counts as not sent."""
        changes: dict[str, object] = {
            field: getattr(self, field)
            for field in self.model_fields_set
            if field != "rates" and getattr(self, field) is not None
        }
        if self.rates is not None:
            changes["rates"] = tuple(rate.to_rate() for rate in self.rates)
        return changes


class NightQuoteResponse(BaseModel):
    night: date
    room_rate: Decimal
    season_id: int | None
    season_name: str | None
    extra_persons: int
    extra_person_rate: Decimal
    total: Decimal


class StayQuoteResponse(BaseModel):
    """The price of each night of a stay, with the season that priced it; amounts are decimal strings."""

    room_type_id: int
    check_in: date
    check_out: date
    guests: int
    nights: list[NightQuoteResponse]
    total: Decimal

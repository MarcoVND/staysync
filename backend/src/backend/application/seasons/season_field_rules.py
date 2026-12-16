from backend.application.shared.money_rules import validated_money
from backend.domain.errors import FieldValidationError
from backend.domain.ports import RoomTypeRepository
from backend.domain.seasons import (
    MAX_PRIORITY,
    MAX_SEASON_NAME_LENGTH,
    MIN_PRIORITY,
    SeasonRate,
    SeasonValues,
)

NAME_REQUIRED_MESSAGE = "Escribe el nombre de la temporada"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_SEASON_NAME_LENGTH} caracteres"
END_BEFORE_START_MESSAGE = "La fecha final no puede ser anterior a la inicial"
PRIORITY_RANGE_MESSAGE = f"La prioridad debe estar entre {MIN_PRIORITY} y {MAX_PRIORITY}"
RATE_NEGATIVE_MESSAGE = "El precio no puede ser negativo"
RATE_DUPLICATED_MESSAGE = "Cada tipo de habitación solo puede tener un precio por temporada"
RATE_ROOM_TYPE_UNAVAILABLE_MESSAGE = "Selecciona un tipo de habitación activo del hotel"


def rate_field(room_type_id: int) -> str:
    """Where the message about the price of one room type appears: `rates.<room_type_id>`."""
    return f"rates.{room_type_id}"


class SeasonFieldRules:
    """The rules of the fields of a season: the same when it is created and when it is edited (HU-10).

    `validated` normalizes the values (trimmed name, two decimal prices, rates ordered by type) and
    `ensure_rates_are_usable` checks the room types: they must belong to the hotel and be active,
    except those the season already prices (a type closed later keeps its old price).
    """

    def __init__(self, room_types: RoomTypeRepository) -> None:
        self._room_types = room_types

    @staticmethod
    def validated(values: SeasonValues) -> SeasonValues:
        name = values.name.strip()
        if not name:
            raise FieldValidationError("name", NAME_REQUIRED_MESSAGE)
        if len(name) > MAX_SEASON_NAME_LENGTH:
            raise FieldValidationError("name", NAME_TOO_LONG_MESSAGE)
        if values.end_date < values.start_date:
            raise FieldValidationError("end_date", END_BEFORE_START_MESSAGE)
        if not MIN_PRIORITY <= values.priority <= MAX_PRIORITY:
            raise FieldValidationError("priority", PRIORITY_RANGE_MESSAGE)
        return SeasonValues(
            name=name,
            start_date=values.start_date,
            end_date=values.end_date,
            priority=values.priority,
            rates=SeasonFieldRules._validated_rates(values.rates),
            is_active=values.is_active,
        )

    @staticmethod
    def _validated_rates(rates: tuple[SeasonRate, ...]) -> tuple[SeasonRate, ...]:
        seen: set[int] = set()
        validated: list[SeasonRate] = []
        for rate in rates:
            field = rate_field(rate.room_type_id)
            if rate.room_type_id in seen:
                raise FieldValidationError(field, RATE_DUPLICATED_MESSAGE)
            seen.add(rate.room_type_id)
            price = validated_money(field, rate.price_per_night, RATE_NEGATIVE_MESSAGE)
            validated.append(SeasonRate(rate.room_type_id, price))
        return tuple(sorted(validated, key=lambda rate: rate.room_type_id))

    async def ensure_rates_are_usable(
        self, values: SeasonValues, already_priced: frozenset[int] = frozenset()
    ) -> None:
        for rate in values.rates:
            if rate.room_type_id in already_priced:
                continue
            room_type = await self._room_types.get_by_id(rate.room_type_id)
            if room_type is None or not room_type.is_active:
                raise FieldValidationError(
                    rate_field(rate.room_type_id), RATE_ROOM_TYPE_UNAVAILABLE_MESSAGE
                )

from dataclasses import dataclass
from datetime import date

from backend.application.seasons.duplicate_season_name import season_name_taken
from backend.application.seasons.season_field_rules import SeasonFieldRules
from backend.application.seasons.season_with_overlaps import SeasonWithOverlaps
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import DuplicateNameError
from backend.domain.ports import AuditLog, SeasonRepository
from backend.domain.seasons import SeasonRate, SeasonValues, overlapping_seasons


@dataclass(frozen=True, slots=True)
class CreateSeasonCommand:
    name: str
    start_date: date
    end_date: date
    priority: int
    rates: tuple[SeasonRate, ...]
    actor: AuditActor
    ip_address: str | None = None


class CreateSeason:
    """Registers a season of the hotel (HU-10), active, in the transaction of the request.

    The name is unique within the hotel without regard to letter case: the unique index decides,
    so two simultaneous requests cannot both win. A season that overlaps another is saved anyway;
    the answer lists the overlapping seasons so the screen can warn. The audit entry
    `season_created` is saved with it.
    """

    def __init__(
        self, seasons: SeasonRepository, field_rules: SeasonFieldRules, audit_log: AuditLog
    ) -> None:
        self._seasons = seasons
        self._field_rules = field_rules
        self._audit_log = audit_log

    async def execute(self, command: CreateSeasonCommand) -> SeasonWithOverlaps:
        values = self._field_rules.validated(
            SeasonValues(
                name=command.name,
                start_date=command.start_date,
                end_date=command.end_date,
                priority=command.priority,
                rates=command.rates,
            )
        )
        await self._field_rules.ensure_rates_are_usable(values)
        try:
            season = await self._seasons.add(values)
        except DuplicateNameError:
            raise season_name_taken() from None
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="season_created",
                entity_type="season",
                entity_id=season.id,
                new_values=values.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        active = await self._seasons.list_all(include_inactive=False)
        return SeasonWithOverlaps(season, tuple(overlapping_seasons(season, active)))

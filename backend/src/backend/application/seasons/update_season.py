from dataclasses import dataclass, replace
from datetime import date

from backend.application.seasons.duplicate_season_name import season_name_taken
from backend.application.seasons.season_field_rules import SeasonFieldRules
from backend.application.seasons.season_with_overlaps import SeasonWithOverlaps
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import DuplicateNameError
from backend.domain.ports import AuditLog, SeasonRepository
from backend.domain.seasons import Season, SeasonRate, SeasonValues, overlapping_seasons
from backend.domain.unset import UNSET, Unset


@dataclass(frozen=True, slots=True)
class UpdateSeasonCommand:
    """A partial update: a field left as `UNSET` keeps its value. `rates`, when sent, replaces all of them."""

    season_id: int
    actor: AuditActor
    name: str | Unset = UNSET
    start_date: date | Unset = UNSET
    end_date: date | Unset = UNSET
    priority: int | Unset = UNSET
    rates: tuple[SeasonRate, ...] | Unset = UNSET
    is_active: bool | Unset = UNSET
    ip_address: str | None = None


class UpdateSeason:
    """Edits a season and closes or reopens it (HU-10).

    There is no delete: reservations remember the season that priced each night, so the way to
    retire one is `is_active = false`.

    - Nothing changes: no write, no audit entry.
    - Overlaps are saved anyway; the answer lists them.
    - One audit entry stores only the fields that changed: `season_deactivated` or
      `season_reactivated` if the status is the only change, `season_updated` otherwise.
    - Reservation nights keep the price they were sold at: this never touches them.
    """

    def __init__(
        self, seasons: SeasonRepository, field_rules: SeasonFieldRules, audit_log: AuditLog
    ) -> None:
        self._seasons = seasons
        self._field_rules = field_rules
        self._audit_log = audit_log

    async def execute(self, command: UpdateSeasonCommand) -> SeasonWithOverlaps:
        current = require_found("season", await self._seasons.get_by_id(command.season_id))
        before = current.values()
        target = self._field_rules.validated(self._requested_values(before, command))
        if target == before:
            return await self._with_overlaps(current)

        await self._field_rules.ensure_rates_are_usable(
            target, frozenset(rate.room_type_id for rate in before.rates)
        )
        try:
            updated = await self._seasons.update(current.id, target)
        except DuplicateNameError:
            raise season_name_taken() from None
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action=self._audit_action(before, target),
                entity_type="season",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return await self._with_overlaps(updated)

    async def _with_overlaps(self, season: Season) -> SeasonWithOverlaps:
        active = await self._seasons.list_all(include_inactive=False)
        return SeasonWithOverlaps(season, tuple(overlapping_seasons(season, active)))

    @staticmethod
    def _requested_values(before: SeasonValues, command: UpdateSeasonCommand) -> SeasonValues:
        sent = {
            field: getattr(command, field)
            for field in ("name", "start_date", "end_date", "priority", "rates", "is_active")
            if not isinstance(getattr(command, field), Unset)
        }
        return replace(before, **sent)

    @staticmethod
    def _audit_action(before: SeasonValues, target: SeasonValues) -> str:
        only_status_changed = replace(before, is_active=target.is_active) == target
        if only_status_changed:
            return "season_reactivated" if target.is_active else "season_deactivated"
        return "season_updated"

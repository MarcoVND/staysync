from backend.application.seasons.season_with_overlaps import SeasonWithOverlaps
from backend.domain.ports import SeasonRepository
from backend.domain.seasons import overlapping_seasons


class ListSeasons:
    """The seasons of the hotel by start date, each with the active seasons that overlap it.

    By default only the active ones (what the receptionist quotes with); the manager's screen asks
    for the inactive ones too so they can be reactivated.
    """

    def __init__(self, seasons: SeasonRepository) -> None:
        self._seasons = seasons

    async def execute(self, *, include_inactive: bool = False) -> list[SeasonWithOverlaps]:
        seasons = await self._seasons.list_all(include_inactive=include_inactive)
        return [
            SeasonWithOverlaps(season, tuple(overlapping_seasons(season, seasons)))
            for season in seasons
        ]

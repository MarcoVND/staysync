from dataclasses import dataclass

from backend.domain.seasons import Season


@dataclass(frozen=True, slots=True)
class SeasonWithOverlaps:
    """A season and the other active seasons whose dates cross it (a warning, never an error)."""

    season: Season
    overlapping: tuple[Season, ...]

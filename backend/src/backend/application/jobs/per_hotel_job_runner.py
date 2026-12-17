import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from backend.domain.ports import ActiveHotelDirectory

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HotelJobReport[Result]:
    """What one pass of a task did: the result of each hotel that worked and the ones that failed."""

    results: Mapping[int, Result]
    failed_hotel_ids: tuple[int, ...]


class PerHotelJobRunner:
    """Runs a task once for every active hotel, one at a time (TEC-10).

    The hotels come from `jobs_active_hotels()` (never suspended or cancelled ones). The task is
    given only the hotel id: opening the transaction and the tenant context (`app.hotel_id`) of
    that hotel is the scope factory's job, so one hotel's data can never reach another's task.
    A hotel that raises is logged and counted as failed; the others still run.
    """

    def __init__(self, hotels: ActiveHotelDirectory) -> None:
        self._hotels = hotels

    async def run[Result](
        self, task_name: str, task: Callable[[int], Awaitable[Result]]
    ) -> HotelJobReport[Result]:
        results: dict[int, Result] = {}
        failed: list[int] = []
        for hotel in await self._hotels.list_active():
            try:
                results[hotel.id] = await task(hotel.id)
            except Exception:
                logger.exception("Task %s failed for hotel %s", task_name, hotel.id)
                failed.append(hotel.id)
        return HotelJobReport(results=results, failed_hotel_ids=tuple(failed))


@dataclass(frozen=True, slots=True)
class ScheduledJob:
    """A task that the scheduler launches every `interval`."""

    name: str
    interval_seconds: float
    run: Callable[[], Awaitable[object]]

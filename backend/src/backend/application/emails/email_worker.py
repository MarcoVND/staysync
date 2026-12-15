import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

from backend.application.emails.dispatch_emails import DispatchSummary

logger = logging.getLogger(__name__)


class EmailWorker:
    """Runs the dispatcher every `interval_seconds` until `stop` is set (SIGTERM)."""

    def __init__(
        self, run_once: Callable[[], Awaitable[DispatchSummary]], interval_seconds: float
    ) -> None:
        self._run_once = run_once
        self._interval_seconds = interval_seconds

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                summary = await self._run_once()
            except Exception:
                logger.exception("Email dispatch pass failed")
            else:
                if summary != DispatchSummary():
                    logger.info("Email dispatch pass: %s", summary)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=self._interval_seconds)

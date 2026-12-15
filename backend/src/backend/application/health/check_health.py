from dataclasses import dataclass
from enum import StrEnum

from backend.domain.ports import DatabaseHealthCheck


class HealthStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"


class DatabaseStatus(StrEnum):
    OK = "ok"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class HealthReport:
    status: HealthStatus
    version: str
    database: DatabaseStatus

    @property
    def is_healthy(self) -> bool:
        return self.status is HealthStatus.OK


class CheckHealth:
    def __init__(self, database_health_check: DatabaseHealthCheck, version: str) -> None:
        self._database_health_check = database_health_check
        self._version = version

    async def execute(self) -> HealthReport:
        database_available = await self._database_health_check.is_available()
        if database_available:
            return HealthReport(HealthStatus.OK, self._version, DatabaseStatus.OK)
        return HealthReport(HealthStatus.DEGRADED, self._version, DatabaseStatus.ERROR)

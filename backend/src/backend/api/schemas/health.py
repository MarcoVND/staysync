from pydantic import BaseModel

from backend.application.health import DatabaseStatus, HealthReport, HealthStatus


class HealthResponse(BaseModel):
    status: HealthStatus
    version: str
    database: DatabaseStatus

    @classmethod
    def from_report(cls, report: HealthReport) -> HealthResponse:
        return cls(status=report.status, version=report.version, database=report.database)

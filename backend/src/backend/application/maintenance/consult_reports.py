from backend.application.shared.require_found import require_found
from backend.domain.maintenance import MaintenanceReport, MaintenanceReportFilters
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import MaintenanceReportCatalog


class ListMaintenanceReports:
    """The reports of the hotel by status and location, the latest first (HU-28)."""

    def __init__(self, catalog: MaintenanceReportCatalog) -> None:
        self._catalog = catalog

    async def execute(
        self, filters: MaintenanceReportFilters, page_request: PageRequest
    ) -> Page[MaintenanceReport]:
        return await self._catalog.list_page(filters, page_request)


class GetMaintenanceReport:
    """The detail of a report. 404 if it does not exist or is another hotel's."""

    def __init__(self, catalog: MaintenanceReportCatalog) -> None:
        self._catalog = catalog

    async def execute(self, report_id: int) -> MaintenanceReport:
        return require_found("maintenance_report", await self._catalog.get(report_id))

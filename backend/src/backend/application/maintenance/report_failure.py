from dataclasses import dataclass

from backend.application.maintenance.staged_photos import StagedMaintenancePhotos
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.cleaning import StaffNotification
from backend.domain.enums import MaintenanceStatus, RoomStatus
from backend.domain.maintenance import (
    MaintenanceReport,
    MaintenanceRoom,
    NewMaintenanceReport,
    ensure_can_report_room,
    maintenance_reported_notification,
    validated_description,
)
from backend.domain.pagination import MAX_PAGE_SIZE, PageRequest
from backend.domain.ports import (
    AuditLog,
    Clock,
    MaintenanceReportCatalog,
    MaintenanceReportRepository,
    PushNotifier,
    StaffNotificationRepository,
    UserRepository,
)
from backend.domain.realtime import RealtimeEvent
from backend.domain.users import UserFilters, UserRole, UserStatus


@dataclass(frozen=True, slots=True)
class ReportFailureCommand:
    hotel_id: int
    room_id: int
    description: str
    blocks_room: bool
    photo: bytes | None
    reported_by: int
    reporter_role: UserRole
    reporter_location_id: int | None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class ChangedMaintenanceReport:
    report: MaintenanceReport
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class ManagerNotifier:
    """Tells the active managers of the hotel that a failure was reported: the in-app notice and the push.

    DECISION: a manager who reports a failure themselves is not told about it.
    It returns the notices, for the events of the operation.
    """

    def __init__(
        self,
        users: UserRepository,
        notifications: StaffNotificationRepository,
        push: PushNotifier,
    ) -> None:
        self._users = users
        self._notifications = notifications
        self._push = push

    async def notify(
        self,
        report_id: int,
        room: MaintenanceRoom,
        description: str,
        blocks_room: bool,
        reported_by: int,
    ) -> list[StaffNotification]:
        notified: list[StaffNotification] = []
        managers = await self._users.list_page(
            UserFilters(role=UserRole.MANAGER, status=UserStatus.ACTIVE),
            PageRequest(page_size=MAX_PAGE_SIZE),
        )
        for manager in managers.items:
            if manager.id == reported_by:
                continue
            notification = await self._notifications.add(
                maintenance_reported_notification(
                    manager.id, report_id, room, description, blocks_room
                )
            )
            await self._push.send(notification)
            notified.append(notification)
        return notified


class ReportFailure:
    """Somebody of the hotel reports a failure of a room (HU-28).

    In the transaction of the request, in this order:
    1. the description is checked and the room is locked: 404 if it does not exist or, for the cleaning
       staff, is of another location; 422 if it is closed;
    2. the photo is processed and stored, only once the rest is known to be right (422 on `photo`);
    3. the report is saved as `open` and, with `blocks_room`, the room becomes «Fuera de servicio»;
    4. the managers get the notice «Falla reportada» and the audit log records `maintenance_reported`.
    The events are returned and the API publishes them in the same transaction (delivered on commit).
    """

    def __init__(
        self,
        reports: MaintenanceReportRepository,
        catalog: MaintenanceReportCatalog,
        photos: StagedMaintenancePhotos,
        managers: ManagerNotifier,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._reports = reports
        self._catalog = catalog
        self._photos = photos
        self._managers = managers
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: ReportFailureCommand) -> ChangedMaintenanceReport:
        description = validated_description(command.description)
        room = require_found("room", await self._reports.lock_room(command.room_id))
        ensure_can_report_room(room, command.reporter_role, command.reporter_location_id)
        photo_path = (
            await self._photos.store(command.hotel_id, command.photo)
            if command.photo is not None
            else None
        )
        report_id = await self._reports.add(
            NewMaintenanceReport(
                room_id=room.id,
                reported_by=command.reported_by,
                description=description,
                photo_path=photo_path,
                blocks_room=command.blocks_room,
                created_at=self._clock.now(),
            )
        )
        room_status = RoomStatus.OUT_OF_SERVICE if command.blocks_room else room.status
        if room_status is not room.status:
            await self._reports.set_room_status(room.id, room_status)
        notified = await self._managers.notify(
            report_id, room, description, command.blocks_room, command.reported_by
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.reported_by),
                action="maintenance_reported",
                entity_type="maintenance_report",
                entity_id=report_id,
                new_values={
                    "status": MaintenanceStatus.OPEN,
                    "room_id": room.id,
                    "description": description,
                    "blocks_room": command.blocks_room,
                    "has_photo": photo_path is not None,
                    "room_status": room_status,
                },
                ip_address=command.ip_address,
            )
        )
        locations = (room.location_id,)
        events = [
            RealtimeEvent.maintenance_report_changed(
                command.hotel_id, report_id, room.id, MaintenanceStatus.OPEN, locations
            )
        ]
        if room_status is not room.status:
            events.append(
                RealtimeEvent.room_status_changed(command.hotel_id, room.id, room_status, locations)
            )
        events.extend(
            RealtimeEvent.notification_created(command.hotel_id, notice.id, notice.user_id)
            for notice in notified
        )
        report = require_found("maintenance_report", await self._catalog.get(report_id))
        return ChangedMaintenanceReport(report, tuple(events))

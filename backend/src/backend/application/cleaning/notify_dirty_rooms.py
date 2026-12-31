from collections import defaultdict
from collections.abc import Sequence

from backend.domain.cleaning import StaffNotification, room_dirty_notification
from backend.domain.ports import CleaningTaskReader, PushNotifier, StaffNotificationRepository
from backend.domain.reservations import OpenedCleaningTask


class DirtyRoomNotifier:
    """Tells the active housekeeping staff of a location that a room of it is dirty (HU-26).

    One in-app notice «Habitación sucia» per employee and NEW task, plus the push through `PushNotifier`.
    It runs in the transaction that opens the tasks (the check-out): if that is rolled back, so are the
    notices. Reused tasks are never passed in, so a room that already waited does not notify twice.
    Employees are asked once per location, however many rooms were left dirty.
    It returns the notices, for the events of the operation.
    """

    def __init__(
        self,
        reader: CleaningTaskReader,
        notifications: StaffNotificationRepository,
        push: PushNotifier,
    ) -> None:
        self._reader = reader
        self._notifications = notifications
        self._push = push

    async def notify(self, new_tasks: Sequence[OpenedCleaningTask]) -> list[StaffNotification]:
        notified: list[StaffNotification] = []
        tasks_by_location: dict[int, list[OpenedCleaningTask]] = defaultdict(list)
        for task in new_tasks:
            tasks_by_location[task.location_id].append(task)
        for location_id, tasks in tasks_by_location.items():
            staff = await self._reader.list_staff(location_id)
            for task in tasks:
                for member in staff:
                    notification = await self._notifications.add(
                        room_dirty_notification(
                            member.id,
                            task.task_id,
                            task.room_id,
                            task.room_code,
                            task.location_name,
                        )
                    )
                    await self._push.send(notification)
                    notified.append(notification)
        return notified

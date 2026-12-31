"""The screen each notice opens: the same one from the list (HU-46) and from the push (TEC-09)."""

from backend.domain.enums import StaffNotificationType

# Paths of the web app (`frontend/src/app/router.tsx`).
MY_TASKS_PATH = "/mis-tareas"
PENDING_TASKS_PATH = "/pendientes"
MAINTENANCE_PATH = "/mantenimiento"


def notification_path(
    kind: StaffNotificationType, cleaning_task_id: int | None, maintenance_report_id: int | None
) -> str:
    """Always a path of the app, never a full URL. Without the record, the list it belongs to."""
    match kind:
        case StaffNotificationType.TASK_ASSIGNED:
            return _detail(MY_TASKS_PATH, cleaning_task_id)
        case StaffNotificationType.ROOM_DIRTY:
            # Nobody has the task yet, so it has no detail: it is taken from the list.
            return PENDING_TASKS_PATH
        case StaffNotificationType.MAINTENANCE_REPORTED:
            return _detail(MAINTENANCE_PATH, maintenance_report_id)


def _detail(list_path: str, record_id: int | None) -> str:
    return list_path if record_id is None else f"{list_path}/{record_id}"

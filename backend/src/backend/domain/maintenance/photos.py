"""Where the photos of the maintenance reports live: one folder per hotel (`maintenance_reports.photo_path`)."""

from uuid import UUID

# Every stored photo is a JPEG: the processor converts whatever the employee uploaded.
MAINTENANCE_PHOTO_CONTENT_TYPE = "image/jpeg"
MAX_MAINTENANCE_PHOTO_BYTES = 10 * 1024 * 1024


def maintenance_photo_prefix(hotel_id: int) -> str:
    return f"hotels/{hotel_id}/maintenance/"


def maintenance_photo_key(hotel_id: int, photo_id: UUID) -> str:
    return f"{maintenance_photo_prefix(hotel_id)}{photo_id}.jpg"

from backend.domain.errors import ResourceNotFoundError


def require_found[Record](resource: str, record: Record | None) -> Record:
    """Return the record or raise ResourceNotFoundError.

    Repositories return None both when the id does not exist and when row-level security hides a
    record of another hotel; "get by id" use cases call this so both cases answer 404, never 403.
    """
    if record is None:
        raise ResourceNotFoundError(resource)
    return record

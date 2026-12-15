"""Domain errors. The API layer translates them into HTTP responses."""


class DomainError(Exception):
    """Base class for every error raised by the domain or application layers."""


class InvalidCredentialsError(DomainError):
    """The email/password pair cannot be used to log in."""


class InvalidSessionError(DomainError):
    """The session token is missing, unknown, revoked or expired."""


class ModuleAccessDeniedError(DomainError):
    """The authenticated user's role does not include the requested module."""


class EmailAlreadyRegisteredError(DomainError):
    """Another user already uses that email."""


class WeakPasswordError(DomainError):
    """The password does not meet the minimum requirements."""


class HotelNotFoundError(DomainError):
    """No hotel exists with the given slug."""


class InvalidHotelSlugError(DomainError):
    """The slug is not lower case letters, digits and single hyphens."""


class HotelSlugAlreadyExistsError(DomainError):
    """Another hotel already uses that slug."""


class ResourceNotFoundError(DomainError):
    """The record does not exist for the current hotel.

    Records of other hotels are hidden by row-level security, so they raise this very same error:
    the API answers 404 (never 403) and does not reveal that the record exists elsewhere.
    """

    def __init__(self, resource: str) -> None:
        super().__init__(resource)
        self.resource = resource


class InvalidReferenceError(DomainError):
    """A field points to a record that does not exist for the current hotel (for example a location of another hotel)."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field

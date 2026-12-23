"""Domain errors. The API layer translates them into HTTP responses."""

from collections.abc import Sequence
from datetime import timedelta


class DomainError(Exception):
    """Base class for every error raised by the domain or application layers."""


class InvalidCredentialsError(DomainError):
    """The email/password pair cannot be used to log in."""


class InvalidSessionError(DomainError):
    """The token is missing, malformed, of another type, expired, or its session is closed."""


class RefreshTokenReusedError(InvalidSessionError):
    """An already rotated refresh token was presented again: the whole session has been revoked."""


class HotelUnavailableError(DomainError):
    """The hotel is suspended or cancelled: its users can neither log in nor keep working."""


class TooManyLoginAttemptsError(DomainError):
    """Too many failed logins for the same email and IP in the time window."""

    def __init__(self, retry_after: timedelta) -> None:
        super().__init__(retry_after)
        self.retry_after = retry_after


class ModuleAccessDeniedError(DomainError):
    """The authenticated user's role does not include the requested module."""


class EmailAlreadyRegisteredError(DomainError):
    """Another user already uses that email."""


class EmailUnavailableError(DomainError):
    """The email belongs to some StaySync account. It must not reveal which hotel, nor that it is one."""


class UserAlreadyActiveError(DomainError):
    """The user already defined a password, so there is no pending invitation to resend."""


class CannotChangeOwnRoleError(DomainError):
    """A manager asked to change their own role, which could leave them locked out."""


class CannotDeactivateSelfError(DomainError):
    """A user asked to deactivate their own account."""


class FieldValidationError(DomainError):
    """A business rule on one field failed; the message (Spanish) is shown next to that field."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(field, message)
        self.field = field
        self.message = message


class DuplicateNameError(DomainError):
    """The name is already used (compared without regard to case) by another record of the same kind in the hotel."""


class DuplicateRoomCodeError(DomainError):
    """The room code is already used (compared without regard to case) by another room of the same location."""


class ConflictError(DomainError):
    """The request clashes with the current state of the hotel's data: the API answers 409.

    `details` travels to the client as is: `{field: [message]}` puts the message next to a form
    field, other keys carry facts (such as how many records block the operation).
    """

    def __init__(self, code: str, message: str, details: dict[str, object] | None = None) -> None:
        super().__init__(code, message)
        self.code = code
        self.message = message
        self.details = details

    @classmethod
    def on_field(cls, code: str, field: str, message: str) -> ConflictError:
        return cls(code, message, {field: [message]})


class RoomNotAvailableError(ConflictError):
    """Another reservation took a room first (or the room can no longer be booked): the API answers 409.

    `room_ids` travel in `details` so the screen can tell which rooms to replace.
    """

    CODE = "room_not_available"
    MESSAGE = (
        "Otra reservación tomó una de las habitaciones. Revisa la disponibilidad y elige de nuevo."
    )

    def __init__(self, room_ids: Sequence[int]) -> None:
        super().__init__(self.CODE, self.MESSAGE, {"room_ids": list(room_ids)})
        self.room_ids = tuple(room_ids)


class InvalidAuthTokenError(DomainError):
    """No link of this kind exists (a mistyped or made up token)."""


class ExpiredAuthTokenError(DomainError):
    """The link expired, was already used, or its user or hotel can no longer use it.

    Every cause answers the same, so the response reveals nothing about the account.
    """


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


class InvalidEmailRecipientError(DomainError):
    """The recipient is not a usable single email address."""


class MissingTemplateVariablesError(DomainError):
    """An email was built without some variables its template needs."""

    def __init__(self, template_name: str, missing: frozenset[str]) -> None:
        super().__init__(template_name, sorted(missing))
        self.template_name = template_name
        self.missing = missing


class EmailRenderError(DomainError):
    """The template of an email cannot be rendered. Retrying will not help."""


class EmailDeliveryError(DomainError):
    """The email provider did not accept the message."""


class TransientEmailError(EmailDeliveryError):
    """Worth retrying later: timeout, network failure, rate limit or a provider outage."""


class PermanentEmailError(EmailDeliveryError):
    """Retrying cannot succeed: the provider rejected the message itself."""


class InvalidStorageKeyError(DomainError):
    """A storage key is empty, absolute or tries to leave its root (`..`): it is never read or written."""


class StoredFileNotFoundError(DomainError):
    """There is no file under that storage key."""

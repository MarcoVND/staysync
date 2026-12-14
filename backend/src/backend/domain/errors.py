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

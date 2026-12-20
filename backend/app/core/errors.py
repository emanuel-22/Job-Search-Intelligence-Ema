"""Domain errors. Services raise these; the API layer maps them to HTTP status codes."""


class DomainError(Exception):
    """Base class for expected, user-facing errors."""


class NotFoundError(DomainError):
    """The requested resource does not exist (HTTP 404)."""


class ConflictError(DomainError):
    """The request conflicts with the current state (HTTP 409)."""


class DomainValidationError(DomainError):
    """Input is well-formed but violates a business rule (HTTP 422)."""

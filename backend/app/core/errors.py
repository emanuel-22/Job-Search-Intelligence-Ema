"""Domain errors. Services raise these; the API layer maps them to HTTP status codes."""

from typing import Any


class DomainError(Exception):
    """Base class for expected, user-facing errors.

    `extra` holds machine-readable context returned next to `detail` in the JSON response
    (e.g. the id of the search run that is already active).
    """

    def __init__(self, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.extra = extra


class NotFoundError(DomainError):
    """The requested resource does not exist (HTTP 404)."""


class ConflictError(DomainError):
    """The request conflicts with the current state (HTTP 409)."""


class DomainValidationError(DomainError):
    """Input is well-formed but violates a business rule (HTTP 422)."""

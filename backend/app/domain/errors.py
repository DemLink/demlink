"""Domain exception hierarchy for DemLink.

Services raise these exceptions without knowing about HTTP status codes.
The API layer maps each subclass to the appropriate code in ``docs/05-api-spec.md``.
"""


class DomainError(Exception):
    """Base class for all expected domain and application errors."""


class NotFound(DomainError):
    """Requested entity does not exist."""


class InvalidState(DomainError):
    """Action is not permitted in the entity's current state."""


class VersionConflict(DomainError):
    """Optimistic locking check failed because the item was modified concurrently."""


class Unauthenticated(DomainError):
    """Staff request is missing valid authentication credentials."""


class Forbidden(DomainError):
    """Authenticated user lacks the required role for this action."""


class ValidationFailed(DomainError):
    """Input failed domain-level validation."""


class LLMError(DomainError):
    """External or local LLM provider failed to return a usable completion."""


class ConfigError(DomainError):
    """Environment or YAML configuration is missing or invalid."""

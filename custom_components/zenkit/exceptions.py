"""Errors for the Zenkit component."""

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .const import DOMAIN


class ZenkitException(HomeAssistantError):
    """Base class for Zenkit exceptions."""


class CannotConnectException(ZenkitException):
    """Unable to reach the Zenkit API."""


class CannotLoginException(ZenkitException):
    """Unable to login to the Zenkit API."""


class UpdateFailedException(ZenkitException):
    """Error during update data from Zenkit."""


class RateLimitedException(UpdateFailedException):
    """Zenkit answered HTTP 429, also after retrying."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        """Initialize with the seconds of a `Retry-After` header, if Zenkit sent one."""
        super().__init__(message)
        self.retry_after = retry_after


class InvalidValueException(ZenkitException, ServiceValidationError):
    """A value to write doesn't fit the fields of a list."""

    def __init__(self, translation_key: str, **placeholders: str) -> None:
        """Initialize with a translated message."""
        super().__init__(
            translation_domain=DOMAIN,
            translation_key=translation_key,
            translation_placeholders=placeholders,
        )

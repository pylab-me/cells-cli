"""Navigation is distinct from validation and application failures."""

from enum import StrEnum


CANCELLED_EXIT_CODE = 130


class PromptFlow(StrEnum):
    """Represent navigation back to a menu or out of the entire session."""

    BACK = "back"
    QUIT_ALL = "quit_all"


class PromptInterruptError(Exception):
    """Navigation control signal, not a business failure."""

    def __init__(self, flow: PromptFlow):
        """Attach the requested navigation flow to the interruption."""
        self.flow = flow
        super().__init__(flow.value)


class PromptUnavailableError(RuntimeError):
    """Interactive input was requested in a noninteractive entry."""


class ValidationError(ValueError):
    """A user-correctable form validation failure."""

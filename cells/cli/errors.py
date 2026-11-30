"""Navigation is distinct from validation and application failures."""

from enum import StrEnum


CANCELLED_EXIT_CODE = 130


class PromptFlow(StrEnum):
    BACK = "back"
    QUIT_ALL = "quit_all"


class PromptInterruptError(Exception):
    """Navigation control signal, not a business failure."""

    def __init__(self, flow: PromptFlow):
        self.flow = flow
        super().__init__(flow.value)


class PromptUnavailableError(RuntimeError):
    """Interactive input was requested in a noninteractive entry."""


class ValidationError(ValueError):
    """A user-correctable form validation failure."""

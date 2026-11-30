"""Navigation is distinct from validation and application failures."""

from enum import StrEnum


class PromptFlow(StrEnum):
    BACK = "back"
    QUIT_ALL = "quit_all"


class PromptInterrupt(Exception):
    def __init__(self, flow: PromptFlow):
        self.flow = flow
        super().__init__(flow.value)


class ValidationError(ValueError):
    """A user-correctable form validation failure."""

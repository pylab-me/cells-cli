"""Semantic styling and output-stream-aware color resolution."""

import os
from collections.abc import Mapping
from enum import StrEnum
from typing import TextIO


class Tone(StrEnum):
    """Map semantic message categories to terminal ANSI color codes."""

    INFO = "36"
    GOOD = "32"
    WARN = "33"
    BAD = "31"
    ACCENT = "35"
    MUTED = "90"


class ColorChoice(StrEnum):
    """Select automatic, forced or disabled terminal color."""

    AUTO = "auto"
    ALWAYS = "always"
    NEVER = "never"

    def resolve(self, output: TextIO, env: Mapping[str, str] | None = None) -> bool:
        """Determine whether color is enabled for the output stream and environment."""
        if self is ColorChoice.ALWAYS:
            return True
        if self is ColorChoice.NEVER:
            return False
        # Explicit color policy wins; NO_COLOR takes precedence only in AUTO mode.
        env = os.environ if env is None else env
        if "NO_COLOR" in env:
            return False
        if "CLICOLOR_FORCE" in env and env["CLICOLOR_FORCE"] != "0":
            return True
        return output.isatty() and env.get("TERM") != "dumb"


def paint(value: str, tone: Tone, *, bold: bool = False, color: bool = False) -> str:
    """Wrap text in ANSI styling only when color is enabled."""
    if not color:
        return value
    return f"\x1b[{'1;' if bold else ''}{tone.value}m{value}\x1b[0m"

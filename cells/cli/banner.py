"""Application identity; rendering is pure and policy is separate."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from .style import Tone, paint
from .text import display_width, pad_to_width, strip_ansi, wrap_text


class BannerStyle(StrEnum):
    """Select the visual layout of an application banner."""

    PLAIN = "plain"
    COMPACT = "compact"
    BLOCK = "block"
    CUSTOM = "custom"


class BannerPolicy(StrEnum):
    """Control when a session may display its banner."""

    AUTO = "auto"
    ALWAYS = "always"
    NEVER = "never"


class EntryMode(StrEnum):
    """Describe the entry intent for presentation policy decisions."""

    INTERACTIVE = "interactive"
    FALLBACK_HELP = "fallback_help"
    DIRECT = "direct"
    HELP = "help"
    VERSION = "version"
    MACHINE = "machine"


@dataclass(frozen=True, slots=True)
class Banner:
    """Describe immutable application identity and optional custom artwork."""

    title: str
    subtitle: str = ""
    version: str = ""
    author: str = ""
    description: str = ""
    style: BannerStyle = BannerStyle.COMPACT
    tone: Tone = Tone.ACCENT
    artwork: str | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate banner identity and detach metadata from the caller's mapping."""
        if not self.title.strip():
            raise ValueError("Banner title is required")
        # Copy the caller's mapping so a frozen banner cannot change through an alias.
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))
        if self.style is BannerStyle.CUSTOM and not self.artwork:
            raise ValueError("Custom banner requires artwork")

    def render(
        self, *, color: bool = False, width: int = 80, style: BannerStyle | None = None
    ) -> str:
        """Render the banner within the requested cell width without writing to a stream."""
        if width < 1:
            raise ValueError("width must be positive")
        style = self.style if style is None else style
        title = self.title + (f" v{self.version.removeprefix('v')}" if self.version else "")
        # @AI: Apply style only after measuring plain grapheme clusters.
        details = [
            self.subtitle,
            self.description,
            self.author,
            *(f"{key}: {value}" for key, value in self.metadata.items()),
        ]
        raw = [strip_ansi(v) for v in [title, *details] if v]
        if style is BannerStyle.PLAIN or width < 8:
            return "\n".join(part for line in raw for part in wrap_text(line, width))
        if style is BannerStyle.CUSTOM:
            artwork = strip_ansi(self.artwork or "").splitlines()
            if artwork and max(map(display_width, artwork)) <= width:
                return "\n".join(
                    [
                        *(paint(line, self.tone, color=color) for line in artwork),
                        *(part for line in raw for part in wrap_text(line, width)),
                    ]
                )
            # Custom artwork is indivisible; fall back rather than distort its layout.
            style = BannerStyle.COMPACT
        if style is BannerStyle.COMPACT:
            lines = [part for line in raw for part in wrap_text(line, width - 2)]
            return "\n".join(
                paint("│", self.tone, color=color)
                + " "
                + (paint(line, self.tone, bold=True, color=color) if i == 0 else line)
                for i, line in enumerate(lines)
            )
        lines = [part for line in raw for part in wrap_text(line, width - 4)]
        inner = max(map(display_width, lines), default=0)
        return "\n".join(
            [
                "┌" + "─" * (inner + 2) + "┐",
                *(
                    "│ "
                    + (
                        paint(pad_to_width(line, inner), self.tone, bold=True, color=color)
                        if i == 0
                        else pad_to_width(line, inner)
                    )
                    + " │"
                    for i, line in enumerate(lines)
                ),
                "└" + "─" * (inner + 2) + "┘",
            ]
        )

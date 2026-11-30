"""Pure line-mode renderers; formatting does not own I/O."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .style import Tone, paint
from .text import display_width, strip_ansi


@dataclass(frozen=True, slots=True)
class KvRow:
    """Represent a single key/value display row."""

    key: str
    value: str


def kv(key: object, value: object) -> KvRow:
    """Convert arbitrary objects to the strings of a key/value row."""
    return KvRow(str(key), str(value))


def render_kv_rows(rows: Sequence[KvRow], *, color: bool = False) -> str:
    """Align keys by terminal cell width and render rows without stream I/O."""
    widths = [display_width(row.key) for row in rows]
    width = max(widths, default=0)
    return "\n".join(
        (row.key if color else strip_ansi(row.key))
        + " " * (width - actual)
        + "  "
        + (row.value if color else strip_ansi(row.value))
        for row, actual in zip(rows, widths, strict=True)
    )


@dataclass(slots=True)
class Table:
    """Accumulate mutable rows and render them against the declared headers."""

    # Intentionally mutable: handlers append rows incrementally before rendering.
    headers: Sequence[str]
    rows: list[tuple[str, ...]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        """Detach headers from the caller's mutable sequence."""
        self.headers = tuple(self.headers)

    def add_row(self, row: Sequence[object]) -> None:
        """Append a row after converting its cells to strings."""
        self.rows.append(tuple(map(str, row)))

    def is_empty(self) -> bool:
        """Return whether the table has no data rows."""
        return not self.rows

    def render(self, *, color: bool = False) -> str:
        """Render aligned columns, padding missing cells and ignoring excess cells."""
        if not self.headers:
            return ""
        count = len(self.headers)
        # Normalize ragged rows to the declared header width before alignment.
        rows = [self.headers, *(tuple((row + ("",) * count)[:count]) for row in self.rows)]
        # @AI: Measure each cell once per render; a mutable Table must not retain stale widths.
        measured = [tuple(map(display_width, row)) for row in rows]
        widths = [max(column) for column in zip(*measured, strict=True)]

        def line(row: Sequence[str], cell_widths: tuple[int, ...]) -> str:
            return "  ".join(
                (cell if color else strip_ansi(cell)) + " " * (width - actual)
                for cell, width, actual in zip(row, widths, cell_widths, strict=True)
            )

        return "\n".join(
            [
                paint(line(self.headers, measured[0]), Tone.ACCENT, bold=True, color=color),
                "  ".join("-" * w for w in widths),
                *(line(row, sizes) for row, sizes in zip(rows[1:], measured[1:], strict=True)),
            ]
        )


def render_section(title: str, detail: Sequence[str] = (), *, color: bool = False) -> str:
    """Render a section heading, divider and optional detail lines."""
    rule = paint("─" * 64, Tone.MUTED, color=color)
    return "\n".join(
        [
            "",
            rule,
            "  " + paint(title, Tone.INFO, bold=True, color=color),
            *("  " + paint(item, Tone.MUTED, color=color) for item in detail),
            rule,
        ]
    )


_STATUS = {
    **dict.fromkeys(
        [
            "active",
            "enabled",
            "up",
            "running",
            "ready",
            "ok",
            "yes",
            "present",
            "started",
            "restarted",
            "online",
        ],
        Tone.GOOD,
    ),
    **dict.fromkeys(
        ["inactive", "disabled", "down", "failed", "error", "no", "missing", "stopped", "offline"],
        Tone.BAD,
    ),
    **dict.fromkeys(["unknown", "degraded", "partial", "warning", "probing", "stale"], Tone.WARN),
}


def render_status(
    text: str, mapping: Mapping[str, Tone] | None = None, *, color: bool = False
) -> str:
    """Render a status using a caller override or the built-in semantic tone mapping."""
    normalized = text.strip().lower()
    tone = next(
        (v for k, v in (mapping or {}).items() if k.strip().lower() == normalized),
        _STATUS.get(normalized, Tone.INFO),
    )
    return paint(text, tone, bold=True, color=color)


def render_yes_no(value: bool, *, color: bool = False) -> str:
    """Render a boolean as a semantic yes/no status."""
    return render_status("yes" if value else "no", color=color)

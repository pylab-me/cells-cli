"""Pure line-mode renderers; formatting does not own I/O."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .style import Tone, paint
from .text import display_width, pad_to_width, strip_ansi


@dataclass(frozen=True, slots=True)
class KvRow:
    key: str
    value: str


def kv(key: object, value: object) -> KvRow:
    return KvRow(str(key), str(value))


def render_kv_rows(rows: Sequence[KvRow], *, color: bool = False) -> str:
    width = max((display_width(row.key) for row in rows), default=0)
    return "\n".join(
        f"{pad_to_width(row.key if color else strip_ansi(row.key), width)}  {row.value if color else strip_ansi(row.value)}"
        for row in rows
    )


@dataclass(slots=True)
class Table:
    # Intentionally mutable: handlers append rows incrementally before rendering.
    headers: Sequence[str]
    rows: list[tuple[str, ...]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.headers = tuple(self.headers)

    def add_row(self, row: Sequence[object]) -> None:
        self.rows.append(tuple(map(str, row)))

    def is_empty(self) -> bool:
        return not self.rows

    def render(self, *, color: bool = False) -> str:
        if not self.headers:
            return ""
        count = len(self.headers)
        # Normalize ragged rows to the declared header width before alignment.
        rows = [self.headers, *(tuple((row + ("",) * count)[:count]) for row in self.rows)]
        widths = [max(display_width(row[i]) for row in rows) for i in range(count)]

        def line(row: Sequence[str]) -> str:
            return "  ".join(
                pad_to_width(cell if color else strip_ansi(cell), width)
                for cell, width in zip(row, widths, strict=True)
            )

        return "\n".join(
            [
                paint(line(self.headers), Tone.ACCENT, bold=True, color=color),
                "  ".join("-" * w for w in widths),
                *(line(row) for row in rows[1:]),
            ]
        )


def render_section(title: str, detail: Sequence[str] = (), *, color: bool = False) -> str:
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
    normalized = text.strip().lower()
    tone = next(
        (v for k, v in (mapping or {}).items() if k.strip().lower() == normalized),
        _STATUS.get(normalized, Tone.INFO),
    )
    return paint(text, tone, bold=True, color=color)


def render_yes_no(value: bool, *, color: bool = False) -> str:
    return render_status("yes" if value else "no", color=color)

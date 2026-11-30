"""Terminal cell geometry. Layout operations return unstyled text."""

import re
import regex
from wcwidth import wcswidth, wcwidth

# Strip CSI, OSC (including hyperlinks), DCS/SOS/PM/APC and simple ESC codes.
_ANSI = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[P^_X][^\x1b]*\x1b\\|\x1b[ -/]*[@-Z\\-_]"
)
_GRAPHEME = regex.compile(r"\X")


def strip_ansi(value: str) -> str:
    return _ANSI.sub("", value)


def graphemes(value: str) -> list[str]:
    return _GRAPHEME.findall(value)


def _cell_width(value: str) -> int:
    # wcswidth handles multi-codepoint emoji; controls have no visible cells.
    width = wcswidth(value)
    return width if width >= 0 else sum(max(0, wcwidth(ch)) for ch in value)


def display_width(value: str) -> int:
    return _cell_width(strip_ansi(value))


def pad_to_width(value: str, width: int) -> str:
    return value + " " * max(0, width - display_width(value))


def truncate_middle(value: str, max_width: int) -> str:
    if max_width < 0:
        raise ValueError("max_width must be nonnegative")
    value = strip_ansi(value)
    if display_width(value) <= max_width:
        return value
    if max_width == 0:
        return ""
    units = graphemes(value)

    def prefix(parts: list[str], budget: int) -> list[str]:
        result = []
        for part in parts:
            width = _cell_width(part)
            if width > budget:
                break
            result.append(part)
            budget -= width
        return result

    if max_width < 4:
        return "".join(prefix(units, max_width))
    left = (max_width - 1) // 2
    start = prefix(units, left)
    end = prefix(list(reversed(units[len(start) :])), max_width - 1 - left)
    return "".join(start) + "…" + "".join(reversed(end))


def wrap_text(text: str, max_width: int) -> list[str]:
    """Prefer word breaks, then grapheme breaks. An oversized glyph stands alone."""
    if max_width < 1:
        raise ValueError("max_width must be positive")
    lines: list[str] = []
    for paragraph in strip_ansi(text).split("\n"):
        units = graphemes(paragraph)
        current: list[str] = []
        width = 0
        for unit in units:
            if unit == " " and not current:
                continue
            size = _cell_width(unit)
            if width + size > max_width and current:
                if unit == " ":
                    lines.append("".join(current).rstrip(" "))
                    current, width = [], 0
                    continue
                boundary = next(
                    (i for i in range(len(current) - 1, -1, -1) if current[i] == " "), -1
                )
                if boundary > 0:
                    lines.append("".join(current[:boundary]).rstrip(" "))
                    current = current[boundary + 1 :]
                    width = sum(map(_cell_width, current))
                if current and width + size > max_width:
                    lines.append("".join(current).rstrip(" "))
                    current, width = [], 0
            current.append(unit)
            width += size
        lines.append("".join(current).rstrip(" "))
    return lines

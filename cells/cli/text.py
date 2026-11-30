"""Terminal cell geometry. Layout operations return unstyled text."""

import re
import unicodedata

import regex


# Strip CSI, OSC (including hyperlinks), DCS/SOS/PM/APC and simple ESC codes.
_ANSI = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[P^_X][^\x1b]*\x1b\\|\x1b[ -/]*[@-Z\\-_]"
)
_GRAPHEME = regex.compile(r"\X")
_EMOJI_PRESENTATION = regex.compile(r"\p{Emoji_Presentation}")
_EMOJI = regex.compile(r"\p{Emoji}")


def strip_ansi(value: str) -> str:
    """Remove supported ANSI escape sequences without altering ordinary text."""
    # Most terminal text has no escape sequences; avoid the regex engine in that case.
    return _ANSI.sub("", value) if "\x1b" in value else value


def graphemes(value: str) -> list[str]:
    """Split text into Unicode extended grapheme clusters."""
    return _GRAPHEME.findall(value)


def _character_width(character: str) -> int:
    """Estimate the cell width of a single Unicode code point."""
    category = unicodedata.category(character)
    if category.startswith("M") or category in ("Cc", "Cf", "Cs", "Zl", "Zp"):
        return 0
    codepoint = ord(character)
    # Hangul medial and trailing Jamo join the leading consonant's cell.
    if 0x1160 <= codepoint <= 0x11FF or 0xD7B0 <= codepoint <= 0xD7FF:
        return 0
    if category == "Cn":
        return 1
    return 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1


def _cell_width(grapheme: str) -> int:
    """Estimate the cell width of an intact grapheme cluster."""
    if grapheme.isascii() and grapheme.isprintable():
        return len(grapheme)
    # @AI: A joined emoji, flag or keycap is typically one two-cell glyph.
    # East Asian Width alone cannot describe these multi-codepoint sequences.
    if "\ufe0e" not in grapheme and (
        _EMOJI_PRESENTATION.search(grapheme)
        or ("\ufe0f" in grapheme and _EMOJI.search(grapheme))
        or (grapheme.endswith("\u20e3") and grapheme[0] in "#*0123456789")
    ):
        return 2
    if len(grapheme) == 1:
        return _character_width(grapheme)
    return sum(map(_character_width, grapheme))


def display_width(value: str) -> int:
    """Estimate terminal cells using Unicode properties and intact grapheme clusters."""
    plain = strip_ansi(value)
    if plain.isascii():
        # Printable ASCII occupies exactly one cell per character, including spaces.
        if plain.isprintable():
            return len(plain)
        return sum(" " <= character <= "~" for character in plain)
    return sum(map(_cell_width, graphemes(plain)))


def pad_to_width(value: str, width: int) -> str:
    """Right-pad text to the requested cell width without truncating it."""
    return value + " " * max(0, width - display_width(value))


def truncate_middle(value: str, max_width: int) -> str:
    """Fit text to a cell budget without splitting graphemes, using a middle ellipsis when possible."""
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

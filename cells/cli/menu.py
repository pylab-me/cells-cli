"""One declaration model for static and runtime menus."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TextIO

from .errors import PromptFlow, PromptInterruptError
from .prompt import parse_navigation, read_prompt_input
from .render import render_section
from .style import Tone, paint
from .text import display_width, pad_to_width


def _normalize_token(value: str) -> str:
    """Normalize a menu token for case-insensitive matching."""
    return value.strip().casefold()


@dataclass(frozen=True, slots=True)
class MenuItem:
    """Describe a selectable action, its display number and accepted aliases."""

    number: str
    key: str
    label: str
    description: str = ""
    aliases: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Freeze aliases to keep accepted selection tokens stable."""
        object.__setattr__(self, "aliases", tuple(self.aliases))


@dataclass(frozen=True, slots=True)
class MenuSpec:
    """Describe an immutable menu and reject ambiguous or reserved selection tokens."""

    title: str
    items: Sequence[MenuItem]
    subtitle_lines: tuple[str, ...] = ()
    q_label: str = "back"
    invalid_hint: str = "Unknown selection; enter a number or action name."

    def __post_init__(self) -> None:
        """Freeze menu sequences and validate the accepted token index."""
        object.__setattr__(self, "items", tuple(self.items))
        object.__setattr__(self, "subtitle_lines", tuple(self.subtitle_lines))
        # Reject ambiguous navigation before the first menu is displayed.
        self._build_token_index()

    def _build_token_index(self) -> dict[str, str]:
        """Map accepted input tokens to unique action keys."""
        index: dict[str, str] = {}
        keys: set[str] = set()
        for item in self.items:
            if _normalize_token(item.key) in keys:
                raise ValueError(f"Duplicate menu key: {item.key!r}")
            keys.add(_normalize_token(item.key))
            for raw in (item.number, item.key, item.label, *item.aliases):
                token = _normalize_token(raw)
                if not token or parse_navigation(token) is not None:
                    raise ValueError(f"Empty or reserved menu token: {raw!r}")
                if token in index and index[token] != item.key:
                    raise ValueError(f"Ambiguous menu token: {raw!r}")
                index[token] = item.key
        return index


@dataclass(frozen=True, slots=True)
class MenuChoice:
    """Represent either a selected action key or a navigation request."""

    key: str | None = None
    flow: PromptFlow | None = None

    def __post_init__(self) -> None:
        """Require exactly one action key or navigation request."""
        if (self.key is None) == (self.flow is None):
            raise ValueError("exactly one of key and flow is required")


def run_menu(spec: MenuSpec, input: TextIO, output: TextIO, *, color: bool = False) -> MenuChoice:
    """Display a menu and read one valid selection or navigation request."""
    index = spec._build_token_index()
    output.write(render_section(spec.title, spec.subtitle_lines, color=color) + "\n")
    number_width = max((display_width(i.number) for i in spec.items), default=1)
    label_width = max((display_width(i.label) for i in spec.items), default=0)
    for item in spec.items:
        number = " " * (number_width - display_width(item.number)) + item.number
        output.write(
            f"  {paint(number, Tone.WARN, bold=True, color=color)}  {pad_to_width(item.label, label_width)}  {paint(item.description, Tone.MUTED, color=color)}\n"
        )
    navigation = "q/qq=exit" if spec.q_label == "exit" else f"q={spec.q_label} · qq=exit"
    output.write(
        "\n  "
        + paint(
            f"{navigation}   |   Select a number or action name",
            Tone.MUTED,
            color=color,
        )
        + "\n"
    )
    while True:
        try:
            token = _normalize_token(read_prompt_input(input, output, "Select: "))
        except PromptInterruptError as interrupt:
            return MenuChoice(flow=interrupt.flow)
        if token in index:
            return MenuChoice(key=index[token])
        output.write(paint(spec.invalid_hint, Tone.WARN, color=color) + "\n")

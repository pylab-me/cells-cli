"""A session is the sole owner of presentation input/output policy."""

import os
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import TextIO

from . import menu, prompt, render
from .banner import Banner, BannerPolicy, BannerStyle, EntryMode
from .errors import CANCELLED_EXIT_CODE, PromptFlow, PromptInterruptError, PromptUnavailableError
from .menu import MenuChoice, MenuSpec
from .style import ColorChoice, Tone, paint
from .text import strip_ansi


class Session:
    """Own line-mode input, output, banner state and interactive presentation policy."""

    def __init__(
        self,
        input: TextIO,
        output: TextIO,
        *,
        color: ColorChoice = ColorChoice.AUTO,
        banner: Banner | None = None,
        banner_policy: BannerPolicy = BannerPolicy.AUTO,
        width: int | None = None,
    ):
        """Bind explicit streams and presentation options without writing or reading."""
        if width is not None and width < 1:
            raise ValueError("width must be positive")
        self.input, self.output = input, output
        self.color_choice = color
        self.banner, self.banner_policy = banner, banner_policy
        self.width = width
        self._banner_shown = False
        self._prompts_enabled = True

    @classmethod
    def stdio(cls, **kwargs) -> "Session":
        """Create a session bound to the process standard input and output."""
        return cls(sys.stdin, sys.stdout, **kwargs)

    @property
    def interactive(self) -> bool:
        """Return whether prompts are enabled and both streams are terminals."""
        return self._prompts_enabled and self.input.isatty() and self.output.isatty()

    @contextmanager
    def without_prompts(self) -> Iterator[None]:
        """Temporarily prohibit Session reads; restore the caller's policy on exit."""
        previous = self._prompts_enabled
        self._prompts_enabled = False
        try:
            yield
        finally:
            self._prompts_enabled = previous

    def _require_prompt(self) -> None:
        """Reject input before reading when the entry prohibits interaction."""
        if not self._prompts_enabled:
            raise PromptUnavailableError("interactive input is disabled for this entry")

    @property
    def color_enabled(self) -> bool:
        """Resolve the effective color policy against the output stream."""
        return self.color_choice.resolve(self.output)

    def terminal_width(self) -> int:
        """Return the configured or detected output width, falling back to 80 cells."""
        if self.width is not None:
            return self.width
        try:
            return max(1, os.get_terminal_size(self.output.fileno()).columns)
        except (OSError, ValueError, AttributeError):
            return 80

    def show_banner(self, *, mode: EntryMode) -> bool:
        """Application entry supplies intent. Machine/version output stays clean."""
        if self.banner is None or self._banner_shown or self.banner_policy is BannerPolicy.NEVER:
            return False
        if mode in (EntryMode.MACHINE, EntryMode.VERSION):
            return False
        if self.banner_policy is BannerPolicy.AUTO and mode not in (
            EntryMode.INTERACTIVE,
            EntryMode.FALLBACK_HELP,
        ):
            return False
        # @AI: Use the injected output; never use a hidden stdout channel.
        # Noninteractive fallback help must remain readable without terminal styling.
        plain = mode is EntryMode.FALLBACK_HELP or not self.output.isatty()
        self.output.write(
            self.banner.render(
                color=self.color_enabled and not plain,
                width=self.terminal_width(),
                style=BannerStyle.PLAIN if plain else None,
            )
            + "\n"
        )
        self.output.flush()
        self._banner_shown = True
        return True

    def ask_text(self, label: str, default: str | None = None) -> str:
        """Read text through the session, with an optional default."""
        self._require_prompt()
        return prompt.ask_text(self.input, self.output, label, default)

    def ask_yes_no(self, label: str, default_yes: bool = False) -> bool:
        """Read a confirmation through the session's input and output streams."""
        self._require_prompt()
        return prompt.ask_yes_no(self.input, self.output, label, default_yes)

    def select_one(self, label: str, items: Sequence[str]) -> str:
        """Read one choice from the supplied items."""
        self._require_prompt()
        return prompt.select_one(self.input, self.output, label, items)

    def ask_parsed[T](
        self, label: str, parse: Callable[[str], T], *, default: str | None = None
    ) -> T:
        """Read and convert input, retrying user-correctable conversion failures."""
        self._require_prompt()
        return prompt.ask_parsed(self.input, self.output, label, parse, default=default)

    def print_message(self, text: str, tone: Tone = Tone.INFO) -> None:
        """Write a semantic message followed by a newline."""
        color = self.color_enabled
        self.output.write(paint(text if color else strip_ansi(text), tone, color=color) + "\n")

    def print_section(self, title: str, detail: Sequence[str] = ()) -> None:
        """Write a rendered section heading and optional detail lines."""
        self.output.write(render.render_section(title, detail, color=self.color_enabled) + "\n")

    def print_table(self, table: render.Table) -> None:
        """Write a rendered table only when it contains data rows."""
        if not table.is_empty():
            self.output.write(table.render(color=self.color_enabled) + "\n")

    def print_kv_rows(self, rows: Sequence[render.KvRow]) -> None:
        """Write aligned key/value rows when the sequence is nonempty."""
        if rows:
            self.output.write(render.render_kv_rows(rows, color=self.color_enabled) + "\n")

    def render_status(self, text: str, mapping: Mapping[str, Tone] | None = None) -> str:
        """Return status text styled according to the session's effective color policy."""
        return render.render_status(text, mapping, color=self.color_enabled)

    def run_menu(self, spec: MenuSpec) -> MenuChoice:
        """Read one menu choice, without invoking a command handler."""
        self._require_prompt()
        return menu.run_menu(spec, self.input, self.output, color=self.color_enabled)

    def run_menu_loop(self, spec: MenuSpec, action: Callable[[str, "Session"], None]) -> PromptFlow:
        """Dispatch menu selections until the user navigates out of the menu.

        BACK from an action returns to this menu; QUIT_ALL unwinds the session.
        Other handler exceptions propagate to the caller.
        """
        while True:
            choice = self.run_menu(spec)
            if choice.flow is not None:
                return choice.flow
            assert choice.key is not None
            item = next(item for item in spec.items if item.key == choice.key)
            self.print_section(
                f"{spec.title} / {item.label}", (item.description,) if item.description else ()
            )
            try:
                action(choice.key, self)
            # BACK returns to the owning menu; QUIT_ALL unwinds the session.
            except PromptInterruptError as interrupt:
                if interrupt.flow is PromptFlow.QUIT_ALL:
                    return interrupt.flow
                self.print_message("Action cancelled; returned to this menu.", Tone.MUTED)


def run_action(action: Callable[[], None]) -> int:
    """Return a shell status for a standalone action without hiding handler failures."""
    try:
        action()
    except PromptInterruptError:
        return CANCELLED_EXIT_CODE
    return 0

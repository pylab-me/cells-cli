"""Optional command application layer over the standalone presentation API."""

import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

from .banner import Banner, BannerPolicy, EntryMode
from .command import CommandSpec, build_command
from .errors import CANCELLED_EXIT_CODE, PromptInterruptError
from .menu import MenuItem, MenuSpec
from .parser import ParserExitError, build_parser
from .resolver import (
    DEFAULT_SOURCE_ORDER,
    ResolutionError,
    load_argument_sources,
    resolve_arguments,
    validate_source_order,
)
from .session import Session
from .style import ColorChoice, Tone


class App:
    def __init__(
        self,
        name: str,
        *,
        version: str = "",
        description: str = "",
        banner: Banner | None = None,
        banner_policy: BannerPolicy = BannerPolicy.AUTO,
        env_files: Sequence[str | Path] = (),
        config: Mapping[str, Any] | str | Path | None = None,
        source_order: tuple[str, ...] = DEFAULT_SOURCE_ORDER,
    ):
        self.name, self.version, self.description = name, version, description
        self.banner, self.banner_policy = banner, banner_policy
        self.env_files, self.config = tuple(env_files), config
        # @Human: Deployment precedence belongs to the application, not individual arguments.
        self._source_order = validate_source_order(source_order)
        self._commands: dict[str, CommandSpec] = {}

    @property
    def source_order(self) -> tuple[str, ...]:
        """Configured source precedence, from highest to lowest."""
        return self._source_order

    def command(self, name: str | None = None, *, description: str = ""):
        """Register one handler for both argv dispatch and interactive navigation."""

        def register(handler: Callable[..., Any]):
            key = name or handler.__name__.replace("_", "-")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*(?: [A-Za-z0-9][A-Za-z0-9_-]*)*", key):
                raise ValueError(f"invalid command name: {key}")
            if any(
                key == existing or key.startswith(existing + " ") or existing.startswith(key + " ")
                for existing in self._commands
            ):
                raise ValueError(f"duplicate or overlapping command: {key}")
            spec = build_command(key, description or (handler.__doc__ or "").strip(), handler)
            # Fail at declaration time if the menu cannot represent the command.
            MenuSpec(
                self.name,
                tuple(MenuItem(str(i), c, c) for i, c in enumerate((*self._commands, key), 1)),
            )
            self._commands[key] = spec
            return handler

        return register

    def _invoke_handler(
        self, command: CommandSpec, values: dict[str, Any], session: Session
    ) -> int:
        if command.takes_session:
            values["session"] = session
        # @Human: Handler exceptions are not parser failures; preserve application semantics.
        result = command.handler(**values)
        if result is None:
            return 0
        if type(result) is int:
            return result
        raise TypeError("command handler must return None or an integer exit code")

    def run(
        self,
        argv: Sequence[str] | None = None,
        *,
        session: Session | None = None,
        environ: Mapping[str, str] | None = None,
        error_output: TextIO | None = None,
        machine: bool = False,
    ) -> int:
        """Run one CLI entry; handler failures propagate to the caller."""
        argv = list(sys.argv[1:] if argv is None else argv)
        session = (
            session
            if session is not None
            else Session.stdio(banner=self.banner, banner_policy=self.banner_policy)
        )
        error_output = sys.stderr if error_output is None else error_output
        parser = build_parser(
            self.name,
            self.description,
            self.version,
            tuple(self._commands.values()),
            session.output,
            error_output,
        )
        try:
            values = vars(parser.parse_args(argv))
        except ParserExitError as exc:
            return exc.status
        active = values.pop("_active_parser")
        key = values.pop("_command", None)
        if "color" in values:
            session.color_choice = ColorChoice(values.pop("color"))
        if machine:
            session.color_choice = ColorChoice.NEVER
        if key is None and (
            active is not parser or not session.interactive or machine or not self._commands
        ):
            if active is parser and not machine:
                session.show_banner(mode=EntryMode.FALLBACK_HELP)
            active.print_help()
            return 0
        # @AI: Help and version must remain usable even with broken configuration files.
        try:
            sources = load_argument_sources(
                self.env_files, self.config, environ, source_order=self.source_order
            )
        except (OSError, ValueError) as exc:
            error_output.write(f"{self.name}: configuration error: {exc}\n")
            return 2
        if key is not None:
            try:
                # Machine output must not prompt even if its streams happen to be TTYs.
                resolved = resolve_arguments(
                    self._commands[key],
                    values,
                    sources,
                    session,
                    edit_existing=False,
                    allow_prompt=not machine,
                    source_order=self.source_order,
                )
            except ResolutionError as exc:
                error_output.write(f"{active.prog}: error: {exc}\n")
                return 2
            except PromptInterruptError:
                # Direct commands must not report an aborted operation as success.
                return CANCELLED_EXIT_CODE
            session.show_banner(mode=EntryMode.MACHINE if machine else EntryMode.DIRECT)
            try:
                return self._invoke_handler(self._commands[key], resolved, session)
            except PromptInterruptError:
                # Direct commands must not report an aborted operation as success.
                return CANCELLED_EXIT_CODE
        session.show_banner(mode=EntryMode.INTERACTIVE)
        menu = MenuSpec(
            self.name,
            tuple(
                MenuItem(str(i), c.name, c.name, c.description)
                for i, c in enumerate(self._commands.values(), 1)
            ),
            q_label="exit",
        )

        def action(key: str, current: Session):
            try:
                resolved = resolve_arguments(
                    self._commands[key],
                    {},
                    sources,
                    current,
                    edit_existing=True,
                    source_order=self.source_order,
                )
            except ResolutionError as exc:
                current.print_message(str(exc), Tone.BAD)
                return
            code = self._invoke_handler(self._commands[key], resolved, current)
            if code:
                current.print_message(f"Command exited with status {code}.", Tone.WARN)

        session.run_menu_loop(menu, action)
        return 0

"""Optional command application layer over the standalone presentation API."""

import asyncio
import inspect
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from .banner import Banner, BannerPolicy, EntryMode
from .command import CommandSpec, build_command
from .errors import CANCELLED_EXIT_CODE, PromptInterruptError, PromptUnavailableError
from .menu import MenuItem, MenuSpec
from .parser import ParserExitError, build_parser
from .resolver import (
    DEFAULT_SOURCE_ORDER,
    ArgumentSources,
    ResolutionError,
    load_argument_sources,
    resolve_arguments,
    validate_source_order,
)
from .session import Session
from .style import ColorChoice, Tone


@dataclass(slots=True)
class _Invocation:
    """Carry one parsed entry and its loaded argument sources."""

    command: CommandSpec | None
    values: dict[str, Any]
    sources: ArgumentSources
    prog: str


async def _await_result(result: Any) -> Any:
    """Adapt an awaitable to the coroutine interface required by Python 3.13 Runner."""
    # Runner.run in Python 3.13 requires a coroutine, not an arbitrary awaitable.
    return await result


def _exit_code(result: Any) -> int:
    """Validate the handler result and normalize None to successful exit."""
    if result is None:
        return 0
    if type(result) is int:
        return result
    raise TypeError("command handler must return None or an integer exit code")


class App:
    """Register commands and coordinate parsing, configuration, presentation and execution."""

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
        default_command: str | None = None,
    ):
        """Configure application identity and deployment sources without I/O.

        Args:
            name: Application name used in help and diagnostics.
            version: Version displayed by the version option.
            description: Application help text.
            banner: Optional application identity to render.
            banner_policy: Controls when the banner is shown.
            env_files: Explicit dotenv paths, in increasing precedence.
            config: Configuration mapping or TOML file path.
            source_order: Source precedence with CLI first and default last.
            default_command: Command dispatched when argv names none.
                Zero arguments run it directly instead of opening the
                menu (interactive) or printing help (piped). When it is
                the only registered command, its arguments live on the
                root parser: a single-purpose tool takes options and
                positionals without a subcommand token. Explicit
                subcommands keep working when several are registered.

        Raises:
            ValueError: The source order is invalid.
            TypeError: The source order is not a tuple.
        """
        self.name, self.version, self.description = name, version, description
        self.banner, self.banner_policy = banner, banner_policy
        self.env_files, self.config = tuple(env_files), config
        # @Human: Deployment precedence belongs to the application, not individual arguments.
        self._source_order = validate_source_order(source_order)
        # @Human: Entry shape is application policy too: whether a bare
        # invocation opens a menu or runs the one job the tool exists for.
        self.default_command = default_command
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

    def _call_handler(self, command: CommandSpec, values: dict[str, Any], session: Session) -> Any:
        """Inject the session when declared and invoke the original handler."""
        if command.takes_session:
            values["session"] = session
        # Handler exceptions are not parser failures; preserve application semantics.
        return command.handler(**values)

    def _prepare(
        self,
        argv: Sequence[str] | None,
        session: Session,
        environ: Mapping[str, str] | None,
        error_output: TextIO,
        *,
        machine: bool,
    ) -> _Invocation | int:
        """Parse argv and load enabled sources only for executable entries."""
        argv = list(sys.argv[1:] if argv is None else argv)
        if machine:
            session.color_choice = ColorChoice.NEVER
        if self.default_command is not None and self.default_command not in self._commands:
            raise ValueError(
                f"default_command {self.default_command!r} is not a registered command"
            )
        # Single-command shape: the default command's arguments move to
        # the root parser, so the tool reads as one command, not a menu
        # of one. With several commands the default only fills the bare
        # invocation; its options still sit behind its subcommand token.
        root_command = (
            self.default_command
            if self.default_command is not None and len(self._commands) == 1
            else None
        )
        parser = build_parser(
            self.name,
            self.description,
            self.version,
            tuple(self._commands.values()),
            session.output,
            error_output,
            root_command=root_command,
        )
        try:
            values = vars(parser.parse_args(argv))
        except ParserExitError as exc:
            return exc.status
        active = values.pop("_active_parser")
        key = values.pop("_command", None)
        if "color" in values:
            choice = ColorChoice(values.pop("color"))
            if not machine:
                session.color_choice = choice
        if key is None and self.default_command is not None and active is parser:
            key = self.default_command
        if key is None and (active is not parser or not session.interactive or not self._commands):
            if active is parser and not machine:
                session.show_banner(mode=EntryMode.FALLBACK_HELP)
            active.print_help()
            return 0
        # Help and version remain usable even with broken configuration files.
        try:
            sources = load_argument_sources(
                self.env_files, self.config, environ, source_order=self.source_order
            )
        except (OSError, ValueError) as exc:
            error_output.write(f"{self.name}: configuration error: {exc}\n")
            return 2
        return _Invocation(self._commands.get(key), values, sources, active.prog)

    def _resolve_direct(
        self, invocation: _Invocation, session: Session, error_output: TextIO, *, machine: bool
    ) -> dict[str, Any] | int:
        """Resolve direct command values or return a user-facing failure status."""
        assert invocation.command is not None
        try:
            resolved = resolve_arguments(
                invocation.command,
                invocation.values,
                invocation.sources,
                session,
                edit_existing=False,
                source_order=self.source_order,
            )
        except ResolutionError as exc:
            error_output.write(f"{invocation.prog}: error: {exc}\n")
            return 2
        except PromptInterruptError:
            return CANCELLED_EXIT_CODE
        session.show_banner(mode=EntryMode.MACHINE if machine else EntryMode.DIRECT)
        return resolved

    def run(
        self,
        argv: Sequence[str] | None = None,
        *,
        session: Session | None = None,
        environ: Mapping[str, str] | None = None,
        error_output: TextIO | None = None,
        machine: bool = False,
    ) -> int:
        """Run sync or async commands at a CLI-owned entry point.

        Args:
            argv: Arguments excluding the executable; None uses process argv.
            session: Optional presentation session with caller-provided streams.
            environ: Environment mapping; None uses the process environment.
            error_output: Diagnostic stream; None uses stderr.
            machine: Disable Session prompts, banners and library color.

        Returns:
            The handler's exit status, 0 for success, 2 for input errors,
            or 130 for direct command cancellation.

        Raises:
            RuntimeError: An event loop is already running in this thread.

        Handler failures and external cancellation propagate.
        """
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("App.run() cannot run inside an event loop; await App.run_async()")
        session = (
            session
            if session is not None
            else Session.stdio(banner=self.banner, banner_policy=self.banner_policy)
        )
        error_output = sys.stderr if error_output is None else error_output
        # @AI: One lazy Runner owns the entire CLI visit. Sync handlers remain on the
        # calling thread outside the event loop; async menu actions reuse one loop.
        with ExitStack() as stack, session.without_prompts() if machine else nullcontext():
            runner: asyncio.Runner | None = None
            invocation = self._prepare(argv, session, environ, error_output, machine=machine)
            if isinstance(invocation, int):
                return invocation

            def invoke(command: CommandSpec, values: dict[str, Any]) -> int:
                nonlocal runner
                result = self._call_handler(command, values, session)
                if inspect.isawaitable(result):
                    if runner is None:
                        runner = stack.enter_context(asyncio.Runner())
                    result = runner.run(_await_result(result))
                return _exit_code(result)

            if invocation.command is not None:
                resolved = self._resolve_direct(invocation, session, error_output, machine=machine)
                if isinstance(resolved, int):
                    return resolved
                try:
                    return invoke(invocation.command, resolved)
                except PromptInterruptError:
                    return CANCELLED_EXIT_CODE
                except PromptUnavailableError as exc:
                    error_output.write(f"{invocation.prog}: error: {exc}\n")
                    return 2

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
                        invocation.sources,
                        current,
                        edit_existing=True,
                        source_order=self.source_order,
                    )
                except ResolutionError as exc:
                    current.print_message(str(exc), Tone.BAD)
                    return
                code = invoke(self._commands[key], resolved)
                if code:
                    current.print_message(f"Command exited with status {code}.", Tone.WARN)

            session.run_menu_loop(menu, action)
            return 0

    async def run_async(
        self,
        argv: Sequence[str] | None = None,
        *,
        session: Session | None = None,
        environ: Mapping[str, str] | None = None,
        error_output: TextIO | None = None,
        machine: bool = True,
    ) -> int:
        """Run a noninteractive command in the caller's existing event loop.

        Accepts the same arguments and returns the same status as run, with
        machine output enabled by default. Never creates or closes the host
        loop. Session prompts are disabled even when machine is False.
        Synchronous handlers and configuration reads remain blocking.
        Handler failures and cancellation propagate.
        """
        session = (
            session
            if session is not None
            else Session.stdio(banner=self.banner, banner_policy=self.banner_policy)
        )
        error_output = sys.stderr if error_output is None else error_output
        # @AI: Never move terminal reads to an uncancellable worker thread or block
        # a host loop on an interactive menu. The caller owns the loop and its tasks.
        with session.without_prompts():
            invocation = self._prepare(argv, session, environ, error_output, machine=machine)
            if isinstance(invocation, int):
                return invocation
            assert invocation.command is not None
            resolved = self._resolve_direct(invocation, session, error_output, machine=machine)
            if isinstance(resolved, int):
                return resolved
            try:
                result = self._call_handler(invocation.command, resolved, session)
                if inspect.isawaitable(result):
                    result = await result
                return _exit_code(result)
            except PromptInterruptError:
                return CANCELLED_EXIT_CODE
            except PromptUnavailableError as exc:
                error_output.write(f"{invocation.prog}: error: {exc}\n")
                return 2

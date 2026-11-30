"""Optional command application layer over the standalone presentation API."""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
import os
import re
import sys
import tomllib
from typing import Any, TextIO
from .banner import Banner, BannerPolicy, EntryMode
from .command import CommandSpec, MISSING, build_command
from .env import parse_env_file
from .errors import PromptInterruptError
from .menu import MenuItem, MenuSpec
from .parser import ParserExitError, build_parser
from .prompt import read_line
from .session import Session
from .style import ColorChoice, Tone


class ResolutionError(ValueError):
    """Invalid or missing user-facing parameter, not an application failure."""


def _lookup(mapping: Mapping[str, Any], path: str):
    value: Any = mapping
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return MISSING
        value = value[part]
    return value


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
    ):
        self.name, self.version, self.description = name, version, description
        self.banner, self.banner_policy = banner, banner_policy
        self.env_files, self.config = tuple(env_files), config
        self._commands: dict[str, CommandSpec] = {}

    def command(self, name: str | None = None, *, description: str = ""):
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

    def _sources(self, environ: Mapping[str, str] | None):
        dotenv = {}
        for path in self.env_files:
            # Explicit file order; later files override earlier files.
            dotenv.update(parse_env_file(path, strict=True))
        config = self.config
        if isinstance(config, (str, Path)):
            with Path(config).open("rb") as file:
                config = tomllib.load(file)
        return (
            dict(os.environ if environ is None else environ),
            dotenv,
            {} if config is None else config,
        )

    def _resolve(
        self,
        command: CommandSpec,
        supplied: Mapping[str, Any],
        sources,
        session: Session,
        *,
        menu: bool,
        allow_prompt: bool = True,
    ):
        env, dotenv, config = sources
        result = {}
        for spec in command.arguments:
            a = spec.argument
            raw, source = MISSING, "missing"
            if spec.name in supplied:
                raw, source = supplied[spec.name], "CLI"
            elif a.env is not None and a.env in env:
                raw, source = env[a.env], "environment"
            elif a.env is not None and a.env in dotenv:
                raw, source = dotenv[a.env], "env file"
            elif a.config is not None and (candidate := _lookup(config, a.config)) is not MISSING:
                raw, source = candidate, "config"
            elif a.default is not MISSING:
                raw, source = a.default, "default"
            value = MISSING
            if raw is not MISSING:
                try:
                    value = spec.convert(raw)
                except (TypeError, ValueError) as exc:
                    # @AI: Never fall back past invalid higher-priority configuration.
                    raise ResolutionError(f"{spec.flag} ({source}): {exc}") from exc
            if allow_prompt and a.prompt and session.interactive and (value is MISSING or menu):
                # Do not round-trip typed defaults through a display string.
                label = spec.label
                if a.choices:
                    label += " (" + "/".join(map(str, a.choices)) + ")"
                suffix = "" if value is MISSING else f" [{value}]"
                while True:
                    text = read_line(session.input, session.output, f"{label}{suffix}: ")
                    if not text and value is not MISSING:
                        break
                    try:
                        if not text:
                            raise ValueError("a value is required")
                        value = spec.convert(text)
                        break
                    except (ValueError, TypeError) as exc:
                        session.print_message(
                            f"Invalid value: {exc}. Try again, or type q to cancel.", Tone.WARN
                        )
            if value is MISSING:
                raise ResolutionError(
                    f"missing required argument {spec.name if a.positional else spec.flag}"
                )
            result[spec.name] = value
        return result

    def _invoke(self, command: CommandSpec, values: dict[str, Any], session: Session) -> int:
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
        try:
            sources = self._sources(environ)
        except (OSError, ValueError) as exc:
            error_output.write(f"{self.name}: configuration error: {exc}\n")
            return 2
        if key is not None:
            try:
                # Machine output must not prompt even if its streams happen to be TTYs.
                resolved = self._resolve(
                    self._commands[key],
                    values,
                    sources,
                    session,
                    menu=False,
                    allow_prompt=not machine,
                )
            except ResolutionError as exc:
                error_output.write(f"{active.prog}: error: {exc}\n")
                return 2
            except PromptInterruptError:
                return 0
            session.show_banner(mode=EntryMode.MACHINE if machine else EntryMode.DIRECT)
            try:
                return self._invoke(self._commands[key], resolved, session)
            except PromptInterruptError:
                return 0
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
                resolved = self._resolve(self._commands[key], {}, sources, current, menu=True)
            except ResolutionError as exc:
                current.print_message(str(exc), Tone.BAD)
                return
            code = self._invoke(self._commands[key], resolved, current)
            if code:
                current.print_message(f"Command exited with status {code}.", Tone.WARN)

        session.run_submenu(menu, action)
        return 0

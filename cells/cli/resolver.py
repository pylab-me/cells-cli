"""Resolve command values from explicit configuration and optional interactive input."""

import os
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .command import MISSING, ArgumentSpec, CommandSpec
from .env import parse_env_file
from .prompt import read_prompt_input
from .session import Session
from .style import Tone


class ResolutionError(ValueError):
    """Invalid or missing user-facing parameter, not an application failure."""


@dataclass(frozen=True, slots=True)
class ArgumentSources:
    environment: Mapping[str, str]
    dotenv: Mapping[str, str]
    config: Mapping[str, Any]


def load_argument_sources(
    env_files: Sequence[str | Path],
    config: Mapping[str, Any] | str | Path | None,
    environ: Mapping[str, str] | None,
) -> ArgumentSources:
    """Read only configured sources; do not change the process environment."""
    dotenv = {}
    for path in env_files:
        # Later explicitly listed files win; filesystem discovery is opt-in elsewhere.
        dotenv.update(parse_env_file(path, strict=True))
    if isinstance(config, (str, Path)):
        with Path(config).open("rb") as file:
            config = tomllib.load(file)
    return ArgumentSources(
        dict(os.environ if environ is None else environ),
        dotenv,
        {} if config is None else config,
    )


def _lookup_config(mapping: Mapping[str, Any], path: str) -> Any:
    value: Any = mapping
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return MISSING
        value = value[part]
    return value


def _select_source(
    spec: ArgumentSpec, supplied: Mapping[str, Any], sources: ArgumentSources
) -> tuple[Any, str]:
    argument = spec.argument
    # Membership rather than truthiness preserves explicit empty, false and zero values.
    if spec.name in supplied:
        return supplied[spec.name], "CLI"
    if argument.env is not None and argument.env in sources.environment:
        return sources.environment[argument.env], "environment"
    if argument.env is not None and argument.env in sources.dotenv:
        return sources.dotenv[argument.env], "env file"
    if argument.config is not None:
        candidate = _lookup_config(sources.config, argument.config)
        if candidate is not MISSING:
            return candidate, "config"
    if argument.default is not MISSING:
        return argument.default, "default"
    return MISSING, "missing"


def _prompt_argument(spec: ArgumentSpec, value: Any, session: Session) -> Any:
    label = spec.label
    if spec.argument.choices:
        label += " (" + "/".join(map(str, spec.argument.choices)) + ")"
    suffix = "" if value is MISSING else f" [{value}]"
    while True:
        text = read_prompt_input(session.input, session.output, f"{label}{suffix}: ")
        # @AI: Enter preserves the validated typed value; converting its display text
        # again could fail for custom converters or lose information.
        if not text and value is not MISSING:
            return value
        try:
            if not text:
                raise ValueError("a value is required")
            return spec.convert(text)
        except (ValueError, TypeError) as exc:
            session.print_message(
                f"Invalid value: {exc}. Try again, or type q to cancel.", Tone.WARN
            )


def resolve_arguments(
    command: CommandSpec,
    supplied: Mapping[str, Any],
    sources: ArgumentSources,
    session: Session,
    *,
    edit_existing: bool,
    allow_prompt: bool = True,
) -> dict[str, Any]:
    """Resolve and validate all arguments before the application invokes a handler."""
    result = {}
    for spec in command.arguments:
        raw, source = _select_source(spec, supplied, sources)
        value = MISSING
        if raw is not MISSING:
            try:
                value = spec.convert(raw)
            except (TypeError, ValueError) as exc:
                # @AI: Invalid higher-priority configuration cannot silently fall through.
                raise ResolutionError(f"{spec.flag} ({source}): {exc}") from exc
        if (
            allow_prompt
            and spec.argument.prompt
            and session.interactive
            and (value is MISSING or edit_existing)
        ):
            value = _prompt_argument(spec, value, session)
        if value is MISSING:
            raise ResolutionError(
                f"missing required argument {spec.name if spec.argument.positional else spec.flag}"
            )
        result[spec.name] = value
    return result

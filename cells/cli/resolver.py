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


DEFAULT_SOURCE_ORDER = ("cli", "env", "dotenv", "config", "default")


def validate_source_order(source_order: tuple[str, ...]) -> tuple[str, ...]:
    """Validate an application-level source order; intermediate sources are optional."""
    if not isinstance(source_order, tuple):
        raise TypeError("source_order must be a tuple")
    if len(source_order) < 2 or source_order[0] != "cli" or source_order[-1] != "default":
        raise ValueError("source_order must start with cli and end with default")
    if any(source not in DEFAULT_SOURCE_ORDER for source in source_order):
        raise ValueError("source_order contains an unknown source")
    if len(set(source_order)) != len(source_order):
        raise ValueError("source_order contains duplicate sources")
    return source_order


class ResolutionError(ValueError):
    """Invalid or missing user-facing parameter, not an application failure."""


@dataclass(frozen=True, slots=True)
class ArgumentSources:
    """Hold the environment, dotenv and configuration mappings for one entry."""

    environment: Mapping[str, str]
    dotenv: Mapping[str, str]
    config: Mapping[str, Any]


def load_argument_sources(
    env_files: Sequence[str | Path],
    config: Mapping[str, Any] | str | Path | None,
    environ: Mapping[str, str] | None,
    *,
    source_order: tuple[str, ...] = DEFAULT_SOURCE_ORDER,
) -> ArgumentSources:
    """Read enabled sources without changing the process environment."""
    dotenv = {}
    # @AI: Excluding a source disables its I/O, not merely its precedence.
    if "dotenv" in source_order:
        for path in env_files:
            # Later explicitly listed files win; filesystem discovery is opt-in elsewhere.
            dotenv.update(parse_env_file(path, strict=True))
    if "config" not in source_order:
        config = None
    elif isinstance(config, (str, Path)):
        with Path(config).open("rb") as file:
            config = tomllib.load(file)
    return ArgumentSources(
        dict(os.environ if environ is None else environ) if "env" in source_order else {},
        dotenv,
        {} if config is None else config,
    )


def _lookup_config(mapping: Mapping[str, Any], path: str) -> Any:
    """Look up a dotted configuration key, preserving the missing-value sentinel."""
    value: Any = mapping
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return MISSING
        value = value[part]
    return value


def _select_source(
    spec: ArgumentSpec,
    supplied: Mapping[str, Any],
    sources: ArgumentSources,
    source_order: tuple[str, ...],
) -> tuple[Any, str]:
    """Select the first present value according to the application's precedence."""
    argument = spec.argument
    # Explicit argv and declared defaults are fixed boundaries, not policy choices.
    if spec.name in supplied:
        return supplied[spec.name], "CLI"
    for source in source_order[1:-1]:
        # Membership rather than truthiness preserves explicit empty, false and zero values.
        if source == "env" and argument.env is not None and argument.env in sources.environment:
            return sources.environment[argument.env], "environment"
        if source == "dotenv" and argument.env is not None and argument.env in sources.dotenv:
            return sources.dotenv[argument.env], "env file"
        if source == "config" and argument.config is not None:
            candidate = _lookup_config(sources.config, argument.config)
            if candidate is not MISSING:
                return candidate, "config"
    if argument.default is not MISSING:
        return argument.default, "default"
    return MISSING, "missing"


def _prompt_argument(spec: ArgumentSpec, value: Any, session: Session) -> Any:
    """Read and validate an editable argument, preserving typed defaults on Enter."""
    label = spec.label
    if spec.argument.choices:
        label += " (" + "/".join(map(str, spec.argument.choices)) + ")"
    if spec.is_collection:
        # [] is the explicit empty collection; Enter keeps the current value,
        # so empty text alone cannot mean both. A lone "-" could be a real
        # element (e.g. a filename), [] cannot be mistaken for one element
        # in comma-separated input.
        label += " (comma-separated, [] = empty)"
    suffix = "" if value is MISSING else f" [{spec.display(value)}]"
    while True:
        text = read_prompt_input(session.input, session.output, f"{label}{suffix}: ")
        # @AI: Enter preserves the validated typed value; converting its display text
        # again could fail for custom converters or lose information.
        if not text and value is not MISSING:
            return value
        try:
            if not text:
                raise ValueError("a value is required")
            if spec.is_collection and text == "[]":
                return spec.convert([])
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
    source_order: tuple[str, ...] = DEFAULT_SOURCE_ORDER,
) -> dict[str, Any]:
    """Resolve and validate all arguments before invoking the handler.

    Select the first present source, convert and validate once, then prompt
    for missing or editable values when permitted. A failed conversion of
    the winning source raises ResolutionError rather than falling through.
    PromptInterruptError propagates to the navigation owner.
    """
    result = {}
    for spec in command.arguments:
        raw, source = _select_source(spec, supplied, sources, source_order)
        value = MISSING
        if raw is not MISSING:
            try:
                value = spec.convert(raw)
            except (TypeError, ValueError) as exc:
                # @AI: Invalid higher-priority configuration cannot silently fall through.
                raise ResolutionError(f"{spec.cli_name} ({source}): {exc}") from exc
        if (
            allow_prompt
            and spec.argument.prompt
            and session.interactive
            and (value is MISSING or edit_existing)
        ):
            value = _prompt_argument(spec, value, session)
        if value is MISSING:
            raise ResolutionError(f"missing required argument {spec.cli_name}")
        result[spec.name] = value
    return result

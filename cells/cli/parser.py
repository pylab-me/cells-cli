"""Argparse adapter. Missing values are kept missing for the resolver."""

import argparse
from collections.abc import Sequence
from functools import partial
from typing import TextIO

from .command import MISSING, CommandSpec


class ParserExitError(Exception):
    """Carry an argparse exit status without terminating the embedding process."""

    def __init__(self, status: int):
        """Store the exit status requested by argparse."""
        self.status = status


class VersionAction(argparse.Action):
    """Write version text to the parser's configured output stream."""

    def __init__(self, option_strings, dest, *, version, **kwargs):
        """Configure a zero-argument action that prints the version."""
        super().__init__(option_strings, dest, nargs=0, **kwargs)
        self.version = version

    def __call__(self, parser, namespace, values, option_string=None):
        """Print the configured version and request successful parser exit."""
        parser.output.write(self.version + "\n")
        parser.exit()


class CollectionAction(argparse.Action):
    """Collect one nargs="+" occurrence; repeated flags are an input error.

    @AI: One input shape only -- values accumulate within a single flag
    occurrence (--formats csv parquet), never across repeated flags, so the
    winning value is never ambiguous.
    """

    def __call__(self, parser, namespace, values, option_string=None):
        """Store the collected values, rejecting a second flag occurrence."""
        if hasattr(namespace, self.dest):
            parser.error(f"argument {option_string}: may only be given once")
        setattr(namespace, self.dest, list(values))


class Parser(argparse.ArgumentParser):
    """Adapt argparse to explicit streams and application-owned exit handling."""

    def __init__(self, *args, output: TextIO, error_output: TextIO, **kwargs):
        """Bind parser output streams and disable abbreviated option matching."""
        self.output, self.error_output = output, error_output
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def print_help(self, file=None):
        """Write help to the configured output unless a stream is supplied."""
        super().print_help(self.output if file is None else file)

    def print_usage(self, file=None):
        """Write usage to the configured output unless a stream is supplied."""
        super().print_usage(self.output if file is None else file)

    def _print_message(self, message, file=None):
        """Write argparse messages to the selected stream without global output."""
        if message:
            (self.output if file is None else file).write(message)

    def exit(self, status=0, message=None):
        """Raise a parser exit signal after writing any diagnostic message."""
        # Keep argparse from terminating an embedding process; App owns exit status.
        if message:
            (self.error_output if status else self.output).write(message)
        raise ParserExitError(status)

    def error(self, message):
        """Report usage and an input error with exit status 2."""
        self.print_usage(self.error_output)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _add_arguments(parser: Parser, command: CommandSpec) -> None:
    """Add one command's arguments to a parser, preserving absence."""
    for spec in command.arguments:
        a = spec.argument
        details = [a.help] if a.help else []
        if spec.is_collection:
            details.append("multiple values; comma-separated in env/config/prompt")
        if a.env:
            details.append(f"env: {a.env}")
        if a.config:
            details.append(f"config: {a.config}")
        if a.default is not MISSING:
            details.append(f"default: {spec.display(a.default)}")
        if a.choices:
            details.append("choices: " + ", ".join(map(str, a.choices)))
        # @AI: Preserve absence so lower-priority configuration remains visible.
        kwargs = {"default": argparse.SUPPRESS, "help": "; ".join(details)}
        if a.positional:
            if spec.is_collection:
                # nargs="*" + SUPPRESS keeps absence visible to the resolver,
                # so env/config/default/prompt still apply and a required
                # collection is enforced there; argv presence means >= 1 value.
                kwargs["metavar"] = spec.name.upper()
                parser.add_argument(spec.name, nargs="*", **kwargs)
            else:
                parser.add_argument(spec.name, nargs="?", **kwargs)
        else:
            flags = [spec.cli_name] + ([a.short] if a.short else [])
            if spec.is_collection:
                kwargs["action"] = CollectionAction
                kwargs["nargs"] = "+"
                kwargs["metavar"] = spec.name.upper()
            elif spec.annotation is bool:
                kwargs["action"] = argparse.BooleanOptionalAction
            parser.add_argument(*flags, dest=spec.name, **kwargs)


def build_parser(
    name: str,
    description: str,
    version: str,
    commands: Sequence[CommandSpec],
    output: TextIO,
    error_output: TextIO,
    root_command: str | None = None,
) -> Parser:
    """Build an argparse command tree while preserving absent argument values.

    With ``root_command`` naming the only command, no subparsers are
    created: the command's arguments live on the root parser, so a
    single-purpose tool takes its options and positionals directly
    (``backup /data --keep 3``) and zero arguments dispatch to
    that command.
    """
    factory = partial(Parser, output=output, error_output=error_output)
    root = factory(prog=name, description=description)
    root.add_argument(
        "--version",
        action=VersionAction,
        version=version or name,
        help="show program version and exit",
    )
    root.add_argument("--color", choices=("auto", "always", "never"), default=argparse.SUPPRESS)
    root.set_defaults(_active_parser=root)
    if root_command is not None:
        command = next(c for c in commands if c.name == root_command)
        # Root-owned flags keep their meaning; a command argument may not
        # shadow them, or dispatch would depend on argparse internals.
        for spec in command.arguments:
            if spec.cli_name in ("--version", "--color") or spec.name == "color":
                raise ValueError(
                    f"root command argument {spec.cli_name} collides with the "
                    "application-level option of the same name"
                )
        root.set_defaults(_command=command.name)
        _add_arguments(root, command)
        return root
    groups = {(): root}
    subparsers = {}
    for command in commands:
        parent = ()
        parts = command.name.split()
        for i, part in enumerate(parts, 1):
            path = tuple(parts[:i])
            if path not in groups:
                if parent not in subparsers:
                    subparsers[parent] = groups[parent].add_subparsers(
                        parser_class=factory, metavar="COMMAND"
                    )
                leaf = i == len(parts)
                child = subparsers[parent].add_parser(
                    part,
                    help=command.description if leaf else f"{part} commands",
                    description=command.description if leaf else None,
                )
                child.set_defaults(_active_parser=child)
                groups[path] = child
            parent = path
        parser = groups[parent]
        parser.set_defaults(_command=command.name)
        _add_arguments(parser, command)
    return root

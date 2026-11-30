"""The single source of truth for CLI arguments, prompts and help."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum
from typing import Annotated, Any, get_args, get_origin, get_type_hints

from .converters import parse_bool
from .session import Session


class _Missing(Enum):
    """Distinguish an absent declaration from explicit values including None."""

    VALUE = "missing"


MISSING = _Missing.VALUE


@dataclass(frozen=True, slots=True)
class Argument:
    """Declare an argument's sources, conversion, validation and prompt settings."""

    default: Any = MISSING
    help: str = ""
    short: str | None = None
    positional: bool = False
    env: str | None = None
    config: str | None = None
    parse: Callable[[Any], Any] | None = None
    validate: Callable[[Any], None] | None = None
    prompt: bool = True
    label: str | None = None
    choices: tuple[Any, ...] = ()


@dataclass(frozen=True, slots=True)
class ArgumentSpec:
    """Bind a handler parameter to its argument declaration and CLI spelling."""

    name: str
    annotation: Any
    argument: Argument

    @property
    def cli_name(self) -> str:
        """Return the positional name or long option spelling used in CLI diagnostics."""
        return self.name if self.argument.positional else "--" + self.name.replace("_", "-")

    @property
    def label(self) -> str:
        """Return the explicit prompt label or derive one from the parameter name."""
        return self.argument.label or self.name.replace("_", " ").capitalize()

    def convert(self, raw: Any) -> Any:
        """Apply the same conversion and validation to every parameter source.

        Explicit converters take priority over built-in scalar conversion.
        Choices and custom validation operate on the converted value.
        Conversion and validation failures propagate to the caller.
        """
        parser = self.argument.parse
        if parser is not None:
            value = parser(raw)
        elif self.annotation is bool:
            value = parse_bool(raw)
        elif self.annotation is int:
            if isinstance(raw, bool) or not isinstance(raw, (str, int)):
                raise ValueError("expected an integer")
            value = int(raw)
        elif self.annotation is float:
            if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
                raise ValueError("expected a number")
            value = float(raw)
        elif self.annotation is str:
            if not isinstance(raw, str):
                raise ValueError("expected text")
            value = raw
        else:
            value = self.annotation(raw)
        if self.argument.choices and value not in self.argument.choices:
            raise ValueError("expected one of: " + ", ".join(map(str, self.argument.choices)))
        if self.argument.validate is not None:
            self.argument.validate(value)
        return value


@dataclass(frozen=True, slots=True)
class CommandSpec:
    """Describe a registered handler and its resolved parameter declarations."""

    name: str
    description: str
    handler: Callable[..., Any]
    arguments: tuple[ArgumentSpec, ...]
    takes_session: bool = False


def build_command(name: str, description: str, handler: Callable[..., Any]) -> CommandSpec:
    """Inspect a handler once to build its command specification and validate declarations."""
    # Resolve annotations once at registration; parser and prompt share this declaration.
    hints = get_type_hints(handler, include_extras=True)
    args = []
    takes_session = False
    for param in inspect.signature(handler).parameters.values():
        if param.kind not in (param.POSITIONAL_OR_KEYWORD, param.KEYWORD_ONLY):
            raise TypeError("command parameters must accept keyword arguments")
        annotation = hints.get(param.name, str)
        if param.name == "session" and annotation is Session:
            takes_session = True
            continue
        if param.name.startswith("_"):
            raise ValueError("command parameter names may not start with underscore")
        default = param.default
        if get_origin(annotation) is Annotated:
            annotation, *metadata = get_args(annotation)
            specs = [item for item in metadata if isinstance(item, Argument)]
            if len(specs) != 1 or isinstance(default, Argument):
                raise TypeError("use exactly one Argument declaration")
            argument = specs[0]
            if default is not inspect.Parameter.empty:
                if argument.default is not MISSING:
                    raise TypeError("default declared twice")
                argument = replace(argument, default=default)
        else:
            argument = (
                default
                if isinstance(default, Argument)
                else Argument(default=MISSING if default is inspect.Parameter.empty else default)
            )
        if argument.parse is None and annotation not in (str, int, float, bool):
            raise TypeError(f"{param.name}: supply an explicit converter for this annotation")
        if argument.short is not None and (
            argument.positional
            or len(argument.short) != 2
            or not argument.short.startswith("-")
            or argument.short == "--"
        ):
            raise ValueError(f"{param.name}: invalid short option")
        if argument.positional and annotation is bool:
            raise ValueError("boolean positional arguments are not supported")
        if param.name in ("help", "version", "color"):
            raise ValueError(f"{param.name}: reserved application option")
        args.append(ArgumentSpec(param.name, annotation, argument))
    return CommandSpec(name, description, handler, tuple(args), takes_session)

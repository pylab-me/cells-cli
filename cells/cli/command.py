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


_SCALAR_ANNOTATIONS = (str, int, float, bool)
_COLLECTION_ORIGINS = (list, tuple)
_UNSUPPORTED_ORIGINS = (set, frozenset, dict)


def _collection_parts(name: str, annotation: Any) -> tuple[type, Any] | None:
    """Return (container, element) for list[X]/tuple[X, ...], else None for scalars.

    Raises:
        TypeError: The annotation is a malformed or unsupported collection shape.
    """
    origin = get_origin(annotation)
    if annotation in _COLLECTION_ORIGINS or origin in _COLLECTION_ORIGINS:
        container = annotation if origin is None else origin
        args = get_args(annotation)
        if container is list:
            if len(args) != 1:
                raise TypeError(f"{name}: list arguments require an element type, e.g. list[str]")
            element = args[0]
        else:
            if len(args) != 2 or args[1] is not Ellipsis:
                raise TypeError(
                    f"{name}: tuple arguments require tuple[X, ...] with one element type"
                )
            element = args[0]
        if get_origin(element) is Annotated:
            element = get_args(element)[0]
        # @AI: One level only; nested collections have no CLI/env spelling here.
        if element in _COLLECTION_ORIGINS + _UNSUPPORTED_ORIGINS or get_origin(element) in (
            _COLLECTION_ORIGINS + _UNSUPPORTED_ORIGINS
        ):
            raise TypeError(f"{name}: nested collection element types are not supported")
        return container, element
    if annotation in _UNSUPPORTED_ORIGINS or origin in _UNSUPPORTED_ORIGINS:
        raise TypeError(
            f"{name}: set/dict arguments are not supported; use list[X] or tuple[X, ...]"
        )
    return None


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

    @property
    def collection(self) -> tuple[type, Any] | None:
        """Return (container, element annotation) for collection arguments, else None."""
        return _collection_parts(self.name, self.annotation)

    @property
    def is_collection(self) -> bool:
        """Whether this argument collects multiple values into list/tuple."""
        return self.collection is not None

    def display(self, value: Any) -> str:
        """Render a resolved value for help/prompt suffixes; [] means empty collection."""
        if self.is_collection:
            items = list(value)
            return ", ".join(map(str, items)) if items else "[]"
        return str(value)

    def _convert_element(self, raw: Any, annotation: Any) -> Any:
        """Convert one scalar element; explicit converters take priority."""
        parser = self.argument.parse
        if parser is not None:
            return parser(raw)
        if annotation is bool:
            return parse_bool(raw)
        if annotation is int:
            if isinstance(raw, bool) or not isinstance(raw, (str, int)):
                raise ValueError("expected an integer")
            return int(raw)
        if annotation is float:
            if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
                raise ValueError("expected a number")
            return float(raw)
        if annotation is str:
            if not isinstance(raw, str):
                raise ValueError("expected text")
            return raw
        return annotation(raw)

    def _check_choices(self, value: Any, raw: Any) -> None:
        """Validate one converted value/element against declared choices."""
        if self.argument.choices and value not in self.argument.choices:
            raise ValueError(
                f"{self.cli_name}: invalid element {raw!r}: expected one of: "
                + ", ".join(map(str, self.argument.choices))
            )

    def convert(self, raw: Any) -> Any:
        """Apply the same conversion and validation to every parameter source.

        Collections accept a native list/tuple (CLI argv, config, default;
        elements are already split and never comma-split again) or one
        comma-separated string (env, dotenv, config/default text, prompt;
        segments are stripped, empty segments dropped, "" is the empty
        collection). Element conversion and choices apply per element;
        validate= receives the whole collection. Scalar behavior is unchanged.
        """
        parts = self.collection
        if parts is None:
            value = self._convert_element(raw, self.annotation)
            self._check_choices(value, raw)
            if self.argument.validate is not None:
                self.argument.validate(value)
            return value
        container, element = parts
        if isinstance(raw, str):
            items: list[Any] = [part.strip() for part in raw.split(",") if part.strip()]
        elif isinstance(raw, (list, tuple)):
            items = list(raw)
        else:
            raise ValueError(
                f"{self.cli_name}: expected a collection or comma-separated text, "
                f"got {type(raw).__name__}"
            )
        converted = []
        for item in items:
            try:
                value = self._convert_element(item, element)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{self.cli_name}: invalid element {item!r}: {exc}") from exc
            self._check_choices(value, item)
            converted.append(value)
        result = converted if container is list else tuple(converted)
        if self.argument.validate is not None:
            self.argument.validate(result)
        return result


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
        parts = _collection_parts(param.name, annotation)
        element = parts[1] if parts is not None else annotation
        if argument.parse is None and element not in _SCALAR_ANNOTATIONS:
            raise TypeError(f"{param.name}: supply an explicit converter for this annotation")
        if argument.short is not None and (
            argument.positional
            or len(argument.short) != 2
            or not argument.short.startswith("-")
            or argument.short == "--"
        ):
            raise ValueError(f"{param.name}: invalid short option")
        if argument.positional and element is bool:
            raise ValueError("boolean positional arguments are not supported")
        if param.name in ("help", "version", "color"):
            raise ValueError(f"{param.name}: reserved application option")
        args.append(ArgumentSpec(param.name, annotation, argument))
    for index, spec in enumerate(args):
        # @AI: A variadic positional greedily consumes the rest of argv, so it
        # can only be the final declared argument.
        if spec.argument.positional and spec.is_collection and index != len(args) - 1:
            raise ValueError(f"{spec.name}: a collection positional must be the last argument")
    return CommandSpec(name, description, handler, tuple(args), takes_session)

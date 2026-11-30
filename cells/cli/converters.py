"""Reusable parameter converters; independent of argparse and presentation."""

import re
from decimal import ROUND_HALF_EVEN, Decimal, localcontext


TRUTHY_VALUES = frozenset({"1", "true", "yes", "on", "y", "t", "enabled"})
FALSY_VALUES = frozenset({"0", "false", "no", "off", "n", "f", "disabled"})
_HUMAN_INT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGTP]I?)?", re.IGNORECASE | re.ASCII)
_UNITS = {
    "": 1,
    **{s: 1000**i for i, s in enumerate("KMGTP", 1)},
    **{s + "I": 1024**i for i, s in enumerate("KMGTP", 1)},
}


def parse_bool(value: str | bool | int) -> bool:
    """Parse recognized boolean tokens, raising ValueError for unknown values."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (str, int)):
        normalized = str(value).strip().lower()
        if normalized in TRUTHY_VALUES:
            return True
        if normalized in FALSY_VALUES:
            return False
    raise ValueError("expected a boolean (true/false, yes/no, on/off, 1/0)")


def parse_human_int(value: str | int | float) -> int:
    """Decimal K/M/G/T/P, binary Ki/Mi/Gi/Ti/Pi; truncate toward zero."""
    # bool subclasses int, but a boolean is not a quantity.
    if isinstance(value, bool):
        raise ValueError("boolean is not an integer quantity")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        try:
            return int(value)
        except (OverflowError, ValueError) as exc:
            raise ValueError("expected a finite quantity") from exc
    if not isinstance(value, str) or not (match := _HUMAN_INT_RE.fullmatch(value.strip())):
        raise ValueError("invalid integer quantity")
    number, suffix = match.groups()
    # @AI: Exact integer arithmetic; float and Decimal context rounding would lose large digits.
    whole, _, fraction = number.partition(".")
    return int(whole + fraction) * _UNITS[(suffix or "").upper()] // 10 ** len(fraction)


def format_human_int(value: int) -> str:
    """Human-readable decimal quantity; intentionally approximate to one decimal."""
    if value < 1000:
        return str(value)
    for suffix in reversed("KMGTP"):
        unit = _UNITS[suffix]
        if value >= unit:
            if value % unit == 0:
                return f"{value // unit}{suffix}"
            with localcontext() as ctx:
                ctx.prec = len(str(value)) + 2
                quotient = (Decimal(value) / unit).quantize(
                    Decimal("0.1"), rounding=ROUND_HALF_EVEN
                )
            return f"{quotient:.1f}".removesuffix(".0") + suffix
    return str(value)


def parse_human_int_or_default(value: str | int | float | None, default: int) -> int:
    """Parse a human-readable integer, returning the default if absent or invalid."""
    try:
        return parse_human_int(value) if value is not None else default
    except ValueError:
        return default

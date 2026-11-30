"""Line-mode input, validation and navigation. No global I/O."""

from collections.abc import Callable, Sequence
from typing import TextIO

from .errors import PromptFlow, PromptInterruptError


def parse_navigation(value: str) -> PromptFlow | None:
    """Recognize reserved navigation tokens, returning None for ordinary input."""
    match value.strip().lower():
        case "q" | "back" | "cancel":
            return PromptFlow.BACK
        case "qq" | "quit" | "exit":
            return PromptFlow.QUIT_ALL
    return None


def read_prompt_input(input: TextIO, output: TextIO, prompt: str) -> str:
    """Read trimmed input and raise a navigation interrupt for reserved commands or EOF."""
    output.write(prompt)
    output.flush()
    value = input.readline()
    # EOF is different from an empty line, which may accept a default.
    if value == "":
        raise PromptInterruptError(PromptFlow.QUIT_ALL)
    value = value.strip()
    if (flow := parse_navigation(value)) is not None:
        raise PromptInterruptError(flow)
    return value


def ask_text(input: TextIO, output: TextIO, label: str, default: str | None = None) -> str:
    """Read nonempty text or accept the supplied default on Enter."""
    while True:
        value = read_prompt_input(
            input, output, f"{label} [{default}]: " if default else f"{label}: "
        )
        if value:
            return value
        if default is not None:
            return default
        output.write("Please enter a value, or type 'q' to cancel.\n")


def ask_yes_no(input: TextIO, output: TextIO, label: str, default_yes: bool = False) -> bool:
    """Read a yes/no answer, accepting the configured default on Enter."""
    suffix = "[Y/n]" if default_yes else "[y/N]"
    while True:
        value = read_prompt_input(input, output, f"{label} {suffix}: ").lower()
        if not value:
            return default_yes
        if value in ("y", "yes"):
            return True
        if value in ("n", "no"):
            return False
        output.write("Please answer yes or no, or type 'q' to cancel.\n")


def select_one(input: TextIO, output: TextIO, label: str, items: Sequence[str]) -> str:
    """Return a choice by number or exact name; empty choices request navigation back."""
    if not items:
        output.write(f"No selectable items available for {label}.\n")
        raise PromptInterruptError(PromptFlow.BACK)
    output.write(f"{label}:\n")
    for i, item in enumerate(items, 1):
        output.write(f"  {i}) {item}\n")
    while True:
        value = read_prompt_input(input, output, "> ")
        if value.isascii() and value.isdecimal():
            # Avoid int() limits for arbitrarily large input.
            number = value.lstrip("0") or "0"
            if len(number) <= len(str(len(items))) and 1 <= int(number) <= len(items):
                return items[int(number) - 1]
        if value in items:
            return value
        output.write("Choose an item by number or exact name, or type 'q' to cancel.\n")


def ask_parsed[T](
    input: TextIO,
    output: TextIO,
    label: str,
    parse: Callable[[str], T],
    *,
    default: str | None = None,
) -> T:
    """Read and convert input, retrying ValueError while preserving other failures."""
    while True:
        value = read_prompt_input(
            input, output, f"{label}: " if default is None else f"{label} [{default}]: "
        )
        candidate = default if value == "" and default is not None else value
        try:
            return parse(candidate)
        # Only user-correctable conversion failures should retry.
        except ValueError as error:
            output.write(f"Invalid value: {error}. Try again, or type 'q' to cancel.\n")

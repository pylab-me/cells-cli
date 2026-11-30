"""Public presentation, command declaration and configuration APIs."""

from .banner import Banner, BannerPolicy, BannerStyle, EntryMode
from .command import Argument, ArgumentSpec, CommandSpec
from .converters import format_human_int, parse_bool, parse_human_int, parse_human_int_or_default
from .env import (
    find_env_files,
    get_env,
    is_env_true,
    load_env_file,
    load_env_files,
    parse_env_file,
)
from .errors import PromptFlow, PromptInterruptError, PromptUnavailableError, ValidationError
from .menu import MenuChoice, MenuItem, MenuSpec
from .render import KvRow, Table, kv, render_kv_rows, render_status, render_yes_no
from .session import Session, run_action
from .style import ColorChoice, Tone
from .text import display_width, pad_to_width, strip_ansi, truncate_middle, wrap_text
from .version import __version__


# @AI: App is intentionally not imported here; presentation must not load argparse.
__all__ = [
    "Banner",
    "BannerPolicy",
    "BannerStyle",
    "EntryMode",
    "ColorChoice",
    "Tone",
    "PromptFlow",
    "PromptInterruptError",
    "PromptUnavailableError",
    "ValidationError",
    "MenuChoice",
    "MenuItem",
    "MenuSpec",
    "KvRow",
    "Table",
    "kv",
    "render_kv_rows",
    "render_status",
    "render_yes_no",
    "Session",
    "run_action",
    "display_width",
    "pad_to_width",
    "strip_ansi",
    "truncate_middle",
    "wrap_text",
    "Argument",
    "ArgumentSpec",
    "CommandSpec",
    "get_env",
    "is_env_true",
    "parse_human_int_or_default",
    "parse_env_file",
    "load_env_file",
    "find_env_files",
    "load_env_files",
    "parse_bool",
    "parse_human_int",
    "format_human_int",
    "__version__",
]

"""Public, parser-independent presentation API."""

from .banner import Banner, BannerPolicy, BannerStyle, EntryMode
from .errors import PromptFlow, PromptInterrupt, PromptInterruptError, ValidationError
from .menu import MenuChoice, MenuItem, MenuSpec
from .render import KvRow, Table, kv, render_kv_rows, status_badge, yes_no
from .session import Session, finish_session
from .style import ColorChoice, Tone
from .text import display_width, pad_to_width, strip_ansi, truncate_middle, wrap_text

__all__ = [
    "Banner",
    "BannerPolicy",
    "BannerStyle",
    "EntryMode",
    "ColorChoice",
    "Tone",
    "PromptFlow",
    "PromptInterrupt",
    "PromptInterruptError",
    "ValidationError",
    "MenuChoice",
    "MenuItem",
    "MenuSpec",
    "KvRow",
    "Table",
    "kv",
    "render_kv_rows",
    "status_badge",
    "yes_no",
    "Session",
    "finish_session",
    "display_width",
    "pad_to_width",
    "strip_ansi",
    "truncate_middle",
    "wrap_text",
]

# Optional command and configuration layer; presentation remains standalone.
from .app import App, ResolutionError
from .command import Argument, ArgumentSpec, CommandSpec
from .env import (
    get_env,
    is_env_true,
    get_env_bool,
    safe_env_int,
    parse_env_file,
    load_env_file,
    find_env_files,
    load_env_files,
)
from .types import parse_bool, parse_human_int, format_human_int

__all__ += [
    "App",
    "ResolutionError",
    "Argument",
    "ArgumentSpec",
    "CommandSpec",
    "get_env",
    "is_env_true",
    "get_env_bool",
    "safe_env_int",
    "parse_env_file",
    "load_env_file",
    "find_env_files",
    "load_env_files",
    "parse_bool",
    "parse_human_int",
    "format_human_int",
]

from .version import __VERSION__

__all__ += ["__VERSION__"]

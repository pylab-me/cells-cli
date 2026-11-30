"""Explicit dotenv utilities. App resolution never modifies process environment."""

import os
import re
from pathlib import Path

from .converters import TRUTHY_VALUES


_ENV_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")


def get_env[T](key: str, default: T | None = None) -> str | T | None:
    """Read a trimmed environment value; missing or blank values use the default."""
    return os.getenv(key, "").strip() or default


def is_env_true(key: str, default: bool = False) -> bool:
    """Test a truthy environment value; unknown nonblank tokens are false."""
    return (get_env(key, default=str(default)) or "").lower() in TRUTHY_VALUES


def parse_env_file(path: str | Path, *, strict: bool = False) -> dict[str, str]:
    """Simple KEY=VALUE format, optional export and surrounding quotes; no shell evaluation."""
    result = {}
    for lineno, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        match = _ENV_LINE_RE.fullmatch(raw)
        if not match:
            if strict:
                raise ValueError(f"{path}:{lineno}: expected KEY=VALUE")
            continue
        key, value = match.groups()
        value = value.strip()
        if value.startswith(('"', "'")):
            if len(value) >= 2 and value[0] == value[-1]:
                value = value[1:-1]
            elif strict:
                raise ValueError(f"{path}:{lineno}: unclosed quote")
        result[key] = value
    return result


def load_env_file(
    path: str | Path,
    *,
    override: bool = False,
    update_process_env: bool = True,
    strict: bool = False,
) -> dict[str, str]:
    """Parse one dotenv file and optionally update the process environment.

    Existing environment values win unless override is True. The returned
    mapping contains the parsed file values, even when mutation is disabled.
    """
    result = parse_env_file(path, strict=strict)
    if update_process_env:
        for key, value in result.items():
            if override or key not in os.environ:
                os.environ[key] = value
    return result


def find_env_files(
    root: str | Path = ".", *, patterns: tuple[str, ...] = (".env", "*.env"), recursive: bool = True
) -> list[Path]:
    """Find matching dotenv files in deterministic resolved-path order."""
    root = Path(root)
    return sorted(
        {
            path.resolve()
            for pattern in patterns
            for path in (root.rglob(pattern) if recursive else root.glob(pattern))
            if path.is_file()
        }
    )


def load_env_files(
    root: str | Path = ".",
    *,
    patterns: tuple[str, ...] = (".env", "*.env"),
    recursive: bool = True,
    override: bool = False,
    update_process_env: bool = True,
    strict: bool = False,
) -> dict[str, str]:
    """Discover and load dotenv files below root in deterministic path order."""
    merged = {}
    for path in find_env_files(root, patterns=patterns, recursive=recursive):
        for key, value in parse_env_file(path, strict=strict).items():
            if override or key not in merged:
                merged[key] = value
    # Resolve file precedence before mutating the environment, if requested.
    if update_process_env:
        for key, value in merged.items():
            if override or key not in os.environ:
                os.environ[key] = value
    return merged

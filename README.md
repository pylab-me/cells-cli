# cells-cli

Pure Python command and presentation toolkit for friendly command-line programs, inspired by the Rust `cli-kit` ([pylab-me/cli-kit](https://github.com/pylab-me/cli-kit)). Package: `cells-cli`; import: `cells.cli`.

## Design

- Parse: optional `App` adapter using stdlib argparse; applications may still use their own parser (`argparse`, Click, Typer, etc.).
- Present: `cells.cli` — banner, menu, prompt, aligned rendering.
- Work: application handlers. Direct commands and menu actions share the same handler.
- No raw mode, cursor control, screen clearing, alternate screen or UI framework.
- `wcwidth` and `regex` are the only runtime dependencies. Python 3.13+.

## Install and test locally

```sh
python -m pip install -e '.[test]' -r requirements.txt
ruff check .
ruff format --check .
python -m pytest
python examples/demo.py status
python examples/demo.py greet Ada
python examples/demo.py
```

CI verifies Linux only, on Python 3.13 and 3.14. Ruff lint and format checks must pass before tests and wheel construction. `ruff.toml` remains the lint/format authority; its target is `py313`.

## Declarative commands (v0.2.0)

```python
from typing import Annotated
from cells.cli import App, Argument, Banner, Session, parse_human_int

app = App(
    "server-kit",
    version="0.2.0",
    banner=Banner("SERVER KIT"),
    config={"server": {"buffer": "64Ki"}},
)


@app.command("server start", description="Show server settings")
def start(
    session: Session,
    buffer: Annotated[
        int,
        Argument(short="-b", env="SERVER_BUFFER", config="server.buffer", parse=parse_human_int),
    ] = 65536,
):
    session.print_message(f"Buffer: {buffer}")


if __name__ == "__main__":
    raise SystemExit(app.run())
```

- `Annotated[T, Argument(...)]` with an ordinary function default is recommended for static typing. The alternative `buffer: int = Argument(default=..., ...)` is also accepted.
- Commands may use space-separated nested paths; the interactive menu lists full command paths in registration order. Commands cannot be both groups and leaves.
- Options derive from parameter names (`--buffer`), optional short aliases, positional declarations, and boolean `--debug` / `--no-debug`. `--color` and `--version` are root options. Help documents sources, choices and defaults. Command names and parameter metadata are not inferred from arbitrary docstring syntax.
- Source precedence: explicit argv > process environment > explicitly ordered env files (last wins) > TOML file or mapping > declared default. A present invalid value errors; there is no silent fallback. An empty value is present, not missing.
- All sources use the same converter and validator. Custom converter receives raw source value (string, boolean or TOML-native value); validators return None or raise ValueError. `choices` is checked after conversion. In menu mode, prompted fields can edit resolved values; Enter accepts an already validated value without reconversion. Direct commands prompt only for missing fields on TTYs. `prompt=False` disables prompts for that field. Missing values fail in noninteractive/machine mode.
- `App.run()` returns status 0 or 2 for successful navigation / user input errors, or a handler's integer return code. Handler exceptions propagate. Use `raise SystemExit(app.run())` in the entry point. A supplied Session owns its banner and streams; supply `error_output` to capture errors too.
- `machine=True` suppresses banners, color and library-generated prompts; handlers still own structured output. No automatic JSON serializer or secret/masked-input facility is included. Do not put secrets in defaults or editable prompts. Help displays declared defaults; custom validation messages should not disclose sensitive input.

## Environment and human-readable values

`App(..., env_files=[".env", "local.env"], config="config.toml")` opts into file loading, without mutating `os.environ`. No file scanning or loading is performed implicitly. Standalone `get_env`, `is_env_true`, `get_env_bool`, `safe_env_int`, `parse_env_file`, `load_env_file`, `find_env_files`, `load_env_files` are migrated from the supplied core script. Standalone loading retains the explicit mutation option (default True); pass `update_process_env=False` for read-only loading. The simple dotenv grammar supports optional `export`, surrounding quotes and full-line comments, not shell expansion, interpolation, inline comments, multiline or shell evaluation. App uses strict parsing; standalone parsing defaults to permissive mode. `get_env` preserves its legacy empty/whitespace fallback; App resolution instead distinguishes missing from empty.

`parse_human_int` accepts decimal K/M/G/T/P and binary Ki/Mi/Gi/Ti/Pi, using exact integer arithmetic for strings. Float inputs truncate toward zero, non-finite values and bool are rejected. Signed strings remain unsupported (as in the supplied script). `format_human_int` is an approximate display formatter, not a lossless serializer. `parse_bool` rejects unknown tokens; legacy `is_env_true` retains its truthy-membership semantics.

Run `PYTHONPATH=. python examples/app_demo.py server start --buffer 1.5Mi --debug` or omit the arguments in a terminal for a menu.

## Banner and session

```python
from cells.cli import Banner, BannerStyle, EntryMode, Session

session = Session.stdio(
    banner=Banner(
        title="CELLS CLI",
        version="0.2.0",
        subtitle="Presentation layer for friendly CLIs",
        style=BannerStyle.BLOCK,
    )
)
session.show_banner(mode=EntryMode.INTERACTIVE)
```

When using Session independently, the caller supplies entry mode rather than the package parsing argv. App handles this routing automatically. `AUTO` shows banners for interactive entry and fallback help only. `ALWAYS` also allows direct/help modes; `NEVER` suppresses all. Machine and version output never receive banners. A successfully displayed banner is emitted once per session; creation has no output side effects. Fallback help and non-TTY banners are plain text. The application may supply custom character artwork; oversized artwork falls back to compact layout. Styling is applied after measuring display widths.

`ColorChoice.AUTO` respects `NO_COLOR`, `CLICOLOR_FORCE`, `TERM=dumb` and the actual output stream's TTY state; explicit `ALWAYS`/`NEVER` override the environment. The application owns machine-output routing and avoids calling presentation renderers for machine output.

## Input and output

`Session` accepts injected text streams, e.g. `StringIO`. `ask_text`, `ask_yes_no`, `ask_parsed`, `select_one`, `run_menu`, and `run_submenu` all share those streams. `ask_parsed` retries only `ValueError` (including `ValidationError`); other exceptions propagate. `q/back/cancel` and `qq/quit/exit` are reserved navigation words; EOF is `QUIT_ALL`. Navigation uses `PromptInterruptError` (`PromptInterrupt` remains an alias); it is distinct from validation and application failures. `KeyboardInterrupt` and application exceptions are not swallowed. `MenuSpec` supports static and dynamic items without duplicate models; ambiguous and reserved tokens are rejected at declaration.

`display_width` ignores supported ANSI escapes; `wrap_text` and `truncate_middle` intentionally return plain text to avoid broken escape sequences. Apply tone after layout. Terminal cell width is an approximation of the terminal's actual Unicode support. Untrusted control characters should be sanitized by the application before display. No terminal cursor movement is generated.

## Compatibility status

Python v0.2.0 extends the original port with a Python-specific optional command adapter; not a byte-for-byte Rust clone. Shared contract draft in `contracts/`. Python-specific improvements include normalized menu matching, stream-aware colors and standalone Banner. Rust and Python do not yet execute a shared fixture harness. Windows legacy console ANSI handling, real-terminal smoke tests, packaging publication and Rust-side parity verification remain pending.

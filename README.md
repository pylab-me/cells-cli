# cells-cli

**cells-cli** is a lightweight Python toolkit for declarative command-line applications and line-based terminal interfaces. A single command declaration defines argument parsing, help, interactive prompts and command dispatch, with native asyncio support.

- Python 3.13+; runtime dependency: `regex`.
- Typed arguments with environment, dotenv and TOML configuration.
- Synchronous and asynchronous commands, interactive menus and noninteractive execution.
- Standalone terminal presentation: banners, prompts, tables and Unicode-aware text layout.

## Installation

```sh
python -m pip install cells-cli
```

Versioned wheels are available on [GitHub Releases](https://github.com/pylab-me/cells-cli/releases). The `rolling` prerelease tracks successful builds of `main`.

## Quick start

```python
import asyncio
from typing import Annotated

from cells.cli import Argument, Banner, Session, parse_human_int
from cells.cli.app import App

app = App("server", banner=Banner("SERVER"))


@app.command()
def start(
    session: Session,
    buffer: Annotated[
        int, Argument(short="-b", env="SERVER_BUFFER", parse=parse_human_int)
    ] = 65536,
) -> None:
    """Display the configured buffer capacity."""
    session.print_message(f"Buffer: {buffer}")


@app.command()
async def refresh(session: Session) -> None:
    """Run an asynchronous command."""
    await asyncio.sleep(0)
    session.print_message("Refresh completed.")


if __name__ == "__main__":
    raise SystemExit(app.run())
```

```sh
python main.py start --buffer 64Ki
python main.py refresh
python main.py start --help
python main.py
```

The same handlers serve direct invocation and interactive menus. Without arguments, an interactive terminal opens the menu; noninteractive execution displays help.

### Entry shape: `default_command`

How a bare invocation behaves is application policy, declared once on
the `App`, not a property of any single command. By default, zero
arguments open the menu on an interactive terminal and display help
otherwise. An application whose common case is one command declares it
as the default instead:

```python
app = App("backup", version="1.0.0", default_command="run")


@app.command("run")
def run(
    path: str = Argument(positional=True, default="."),
    keep: int = Argument(default=7),
) -> int: ...
```

Zero arguments then dispatch the default command directly — no menu, no
help fallback — on a terminal or piped. When the default is the only
registered command, its arguments live on the root parser, so the
application reads as a single command: `backup`, `backup /data --keep 3`
and `backup --help`. When several commands are registered, the default
only fills the bare invocation; explicit subcommands keep working and
their options stay behind their subcommand token. The root-owned
`--version` and `--color` options keep their meaning in both shapes and
may not be shadowed by command arguments.

Entry shape composes with execution mode: `default_command` decides
*what* a bare invocation runs, `app.run(machine=True)` decides *how* it
runs — no prompts, no banner, no colour, missing required values exit
2. Together they cover the fully noninteractive single-command shape
that scripts and CI expect, without the application writing its own
argument handling.

## Configuration

Default precedence, from highest to lowest: **CLI > environment > dotenv > TOML > declared default**.

```toml
# config.toml
[server]
buffer = "64Ki"
```

```python
app = App(
    "server",
    config="config.toml",
    source_order=("cli", "env", "config", "default"),
)


@app.command()
def start(
    session: Session,
    buffer: Annotated[
        int,
        Argument(env="SERVER_BUFFER", config="server.buffer", parse=parse_human_int),
    ] = 65536,
) -> None:
    """Display the resolved buffer capacity."""
    session.print_message(f"Buffer: {buffer}")
```

`App` defines source precedence. Explicit CLI arguments always take priority and declared defaults remain last. Intermediate sources may be reordered or omitted; omitted sources are not loaded. Invalid values from the highest-priority source fail validation rather than falling back. Empty strings, `False` and zero are present values.

Supply dotenv paths with `env_files=(".env", ".env.local")`; later files take precedence within the dotenv source. Dotenv accepts `KEY=VALUE`, optional `export` and surrounding quotes, without shell evaluation or interpolation. `App` reads the environment without modifying it. Standalone dotenv loading helpers may update the process environment unless `update_process_env=False`.

## Execution

| API | Purpose |
| --- | --- |
| `App.command()` | Register synchronous or asynchronous handlers. |
| `App.run()` | Execute commands or interactive menus at a CLI entry point. |
| `await App.run_async(argv)` | Execute noninteractively in an existing asyncio event loop. |
| `Argument(...)` | Declare argument names, sources, conversion, validation and prompt policy. |

`App.run()` creates an asyncio Runner only when needed and reuses it throughout the CLI session. Synchronous handlers execute on the calling thread. `run_async()` uses the caller's loop and disables interactive input; synchronous handlers and configuration reads remain blocking. The caller is responsible for awaiting its tasks.

Handlers return `None` (success) or an integer exit code. Input errors return `2`; direct prompt cancellation returns `130`. Handler exceptions and asyncio cancellation propagate. Help and version requests do not load configuration.

Interactive menus allow editing resolved values; Enter preserves the typed value. Direct commands prompt for missing values on an interactive terminal unless `prompt=False`. `q`, `back` and `cancel` return to the menu; `qq`, `quit`, `exit` and EOF end the session. Machine mode disables Session prompts, banners and library color. Do not expose secrets through displayed defaults or prompts.

## Presentation

The presentation API can be used independently of `App`, without loading argparse.

| API | Purpose |
| --- | --- |
| `Session` | Shared streams, prompts and formatted output. |
| `Banner` | Application identity and startup presentation. |
| `MenuSpec`, `MenuItem` | Declarative menu structure. |
| `Session.run_menu()`, `Session.run_menu_loop()` | Select or dispatch menu actions. |
| `Table`, `KvRow`, `kv()` | Tables and aligned key/value output. |
| `run_action()` | Normalize standalone callback exit status. |
| `display_width()`, `wrap_text()`, `truncate_middle()` | Unicode-aware terminal text layout. |

### Banner styles

Choose one of three built-in layouts, or supply your own multiline artwork. All four styles are available through `BannerStyle`. `COMPACT` is the default.

```python
from cells.cli import Banner, BannerStyle, Tone

for style in BannerStyle:
    banner = Banner(
        "SERVER",
        subtitle="Service console",
        version="1.0.0",
        style=style,
        tone=Tone.ACCENT,
        artwork="==> SERVER <==\n    [ CLI ]" if style is BannerStyle.CUSTOM else None,
    )
    print(banner.render(width=40, color=False))
```

**`BannerStyle.PLAIN`** — Plain text.

```text
SERVER v1.0.0
Service console
```

**`BannerStyle.COMPACT` (default)** — Left-hand accent.

```text
│ SERVER v1.0.0
│ Service console
```

**`BannerStyle.BLOCK`** — Boxed identity.

```text
┌─────────────────┐
│ SERVER v1.0.0   │
│ Service console │
└─────────────────┘
```

**`BannerStyle.CUSTOM`** — User-defined artwork followed by identity.

```text
==> SERVER <==
    [ CLI ]
SERVER v1.0.0
Service console
```

Customize the title, subtitle, version, author, description and metadata independently of layout. `tone` selects a semantic ANSI color when enabled (plain output is unstyled); custom artwork is supplied as a string, not a new layout engine. ANSI escapes in artwork are stripped. Artwork wider than the requested terminal width falls back to `COMPACT`; widths below eight cells use plain text.

Pass a `Banner` to `App` or `Session`, or call `render()` directly for standalone output.

Automatic color respects `NO_COLOR`, `CLICOLOR_FORCE`, TTY and `TERM`. Text layout preserves Unicode grapheme clusters and estimates terminal cell widths. Sanitize untrusted control characters before rendering. The toolkit targets line-based interfaces; full-screen interfaces, shell
completion and password masking are outside its supported feature set.
Collection parameters use `list[X]` or `tuple[X, ...]` annotations:
`--formats csv parquet` collects values until the next flag (repeating the
flag is an error, so put positionals first or separate with `--`), and a
collection positional must be declared last. `parse=` and `choices` apply
per element, `validate=` receives the whole collection. Source precedence
is unchanged; env/dotenv and string config/default values are
comma-separated (empty string is the empty collection, a present value),
config/default may be native lists, and prompts edit comma-separated text
with `[]` for the empty collection.

See [examples](examples/) for command applications and standalone presentation.

## Development

```sh
python -m pip install -e '.[test]' -r requirements.txt
ruff check .
ruff format --check .
python -m pytest -q
```

Inspired by [cli-kit](https://github.com/pylab-me/cli-kit). Licensed under [MIT](LICENSE).

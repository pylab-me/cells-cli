# cells-cli

Python 3.13+ CLI toolkit for declarative commands and line-based terminal interfaces.
One handler works from argv or an interactive menu, with native asyncio support.

```sh
pip install cells-cli
```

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
):
    session.print_message(f"Buffer: {buffer}")


@app.command()
async def refresh():
    await asyncio.sleep(0)


if __name__ == "__main__":
    raise SystemExit(app.run())
```

```sh
python main.py start --buffer 64Ki
python main.py refresh
python main.py start --help
python main.py
```

Without arguments, a TTY opens the menu; noninteractive output shows help.
For standalone presentation, import `Session`, `Banner`, `MenuSpec` or `Table`
from `cells.cli` without loading argparse. See [examples](examples/).

## Configuration

Default precedence: CLI > env > dotenv > TOML config > default.

```python
app = App(
    "server",
    config="config.toml",
    source_order=("cli", "env", "config", "default"),
)
```

App owns source order. CLI stays first and default last; intermediate sources may
be reordered or omitted. Omitted sources are not loaded. Invalid winning values
fail; empty, false and zero are valid present values. Enabled files are loaded
before resolution. Explicit dotenv files use last-file-wins order.

App never scans or mutates the process environment. Standalone dotenv helpers
may update it unless `update_process_env=False`. Dotenv accepts KEY=VALUE,
optional export and surrounding quotes, without shell evaluation or interpolation.

## Execution

- `@app.command()` accepts sync and async handlers. `App.run()` uses one lazy
  asyncio Runner per CLI visit; sync handlers execute on the calling thread.
- `await app.run_async(["refresh"])` uses the caller's loop, without interactive
  input. Machine output is the default. Sync handlers, file reads and CLI
  prompts remain blocking. Await tasks before returning; no task supervisor.
- Exit codes: 0 for success, 2 for input errors, 130 for direct cancellation.
  Handler integer results, exceptions and asyncio cancellation retain their semantics.
- Menus edit resolved values; Enter keeps the typed value. Direct commands prompt
  for missing values on a TTY. `prompt=False` disables field prompts.
  q/back/cancel returns to the menu; qq/quit/exit and EOF end the session.
- Machine mode disables Session prompts, banners and library color.
  Help and version do not load configuration. Do not use displayed defaults
  or prompts for secrets.

## Presentation

Banner, menu, prompts, tables and key/value rows share a Session's streams.
`run_menu()` reads one choice; `run_menu_loop()` dispatches actions.
`run_action()` provides shell status for standalone callbacks.

AUTO color checks NO_COLOR, CLICOLOR_FORCE, TTY and TERM. Text layout preserves
Unicode grapheme clusters and estimates terminal cell widths; sanitize untrusted
control characters. No full-screen UI, shell completion or password masking.
Argument parsing supports scalar values, not repeated/collection arguments.

## Development

```sh
python -m pip install -e '.[test]' -r requirements.txt
ruff check .
ruff format --check .
python -m pytest -q
```

Linux CI: Python 3.13/3.14, Ruff, tests and wheel build.
Runtime dependency: regex. Inspired by [cli-kit](https://github.com/pylab-me/cli-kit).

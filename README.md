# cells-cli

Developer-first CLI toolkit: declare commands once, use them naturally from argv or an interactive menu.
Pure Python, line-based, and independent of full-screen terminal UI frameworks.

`pip install cells-cli` · `from cells.cli.app import App` · Python 3.13+

## Quick start

```python
from typing import Annotated

from cells.cli import Argument, Banner, Session, parse_human_int
from cells.cli.app import App

app = App("server-kit", banner=Banner("SERVER KIT"), version="0.2.0")


@app.command("start", description="Show server settings")
def start(
    session: Session,
    buffer: Annotated[
        int, Argument(short="-b", env="SERVER_BUFFER", parse=parse_human_int)
    ] = 65536,
):
    session.print_message(f"Buffer: {buffer}")


if __name__ == "__main__":
    raise SystemExit(app.run())
```

```sh
python server.py start --buffer 64Ki
python server.py start --help
python server.py
```

With no arguments on a terminal, the last command opens an interactive menu.
The same handler receives typed values in both modes. Explicit env files and TOML
configuration are optional; the application never implicitly scans or mutates the environment.

Use `Session`, `Banner`, `MenuSpec` and `Table` independently with your own argument parser.
`run_menu()` reads a single choice; `run_menu_loop()` dispatches until navigation exits.
`run_action()` returns the shell status for a standalone callback.
Importing `cells.cli` does not load argparse or App; import App explicitly from `cells.cli.app`.
See [examples](examples/).

## Async commands

The same `@app.command()` accepts synchronous and asynchronous handlers:

```python
import asyncio

from cells.cli.app import App

app = App("worker")


@app.command()
async def refresh() -> int:
    await asyncio.sleep(0)
    return 0


if __name__ == "__main__":
    raise SystemExit(app.run())
```

`App.run()` owns one lazy asyncio Runner for the entire CLI visit (including menu
actions). Sync handlers run on the calling thread, outside the event loop.
For embedding in an existing loop, use `await app.run_async(["refresh"])`:
it is noninteractive, defaults to machine output and never creates or closes the
host loop. Sync handlers and configuration file I/O are still synchronous; avoid
blocking work in embedded handlers. Session prompts are prohibited in embedded
and machine entries. CLI-owned interactive prompts remain synchronous, including
when called by an async handler; the loop does not progress during those reads.
Use asyncio TaskGroup or await tasks before returning; detached task supervision
is not provided. Handler exceptions and external asyncio cancellation propagate.

## Behavior

- Commands support scalar options, short aliases, positionals, nested paths, boolean flags,
  choices and custom converters/validators. Repeated or collection arguments, password
  masking, shell completion and built-in JSON output are not provided.
- Default source order: CLI > process environment > explicitly listed dotenv files (last wins)
  > TOML or mapping > default. Declare deployment policy once with
  `App("pokaemon", source_order=("cli", "env", "config", "default"))` to disable dotenv.
  CLI must remain first and default last; env, dotenv and config may be reordered or omitted.
  Omitted sources are not loaded. Unknown or duplicate sources fail at initialization.
  Empty, false and zero are present values. Invalid winning values fail rather than falling
  through. Every source uses the same conversion and validation.
- Menus edit resolved values; Enter keeps the typed value. Direct commands prompt only for
  missing values on a TTY. `prompt=False` disables a field's prompt; machine mode disables
  Session prompts, banners and color. Help and version do not load configuration.
- `App.run()` returns 0 for successful navigation, 2 for input failures or the handler's
  integer exit code; cancellation or EOF in a direct command returns 130. Menu navigation
  remains successful. Handler failures propagate. Do not put secrets in displayed defaults.
- `q/back/cancel` leaves an action; `qq/quit/exit` and EOF leave the session.
  Session owns its streams; banners display once, with plain fallback help for non-TTY output.
  AUTO color honors NO_COLOR, CLICOLOR_FORCE, TTY and TERM; explicit policy wins.
- Text layout uses Unicode grapheme boundaries and estimated terminal cell widths.
  Wrapping and truncation return plain text; apply styling afterward. Terminal rendering
  may differ, and callers must sanitize untrusted control characters.

Dotenv supports KEY=VALUE, optional export, surrounding quotes and full-line comments,
not shell evaluation or interpolation. App uses strict parsing without mutating the
environment; standalone load helpers may mutate it unless `update_process_env=False`.
`parse_human_int` supports decimal K/M/G/T/P and binary Ki/Mi/Gi/Ti/Pi with exact
string arithmetic; fractional values truncate toward zero. `format_human_int` is
approximate display, not serialization. `parse_human_int_or_default` returns a fallback on
invalid or missing input; `is_env_true` is a lenient environment predicate, unlike strict
`parse_bool`.

## Development

```sh
python -m pip install -e '.[test]' -r requirements.txt
ruff check .
ruff format --check .
python -m pytest -q
```

CI runs read-only Ruff checks before Linux tests (Python 3.13/3.14) and wheel construction.
Runtime dependency: `regex` (Unicode grapheme segmentation and emoji properties).

Inspired by [Rust cli-kit](https://github.com/pylab-me/cli-kit); Python-specific extensions
are not a claim of cross-language parity.

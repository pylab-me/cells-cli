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

Automatic color respects `NO_COLOR`, `CLICOLOR_FORCE`, TTY and `TERM`. Text layout preserves Unicode grapheme clusters and estimates terminal cell widths. Sanitize untrusted control characters before rendering. The toolkit targets line-based interfaces and scalar arguments; full-screen interfaces, shell completion, password masking and repeated/collection arguments are outside its supported feature set.

See [examples](examples/) for command applications and standalone presentation.

## Development

```sh
python -m pip install -e '.[test]' -r requirements.txt
ruff check .
ruff format --check .
python -m pytest -q
```

The [Build workflow](.github/workflows/build.yml) runs Ruff, Linux tests on Python 3.13 and 3.14, wheel validation and an installed-wheel smoke test. Pull requests and manual builds produce artifacts only. Successful pushes to `main` update the `rolling` GitHub prerelease; a push of `vX.Y.Z` publishes the validated wheel to GitHub Releases. The tag must match `cells/cli/version.py`.

The independent [Publish PyPI workflow](.github/workflows/publish-pypi.yml) publishes the existing wheel from a stable GitHub release. Run it manually from `main` with the release tag after the Build workflow succeeds:

```sh
gh workflow run publish-pypi.yml --ref main -f tag=v0.2.1
```

Configure PyPI Trusted Publishing (OIDC) for `pylab-me/cells-cli`, workflow `publish-pypi.yml`, environment `pypi`. No PyPI API token is required. Builds and tag pushes never publish to PyPI automatically.

Inspired by [cli-kit](https://github.com/pylab-me/cli-kit). Licensed under [MIT](LICENSE).

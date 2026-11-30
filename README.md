# cells-cli

Developer-first CLI toolkit: declare commands once, use them naturally from argv or an interactive menu.
Pure Python, line-based, and independent of full-screen terminal UI frameworks.

`pip install cells-cli` · `from cells.cli import App, Argument, Banner, Session` · Python 3.13+

## Quick start

```python
from typing import Annotated

from cells.cli import App, Argument, Banner, Session, parse_human_int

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
See [examples](examples/) and the [CLI contract](docs/contracts/CLI-CONTRACT.md).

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

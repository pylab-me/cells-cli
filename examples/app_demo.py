"""One declaration generates argv, help, menu, and parameter prompts."""

import asyncio
from pathlib import Path
from typing import Annotated

from cells.cli import (
    Argument,
    Banner,
    BannerStyle,
    Session,
    __version__,
    format_human_int,
    parse_human_int,
)
from cells.cli.app import App


app = App(
    "cells-demo",
    version=__version__,
    description="Developer-oriented CLI demo",
    banner=Banner("CELLS CLI", version=__version__, style=BannerStyle.BLOCK),
    config={"server": {"buffer": "64Ki"}},
)


def port_range(value: int) -> None:
    if not 1 <= value <= 65535:
        raise ValueError("expected port 1–65535")


@app.command("server start", description="Show a server configuration (demo only)")
def start(
    session: Session,
    port: Annotated[int, Argument(short="-p", env="SERVER_PORT", validate=port_range)] = 8080,
    buffer: Annotated[
        int,
        Argument(
            env="SERVER_BUFFER",
            config="server.buffer",
            parse=parse_human_int,
            help="Buffer capacity, e.g. 64Ki or 1M",
        ),
    ] = 65536,
    debug: Annotated[bool, Argument(env="SERVER_DEBUG")] = False,
):
    session.print_message(f"port={port} buffer={buffer} ({format_human_int(buffer)}) debug={debug}")


@app.command("greet", description="Greet someone")
def greet(session: Session, name: Annotated[str, Argument(positional=True)]):
    session.print_message(f"Hello, {name}.")


@app.command("export", description="Export files in one or more formats")
def export(
    session: Session,
    formats: Annotated[
        list[str],
        Argument(choices=("csv", "parquet"), env="EXPORT_FORMATS", default=["csv"]),
    ],
    files: Annotated[list[Path], Argument(positional=True, parse=Path, default=[])],
):
    session.print_message(f"formats={formats} files={files}")


@app.command("refresh", description="Demonstrate a native async handler")
async def refresh(session: Session) -> int:
    await asyncio.sleep(0)
    session.print_message("Refresh completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(app.run())

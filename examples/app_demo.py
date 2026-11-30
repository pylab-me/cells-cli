"""One declaration generates argv, help, menu, and parameter prompts."""

from typing import Annotated
from cells.cli import App, Argument, Banner, BannerStyle, Session, parse_human_int, format_human_int

app = App(
    "cells-demo",
    version="0.2.0",
    description="Developer-oriented CLI demo",
    banner=Banner("CELLS CLI", version="0.2.0", style=BannerStyle.BLOCK),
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


if __name__ == "__main__":
    raise SystemExit(app.run())

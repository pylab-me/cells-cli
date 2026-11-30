"""argparse is application-owned; menu and argv share a command handler."""

import argparse
from dataclasses import dataclass

from cells.cli import (
    Banner,
    BannerStyle,
    ColorChoice,
    EntryMode,
    MenuItem,
    MenuSpec,
    Session,
    Table,
    Tone,
    __version__,
    finish_session,
    kv,
)


@dataclass(frozen=True)
class Command:
    name: str
    value: str | None = None


MENU = MenuSpec(
    "Main Menu",
    (
        MenuItem("1", "status", "Status", "Show application status", ("st",)),
        MenuItem("2", "greet", "Greet", "Greet someone"),
        MenuItem("3", "doctor", "Doctor", "Run checks"),
        MenuItem("4", "count", "Count", "Print a numbered list"),
    ),
    q_label="exit",
)


def run_command(command: Command, session: Session) -> None:
    match command.name:
        case "status":
            session.print_section("Status")
            session.print_kv_rows([kv("Runtime", "Python"), kv("Presentation", "cells-cli")])
            t = Table(["LAYER", "STATE"])
            for layer in ("parse", "present", "work"):
                t.push_row([layer, session.status_badge("ready")])
            session.print_table(t)
        case "greet":
            name = command.value if command.value is not None else session.ask_text("Name", "world")
            session.print_message(f"Hello, {name}.", Tone.GOOD)
        case "doctor":
            session.print_message("Checks completed.", Tone.GOOD)
        case "count":

            def parse(value: str) -> int:
                n = int(value)
                if not 1 <= n <= 16:
                    raise ValueError("out of range 1-16")
                return n

            count = (
                parse(command.value)
                if command.value is not None
                else session.ask_parsed("Count (1-16)", parse)
            )
            for n in range(1, count + 1):
                session.print_message(f"  item {n}")
        case _:
            raise ValueError(f"Unknown command: {command.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="cells-cli reference application")
    parser.add_argument(
        "--color", choices=list(ColorChoice), type=ColorChoice, default=ColorChoice.AUTO
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("status")
    sub.add_parser("doctor")
    sub.add_parser("greet").add_argument("value", nargs="?")
    sub.add_parser("count").add_argument("value", nargs="?")
    args = parser.parse_args()
    session = Session.stdio(
        color=args.color,
        banner=Banner(
            "CELLS CLI",
            subtitle="Presentation layer for friendly CLIs",
            version=__version__,
            author="pylab-me",
            style=BannerStyle.BLOCK,
        ),
    )
    if args.command:
        value = getattr(args, "value", None)
        if args.command in ("greet", "count") and value is None and not session.interactive:
            parser.error("provide a value in non-interactive mode")
        return finish_session(lambda: run_command(Command(args.command, value), session))
    elif session.interactive:
        session.show_banner(mode=EntryMode.INTERACTIVE)
        session.run_submenu(MENU, lambda key, current: run_command(Command(key), current))
    else:
        session.show_banner(mode=EntryMode.FALLBACK_HELP)
        parser.print_help(file=session.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

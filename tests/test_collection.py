from io import StringIO
from pathlib import Path
from typing import Annotated

import pytest

from cells.cli import Argument, ColorChoice, Session
from cells.cli.app import App


class TTY(StringIO):
    def isatty(self):
        return True


def run(app, args, *, env=None, text="", tty=False):
    stream = TTY if tty else StringIO
    s = Session(stream(text), stream(), color=ColorChoice.NEVER, banner=app.banner)
    err = StringIO()
    code = app.run(args, session=s, environ={} if env is None else env, error_output=err)
    return code, s.output.getvalue(), err.getvalue()


def export_app(**kwargs):
    app = App("demo", **kwargs)
    received = []

    @app.command("export")
    def export(
        formats: Annotated[
            list[str],
            Argument(
                choices=("csv", "parquet"),
                env="FORMATS",
                config="export.formats",
                default=["csv"],
            ),
        ],
        files: Annotated[list[Path], Argument(positional=True, parse=Path, default=[])],
    ):
        received.append((formats, files))

    return app, received


def test_cli_multiple_values_and_positional():
    app, received = export_app()
    code, _, err = run(app, ["export", "a.txt", "b.txt", "--formats", "csv", "parquet"])
    assert code == 0 and not err
    assert received == [(["csv", "parquet"], [Path("a.txt"), Path("b.txt")])]


def test_cli_collection_stops_at_next_flag():
    app = App("demo")
    received = []

    @app.command("show")
    def show(tags: list[str] = Argument(default=[]), debug: bool = False):
        received.append((tags, debug))

    assert run(app, ["show", "--tags", "a", "b", "--debug"])[0] == 0
    assert received == [(["a", "b"], True)]


def test_repeated_collection_flag_is_error():
    app, received = export_app()
    code, _, err = run(app, ["export", "--formats", "csv", "--formats", "parquet"])
    assert code == 2 and "may only be given once" in err and not received


def test_collection_flag_requires_a_value():
    app, received = export_app()
    code, _, _ = run(app, ["export", "--formats"])
    assert code == 2 and not received


def test_env_comma_separated_and_empty_wins():
    app, received = export_app(config={"export": {"formats": ["parquet"]}})
    assert run(app, ["export"], env={"FORMATS": "parquet, csv"})[0] == 0
    assert run(app, ["export"], env={"FORMATS": ""})[0] == 0
    assert run(app, ["export"], env={"FORMATS": " , ,"})[0] == 0
    assert received == [(["parquet", "csv"], []), ([], []), ([], [])]


def test_config_native_list_and_comma_string():
    app, received = export_app(config={"export": {"formats": ["parquet", "csv"]}})
    assert run(app, ["export"])[0] == 0
    app, received = export_app(config={"export": {"formats": "parquet,csv"}})
    assert run(app, ["export"])[0] == 0
    assert received == [(["parquet", "csv"], [])]


def test_default_collection_is_copied():
    app, received = export_app()
    assert run(app, ["export"])[0] == 0
    received[0][0].append("parquet")
    assert run(app, ["export"])[0] == 0
    assert received[1] == (["csv"], [])


def test_invalid_winning_element_no_fallback():
    app, received = export_app(config={"export": {"formats": ["csv"]}})
    code, _, err = run(app, ["export"], env={"FORMATS": "csv,xml"})
    assert code == 2 and "(environment)" in err and "'xml'" in err and not received


def test_element_conversion_and_tuple():
    app = App("demo")
    received = []

    @app.command("sum")
    def total(
        numbers: Annotated[tuple[int, ...], Argument(env="NUMBERS")] = (),
        flags: list[bool] = Argument(default=[]),
    ):
        received.append((numbers, flags))

    assert run(app, ["sum", "--numbers", "1", "2", "--flags", "yes", "no"])[0] == 0
    assert run(app, ["sum"], env={"NUMBERS": "3,4"})[0] == 0
    assert received == [((1, 2), [True, False]), ((3, 4), [])]
    code, _, err = run(app, ["sum", "--numbers", "1", "x"])
    assert code == 2 and "'x'" in err


def test_parse_per_element_and_validate_whole():
    app = App("demo")
    received = []

    def at_most_two(values):
        if len(values) > 2:
            raise ValueError("at most two values")

    @app.command("show")
    def show(
        sizes: Annotated[
            list[int],
            Argument(parse=lambda v: int(v) * 2, validate=at_most_two, default=[]),
        ],
    ):
        received.append(sizes)

    assert run(app, ["show", "--sizes", "1", "2"])[0] == 0
    assert received == [[2, 4]]
    code, _, err = run(app, ["show", "--sizes", "1", "2", "3"])
    assert code == 2 and "at most two" in err


def test_required_positional_collection_prompt_and_missing():
    app = App("demo")
    received = []

    @app.command("merge")
    def merge(files: Annotated[list[str], Argument(positional=True)]):
        received.append(files)

    assert run(app, ["merge"])[0] == 2
    assert run(app, ["merge"], tty=True, text="a.txt, b.txt\n")[0] == 0
    assert run(app, ["merge"], tty=True, text="[]\n")[0] == 0
    assert received == [["a.txt", "b.txt"], []]


def test_menu_edit_collection_enter_and_empty_marker():
    app, received = export_app()
    # Menu: pick export, Enter keeps formats, [] clears files, q exits.
    code, out, _ = run(app, [], tty=True, text="1\n\n[]\nq\n")
    assert code == 0 and received == [(["csv"], [])]
    assert "comma-separated, [] = empty" in out
    # Edit formats to empty via [], Enter keeps files.
    code, _, _ = run(app, [], tty=True, text="1\n[]\n\nq\n")
    assert code == 0 and received[-1] == ([], [])


def test_prompt_invalid_element_retries():
    app = App("demo")
    received = []

    @app.command("merge")
    def merge(files: Annotated[list[int], Argument(positional=True)]):
        received.append(files)

    code, out, _ = run(app, ["merge"], tty=True, text="1,x\n1,2\n")
    assert code == 0 and received == [[1, 2]] and "Invalid value" in out


def test_help_shows_multiple_choices_and_default():
    app, _ = export_app()
    code, out, err = run(app, ["export", "--help"])
    assert code == 0 and not err
    assert "--formats FORMATS [FORMATS ...]" in out
    assert "multiple values" in out and "choices: csv, parquet" in out
    assert "default: csv" in out and "[FILES ...]" in out


@pytest.mark.parametrize(
    "annotation,match",
    [
        (list, "element type"),
        (tuple, "tuple\\[X, ...\\]"),
        (tuple[int, str], "tuple\\[X, ...\\]"),
        (list[list[int]], "nested"),
        (set[int], "not supported"),
        (dict[str, int], "not supported"),
        (list[Path], "explicit converter"),
    ],
)
def test_declaration_errors(annotation, match):
    app = App("demo")

    def handler(value: annotation = Argument(default=[])):
        pass

    with pytest.raises(TypeError, match=match):
        app.command("show")(handler)


def test_bool_collection_positional_rejected():
    app = App("demo")

    def handler(flags: Annotated[list[bool], Argument(positional=True)]):
        pass

    with pytest.raises(ValueError, match="boolean positional"):
        app.command("show")(handler)


def test_collection_positional_must_be_last():
    app = App("demo")

    def handler(
        files: Annotated[list[str], Argument(positional=True)],
        name: Annotated[str, Argument(positional=True)] = "x",
    ):
        pass

    with pytest.raises(ValueError, match="last argument"):
        app.command("show")(handler)


def test_scalar_behavior_unchanged():
    app = App("demo")
    received = []

    @app.command("show")
    def show(name: str = "world", count: int = 1, debug: bool = False):
        received.append((name, count, debug))

    assert run(app, ["show", "--name", "a,b", "--count", "2", "--debug"])[0] == 0
    assert received == [("a,b", 2, True)]

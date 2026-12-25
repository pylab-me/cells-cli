import os
from io import StringIO
from typing import Annotated

import pytest

from cells.cli import (
    Argument,
    Banner,
    ColorChoice,
    Session,
    find_env_files,
    format_human_int,
    get_env,
    is_env_true,
    load_env_file,
    load_env_files,
    parse_bool,
    parse_env_file,
    parse_human_int,
    parse_human_int_or_default,
)
from cells.cli.app import App


class TTY(StringIO):
    def isatty(self):
        return True


def run(app, args, *, env=None, text="", tty=False, machine=False):
    stream = TTY if tty else StringIO
    s = Session(stream(text), stream(), color=ColorChoice.NEVER, banner=app.banner)
    err = StringIO()
    code = app.run(
        args, session=s, environ={} if env is None else env, error_output=err, machine=machine
    )
    return code, s.output.getvalue(), err.getvalue()


def app_fixture(**kwargs):
    results = []
    app = App("demo", version="0.2.0", banner=Banner("DEMO BANNER"), **kwargs)

    @app.command("server start", description="Start a server")
    def start(
        session: Session,
        limit: Annotated[
            int,
            Argument(
                short="-l",
                env="LIMIT",
                config="server.limit",
                parse=parse_human_int,
                help="Buffer size",
            ),
        ] = "64Ki",
        debug: bool = Argument(default=False, env="DEBUG"),
    ):
        results.append((limit, debug))
        session.print_message(f"{limit}:{debug}")

    return app, results


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("64Ki", 65536),
        ("64K", 64000),
        ("1.5Mi", 1572864),
        ("9007199254740993", 9007199254740993),
        ("9007199254740993K", 9007199254740993000),
        ("0.1Ki", 102),
        (2.5, 2),
    ],
)
def test_human_int(raw, expected):
    assert parse_human_int(raw) == expected


@pytest.mark.parametrize("raw", ["", "-1", "NaN", "1e3", "64KB", True, float("inf"), float("nan")])
def test_invalid_quantity(raw):
    with pytest.raises(ValueError):
        parse_human_int(raw)


@pytest.mark.parametrize(
    "raw,expected",
    [("yes", True), ("disabled", False), ("0", False), ("TRUE", True), (False, False)],
)
def test_boolean(raw, expected):
    assert parse_bool(raw) is expected


def test_boolean_rejects_typo():
    with pytest.raises(ValueError):
        parse_bool("flase")


def test_format():
    assert format_human_int(64000) == "64K"
    assert format_human_int(1500) == "1.5K"
    assert format_human_int(9007199254740993000) == "9007.2P"


def test_precedence(tmp_path):
    f = tmp_path / "a.env"
    f.write_text("LIMIT=4Ki\nDEBUG=enabled\n")
    g = tmp_path / "b.env"
    g.write_text("LIMIT=5Ki\n")
    config = tmp_path / "config.toml"
    config.write_text('[server]\nlimit="3Ki"\n')
    app, values = app_fixture(env_files=[f, g], config=config)
    assert run(app, ["server", "start", "-l", "2Ki", "--no-debug"], env={"LIMIT": "1Ki"})[0] == 0
    assert values[-1] == (2048, False)
    assert run(app, ["server", "start"], env={"LIMIT": "1Ki"})[0] == 0
    assert values[-1] == (1024, True)
    assert run(app, ["server", "start"])[0] == 0
    assert values[-1] == (5120, True)
    app, values = app_fixture(config=config)
    assert run(app, ["server", "start"])[0] == 0
    assert values[-1] == (3072, False)
    app, values = app_fixture()
    assert run(app, ["server", "start"])[0] == 0
    assert values[-1] == (65536, False)


def test_invalid_source_no_fallback():
    app, values = app_fixture(config={"server": {"limit": "3Ki"}})
    code, out, err = run(app, ["server", "start"], env={"LIMIT": "typo"})
    assert code == 2 and "(environment)" in err and not values
    assert run(app, ["server", "start", "--limit", "1Ki"], env={"LIMIT": "typo"})[0] == 0
    assert values == [(1024, False)]


def test_menu_and_direct_same_handler():
    app, values = app_fixture()
    assert run(app, ["server", "start", "--limit", "2Ki", "--debug"])[0] == 0
    code, out, err = run(app, [], tty=True, text="1\nwrong\n2Ki\nyes\nq\n")
    assert code == 0 and values == [(2048, True), (2048, True)]
    assert "Invalid value" in out and out.count("DEMO BANNER") == 1
    assert not err


def test_menu_defaults_do_not_roundtrip():
    app = App("demo")
    received = []

    def parse(v):
        if v != "small":
            raise ValueError("expected small")
        return 7

    @app.command("start")
    def start(size: int = Argument(default="small", parse=parse)):
        received.append(size)

    assert run(app, [], tty=True, text="1\n\nq\n")[0] == 0
    assert received == [7]


def test_help_version_and_nested_group(tmp_path):
    app, _ = app_fixture(env_files=[tmp_path / "missing.env"])
    code, out, err = run(app, ["server", "start", "--help"])
    assert code == 0 and "env: LIMIT" in out and "config: server.limit" in out and not err
    assert run(app, ["--version"]) == (0, "0.2.0\n", "")
    assert "start" in run(app, ["server"])[1]
    assert "DEMO BANNER" in run(app, [])[1]
    assert run(app, ["server", "start"])[0] == 2


def test_required_and_machine():
    app = App("demo")
    received = []

    @app.command("greet")
    def greet(name: str = Argument(positional=True)):
        received.append(name)

    assert run(app, ["greet"])[0] == 2
    assert run(app, ["greet"], tty=True, machine=True, text="Ada\n")[0] == 2
    assert not received
    assert run(app, ["greet"], tty=True, text="Ada\n")[0] == 0
    assert run(app, ["greet", "Ada"])[0] == 0
    assert received == ["Ada", "Ada"]
    for cancelled in ("q\n", "qq\n", ""):
        assert run(app, ["greet"], tty=True, text=cancelled)[0] == 130
    assert received == ["Ada", "Ada"]


def test_handler_exception_propagates():
    app = App("demo")

    @app.command("start")
    def start():
        raise ValueError("business failed")

    with pytest.raises(ValueError, match="business failed"):
        run(app, ["start"])


def test_env_helpers(tmp_path, monkeypatch):
    monkeypatch.delenv("CELLS_TEST_KEY", raising=False)
    f = tmp_path / "a.env"
    f.write_text('# comment\nexport CELLS_TEST_KEY="yes"\nVALUE=literal#hash\n')
    g = tmp_path / "b.env"
    g.write_text("CELLS_TEST_KEY=no\n")
    assert parse_env_file(f)["VALUE"] == "literal#hash"
    assert find_env_files(tmp_path) == [f, g]
    assert load_env_files(tmp_path, update_process_env=False)["CELLS_TEST_KEY"] == "yes"
    assert (
        load_env_files(tmp_path, override=True, update_process_env=False)["CELLS_TEST_KEY"] == "no"
    )
    assert get_env("CELLS_TEST_KEY") is None
    load_env_file(f)
    assert is_env_true("CELLS_TEST_KEY")
    load_env_file(g)
    assert get_env("CELLS_TEST_KEY") == "yes"
    load_env_file(g, override=True)
    assert get_env("CELLS_TEST_KEY") == "no"
    assert parse_human_int_or_default("bad", 9) == 9
    assert parse_human_int_or_default("1Ki", 9) == 1024


def test_no_implicit_environment_mutation(tmp_path, monkeypatch):
    monkeypatch.delenv("LIMIT", raising=False)
    f = tmp_path / "a.env"
    f.write_text("LIMIT=8Ki\n")
    app, values = app_fixture(env_files=[f])
    assert run(app, ["server", "start"])[0] == 0
    assert values[-1][0] == 8192 and "LIMIT" not in os.environ


def test_strict_env(tmp_path):
    f = tmp_path / ".env"
    f.write_text("broken line\n")
    assert parse_env_file(f) == {}
    with pytest.raises(ValueError, match="expected KEY=VALUE"):
        parse_env_file(f, strict=True)


def test_explicit_empty_and_zero_values_win():
    app = App("demo", config={"value": "fallback", "count": 5})
    received = []

    @app.command("show")
    def show(
        value: str = Argument(env="VALUE", config="value"),
        count: int = Argument(env="COUNT", config="count"),
    ):
        received.append((value, count))

    assert run(app, ["show"], env={"VALUE": "", "COUNT": "0"})[0] == 0
    assert received == [("", 0)]
    assert run(app, ["show", "--value", "", "--count", "0"])[0] == 0
    assert received == [("", 0), ("", 0)]


def test_direct_handler_cancellation():
    app = App("demo")

    @app.command("ask")
    def ask(session: Session):
        session.ask_text("Name")

    assert run(app, ["ask"], tty=True, text="q\n")[0] == 130
    assert run(app, ["ask"], tty=True, text="Ada\n")[0] == 0


def test_menu_cancel_is_navigation():
    app = App("demo")

    @app.command("ask")
    def ask(session: Session):
        session.ask_text("Name")

    code, out, err = run(app, [], tty=True, text="1\nq\nq\n")
    assert code == 0
    assert "Action cancelled" in out
    assert "q/qq=exit" in out
    assert "q=exit · qq=exit" not in out
    assert not err


def test_environment_predicate_and_strict_converter(monkeypatch):
    monkeypatch.delenv("CELLS_BOOL", raising=False)
    assert is_env_true("CELLS_BOOL", default=True)
    monkeypatch.setenv("CELLS_BOOL", "typo")
    assert not is_env_true("CELLS_BOOL", default=True)
    with pytest.raises(ValueError):
        parse_bool("typo")
    assert parse_human_int_or_default(None, 9) == 9
    assert parse_human_int_or_default(0, 9) == 0


@pytest.mark.parametrize(
    "source_order,expected",
    [
        (("cli", "env", "dotenv", "config", "default"), (1024, True)),
        (("cli", "config", "dotenv", "env", "default"), (3072, False)),
        (("cli", "dotenv", "env", "config", "default"), (5120, False)),
        (("cli", "env", "config", "default"), (1024, True)),
        (("cli", "config", "default"), (3072, False)),
        (("cli", "default"), (65536, False)),
    ],
)
def test_source_order(tmp_path, source_order, expected):
    dotenv = tmp_path / "app.env"
    dotenv.write_text("LIMIT=5Ki\nDEBUG=disabled\n")
    config = tmp_path / "app.toml"
    config.write_text('[server]\nlimit="3Ki"\n')
    app, values = app_fixture(env_files=[dotenv], config=config, source_order=source_order)
    env = {"LIMIT": "1Ki", "DEBUG": "enabled"}
    assert run(app, ["server", "start"], env=env)[0] == 0
    assert values[-1] == expected
    assert run(app, [], env=env, tty=True, text="1\n\n\nq\n")[0] == 0
    assert values[-1] == expected
    assert run(app, ["server", "start", "-l", "2Ki", "--no-debug"], env=env)[0] == 0
    assert values[-1] == (2048, False)


def test_excluded_sources_are_not_loaded(tmp_path):
    app, values = app_fixture(
        env_files=[tmp_path / "missing.env"],
        config={"server": {"limit": "3Ki"}},
        source_order=("cli", "env", "config", "default"),
    )
    assert run(app, ["server", "start"])[0] == 0
    assert values[-1] == (3072, False)
    assert run(app, ["server", "start"], env={"LIMIT": "1Ki"})[0] == 0
    assert values[-1] == (1024, False)
    app, values = app_fixture(
        config=tmp_path / "missing.toml", source_order=("cli", "env", "default")
    )
    assert run(app, ["server", "start"])[0] == 0
    assert values[-1] == (65536, False)


def test_custom_order_invalid_winner(tmp_path):
    dotenv = tmp_path / "app.env"
    dotenv.write_text("LIMIT=typo\n")
    app, values = app_fixture(
        env_files=[dotenv],
        config={"server": {"limit": "3Ki"}},
        source_order=("cli", "dotenv", "config", "env", "default"),
    )
    code, _, err = run(app, ["server", "start"], env={"LIMIT": "1Ki"})
    assert code == 2 and "(env file)" in err and not values
    assert run(app, ["server", "start", "-l", "2Ki"], env={"LIMIT": "1Ki"})[0] == 0
    assert values[-1] == (2048, False)


@pytest.mark.parametrize(
    "source_order",
    [
        (),
        ("env", "cli", "default"),
        ("cli", "default", "env"),
        ("cli", "env", "env", "default"),
        ("cli", "unknown", "default"),
        ("cli", "default", "default"),
    ],
)
def test_invalid_source_order(source_order):
    with pytest.raises(ValueError, match="source_order"):
        App("demo", source_order=source_order)


def test_source_order_requires_tuple():
    with pytest.raises(TypeError, match="source_order"):
        App("demo", source_order=["cli", "env", "default"])


def test_default_command_single_command_root_arguments():
    app = App("backup", version="1.0", default_command="run")
    received = []

    @app.command("run", description="Run a backup")
    def run_backup(
        path: str = Argument(positional=True, default="."),
        keep: int = Argument(default=7),
    ):
        received.append((path, keep))
        return 1

    # Zero arguments run the command, interactively or not: no menu, no help.
    assert run(app, [])[0] == 1
    assert run(app, [], tty=True)[0] == 1
    # Options and positionals live on the root parser.
    assert run(app, ["/data", "--keep", "3"])[0] == 1
    assert received == [(".", 7), (".", 7), ("/data", 3)]
    # Help and version stay parser exits; the handler does not run.
    code, out, _ = run(app, ["--help"])
    assert code == 0 and "--keep" in out
    assert run(app, ["--version"]) == (0, "1.0\n", "")
    assert len(received) == 3
    # Unknown root options are usage errors, not a menu fallback.
    assert run(app, ["--bogus"])[0] == 2


def test_default_command_multi_command_bare_invocation():
    app = App("demo", default_command="status")
    received = []

    @app.command("status")
    def status():
        received.append("status")

    @app.command("deploy")
    def deploy():
        received.append("deploy")

    # Bare invocation dispatches the default even on a terminal.
    assert run(app, [], tty=True)[0] == 0
    assert run(app, [])[0] == 0
    # Explicit subcommands keep working.
    assert run(app, ["deploy"])[0] == 0
    assert run(app, ["status"])[0] == 0
    assert received == ["status", "status", "deploy", "status"]


def test_default_command_machine_missing_required_is_usage_error():
    app = App("backup", default_command="run")
    received = []

    @app.command("run")
    def run_backup(path: str = Argument(positional=True)):
        received.append(path)

    assert run(app, [], machine=True)[0] == 2
    assert not received
    assert run(app, ["/data"], machine=True)[0] == 0
    assert received == ["/data"]


def test_default_command_must_be_registered():
    app = App("demo", default_command="missing")

    @app.command("status")
    def status():
        pass

    with pytest.raises(ValueError, match="default_command"):
        run(app, [])

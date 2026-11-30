from io import StringIO

import pytest

from cells.cli import (
    Argument,
    ArgumentSpec,
    Banner,
    BannerPolicy,
    BannerStyle,
    ColorChoice,
    EntryMode,
    MenuItem,
    MenuSpec,
    PromptFlow,
    PromptInterruptError,
    Session,
    Table,
    Tone,
    display_width,
    kv,
    render_kv_rows,
    run_action,
    strip_ansi,
    truncate_middle,
    wrap_text,
)


class Terminal(StringIO):
    def isatty(self):
        return True


def session(script="", *, tty=False, **kwargs):
    stream = Terminal if tty else StringIO
    return Session(stream(script), stream(), **kwargs)


def spec():
    return MenuSpec("Demo", [MenuItem("1", "greet", "Greet", "Say hello", ("g",))])


@pytest.mark.parametrize("token", ["1", "GREET", "Greet", "g"])
def test_menu_matching(token):
    s = session(token + "\n", color=ColorChoice.NEVER)
    assert s.run_menu(spec()).key == "greet"


def test_menu_ambiguous_and_reserved():
    with pytest.raises(ValueError):
        MenuSpec("X", [MenuItem("1", "a", "A"), MenuItem("2", "b", "B", aliases=("a",))])
    with pytest.raises(ValueError):
        MenuSpec("X", [MenuItem("1", "quit", "Quit")])


def test_menu_retry():
    s = session("bogus\n1\n")
    assert s.run_menu(spec()).key == "greet"
    assert "Unknown selection" in s.output.getvalue()


@pytest.mark.parametrize(
    "token,flow",
    [
        ("q", PromptFlow.BACK),
        ("back", PromptFlow.BACK),
        ("cancel", PromptFlow.BACK),
        ("qq", PromptFlow.QUIT_ALL),
        ("quit", PromptFlow.QUIT_ALL),
        ("exit", PromptFlow.QUIT_ALL),
        ("", PromptFlow.QUIT_ALL),
    ],
)
def test_navigation(token, flow):
    s = session(token + "\n" if token else "")
    with pytest.raises(PromptInterruptError) as exc:
        s.ask_text("Name")
    assert exc.value.flow is flow


def test_prompt_default_retry_and_validation():
    s = session("\nnope\n42\n\n2\n")
    assert s.ask_text("Name", "Ada") == "Ada"
    assert s.ask_parsed("Count", int) == 42
    assert s.ask_yes_no("Continue", True)
    assert s.select_one("Server", ["A", "B"]) == "B"
    assert "Invalid value" in s.output.getvalue()


def test_stale_default_validated():
    s = session("\n12\n")
    assert s.ask_parsed("Port", int, default="bad") == 12


def test_session_shared_channels():
    s = session("1\nq\n1\nAda\nqq\n", color=ColorChoice.NEVER)

    def action(key, current):
        assert key == "greet" and current is s
        current.print_message("Hello " + current.ask_text("Name"), Tone.GOOD)

    assert s.run_menu_loop(spec(), action) is PromptFlow.QUIT_ALL
    assert "Hello Ada" in s.output.getvalue()
    assert "Action cancelled" in s.output.getvalue()
    assert "\x1b" not in s.output.getvalue()


def test_handler_failure_propagates():
    s = session("1\n")

    def action(key, current):
        raise RuntimeError("failure")

    with pytest.raises(RuntimeError, match="failure"):
        s.run_menu_loop(spec(), action)


@pytest.mark.parametrize(
    "value,width",
    [
        ("", 0),
        ("plain ASCII 123", 15),
        ("A\x00\x7fB", 2),
        ("服务器", 6),
        ("ＡＢＣ", 6),
        ("A·Ω", 3),
        ("a\tb\n", 2),
        ("e\u0301\u0327", 1),
        ("\u1100\u1161\u11a8", 2),
        ("🇭🇰", 2),
        ("👍🏽", 2),
        ("✈\ufe0f", 2),
        ("✈\ufe0e", 1),
        ("1\ufe0f\u20e3", 2),
        ("A👩‍💻中", 5),
        ("e\u0301", 1),
        ("👨‍👩‍👧‍👦", 2),
        ("\x1b[32mOK\x1b[0m", 2),
        ("\x1b]8;;https://example.com\x07link\x1b]8;;\x07", 4),
    ],
)
def test_display_width(value, width):
    assert display_width(value) == width


def test_text_geometry():
    assert truncate_middle("abcdefghij", 5) == "ab…ij"
    assert truncate_middle("e\u0301abc", 1) == "e\u0301"
    assert wrap_text("hello world", 5) == ["hello", "world"]
    assert wrap_text("你好世界", 4) == ["你好", "世界"]
    assert wrap_text("x\n\ny", 4) == ["x", "", "y"]
    assert wrap_text("\x1b[31m你好世界\x1b[0m", 4) == ["你好", "世界"]
    assert truncate_middle("👨‍👩‍👧‍👦abc", 2) == "👨‍👩‍👧‍👦"


def test_tables():
    table = Table(["名称", "STATE"])
    table.add_row(["abc", "\x1b[32mOK\x1b[0m"])
    table.add_row(["服务器", "ready"])
    lines = table.render().splitlines()
    assert len({display_width(line) for line in lines}) == 1
    assert "\x1b" not in table.render()
    assert "\x1b" in table.render(color=True)
    assert render_kv_rows([kv("名称", "a"), kv("x", "b")]) == "名称  a\nx     b"


def test_color_policy(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("CLICOLOR_FORCE", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    assert session(tty=True).color_enabled
    assert not session().color_enabled
    monkeypatch.setenv("CLICOLOR_FORCE", "1")
    assert session().color_enabled
    monkeypatch.setenv("NO_COLOR", "")
    assert not session(tty=True).color_enabled
    assert session(color=ColorChoice.ALWAYS).color_enabled
    assert not session(color=ColorChoice.NEVER).color_enabled


@pytest.mark.parametrize("style", list(BannerStyle))
def test_banner_width(style):
    b = Banner(
        "你好 CLI",
        subtitle="An example application",
        version="1.0",
        style=style,
        artwork="CLI\n***",
    )
    for width in (8, 12, 24, 80):
        rendered = b.render(width=width, color=True)
        assert all(display_width(line) <= width for line in rendered.splitlines())
        assert "1.0" in strip_ansi(rendered)


def test_banner_lifecycle():
    s = session(tty=True, banner=Banner("CLI"), color=ColorChoice.NEVER)
    assert s.output.getvalue() == ""
    assert not s.show_banner(mode=EntryMode.DIRECT)
    assert not s.show_banner(mode=EntryMode.HELP)
    assert not s.show_banner(mode=EntryMode.MACHINE)
    assert s.show_banner(mode=EntryMode.INTERACTIVE)
    assert not s.show_banner(mode=EntryMode.INTERACTIVE)
    assert s.output.getvalue().count("CLI") == 1


def test_banner_pipe_and_policy():
    b = Banner("CLI", style=BannerStyle.BLOCK)
    s = session(banner=b, color=ColorChoice.ALWAYS)
    assert s.show_banner(mode=EntryMode.FALLBACK_HELP)
    assert s.output.getvalue() == "CLI\n"
    s = session(banner=b, banner_policy=BannerPolicy.NEVER)
    assert not s.show_banner(mode=EntryMode.INTERACTIVE)
    s = session(banner=b, banner_policy=BannerPolicy.ALWAYS)
    assert not s.show_banner(mode=EntryMode.MACHINE)
    assert not s.show_banner(mode=EntryMode.VERSION)
    assert s.show_banner(mode=EntryMode.DIRECT)


@pytest.mark.parametrize("glyph", ["🇭🇰", "👍🏽", "✈️", "1️⃣", "👩‍💻"])
def test_emoji_layout_preserves_graphemes(glyph):
    assert truncate_middle(glyph + "abc", 2) == glyph
    assert wrap_text(glyph + "中", 2) == [glyph, "中"]


def test_run_action_status():
    s = session("q\n")
    assert run_action(lambda: s.ask_text("Name")) == 130
    assert run_action(lambda: None) == 0


def test_argument_cli_name():
    assert ArgumentSpec("server_port", int, Argument()).cli_name == "--server-port"
    assert ArgumentSpec("server_port", int, Argument(positional=True)).cli_name == "server_port"


def test_table_recomputes_widths_after_mutation():
    table = Table(["A", "B"])
    table.add_row(["x"])
    assert table.render() == "A  B\n-  -\nx   "
    table.add_row(["你好", "\x1b[32mOK\x1b[0m", "ignored"])
    expected = "A     B \n----  --\nx       \n你好  OK"
    assert table.render() == expected
    assert strip_ansi(table.render(color=True)) == expected


def test_kv_rows_preserve_alignment_with_ansi_and_unicode():
    rows = [kv("\x1b[32m名称\x1b[0m", "a"), kv("x", "\x1b[31mb\x1b[0m")]
    assert render_kv_rows(rows) == "名称  a\nx     b"
    assert strip_ansi(render_kv_rows(rows, color=True)) == render_kv_rows(rows)

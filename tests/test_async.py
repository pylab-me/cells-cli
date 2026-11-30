import asyncio
from io import StringIO

import pytest

from cells.cli import Argument, Session
from cells.cli.app import App


class Terminal(StringIO):
    def isatty(self):
        return True


def test_async_direct_and_menu_share_handler_and_loop():
    app = App("demo")
    calls = []

    @app.command("refresh")
    async def refresh(count: int = 1):
        await asyncio.sleep(0)
        calls.append((asyncio.get_running_loop(), count))
        return 7

    assert app.run(["refresh", "--count", "2"], session=Session(StringIO(), StringIO())) == 7
    assert calls[0][0].is_closed()
    session = Session(Terminal("1\n3\n1\n4\nq\n"), Terminal())
    assert app.run([], session=session) == 0
    assert [count for _, count in calls] == [2, 3, 4]
    assert calls[1][0] is calls[2][0]
    assert calls[1][0].is_closed()
    assert "Command exited with status 7." in session.output.getvalue()


def test_sync_handler_can_own_its_own_asyncio_run():
    app = App("demo")

    async def work():
        await asyncio.sleep(0)
        return 5

    @app.command()
    def refresh():
        return asyncio.run(work())

    assert app.run(["refresh"], session=Session(StringIO(), StringIO())) == 5


def test_embedded_async_uses_host_loop_and_preserves_cancellation():
    app = App("demo")
    loops = []

    @app.command()
    async def refresh():
        loops.append(asyncio.get_running_loop())
        await asyncio.sleep(0)
        return 4

    @app.command()
    async def abort_job():
        raise asyncio.CancelledError

    async def host():
        loop = asyncio.get_running_loop()
        session = Session(StringIO(), StringIO())
        assert await app.run_async(["refresh"], session=session) == 4
        assert loops == [loop]
        assert not loop.is_closed()
        with pytest.raises(asyncio.CancelledError):
            await app.run_async(["abort-job"], session=session)
        with pytest.raises(RuntimeError, match="run_async"):
            app.run(["refresh"], session=session)

    asyncio.run(host())


def test_async_handler_failure_propagates():
    app = App("demo")

    @app.command()
    async def fail():
        raise ValueError("handler failed")

    with pytest.raises(ValueError, match="handler failed"):
        app.run(["fail"], session=Session(StringIO(), StringIO()))


def test_machine_and_embedded_explicit_prompts_are_rejected():
    app = App("demo")

    @app.command()
    async def ask(session: Session):
        session.ask_text("Name")

    session = Session(Terminal("Ada\n"), Terminal())
    err = StringIO()
    assert app.run(["ask"], session=session, machine=True, error_output=err) == 2
    assert session.input.tell() == 0
    assert "interactive input is disabled" in err.getvalue()
    assert session.interactive

    async def host():
        assert await app.run_async(["ask"], session=session, error_output=err) == 2
        assert session.input.tell() == 0
        assert session.interactive

    asyncio.run(host())


def test_embedded_never_prompts_for_missing_values():
    app = App("demo")

    @app.command()
    async def refresh(name: str = Argument(positional=True)):
        raise AssertionError("missing argument must not dispatch")

    session = Session(Terminal("Ada\n"), Terminal())
    err = StringIO()

    async def host():
        assert await app.run_async(["refresh"], session=session, error_output=err) == 2
        assert await app.run_async([], session=session, error_output=err) == 0
        assert session.input.tell() == 0
        assert "missing required argument name" in err.getvalue()

    asyncio.run(host())

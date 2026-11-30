import subprocess
import sys
from importlib.metadata import version

from cells.cli import __version__


def test_presentation_import_does_not_load_parser():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from cells.cli import Banner, Argument; "
            "assert 'argparse' not in sys.modules; "
            "assert 'cells.cli.app' not in sys.modules; "
            "assert 'cells.cli.parser' not in sys.modules; "
            "from cells.cli.app import App; assert 'argparse' in sys.modules",
        ],
        check=True,
    )


def test_package_version():
    assert __version__ == version("cells-cli")

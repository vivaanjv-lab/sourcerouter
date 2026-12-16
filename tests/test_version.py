"""The version number has to be one number in three places, or an upgrade silently does nothing.

`pip install -U` compares versions, so a package whose `pyproject.toml` still says 0.3.0 while the code
has moved is reported as "already satisfied" and left alone. That happened: a routing fix shipped and
reached nobody until the user was told to `--force-reinstall`.
"""
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_the_two_version_strings_agree():
    import sourcerouter
    pyproject = (ROOT / "pyproject.toml").read_text()
    declared = re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1)
    assert declared == sourcerouter.__version__


def test_the_version_looks_like_a_version():
    import sourcerouter
    assert re.fullmatch(r"\d+\.\d+\.\d+", sourcerouter.__version__)


def test_the_cli_prints_it(capsys):
    from sourcerouter.cli import main
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    import sourcerouter
    assert sourcerouter.__version__ in capsys.readouterr().out

from __future__ import annotations

import importlib
import subprocess
import sys
from typing import TYPE_CHECKING

import helperbot
import helperbot.application
import helperbot.domain
import helperbot.infrastructure
from helperbot import __main__ as main_module

if TYPE_CHECKING:
    import pytest


def test_helperbot_imports() -> None:
    module = importlib.import_module("helperbot")
    assert hasattr(module, "__version__")
    assert isinstance(module.__version__, str)
    assert module.__version__


def test_layer_packages_are_importable() -> None:
    assert helperbot.domain is not None
    assert helperbot.application is not None
    assert helperbot.infrastructure is not None


def test_main_default_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    monkey_argv = ["helperbot"]
    original = sys.argv
    sys.argv = monkey_argv
    try:
        exit_code = main_module.main()
    finally:
        sys.argv = original
    captured = capsys.readouterr()
    assert exit_code == 0
    assert helperbot.__version__ in captured.out


def test_main_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    original = sys.argv
    sys.argv = ["helperbot", "--version"]
    try:
        exit_code = main_module.main()
    finally:
        sys.argv = original
    captured = capsys.readouterr()
    assert exit_code == 0
    assert helperbot.__version__ in captured.out


def test_main_module_invocation_via_subprocess() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "helperbot", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert helperbot.__version__ in result.stdout

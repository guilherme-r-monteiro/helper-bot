from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _python_dir() -> Path:
    return Path(__file__).resolve().parents[2]


def _lint_imports_script() -> Path:
    return Path(sys.executable).parent / "lint-imports"


def test_lint_imports_succeeds_on_current_scaffold() -> None:
    result = subprocess.run(
        [str(_lint_imports_script())],
        cwd=_python_dir(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"lint-imports failed (exit {result.returncode}):\n"
        f"--- stdout ---\n{result.stdout}\n"
        f"--- stderr ---\n{result.stderr}"
    )
    assert "Contracts: 2 kept, 0 broken." in result.stdout


def test_layer_violation_is_detected() -> None:
    project = _python_dir()
    smuggle = project / "src" / "helperbot" / "domain" / "_layer_violation_probe.py"
    smuggle.write_text(
        "from helperbot import infrastructure as _infra\n\n_ = _infra\n",
        encoding="utf-8",
    )
    try:
        result = subprocess.run(
            [str(_lint_imports_script())],
            cwd=project,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        smuggle.unlink()
    assert result.returncode != 0, (
        "lint-imports should fail when domain imports infrastructure, but exited 0.\n"
        f"--- stdout ---\n{result.stdout}\n"
        f"--- stderr ---\n{result.stderr}"
    )
    assert "BROKEN" in result.stdout.upper()

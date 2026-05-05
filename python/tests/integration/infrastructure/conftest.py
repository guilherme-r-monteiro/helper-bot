from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter

if TYPE_CHECKING:
    from collections.abc import Iterator

REPO_ROOT = Path(__file__).resolve().parents[4]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"


@pytest.fixture(scope="session")
def bridge_script_path() -> Path:
    if not BRIDGE_SCRIPT.exists():
        pytest.skip(f"engine-bridge.js not found at {BRIDGE_SCRIPT}")
    return BRIDGE_SCRIPT


@pytest.fixture(scope="session")
def node_executable() -> str:
    node_path = shutil.which("node")
    if node_path is None:
        pytest.skip("node executable not found in PATH")
    return node_path


@pytest.fixture
def headless_engine(
    node_executable: str,
    bridge_script_path: Path,
) -> Iterator[HeadlessEngineAdapter]:
    adapter = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
    )
    try:
        with adapter:
            yield adapter
    finally:
        adapter.shutdown()

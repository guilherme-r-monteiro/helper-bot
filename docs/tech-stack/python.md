# Python — Tech Stack Reference

**Pinned version:** Python 3.12 (latest stable; ample PyTorch + ONNX support; type-hint coverage we want).
**Fetched:** 2026-05-05
**Canonical docs:** <https://docs.python.org/3.12/>

---

## Why Python

Bot training (PyTorch) lives here. The Node side speaks ONNX at inference time. Python is never in the live-play hot path.

## Project tooling

| Tool | Version | Purpose | Canonical docs |
|------|---------|---------|----------------|
| **uv** | latest | Dependency + venv manager (much faster than pip/poetry; lockfile is `uv.lock`) | <https://docs.astral.sh/uv/> |
| **ruff** | latest | Linter + formatter (replaces flake8 + black + isort) | <https://docs.astral.sh/ruff/> |
| **mypy** | latest | Static type checker (strict mode in domain + application layers) | <https://mypy.readthedocs.io/> |
| **pytest** | 9.x | Test runner — see `pytest.md` | — |
| **pre-commit** | latest | Git hook runner (ruff, mypy, pytest fast subset) | <https://pre-commit.com/> |

## Project-specific patterns

- **Strict typing in domain + application layers.** `mypy --strict` for `python/src/helperbot/domain/**` and `python/src/helperbot/application/**`. Infrastructure layer can be looser when wrapping untyped Node IPC.
- **No comments.** Per global CLAUDE.md, never write code comments. Self-documenting names + types only. Exception: `# type: ignore[code]` when strictly required.
- **Imports go top-of-file, sorted by ruff.** No conditional imports inside functions.
- **Logging:** `structlog` for structured logs; never `print()` in committed code (CI lints it out).

## Gotchas

- **Reproducibility:** Setting `torch.manual_seed(N)` is not enough on its own. See `pytorch.md` for the full seeding recipe.
- **Subprocess to Node:** Encoding mismatches are the #1 footgun. Always `text=True, encoding="utf-8"` and pin `LANG=C.UTF-8` in the subprocess env.
- **Path handling:** `pathlib.Path` only, never raw strings. CI runs on Linux; macOS dev OK; Windows untested.

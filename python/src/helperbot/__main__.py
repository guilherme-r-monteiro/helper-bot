from __future__ import annotations

import sys

from helperbot import __version__
from helperbot.infrastructure.cli.coverage_check import run as run_coverage_check
from helperbot.infrastructure.cli.evaluate_cmd import run as run_evaluate
from helperbot.infrastructure.cli.replay_cmd import run as run_replay


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--version":
        sys.stdout.write(f"helperbot {__version__}\n")
        return 0
    if args and args[0] == "coverage-check":
        return run_coverage_check(args[1:])
    if args and args[0] == "replay":
        return run_replay(args[1:])
    if args and args[0] == "evaluate":
        return run_evaluate(args[1:])
    if args and args[0] == "train":
        from helperbot.infrastructure.cli.train_cmd import run as run_train  # noqa: PLC0415

        return run_train(args[1:])
    sys.stdout.write(f"helperbot {__version__}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

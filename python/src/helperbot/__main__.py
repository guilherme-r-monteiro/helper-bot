from __future__ import annotations

import sys

from helperbot import __version__


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--version":
        sys.stdout.write(f"helperbot {__version__}\n")
        return 0
    sys.stdout.write(f"helperbot {__version__}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

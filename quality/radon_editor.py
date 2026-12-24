"""Restrict the editor's per-file Radon requests to examples."""

import subprocess
import sys
from pathlib import Path

from scope import included


def main(args: list[str]) -> int:
    if args not in (["-v"], ["--version"]):
        if len(args) < 2 or args[0] not in ("cc", "mi", "raw"):
            return 2
        path = Path(args[1]).resolve()
        if not included(path, Path(__file__).resolve().parents[1]):
            print("{}")
            return 0
    return subprocess.call([sys.executable, "-m", "radon", *args])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Version string encoded in a paperful wheel or sdist filename."""

from __future__ import annotations

import sys
from pathlib import Path

from packaging.utils import InvalidWheelFilename, parse_sdist_filename, parse_wheel_filename


def artifact_version(path: str) -> str | None:
    """PEP 440 version from ``paperful-*.whl`` / ``paperful-*.tar.gz``, or None."""
    name = Path(path).name
    try:
        if name.endswith(".whl"):
            parsed = parse_wheel_filename(name)
            return str(parsed[1])
        if name.endswith(".tar.gz"):
            parsed = parse_sdist_filename(name)
            return str(parsed[1])
    except (InvalidWheelFilename, ValueError):
        return None
    return None


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 1:
        print("usage: artifact_version.py FILE", file=sys.stderr)
        return 2
    version = artifact_version(args[0])
    if version is None:
        return 1
    print(version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

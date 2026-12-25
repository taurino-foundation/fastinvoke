#!/usr/bin/env python3
"""Enforce the handwritten Python source line limit for FastInvoke."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

LIMIT = 300
UTILITY_EXCEPTION = "src/fastinvoke/_utils.py"
GENERATED_DIRS = {
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".superpowers",
    ".test-tmp",
    ".uv-cache",
    "node_modules",
    ".npm-cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
}


def violations(root: Path) -> list[str]:
    """Return over-limit or linked Python paths beneath the supplied project root."""
    if not root.is_dir():
        return [f"Project root does not exist: {root}"]

    failures: list[str] = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        folder = Path(current)
        linked_directories = [name for name in directories if (folder / name).is_symlink()]
        failures.extend(
            f"{folder / name}: symlink directories are not allowed" for name in linked_directories
        )
        directories[:] = sorted(
            name
            for name in directories
            if name not in GENERATED_DIRS
            and not name.startswith(".venv-")
            and name not in linked_directories
        )
        for filename in sorted(filenames):
            source = folder / filename
            relative = source.relative_to(root).as_posix()
            if source.suffix not in {".py", ".ts", ".js", ".mjs", ".mts"}:
                continue
            if source.is_symlink():
                failures.append(f"{relative}: symlinked Python files are not allowed")
                continue
            if relative == UTILITY_EXCEPTION:
                continue
            try:
                count = len(source.read_text(encoding="utf-8").splitlines())
            except OSError as error:
                failures.append(f"{relative}: could not read file ({error})")
                continue
            if count > LIMIT:
                failures.append(f"{relative}: {count} lines exceeds the {LIMIT}-line limit")
    return failures


def main(arguments: Sequence[str] | None = None) -> int:
    """Print policy violations and return a process status suitable for CI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    options = parser.parse_args(arguments)
    failures = violations(options.root.resolve())
    if failures:
        print("Python line-limit check failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print(f"Python line-limit check passed (maximum {LIMIT} lines per handwritten file).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

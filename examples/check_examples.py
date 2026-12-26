"""Run the offline cookbook from the repository root with uv run python examples/check_examples.py.

Each project runs in a separate interpreter so registry state, worker pools and
backend choices cannot leak across projects. Compare decoded results instead of
matching a success message. The interactive browser lab has a separate npm test.
"""

import json
import subprocess
import sys
from pathlib import Path

CASES = {
    "cli": {"minutes": 125, "display": "2h 05m"},
    "desktop": {"zoom": 150, "spoof": "VALIDATION_ERROR"},
    "inventory": {"remaining": 3, "rejected": "INVALID_PARAMS", "after": 3},
    "csv_import": {"rows": 2, "units": 12, "oversize": "FILE_TOO_LARGE"},
    "checkout": {"cents": 2575, "invalid": "VALIDATION_ERROR"},
    "notifications": ["accepted", "receipt:42", "closed"],
    "reporting": ["production", "fixture", "production"],
    "telemetry": {"station": "north", "mean": 21.5},
    "automation": {"published": ["report"], "failed": ["backup"]},
    "batch": {"busy": True, "completed": [1, 2]},
    "search": {"timeout": True, "recovered": "manual"},
    "plugins": {"commands": ["slug"], "params": ["title"], "value": "fast-invoke"},
}


def main() -> None:
    failures = []
    for name, expected in CASES.items():
        path = Path(__file__).resolve().parent / name / "main.py"
        try:
            child = subprocess.run(  # noqa: S603 - fixed local scripts only
                [sys.executable, "-I", str(path)], capture_output=True, timeout=30, check=False
            )
            if child.returncode or json.loads(child.stdout) != expected:
                raise ValueError((child.stderr or child.stdout).decode(errors="replace"))
        except (ValueError, subprocess.TimeoutExpired) as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}")
        else:
            print(f"PASS {name}")
    if failures:
        raise SystemExit(f"Failed: {', '.join(failures)}")
    print(f"{len(CASES)} offline projects passed")


if __name__ == "__main__":
    main()

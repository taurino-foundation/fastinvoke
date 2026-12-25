"""Tests for the repository's handwritten Python line-limit policy."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CHECKER = PROJECT_ROOT / "scripts" / "check_line_limits.py"


class LineLimitCheckerTests(unittest.TestCase):
    """Verify over-limit files fail and the single documented exception passes."""

    @classmethod
    def setUpClass(cls) -> None:
        """Keep checker fixtures inside the authorized project directory."""
        (PROJECT_ROOT / ".test-tmp").mkdir(exist_ok=True)

    def test_rejects_a_handwritten_file_over_300_lines(self) -> None:
        """Report the path and count when a regular Python file exceeds 300 lines."""
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT / ".test-tmp") as root:
            source = Path(root) / "src" / "fastinvoke" / "example.py"
            source.parent.mkdir(parents=True)
            source.write_text("x = 1\n" * 301, encoding="utf-8")
            result = subprocess.run(  # noqa: S603
                [sys.executable, str(CHECKER), root],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("301", result.stdout)
        self.assertIn("example.py", result.stdout)

    def test_allows_only_the_named_utils_exception(self) -> None:
        """Ignore only the permitted _utils.py file while checking its sibling."""
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT / ".test-tmp") as root:
            source_root = Path(root) / "src" / "fastinvoke"
            source_root.mkdir(parents=True)
            (source_root / "_utils.py").write_text("x = 1\n" * 301, encoding="utf-8")
            result = subprocess.run(  # noqa: S603
                [sys.executable, str(CHECKER), root],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ignores_uv_cache_sources(self) -> None:
        """Do not count third-party source archives stored in the local uv cache."""
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT / ".test-tmp") as root:
            vendored = Path(root) / ".uv-cache" / "archive" / "package.py"
            vendored.parent.mkdir(parents=True)
            vendored.write_text("x = 1\n" * 301, encoding="utf-8")
            result = subprocess.run(  # noqa: S603
                [sys.executable, str(CHECKER), root],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ignores_isolated_python_environments(self) -> None:
        """Do not count third-party sources in named Pydantic test environments."""
        with tempfile.TemporaryDirectory(dir=PROJECT_ROOT / ".test-tmp") as root:
            vendored = Path(root) / ".venv-pydantic1" / "Lib" / "site-packages" / "pkg.py"
            vendored.parent.mkdir(parents=True)
            vendored.write_text("x = 1\n" * 301, encoding="utf-8")
            result = subprocess.run(  # noqa: S603
                [sys.executable, str(CHECKER), root],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()

"""Tests for compatibility of dependency exceptions with Python built-ins."""

from __future__ import annotations

from fastinvoke.exceptions import DependencyTypeError


def test_dependency_type_error_remains_catchable_as_type_error() -> None:
    """Keep type mismatches compatible with callers catching TypeError."""
    assert issubclass(DependencyTypeError, TypeError)

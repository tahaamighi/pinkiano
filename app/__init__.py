"""Pinkiano application package."""
from __future__ import annotations

__all__ = ["main"]


def main() -> int:
    from .main import main as _run_main

    return _run_main()

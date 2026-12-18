"""Pinkiano - a small piano.

Based on OpenPiano (GPL-3.0-or-later, Copyright 2026 Justagwas).
Play with the computer keyboard, the mouse or a MIDI keyboard. Space = sustain pedal.
Left/Right = previous/next instrument (or favorite in Piano Only).
F1..F8 (customizable) = favorites. Ctrl+F = search. F12 = Piano Only.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))
for _pkg_root in (str(ROOT), str(BUNDLE)):
    if _pkg_root and _pkg_root not in sys.path:
        sys.path.insert(0, _pkg_root)

from app.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

"""Qt UI layer: themes, custom widgets, piano keyboard, dialogs, guide, and main studio window."""
from __future__ import annotations

from .dialogs import SettingsDialog
from .guide import FirstLaunchGuideDialog
from .main_window import MainWindow
from .piano import PIANO_HEIGHTS, PianoWidget
from .theme import (
    BLACK,
    WHITE,
    contrast_text,
    draw_vector_icon,
    paint_glass_background,
    style_sheet,
    theme_tokens,
)
from .widgets import (
    GlassComboBox,
    GlassWindow,
    LiveChordDisplay,
    NeuButton,
    ShortcutCaptureButton,
    VolumeIcon,
)

__all__ = [
    "BLACK",
    "FirstLaunchGuideDialog",
    "GlassComboBox",
    "GlassWindow",
    "LiveChordDisplay",
    "MainWindow",
    "NeuButton",
    "PIANO_HEIGHTS",
    "PianoWidget",
    "SettingsDialog",
    "ShortcutCaptureButton",
    "VolumeIcon",
    "WHITE",
    "contrast_text",
    "draw_vector_icon",
    "paint_glass_background",
    "style_sheet",
    "theme_tokens",
]

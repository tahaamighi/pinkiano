"""Application settings defaults (loaded from bundled JSON), validation, and persistence."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PySide6.QtGui import QKeySequence

from .i18n import THEMES, UI_LAYOUTS
from .paths import (
    SETTINGS_FILE,
    SOUNDFONT_EXTS,
    default_config_resource,
    ensure_data_dir,
    migrate_legacy_json,
)

LABEL_MODES = ("notes", "solfege", "german", "midi", "computer", "none")
OVERLAY_POSITION_UNSET = -32768

FALLBACK_DEFAULTS = {
    "language": "en",
    "theme": "premium",
    "ui_layout": "sidebar",
    "glass_alpha": 168,
    "gradient_animation": True,
    "piano_size": "small",
    "start_piano_only": False,
    "start_with_windows": False,
    "minimize_to_tray": False,
    "chord_overlay_enabled": False,
    "chord_overlay_size": "medium",
    "chord_overlay_font_size": 20,
    "chord_overlay_background": "#171A1F",
    "chord_overlay_text": "#F8F8FA",
    "chord_overlay_style": "modern",
    "chord_overlay_color_theme": "custom",
    "chord_overlay_opacity": 92,
    "chord_overlay_always_on_top": True,
    "chord_overlay_position_locked": False,
    "chord_overlay_x": OVERLAY_POSITION_UNSET,
    "chord_overlay_y": OVERLAY_POSITION_UNSET,
    "update_skipped_version": "",
    "first_launch_done": False,
    "volume": 100,
    "velocity": 100,
    "keep_awake": False,
    "label_mode": "notes",
    "remember": True,
    "bank": 0,
    "preset": 0,
    "soundfont": "",
    "saved_soundfonts": [],
    "audio_driver": "default",
    "audio_device": "default",
    "audio_engine_mode": "balanced",
    "midi_device": "default",
    "favorites": [],
    "favorite_shortcuts": ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8"],
    "favorite_prev_shortcut": "",
    "favorite_next_shortcut": "",
    "reverb_on": False,
    "reverb": 45,
    "reverb_room": 65,
    "reverb_damp": 40,
    "chorus_on": False,
    "chorus": 35,
    "chorus_depth": 45,
    "chorus_speed": 120,
    "brightness_on": False,
    "brightness": 85,
    "resonance_on": False,
    "resonance": 75,
    "vibrato_on": False,
    "vibrato": 40,
    "detune_on": False,
    "detune": 30,
    "envelope_on": False,
    "attack": 64,
    "release": 82,
    "pan_on": False,
    "pan": 64,
    "layer": False,
    "layer_bank": 0,
    "layer_preset": 48,
    "layer_volume": 70,
    "split": False,
    "split_note": 60,
    "left_bank": 0,
    "left_preset": 32,
    "left_volume": 90,
}


def _load_bundled_defaults() -> dict:
    """Read factory defaults packed inside app/core/default_settings.json (or exe)."""
    base = dict(FALLBACK_DEFAULTS)
    try:
        cfg_path = default_config_resource()
        if cfg_path.is_file():
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k in base and type(v) is type(base[k]):
                        base[k] = v
    except (OSError, ValueError):
        pass
    return base


DEFAULTS = _load_bundled_defaults()

RANGES = {
    "volume": (0, 100),
    "velocity": (1, 127),
    "glass_alpha": (50, 235),
    "chord_overlay_font_size": (12, 36),
    "chord_overlay_opacity": (20, 100),
    "reverb": (0, 127),
    "reverb_room": (0, 100),
    "reverb_damp": (0, 100),
    "chorus": (0, 127),
    "chorus_depth": (0, 100),
    "chorus_speed": (10, 500),
    "brightness": (0, 127),
    "resonance": (0, 127),
    "vibrato": (0, 127),
    "detune": (0, 127),
    "attack": (0, 127),
    "release": (0, 127),
    "pan": (0, 127),
    "layer_volume": (0, 127),
    "left_volume": (0, 127),
    "split_note": (37, 96),
}

MAIN, LAYER, LEFT = 0, 1, 2  # MIDI channels used inside the app
MAX_FAVORITE_SLOTS = 8


def normalize_shortcut_text(raw: str) -> str:
    """Normalize a single portable shortcut string; F12 is reserved for Piano Only."""
    if not isinstance(raw, str):
        return ""
    first = raw.split(",")[0].strip()
    if not first:
        return ""
    norm = QKeySequence(first).toString(QKeySequence.PortableText).split(",")[0].strip()
    candidate = norm or first
    if candidate.lower() == "f12":
        return ""
    return candidate


def sanitize_settings(raw: dict) -> dict:
    """Validate and normalize a settings dictionary (used for load & Save/Load All Settings)."""
    defaults = _load_bundled_defaults()
    data = dict(
        defaults,
        favorites=[],
        saved_soundfonts=[],
        favorite_shortcuts=list(defaults["favorite_shortcuts"]),
    )
    if isinstance(raw, dict):
        data.update(
            {
                k: v
                for k, v in raw.items()
                if k in defaults and type(v) is type(defaults[k])
            }
        )
    for key, (low, high) in RANGES.items():
        data[key] = min(high, max(low, data[key]))
    data["favorites"] = [
        x for x in data["favorites"] if isinstance(x, list) and len(x) == 2
    ]
    raw_sfs = data.get("saved_soundfonts", [])
    cleaned_sfs: list[str] = []
    seen_sfs: set[str] = set()
    if isinstance(raw_sfs, list):
        for item in raw_sfs:
            if isinstance(item, str) and item.strip():
                p = Path(item.strip())
                if p.suffix.lower() in SOUNDFONT_EXTS:
                    key = str(p).lower()
                    if key not in seen_sfs:
                        seen_sfs.add(key)
                        cleaned_sfs.append(str(p))
    data["saved_soundfonts"] = cleaned_sfs

    raw_shortcuts = data.get("favorite_shortcuts")
    if not isinstance(raw_shortcuts, list):
        data["favorite_shortcuts"] = list(defaults["favorite_shortcuts"])
    else:
        cleaned_sc: list[str] = []
        for idx in range(MAX_FAVORITE_SLOTS):
            if idx < len(raw_shortcuts) and isinstance(raw_shortcuts[idx], str):
                cleaned_sc.append(normalize_shortcut_text(raw_shortcuts[idx]))
            else:
                cleaned_sc.append(defaults["favorite_shortcuts"][idx])
        data["favorite_shortcuts"] = cleaned_sc
    data["favorite_prev_shortcut"] = normalize_shortcut_text(
        data.get("favorite_prev_shortcut", "")
    )
    data["favorite_next_shortcut"] = normalize_shortcut_text(
        data.get("favorite_next_shortcut", "")
    )
    data["language"] = "fa" if data.get("language") == "fa" else "en"
    if data["theme"] not in THEMES:
        data["theme"] = defaults["theme"]
    if data["ui_layout"] not in UI_LAYOUTS:
        data["ui_layout"] = defaults["ui_layout"]
    data["piano_size"] = "small"
    data["gradient_animation"] = bool(data.get("gradient_animation", True))
    data["first_launch_done"] = bool(data.get("first_launch_done", False))
    if not isinstance(data.get("audio_driver"), str) or not data["audio_driver"].strip():
        data["audio_driver"] = defaults["audio_driver"]
    else:
        data["audio_driver"] = data["audio_driver"].strip()
    if not isinstance(data.get("audio_device"), str) or not data["audio_device"].strip():
        data["audio_device"] = defaults["audio_device"]
    else:
        data["audio_device"] = data["audio_device"].strip()
    if data.get("audio_engine_mode") not in ("low_latency", "balanced", "high_quality"):
        data["audio_engine_mode"] = "balanced"
    if data["label_mode"] not in LABEL_MODES:
        data["label_mode"] = defaults["label_mode"]
    data["start_piano_only"] = bool(data.get("start_piano_only", False))
    data["start_with_windows"] = bool(data.get("start_with_windows", False))
    data["minimize_to_tray"] = bool(data.get("minimize_to_tray", False))
    data["chord_overlay_enabled"] = bool(data.get("chord_overlay_enabled", False))
    if data["chord_overlay_size"] not in ("compact", "medium", "large"):
        data["chord_overlay_size"] = defaults["chord_overlay_size"]
    if data["chord_overlay_style"] not in ("minimal", "modern", "transparent"):
        data["chord_overlay_style"] = defaults["chord_overlay_style"]
    if data["chord_overlay_color_theme"] not in (
        "custom",
        "midnight",
        "rose",
        "ocean",
        "forest",
        "sunset",
    ):
        data["chord_overlay_color_theme"] = defaults["chord_overlay_color_theme"]
    data["chord_overlay_always_on_top"] = bool(
        data.get("chord_overlay_always_on_top", True)
    )
    data["chord_overlay_position_locked"] = bool(
        data.get("chord_overlay_position_locked", False)
    )
    for key in ("chord_overlay_background", "chord_overlay_text"):
        value = data.get(key)
        if not isinstance(value, str) or not re.fullmatch(
            r"#[0-9A-Fa-f]{6}", value
        ):
            data[key] = defaults[key]
    for key in ("chord_overlay_x", "chord_overlay_y"):
        value = data.get(key, OVERLAY_POSITION_UNSET)
        data[key] = max(OVERLAY_POSITION_UNSET, min(32767, value))
    skipped = data.get("update_skipped_version", "")
    data["update_skipped_version"] = skipped.strip() if skipped.strip() else ""
    return data


def load_settings() -> dict:
    target = migrate_legacy_json(SETTINGS_FILE.name)
    saved: dict = {}
    try:
        loaded = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            saved = loaded
    except (OSError, ValueError, AttributeError):
        pass  # no file yet, or damaged: use bundled defaults
    return sanitize_settings(saved)


def save_settings(data: dict) -> None:
    try:
        ensure_data_dir()
        temp = SETTINGS_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(SETTINGS_FILE)
    except OSError:
        pass

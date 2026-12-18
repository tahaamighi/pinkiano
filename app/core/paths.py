"""Path resolution for source execution, PyInstaller single-exe (AppData), and Portable mode."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))

if IS_FROZEN:
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parents[2]

APP_DIR = ROOT / "app"
BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))

SOUNDFONT_EXTS = (".sf2", ".sf3")


def resolve_data_dir() -> Path:
    """Resolve writable config directory: AppData for standalone exe, data/ for portable & source."""
    if not IS_FROZEN:
        return ROOT / "data"
    # Portable mode uses a local data/ folder or portable.flag beside the executable
    if (ROOT / "portable.flag").is_file() or (ROOT / "data").is_dir():
        return ROOT / "data"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "Pinkiano"
    return Path.home() / ".config" / "Pinkiano"


DATA_DIR = resolve_data_dir()


def ensure_data_dir() -> Path:
    """Create the writable config/data directory if needed."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR


def resource(name: str) -> Path:
    """A file next to the program wins; otherwise use the one packed inside."""
    outside = ROOT / name
    if outside.exists():
        return outside
    bundled = BUNDLE / name
    if bundled.exists():
        return bundled
    inside_app = APP_DIR / name
    return inside_app if inside_app.exists() else bundled


def default_config_resource() -> Path:
    """Return path to the bundled default_settings.json inside app/core (or _MEIPASS)."""
    for candidate in (
        BUNDLE / "app" / "core" / "default_settings.json",
        APP_DIR / "core" / "default_settings.json",
        Path(__file__).resolve().parent / "default_settings.json",
    ):
        if candidate.is_file():
            return candidate
    return Path(__file__).resolve().parent / "default_settings.json"


def migrate_legacy_json(filename: str) -> Path:
    """Move an older root-level JSON file into DATA_DIR on first run if needed."""
    target = DATA_DIR / filename
    legacy = ROOT / filename
    if not target.exists() and legacy.is_file() and legacy.resolve() != target.resolve():
        try:
            ensure_data_dir()
            shutil.move(str(legacy), str(target))
        except OSError:
            pass
    return target


def scan_soundfonts(extra_paths: list[str] | tuple[str, ...] = ()) -> list[Path]:
    """Discover all .sf2 and .sf3 files in soundfonts/ (any filename) plus user-saved paths."""
    found: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        if not p.is_file() or p.suffix.lower() not in SOUNDFONT_EXTS:
            return
        try:
            key = str(p.resolve()).lower()
        except OSError:
            key = str(p).lower()
        if key not in seen:
            seen.add(key)
            found.append(p)

    # Search both external soundfonts/ folder next to app/exe and bundled soundfonts/
    dirs = [ROOT / "soundfonts", ROOT / "SoundFonts"]
    if BUNDLE != ROOT:
        dirs.extend([BUNDLE / "soundfonts", BUNDLE / "SoundFonts"])
    for sf_dir in dirs:
        if sf_dir.is_dir():
            files = sorted(
                (p for p in sf_dir.iterdir() if p.is_file() and p.suffix.lower() in SOUNDFONT_EXTS),
                key=lambda p: (0 if p.stem.lower() == "default" else 1, p.name.lower()),
            )
            for p in files:
                _add(p)

    for raw in extra_paths:
        if isinstance(raw, str) and raw.strip():
            _add(Path(raw.strip()))
    return found


def scan_soundfont_presets(extra_paths: list[str] | tuple[str, ...] = ()) -> list[tuple[int, int, str]]:
    """Aggregate unique presets from every discovered SoundFont file.

    Kept in core.paths to avoid a UI-only dependency on FluidSynth internals.
    """
    # Import lazily: this module is used during startup before all audio modules exist.
    from app.audio.devices import read_presets

    found: dict[tuple[int, int], tuple[int, int, str]] = {}
    for sf_path in scan_soundfonts(extra_paths):
        try:
            for bank, preset, name in read_presets(sf_path):
                found.setdefault((bank, preset), (bank, preset, name))
        except Exception:
            continue
    return sorted(found.values(), key=lambda p: (p[2].casefold(), p[0], p[1]))


def resolve_default_soundfont() -> Path:
    """Pick the default SoundFont or the first .sf2/.sf3 file found in soundfonts/."""
    discovered = scan_soundfonts()
    if discovered:
        return discovered[0]
    return resource("soundfonts/default.sf3")


SOUNDFONT = resolve_default_soundfont()
SETTINGS_FILE = DATA_DIR / "settings.json"

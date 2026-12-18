"""Pinkiano - a small piano.

Based on OpenPiano (GPL-3.0-or-later, Copyright 2026 Justagwas).
Play with the computer keyboard, the mouse or a MIDI keyboard. Space = sustain pedal.
Left/Right = previous/next instrument. F1..F8 = favorites. F9 = metronome. Ctrl+F = search.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import importlib
import json
import math
import os
import random
import struct
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPen,
                           QPixmap, QPolygonF,
                           QRadialGradient, QShortcut)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSlider, QSpinBox, QSplashScreen, QTabWidget,
                               QVBoxLayout, QWidget)

# next to the .exe when packaged, otherwise next to this file
ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))     # files packed inside the .exe


def resource(name: str) -> Path:
    """A file next to the program wins; otherwise use the one packed inside."""
    outside = ROOT / name
    return outside if outside.exists() else BUNDLE / name


SOUNDFONT = resource("soundfonts/default.sf3")    # used until you pick another one
SETTINGS_FILE = ROOT / "settings.json"
BLACK = "#17181B"
WHITE = "#F2EEE4"

# key: (name, window, panel, accent, pressed white key, pressed black key, second glow)
THEMES = {
    "premium": ("Premium Dark", "#100D1D", "#211A35", "#FA7189", "#FF9AAC", "#B83D70", "#A64DF0"),
    "mix": ("Blue & Orange", "#0B1A33", "#15305C", "#FF8C1A", "#FF9F40", "#C96400", "#2F9BFF"),
    "blue": ("Ocean Blue", "#08182B", "#123456", "#2F9BFF", "#6BB8FF", "#1766B3", "#22D3EE"),
    "orange": ("Orange", "#1F1207", "#3D240E", "#FF8C1A", "#FFAA55", "#B85C00", "#FFC93C"),
    "purple": ("Galaxy Purple", "#120A26", "#2A1A52", "#A66BFF", "#BE93FF", "#6A35C2", "#FF5FA2"),
    "emerald": ("Emerald", "#041C17", "#0C3B31", "#2EE6A6", "#7CF2C8", "#12966A", "#3BB4F2"),
    "rose": ("Rose", "#240A17", "#4A1730", "#FF5C8A", "#FF93B2", "#B82B56", "#FFB36B"),
    "crimson": ("Crimson", "#1E0708", "#431114", "#FF4D4D", "#FF8A8A", "#B01E24", "#FF9F1C"),
    "gold": ("Gold", "#14110A", "#2E2715", "#E8B923", "#F4D470", "#9C7A0E", "#B87333"),
    "cyber": ("Cyberpunk", "#0A0718", "#1B1140", "#00F0FF", "#80F8FF", "#0096A6", "#FF2BD6"),
    "aurora": ("Aurora", "#06141F", "#102F3D", "#7CFFB2", "#B0FFD1", "#2A9D6A", "#9D7BFF"),
    "sunset": ("Sunset", "#1F0F2B", "#432049", "#FF7E5F", "#FFB09C", "#C24A2E", "#FEB47B"),
    "graphite": ("Graphite", "#111317", "#272B33", "#C9D1E0", "#E3E8F2", "#7D879A", "#6C7A99"),
}
PATTERNS = {
    "blobs": "Soft glow", "bubbles": "Bubbles", "dots": "Dots", "grid": "Grid",
    "stripes": "Stripes", "waves": "Waves", "hexagons": "Honeycomb", "triangles": "Triangles",
    "rings": "Rings", "stars": "Stars", "notes": "Music notes", "plain": "Plain",
}

DEFAULTS = {
    "theme": "premium", "pattern": "blobs", "volume": 40, "velocity": 100, "label_mode": "notes",
    "remember": True, "bank": 0, "preset": 0, "soundfont": "", "midi_device": "default",
    "favorites": [], "reverb": 40, "chorus": 0, "reverb_on": True, "chorus_on": True,
    "layer": False, "layer_bank": 0, "layer_preset": 48, "layer_volume": 70,
    "split": False, "split_note": 60, "left_bank": 0, "left_preset": 32, "left_volume": 90,
    "bpm": 100, "beats": 4,
}
RANGES = {"volume": (5, 100), "velocity": (1, 127), "reverb": (0, 127), "chorus": (0, 127),
          "layer_volume": (0, 127), "left_volume": (0, 127), "split_note": (37, 96),
          "bpm": (30, 250), "beats": (1, 12)}
FAVORITES = "★ Favorites"
MAIN, LAYER, LEFT, CLICK = 0, 1, 2, 9      # MIDI channels used inside the app

# General MIDI families, 8 presets each
CATEGORIES = ["Piano", "Chromatic Percussion", "Organ", "Guitar", "Bass", "Strings",
              "Ensemble & Choir", "Brass", "Sax & Reed", "Flute & Pipe",
              "Synth Lead", "Synth Pad", "Synth Effects", "World", "Percussion", "Sound Effects"]
DRUMS = "Drum Kits"


def category_of(bank: int, preset: int) -> str:
    return DRUMS if bank == 128 else CATEGORIES[preset // 8]


def load_settings() -> dict:
    data = dict(DEFAULTS, favorites=[])
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        data.update({k: v for k, v in saved.items()
                     if k in DEFAULTS and type(v) is type(DEFAULTS[k])})
    except (OSError, ValueError, AttributeError):
        pass  # no file yet, or damaged: use defaults
    for key, (low, high) in RANGES.items():
        data[key] = min(high, max(low, data[key]))
    data["favorites"] = [x for x in data["favorites"]
                         if isinstance(x, list) and len(x) == 2]
    if data["theme"] not in THEMES:
        data["theme"] = DEFAULTS["theme"]
    if data["pattern"] not in PATTERNS:
        data["pattern"] = DEFAULTS["pattern"]
    return data


def save_settings(data: dict) -> None:
    try:
        temp = SETTINGS_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp.replace(SETTINGS_FILE)
    except OSError:
        pass

# computer key -> MIDI note (C2..C7, 61 keys). ('shift', 'x') = Shift + x
KEY_SPECS = {
    36: '1',
    37: ('shift', '1'),
    38: '2',
    39: ('shift', '2'),
    40: '3',
    41: '4',
    42: ('shift', '4'),
    43: '5',
    44: ('shift', '5'),
    45: '6',
    46: ('shift', '6'),
    47: '7',
    48: '8',
    49: ('shift', '8'),
    50: '9',
    51: ('shift', '9'),
    52: '0',
    53: 'q',
    54: ('shift', 'q'),
    55: 'w',
    56: ('shift', 'w'),
    57: 'e',
    58: ('shift', 'e'),
    59: 'r',
    60: 't',
    61: ('shift', 't'),
    62: 'y',
    63: ('shift', 'y'),
    64: 'u',
    65: 'i',
    66: ('shift', 'i'),
    67: 'o',
    68: ('shift', 'o'),
    69: 'p',
    70: ('shift', 'p'),
    71: 'a',
    72: 's',
    73: ('shift', 's'),
    74: 'd',
    75: ('shift', 'd'),
    76: 'f',
    77: 'g',
    78: ('shift', 'g'),
    79: 'h',
    80: ('shift', 'h'),
    81: 'j',
    82: ('shift', 'j'),
    83: 'k',
    84: 'l',
    85: ('shift', 'l'),
    86: 'z',
    87: ('shift', 'z'),
    88: 'x',
    89: 'c',
    90: ('shift', 'c'),
    91: 'v',
    92: ('shift', 'v'),
    93: 'b',
    94: ('shift', 'b'),
    95: 'n',
    96: 'm',
}

# Windows scan codes of the QWERTY positions (layout independent)
SCAN_TO_TOKEN = {
    0x02: "1", 0x03: "2", 0x04: "3", 0x05: "4", 0x06: "5", 0x07: "6", 0x08: "7",
    0x09: "8", 0x0A: "9", 0x0B: "0",
    0x10: "q", 0x11: "w", 0x12: "e", 0x13: "r", 0x14: "t", 0x15: "y", 0x16: "u",
    0x17: "i", 0x18: "o", 0x19: "p",
    0x1E: "a", 0x1F: "s", 0x20: "d", 0x21: "f", 0x22: "g", 0x23: "h", 0x24: "j",
    0x25: "k", 0x26: "l",
    0x2C: "z", 0x2D: "x", 0x2E: "c", 0x2F: "v", 0x30: "b", 0x31: "n", 0x32: "m",
}
SCAN_SPACE = 0x39

FIRST_NOTE, LAST_NOTE = 36, 96
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
BLACK_PITCHES = {1, 3, 6, 8, 10}


def _binding(spec):
    if isinstance(spec, tuple):
        return spec[1], True
    return spec, False


BINDING_TO_NOTE = {_binding(spec): note for note, spec in KEY_SPECS.items()}
NOTE_TO_LABEL = {
    note: (_binding(spec)[0].upper() if _binding(spec)[1] else _binding(spec)[0])
    for note, spec in KEY_SPECS.items()
}


def load_fluidsynth():
    add = getattr(os, "add_dll_directory", None)
    if add is None:
        return _import_fluidsynth()

    def add_if_present(path):  # pyfluidsynth asks for C:\\tools\\... even if missing
        return add(path) if os.path.isdir(path) else None

    os.add_dll_directory = add_if_present
    try:
        return _import_fluidsynth()
    finally:
        os.add_dll_directory = add


def _import_fluidsynth():
    dll_dir = resource("fluidsynth")
    dll = next((dll_dir / n for n in ("libfluidsynth-3.dll", "libfluidsynth-2.dll")
                if (dll_dir / n).exists()), None)
    if dll is not None and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(dll_dir))
        os.environ["PATH"] = str(dll_dir) + os.pathsep + os.environ.get("PATH", "")
        original = ctypes.util.find_library
        ctypes.util.find_library = lambda name: str(dll) if "fluidsynth" in str(name).lower() else original(name)
        try:
            return importlib.import_module("fluidsynth")
        finally:
            ctypes.util.find_library = original
    return importlib.import_module("fluidsynth")


def read_presets(path: Path) -> list[tuple[int, int, str]]:
    """All (bank, preset, name) stored in an .sf2 / .sf3 file."""
    with open(path, "rb") as f:
        f.seek(12)  # RIFF header
        while len(head := f.read(8)) == 8:
            chunk, size = struct.unpack("<4sI", head)
            if chunk == b"LIST":
                if f.read(4) != b"pdta":
                    f.seek(size - 4 + (size & 1), 1)
            elif chunk == b"phdr":
                data = f.read(size)
                records = [struct.unpack_from("<20sHH", data, i)
                           for i in range(0, size - 38, 38)]  # last one is a terminator
                return sorted((bank, preset, name.split(b"\0")[0].decode("latin-1"))
                              for name, preset, bank in records)
            else:
                f.seek(size + (size & 1), 1)
    raise RuntimeError("No instruments found in the sound file.")


# ------------------------------- chords and devices ------------------------------
CHORDS = {
    (0, 4, 7): "", (0, 3, 7): "m", (0, 3, 6): "dim", (0, 4, 8): "aug", (0, 2, 7): "sus2",
    (0, 5, 7): "sus4", (0, 7): "5", (0, 4, 7, 10): "7", (0, 4, 7, 11): "maj7",
    (0, 3, 7, 10): "m7", (0, 3, 6, 10): "m7b5", (0, 3, 6, 9): "dim7", (0, 4, 7, 9): "6",
    (0, 3, 7, 9): "m6", (0, 3, 7, 11): "m(maj7)", (0, 2, 4, 7): "add9",
}


def describe(notes) -> str:
    """Names of the held notes, plus the chord name when they form one."""
    if not notes:
        return ""
    ordered = sorted(notes)
    names = " ".join(f"{NOTE_NAMES[n % 12]}{n // 12 - 1}" for n in ordered)
    classes = {n % 12 for n in ordered}
    bass = ordered[0] % 12
    for root in sorted(classes, key=lambda c: (c - bass) % 12):  # prefer the bass as root
        kind = CHORDS.get(tuple(sorted((c - root) % 12 for c in classes)))
        if kind is not None:
            slash = "" if root == bass else f"/{NOTE_NAMES[bass]}"
            return f"{NOTE_NAMES[root]}{kind}{slash}    —    {names}"
    return names


def midi_devices() -> list[str]:
    if sys.platform != "win32":
        return []

    class Caps(ctypes.Structure):
        _fields_ = [("mid", ctypes.c_ushort), ("pid", ctypes.c_ushort),
                    ("version", ctypes.c_uint), ("name", ctypes.c_wchar * 32),
                    ("support", ctypes.c_uint)]

    names = []
    winmm = ctypes.windll.winmm
    for index in range(winmm.midiInGetNumDevs()):
        caps = Caps()
        if winmm.midiInGetDevCapsW(index, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            names.append(caps.name)
    return names


# ----------------------------------- sound ---------------------------------------
class Sound:
    def __init__(self, settings: dict) -> None:
        self.settings = settings
        self.on_midi = None  # called as on_midi(note, is_down) from the MIDI thread
        self._lock = threading.RLock()
        self._active: dict[tuple, list[tuple[int, int]]] = {}  # (source, note) -> sounding
        self._count: dict[tuple[int, int], int] = {}           # (channel, note) -> holders
        path = Path(settings["soundfont"]) if settings["soundfont"] else SOUNDFONT
        if not path.is_file():
            path = SOUNDFONT
        if not path.is_file():
            raise FileNotFoundError(
                f"Piano sound file not found:\n{path}\n\nCopy a .sf2/.sf3 file there.")
        fluidsynth = load_fluidsynth()
        self._fs = fluidsynth
        self.synth = fluidsynth.Synth(gain=settings["volume"] / 100, samplerate=44100.0)
        # load only the samples of the chosen instruments: much faster start, less RAM
        self.synth.setting("synth.dynamic-sample-loading", 1)
        last_error = None
        for driver in (("wasapi", "dsound", "waveout") if sys.platform == "win32" else (None,)):
            try:
                self.synth.setting("audio.period-size", 512)
                self.synth.setting("audio.periods", 4)
                self.synth.start(driver=driver, midi_router=self._midi_event)
                break
            except Exception as exc:
                last_error = exc
        else:
            raise RuntimeError(f"Could not open the audio device: {last_error}")
        self.sfid = -1
        self.presets: list[tuple[int, int, str]] = []
        try:
            self.load_soundfont(path)
        except Exception:
            if path == SOUNDFONT or not SOUNDFONT.is_file():
                raise
            self.load_soundfont(SOUNDFONT)
        self.synth.setting("synth.reverb.level", 0.9)
        self.synth.setting("synth.reverb.room-size", 0.7)
        self.apply_mix()
        if settings["midi_device"] != "default":
            self.open_midi(settings["midi_device"])

    # --- instruments
    def load_soundfont(self, path: Path) -> None:
        presets = read_presets(path)
        sfid = self.synth.sfload(str(path))
        if sfid < 0 or not presets:
            raise RuntimeError("Could not load the sound file.")
        with self._lock:
            self.all_off()
            if self.sfid >= 0:
                self.synth.sfunload(self.sfid)
            self.sfid, self.presets = sfid, presets
        self.set_instrument(self.settings["bank"], self.settings["preset"])
        self.apply_extra_instruments()

    def _select(self, channel: int, bank: int, preset: int) -> None:
        if not any(p[:2] == (bank, preset) for p in self.presets):
            bank, preset = self.presets[0][:2]
        self.synth.program_select(channel, self.sfid, bank, preset)

    def set_instrument(self, bank: int, preset: int) -> None:
        self._select(MAIN, bank, preset)

    def apply_extra_instruments(self) -> None:
        s = self.settings
        self._select(LAYER, s["layer_bank"], s["layer_preset"])
        self._select(LEFT, s["left_bank"], s["left_preset"])
        if any(p[:2] == (128, 0) for p in self.presets):
            self.synth.program_select(CLICK, self.sfid, 128, 0)

    def apply_mix(self) -> None:
        s = self.settings
        self.synth.setting("synth.reverb.active", int(s["reverb_on"]))
        self.synth.setting("synth.chorus.active", int(s["chorus_on"]))
        for channel in (MAIN, LAYER, LEFT):
            self.synth.cc(channel, 91, s["reverb"] if s["reverb_on"] else 0)
            self.synth.cc(channel, 93, s["chorus"] if s["chorus_on"] else 0)
        self.synth.cc(LAYER, 7, s["layer_volume"])
        self.synth.cc(LEFT, 7, s["left_volume"])
        self.synth.cc(CLICK, 91, 0)

    # --- notes (used by the GUI and by the MIDI thread)
    def note_on(self, note: int, velocity: int | None = None, source: str = "pc") -> None:
        s = self.settings
        velocity = s["velocity"] if velocity is None else velocity
        with self._lock:
            self.note_off(note, source)
            if s["split"] and note < s["split_note"]:
                channels = [LEFT]
            else:
                channels = [MAIN, LAYER] if s["layer"] else [MAIN]
            for channel in channels:
                self._count[channel, note] = self._count.get((channel, note), 0) + 1
                self.synth.noteon(channel, note, velocity)
            self._active[source, note] = [(c, note) for c in channels]

    def note_off(self, note: int, source: str = "pc") -> None:
        with self._lock:
            for key in self._active.pop((source, note), ()):
                self._count[key] -= 1
                if not self._count[key]:
                    del self._count[key]
                    self.synth.noteoff(*key)

    def all_off(self) -> None:
        with self._lock:
            for source, note in list(self._active):
                self.note_off(note, source)
            self.sustain(False)

    def click(self, accent: bool) -> None:
        self.synth.noteon(CLICK, 76 if accent else 77, 120 if accent else 80)

    def set_volume(self, percent: int) -> None:
        self.synth.setting("synth.gain", percent / 100)

    def sustain(self, down: bool) -> None:
        for channel in (MAIN, LAYER, LEFT):
            self.synth.cc(channel, 64, 127 if down else 0)

    # --- MIDI input
    def _midi_event(self, _data, event) -> int:
        fs = self._fs
        kind = fs.fluid_midi_event_get_type(event)
        if kind in (0x80, 0x90):
            note = fs.fluid_midi_event_get_key(event)
            velocity = fs.fluid_midi_event_get_velocity(event)
            down = kind == 0x90 and velocity > 0
            if down:
                self.note_on(note, velocity, "midi")
            else:
                self.note_off(note, "midi")
            if self.on_midi:
                self.on_midi(note, down)
        elif kind == 0xB0:
            control = fs.fluid_midi_event_get_control(event)
            value = fs.fluid_midi_event_get_value(event)
            for channel in ((MAIN,) if control in (0, 7, 32, 91, 93) else (MAIN, LAYER, LEFT)):
                self.synth.cc(channel, control, value)
        elif kind == 0xE0:  # pitch bend: FluidSynth stores it in the "key" field
            bend = fs.fluid_midi_event_get_key(event) - 8192
            for channel in (MAIN, LAYER, LEFT):
                self.synth.pitch_bend(channel, bend)
        return 0

    def _close_midi(self) -> None:
        if self.synth.midi_driver:
            delete = self._fs.cfunc("delete_fluid_midi_driver", None,
                                    ("driver", ctypes.c_void_p, 1))
            delete(self.synth.midi_driver)
            self.synth.midi_driver = None

    def open_midi(self, device: str) -> bool:
        """(Re)open the MIDI input; also picks up a keyboard plugged in later."""
        self._close_midi()
        self.all_off()
        if sys.platform == "win32":
            self.synth.setting("midi.winmidi.device", device)
        self.synth.midi_driver = self._fs.new_fluid_midi_driver(
            self.synth.settings, self.synth.custom_router_callback, self.synth.router)
        return bool(self.synth.midi_driver)

    def close(self) -> None:
        self.on_midi = None
        try:
            self._close_midi()
            self.synth.delete()
        except Exception:
            pass


# ----------------------------------- piano ---------------------------------------
class PianoWidget(QWidget):
    midi_note = Signal(int, bool)  # moves MIDI events safely to the GUI thread
    notes_changed = Signal(str)

    def __init__(self, sound: Sound) -> None:
        super().__init__()
        self.sound = sound
        self.theme = THEMES[sound.settings["theme"]]
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(700, 180)
        self._count: dict[int, int] = {}          # how many sources hold each note
        self._keys_down: dict[int, int] = {}      # scan code -> note it started
        self._mouse_note: int | None = None
        self._midi_down: set[int] = set()         # notes held on the MIDI keyboard
        self._white = [n for n in range(FIRST_NOTE, LAST_NOTE + 1) if n % 12 not in BLACK_PITCHES]
        self.midi_note.connect(self._show_midi_note)
        sound.on_midi = self.midi_note.emit

    def refresh(self) -> None:
        self.update()
        self.notes_changed.emit(describe(set(self._count) | self._midi_down))

    def _press(self, note: int) -> None:
        self._count[note] = self._count.get(note, 0) + 1
        if self._count[note] == 1:
            self.sound.note_on(note)
            self.refresh()

    def _release(self, note: int) -> None:
        left = self._count.get(note, 0) - 1
        if left > 0:
            self._count[note] = left
        elif self._count.pop(note, None) is not None:
            self.sound.note_off(note)
            self.refresh()

    def _show_midi_note(self, note: int, down: bool) -> None:
        (self._midi_down.add if down else self._midi_down.discard)(note)
        self.refresh()

    def forget_midi(self) -> None:
        self._midi_down.clear()
        self.refresh()

    # --- keyboard
    def keyPressEvent(self, event) -> None:
        if event.isAutoRepeat():
            return
        scan = event.nativeScanCode()
        if scan == SCAN_SPACE:
            self.sound.sustain(True)
            return
        token = SCAN_TO_TOKEN.get(scan)
        if token is None or scan in self._keys_down:
            return
        note = BINDING_TO_NOTE.get((token, bool(event.modifiers() & Qt.ShiftModifier)))
        if note is not None and not event.modifiers() & Qt.ControlModifier:
            self._keys_down[scan] = note
            self._press(note)

    def keyReleaseEvent(self, event) -> None:
        if event.isAutoRepeat():
            return
        scan = event.nativeScanCode()
        if scan == SCAN_SPACE:
            self.sound.sustain(False)
        elif scan in self._keys_down:
            self._release(self._keys_down.pop(scan))

    def focusOutEvent(self, event) -> None:
        for note in self._keys_down.values():
            self._release(note)
        self._keys_down.clear()
        self._set_mouse_note(None)
        self.sound.sustain(False)
        super().focusOutEvent(event)

    # --- geometry
    def _key_rects(self):
        count = len(self._white)
        width = self.width() / count
        height = self.height()
        whites, blacks = {}, {}
        for i, note in enumerate(self._white):
            whites[note] = QRectF(i * width, 0, width, height)
        for note in range(FIRST_NOTE, LAST_NOTE + 1):
            if note % 12 in BLACK_PITCHES:
                left = whites.get(note - 1)
                if left is not None:
                    bw = width * 0.6
                    blacks[note] = QRectF(left.right() - bw / 2, 0, bw, height * 0.62)
        return whites, blacks

    def _note_at(self, pos) -> int | None:
        whites, blacks = self._key_rects()
        for note, rect in blacks.items():
            if rect.contains(pos):
                return note
        for note, rect in whites.items():
            if rect.contains(pos):
                return note
        return None

    # --- mouse
    def _set_mouse_note(self, note: int | None) -> None:
        if note == self._mouse_note:
            return
        if self._mouse_note is not None:
            self._release(self._mouse_note)
        self._mouse_note = note
        if note is not None:
            self._press(note)

    def mousePressEvent(self, event) -> None:
        self.setFocus()
        if event.button() == Qt.LeftButton:
            self._set_mouse_note(self._note_at(event.position()))

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton:
            self._set_mouse_note(self._note_at(event.position()))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._set_mouse_note(None)

    # --- drawing
    def _label(self, note: int) -> str:
        mode = self.sound.settings["label_mode"]
        if mode == "computer":
            return NOTE_TO_LABEL[note]
        if mode == "none":
            return ""
        name = NOTE_NAMES[note % 12]
        return f"C{note // 12 - 1}" if name == "C" else name

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        whites, blacks = self._key_rects()
        font = QFont(self.font())
        font.setPixelSize(max(9, int(self.width() / len(self._white) * 0.5)))
        painter.setFont(font)
        for group, black in ((whites, False), (blacks, True)):
            if black:  # sharps need smaller text to fit
                font.setPixelSize(max(8, int(font.pixelSize() * 0.75)))
                painter.setFont(font)
            for note, rect in group.items():
                down = note in self._count or note in self._midi_down
                shine = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                if down:
                    top = bottom = QColor(self.theme[5 if black else 4])
                    top = top.lighter(125)
                elif black:
                    top, bottom = QColor(70, 80, 105, 215), QColor(10, 14, 28, 235)
                else:
                    top, bottom = QColor(255, 255, 255, 165), QColor(255, 255, 255, 220)
                shine.setColorAt(0, top)
                shine.setColorAt(1, bottom)
                painter.setPen(QPen(QColor(255, 255, 255, 110 if black else 190), 1))
                painter.setBrush(shine)
                painter.drawRoundedRect(rect.adjusted(0.7, 0.7, -0.7, -0.7), 6, 6)
                painter.setPen(QColor("#E8EAF2" if black else "#26304A"))
                painter.drawText(rect.adjusted(0, 0, 0, -7),
                                 Qt.AlignHCenter | Qt.AlignBottom, self._label(note))

        if self.sound.settings["split"]:  # mark where the left hand ends
            split = self.sound.settings["split_note"]
            rect = blacks.get(split) or whites.get(split)
            if rect:
                painter.setPen(QPen(QColor(self.theme[3]), 3))
                painter.drawLine(QPointF(rect.left(), 0), QPointF(rect.left(), self.height()))


def style_sheet(theme) -> str:
    accent = theme[3]
    return f"""
        QWidget {{ color: #F7F3FC; background: transparent; font-family: 'Segoe UI'; font-size: 10pt; }}
        QToolTip {{ color: #FFFFFF; background: #29213D; border: 1px solid {accent}; padding: 6px 9px; border-radius: 6px; }}
        QFrame#card, QFrame#pianoCard {{ background: rgba(33,26,53,245); border: 1px solid #403653; border-radius: 15px; }}
        QLabel#eyebrow {{ color: {accent}; font-size: 8pt; font-weight: 700; }}
        QLabel#brand {{ color: #FFFFFF; font-size: 20pt; font-weight: 800; }}
        QLabel#subtitle, QLabel#muted {{ color: #A9A1BD; font-size: 9pt; }}
        QLabel#chord {{ color: #FFFFFF; font-size: 20pt; font-weight: 700; }}
        QPushButton {{ color: #F7F3FC; background: #302744; border: 1px solid #514365; border-radius: 9px; padding: 8px 13px; min-height: 20px; font-weight: 600; }}
        QPushButton:hover {{ background: #403451; border-color: {accent}; }}
        QPushButton:pressed, QPushButton:checked {{ color: #1A1022; background: {accent}; border-color: {accent}; }}
        QComboBox, QLineEdit, QSpinBox {{ color: #F7F3FC; background: #191426; border: 1px solid #514365; border-radius: 9px; padding: 8px 10px; min-height: 20px; selection-background-color: {accent}; }}
        QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{ border-color: {accent}; }}
        QComboBox::drop-down {{ border: 0; width: 24px; }}
        QComboBox QAbstractItemView {{ color: #F7F3FC; background: #211A35; border: 1px solid #514365; selection-background-color: {accent}; selection-color: #1A1022; padding: 5px; }}
        QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: #514365; }}
        QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 3px; }}
        QSlider::handle:horizontal {{ width: 16px; margin: -5px 0; border-radius: 8px; background: #FFFFFF; border: 3px solid {accent}; }}
        QCheckBox {{ spacing: 9px; }}
        QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px; border: 1px solid #665777; background: #191426; }}
        QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
        QTabWidget::pane {{ background: #211A35; border: 1px solid #403653; border-radius: 12px; top: -1px; }}
        QTabBar::tab {{ color: #BEB5CE; background: #191426; border: 1px solid #403653; padding: 10px 15px; margin-right: 4px; border-top-left-radius: 8px; border-top-right-radius: 8px; }}
        QTabBar::tab:selected {{ color: #FFFFFF; background: #352842; border-bottom: 2px solid {accent}; }}
        QMessageBox {{ background: {theme[1]}; }}
    """

def draw_pattern(painter: QPainter, pattern: str, w: int, h: int, theme) -> None:
    colors = [QColor(theme[3]), QColor(theme[6]), QColor(255, 255, 255)]
    rng = random.Random(7)  # same picture every time

    def pen(index: int, alpha: int, width: float = 1.4) -> None:
        color = QColor(colors[index % 3])
        color.setAlpha(alpha)
        painter.setPen(QPen(color, width))
        painter.setBrush(Qt.NoBrush)

    def fill(index: int, alpha: int) -> None:
        color = QColor(colors[index % 3])
        color.setAlpha(alpha)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)

    if pattern == "bubbles":
        for i in range(w * h // 9000):
            r = rng.uniform(6, 38)
            fill(i, 38)
            center = QPointF(rng.uniform(0, w), rng.uniform(0, h))
            painter.drawEllipse(center, r, r)
            pen(2, 55, 1)
            painter.drawEllipse(center, r, r)
    elif pattern == "dots":
        for row, y in enumerate(range(8, h, 18)):
            for x in range(8 + row % 2 * 9, w, 18):
                fill(row // 3, 75)
                painter.drawEllipse(QPointF(x, y), 2.2, 2.2)
    elif pattern == "grid":
        pen(0, 55, 1)
        for x in range(0, w, 28):
            painter.drawLine(x, 0, x, h)
        pen(1, 55, 1)
        for y in range(0, h, 28):
            painter.drawLine(0, y, w, y)
    elif pattern == "stripes":
        for i, x in enumerate(range(-h, w, 34)):
            pen(i, 42, 11)
            painter.drawLine(x, h, x + h, 0)
    elif pattern == "waves":
        for i, y0 in enumerate(range(10, h + 30, 26)):
            pen(i, 80, 2)
            painter.drawPolyline(QPolygonF(
                [QPointF(x, y0 + 9 * math.sin(x / 38 + i)) for x in range(0, w + 8, 8)]))
    elif pattern in ("hexagons", "triangles"):
        sides, r = (6, 24) if pattern == "hexagons" else (3, 26)
        for row, y in enumerate(range(0, h + r, int(r * 1.55))):
            for col, x in enumerate(range(row % 2 * int(r * 0.87), w + r, int(r * 1.76))):
                pen(row + col, 60)
                turn = math.pi / 2 + (col % 2) * math.pi * (sides == 3)
                painter.drawPolygon(QPolygonF([
                    QPointF(x + r * math.cos(turn + k * math.tau / sides),
                            y + r * math.sin(turn + k * math.tau / sides))
                    for k in range(sides)]))
    elif pattern == "rings":
        for j, (cx, cy) in enumerate(((0.1, 0.1), (0.9, 0.9), (0.55, 0.2))):
            for r in range(20, 240, 22):
                pen(j, 70)
                painter.drawEllipse(QPointF(w * cx, h * cy), r, r)
    elif pattern == "stars":
        for i in range(w * h // 2600):
            x, y, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(1, 5)
            pen(i, rng.randint(70, 200), 1)
            painter.drawLine(QPointF(x - r, y), QPointF(x + r, y))
            painter.drawLine(QPointF(x, y - r), QPointF(x, y + r))
    elif pattern == "notes":
        font = QFont(painter.font())
        for i in range(w * h // 6000):
            font.setPixelSize(rng.randint(16, 34))
            painter.setFont(font)
            pen(i, 95)
            painter.drawText(QPointF(rng.uniform(0, w), rng.uniform(20, h)), "♪♫♩♬"[i % 4])


_BACKGROUNDS: dict[tuple, QPixmap] = {}  # drawing once keeps key presses fast


def paint_glass_background(widget: QWidget, settings: dict) -> None:
    """Gradient, glows and a pattern, seen through the translucent panels."""
    theme = THEMES[settings["theme"]]
    w, h = widget.width(), widget.height()
    ratio = widget.devicePixelRatioF()
    key = (w, h, ratio, settings["theme"], settings["pattern"])
    pixmap = _BACKGROUNDS.get(key)
    if pixmap is None:
        pixmap = QPixmap(round(w * ratio), round(h * ratio))
        pixmap.setDevicePixelRatio(ratio)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        area = QRectF(0, 0, w, h)
        gradient = QLinearGradient(0, 0, w, h)
        gradient.setColorAt(0, QColor(theme[2]))
        gradient.setColorAt(1, QColor(theme[1]))
        painter.fillRect(area, gradient)
        for x, y, color in ((0.12, 0.0, theme[3]), (0.55, 1.0, theme[6]), (0.92, 0.1, theme[3])):
            glow = QRadialGradient(QPointF(w * x, h * y), max(w, h) * 0.35)
            inner, outer = QColor(color), QColor(color)
            inner.setAlpha(150)
            outer.setAlpha(0)
            glow.setColorAt(0, inner)
            glow.setColorAt(1, outer)
            painter.fillRect(area, glow)
        draw_pattern(painter, settings["pattern"], w, h, theme)
        painter.end()
        if len(_BACKGROUNDS) > 6:
            _BACKGROUNDS.clear()
        _BACKGROUNDS[key] = pixmap
    QPainter(widget).drawPixmap(0, 0, pixmap)


class NeuButton(QPushButton):
    """Neumorphic button: raised with a light and a dark shadow, sunken when pressed."""

    def __init__(self, text: str, settings: dict) -> None:
        super().__init__(text)
        self.settings = settings
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        return QSize(max(46, metrics.horizontalAdvance(self.text()) + 36), metrics.height() + 24)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        theme = THEMES[self.settings["theme"]]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        face = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isDown() or self.isChecked():
            fill, text = QColor(theme[3]), QColor("#1A1022")
        elif self.underMouse():
            fill, text = QColor("#403451"), QColor("#FFFFFF")
        else:
            fill, text = QColor("#302744"), QColor("#F7F3FC")
        painter.setPen(QPen(QColor(theme[3] if self.underMouse() or self.isChecked() else "#514365"), 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(face, 9, 9)
        painter.setPen(text)
        font = painter.font()
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.drawText(face, Qt.AlignCenter, self.text())


class GlassWindow(QWidget):
    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings

    def paintEvent(self, _event) -> None:
        paint_glass_background(self, self.settings)


class SettingsDialog(QDialog):
    def paintEvent(self, _event) -> None:
        paint_glass_background(self, self.settings)

    def __init__(self, parent: QWidget, sound: Sound, apply) -> None:
        super().__init__(parent)
        settings = self.settings = sound.settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(460)
        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs)

        def page(title: str) -> QFormLayout:
            widget = QWidget()
            tabs.addTab(widget, title)
            return QFormLayout(widget)

        def combo(form, key, text, items):
            box = QComboBox()
            for label, data in items:
                box.addItem(label, data)
            box.setCurrentIndex(max(0, box.findData(settings[key])))
            box.currentIndexChanged.connect(lambda _: apply(key, box.currentData()))
            form.addRow(text, box)
            return box

        def slider(form, key, text):
            bar = QSlider(Qt.Horizontal)
            bar.setRange(*RANGES[key])
            bar.setValue(settings[key])
            bar.valueChanged.connect(lambda value: apply(key, value))
            form.addRow(text, bar)

        def check(form, key, text):
            box = QCheckBox(text)
            box.setChecked(settings[key])
            box.toggled.connect(lambda value: apply(key, value))
            form.addRow(box)

        def instrument(form, prefix, text):
            box = QComboBox()
            box.setMaxVisibleItems(15)
            for bank, preset, name in sound.presets:
                box.addItem(f"{name}   ({bank}:{preset})", f"{bank}:{preset}")
            current = f'{settings[prefix + "_bank"]}:{settings[prefix + "_preset"]}'
            box.setCurrentIndex(max(0, box.findData(current)))

            def changed(_):
                bank, preset = map(int, box.currentData().split(":"))
                apply(prefix + "_bank", bank)
                apply(prefix + "_preset", preset)

            box.currentIndexChanged.connect(changed)
            form.addRow(text, box)

        general = page("General")
        combo(general, "theme", "Color theme", [(v[0], k) for k, v in THEMES.items()])
        combo(general, "label_mode", "Key labels",
              [("Note names (C D E F G A B)", "notes"), ("Computer keys", "computer"),
               ("None", "none")])
        combo(general, "pattern", "Background pattern", [(v, k) for k, v in PATTERNS.items()])
        slider(general, "volume", "Volume")
        slider(general, "velocity", "Velocity (keyboard & mouse)")
        check(general, "remember", "Remember last instrument")

        effects = page("Effects")
        check(effects, "reverb_on", "Reverb on")
        slider(effects, "reverb", "Reverb amount")
        check(effects, "chorus_on", "Chorus on")
        slider(effects, "chorus", "Chorus amount")

        mix = page("Layer & Split")
        check(mix, "layer", "Layer two sounds")
        instrument(mix, "layer", "Second sound")
        slider(mix, "layer_volume", "Second sound volume")
        check(mix, "split", "Split keyboard")
        combo(mix, "split_note", "Right hand starts at",
              [(f"{NOTE_NAMES[n % 12]}{n // 12 - 1}", n) for n in range(37, 97)])
        instrument(mix, "left", "Left hand sound")
        slider(mix, "left_volume", "Left hand volume")

        midi = page("MIDI")
        device = QComboBox()

        def fill_devices() -> None:
            device.blockSignals(True)
            device.clear()
            device.addItem("Default", "default")
            for name in midi_devices():
                device.addItem(name, name)
            device.setCurrentIndex(max(0, device.findData(settings["midi_device"])))
            device.blockSignals(False)

        def reconnect() -> None:
            apply("midi_device", device.currentData())

        fill_devices()
        device.currentIndexChanged.connect(lambda _: reconnect())
        refresh = NeuButton("Rescan and reconnect", settings)
        refresh.clicked.connect(lambda: (fill_devices(), reconnect()))
        midi.addRow("Input device", device)
        midi.addRow(refresh)

        close = NeuButton("Close", settings)
        close.clicked.connect(self.reject)
        outer.addWidget(close, 0, Qt.AlignRight)


class Metronome:
    """Drift-free: each beat is timed from the start, not from the previous beat."""

    def __init__(self, sound: Sound, parent: QWidget) -> None:
        self.sound = sound
        self.clock = QElapsedTimer()
        self.timer = QTimer(parent)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.beat, self.due = 0, 0.0

    def set_running(self, on: bool) -> None:
        self.timer.stop()
        if on:
            self.beat, self.due = 0, 0.0
            self.clock.start()
            self._tick()

    def _tick(self) -> None:
        self.sound.click(self.beat % self.sound.settings["beats"] == 0)
        self.beat += 1
        self.due += 60000 / self.sound.settings["bpm"]
        self.timer.start(max(0, round(self.due - self.clock.elapsed())))


class MainWindow(GlassWindow):
    def __init__(self, sound: Sound) -> None:
        super().__init__(sound.settings)
        self.sound = sound
        settings = sound.settings
        self.setMinimumSize(980, 560)
        self.piano = PianoWidget(sound)
        self.piano.setMinimumSize(760, 245)
        self.metronome = Metronome(sound, self)

        self.category, self.box = QComboBox(), QComboBox()
        for combo in (self.category, self.box):
            combo.setMaxVisibleItems(20)
            combo.setFocusPolicy(Qt.NoFocus)
            combo.activated.connect(lambda _: self.piano.setFocus())
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search instruments  ·  Ctrl+F")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(190)
        self.star = self._button("☆", self.toggle_favorite)
        self.star.setToolTip("Add or remove this instrument from favorites")

        self.metro_button = self._button("▶  Start", None)
        self.metro_button.setCheckable(True)
        self.metro_button.setMinimumWidth(112)
        self.metro_button.toggled.connect(self.toggle_metronome)
        spins = []
        for key, suffix in (("bpm", " BPM"), ("beats", " beats")):
            spin = QSpinBox()
            spin.setRange(*RANGES[key])
            spin.setValue(settings[key])
            spin.setSuffix(suffix)
            spin.setMinimumWidth(112)
            spin.setFocusPolicy(Qt.ClickFocus)
            spin.valueChanged.connect(lambda value, k=key: self.apply(k, value))
            spin.editingFinished.connect(self.piano.setFocus)
            spins.append(spin)

        self.chord = QLabel("Play a note to see it here")
        self.chord.setObjectName("chord")
        self.chord.setAlignment(Qt.AlignCenter)
        self.chord.setMinimumWidth(220)
        self.piano.notes_changed.connect(lambda value: self.chord.setText(value if value else "Play a note to see it here"))

        brand = QLabel("Pinkiano")
        brand.setObjectName("brand")
        subtitle = QLabel("YOUR  PIANO STUDIO")
        subtitle.setObjectName("subtitle")
        brand_block = QVBoxLayout()
        brand_block.setSpacing(0)
        brand_block.addWidget(brand)
        brand_block.addWidget(subtitle)
        logo = QLabel("♫")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(44, 44)
        logo.setStyleSheet("QLabel { color: #171022; background: #FA7189; border-radius: 13px; font-size: 25pt; font-weight: 800; }")
        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand_block)
        brand_row.addStretch(1)
        settings_button = self._button("⚙  Settings", self.open_settings)
        settings_button.setMinimumHeight(42)
        brand_row.addWidget(settings_button)
        header = QFrame()
        header.setObjectName("header")
        header.setStyleSheet("QFrame#header { background: rgba(16,13,29,220); border: 1px solid #302744; border-radius: 15px; }")
        header.setLayout(brand_row)
        brand_row.setContentsMargins(15, 9, 15, 9)

        instrument_card = self._card("INSTRUMENT LIBRARY", self.category,
            self._button("‹", lambda: self.step(-1)), self.box,
            self._button("›", lambda: self.step(1)), self.star, stretch=self.box)
        search_card = self._card("FIND A SOUND", self.search, stretch=self.search)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(instrument_card, 3)
        top.addWidget(search_card, 2)

        metro_card = self._card("TEMPO & RHYTHM", self.metro_button, *spins)
        chord_card = self._card("LIVE NOTES & CHORD", self.chord, stretch=self.chord)
        middle = QHBoxLayout()
        middle.setSpacing(12)
        middle.addWidget(metro_card, 2)
        middle.addWidget(chord_card, 3)

        piano_card = QFrame()
        piano_card.setObjectName("pianoCard")
        piano_layout = QVBoxLayout(piano_card)
        piano_layout.setContentsMargins(14, 12, 14, 14)
        piano_layout.setSpacing(9)
        piano_header = QHBoxLayout()
        piano_title = QLabel("VIRTUAL KEYBOARD")
        piano_title.setObjectName("eyebrow")
        piano_hint = QLabel("Mouse  ·  Computer keyboard  ·  MIDI")
        piano_hint.setObjectName("muted")
        piano_header.addWidget(piano_title)
        piano_header.addStretch(1)
        piano_header.addWidget(piano_hint)
        piano_layout.addLayout(piano_header)
        piano_layout.addWidget(self.piano, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(13)
        layout.addWidget(header)
        layout.addLayout(top)
        layout.addLayout(middle)
        layout.addWidget(piano_card, 1)

        self.category.currentTextChanged.connect(lambda _: self.fill())
        self.box.currentIndexChanged.connect(self.select)
        self.search.textChanged.connect(lambda _: self.fill())
        self.search.returnPressed.connect(self.piano.setFocus)
        for keys, action in (("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1)),
                             ("F9", self.metro_button.toggle), ("Ctrl+F", self.search.setFocus),
                             ("Escape", self.leave_search)):
            QShortcut(QKeySequence(keys), self, activated=action)
        for i in range(8):
            QShortcut(QKeySequence(f"F{i + 1}"), self, activated=lambda i=i: self.play_favorite(i))

        if not settings["remember"]:
            settings.update(bank=0, preset=0)
        self.reload_lists()
        self.apply_style()

    def _card(self, title: str, *widgets: QWidget, stretch: QWidget | None = None) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        column = QVBoxLayout(card)
        column.setContentsMargins(14, 10, 14, 12)
        column.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("eyebrow")
        column.addWidget(heading)
        row = QHBoxLayout()
        row.setSpacing(7)
        for widget in widgets:
            widget.setMinimumHeight(39)
            row.addWidget(widget, 1 if widget is stretch else 0)
        column.addLayout(row)
        return card

    def _button(self, text: str, action) -> QPushButton:
        button = NeuButton(text, self.settings)
        button.setFocusPolicy(Qt.NoFocus)
        if action:
            button.clicked.connect(lambda _=False: action())
        return button

    # --- instrument list
    def current(self) -> tuple[int, int]:
        return self.settings["bank"], self.settings["preset"]

    def reload_lists(self) -> None:
        """Rebuild categories (at start, or after loading another SoundFont)."""
        presets = self.sound.presets
        found = next((p for p in presets if p[:2] == self.current()), presets[0])
        self.settings.update(bank=found[0], preset=found[1])
        titles = {category_of(*p[:2]) for p in presets}
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItems([FAVORITES] + [t for t in CATEGORIES + [DRUMS] if t in titles])
        self.category.setCurrentText(category_of(*found[:2]))
        self.category.blockSignals(False)
        self.fill()

    def fill(self) -> None:
        """Show the search results, the favorites or the chosen category."""
        text = self.search.text().strip().lower()
        title = self.category.currentText()
        favorites = self.settings["favorites"]
        if text:
            items = [p for p in self.sound.presets if text in p[2].lower()]
        elif title == FAVORITES:
            items = [p for fav in favorites for p in self.sound.presets if list(p[:2]) == fav]
        else:
            items = sorted((p for p in self.sound.presets if category_of(*p[:2]) == title),
                           key=lambda p: (p[1], p[0]))
        self.box.blockSignals(True)
        self.box.clear()
        for bank, preset, name in items:
            self.box.addItem(f"{name}   ({bank}:{preset})", (bank, preset))
        index = next((i for i, p in enumerate(items) if p[:2] == self.current()), -1)
        self.box.setCurrentIndex(index if index >= 0 or not items else 0)
        self.box.blockSignals(False)
        if items and index < 0:
            self.select(0)
        self.update_star()

    def select(self, index: int) -> None:
        if index < 0:
            return
        bank, preset = self.box.itemData(index)
        self.sound.set_instrument(bank, preset)
        self.settings.update(bank=bank, preset=preset)
        save_settings(self.settings)
        self.update_star()

    def step(self, delta: int) -> None:
        if self.box.count():
            self.box.setCurrentIndex((self.box.currentIndex() + delta) % self.box.count())

    def leave_search(self) -> None:
        self.search.clear()
        self.piano.setFocus()

    # --- favorites
    def update_star(self) -> None:
        self.star.setText("★" if list(self.current()) in self.settings["favorites"] else "☆")

    def toggle_favorite(self) -> None:
        item, favorites = list(self.current()), self.settings["favorites"]
        (favorites.remove if item in favorites else favorites.append)(item)
        save_settings(self.settings)
        if self.category.currentText() == FAVORITES:
            self.fill()
        self.update_star()

    def play_favorite(self, index: int) -> None:
        if index < len(self.settings["favorites"]):
            self.search.clear()
            bank, preset = self.settings["favorites"][index]
            self.sound.set_instrument(bank, preset)
            self.settings.update(bank=bank, preset=preset)
            self.category.setCurrentText(FAVORITES)
            self.fill()
            save_settings(self.settings)

    # --- settings
    def toggle_metronome(self, on: bool) -> None:
        self.metro_button.setText("■ Stop" if on else "▶ Start")
        self.metro_button.updateGeometry()
        self.metronome.set_running(on)

    def apply_style(self) -> None:
        theme = THEMES[self.settings["theme"]]
        self.piano.theme = theme
        self.setStyleSheet(style_sheet(theme))
        self.update()

    def apply(self, key: str, value) -> None:
        if key in ("layer", "split", "split_note"):
            self.sound.all_off()  # avoid hanging notes when the routing changes
        self.settings[key] = value
        if key in ("theme", "pattern"):
            self.apply_style()
            for widget in QApplication.topLevelWidgets():
                widget.update()
        elif key == "volume":
            self.sound.set_volume(value)
        elif key in ("reverb", "chorus", "reverb_on", "chorus_on", "layer_volume", "left_volume"):
            self.sound.apply_mix()
        elif key.endswith(("_bank", "_preset")):
            self.sound.apply_extra_instruments()
        elif key == "midi_device":
            self.piano.forget_midi()
            if not self.sound.open_midi(value):
                QMessageBox.warning(self, "Pinkiano", "Could not open the MIDI device.")
        self.piano.update()
        save_settings(self.settings)

    def choose_soundfont(self, dialog: QDialog) -> None:
        path, _ = QFileDialog.getOpenFileName(dialog, "Choose SoundFont",
                                              str(ROOT / "soundfonts"), "SoundFont (*.sf2 *.sf3)")
        if not path:
            return
        try:
            self.sound.load_soundfont(Path(path))
        except Exception as exc:
            QMessageBox.warning(dialog, "Pinkiano", str(exc))
            return
        self.settings["soundfont"] = path
        self.search.clear()
        self.reload_lists()
        save_settings(self.settings)
        dialog.done(2)  # reopen so the instrument lists are fresh

    def open_settings(self) -> None:
        while True:
            dialog = SettingsDialog(self, self.sound, self.apply)
            choose = NeuButton("Choose SoundFont file…", self.settings)
            choose.clicked.connect(lambda _=False, d=dialog: self.choose_soundfont(d))
            dialog.layout().insertWidget(1, choose)
            if dialog.exec() != 2:
                break
        self.piano.setFocus()


def make_splash(settings: dict) -> QSplashScreen:
    theme = THEMES[settings["theme"]]
    pixmap = QPixmap(420, 160)
    pixmap.fill(QColor(theme[1]))
    painter = QPainter(pixmap)
    painter.setPen(QColor(theme[3]))
    font = painter.font()
    font.setPixelSize(30)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "PINKIANO\nLoading your studio…")
    painter.end()
    return QSplashScreen(pixmap)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Pinkiano")
    for name in ("icon.png", "icon.ico"):
        icon = resource(name)
        if icon.exists():
            app.setWindowIcon(QIcon(str(icon)))
            break
    settings = load_settings()
    splash = make_splash(settings)
    splash.show()
    app.processEvents()
    try:
        sound = Sound(settings)
    except Exception as exc:
        splash.close()
        QMessageBox.critical(None, "Pinkiano", str(exc))
        return 1
    window = MainWindow(sound)
    window.setWindowTitle("Pinkiano")
    window.resize(1280, 700)
    window.show()
    splash.finish(window)
    window.piano.setFocus()
    code = app.exec()
    window.metronome.set_running(False)
    sound.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())

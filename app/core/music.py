"""Keyboard mappings, multi-system note naming, and live chord analysis helpers."""
from __future__ import annotations

import re

# computer key -> MIDI note (C2..C7, 61 keys). ('shift', 'x') = Shift + x
KEY_SPECS = {
    36: "1",
    37: ("shift", "1"),
    38: "2",
    39: ("shift", "2"),
    40: "3",
    41: "4",
    42: ("shift", "4"),
    43: "5",
    44: ("shift", "5"),
    45: "6",
    46: ("shift", "6"),
    47: "7",
    48: "8",
    49: ("shift", "8"),
    50: "9",
    51: ("shift", "9"),
    52: "0",
    53: "q",
    54: ("shift", "q"),
    55: "w",
    56: ("shift", "w"),
    57: "e",
    58: ("shift", "e"),
    59: "r",
    60: "t",
    61: ("shift", "t"),
    62: "y",
    63: ("shift", "y"),
    64: "u",
    65: "i",
    66: ("shift", "i"),
    67: "o",
    68: ("shift", "o"),
    69: "p",
    70: ("shift", "p"),
    71: "a",
    72: "s",
    73: ("shift", "s"),
    74: "d",
    75: ("shift", "d"),
    76: "f",
    77: "g",
    78: ("shift", "g"),
    79: "h",
    80: ("shift", "h"),
    81: "j",
    82: ("shift", "j"),
    83: "k",
    84: "l",
    85: ("shift", "l"),
    86: "z",
    87: ("shift", "z"),
    88: "x",
    89: "c",
    90: ("shift", "c"),
    91: "v",
    92: ("shift", "v"),
    93: "b",
    94: ("shift", "b"),
    95: "n",
    96: "m",
}

# Windows scan codes of the QWERTY positions (layout independent)
SCAN_TO_TOKEN = {
    0x02: "1",
    0x03: "2",
    0x04: "3",
    0x05: "4",
    0x06: "5",
    0x07: "6",
    0x08: "7",
    0x09: "8",
    0x0A: "9",
    0x0B: "0",
    0x10: "q",
    0x11: "w",
    0x12: "e",
    0x13: "r",
    0x14: "t",
    0x15: "y",
    0x16: "u",
    0x17: "i",
    0x18: "o",
    0x19: "p",
    0x1E: "a",
    0x1F: "s",
    0x20: "d",
    0x21: "f",
    0x22: "g",
    0x23: "h",
    0x24: "j",
    0x25: "k",
    0x26: "l",
    0x2C: "z",
    0x2D: "x",
    0x2E: "c",
    0x2F: "v",
    0x30: "b",
    0x31: "n",
    0x32: "m",
}
SCAN_SPACE = 0x39

FIRST_NOTE, LAST_NOTE = 36, 96
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_KEY_ROOT_PITCHES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KEY_NAME_PATTERN = re.compile(
    r"^\s*([A-G])\s*([#b♯♭]?)\s*(major|maj|minor|min|m)\b",
    re.IGNORECASE,
)
_MAJOR_SCALE_INTERVALS = (0, 2, 4, 5, 7, 9, 11)
_MINOR_SCALE_INTERVALS = (0, 2, 3, 5, 7, 8, 10)
SOLFEGE_EN = ("Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si")
SOLFEGE_FA = ("دو", "دو#", "ر", "ر#", "می", "فا", "فا#", "سل", "سل#", "لا", "لا#", "سی")
GERMAN_NAMES = ("C", "Cis", "D", "Dis", "E", "F", "Fis", "G", "Gis", "A", "B", "H")

BLACK_PITCHES = {1, 3, 6, 8, 10}
BLACK_OFFSETS = {1: -0.06, 3: 0.06, 6: -0.07, 8: 0.0, 10: 0.07}


def _binding(spec):
    if isinstance(spec, tuple):
        return spec[1], True
    return spec, False


BINDING_TO_NOTE = {_binding(spec): note for note, spec in KEY_SPECS.items()}
NOTE_TO_LABEL = {
    note: (_binding(spec)[0].upper() if _binding(spec)[1] else _binding(spec)[0])
    for note, spec in KEY_SPECS.items()
}


def key_label_for_note(note: int, mode: str, lang: str = "en") -> str:
    """Format a key label according to the chosen naming system."""
    if mode == "none":
        return ""
    if mode == "computer":
        return NOTE_TO_LABEL.get(note, "")
    if mode == "midi":
        return str(note)
    pitch = note % 12
    octave = note // 12 - 1
    if mode == "solfege":
        names = SOLFEGE_FA if lang == "fa" else SOLFEGE_EN
        return f"{names[pitch]}{octave}" if pitch == 0 else names[pitch]
    if mode == "german":
        name = GERMAN_NAMES[pitch]
        return f"C{octave}" if pitch == 0 else name
    name = NOTE_NAMES[pitch]
    return f"C{octave}" if pitch == 0 else name


CHORDS = {
    (0, 4, 7): "",
    (0, 3, 7): "m",
    (0, 3, 6): "dim",
    (0, 4, 8): "aug",
    (0, 2, 7): "sus2",
    (0, 5, 7): "sus4",
    (0, 7): "5",
    (0, 4, 7, 10): "7",
    (0, 4, 7, 11): "maj7",
    (0, 3, 7, 10): "m7",
    (0, 3, 6, 10): "m7b5",
    (0, 3, 6, 9): "dim7",
    (0, 4, 7, 9): "6",
    (0, 3, 7, 9): "m6",
    (0, 3, 7, 11): "m(maj7)",
    (0, 2, 4, 7): "add9",
}


def scale_notes_for_key(key_name: str) -> list[int] | None:
    """Return all keyboard MIDI notes in a named major/minor scale."""
    if not isinstance(key_name, str):
        return None

    match = _KEY_NAME_PATTERN.match(
        key_name.replace("♯", "#").replace("♭", "b")
    )
    if match is None:
        return None

    letter, accidental, mode = match.groups()
    root = _KEY_ROOT_PITCHES[letter.upper()]
    if accidental in ("#", "♯"):
        root += 1
    elif accidental in ("b", "♭"):
        root -= 1

    intervals = (
        _MINOR_SCALE_INTERVALS
        if mode.lower() in ("minor", "min", "m")
        else _MAJOR_SCALE_INTERVALS
    )
    pitch_classes = {(root + interval) % 12 for interval in intervals}
    return [
        note
        for note in range(FIRST_NOTE, LAST_NOTE + 1)
        if note % 12 in pitch_classes
    ]


def analyze_notes(notes) -> tuple[str, list[str]]:
    """Return (chord_name, ordered_note_labels) for held MIDI notes."""
    if not notes:
        return "", []
    ordered = sorted(notes)
    labels = [f"{NOTE_NAMES[n % 12]}{n // 12 - 1}" for n in ordered]
    classes = {n % 12 for n in ordered}
    bass = ordered[0] % 12
    for root in sorted(classes, key=lambda c: (c - bass) % 12):  # prefer the bass as root
        kind = CHORDS.get(tuple(sorted((c - root) % 12 for c in classes)))
        if kind is not None:
            slash = "" if root == bass else f"/{NOTE_NAMES[bass]}"
            return f"{NOTE_NAMES[root]}{kind}{slash}", labels
    return "", labels

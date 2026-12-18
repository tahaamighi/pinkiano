"""Scale and key-signature data used by Pinkiano's interactive reference."""
from __future__ import annotations

from dataclasses import dataclass


ROOT_NOTES = (
    "C",
    "C#",
    "Db",
    "D",
    "D#",
    "Eb",
    "E",
    "F",
    "F#",
    "Gb",
    "G",
    "G#",
    "Ab",
    "A",
    "Bb",
    "B",
)

_NATURAL_PITCHES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_LETTERS = tuple(_NATURAL_PITCHES)
_PITCH_NAME_SHARPS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_PITCH_NAME_FLATS = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")


@dataclass(frozen=True)
class ScaleDefinition:
    name: str
    intervals: tuple[int, ...]
    degrees: tuple[int, ...]


SCALES = (
    ScaleDefinition("Major (Ionian)", (0, 2, 4, 5, 7, 9, 11), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Lydian", (0, 2, 4, 6, 7, 9, 11), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Mixolydian", (0, 2, 4, 5, 7, 9, 10), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Natural Minor (Aeolian)", (0, 2, 3, 5, 7, 8, 10), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Dorian", (0, 2, 3, 5, 7, 9, 10), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Phrygian", (0, 1, 3, 5, 7, 8, 10), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Locrian", (0, 1, 3, 5, 6, 8, 10), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Harmonic Minor", (0, 2, 3, 5, 7, 8, 11), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Melodic Minor", (0, 2, 3, 5, 7, 9, 11), (0, 1, 2, 3, 4, 5, 6)),
    ScaleDefinition("Pentatonic Major", (0, 2, 4, 7, 9), (0, 1, 2, 4, 5)),
    ScaleDefinition("Pentatonic Minor", (0, 3, 5, 7, 10), (0, 2, 3, 4, 6)),
    ScaleDefinition("Blues", (0, 3, 5, 6, 7, 10), (0, 2, 3, 4, 4, 6)),
    ScaleDefinition("Whole Tone", (0, 2, 4, 6, 8, 10), (0, 1, 2, 3, 4, 5)),
    ScaleDefinition(
        "Chromatic",
        tuple(range(12)),
        tuple(range(12)),
    ),
    ScaleDefinition("Double Harmonic", (0, 1, 4, 5, 7, 8, 11), (0, 1, 2, 3, 4, 5, 6)),
)

_CIRCLE_DATA = (
    ("C", "A", 0, 0),
    ("G", "E", 1, 0),
    ("D", "B", 2, 0),
    ("A", "F#", 3, 0),
    ("E", "C#", 4, 0),
    ("B", "G#", 5, 0),
    ("Gb", "Eb", 0, 6),
    ("Db", "Bb", 0, 5),
    ("Ab", "F", 0, 4),
    ("Eb", "C", 0, 3),
    ("Bb", "G", 0, 2),
    ("F", "D", 0, 1),
)


@dataclass(frozen=True)
class CircleKey:
    major: str
    relative_minor: str
    sharps: int
    flats: int


CIRCLE_KEYS = tuple(CircleKey(*data) for data in _CIRCLE_DATA)


def pitch_class(note_name: str) -> int:
    """Return a chromatic pitch class, accepting standard sharp/flat spellings."""
    if not isinstance(note_name, str) or not note_name:
        raise ValueError(f"Invalid note name: {note_name!r}")
    letter = note_name[0].upper()
    if letter not in _NATURAL_PITCHES:
        raise ValueError(f"Invalid note name: {note_name!r}")
    accidental = note_name[1:]
    offset = {"": 0, "#": 1, "b": -1, "##": 2, "bb": -2}.get(accidental)
    if offset is None:
        raise ValueError(f"Invalid note name: {note_name!r}")
    return (_NATURAL_PITCHES[letter] + offset) % 12


def _spell_diatonic(root: str, interval: int, degree: int) -> str:
    root_letter = root[0].upper()
    root_letter_index = _LETTERS.index(root_letter)
    letter = _LETTERS[(root_letter_index + degree) % len(_LETTERS)]
    octave_steps = (root_letter_index + degree) // len(_LETTERS)
    target_pitch = (pitch_class(root) + interval) % 12
    natural_pitch = (_NATURAL_PITCHES[letter] + octave_steps * 12) % 12
    difference = (target_pitch - natural_pitch) % 12
    if difference <= 6:
        accidental = "#" * difference
    else:
        accidental = "b" * (12 - difference)
    return f"{letter}{accidental}"


def scale_note_names(root: str, scale: ScaleDefinition) -> tuple[str, ...]:
    """Spell each scale tone from its diatonic degree and chromatic interval."""
    if scale.name == "Chromatic":
        names = _PITCH_NAME_FLATS if "b" in root else _PITCH_NAME_SHARPS
        start = pitch_class(root)
        return tuple(names[(start + interval) % 12] for interval in scale.intervals)
    return tuple(
        _spell_diatonic(root, interval, degree)
        for interval, degree in zip(scale.intervals, scale.degrees)
    )


def circle_key_pitch_class(key_name: str) -> int:
    return pitch_class(key_name)


def circle_selection(root: str, minor: bool = False) -> tuple[int, bool]:
    """Return the index for a selected major key or relative-minor key."""
    selected = pitch_class(root)
    for index, key in enumerate(CIRCLE_KEYS):
        candidate = key.relative_minor if minor else key.major
        if pitch_class(candidate) == selected:
            return index, minor
    raise ValueError(f"No Circle of Fifths key for {root!r}")


def root_for_pitch_class(pitch: int) -> str:
    """Pick a conventional root spelling for a chromatic pitch class."""
    names = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
    return names[pitch % 12]

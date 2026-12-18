"""Pure, unit-testable musical theory, staff coordinate, and answer-validation helpers."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

SHARP_DIATONIC = {
    0: ("C", 0, ""),
    1: ("C#", 0, "#"),
    2: ("D", 1, ""),
    3: ("D#", 1, "#"),
    4: ("E", 2, ""),
    5: ("F", 3, ""),
    6: ("F#", 3, "#"),
    7: ("G", 4, ""),
    8: ("G#", 4, "#"),
    9: ("A", 5, ""),
    10: ("A#", 5, "#"),
    11: ("B", 6, ""),
}

FLAT_DIATONIC = {
    0: ("C", 0, ""),
    1: ("Db", 1, "b"),
    2: ("D", 1, ""),
    3: ("Eb", 2, "b"),
    4: ("E", 2, ""),
    5: ("F", 3, ""),
    6: ("Gb", 4, "b"),
    7: ("G", 4, ""),
    8: ("Ab", 5, "b"),
    9: ("A", 5, ""),
    10: ("Bb", 6, "b"),
    11: ("B", 6, ""),
}


@dataclass(frozen=True)
class IntervalSpec:
    semitones: int
    code: str
    title_fa: str
    title_en: str
    explanation_fa: str
    explanation_en: str = ""


INTERVAL_SPECS: tuple[IntervalSpec, ...] = (
    IntervalSpec(1, "m2", "دوم کوچک", "Minor 2nd", "۱ نیم‌پرده فاصله (تنش نزدیک و دراماتیک).", "1 semitone apart (close, dramatic tension)."),
    IntervalSpec(2, "M2", "دوم بزرگ", "Major 2nd", "۲ نیم‌پرده یا یک پرده کامل (گام پیوسته).", "2 semitones or 1 whole step."),
    IntervalSpec(3, "m3", "سوم کوچک", "Minor 3rd", "۳ نیم‌پرده؛ پایهٔ اصلی حال‌وهوای مینور.", "3 semitones; the core color of minor chords."),
    IntervalSpec(4, "M3", "سوم بزرگ", "Major 3rd", "۴ نیم‌پرده؛ پایهٔ اصلی حال‌وهوای ماژور.", "4 semitones; the core brightness of major chords."),
    IntervalSpec(5, "P4", "چهارم درست", "Perfect 4th", "۵ نیم‌پرده؛ صدای باز و پایدار.", "5 semitones; open and stable consonance."),
    IntervalSpec(6, "TT", "چهارم افزوده / تریتون", "Tritone", "۶ نیم‌پرده (نصف اکتاو) با حس کشش زیاد.", "6 semitones (half an octave) with strong tension."),
    IntervalSpec(7, "P5", "پنجم درست", "Perfect 5th", "۷ نیم‌پرده؛ قوی‌ترین هم‌صدایی پس از اکتاو.", "7 semitones; strongest consonance after the octave."),
    IntervalSpec(8, "m6", "ششم کوچک", "Minor 6th", "۸ نیم‌پرده؛ صدایی ملودیک و عاطفی.", "8 semitones; warm, expressive melodic leap."),
    IntervalSpec(9, "M6", "ششم بزرگ", "Major 6th", "۹ نیم‌پرده؛ گرم و روشن.", "9 semitones; bright and lyrical."),
    IntervalSpec(10, "m7", "هفتم کوچک", "Minor 7th", "۱۰ نیم‌پرده؛ پرکاربرد در آکوردهای هفتم بلوز و جَز.", "10 semitones; essential to dominant and minor 7th chords."),
    IntervalSpec(11, "M7", "هفتم بزرگ", "Major 7th", "۱۱ نیم‌پرده؛ نزدیک به اکتاو و لطیف.", "11 semitones; lush tension leading up to the octave."),
    IntervalSpec(12, "P8", "اکتاو درست", "Octave", "۱۲ نیم‌پرده؛ دو برابر شدن فرکانس همان نت.", "12 semitones; exact doubling of frequency."),
)


@dataclass(frozen=True)
class ScaleSpec:
    id: str
    title_fa: str
    title_en: str
    steps: tuple[int, ...]
    explanation_fa: str
    explanation_en: str = ""


SCALE_SPECS: tuple[ScaleSpec, ...] = (
    ScaleSpec("major", "ماژور", "Major", (0, 2, 4, 5, 7, 9, 11, 12), "الگوی ماژور: پرده، پرده، نیم‌پرده، پرده، پرده، پرده، نیم‌پرده.", "Major pattern: W-W-H-W-W-W-H."),
    ScaleSpec("natural_minor", "مینور طبیعی", "Natural Minor", (0, 2, 3, 5, 7, 8, 10, 12), "الگوی مینور طبیعی: پرده، نیم‌پرده، پرده، پرده، نیم‌پرده، پرده، پرده.", "Natural minor pattern: W-H-W-W-H-W-W."),
    ScaleSpec("harmonic_minor", "مینور هارمونیک", "Harmonic Minor", (0, 2, 3, 5, 7, 8, 11, 12), "مینور طبیعی با درجه هفتم نیم‌پرده بالا رفته (فاصله ۱.۵ پرده بین ششم و هفتم).", "Natural minor with a raised 7th degree."),
    ScaleSpec("pentatonic_major", "پنتاتونیک ماژور", "Major Pentatonic", (0, 2, 4, 7, 9, 12), "گام ۵ نتی بدون نیم‌پرده‌های تنش‌زا؛ ایده‌آل برای بداهه‌نوازی.", "5-note scale without half-steps; great for improvisation."),
)


@dataclass(frozen=True)
class ChordQualitySpec:
    id: str
    suffix: str
    title_fa: str
    title_en: str
    intervals: tuple[int, ...]
    explanation_fa: str
    explanation_en: str = ""


CHORD_SPECS: tuple[ChordQualitySpec, ...] = (
    ChordQualitySpec("major", "", "ماژور", "Major", (0, 4, 7), "پایه + سوم بزرگ (۴ نیم‌پرده) + پنجم درست (۷ نیم‌پرده).", "Root + Major 3rd (4 semitones) + Perfect 5th (7 semitones)."),
    ChordQualitySpec("minor", "m", "مینور", "Minor", (0, 3, 7), "پایه + سوم کوچک (۳ نیم‌پرده) + پنجم درست (۷ نیم‌پرده).", "Root + Minor 3rd (3 semitones) + Perfect 5th (7 semitones)."),
    ChordQualitySpec("dim", "dim", "کاسته", "Diminished", (0, 3, 6), "دو سوم کوچک متوالی (۳ و ۶ نیم‌پرده) با صدایی جمع‌شونده.", "Two stacked minor 3rds (3 and 6 semitones)."),
    ChordQualitySpec("aug", "aug", "افزوده", "Augmented", (0, 4, 8), "دو سوم بزرگ متوالی (۴ و ۸ نیم‌پرده) با پنجم بالا رفته.", "Two stacked major 3rds (4 and 8 semitones) with a raised 5th."),
    ChordQualitySpec("dom7", "7", "هفتم نمایان", "Dominant 7th", (0, 4, 7, 10), "سه‌صدایی ماژور به همراه هفتم کوچک (۱۰ نیم‌پرده).", "Major triad plus a minor 7th (10 semitones)."),
    ChordQualitySpec("maj7", "maj7", "هفتم ماژور", "Major 7th", (0, 4, 7, 11), "سه‌صدایی ماژور به همراه هفتم بزرگ (۱۱ نیم‌پرده).", "Major triad plus a major 7th (11 semitones)."),
    ChordQualitySpec("min7", "m7", "هفتم مینور", "Minor 7th", (0, 3, 7, 10), "سه‌صدایی مینور به همراه هفتم کوچک (۱۰ نیم‌پرده).", "Minor triad plus a minor 7th (10 semitones)."),
)


def midi_to_name(midi: int, prefer_flat: bool = False) -> str:
    table = FLAT_DIATONIC if prefer_flat else SHARP_DIATONIC
    pitch_name, _, _ = table[midi % 12]
    return f"{pitch_name}{midi // 12 - 1}"


def midi_to_spelling(midi: int, prefer_flat: bool = False) -> tuple[str, str, int, int]:
    """Return (note_label_with_oct, accidental, octave, diatonic_step_index)."""
    table = FLAT_DIATONIC if prefer_flat else SHARP_DIATONIC
    label, step_in_oct, acc = table[midi % 12]
    octv = midi // 12 - 1
    diatonic_abs = octv * 7 + step_in_oct
    return f"{label}{octv}", acc, octv, diatonic_abs


def staff_position(midi: int, clef: str = "treble", prefer_flat: bool = False) -> dict:
    """Compute exact musical staff line/space offset and ledger lines for treble or bass clef.

    Bottom line of the 5-line staff is step 0; top line is step 8.
    - Treble clef bottom line = E4 (octave 4, diatonic 2 -> abs step 30).
    - Bass clef bottom line = G2 (octave 2, diatonic 4 -> abs step 18).
    """
    label, acc, octv, diatonic_abs = midi_to_spelling(midi, prefer_flat=prefer_flat)
    ref_step = 30 if clef == "treble" else 18  # E4 vs G2
    offset = diatonic_abs - ref_step
    ledger_offsets: list[int] = []
    if offset <= -2:
        step = -2
        while step >= offset:
            ledger_offsets.append(step)
            step -= 2
    elif offset >= 10:
        step = 10
        while step <= offset:
            ledger_offsets.append(step)
            step += 2
    return {
        "midi": midi,
        "clef": clef,
        "label": label,
        "accidental": acc,
        "octave": octv,
        "offset": offset,
        "ledger_offsets": ledger_offsets,
    }


def check_single_note_match(
    played_notes: Iterable[int],
    target_midi: int,
    exact_octave: bool = True,
) -> str:
    """Evaluate active keyboard/MIDI notes strictly against target_midi.

    Returns 'correct', 'wrong', or 'waiting'.
    """
    active = sorted(int(n) for n in played_notes)
    if not active:
        return "waiting"
    if len(active) > 1:
        # Multi-note mash while expecting one target note should not award free points
        return "wrong"
    n = active[0]
    if exact_octave:
        return "correct" if n == target_midi else "wrong"
    return "correct" if (n % 12) == (target_midi % 12) else "wrong"


def check_chord_match(
    played_notes: Iterable[int],
    target_notes: Iterable[int],
    allow_octave_equivalence: bool = True,
) -> str:
    """Evaluate active notes against a target chord.

    Wait until user presses at least len(target_classes) notes so building a chord
    from left to right isn't penalized after the first finger touches a key.
    """
    active = sorted(int(n) for n in played_notes)
    targets = sorted(int(n) for n in target_notes)
    if not active or not targets:
        return "waiting"
    if allow_octave_equivalence:
        target_pc = {n % 12 for n in targets}
        active_pc = {n % 12 for n in active}
        if not active_pc.issubset(target_pc):
            return "wrong"
        return "correct" if active_pc == target_pc else "waiting"
    target_set = set(targets)
    active_set = set(active)
    if not active_set.issubset(target_set):
        return "wrong"
    return "correct" if active_set == target_set else "waiting"


def check_scale_step(
    played_notes: Iterable[int],
    expected_sequence: tuple[int, ...],
    step_index: int,
) -> str:
    """Evaluate single newly-pressed note against expected scale step_index."""
    active = sorted(int(n) for n in played_notes)
    if not active or not (0 <= step_index < len(expected_sequence)):
        return "waiting"
    if len(active) > 1:
        return "wrong"
    target = expected_sequence[step_index]
    return "correct" if active[0] == target else "wrong"

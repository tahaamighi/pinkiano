"""Music theory data structures for Pinkiano (currently empty; ready for future curriculum content).

To add topics in the future, append ``TheoryCategory`` items to ``THEORY_CATEGORIES``.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TheoryExample:
    """Interactive musical example linked to Pinkiano's piano keyboard and audio engine."""

    title: str
    notes: tuple[int, ...]
    note_labels: tuple[str, ...]
    intervals: str = ""
    playback_mode: str = "chord"  # "note", "interval", "scale", "chord", "rhythm"
    durations_ms: tuple[int, ...] = ()
    focus_note: int | None = None
    diagram_kind: str = "keyboard"  # "keyboard", "staff", "rhythm", "key_sig"
    diagram_meta: dict = field(default_factory=dict)


@dataclass(frozen=True)
class TheoryLesson:
    """A single structured theory lesson with explanation, terms, and interactive examples."""

    id: str
    title: str
    level: str
    summary: str
    body: str
    terms: tuple[tuple[str, str], ...] = ()
    tip: str = ""
    examples: tuple[TheoryExample, ...] = ()


@dataclass(frozen=True)
class TheoryCategory:
    """Top-level category in the Music Theory browser."""

    id: str
    title: str
    english_title: str
    description: str
    lessons: tuple[TheoryLesson, ...]


THEORY_CATEGORIES: tuple[TheoryCategory, ...] = ()

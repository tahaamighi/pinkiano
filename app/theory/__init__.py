"""Modular Music Theory package for Pinkiano."""
from __future__ import annotations

from .curriculum import THEORY_CATEGORIES, TheoryCategory, TheoryExample, TheoryLesson
from .curriculum_en import THEORY_CATEGORIES_EN, get_theory_categories
from .ui import MusicTheoryView, TheoryDiagramWidget

__all__ = [
    "THEORY_CATEGORIES",
    "THEORY_CATEGORIES_EN",
    "get_theory_categories",
    "TheoryCategory",
    "TheoryExample",
    "TheoryLesson",
    "MusicTheoryView",
    "TheoryDiagramWidget",
]

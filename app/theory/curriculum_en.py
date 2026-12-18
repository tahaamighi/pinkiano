"""English Music Theory curriculum container (currently empty; ready for future content)."""
from __future__ import annotations

from .curriculum import THEORY_CATEGORIES, TheoryCategory

THEORY_CATEGORIES_EN: tuple[TheoryCategory, ...] = ()


def get_theory_categories(lang: str = "fa") -> tuple[TheoryCategory, ...]:
    """Return Music Theory curriculum categories in the requested UI language."""
    return THEORY_CATEGORIES_EN if lang == "en" else THEORY_CATEGORIES

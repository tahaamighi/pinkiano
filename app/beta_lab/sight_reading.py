"""Beta Lab Capability 3: Sight Reading Trainer with treble and bass clefs."""
from __future__ import annotations

import random
from typing import Callable, Iterable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .music_core import check_single_note_match, midi_to_name, staff_position
from .storage import save_beta_config

CLEF_CHOICES_FA = (
    ("treble", "کلید سل (Treble)"),
    ("bass", "کلید فا (Bass)"),
    ("both", "ترکیبی (سل و فا)"),
)

CLEF_CHOICES_EN = (
    ("treble", "Treble Clef"),
    ("bass", "Bass Clef"),
    ("both", "Mixed (Treble & Bass)"),
)

DIFFICULTIES_FA = (
    ("beginner", "مبتدی (ساده)"),
    ("intermediate", "متوسط"),
    ("advanced", "پیشرفته"),
)

DIFFICULTIES_EN = (
    ("beginner", "Beginner (Easy)"),
    ("intermediate", "Intermediate"),
    ("advanced", "Advanced"),
)

RANGE_CHOICES_FA = (
    ("narrow", "محدود (یک اکتاو)"),
    ("standard", "استاندارد (حدود ۱.۵ اکتاو)"),
    ("wide", "گسترده (همراه با خطوط اضافه)"),
)

RANGE_CHOICES_EN = (
    ("narrow", "Narrow (1 Octave)"),
    ("standard", "Standard (~1.5 Octaves)"),
    ("wide", "Wide (With Ledger Lines)"),
)

_WHITE_SET = {0, 2, 4, 5, 7, 9, 11}


class StaffSightWidget(QWidget):
    """High-precision musical staff renderer for Treble and Bass clefs."""

    def __init__(self, settings: dict, themes: dict) -> None:
        super().__init__()
        self.settings = settings
        self.themes = themes
        self.setLayoutDirection(Qt.LeftToRight)
        self.setMinimumHeight(185)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._pos_info: dict = staff_position(60, "treble")
        self._show_guide = False
        self._verdict: str = "idle"  # "idle" | "correct" | "wrong"

    def set_note(self, pos_info: dict, show_guide: bool, verdict: str = "idle") -> None:
        self._pos_info = pos_info
        self._show_guide = show_guide
        self._verdict = verdict
        self.update()

    def _accent(self) -> QColor:
        theme = self.themes.get(self.settings.get("theme", "premium"))
        return QColor(theme[3] if theme else "#FA7189")

    def _draw_clef(self, painter: QPainter, clef: str, x0: float, y_top: float, step: float) -> None:
        painter.setPen(self._accent())
        if clef == "treble":
            painter.setFont(QFont("Segoe UI", 30, QFont.Bold))
            painter.drawText(QRectF(x0 + 6, y_top - 14, 48, step * 4 + 28), Qt.AlignCenter, "𝄞")
        else:
            f3_y = y_top + step
            path = QPainterPath()
            cx, cy = x0 + 24.0, f3_y
            path.moveTo(cx - 8, cy + 2)
            path.cubicTo(cx - 10, cy - 16, cx + 16, cy - 16, cx + 14, cy + 4)
            path.cubicTo(cx + 12, cy + 18, cx - 2, cy + 25, cx - 10, cy + 29)
            painter.setPen(QPen(self._accent(), 3.0, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
            painter.setBrush(self._accent())
            painter.drawEllipse(QPointF(cx - 7, cy + 1), 3.4, 3.4)
            painter.drawEllipse(QPointF(cx + 21, y_top + step * 0.55), 2.5, 2.5)
            painter.drawEllipse(QPointF(cx + 21, y_top + step * 1.45), 2.5, 2.5)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if w < 40 or h < 40:
            return

        painter.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
        painter.setBrush(QColor(12, 10, 24, 145))
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 12, 12)

        step = 15.0
        y_top = (h - step * 4) / 2.0
        y_bottom = y_top + step * 4
        x0, x1 = 26.0, w - 26.0

        painter.setPen(QPen(QColor(235, 232, 248, 150), 1.3))
        for line_i in range(5):
            y = y_top + line_i * step
            painter.drawLine(QPointF(x0, y), QPointF(x1, y))

        info = self._pos_info
        clef = info["clef"]
        self._draw_clef(painter, clef, x0, y_top, step)

        offset = int(info["offset"])
        cx = max(x0 + 95.0, w * 0.52)
        cy = y_bottom - offset * (step / 2.0)

        painter.setPen(QPen(QColor(235, 232, 248, 190), 1.5))
        for loff in info["ledger_offsets"]:
            ly = y_bottom - loff * (step / 2.0)
            painter.drawLine(QPointF(cx - 17, ly), QPointF(cx + 17, ly))

        if self._verdict == "correct":
            note_color = QColor("#2EE6A6")
        elif self._verdict == "wrong":
            note_color = QColor("#FF5C8A")
        else:
            note_color = self._accent()

        acc = info["accidental"]
        if acc:
            painter.setPen(note_color.lighter(130))
            painter.setFont(QFont("Segoe UI", 16, QFont.Bold))
            sym = "♯" if acc == "#" else "♭"
            painter.drawText(QRectF(cx - 32, cy - 14, 18, 28), Qt.AlignCenter, sym)

        painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
        painter.setBrush(note_color)
        painter.drawEllipse(QPointF(cx, cy), 9.2, 6.8)

        painter.setPen(QPen(QColor("#F7F5FC"), 1.8))
        if offset < 4:
            painter.drawLine(QPointF(cx + 8.5, cy), QPointF(cx + 8.5, cy - 38))
        else:
            painter.drawLine(QPointF(cx - 8.5, cy), QPointF(cx - 8.5, cy + 38))

        is_fa = self.settings.get("language") == "fa"
        if is_fa:
            clef_name = "Treble (کلید سل)" if clef == "treble" else "Bass (کلید فا)"
        else:
            clef_name = "Treble Clef" if clef == "treble" else "Bass Clef"
        painter.setPen(QColor(235, 232, 248, 175))
        painter.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        painter.drawText(QRectF(x0 + 4, 8, w - 56, 20), Qt.AlignRight | Qt.AlignVCenter, clef_name)

        if self._show_guide:
            painter.setPen(note_color.lighter(130))
            painter.setFont(QFont("Segoe UI", 11, QFont.Bold))
            painter.drawText(QRectF(cx + 22, cy - 13, 68, 26), Qt.AlignLeft | Qt.AlignVCenter, info["label"])


class SightReadingWidget(QWidget):
    """Sight reading trainer connected directly to Pinkiano virtual/PC/MIDI input."""

    def __init__(
        self,
        settings: dict,
        themes: dict,
        beta_config: dict,
        on_play_note: Callable[[int], None],
    ) -> None:
        super().__init__()
        self.settings = settings
        self.themes = themes
        self.beta_config = beta_config
        self.on_play_note = on_play_note
        self._is_fa = self.settings.get("language") == "fa"

        self._rng = random.Random()
        self._difficulty = "beginner"
        self._clef_pref = "treble"
        self._range_pref = "standard"
        self._target_midi = 60
        self._target_clef = "treble"
        self._prefer_flat = False
        self._correct_count = int(beta_config.get("stats", {}).get("sight_correct", 0))
        self._wrong_count = int(beta_config.get("stats", {}).get("sight_wrong", 0))
        self._prev_active: set[int] = set()
        self._awaiting_release = False
        self._round_done = False

        self._next_timer = QTimer(self)
        self._next_timer.setSingleShot(True)
        self._next_timer.timeout.connect(self.next_question)

        self.setLayoutDirection(Qt.RightToLeft if self._is_fa else Qt.LeftToRight)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        ctrl = QFrame()
        ctrl.setObjectName("card")
        c_row = QHBoxLayout(ctrl)
        c_row.setContentsMargins(14, 10, 14, 10)
        c_row.setSpacing(8)

        self.diff_combo = QComboBox()
        for did, lbl in (DIFFICULTIES_FA if self._is_fa else DIFFICULTIES_EN):
            self.diff_combo.addItem(lbl, did)
        self.diff_combo.setFocusPolicy(Qt.NoFocus)
        self.diff_combo.currentIndexChanged.connect(lambda _=0: self._on_difficulty_changed())

        self.clef_combo = QComboBox()
        for cid, lbl in (CLEF_CHOICES_FA if self._is_fa else CLEF_CHOICES_EN):
            self.clef_combo.addItem(lbl, cid)
        self.clef_combo.setFocusPolicy(Qt.NoFocus)
        self.clef_combo.currentIndexChanged.connect(lambda _=0: self._on_filter_changed())

        self.range_combo = QComboBox()
        for rid, lbl in (RANGE_CHOICES_FA if self._is_fa else RANGE_CHOICES_EN):
            self.range_combo.addItem(lbl, rid)
        self.range_combo.setCurrentIndex(1)
        self.range_combo.setFocusPolicy(Qt.NoFocus)
        self.range_combo.currentIndexChanged.connect(lambda _=0: self._on_filter_changed())

        self.guide_check = QCheckBox("راهنمای نام نت" if self._is_fa else "Show Note Name")
        self.guide_check.setFocusPolicy(Qt.NoFocus)
        self.guide_check.toggled.connect(lambda _=False: self._refresh_staff("idle"))

        skip_btn = QPushButton("نت جدید" if self._is_fa else "New Note")
        skip_btn.setFocusPolicy(Qt.NoFocus)
        skip_btn.clicked.connect(lambda _=False: self.next_question())

        c_row.addWidget(QLabel("سطح:" if self._is_fa else "Level:"))
        c_row.addWidget(self.diff_combo)
        c_row.addWidget(QLabel("کلید:" if self._is_fa else "Clef:"))
        c_row.addWidget(self.clef_combo)
        c_row.addWidget(QLabel("محدوده:" if self._is_fa else "Range:"))
        c_row.addWidget(self.range_combo)
        c_row.addWidget(self.guide_check)
        c_row.addWidget(skip_btn)
        root.addWidget(ctrl)

        stats_bar = QFrame()
        stats_bar.setObjectName("header")
        s_row = QHBoxLayout(stats_bar)
        s_row.setContentsMargins(16, 8, 16, 8)
        s_row.setSpacing(18)
        self.stats_lbl = QLabel("")
        sf = QFont(self.stats_lbl.font())
        sf.setBold(True)
        self.stats_lbl.setFont(sf)
        s_row.addWidget(self.stats_lbl)
        s_row.addStretch(1)
        root.addWidget(stats_bar)

        card = QFrame()
        card.setObjectName("card")
        col = QVBoxLayout(card)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(8)
        self.staff_widget = StaffSightWidget(self.settings, self.themes)
        col.addWidget(self.staff_widget)

        self.answer_lbl = QLabel("")
        af = QFont(self.answer_lbl.font())
        af.setPointSize(11)
        af.setBold(True)
        self.answer_lbl.setFont(af)
        self.answer_lbl.setAlignment(Qt.AlignCenter)
        col.addWidget(self.answer_lbl)
        root.addWidget(card, 1)

        self._update_stats_label()
        self.next_question()

    def _on_difficulty_changed(self) -> None:
        self._difficulty = self.diff_combo.currentData() or "beginner"
        self.clef_combo.blockSignals(True)
        self.range_combo.blockSignals(True)
        try:
            if self._difficulty == "beginner":
                self.clef_combo.setCurrentIndex(0)
                self.range_combo.setCurrentIndex(0)
            elif self._difficulty == "intermediate":
                self.range_combo.setCurrentIndex(1)
            else:
                self.clef_combo.setCurrentIndex(2)
                self.range_combo.setCurrentIndex(2)
            self._clef_pref = self.clef_combo.currentData() or "treble"
            self._range_pref = self.range_combo.currentData() or "standard"
        finally:
            self.clef_combo.blockSignals(False)
            self.range_combo.blockSignals(False)
        self.next_question()

    def _on_filter_changed(self) -> None:
        self._clef_pref = self.clef_combo.currentData() or "treble"
        self._range_pref = self.range_combo.currentData() or "standard"
        self.next_question()

    def _candidate_pool(self, clef: str) -> list[int]:
        if clef == "treble":
            bounds = {"narrow": (60, 72), "standard": (57, 79), "wide": (52, 84)}[self._range_pref]
        else:
            bounds = {"narrow": (48, 60), "standard": (41, 62), "wide": (36, 65)}[self._range_pref]
        lo, hi = bounds
        if self._difficulty == "beginner":
            return [n for n in range(lo, hi + 1) if n % 12 in _WHITE_SET]
        if self._difficulty == "intermediate":
            return [n for n in range(lo, hi + 1) if (n % 12 in _WHITE_SET) or (n % 12 in (1, 3, 6, 8, 10))]
        return list(range(lo, hi + 1))

    def next_question(self) -> None:
        self._next_timer.stop()
        self._round_done = False
        self._awaiting_release = bool(self._prev_active)
        if self._clef_pref == "both":
            self._target_clef = self._rng.choice(["treble", "bass"])
        else:
            self._target_clef = self._clef_pref
        pool = self._candidate_pool(self._target_clef)
        choices = [n for n in pool if n != self._target_midi] or pool
        self._target_midi = self._rng.choice(choices)
        self._prefer_flat = self._rng.choice([False, True]) if (self._target_midi % 12 not in _WHITE_SET) else False
        self.answer_lbl.setText(
            "نت نمایش‌داده‌شده روی حامل را با پیانوی پایین یا MIDI بنوازید."
            if self._is_fa
            else "Play the note shown on the staff using the piano below or MIDI."
        )
        self._refresh_staff("idle")

    def _refresh_staff(self, verdict: str) -> None:
        info = staff_position(self._target_midi, self._target_clef, prefer_flat=self._prefer_flat)
        self.staff_widget.set_note(info, self.guide_check.isChecked(), verdict=verdict)

    def _update_stats_label(self) -> None:
        total = self._correct_count + self._wrong_count
        pct = round((self._correct_count / max(1, total)) * 100)
        if self._is_fa:
            self.stats_lbl.setText(
                f"پاسخ‌های صحیح: {self._correct_count}   |   اشتباه: {self._wrong_count}   |   دقت کل: {pct}%"
            )
        else:
            self.stats_lbl.setText(
                f"Correct: {self._correct_count}   |   Wrong: {self._wrong_count}   |   Accuracy: {pct}%"
            )

    def handle_notes_input(self, active_notes: Iterable[int]) -> None:
        current = {int(n) for n in active_notes}
        newly_pressed = current - self._prev_active
        self._prev_active = current

        if self._round_done:
            return
        if self._awaiting_release:
            if not current:
                self._awaiting_release = False
            return
        if not newly_pressed:
            return

        verdict = check_single_note_match(current, self._target_midi, exact_octave=True)
        expected_name = midi_to_name(self._target_midi, prefer_flat=self._prefer_flat)
        if verdict == "correct":
            self._round_done = True
            self._correct_count += 1
            self.beta_config.setdefault("stats", {})["sight_correct"] = self._correct_count
            save_beta_config(self.beta_config)
            self._refresh_staff("correct")
            self.answer_lbl.setText(
                f"صحیح! نت «{expected_name}» را درست نواختید."
                if self._is_fa
                else f"Correct! You played {expected_name}."
            )
            self._update_stats_label()
            self._next_timer.start(800)
        elif verdict == "wrong":
            self._wrong_count += 1
            self.beta_config.setdefault("stats", {})["sight_wrong"] = self._wrong_count
            save_beta_config(self.beta_config)
            self._refresh_staff("wrong")
            played = " ".join(midi_to_name(n) for n in sorted(current))
            self.answer_lbl.setText(
                f"اشتباه ({played}) — نت صحیح روی حامل «{expected_name}» است."
                if self._is_fa
                else f"Wrong ({played}) — the note on the staff is {expected_name}."
            )
            self._update_stats_label()

    def refresh_theme(self) -> None:
        self.staff_widget.update()

    def cleanup(self) -> None:
        self._next_timer.stop()

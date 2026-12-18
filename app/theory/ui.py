"""Themed PySide6 UI and QPainter diagrams for Pinkiano's Music Theory section."""
from __future__ import annotations

from typing import Callable, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .curriculum import TheoryCategory, TheoryExample, TheoryLesson
from .curriculum_en import get_theory_categories
from .reference import CircleOfFifthsWidget, ScaleLibraryWidget


_WHITE_PITCHES = (0, 2, 4, 5, 7, 9, 11)
_BLACK_PITCHES = {1, 3, 6, 8, 10}
_PITCH_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
# Diatonic step index per pitch class (C=0, D=1, E=2, F=3, G=4, A=5, B=6) + accidental
_DIATONIC_MAP = {
    0: (0, ""),
    1: (0, "#"),
    2: (1, ""),
    3: (2, "b"),
    4: (2, ""),
    5: (3, ""),
    6: (3, "#"),
    7: (4, ""),
    8: (4, "#"),
    9: (5, ""),
    10: (6, "b"),
    11: (6, ""),
}


class TheoryDiagramWidget(QWidget):
    """Crisp QPainter educational diagram matched to Pinkiano's active color theme."""

    def __init__(self, example: TheoryExample, settings: dict, themes: dict) -> None:
        super().__init__()
        self.example = example
        self.settings = settings
        self.themes = themes
        self.setLayoutDirection(Qt.LeftToRight)
        self.setFixedHeight(106)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def _accent(self) -> QColor:
        theme = self.themes.get(self.settings.get("theme", "premium"))
        return QColor(theme[3] if theme else "#FA7189")

    def _secondary(self) -> QColor:
        theme = self.themes.get(self.settings.get("theme", "premium"))
        return QColor(theme[6] if theme else "#A64DF0")

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if w <= 20 or h <= 20:
            return

        # Subtle dark glass backdrop matching Pinkiano cards
        panel_rect = QRectF(1, 1, w - 2, h - 2)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        painter.setBrush(QColor(12, 10, 22, 130))
        painter.drawRoundedRect(panel_rect, 10, 10)

        kind = self.example.diagram_kind
        if kind == "rhythm":
            self._draw_rhythm(painter, w, h)
        elif kind == "staff":
            self._draw_staff(painter, w, h)
        elif kind == "key_sig":
            self._draw_key_signature(painter, w, h)
        else:
            self._draw_mini_keyboard(painter, w, h)

    def _draw_mini_keyboard(self, painter: QPainter, w: float, h: float) -> None:
        notes = self.example.notes
        if notes:
            min_oct = max(2, min(n // 12 - 1 for n in notes))
            max_oct = min(6, max(n // 12 - 1 for n in notes))
            if max_oct == min_oct:
                max_oct = min(6, min_oct + 1)
            start_note = max(36, (min_oct + 1) * 12)
            end_note = min(96, (max_oct + 2) * 12 - 1)
        else:
            start_note, end_note = 60, 83

        whites = [n for n in range(start_note, end_note + 1) if n % 12 not in _BLACK_PITCHES]
        if not whites:
            return

        pad_x, pad_y = 14.0, 10.0
        kb_w = w - 2 * pad_x
        kb_h = h - 2 * pad_y
        key_w = kb_w / len(whites)
        accent = self._accent()
        active_set = set(notes)
        focus = self.example.focus_note

        white_rects: dict[int, QRectF] = {}
        for idx, n in enumerate(whites):
            rect = QRectF(pad_x + idx * key_w, pad_y, key_w - 1.2, kb_h)
            white_rects[n] = rect
            is_hit = n in active_set
            is_focus = n == focus
            if is_hit:
                grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                grad.setColorAt(0, accent.lighter(120 if is_focus else 135))
                grad.setColorAt(1, accent)
                painter.setBrush(grad)
                painter.setPen(QPen(QColor("#FFFFFF") if is_focus else accent.darker(120), 1.4 if is_focus else 1.0))
            else:
                painter.setBrush(QColor("#ECEFF5"))
                painter.setPen(QPen(QColor(0, 0, 0, 60), 0.8))
            painter.drawRoundedRect(rect, 3.5, 3.5)

            if is_hit or n % 12 == 0:
                font = QFont("Segoe UI", 8, QFont.Bold if is_hit else QFont.Normal)
                painter.setFont(font)
                painter.setPen(QColor("#140E1C") if is_hit else QColor("#3A4154"))
                label = f"{_PITCH_NAMES[n % 12]}{n // 12 - 1 if n % 12 == 0 else ''}"
                painter.drawText(rect.adjusted(0, 0, 0, -4), Qt.AlignHCenter | Qt.AlignBottom, label)

        # Black keys
        bw = key_w * 0.56
        bh = kb_h * 0.58
        for n in range(start_note, end_note + 1):
            if n % 12 not in _BLACK_PITCHES:
                continue
            left_rect = white_rects.get(n - 1)
            if left_rect is None:
                continue
            brect = QRectF(left_rect.right() - bw / 2.0, pad_y, bw, bh)
            is_hit = n in active_set
            is_focus = n == focus
            if is_hit:
                painter.setBrush(accent.darker(108))
                painter.setPen(QPen(QColor("#FFFFFF") if is_focus else accent.lighter(130), 1.3))
            else:
                painter.setBrush(QColor("#1C202B"))
                painter.setPen(QPen(QColor(255, 255, 255, 45), 0.7))
            painter.drawRoundedRect(brect, 3.0, 3.0)

    def _draw_staff_lines(self, painter: QPainter, x0: float, x1: float, y_top: float, step: float) -> float:
        painter.setPen(QPen(QColor(235, 232, 248, 120), 1.0))
        for i in range(5):
            y = y_top + i * step
            painter.drawLine(QPointF(x0, y), QPointF(x1, y))
        # G clef tag on the left
        painter.setPen(self._accent())
        painter.setFont(QFont("Segoe UI", 16, QFont.Bold))
        painter.drawText(QRectF(x0 + 4, y_top - 4, 28, step * 4 + 8), Qt.AlignCenter, "𝄞")
        return y_top + 4 * step  # E4 bottom line

    def _draw_staff(self, painter: QPainter, w: float, h: float) -> None:
        x0, x1 = 16.0, w - 16.0
        step = 11.0
        y_top = 22.0
        y_e4 = self._draw_staff_lines(painter, x0, x1, y_top, step)
        notes = self.example.notes[:10]
        if not notes:
            return
        accent = self._accent()
        usable_w = max(40.0, (x1 - x0) - 54.0)
        dx = usable_w / max(1, len(notes))
        for idx, midi in enumerate(notes):
            octv = midi // 12 - 1
            diat, acc = _DIATONIC_MAP[midi % 12]
            # E4 = octv 4, diat 2 -> steps above E4
            steps_from_e4 = (octv - 4) * 7 + (diat - 2)
            cy = y_e4 - steps_from_e4 * (step / 2.0)
            cx = x0 + 46.0 + dx * (idx + 0.5)
            # Ledger line for C4 or A5
            if steps_from_e4 <= -2:
                painter.setPen(QPen(QColor(235, 232, 248, 150), 1.1))
                painter.drawLine(QPointF(cx - 10, y_e4 + step), QPointF(cx + 10, y_e4 + step))
            if steps_from_e4 >= 10:
                painter.setPen(QPen(QColor(235, 232, 248, 150), 1.1))
                painter.drawLine(QPointF(cx - 10, y_top - step), QPointF(cx + 10, y_top - step))

            is_focus = midi == self.example.focus_note
            painter.setPen(QPen(QColor("#FFFFFF") if is_focus else accent, 1.4))
            painter.setBrush(accent if is_focus else accent.lighter(120))
            painter.drawEllipse(QPointF(cx, cy), 5.6, 4.2)
            # Stem
            painter.setPen(QPen(QColor("#F7F5FC"), 1.3))
            if steps_from_e4 < 4:
                painter.drawLine(QPointF(cx + 5.2, cy), QPointF(cx + 5.2, cy - 22))
            else:
                painter.drawLine(QPointF(cx - 5.2, cy), QPointF(cx - 5.2, cy + 22))
            if acc:
                painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
                painter.drawText(QRectF(cx - 16, cy - 8, 10, 16), Qt.AlignCenter, acc)
            # Note name under staff
            painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
            painter.setPen(QColor("#E9E6F5"))
            painter.drawText(QRectF(cx - 18, h - 22, 36, 16), Qt.AlignCenter, f"{_PITCH_NAMES[midi % 12]}{octv}")

    def _draw_key_signature(self, painter: QPainter, w: float, h: float) -> None:
        x0, x1 = 16.0, w - 16.0
        step = 11.0
        y_top = 20.0
        y_e4 = self._draw_staff_lines(painter, x0, x1, y_top, step)
        meta = self.example.diagram_meta or {}
        sharps = int(meta.get("sharps", 0))
        flats = int(meta.get("flats", 0))
        # Staff steps above E4 for sharps (F5, C5, G5, D5, A4, E5, B4) and flats (B4, E5, A4, D5, G4, C5, F4)
        sharp_steps = (8, 5, 9, 6, 3, 7, 4)
        flat_steps = (4, 7, 3, 6, 2, 5, 1)
        accent = self._accent()
        painter.setPen(accent)
        painter.setFont(QFont("Segoe UI", 12, QFont.Bold))
        pos_x = x0 + 44.0
        for i in range(min(sharps, 7)):
            cy = y_e4 - sharp_steps[i] * (step / 2.0)
            painter.drawText(QRectF(pos_x + i * 16, cy - 10, 14, 20), Qt.AlignCenter, "♯")
        for i in range(min(flats, 7)):
            cy = y_e4 - flat_steps[i] * (step / 2.0)
            painter.drawText(QRectF(pos_x + i * 16, cy - 10, 14, 20), Qt.AlignCenter, "♭")

        caption = meta.get("caption", self.example.intervals)
        if caption:
            painter.setPen(QColor("#F7F5FC"))
            painter.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
            text_w = max(40.0, w - x0 - 185)
            painter.drawText(QRectF(x0 + 165, y_top, text_w, step * 4), Qt.AlignVCenter | Qt.AlignRight, caption)

    def _draw_rhythm(self, painter: QPainter, w: float, h: float) -> None:
        meta = self.example.diagram_meta or {}
        mode = meta.get("mode", "values")
        accent = self._accent()
        sec = self._secondary()

        if mode == "values":
            is_en = self.settings.get("language", "en") == "en"
            items = (
                [
                    ("Whole (4)", "whole"),
                    ("Half (2)", "half"),
                    ("Quarter (1)", "quarter"),
                    ("Eighth (½)", "eighth"),
                    ("16th (¼)", "sixteenth"),
                ]
                if is_en
                else [
                    ("گِرد (۴)", "whole"),
                    ("سفید (۲)", "half"),
                    ("سیاه (۱)", "quarter"),
                    ("چنگ (½)", "eighth"),
                    ("دولاچنگ (¼)", "sixteenth"),
                ]
            )
            col_w = (w - 24.0) / len(items)
            for idx, (label, shape) in enumerate(items):
                cx = 12.0 + col_w * (idx + 0.5)
                cy = 50.0
                painter.setPen(QPen(accent if idx % 2 == 0 else QColor("#F7F5FC"), 1.7))
                painter.setBrush(Qt.NoBrush if shape in ("whole", "half") else (accent if idx % 2 == 0 else QColor("#F7F5FC")))
                painter.drawEllipse(QPointF(cx, cy), 7.0, 5.0)
                if shape != "whole":
                    painter.drawLine(QPointF(cx + 6.8, cy), QPointF(cx + 6.8, cy - 26.0))
                if shape in ("eighth", "sixteenth"):
                    painter.drawLine(QPointF(cx + 6.8, cy - 26.0), QPointF(cx + 15.0, cy - 18.0))
                if shape == "sixteenth":
                    painter.drawLine(QPointF(cx + 6.8, cy - 20.0), QPointF(cx + 15.0, cy - 12.0))
                painter.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
                painter.setPen(QColor("#E9E6F5"))
                painter.drawText(QRectF(cx - col_w / 2, h - 28, col_w, 20), Qt.AlignCenter, label)
            return

        # Beat pulse diagram for 3/4, 4/4, 6/8
        sig = meta.get("sig", "4/4")
        painter.setPen(accent)
        painter.setFont(QFont("Segoe UI", 16, QFont.Bold))
        painter.drawText(QRectF(16, 14, 58, h - 28), Qt.AlignCenter, sig)

        beats = list(self.example.note_labels)
        if not beats:
            return
        start_x = 84.0
        usable_w = max(60.0, w - start_x - 18.0)
        bw = usable_w / len(beats)
        for idx, lbl in enumerate(beats):
            is_down = idx == 0 or (sig == "6/8" and idx == 3) or (sig == "3/4" and idx == 3)
            box_h = 48.0 if is_down else 30.0
            rx = start_x + idx * bw + 4.0
            rw = max(18.0, bw - 8.0)
            ry = 62.0 - box_h
            painter.setPen(QPen(QColor("#FFFFFF") if is_down else QColor(255, 255, 255, 65), 1.2))
            painter.setBrush(accent if is_down else sec)
            painter.drawRoundedRect(QRectF(rx, ry, rw, box_h), 6, 6)
            painter.setPen(QColor("#F7F5FC"))
            painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
            painter.drawText(QRectF(start_x + idx * bw, 68, bw, 24), Qt.AlignCenter, lbl)


class MusicTheoryView(QWidget):
    """Interactive Music Theory module styled consistently with Pinkiano."""

    def __init__(
        self,
        settings: dict,
        themes: dict,
        on_back: Callable[[], None],
        on_highlight_notes: Callable[[Sequence[int], int | None], None],
        on_play_example: Callable[[TheoryExample], None],
        on_play_single_note: Callable[[int], None],
        on_stop_playback: Callable[[], None],
    ) -> None:
        super().__init__()
        self.settings = settings
        self.themes = themes
        self.on_back = on_back
        self.on_highlight_notes = on_highlight_notes
        self.on_play_example = on_play_example
        self.on_play_single_note = on_play_single_note
        self.on_stop_playback = on_stop_playback
        self._diagrams: list[TheoryDiagramWidget] = []
        self._cat_buttons: list[QPushButton] = []
        self._active_category_idx = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # --- Top navigation bar
        header = QFrame()
        header.setObjectName("header")
        h_row = QHBoxLayout(header)
        h_row.setContentsMargins(15, 8, 15, 8)
        h_row.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self._title_lbl = QLabel("")
        self._title_lbl.setObjectName("brand")
        self._header_sub = QLabel("")
        self._header_sub.setObjectName("subtitle")
        title_col.addWidget(self._title_lbl)
        title_col.addWidget(self._header_sub)

        self._stop_btn = QPushButton("")
        self._stop_btn.setFocusPolicy(Qt.NoFocus)
        self._stop_btn.clicked.connect(lambda _=False: self.on_stop_playback())

        self._back_btn = QPushButton("")
        self._back_btn.setFocusPolicy(Qt.NoFocus)
        self._back_btn.clicked.connect(lambda _=False: self._handle_back())

        h_row.addLayout(title_col, 1)
        h_row.addWidget(self._stop_btn)
        h_row.addWidget(self._back_btn)
        root.addWidget(header)

        # --- Existing lesson browser
        body = QHBoxLayout()
        body.setSpacing(10)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(250)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(12, 12, 12, 12)
        sb_layout.setSpacing(7)

        self._sb_title = QLabel("")
        self._sb_title.setObjectName("eyebrow")
        sb_layout.addWidget(self._sb_title)

        for idx in range(len(get_theory_categories(self._lang()))):
            btn = QPushButton("")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _=False, i=idx: self.select_category(i))
            self._cat_buttons.append(btn)
            sb_layout.addWidget(btn)

        sb_layout.addStretch(1)

        self._hint_lbl = QLabel("")
        self._hint_lbl.setObjectName("muted")
        self._hint_lbl.setWordWrap(True)
        sb_layout.addWidget(self._hint_lbl)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self._content_holder = QWidget()
        self._content_layout = QVBoxLayout(self._content_holder)
        self._content_layout.setContentsMargins(2, 0, 6, 6)
        self._content_layout.setSpacing(10)
        self.scroll.setWidget(self._content_holder)

        body.addWidget(sidebar)
        body.addWidget(self.scroll, 1)

        self._reference_tabs = QTabWidget()
        self.scale_library = ScaleLibraryWidget(self.settings)
        self.circle_of_fifths = CircleOfFifthsWidget(self.settings, self.themes)
        self.scale_library.root_changed.connect(
            lambda root: self.circle_of_fifths.set_selected_root(root, False)
        )

        def sync_circle_selection(root: str, is_minor: bool) -> None:
            self.scale_library.set_root(root)
            self.circle_of_fifths.set_selected_root(root, is_minor)

        self.circle_of_fifths.root_selected.connect(sync_circle_selection)
        self._reference_tabs.addTab(self.scale_library, "")
        self._reference_tabs.addTab(self.circle_of_fifths, "")
        lesson_panel = QWidget()
        lesson_panel.setLayout(body)
        self._reference_tabs.addTab(lesson_panel, "")
        root.addWidget(self._reference_tabs, 1)

        self.refresh_language()

    def _lang(self) -> str:
        return "fa" if self.settings.get("language") == "fa" else "en"

    def set_language(self, lang: str) -> None:
        self.settings["language"] = "fa" if lang == "fa" else "en"
        self.refresh_language()

    def refresh_language(self) -> None:
        lang = self._lang()
        is_fa = lang == "fa"
        self.setLayoutDirection(Qt.RightToLeft if is_fa else Qt.LeftToRight)
        self._title_lbl.setText("تئوری موسیقی · Music Theory" if is_fa else "Music Theory")
        self._stop_btn.setText("توقف صدا" if is_fa else "Stop Sound")
        self._back_btn.setText("بازگشت به پیانو" if is_fa else "Back to Piano")
        self._sb_title.setText("سرفصل‌های آموزشی" if is_fa else "CURRICULUM TOPICS")
        self.scale_library.refresh_language()
        self._reference_tabs.setTabText(
            0, "گام‌ها و مُدها" if is_fa else "Scales & Modes"
        )
        self._reference_tabs.setTabText(
            1, "دایره پنجم‌ها" if is_fa else "Circle of Fifths"
        )
        self._reference_tabs.setTabText(2, "درس‌ها" if is_fa else "Lessons")
        self._hint_lbl.setText(
            "نکته: برای دیدن جایگاه نت‌ها و شنیدن مثال‌ها روی دکمه‌های هر درس کلیک کنید."
            if is_fa
            else "Tip: Click any example button to highlight and hear the notes on the piano."
        )
        cats = get_theory_categories(lang)
        if not cats:
            self._header_sub.setText(
                "بخش تئوری موسیقی آماده محتوای جدید است"
                if is_fa
                else "Ready for new Music Theory content"
            )
            self._show_empty_state(is_fa)
            return
        for idx, btn in enumerate(self._cat_buttons):
            if idx < len(cats):
                cat = cats[idx]
                unit = "درس" if is_fa else ("lesson" if len(cat.lessons) == 1 else "lessons")
                btn.setText(f"{cat.title}  ({len(cat.lessons)} {unit})")
                btn.setToolTip(cat.english_title if is_fa else cat.title)
        self.select_category(self._active_category_idx)

    def _show_empty_state(self, is_fa: bool) -> None:
        self._clear_lessons()
        self.on_highlight_notes((), None)
        card = QFrame()
        card.setObjectName("card")
        col = QVBoxLayout(card)
        col.setContentsMargins(24, 24, 24, 24)
        col.setSpacing(10)

        eyebrow = QLabel("MUSIC THEORY")
        eyebrow.setObjectName("eyebrow")
        col.addWidget(eyebrow)

        title = QLabel(
            "محتوای تئوری موسیقی در حال حاضر خالی است"
            if is_fa
            else "No Music Theory Lessons Yet"
        )
        t_font = QFont(title.font())
        t_font.setPointSize(13)
        t_font.setBold(True)
        title.setFont(t_font)
        title.setWordWrap(True)
        col.addWidget(title)

        desc = QLabel(
            "این بخش برای افزودن درس‌ها و تمرین‌های جدید تئوری موسیقی آماده شده است."
            if is_fa
            else "This section has been cleared and is ready for new interactive lessons in future updates."
        )
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        col.addWidget(desc)

        self._content_layout.addWidget(card)
        self._content_layout.addStretch(1)

    def _handle_back(self) -> None:
        self.on_stop_playback()
        self.on_back()

    def refresh_theme(self) -> None:
        for diagram in self._diagrams:
            diagram.update()
        self.circle_of_fifths.update()

    def _clear_lessons(self) -> None:
        self._diagrams.clear()
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def select_category(self, index: int) -> None:
        lang = self._lang()
        is_fa = lang == "fa"
        cats = get_theory_categories(lang)
        if not cats:
            self._show_empty_state(is_fa)
            return
        if not (0 <= index < len(cats)):
            return
        self._active_category_idx = index
        for idx, btn in enumerate(self._cat_buttons):
            btn.setChecked(idx == index)

        cat: TheoryCategory = cats[index]
        if is_fa:
            self._header_sub.setText(f"{cat.title} ({cat.english_title}) — {len(cat.lessons)} مبحث")
        else:
            self._header_sub.setText(f"{cat.title} — {len(cat.lessons)} lessons")
        self._clear_lessons()

        intro = QFrame()
        intro.setObjectName("card")
        intro_col = QVBoxLayout(intro)
        intro_col.setContentsMargins(14, 12, 14, 12)
        intro_col.setSpacing(4)
        eyebrow = QLabel(cat.english_title.upper())
        eyebrow.setObjectName("eyebrow")
        desc = QLabel(cat.description)
        desc.setWordWrap(True)
        intro_col.addWidget(eyebrow)
        intro_col.addWidget(desc)
        self._content_layout.addWidget(intro)

        first_example: TheoryExample | None = None
        for lesson in cat.lessons:
            self._content_layout.addWidget(self._build_lesson_card(lesson))
            if first_example is None and lesson.examples:
                first_example = lesson.examples[0]
        self._content_layout.addStretch(1)

        if first_example is not None:
            self.on_highlight_notes(first_example.notes, first_example.focus_note)

    def _build_lesson_card(self, lesson: TheoryLesson) -> QFrame:
        is_fa = self._lang() == "fa"
        card = QFrame()
        card.setObjectName("card")
        col = QVBoxLayout(card)
        col.setContentsMargins(15, 13, 15, 14)
        col.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(lesson.title)
        t_font = QFont(title.font())
        t_font.setPointSize(12)
        t_font.setBold(True)
        title.setFont(t_font)
        title.setWordWrap(True)
        level = QLabel(f"سطح: {lesson.level}" if is_fa else f"Level: {lesson.level}")
        level.setObjectName("eyebrow")
        top.addWidget(title, 1)
        top.addWidget(level)
        col.addLayout(top)

        summary = QLabel(lesson.summary)
        summary.setObjectName("muted")
        summary.setWordWrap(True)
        col.addWidget(summary)

        body = QLabel(lesson.body)
        body.setWordWrap(True)
        col.addWidget(body)

        if lesson.terms:
            terms_box = QFrame()
            terms_box.setObjectName("header")
            t_col = QVBoxLayout(terms_box)
            t_col.setContentsMargins(10, 8, 10, 8)
            t_col.setSpacing(4)
            t_head = QLabel("اصطلاحات کلیدی" if is_fa else "KEY TERMS")
            t_head.setObjectName("eyebrow")
            t_col.addWidget(t_head)
            terms_text = "   |   ".join(f"{a} ({b})" for a, b in lesson.terms)
            t_lbl = QLabel(terms_text)
            t_lbl.setWordWrap(True)
            t_col.addWidget(t_lbl)
            col.addWidget(terms_box)

        if lesson.tip:
            tip_lbl = QLabel(f"راهنما: {lesson.tip}" if is_fa else f"Tip: {lesson.tip}")
            tip_lbl.setObjectName("muted")
            tip_lbl.setWordWrap(True)
            col.addWidget(tip_lbl)

        for ex in lesson.examples:
            col.addWidget(self._build_example_box(ex))

        return card

    def _build_example_box(self, ex: TheoryExample) -> QFrame:
        is_fa = self._lang() == "fa"
        box = QFrame()
        box.setObjectName("header")
        col = QVBoxLayout(box)
        col.setContentsMargins(12, 10, 12, 10)
        col.setSpacing(7)

        ex_top = QHBoxLayout()
        ex_top.setSpacing(8)
        ex_title = QLabel(ex.title)
        e_font = QFont(ex_title.font())
        e_font.setBold(True)
        ex_title.setFont(e_font)
        ex_title.setWordWrap(True)

        show_btn = QPushButton("نمایش روی پیانو" if is_fa else "Show on Piano")
        show_btn.setFocusPolicy(Qt.NoFocus)
        show_btn.clicked.connect(
            lambda _=False, n=ex.notes, f=ex.focus_note: self.on_highlight_notes(n, f)
        )

        play_btn = QPushButton("شنیدن مثال" if is_fa else "Play Example")
        play_btn.setFocusPolicy(Qt.NoFocus)
        play_btn.clicked.connect(lambda _=False, example=ex: self._trigger_example(example))

        ex_top.addWidget(ex_title, 1)
        ex_top.addWidget(show_btn)
        ex_top.addWidget(play_btn)
        col.addLayout(ex_top)

        if ex.intervals:
            iv_prefix = "ساختار و فواصل:" if is_fa else "Structure & Intervals:"
            iv = QLabel(f"{iv_prefix} {ex.intervals}")
            iv.setObjectName("muted")
            iv.setWordWrap(True)
            col.addWidget(iv)

        diagram = TheoryDiagramWidget(ex, self.settings, self.themes)
        self._diagrams.append(diagram)
        col.addWidget(diagram)

        # Clickable note chips that highlight & sound individual notes on the real piano
        if ex.notes and ex.note_labels:
            pairs = list(zip(ex.notes, ex.note_labels))
            for chunk_start in range(0, len(pairs), 7):
                row = QHBoxLayout()
                row.setSpacing(6)
                for midi_note, label in pairs[chunk_start : chunk_start + 7]:
                    nbtn = QPushButton(label)
                    nbtn.setFocusPolicy(Qt.NoFocus)
                    nbtn.setToolTip(
                        "کلیک کنید تا نت روی پیانو مشخص و پخش شود"
                        if is_fa
                        else "Click to highlight and hear this note on the piano"
                    )
                    nbtn.clicked.connect(
                        lambda _=False, m=midi_note: self._trigger_single_note(m)
                    )
                    row.addWidget(nbtn)
                row.addStretch(1)
                col.addLayout(row)

        return box

    def _trigger_example(self, ex: TheoryExample) -> None:
        self.on_highlight_notes(ex.notes, ex.focus_note)
        self.on_play_example(ex)

    def _trigger_single_note(self, midi_note: int) -> None:
        self.on_highlight_notes((midi_note,), midi_note)
        self.on_play_single_note(midi_note)

"""Custom glassmorphic Qt widgets: GlassComboBox, NeuButton, LiveChordDisplay, ShortcutCaptureButton."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedLayout,
    QWidget,
)

from app.core.i18n import THEMES, tr
from app.core.music import analyze_notes
from app.core.settings import normalize_shortcut_text

from .theme import contrast_text, draw_vector_icon, mix_hex, paint_glass_background


class GlassComboBox(QComboBox):
    """QComboBox with a clean vector downward chevron drawn on the right."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        rect = QRectF(self.width() - 20, (self.height() - 12) / 2, 12, 12)
        color = QColor(247, 245, 252, 195)
        draw_vector_icon(painter, "down", rect, color, stroke=1.7)


class NeuButton(QPushButton):
    """Theme-aware glass/neumorphic button with crisp vector icons."""

    def __init__(
        self, text: str, settings: dict, icon_kind: str | None = None
    ) -> None:
        super().__init__(text)
        self.settings = settings
        self.icon_kind = icon_kind
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        has_text = bool(self.text())
        icon_w = 16 if self.icon_kind else 0
        gap = 7 if (self.icon_kind and has_text) else 0
        text_w = metrics.horizontalAdvance(self.text()) if has_text else 0
        pad_x = 24 if has_text else 16
        return QSize(
            max(36, icon_w + gap + text_w + pad_x), max(34, metrics.height() + 16)
        )

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        theme = THEMES[self.settings["theme"]]
        accent = QColor(theme[3])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        face = QRectF(self.rect()).adjusted(1, 1, -1, -1)

        if self.isDown() or self.isChecked():
            grad = QLinearGradient(face.topLeft(), face.bottomLeft())
            grad.setColorAt(0, accent.lighter(108))
            grad.setColorAt(1, accent.darker(110))
            fill_brush = grad
            border_col = accent
            fg_col = QColor(contrast_text(theme[3]))
            highlight_alpha = 55
        elif self.underMouse():
            base = QColor(mix_hex(theme[2], "#FFFFFF", 0.20))
            base.setAlpha(225)
            fill_brush = base
            border_col = accent
            fg_col = QColor("#FFFFFF")
            highlight_alpha = 40
        else:
            base = QColor(mix_hex(theme[2], "#FFFFFF", 0.10))
            base.setAlpha(200)
            fill_brush = base
            border_col = QColor(255, 255, 255, 42)
            fg_col = QColor("#F7F5FC")
            highlight_alpha = 26

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 50))
        painter.drawRoundedRect(face.translated(0, 1.2), 9, 9)

        painter.setPen(QPen(border_col, 1.0))
        painter.setBrush(fill_brush)
        painter.drawRoundedRect(face, 9, 9)

        painter.setPen(QPen(QColor(255, 255, 255, highlight_alpha), 0.9))
        painter.drawLine(
            QPointF(face.left() + 8, face.top() + 1),
            QPointF(face.right() - 8, face.top() + 1),
        )

        text = self.text()
        if self.icon_kind and text:
            font = painter.font()
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            tw = painter.fontMetrics().horizontalAdvance(text)
            total_w = 14 + 7 + tw
            start_x = face.center().x() - total_w / 2
            icon_rect = QRectF(start_x, face.center().y() - 7, 14, 14)
            draw_vector_icon(painter, self.icon_kind, icon_rect, fg_col)
            text_rect = QRectF(start_x + 21, face.top(), tw + 2, face.height())
            painter.setPen(fg_col)
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, text)
        elif self.icon_kind:
            icon_rect = QRectF(
                face.center().x() - 7.5, face.center().y() - 7.5, 15, 15
            )
            draw_vector_icon(painter, self.icon_kind, icon_rect, fg_col)
        else:
            painter.setPen(fg_col)
            font = painter.font()
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.drawText(face, Qt.AlignCenter, text)


class VolumeIcon(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(18, 18)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        draw_vector_icon(
            painter,
            "volume",
            QRectF(1, 1, 16, 16),
            QColor(247, 245, 252, 200),
            stroke=1.6,
        )


class LiveChordDisplay(QWidget):
    """Fixed-size live chord & note display so playing notes never resizes the UI."""

    def __init__(self, settings: dict | None = None) -> None:
        super().__init__()
        self.settings = settings or {}
        self.setLayoutDirection(Qt.LeftToRight)
        self.setFixedHeight(58)
        self.setMinimumWidth(260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)

        empty_page = QWidget()
        empty_page.setFixedHeight(58)
        empty_row = QHBoxLayout(empty_page)
        empty_row.setContentsMargins(2, 0, 2, 0)
        self._empty_label = QLabel(tr(self.settings, "chord_empty"))
        self._empty_label.setObjectName("chordEmpty")
        self._empty_label.setFixedHeight(52)
        self._empty_label.setAlignment(Qt.AlignCenter)
        empty_row.addWidget(self._empty_label, 1)

        active_page = QWidget()
        active_page.setFixedHeight(58)
        active_row = QHBoxLayout(active_page)
        active_row.setContentsMargins(2, 0, 2, 0)
        active_row.setSpacing(10)
        active_row.setAlignment(Qt.AlignVCenter)

        self.chord_label = QLabel("")
        self.chord_label.setObjectName("chordName")
        self.chord_label.setFixedHeight(52)
        self.chord_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)

        self.chips_row = QHBoxLayout()
        self.chips_row.setContentsMargins(0, 0, 0, 0)
        self.chips_row.setSpacing(6)
        self.chips_row.setAlignment(Qt.AlignVCenter)

        self._chips: list[QLabel] = []
        for _ in range(7):
            chip = QLabel("")
            chip.setObjectName("noteChip")
            chip.setFixedHeight(32)
            chip.setAlignment(Qt.AlignCenter)
            chip.hide()
            self._chips.append(chip)
            self.chips_row.addWidget(chip)

        active_row.addStretch(1)
        active_row.addWidget(self.chord_label)
        active_row.addLayout(self.chips_row)
        active_row.addStretch(1)

        self._stack.addWidget(empty_page)
        self._stack.addWidget(active_page)
        self._stack.setCurrentIndex(0)

    def set_language(self, lang: str) -> None:
        self.settings["language"] = "fa" if lang == "fa" else "en"
        self.refresh_language()

    def refresh_language(self) -> None:
        self._empty_label.setText(tr(self.settings, "chord_empty"))

    def minimumSizeHint(self) -> QSize:
        return QSize(260, 58)

    def sizeHint(self) -> QSize:
        return QSize(420, 58)

    def set_notes(self, notes) -> None:
        chord, labels = analyze_notes(notes)
        if not labels:
            self.chord_label.setText("")
            self.chord_label.hide()
            for chip in self._chips:
                chip.hide()
            self._stack.setCurrentIndex(0)
            return

        if chord:
            self.chord_label.setText(chord)
            self.chord_label.show()
        else:
            self.chord_label.setText("")
            self.chord_label.hide()

        shown = list(labels[:6])
        if len(labels) > 6:
            shown.append(f"+{len(labels) - 6}")
        for idx, chip in enumerate(self._chips):
            if idx < len(shown):
                chip.setText(shown[idx])
                chip.show()
            else:
                chip.hide()
        self._stack.setCurrentIndex(1)


class ShortcutCaptureButton(NeuButton):
    """Click and press any key combination to bind a favorite shortcut."""

    shortcut_changed = Signal(str)

    _MODIFIER_KEYS = {
        Qt.Key_Control,
        Qt.Key_Shift,
        Qt.Key_Alt,
        Qt.Key_Meta,
        Qt.Key_AltGr,
    }

    def __init__(self, shortcut: str, settings: dict) -> None:
        super().__init__(shortcut or tr(settings, "sc_none"), settings)
        self._shortcut = shortcut
        self._listening = False
        self.setCheckable(True)
        self.setMinimumWidth(145)
        self.setToolTip(tr(settings, "sc_tip"))
        self.clicked.connect(self._toggle_listen)

    def shortcut(self) -> str:
        return self._shortcut

    def set_shortcut(self, shortcut: str) -> None:
        self._shortcut = shortcut
        if not self._listening:
            self.setText(shortcut or tr(self.settings, "sc_none"))

    def _toggle_listen(self) -> None:
        if self._listening:
            self._stop_listening()
        else:
            self._listening = True
            self.setChecked(True)
            self.setText(tr(self.settings, "sc_press"))
            self.setFocus()
            self.grabKeyboard()

    def _stop_listening(self) -> None:
        if self._listening:
            self._listening = False
            self.releaseKeyboard()
        self.setChecked(False)
        self.setText(self._shortcut or tr(self.settings, "sc_none"))

    def keyPressEvent(self, event) -> None:
        if not self._listening:
            super().keyPressEvent(event)
            return
        event.accept()
        key = event.key()
        if key in self._MODIFIER_KEYS or key == 0:
            return
        mods = event.modifiers()
        if key == Qt.Key_Escape and not mods:
            self._stop_listening()
            return
        if hasattr(event, "keyCombination"):
            raw = QKeySequence(event.keyCombination()).toString(
                QKeySequence.PortableText
            )
        else:
            raw = QKeySequence(key).toString(QKeySequence.PortableText)
        first = raw.split(",")[0].strip()
        if first.lower() == "f12":
            self._stop_listening()
            QMessageBox.information(
                self, "Pinkiano", tr(self.settings, "sc_f12_warn")
            )
            return
        norm = normalize_shortcut_text(first)
        if not norm:
            self._stop_listening()
            return
        self._listening = False
        self.releaseKeyboard()
        self.setChecked(False)
        self.set_shortcut(norm)
        self.shortcut_changed.emit(norm)

    def focusOutEvent(self, event) -> None:
        if self._listening:
            self._stop_listening()
        super().focusOutEvent(event)


class GlassWindow(QWidget):
    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings
        self._grad_phase = 0.0
        self._grad_timer = QTimer(self)
        self._grad_timer.setInterval(50)
        self._grad_timer.timeout.connect(self._advance_gradient)

    def _advance_gradient(self) -> None:
        if not self.settings.get("gradient_animation", True):
            self._grad_timer.stop()
            return
        # Continuous 24-second cycle (50 ms * ~480 ticks).  Sin-based phase
        # keeps every point differentiable and avoids abrupt wrap/reset jumps.
        self._grad_phase = (getattr(self, "_grad_phase", 0.0) + (math.tau / 480.0)) % math.tau
        self.update()

    def set_gradient_animation(self, enabled: bool) -> None:
        if enabled and self.isVisible():
            if not self._grad_timer.isActive():
                self._grad_timer.start()
        else:
            self._grad_timer.stop()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.settings.get("gradient_animation", True) and not self._grad_timer.isActive():
            self._grad_timer.start()

    def hideEvent(self, event) -> None:
        self._grad_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        paint_glass_background(self, self.settings, self._grad_phase)

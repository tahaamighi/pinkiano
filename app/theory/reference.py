"""Scales and interactive Circle of Fifths reference widgets."""
from __future__ import annotations

import math
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .scales import (
    CIRCLE_KEYS,
    ROOT_NOTES,
    SCALES,
    circle_selection,
    pitch_class,
    root_for_pitch_class,
    scale_note_names,
)


class ScaleLibraryWidget(QWidget):
    root_changed = Signal(str)

    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings
        self.root = "C"
        self._title_labels: list[QLabel] = []
        self._note_labels: list[QLabel] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        root_row = QHBoxLayout()
        root_row.setSpacing(10)
        root_label = QLabel("")
        root_label.setObjectName("eyebrow")
        self._root_label = root_label
        self.root_combo = QComboBox()
        self.root_combo.addItems(ROOT_NOTES)
        self.root_combo.setFixedWidth(100)
        self.root_combo.currentTextChanged.connect(self.set_root)
        root_row.addWidget(root_label)
        root_row.addWidget(self.root_combo)
        root_row.addStretch(1)
        layout.addLayout(root_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        content = QWidget()
        self._rows_layout = QVBoxLayout(content)
        self._rows_layout.setContentsMargins(2, 2, 8, 8)
        self._rows_layout.setSpacing(7)
        for definition in SCALES:
            card = QFrame()
            card.setObjectName("card")
            row = QVBoxLayout(card)
            row.setContentsMargins(12, 8, 12, 8)
            row.setSpacing(3)

            title = QLabel("")
            title_font = QFont(title.font())
            title_font.setBold(True)
            title.setFont(title_font)
            notes = QLabel("")
            notes.setObjectName("muted")
            notes.setWordWrap(True)
            self._title_labels.append(title)
            self._note_labels.append(notes)
            row.addWidget(title)
            row.addWidget(notes)
            self._rows_layout.addWidget(card)
        self._rows_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        self.refresh_language()
        self._refresh_notes()

    def refresh_language(self) -> None:
        self._root_label.setText(
            "کلید" if self.settings.get("language") == "fa" else "ROOT NOTE"
        )

    def set_root(self, root: str) -> None:
        if root not in ROOT_NOTES:
            root = root_for_pitch_class(pitch_class(root))
        if root == self.root:
            return
        self.root = root
        index = self.root_combo.findText(root)
        if index >= 0 and self.root_combo.currentIndex() != index:
            self.root_combo.blockSignals(True)
            self.root_combo.setCurrentIndex(index)
            self.root_combo.blockSignals(False)
        self._refresh_notes()
        self.root_changed.emit(root)

    def _refresh_notes(self) -> None:
        for definition, title, notes in zip(
            SCALES, self._title_labels, self._note_labels
        ):
            title.setText(f"{self.root} {definition.name}")
            notes.setText(" – ".join(scale_note_names(self.root, definition)))


class CircleOfFifthsWidget(QWidget):
    root_selected = Signal(str, bool)

    def __init__(self, settings: dict, themes: dict) -> None:
        super().__init__()
        self.settings = settings
        self.themes = themes
        self.root = "C"
        self.is_minor = False
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_selected_root(self, root: str, is_minor: bool = False) -> None:
        self.root = root
        self.is_minor = is_minor
        self.update()

    def _colors(self) -> tuple[QColor, QColor]:
        theme = self.themes.get(self.settings.get("theme", "premium"))
        return (
            QColor(theme[3] if theme else "#FA7189"),
            QColor(theme[6] if theme else "#A64DF0"),
        )

    def _node_positions(self) -> list[tuple[QPointF, QPointF, float]]:
        radius = max(80.0, min(self.width(), self.height()) / 2.0 - 20.0)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        result = []
        for index in range(len(CIRCLE_KEYS)):
            angle = math.radians(-90 + index * 30)
            outer_r = radius * 0.76
            inner_r = radius * 0.47
            outer = QPointF(
                center.x() + math.cos(angle) * outer_r,
                center.y() + math.sin(angle) * outer_r,
            )
            inner = QPointF(
                center.x() + math.cos(angle) * inner_r,
                center.y() + math.sin(angle) * inner_r,
            )
            result.append((outer, inner, min(25.0, radius * 0.16)))
        return result

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        accent, secondary = self._colors()
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        radius = max(80.0, min(self.width(), self.height()) / 2.0 - 20.0)
        positions = self._node_positions()

        painter.setPen(QPen(QColor(255, 255, 255, 35), 1.0))
        painter.setBrush(QColor(18, 15, 27, 105))
        painter.drawEllipse(center, radius * 0.9, radius * 0.9)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, radius * 0.61, radius * 0.61)
        painter.setPen(QColor("#F5F1FA"))
        painter.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        painter.drawText(
            QRectF(center.x() - 54, center.y() - 18, 108, 36),
            Qt.AlignCenter,
            "CIRCLE OF\nFIFTHS",
        )

        selected_index, is_minor = circle_selection(self.root, self.is_minor)
        for index, key in enumerate(CIRCLE_KEYS):
            outer, inner, node_radius = positions[index]
            selected = index == selected_index and not is_minor
            fill = secondary if selected else accent
            painter.setPen(QPen(QColor("#FFFFFF") if selected else fill.lighter(125), 1.2))
            painter.setBrush(fill)
            painter.drawEllipse(outer, node_radius, node_radius)
            signature = (
                f"{key.sharps}♯"
                if key.sharps
                else (f"{key.flats}♭" if key.flats else "0")
            )
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
            painter.drawText(
                QRectF(outer.x() - node_radius, outer.y() - node_radius, node_radius * 2, 26),
                Qt.AlignHCenter | Qt.AlignTop,
                key.major,
            )
            painter.setFont(QFont("Segoe UI", 7))
            painter.drawText(
                QRectF(outer.x() - node_radius, outer.y() + 1, node_radius * 2, 18),
                Qt.AlignHCenter | Qt.AlignTop,
                signature,
            )

            selected = index == selected_index and is_minor
            minor_fill = secondary if selected else QColor(38, 31, 52, 230)
            painter.setPen(
                QPen(QColor("#FFFFFF") if selected else accent.lighter(130), 1.1)
            )
            painter.setBrush(minor_fill)
            painter.drawEllipse(inner, node_radius * 0.86, node_radius * 0.86)
            painter.setPen(QColor("#F7F2FC"))
            painter.setFont(QFont("Segoe UI", 7, QFont.DemiBold))
            painter.drawText(
                QRectF(
                    inner.x() - node_radius,
                    inner.y() - node_radius * 0.9,
                    node_radius * 2,
                    node_radius * 1.8,
                ),
                Qt.AlignCenter,
                f"{key.relative_minor}m\n{signature}",
            )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            pos = event.position()
            for index, (outer, inner, radius) in enumerate(self._node_positions()):
                key = CIRCLE_KEYS[index]
                if math.hypot(pos.x() - outer.x(), pos.y() - outer.y()) <= radius:
                    self.set_selected_root(key.major)
                    self.root_selected.emit(key.major, False)
                    return
                if math.hypot(pos.x() - inner.x(), pos.y() - inner.y()) <= radius * 0.86:
                    self.set_selected_root(key.relative_minor, True)
                    self.root_selected.emit(key.relative_minor, True)
                    return
        super().mousePressEvent(event)

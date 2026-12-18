"""Compact floating display for the live notes played on Pinkiano's piano."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from app.core.music import analyze_notes
from app.core.settings import OVERLAY_POSITION_UNSET


_SIZES = {
    "compact": (220, 76),
    "medium": (300, 94),
    "large": (390, 118),
}

OVERLAY_COLOR_THEMES = {
    "midnight": ("#171A1F", "#F8F8FA"),
    "rose": ("#38182B", "#FFE6F2"),
    "ocean": ("#0F2B3D", "#E1F5FF"),
    "forest": ("#183B2B", "#E7FFEE"),
    "sunset": ("#4A2818", "#FFF0D7"),
}


class ChordOverlay(QWidget):
    """A non-modal, draggable top-level chord readout."""

    position_changed = Signal(int, int)

    def __init__(self, settings: dict) -> None:
        super().__init__(None)
        self.settings = settings
        self._drag_offset: QPoint | None = None
        self._last_content: tuple[str, str] | None = None
        self._has_chord = False
        self._tray_mode_active = False
        self.setWindowFlags(self._window_flags())
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setObjectName("chordOverlay")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)
        self.chord_label = QLabel("")
        self.chord_label.setAlignment(Qt.AlignCenter)
        self.chord_label.setObjectName("overlayChord")
        self.chord_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.notes_label = QLabel("")
        self.notes_label.setAlignment(Qt.AlignCenter)
        self.notes_label.setObjectName("overlayNotes")
        self.notes_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.chord_label, 1)
        layout.addWidget(self.notes_label)

        self.set_notes(())
        self.update_settings()

    def _window_flags(self):
        flags = Qt.Tool | Qt.FramelessWindowHint
        if self.settings.get("chord_overlay_always_on_top", True):
            flags |= Qt.WindowStaysOnTopHint
        return flags

    def update_settings(self) -> None:
        was_visible = self.isVisible()
        flags = self._window_flags()
        if self.windowFlags() != flags:
            self.setWindowFlags(flags)

        width, height = _SIZES.get(
            self.settings.get("chord_overlay_size", "medium"), _SIZES["medium"]
        )
        screens = QGuiApplication.screens()
        if screens:
            width = min(
                width,
                min(screen.availableGeometry().width() for screen in screens),
            )
            height = min(
                height,
                min(screen.availableGeometry().height() for screen in screens),
            )
        self.setFixedSize(width, height)
        self.setWindowOpacity(
            max(20, min(100, int(self.settings.get("chord_overlay_opacity", 92))))
            / 100
        )
        font_size = max(
            12, min(36, int(self.settings.get("chord_overlay_font_size", 20)))
        )
        chord_font = QFont("Segoe UI", font_size, QFont.DemiBold)
        notes_font = QFont("Segoe UI", max(9, font_size - 7))
        self.chord_label.setFont(chord_font)
        self.notes_label.setFont(notes_font)

        color_theme = self.settings.get("chord_overlay_color_theme", "custom")
        theme_colors = OVERLAY_COLOR_THEMES.get(color_theme)
        if theme_colors is None:
            theme_colors = (
                str(self.settings.get("chord_overlay_background", "#171A1F")),
                str(self.settings.get("chord_overlay_text", "#F8F8FA")),
            )
        background = QColor(theme_colors[0])
        foreground = QColor(theme_colors[1])
        if not background.isValid():
            background = QColor("#171A1F")
        if not foreground.isValid():
            foreground = QColor("#F8F8FA")
        style = self.settings.get("chord_overlay_style", "modern")
        border = "1px solid rgba(255,255,255,0.12)"
        radius = "14px"
        if style == "minimal":
            border = "none"
            radius = "8px"
        elif style == "transparent":
            background.setAlpha(96)
            border = "1px solid rgba(255,255,255,0.18)"
            radius = "16px"
        locked = bool(self.settings.get("chord_overlay_position_locked", False))
        if locked:
            self._drag_offset = None
        if not locked:
            border = "1px dashed rgba(255,255,255,0.55)"
        self.setStyleSheet(
            "#chordOverlay {"
            f"background-color: rgba({background.red()}, {background.green()}, "
            f"{background.blue()}, {background.alpha()});"
            f"border: {border}; border-radius: {radius};"
            "}"
            f"#overlayChord, #overlayNotes {{ color: {foreground.name()}; }}"
        )

        x = self.settings.get("chord_overlay_x", OVERLAY_POSITION_UNSET)
        y = self.settings.get("chord_overlay_y", OVERLAY_POSITION_UNSET)
        if (
            isinstance(x, int)
            and isinstance(y, int)
            and x != OVERLAY_POSITION_UNSET
            and y != OVERLAY_POSITION_UNSET
        ):
            self.move(self._clamped_position(QPoint(x, y)))
        else:
            self.move(self._clamped_position(self._default_position()))

        self.setCursor(Qt.ArrowCursor if locked else Qt.SizeAllCursor)
        if self._should_be_visible():
            self.show()
            if was_visible:
                self.raise_()
        else:
            self.hide()

    def set_tray_mode(self, active: bool) -> None:
        self._tray_mode_active = bool(active)
        self.update_settings()

    def _should_be_visible(self) -> bool:
        return (
            self._tray_mode_active
            and bool(self.settings.get("chord_overlay_enabled", False))
            and self._has_chord
        )

    def set_notes(self, notes) -> None:
        chord, labels = analyze_notes(notes)
        if not chord:
            self._has_chord = False
            self._last_content = None
            self.chord_label.clear()
            self.notes_label.clear()
            self.hide()
            return

        self._has_chord = True
        shown = list(labels[:6])
        if len(labels) > 6:
            shown.append(f"+{len(labels) - 6}")
        note_text = " · ".join(shown)
        content = (chord, note_text)
        if content == self._last_content:
            return
        self._last_content = content
        self.chord_label.setText(chord)
        self.notes_label.setText(note_text)
        if self._should_be_visible():
            self.show()
        else:
            self.hide()

    def move_to_default(self) -> None:
        position = self._default_position()
        self.move(position)
        self.position_changed.emit(position.x(), position.y())

    def _default_position(self) -> QPoint:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QPoint(32, 32)
        area = screen.availableGeometry()
        margin = 24
        return QPoint(
            max(area.left(), area.right() - self.width() - margin),
            max(area.top(), area.top() + margin),
        )

    def _clamped_position(self, position: QPoint) -> QPoint:
        screens = QGuiApplication.screens()
        if not screens:
            return position
        screen = min(
            screens,
            key=lambda candidate: (
                candidate.availableGeometry().center() - position
            ).manhattanLength(),
        )
        area = screen.availableGeometry()
        max_x = max(area.left(), area.right() - self.width() + 1)
        max_y = max(area.top(), area.bottom() - self.height() + 1)
        return QPoint(
            min(max(position.x(), area.left()), max_x),
            min(max(position.y(), area.top()), max_y),
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.LeftButton
            and not self.settings.get("chord_overlay_position_locked", False)
        ):
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._drag_offset is not None
            and not self.settings.get("chord_overlay_position_locked", False)
            and event.buttons() & Qt.LeftButton
        ):
            self.move(
                self._clamped_position(
                    event.globalPosition().toPoint() - self._drag_offset
                )
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self._drag_offset is not None:
            was_unlocked = not self.settings.get(
                "chord_overlay_position_locked", False
            )
            self._drag_offset = None
            if was_unlocked:
                self.position_changed.emit(self.x(), self.y())
            event.accept()
            return
        super().mouseReleaseEvent(event)

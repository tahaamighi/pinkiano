"""Interactive virtual piano keyboard widget with smooth press/release animations and multi-system labels."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.audio.engine import Sound
from app.core.i18n import THEMES
from app.core.music import (
    BINDING_TO_NOTE,
    BLACK_OFFSETS,
    BLACK_PITCHES,
    FIRST_NOTE,
    LAST_NOTE,
    SCAN_SPACE,
    SCAN_TO_TOKEN,
    key_label_for_note,
)

from .theme import contrast_text

PIANO_HEIGHTS = {"small": 148}


def blend_color(c1: QColor, c2: QColor, t: float) -> QColor:
    """Linearly interpolate between two QColors (t in [0.0, 1.0])."""
    clamped = max(0.0, min(1.0, float(t)))
    return QColor(
        round(c1.red() + (c2.red() - c1.red()) * clamped),
        round(c1.green() + (c2.green() - c1.green()) * clamped),
        round(c1.blue() + (c2.blue() - c1.blue()) * clamped),
        round(c1.alpha() + (c2.alpha() - c1.alpha()) * clamped),
    )


class PianoWidget(QWidget):
    midi_note = Signal(int, bool)  # moves MIDI events safely to the GUI thread
    midi_sustain = Signal(bool)
    notes_changed = Signal(object)
    sustain_changed = Signal(bool)

    def __init__(self, sound: Sound) -> None:
        super().__init__()
        self.sound = sound
        self.theme = THEMES[sound.settings["theme"]]
        self.setLayoutDirection(Qt.LeftToRight)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumWidth(520)
        self.setMinimumHeight(115)
        self.setMaximumHeight(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._count: dict[int, int] = {}  # how many sources hold each note
        self._keys_down: dict[int, int] = {}  # scan code -> note it started
        self._mouse_note: int | None = None
        self._midi_down: set[int] = set()  # notes held on the MIDI keyboard
        self._guide_notes: set[int] = set()
        self._guide_focus: int | None = None
        self._scale_notes: set[int] = set()
        self._preview_down: set[int] = set()
        self._preview_timers: list[QTimer] = []
        self._preview_token: int = 0
        self._key_anim: dict[int, float] = {}  # note -> 0.0 (idle) .. 1.0 (pressed)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(12)
        self._anim_timer.timeout.connect(self._step_animations)
        self._white = [
            n for n in range(FIRST_NOTE, LAST_NOTE + 1) if n % 12 not in BLACK_PITCHES
        ]
        self.midi_note.connect(self._show_midi_note)
        self.midi_sustain.connect(self.sustain_changed.emit)
        sound.on_midi = self.midi_note.emit
        sound.on_sustain = self.midi_sustain.emit

    def sizeHint(self) -> QSize:
        return QSize(780, PIANO_HEIGHTS["small"])

    def minimumSizeHint(self) -> QSize:
        return QSize(520, 115)

    def _active_notes_set(self) -> set[int]:
        return set(self._count) | self._midi_down | self._preview_down

    def _step_animations(self) -> None:
        active = self._active_notes_set()
        for note in active:
            if note not in self._key_anim:
                self._key_anim[note] = 0.0

        changed = False
        done: list[int] = []
        for note, level in list(self._key_anim.items()):
            target = 1.0 if note in active else 0.0
            if target > level:
                nxt = 1.0  # instantaneous crisp press highlight
            elif target < level:
                nxt = max(0.0, level - 0.26)  # fast snappy release (~48ms total)
            else:
                nxt = level
            if nxt != level:
                self._key_anim[note] = nxt
                changed = True
            if nxt <= 0.0 and note not in active:
                done.append(note)

        for note in done:
            del self._key_anim[note]

        if not self._key_anim and not active:
            self._anim_timer.stop()
        elif all(
            (n in active and self._key_anim.get(n, 0.0) >= 1.0)
            for n in active
        ) and set(self._key_anim) == active:
            self._anim_timer.stop()

        if changed:
            self.update()

    def refresh(self) -> None:
        active = self._active_notes_set()
        for note in active:
            self._key_anim[note] = 1.0
        if self._key_anim or active:
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        self.update()
        self.notes_changed.emit(active)

    def set_theory_highlight(self, notes, focus_note: int | None = None) -> None:
        self._guide_notes = {int(n) for n in notes if FIRST_NOTE <= int(n) <= LAST_NOTE}
        self._guide_focus = focus_note if focus_note in self._guide_notes else None
        self.update()

    def clear_theory_highlight(self) -> None:
        if not self._guide_notes and self._guide_focus is None:
            return
        self._guide_notes.clear()
        self._guide_focus = None
        self.update()

    def set_scale_highlight(self, notes) -> None:
        self._scale_notes = {
            int(note) for note in notes if FIRST_NOTE <= int(note) <= LAST_NOTE
        }
        self.update()

    def clear_scale_highlight(self) -> None:
        if not self._scale_notes:
            return
        self._scale_notes.clear()
        self.update()

    def stop_preview(self) -> None:
        self._preview_token += 1
        for timer in self._preview_timers:
            timer.stop()
            timer.deleteLater()
        self._preview_timers.clear()
        had = bool(self._preview_down)
        for note in list(self._preview_down):
            self.sound.note_off(note, source="theory")
        self._preview_down.clear()
        if had:
            self.refresh()

    def _schedule_preview(self, delay_ms: int, callback, token: int) -> None:
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(max(0, int(delay_ms)))

        def _fire() -> None:
            if token == self._preview_token:
                callback()

        timer.timeout.connect(_fire)
        self._preview_timers.append(timer)
        timer.start()

    def _preview_on(self, note: int) -> None:
        self.sound.note_on(note, source="theory")
        self._preview_down.add(note)
        self.refresh()

    def _preview_off(self, note: int) -> None:
        if note in self._preview_down:
            self._preview_down.discard(note)
            self.sound.note_off(note, source="theory")
            self.refresh()

    def preview_notes(self, notes, mode: str = "chord", durations_ms=()) -> None:
        self.stop_preview()
        valid = [int(n) for n in notes if FIRST_NOTE <= int(n) <= LAST_NOTE]
        if not valid:
            return
        token = self._preview_token

        if mode == "chord":
            for note in valid:
                self._preview_on(note)
            hold = int(durations_ms[0]) if durations_ms else 950
            self._schedule_preview(
                hold, lambda: [self._preview_off(n) for n in valid], token
            )
            return

        if mode == "note":
            n0 = valid[0]
            self._preview_on(n0)
            hold = int(durations_ms[0]) if durations_ms else 520
            self._schedule_preview(hold, lambda: self._preview_off(n0), token)
            return

        if mode == "interval" and len(valid) == 2:
            a, b = valid
            self._preview_on(a)
            self._schedule_preview(420, lambda: self._preview_off(a), token)
            self._schedule_preview(480, lambda: self._preview_on(b), token)
            self._schedule_preview(900, lambda: self._preview_off(b), token)
            self._schedule_preview(980, lambda: (self._preview_on(a), self._preview_on(b)), token)
            self._schedule_preview(1720, lambda: (self._preview_off(a), self._preview_off(b)), token)
            return

        cursor = 0
        default_step = 420 if mode == "interval" else 340
        for idx, note in enumerate(valid):
            step_ms = int(durations_ms[idx]) if idx < len(durations_ms) else default_step
            hold_ms = max(120, int(step_ms * 0.84))
            if cursor == 0:
                self._preview_on(note)
            else:
                self._schedule_preview(cursor, lambda n=note: self._preview_on(n), token)
            self._schedule_preview(
                cursor + hold_ms, lambda n=note: self._preview_off(n), token
            )
            cursor += step_ms

    def _press(self, note: int) -> None:
        self._count[note] = self._count.get(note, 0) + 1
        if self._count[note] == 1:
            self.sound.note_on(note)
            self.refresh()

    def _release(self, note: int) -> None:
        left = self._count.get(note, 0) - 1
        if left > 0:
            self._count[note] = left
        elif self._count.pop(note, None) is not None:
            self.sound.note_off(note)
            self.refresh()

    def _show_midi_note(self, note: int, down: bool) -> None:
        (self._midi_down.add if down else self._midi_down.discard)(note)
        self.refresh()

    def forget_midi(self) -> None:
        self._midi_down.clear()
        self.refresh()

    # --- keyboard
    def keyPressEvent(self, event) -> None:
        if event.isAutoRepeat():
            return
        scan = event.nativeScanCode()
        if scan == SCAN_SPACE:
            self.sound.sustain(True)
            self.sustain_changed.emit(True)
            return
        token = SCAN_TO_TOKEN.get(scan)
        if token is None or scan in self._keys_down:
            return
        note = BINDING_TO_NOTE.get((token, bool(event.modifiers() & Qt.ShiftModifier)))
        if note is not None and not event.modifiers() & Qt.ControlModifier:
            self._keys_down[scan] = note
            self._press(note)

    def keyReleaseEvent(self, event) -> None:
        if event.isAutoRepeat():
            return
        scan = event.nativeScanCode()
        if scan == SCAN_SPACE:
            self.sound.sustain(False)
            self.sustain_changed.emit(False)
        elif scan in self._keys_down:
            self._release(self._keys_down.pop(scan))

    def focusOutEvent(self, event) -> None:
        for note in self._keys_down.values():
            self._release(note)
        self._keys_down.clear()
        self._set_mouse_note(None)
        self.sound.sustain(False)
        self.sustain_changed.emit(False)
        super().focusOutEvent(event)

    # --- geometry
    def _key_rects(self):
        count = len(self._white)
        pad_x = 3.0
        inner_w = max(100.0, self.width() - pad_x * 2)
        width = inner_w / count
        top_y = 7.0
        height = max(48.0, self.height() - top_y - 3.0)
        whites, blacks = {}, {}
        for i, note in enumerate(self._white):
            whites[note] = QRectF(pad_x + i * width, top_y, width, height)
        for note in range(FIRST_NOTE, LAST_NOTE + 1):
            pitch = note % 12
            if pitch in BLACK_PITCHES:
                left = whites.get(note - 1)
                if left is not None:
                    bw = width * 0.56
                    shift = BLACK_OFFSETS.get(pitch, 0.0) * bw
                    blacks[note] = QRectF(
                        left.right() - bw / 2 + shift, top_y, bw, height * 0.61
                    )
        return whites, blacks

    def _note_at(self, pos) -> int | None:
        whites, blacks = self._key_rects()
        for note, rect in blacks.items():
            if rect.contains(pos):
                return note
        for note, rect in whites.items():
            if rect.contains(pos):
                return note
        return None

    # --- mouse
    def _set_mouse_note(self, note: int | None) -> None:
        if note == self._mouse_note:
            return
        if self._mouse_note is not None:
            self._release(self._mouse_note)
        self._mouse_note = note
        if note is not None:
            self._press(note)

    def mousePressEvent(self, event) -> None:
        self.setFocus()
        if event.button() == Qt.LeftButton:
            self._set_mouse_note(self._note_at(event.position()))

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton:
            self._set_mouse_note(self._note_at(event.position()))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._set_mouse_note(None)

    # --- drawing
    def _label(self, note: int) -> str:
        s = self.sound.settings
        return key_label_for_note(
            note,
            s.get("label_mode", "notes"),
            s.get("language", "en"),
        )

    def _press_amount(self, note: int) -> float:
        active = note in self._count or note in self._midi_down or note in self._preview_down
        if note in self._key_anim:
            return self._key_anim[note]
        return 1.0 if active else 0.0

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        whites, blacks = self._key_rects()
        accent = QColor(self.theme[3])
        label_mode = self.sound.settings.get("label_mode", "notes")
        lang = self.sound.settings.get("language", "en")

        # 1. Recessed modern chassis bed + velvet felt strip
        bed_rect = QRectF(0, 0, self.width(), self.height())
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        painter.setBrush(QColor(9, 11, 17, 195))
        painter.drawRoundedRect(bed_rect.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)

        felt = QLinearGradient(0, 2, 0, 8)
        felt_top = QColor(accent).darker(135)
        felt_top.setAlpha(235)
        felt.setColorAt(0, felt_top)
        felt.setColorAt(0.75, QColor(14, 10, 20, 230))
        felt.setColorAt(1, QColor(0, 0, 0, 180))
        painter.setPen(Qt.NoPen)
        painter.setBrush(felt)
        painter.drawRoundedRect(QRectF(2.5, 2.0, self.width() - 5.0, 6.0), 2.5, 2.5)

        key_w = self.width() / max(1, len(self._white))
        scale = 0.36 if label_mode in ("solfege", "german", "midi") else 0.44
        base_px = max(7, min(14, int(key_w * scale)))
        white_font = QFont(self.font())
        white_font.setPixelSize(base_px)
        c_font = QFont(white_font)
        c_font.setWeight(QFont.Bold)
        black_font = QFont(white_font)
        black_font.setPixelSize(max(6, min(11, int(base_px * 0.78))))
        black_font.setWeight(QFont.DemiBold)

        white_active_base = QColor(self.theme[4])
        white_active_top = white_active_base.lighter(122)
        white_active_bot = white_active_base.darker(108)

        # 2. White keys with snappy press color/depth fade
        for note, rect in whites.items():
            t = self._press_amount(note)
            guided = note in self._guide_notes or note in self._scale_notes
            is_focus = note == self._guide_focus
            key_rect = rect.adjusted(0.7, 0.5, -0.7, -1.0).translated(0, 2.2 * t)

            # Bottom key thickness lip fades smoothly as key sinks
            if t < 0.98:
                lip_col = blend_color(QColor("#B6BECF"), white_active_bot.darker(115), t)
                painter.setPen(Qt.NoPen)
                painter.setBrush(lip_col)
                painter.drawRoundedRect(key_rect, 5, 5)

            lip_trim = 4.5 * (1.0 - t)
            face_rect = key_rect.adjusted(0, 0, 0, -lip_trim)
            grad = QLinearGradient(face_rect.topLeft(), face_rect.bottomLeft())
            grad.setColorAt(0.0, blend_color(QColor("#EDF1F7"), white_active_top, t))
            grad.setColorAt(0.08, blend_color(QColor("#FFFFFF"), white_active_top, t))
            grad.setColorAt(0.86, blend_color(QColor("#F4F6FA"), white_active_base, t))
            grad.setColorAt(1.0, blend_color(QColor("#DCE1EC"), white_active_bot, t))

            border_col = blend_color(QColor(255, 255, 255, 215), accent, t)
            painter.setPen(QPen(border_col, 0.9 + 0.65 * t))
            painter.setBrush(grad)
            painter.drawRoundedRect(face_rect, 5, 5)

            if t > 0.02:
                # Subtle recessed top shadow & crisp accent inner glow when pressed
                inset = QLinearGradient(
                    face_rect.topLeft(),
                    QPointF(face_rect.left(), face_rect.top() + 16),
                )
                inset.setColorAt(0, QColor(0, 0, 0, round(62 * t)))
                inset.setColorAt(1, QColor(0, 0, 0, 0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(inset)
                painter.drawRoundedRect(face_rect, 5, 5)

                glow_ring = QColor(accent)
                glow_ring.setAlpha(round(82 * t))
                painter.setPen(QPen(glow_ring, 2.0))
                painter.setBrush(Qt.NoBrush)
                painter.drawRoundedRect(face_rect.adjusted(1.0, 1.0, -1.0, -1.0), 4.2, 4.2)

            if guided:
                tint = QColor(accent)
                tint.setAlpha(115 if is_focus else 72)
                painter.setPen(QPen(accent, 1.4 if is_focus else 1.0))
                painter.setBrush(tint)
                painter.drawRoundedRect(face_rect, 5, 5)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#FFFFFF") if is_focus else accent)
                painter.drawEllipse(
                    QPointF(face_rect.center().x(), face_rect.bottom() - 34),
                    4.2 if is_focus else 3.2,
                    4.2 if is_focus else 3.2,
                )

            top_shadow = QLinearGradient(
                face_rect.topLeft(), QPointF(face_rect.left(), face_rect.top() + 9)
            )
            top_shadow.setColorAt(0, QColor(0, 0, 0, 44))
            top_shadow.setColorAt(1, QColor(0, 0, 0, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(top_shadow)
            painter.drawRect(
                QRectF(face_rect.left() + 1, face_rect.top(), face_rect.width() - 2, 9)
            )

            is_c = note % 12 == 0
            painter.setFont(c_font if is_c else white_font)
            idle_txt = QColor("#1D2436")
            idle_txt.setAlpha(230 if is_c else 155)
            pressed_txt = QColor(contrast_text(self.theme[4]))
            text_color = blend_color(idle_txt, pressed_txt, t)
            painter.setPen(text_color)
            label = self._label(note)
            if label:
                painter.drawText(
                    face_rect.adjusted(0, 0, 0, -6),
                    Qt.AlignHCenter | Qt.AlignBottom,
                    label,
                )
            if note == 60 and label_mode != "none":
                painter.setPen(Qt.NoPen)
                painter.setBrush(accent)
                painter.drawEllipse(
                    QPointF(face_rect.center().x(), face_rect.bottom() - 23), 2.6, 2.6
                )

        # 3. Black keys with smooth color/bevel transition
        painter.setFont(black_font)
        black_active_base = QColor(self.theme[5])
        for note, rect in blacks.items():
            t = self._press_amount(note)
            guided = note in self._guide_notes or note in self._scale_notes
            is_focus = note == self._guide_focus
            key_rect = rect.translated(0, 1.8 * t)

            sh_x = 2.4 - 1.3 * t
            sh_y = 3.8 - 2.0 * t
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, round(92 - 28 * t)))
            painter.drawRoundedRect(key_rect.translated(sh_x, sh_y), 5, 5)

            body_top = blend_color(QColor("#293040"), black_active_base.lighter(126), t)
            body_bot = blend_color(QColor("#0D1017"), black_active_base.darker(118), t)
            body = QLinearGradient(key_rect.topLeft(), key_rect.bottomLeft())
            body.setColorAt(0, body_top)
            body.setColorAt(1, body_bot)

            b_border = blend_color(QColor(255, 255, 255, 44), accent, t)
            painter.setPen(QPen(b_border, 0.8 + 0.7 * t))
            painter.setBrush(body)
            painter.drawRoundedRect(key_rect, 4.5, 4.5)

            inset_bot = 7.5 - 2.5 * t
            inner = key_rect.adjusted(2.2, 2.0, -2.2, -inset_bot)
            top_face = QLinearGradient(inner.topLeft(), inner.bottomLeft())
            top_face.setColorAt(
                0.0, blend_color(QColor("#3F485E"), black_active_base.lighter(150), t)
            )
            top_face.setColorAt(
                0.2, blend_color(QColor("#282E3D"), black_active_base.lighter(120), t)
            )
            top_face.setColorAt(
                1.0, blend_color(QColor("#161A23"), black_active_base, t)
            )
            painter.setPen(
                QPen(blend_color(QColor(255, 255, 255, 28), QColor(255, 255, 255, 115), t), 0.75)
            )
            painter.setBrush(top_face)
            painter.drawRoundedRect(inner, 3, 3)

            if guided:
                tint = QColor(accent)
                tint.setAlpha(165 if is_focus else 115)
                painter.setPen(
                    QPen(QColor("#FFFFFF") if is_focus else accent, 1.3 if is_focus else 1.0)
                )
                painter.setBrush(tint)
                painter.drawRoundedRect(key_rect, 4.5, 4.5)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#FFFFFF") if is_focus else accent.lighter(135))
                painter.drawEllipse(
                    QPointF(key_rect.center().x(), key_rect.bottom() - 23),
                    3.0 if is_focus else 2.3,
                    3.0 if is_focus else 2.3,
                )

            label = self._label(note)
            if label:
                idle_btxt = QColor(230, 234, 245, 200)
                active_btxt = QColor(contrast_text(self.theme[5]))
                active_btxt.setAlpha(245)
                painter.setPen(blend_color(idle_btxt, active_btxt, t))
                painter.drawText(
                    key_rect.adjusted(0, 0, 0, -9),
                    Qt.AlignHCenter | Qt.AlignBottom,
                    label if not (label_mode == "solfege" and lang == "fa" and len(label) > 3) else label,
                )

        # 4. Split point indicator
        if self.sound.settings["split"]:
            split = self.sound.settings["split_note"]
            rect = blacks.get(split) or whites.get(split)
            if rect:
                x = rect.left()
                pen = QPen(accent, 2.0, Qt.DashLine)
                painter.setPen(pen)
                painter.drawLine(QPointF(x, 8), QPointF(x, self.height()))
                badge = QRectF(max(4.0, x - 20), 10, 40, 15)
                painter.setPen(Qt.NoPen)
                painter.setBrush(accent)
                painter.drawRoundedRect(badge, 4, 4)
                badge_font = QFont(self.font())
                badge_font.setPixelSize(9)
                badge_font.setBold(True)
                painter.setFont(badge_font)
                painter.setPen(QColor(contrast_text(self.theme[3])))
                painter.drawText(badge, Qt.AlignCenter, "SPLIT")

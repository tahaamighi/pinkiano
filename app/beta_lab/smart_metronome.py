"""Beta Lab Capability 2: Smart Metronome with drift-compensated timing."""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

METERS = {
    "2/4": 2,
    "3/4": 3,
    "4/4": 4,
    "6/8": 6,
}

# (id, fa_label, en_label, accent_note, regular_note, program(bank, preset), prefer_drum_ch9)
CLICK_SOUNDS = (
    ("woodblock", "چوبی (Woodblock)", "Woodblock", 76, 77, (0, 115), True),
    ("click", "کلیک دیجیتال (Digital Click)", "Digital Click", 84, 72, (0, 118), False),
    ("bell", "زنگ و تیک (Accent Bell)", "Accent Bell", 88, 76, (0, 14), False),
    ("soft_piano", "پیانوی نرم (Soft Tap)", "Soft Piano Tap", 72, 67, (0, 0), False),
)


class BeatPulseBar(QWidget):
    """Non-blocking QPainter visual beat indicator."""

    def __init__(self, settings: dict | None = None, themes: dict | None = None) -> None:
        super().__init__()
        self.settings = settings or {}
        self.themes = themes or {}
        self._beats = 4
        self._active_beat = -1
        self.setLayoutDirection(Qt.LeftToRight)
        self.setFixedHeight(44)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_state(self, beats: int, active_beat: int) -> None:
        self._beats = max(2, int(beats))
        self._active_beat = active_beat
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if w < 20 or h < 10:
            return
        theme = self.themes.get(self.settings.get("theme", "premium"))
        accent = QColor(theme[3] if theme else "#FA7189")
        sec = QColor(theme[6] if theme else "#A64DF0")
        spacing = 18.0
        total_w = self._beats * 26.0 + (self._beats - 1) * spacing
        start_x = max(12.0, (w - total_w) / 2.0)
        cy = h / 2.0
        for idx in range(self._beats):
            cx = start_x + idx * (26.0 + spacing) + 13.0
            is_hit = idx == self._active_beat
            is_down = idx == 0
            r = 14.0 if (is_hit and is_down) else (12.0 if is_hit else 10.0)
            if is_hit:
                painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
                painter.setBrush(accent if is_down else sec)
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 65), 1.2))
                painter.setBrush(QColor(255, 255, 255, 24))
            painter.drawEllipse(QPointF(cx, cy), r, r)
            painter.setPen(QColor("#FFFFFF") if is_hit else QColor(235, 232, 248, 175))
            painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
            painter.drawText(int(cx - 10), int(cy - 9), 20, 18, Qt.AlignCenter, str(idx + 1))


class SmartMetronomeWidget(QWidget):
    """Non-blocking, drift-compensated metronome using perf_counter deadlines."""

    def __init__(
        self,
        on_tick_sound: Callable[[int, int, tuple[int, int], bool], None],
        on_stop_sound: Callable[[], None],
        settings: dict | None = None,
        themes: dict | None = None,
    ) -> None:
        super().__init__()
        self.on_tick_sound = on_tick_sound
        self.on_stop_sound = on_stop_sound
        self.settings = settings or {}
        self.themes = themes or {}
        self._is_fa = self.settings.get("language") == "fa"

        self._bpm = 100
        self._meter = "4/4"
        self._volume = 80
        self._sound_idx = 0
        self._running = False
        self._beat_index = 0
        self._next_deadline = 0.0

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)

        self._beat_dots: list[QLabel] = []

        self.setLayoutDirection(Qt.RightToLeft if self._is_fa else Qt.LeftToRight)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # Big BPM & Visual Beat Card
        display_card = QFrame()
        display_card.setObjectName("card")
        d_col = QVBoxLayout(display_card)
        d_col.setContentsMargins(18, 16, 18, 16)
        d_col.setSpacing(12)

        eyebrow = QLabel("مترونوم هوشمند (SMART METRONOME)" if self._is_fa else "SMART METRONOME")
        eyebrow.setObjectName("eyebrow")
        d_col.addWidget(eyebrow)

        bpm_row = QHBoxLayout()
        bpm_row.setSpacing(10)

        minus5 = QPushButton("-۵" if self._is_fa else "-5")
        minus5.setFocusPolicy(Qt.NoFocus)
        minus5.clicked.connect(lambda _=False: self.set_bpm(self._bpm - 5))

        minus1 = QPushButton("-۱" if self._is_fa else "-1")
        minus1.setFocusPolicy(Qt.NoFocus)
        minus1.clicked.connect(lambda _=False: self.set_bpm(self._bpm - 1))

        self.bpm_label = QLabel("100 BPM")
        bf = QFont(self.bpm_label.font())
        bf.setPointSize(26)
        bf.setBold(True)
        self.bpm_label.setFont(bf)
        self.bpm_label.setAlignment(Qt.AlignCenter)

        plus1 = QPushButton("+۱" if self._is_fa else "+1")
        plus1.setFocusPolicy(Qt.NoFocus)
        plus1.clicked.connect(lambda _=False: self.set_bpm(self._bpm + 1))

        plus5 = QPushButton("+۵" if self._is_fa else "+5")
        plus5.setFocusPolicy(Qt.NoFocus)
        plus5.clicked.connect(lambda _=False: self.set_bpm(self._bpm + 5))

        bpm_row.addStretch(1)
        bpm_row.addWidget(minus5)
        bpm_row.addWidget(minus1)
        bpm_row.addWidget(self.bpm_label)
        bpm_row.addWidget(plus1)
        bpm_row.addWidget(plus5)
        bpm_row.addStretch(1)
        d_col.addLayout(bpm_row)

        self.bpm_slider = QSlider(Qt.Horizontal)
        self.bpm_slider.setRange(30, 300)
        self.bpm_slider.setValue(self._bpm)
        self.bpm_slider.setFocusPolicy(Qt.NoFocus)
        self.bpm_slider.valueChanged.connect(self.set_bpm)
        d_col.addWidget(self.bpm_slider)

        self.beat_pulse = BeatPulseBar(self.settings, self.themes)
        d_col.addWidget(self.beat_pulse)

        self.beats_row = QHBoxLayout()
        self.beats_row.setSpacing(10)
        d_col.addLayout(self.beats_row)
        self._rebuild_beat_dots()

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)
        self.start_btn = QPushButton("شروع مترونوم" if self._is_fa else "Start Metronome")
        self.start_btn.setCheckable(True)
        self.start_btn.setFocusPolicy(Qt.NoFocus)
        self.start_btn.clicked.connect(lambda _=False: self.toggle_running())

        self.beat_status_lbl = QLabel(
            "آماده (ضرب ۱ با تأکید صوتی)" if self._is_fa else "Ready (Beat 1 accented)"
        )
        self.beat_status_lbl.setObjectName("muted")
        ctrl_row.addWidget(self.start_btn)
        ctrl_row.addWidget(self.beat_status_lbl, 1)
        d_col.addLayout(ctrl_row)
        root.addWidget(display_card)

        # Settings card: Meter, Click sound, Metronome Volume
        opts = QFrame()
        opts.setObjectName("header")
        o_row = QHBoxLayout(opts)
        o_row.setContentsMargins(16, 10, 16, 10)
        o_row.setSpacing(12)

        self.meter_combo = QComboBox()
        for m in METERS:
            self.meter_combo.addItem(f"میزان {m}" if self._is_fa else m, m)
        self.meter_combo.setCurrentIndex(max(0, self.meter_combo.findData("4/4")))
        self.meter_combo.setFocusPolicy(Qt.NoFocus)
        self.meter_combo.currentIndexChanged.connect(lambda _=0: self._on_meter_changed())

        self.sound_combo = QComboBox()
        for idx, (_sid, fa_lbl, en_lbl, *_rest) in enumerate(CLICK_SOUNDS):
            self.sound_combo.addItem(fa_lbl if self._is_fa else en_lbl, idx)
        self.sound_combo.setFocusPolicy(Qt.NoFocus)
        self.sound_combo.currentIndexChanged.connect(lambda _=0: self._on_sound_changed())

        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(self._volume)
        self.vol_slider.setFixedWidth(130)
        self.vol_slider.setFocusPolicy(Qt.NoFocus)
        self.vol_slider.valueChanged.connect(self._on_vol_changed)
        self.vol_lbl = QLabel(f"{self._volume}%")

        o_row.addWidget(QLabel("کسر میزان:" if self._is_fa else "Time Signature:"))
        o_row.addWidget(self.meter_combo)
        o_row.addWidget(QLabel("صدای ضرب:" if self._is_fa else "Click Sound:"))
        o_row.addWidget(self.sound_combo)
        o_row.addWidget(QLabel("صدای مترونوم:" if self._is_fa else "Volume:"))
        o_row.addWidget(self.vol_slider)
        o_row.addWidget(self.vol_lbl)
        o_row.addStretch(1)
        root.addWidget(opts)
        root.addStretch(1)

    def _rebuild_beat_dots(self) -> None:
        while self.beats_row.count():
            item = self.beats_row.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._beat_dots.clear()

        count = METERS.get(self._meter, 4)
        self.beat_pulse.set_state(count, -1)
        self.beats_row.addStretch(1)
        for i in range(count):
            dot = QLabel(str(i + 1))
            dot.setFixedSize(44, 44)
            dot.setAlignment(Qt.AlignCenter)
            dot.setObjectName("noteChip")
            self._beat_dots.append(dot)
            self.beats_row.addWidget(dot)
        self.beats_row.addStretch(1)

    def _on_meter_changed(self) -> None:
        self._meter = self.meter_combo.currentData() or "4/4"
        self._beat_index = 0
        self._rebuild_beat_dots()

    def _on_sound_changed(self) -> None:
        val = self.sound_combo.currentData()
        self._sound_idx = int(val) if val is not None else 0

    def _on_vol_changed(self, value: int) -> None:
        self._volume = max(0, min(100, int(value)))
        self.vol_lbl.setText(f"{self._volume}%")

    def set_bpm(self, bpm: int) -> None:
        clamped = max(30, min(300, int(bpm)))
        if clamped == self._bpm and self.bpm_slider.value() == clamped:
            return
        self._bpm = clamped
        self.bpm_label.setText(f"{clamped} BPM")
        if self.bpm_slider.value() != clamped:
            self.bpm_slider.blockSignals(True)
            self.bpm_slider.setValue(clamped)
            self.bpm_slider.blockSignals(False)
        if self._running:
            self._next_deadline = time.perf_counter() + (60.0 / self._bpm)
            self._schedule_next()

    def toggle_running(self) -> None:
        if self._running:
            self.stop()
        else:
            self.start()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._beat_index = 0
        self._next_deadline = time.perf_counter()
        self.start_btn.setChecked(True)
        self.start_btn.setText("توقف مترونوم" if self._is_fa else "Stop Metronome")
        self._emit_beat()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()
        self.start_btn.setChecked(False)
        self.start_btn.setText("شروع مترونوم" if self._is_fa else "Start Metronome")
        for dot in self._beat_dots:
            dot.setObjectName("noteChip")
            dot.setText(dot.text())
        self.beat_pulse.set_state(METERS.get(self._meter, 4), -1)
        self.beat_status_lbl.setText("متوقف" if self._is_fa else "Stopped")
        self.on_stop_sound()

    def _beat_interval_sec(self) -> float:
        return 60.0 / max(30, min(300, self._bpm))

    def _on_timeout(self) -> None:
        if not self._running:
            return
        self._emit_beat()

    def _emit_beat(self) -> None:
        if not self._running:
            return
        beats_per_bar = METERS.get(self._meter, 4)
        beat_in_bar = self._beat_index % beats_per_bar
        is_accent = beat_in_bar == 0
        is_sub_accent = self._meter == "6/8" and beat_in_bar == 3

        _sid, _fa, _en, acc_note, reg_note, prog, prefer_drum = CLICK_SOUNDS[self._sound_idx]
        note = acc_note if is_accent else reg_note
        vel_scale = self._volume / 100.0
        vel = max(1, min(127, int((122 if is_accent else (96 if is_sub_accent else 78)) * vel_scale)))
        if self._volume > 0:
            self.on_tick_sound(note, vel, prog, prefer_drum)

        self.beat_pulse.set_state(beats_per_bar, beat_in_bar)
        for idx, dot in enumerate(self._beat_dots):
            if idx == beat_in_bar:
                dot.setText(f"● {idx + 1}" if is_accent else f"• {idx + 1}")
            else:
                dot.setText(str(idx + 1))

        if self._is_fa:
            tag = "ضرب اول (Accent)" if is_accent else f"ضرب {beat_in_bar + 1}"
            self.beat_status_lbl.setText(f"{self._bpm} BPM  ·  میزان {self._meter}  ·  {tag}")
        else:
            tag = "Downbeat (Accent)" if is_accent else f"Beat {beat_in_bar + 1}"
            self.beat_status_lbl.setText(f"{self._bpm} BPM  ·  {self._meter}  ·  {tag}")

        self._beat_index += 1
        interval = self._beat_interval_sec()
        now = time.perf_counter()
        self._next_deadline += interval
        if self._next_deadline < now - interval:
            self._next_deadline = now + interval
        self._schedule_next()

    def _schedule_next(self) -> None:
        if not self._running:
            return
        delay_ms = max(1, int(round((self._next_deadline - time.perf_counter()) * 1000.0)))
        self._timer.start(delay_ms)

    def refresh_theme(self) -> None:
        self.beat_pulse.update()

    def cleanup(self) -> None:
        self.stop()

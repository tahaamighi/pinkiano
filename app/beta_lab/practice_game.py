"""Beta Lab Capability 1: Piano Practice Game."""
from __future__ import annotations

import random
from typing import Callable, Iterable, Sequence

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .music_core import (
    CHORD_SPECS,
    SCALE_SPECS,
    check_chord_match,
    check_scale_step,
    check_single_note_match,
    midi_to_name,
)
from .storage import save_beta_config

GAME_MODES_FA = (
    ("note_id", "۱. تشخیص نت (نمایش روی پیانو)"),
    ("find_key", "۲. پیدا کردن نت روی پیانو"),
    ("scale_play", "۳. تشخیص و اجرای گام"),
    ("chord_play", "۴. تشخیص و اجرای آکورد"),
)

GAME_MODES_EN = (
    ("note_id", "1. Identify Note (Shown on Piano)"),
    ("find_key", "2. Find the Note on Piano"),
    ("scale_play", "3. Scale Recognition & Play"),
    ("chord_play", "4. Chord Recognition & Play"),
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


class PianoPracticeGameWidget(QWidget):
    """Game-like practice drill powered by Pinkiano's real virtual/PC/MIDI piano."""

    def __init__(
        self,
        beta_config: dict,
        on_highlight_notes: Callable[[Sequence[int], int | None], None],
        on_play_notes: Callable[[Sequence[int], str], None],
        on_stop_audio: Callable[[], None],
        settings: dict | None = None,
    ) -> None:
        super().__init__()
        self.beta_config = beta_config
        self.settings = settings or {}
        self.on_highlight_notes = on_highlight_notes
        self.on_play_notes = on_play_notes
        self.on_stop_audio = on_stop_audio

        lang_val = self.settings.get("language", beta_config.get("language", "en"))
        self._is_fa = lang_val == "fa"

        self._rng = random.Random()
        self._mode = "note_id"
        self._difficulty = "beginner"
        self._total_rounds = 8
        self._round_idx = 0
        self._score = 0
        self._correct_count = 0
        self._wrong_count = 0
        self._streak = 0
        self._finished = False

        self._target_notes: tuple[int, ...] = ()
        self._target_title = ""
        self._target_sub = ""
        self._scale_step = 0
        self._prev_active: set[int] = set()
        self._awaiting_release = False
        self._round_scored = False
        self._round_had_error = False

        self._advance_timer = QTimer(self)
        self._advance_timer.setSingleShot(True)
        self._advance_timer.timeout.connect(self._next_round)

        self.setLayoutDirection(Qt.RightToLeft if self._is_fa else Qt.LeftToRight)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # Controls card
        ctrl = QFrame()
        ctrl.setObjectName("card")
        c_row = QHBoxLayout(ctrl)
        c_row.setContentsMargins(14, 10, 14, 10)
        c_row.setSpacing(8)

        self.mode_combo = QComboBox()
        for mid, label in (GAME_MODES_FA if self._is_fa else GAME_MODES_EN):
            self.mode_combo.addItem(label, mid)
        self.mode_combo.setFocusPolicy(Qt.NoFocus)
        self.mode_combo.currentIndexChanged.connect(lambda _=0: self._on_settings_changed())

        self.diff_combo = QComboBox()
        for did, label in (DIFFICULTIES_FA if self._is_fa else DIFFICULTIES_EN):
            self.diff_combo.addItem(label, did)
        self.diff_combo.setFocusPolicy(Qt.NoFocus)
        self.diff_combo.currentIndexChanged.connect(lambda _=0: self._on_settings_changed())

        self.guide_check = QCheckBox("نمایش راهنمای کلاویه" if self._is_fa else "Show Key Guide")
        self.guide_check.setChecked(True)
        self.guide_check.setFocusPolicy(Qt.NoFocus)
        self.guide_check.toggled.connect(lambda _=False: self._sync_guide())

        hear_btn = QPushButton("پخش نمونه هدف" if self._is_fa else "Play Sample")
        hear_btn.setFocusPolicy(Qt.NoFocus)
        hear_btn.clicked.connect(lambda _=False: self._play_target())

        restart_btn = QPushButton("شروع مجدد بازی" if self._is_fa else "Restart Game")
        restart_btn.setFocusPolicy(Qt.NoFocus)
        restart_btn.clicked.connect(lambda _=False: self.start_new_game())

        c_row.addWidget(QLabel("حالت:" if self._is_fa else "Mode:"))
        c_row.addWidget(self.mode_combo, 2)
        c_row.addWidget(QLabel("سطح:" if self._is_fa else "Level:"))
        c_row.addWidget(self.diff_combo, 1)
        c_row.addWidget(self.guide_check)
        c_row.addWidget(hear_btn)
        c_row.addWidget(restart_btn)
        root.addWidget(ctrl)

        # Scoreboard strip
        stats = QFrame()
        stats.setObjectName("header")
        s_row = QHBoxLayout(stats)
        s_row.setContentsMargins(16, 8, 16, 8)
        s_row.setSpacing(18)
        self.round_lbl = QLabel("")
        self.score_lbl = QLabel("")
        self.correct_lbl = QLabel("")
        self.streak_lbl = QLabel("")
        self.best_lbl = QLabel("")
        for lbl in (self.round_lbl, self.score_lbl, self.correct_lbl, self.streak_lbl, self.best_lbl):
            f = QFont(lbl.font())
            f.setBold(True)
            lbl.setFont(f)
            s_row.addWidget(lbl)
        s_row.addStretch(1)
        root.addWidget(stats)

        # Main challenge card
        stage = QFrame()
        stage.setObjectName("card")
        st_col = QVBoxLayout(stage)
        st_col.setContentsMargins(18, 16, 18, 16)
        st_col.setSpacing(8)

        eyebrow = QLabel("هدف فعلی (TARGET CHALLENGE)" if self._is_fa else "TARGET CHALLENGE")
        eyebrow.setObjectName("eyebrow")
        st_col.addWidget(eyebrow)

        self.target_lbl = QLabel("C4")
        tf = QFont(self.target_lbl.font())
        tf.setPointSize(24)
        tf.setBold(True)
        self.target_lbl.setFont(tf)
        self.target_lbl.setAlignment(Qt.AlignCenter)
        st_col.addWidget(self.target_lbl)

        self.sub_lbl = QLabel("")
        self.sub_lbl.setObjectName("muted")
        self.sub_lbl.setAlignment(Qt.AlignCenter)
        self.sub_lbl.setWordWrap(True)
        st_col.addWidget(self.sub_lbl)

        self.feedback_lbl = QLabel(
            "نت خواسته شده را روی پیانوی پایین، کیبورد کامپیوتر یا MIDI بنوازید."
            if self._is_fa
            else "Play the target on the piano below, computer keyboard, or MIDI."
        )
        ff = QFont(self.feedback_lbl.font())
        ff.setPointSize(11)
        ff.setBold(True)
        self.feedback_lbl.setFont(ff)
        self.feedback_lbl.setAlignment(Qt.AlignCenter)
        self.feedback_lbl.setWordWrap(True)
        st_col.addWidget(self.feedback_lbl)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setObjectName("muted")
        self.summary_lbl.setAlignment(Qt.AlignCenter)
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.hide()
        st_col.addWidget(self.summary_lbl)

        root.addWidget(stage, 1)
        self.start_new_game()

    def _on_settings_changed(self) -> None:
        self._mode = self.mode_combo.currentData() or "note_id"
        self._difficulty = self.diff_combo.currentData() or "beginner"
        self.guide_check.setChecked(self._mode != "find_key" and self._difficulty == "beginner")
        self.start_new_game()

    def start_new_game(self) -> None:
        self._advance_timer.stop()
        self.on_stop_audio()
        self._round_idx = 0
        self._score = 0
        self._correct_count = 0
        self._wrong_count = 0
        self._streak = 0
        self._finished = False
        self._prev_active = set()
        self._awaiting_release = False
        self.summary_lbl.hide()
        self._next_round()

    def _note_pool(self) -> list[int]:
        if self._difficulty == "beginner":
            return [60, 62, 64, 65, 67, 69, 71, 72]
        if self._difficulty == "intermediate":
            return list(range(60, 77))
        return list(range(48, 73))

    def _generate_challenge(self) -> None:
        pool = self._note_pool()
        if self._mode in ("note_id", "find_key"):
            note = self._rng.choice(pool)
            name = midi_to_name(note)
            self._target_notes = (note,)
            self._target_title = name
            if self._mode == "note_id":
                self._target_sub = (
                    "نت مشخص‌شده را روی پیانو اجرا کنید."
                    if self._is_fa
                    else "Play the highlighted note on the piano."
                )
            else:
                self._target_sub = (
                    "کلاویه دقیق این نت و اکتاو را روی پیانو پیدا کرده و بزنید."
                    if self._is_fa
                    else "Locate and press this exact note and octave on the piano."
                )
            self._scale_step = 0
        elif self._mode == "scale_play":
            roots = [60, 65, 67] if self._difficulty == "beginner" else [60, 62, 64, 65, 67, 69]
            root = self._rng.choice(roots)
            allowed_scales = (
                (SCALE_SPECS[0],)
                if self._difficulty == "beginner"
                else (SCALE_SPECS[:2] if self._difficulty == "intermediate" else SCALE_SPECS)
            )
            scale = self._rng.choice(allowed_scales)
            seq = tuple(root + step for step in scale.steps if root + step <= 96)
            self._target_notes = seq
            self._target_title = (
                f"{midi_to_name(root)} {scale.title_en} ({scale.title_fa})"
                if self._is_fa
                else f"{midi_to_name(root)} {scale.title_en}"
            )
            labels = " → ".join(midi_to_name(n) for n in seq)
            self._target_sub = (
                f"نت‌ها به ترتیب صعودی: {labels}"
                if self._is_fa
                else f"Ascending notes in order: {labels}"
            )
            self._scale_step = 0
        else:  # chord_play
            roots = [60, 65, 67] if self._difficulty == "beginner" else [60, 62, 64, 65, 67, 69]
            root = self._rng.choice(roots)
            allowed_chords = (
                CHORD_SPECS[:2]
                if self._difficulty == "beginner"
                else (CHORD_SPECS[:4] if self._difficulty == "intermediate" else CHORD_SPECS)
            )
            chord = self._rng.choice(allowed_chords)
            notes = tuple(root + iv for iv in chord.intervals if root + iv <= 96)
            self._target_notes = notes
            root_lbl = midi_to_name(root)[:-1]
            self._target_title = (
                f"{root_lbl}{chord.suffix}  ({chord.title_fa})"
                if self._is_fa
                else f"{root_lbl}{chord.suffix}  ({chord.title_en})"
            )
            labels = " + ".join(midi_to_name(n) for n in notes)
            self._target_sub = (
                f"نت‌های آکورد را هم‌زمان بنوازید: {labels}"
                if self._is_fa
                else f"Play the chord notes together: {labels}"
            )
            self._scale_step = 0

    def _next_round(self) -> None:
        if self._round_idx >= self._total_rounds:
            self._finish_stage()
            return
        self._round_idx += 1
        self._round_scored = False
        self._round_had_error = False
        self._awaiting_release = bool(self._prev_active)
        self._generate_challenge()
        self.target_lbl.setText(self._target_title)
        self.sub_lbl.setText(self._target_sub)
        self.feedback_lbl.setText(
            "آماده دریافت ورودی از پیانو / صفحه‌کلید / MIDI..."
            if self._is_fa
            else "Ready for input from piano, computer keyboard, or MIDI..."
        )
        self._update_scoreboard()
        self._sync_guide()

    def _sync_guide(self) -> None:
        if self._finished or not self._target_notes:
            self.on_highlight_notes((), None)
            return
        show_guide = self.guide_check.isChecked()
        if self._mode == "scale_play":
            focus = (
                self._target_notes[self._scale_step]
                if 0 <= self._scale_step < len(self._target_notes)
                else self._target_notes[0]
            )
            if show_guide:
                self.on_highlight_notes(self._target_notes, focus)
            elif self._scale_step == 0:
                self.on_highlight_notes((self._target_notes[0],), self._target_notes[0])
            else:
                self.on_highlight_notes((), None)
        elif show_guide:
            self.on_highlight_notes(self._target_notes, self._target_notes[0])
        else:
            self.on_highlight_notes((), None)

    def _play_target(self) -> None:
        if not self._target_notes or self._finished:
            return
        mode = "chord" if self._mode == "chord_play" else ("scale" if self._mode == "scale_play" else "note")
        self.on_play_notes(self._target_notes, mode)

    def _update_scoreboard(self) -> None:
        best = self.beta_config.get("stats", {}).get("practice_best_score", 0)
        if self._is_fa:
            self.round_lbl.setText(f"مرحله: {self._round_idx} / {self._total_rounds}")
            self.score_lbl.setText(f"امتیاز: {self._score}")
            self.correct_lbl.setText(f"پاسخ صحیح: {self._correct_count}  |  خطا: {self._wrong_count}")
            self.streak_lbl.setText(f"رشته درست: {self._streak}")
            self.best_lbl.setText(f"بهترین رکورد: {best}")
        else:
            self.round_lbl.setText(f"Round: {self._round_idx} / {self._total_rounds}")
            self.score_lbl.setText(f"Score: {self._score}")
            self.correct_lbl.setText(f"Correct: {self._correct_count}  |  Wrong: {self._wrong_count}")
            self.streak_lbl.setText(f"Streak: {self._streak}")
            self.best_lbl.setText(f"Best: {best}")

    def handle_notes_input(self, active_notes: Iterable[int]) -> None:
        """Called whenever PianoWidget active notes change (mouse, keyboard, or MIDI)."""
        current = {int(n) for n in active_notes}
        newly_pressed = current - self._prev_active
        self._prev_active = current

        if self._finished or self._round_scored or not self._target_notes:
            return
        if self._awaiting_release:
            if not current:
                self._awaiting_release = False
            return
        if not current:
            return

        if self._mode in ("note_id", "find_key"):
            if not newly_pressed:
                return
            verdict = check_single_note_match(current, self._target_notes[0], exact_octave=True)
            if verdict == "correct":
                self._register_success()
            elif verdict == "wrong":
                played = " ".join(midi_to_name(n) for n in sorted(current))
                msg = (
                    f"اشتباه بود ({played}) — دوباره تلاش کنید یا «پخش نمونه هدف» را بزنید."
                    if self._is_fa
                    else f"Incorrect ({played}) — try again or click Play Sample."
                )
                self._register_error(msg)
        elif self._mode == "chord_play":
            verdict = check_chord_match(current, self._target_notes, allow_octave_equivalence=True)
            if verdict == "correct":
                self._register_success()
            elif verdict == "wrong" and newly_pressed:
                played = " ".join(midi_to_name(n) for n in sorted(current))
                msg = (
                    f"نت اشتباه در آکورد ({played}) — دست را بردارید و آکورد صحیح را بگیرید."
                    if self._is_fa
                    else f"Wrong note in chord ({played}) — release and play the target chord."
                )
                self._register_error(msg)
        else:  # scale_play
            if not newly_pressed:
                return
            verdict = check_scale_step(newly_pressed, self._target_notes, self._scale_step)
            if verdict == "correct":
                self._scale_step += 1
                self._sync_guide()
                if self._scale_step >= len(self._target_notes):
                    self._register_success()
                else:
                    nxt = midi_to_name(self._target_notes[self._scale_step])
                    msg = (
                        f"آفرین! نت بعدی گام: {nxt} ({self._scale_step}/{len(self._target_notes)})"
                        if self._is_fa
                        else f"Nice! Next note: {nxt} ({self._scale_step}/{len(self._target_notes)})"
                    )
                    self.feedback_lbl.setText(msg)
            elif verdict == "wrong":
                played = " ".join(midi_to_name(n) for n in sorted(newly_pressed))
                expected = midi_to_name(self._target_notes[self._scale_step])
                msg = (
                    f"نت اشتباه ({played}) — نت مورد انتظار: {expected}"
                    if self._is_fa
                    else f"Wrong note ({played}) — expected: {expected}"
                )
                self._register_error(msg)

    def _register_success(self) -> None:
        self._round_scored = True
        self._correct_count += 1
        self._streak += 1
        gained = 10 + (min(5, self._streak - 1) if not self._round_had_error else 0)
        self._score += gained
        stats = self.beta_config.setdefault("stats", {})
        if self._score > int(stats.get("practice_best_score", 0)):
            stats["practice_best_score"] = self._score
            save_beta_config(self.beta_config)
        self.feedback_lbl.setText(
            f"صحیح! (+{gained} امتیاز) — در حال رفتن به مرحله بعد..."
            if self._is_fa
            else f"Correct! (+{gained} pts) — advancing to next round..."
        )
        self._update_scoreboard()
        self._advance_timer.start(650)

    def _register_error(self, message: str) -> None:
        if not self._round_had_error:
            self._wrong_count += 1
            self._round_had_error = True
        self._streak = 0
        self.feedback_lbl.setText(message)
        self._update_scoreboard()

    def _finish_stage(self) -> None:
        self._finished = True
        self.on_highlight_notes((), None)
        total_attempts = self._correct_count + self._wrong_count
        acc = round((self._correct_count / max(1, total_attempts)) * 100)
        if self._is_fa:
            self.target_lbl.setText("پایان مرحله!")
            self.sub_lbl.setText("")
            self.feedback_lbl.setText(f"امتیاز نهایی: {self._score}  |  دقت: {acc}%")
            self.summary_lbl.setText(
                f"تعداد مراحل صحیح: {self._correct_count} از {self._total_rounds}   •   "
                f"خطاها: {self._wrong_count}   •   برای تکرار روی «شروع مجدد بازی» کلیک کنید."
            )
        else:
            self.target_lbl.setText("Stage Complete!")
            self.sub_lbl.setText("")
            self.feedback_lbl.setText(f"Final Score: {self._score}  |  Accuracy: {acc}%")
            self.summary_lbl.setText(
                f"Correct rounds: {self._correct_count} of {self._total_rounds}   •   "
                f"Mistakes: {self._wrong_count}   •   Click Restart Game to play again."
            )
        self.summary_lbl.show()
        self._update_scoreboard()

    def cleanup(self) -> None:
        self._advance_timer.stop()
        self.on_stop_audio()
        self.on_highlight_notes((), None)

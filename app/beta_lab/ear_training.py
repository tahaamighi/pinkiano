"""Beta Lab Capability 4: Ear Training."""
from __future__ import annotations

import random
from typing import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .music_core import CHORD_SPECS, INTERVAL_SPECS, midi_to_name
from .storage import save_beta_config

EAR_MODES_FA = (
    ("single_note", "۱. تشخیص نت منفرد"),
    ("interval", "۲. تشخیص فاصله موسیقایی"),
    ("maj_min_chord", "۳. تشخیص آکورد ماژور و مینور"),
    ("chord_quality", "۴. تشخیص نوع آکورد"),
    ("melody_seq", "۵. تشخیص توالی نت‌ها"),
)

EAR_MODES_EN = (
    ("single_note", "1. Single Note Recognition"),
    ("interval", "2. Interval Recognition"),
    ("maj_min_chord", "3. Major vs Minor Chord"),
    ("chord_quality", "4. Chord Quality"),
    ("melody_seq", "5. Melodic Sequence"),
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


class EarTrainingWidget(QWidget):
    """Ear training drills powered by Pinkiano's real Sound synthesizer."""

    def __init__(
        self,
        beta_config: dict,
        on_play_notes: Callable[[Sequence[int], str], None],
        on_stop_audio: Callable[[], None],
        settings: dict | None = None,
    ) -> None:
        super().__init__()
        self.beta_config = beta_config
        self.settings = settings or {}
        self.on_play_notes = on_play_notes
        self.on_stop_audio = on_stop_audio

        lang_val = self.settings.get("language", beta_config.get("language", "en"))
        self._is_fa = lang_val == "fa"

        self._rng = random.Random()
        self._mode = "single_note"
        self._difficulty = "beginner"
        self._correct_count = int(beta_config.get("stats", {}).get("ear_correct", 0))
        self._wrong_count = int(beta_config.get("stats", {}).get("ear_wrong", 0))

        self._current_notes: tuple[int, ...] = ()
        self._current_play_mode = "note"
        self._correct_id = ""
        self._explanation = ""
        self._answered = False
        self._option_buttons: list[QPushButton] = []

        self.setLayoutDirection(Qt.RightToLeft if self._is_fa else Qt.LeftToRight)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        ctrl = QFrame()
        ctrl.setObjectName("card")
        c_row = QHBoxLayout(ctrl)
        c_row.setContentsMargins(14, 10, 14, 10)
        c_row.setSpacing(8)

        self.mode_combo = QComboBox()
        for mid, lbl in (EAR_MODES_FA if self._is_fa else EAR_MODES_EN):
            self.mode_combo.addItem(lbl, mid)
        self.mode_combo.setFocusPolicy(Qt.NoFocus)
        self.mode_combo.currentIndexChanged.connect(lambda _=0: self._on_config_changed())

        self.diff_combo = QComboBox()
        for did, lbl in (DIFFICULTIES_FA if self._is_fa else DIFFICULTIES_EN):
            self.diff_combo.addItem(lbl, did)
        self.diff_combo.setFocusPolicy(Qt.NoFocus)
        self.diff_combo.currentIndexChanged.connect(lambda _=0: self._on_config_changed())

        replay_btn = QPushButton("تکرار صدای نمونه" if self._is_fa else "Replay Sample")
        replay_btn.setFocusPolicy(Qt.NoFocus)
        replay_btn.clicked.connect(lambda _=False: self.play_sample())

        next_btn = QPushButton("سوال بعدی" if self._is_fa else "Next Question")
        next_btn.setFocusPolicy(Qt.NoFocus)
        next_btn.clicked.connect(lambda _=False: self.next_question(autoplay=True))

        c_row.addWidget(QLabel("بخش:" if self._is_fa else "Section:"))
        c_row.addWidget(self.mode_combo, 2)
        c_row.addWidget(QLabel("سطح:" if self._is_fa else "Level:"))
        c_row.addWidget(self.diff_combo, 1)
        c_row.addWidget(replay_btn)
        c_row.addWidget(next_btn)
        root.addWidget(ctrl)

        stats = QFrame()
        stats.setObjectName("header")
        s_row = QHBoxLayout(stats)
        s_row.setContentsMargins(16, 8, 16, 8)
        self.stats_lbl = QLabel("")
        sf = QFont(self.stats_lbl.font())
        sf.setBold(True)
        self.stats_lbl.setFont(sf)
        s_row.addWidget(self.stats_lbl)
        s_row.addStretch(1)
        root.addWidget(stats)

        card = QFrame()
        card.setObjectName("card")
        col = QVBoxLayout(card)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(10)

        self.prompt_lbl = QLabel(
            "به صدای پخش‌شده گوش دهید و گزینه صحیح را انتخاب کنید:"
            if self._is_fa
            else "Listen to the sample and select the matching answer:"
        )
        pf = QFont(self.prompt_lbl.font())
        pf.setPointSize(11)
        pf.setBold(True)
        self.prompt_lbl.setFont(pf)
        col.addWidget(self.prompt_lbl)

        self.options_holder = QVBoxLayout()
        self.options_holder.setSpacing(8)
        col.addLayout(self.options_holder)

        self.result_lbl = QLabel("")
        rf = QFont(self.result_lbl.font())
        rf.setPointSize(11)
        rf.setBold(True)
        self.result_lbl.setFont(rf)
        self.result_lbl.setWordWrap(True)
        col.addWidget(self.result_lbl)

        self.explain_lbl = QLabel("")
        self.explain_lbl.setObjectName("muted")
        self.explain_lbl.setWordWrap(True)
        col.addWidget(self.explain_lbl)
        col.addStretch(1)

        root.addWidget(card, 1)
        self._update_stats()
        self.next_question(autoplay=False)

    def _on_config_changed(self) -> None:
        self._mode = self.mode_combo.currentData() or "single_note"
        self._difficulty = self.diff_combo.currentData() or "beginner"
        self.next_question(autoplay=True)

    def _clear_options(self) -> None:
        self._option_buttons.clear()
        while self.options_holder.count():
            item = self.options_holder.takeAt(0)
            if item is None:
                continue
            sub = item.layout()
            if sub is not None:
                while sub.count():
                    w_item = sub.takeAt(0)
                    w = w_item.widget() if w_item is not None else None
                    if w is not None:
                        w.hide()
                        w.setParent(None)
                        w.deleteLater()
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _build_question(self) -> list[tuple[str, str]]:
        root = self._rng.choice([60, 62, 64, 65, 67, 69]) if self._difficulty == "beginner" else self._rng.randint(55, 67)
        if self._mode == "single_note":
            pool = (
                [60, 62, 64, 65, 67]
                if self._difficulty == "beginner"
                else ([60, 62, 64, 65, 67, 69, 71, 72] if self._difficulty == "intermediate" else list(range(60, 73)))
            )
            target = self._rng.choice(pool)
            self._current_notes = (target,)
            self._current_play_mode = "note"
            self._correct_id = str(target)
            if self._is_fa:
                self._explanation = f"نت پخش‌شده {midi_to_name(target)} (عدد MIDI {target}) بود."
                self.prompt_lbl.setText("کدام نت پخش شد؟ (تک‌نت)")
            else:
                self._explanation = f"The note played was {midi_to_name(target)} (MIDI {target})."
                self.prompt_lbl.setText("Which note was played? (Single Note)")
            distractors = self._rng.sample([n for n in pool if n != target], k=min(3, len(pool) - 1))
            opts = [target, *distractors]
            self._rng.shuffle(opts)
            return [(str(n), midi_to_name(n)) for n in opts]

        if self._mode == "interval":
            if self._difficulty == "beginner":
                subset = [iv for iv in INTERVAL_SPECS if iv.semitones in (2, 4, 5, 7, 12)]
            elif self._difficulty == "intermediate":
                subset = [iv for iv in INTERVAL_SPECS if iv.semitones in (2, 3, 4, 5, 7, 9, 10, 12)]
            else:
                subset = list(INTERVAL_SPECS)
            target_iv = self._rng.choice(subset)
            self._current_notes = (root, root + target_iv.semitones)
            self._current_play_mode = "interval"
            self._correct_id = target_iv.code
            if self._is_fa:
                self._explanation = (
                    f"فاصله از {midi_to_name(root)} تا {midi_to_name(root + target_iv.semitones)} برابر با «{target_iv.title_fa}» "
                    f"({target_iv.title_en}) است. {target_iv.explanation_fa}"
                )
                self.prompt_lbl.setText(f"این دو نت چه فاصله‌ای دارند؟ (نت پایه: {midi_to_name(root)})")
                return [(iv.code, f"{iv.title_fa} ({iv.title_en})") for iv in subset]
            self._explanation = (
                f"From {midi_to_name(root)} to {midi_to_name(root + target_iv.semitones)} is a {target_iv.title_en}. "
                f"{target_iv.explanation_en}"
            )
            self.prompt_lbl.setText(f"What interval did you hear? (Root note: {midi_to_name(root)})")
            return [(iv.code, iv.title_en) for iv in subset]

        if self._mode == "maj_min_chord":
            choices = [CHORD_SPECS[0], CHORD_SPECS[1]]
            target_ch = self._rng.choice(choices)
            notes = tuple(root + s for s in target_ch.intervals)
            self._current_notes = notes
            self._current_play_mode = "chord"
            self._correct_id = target_ch.id
            names = " - ".join(midi_to_name(n) for n in notes)
            if self._is_fa:
                self._explanation = f"آکورد {midi_to_name(root)[:-1]}{target_ch.suffix} ({names}): {target_ch.explanation_fa}"
                self.prompt_lbl.setText("آکورد پخش‌شده ماژور است یا مینور؟")
                return [(c.id, f"آکورد {c.title_fa} ({c.title_en})") for c in choices]
            self._explanation = f"Chord {midi_to_name(root)[:-1]}{target_ch.suffix} ({names}): {target_ch.explanation_en}"
            self.prompt_lbl.setText("Was the chord Major or Minor?")
            return [(c.id, f"{c.title_en} Chord") for c in choices]

        if self._mode == "chord_quality":
            subset = CHORD_SPECS[:4] if self._difficulty == "beginner" else CHORD_SPECS
            target_ch = self._rng.choice(subset)
            notes = tuple(root + s for s in target_ch.intervals)
            self._current_notes = notes
            self._current_play_mode = "chord"
            self._correct_id = target_ch.id
            names = " - ".join(midi_to_name(n) for n in notes)
            if self._is_fa:
                self._explanation = f"آکورد {midi_to_name(root)[:-1]}{target_ch.suffix} با نت‌های ({names}): {target_ch.explanation_fa}"
                self.prompt_lbl.setText("نوع آکورد پخش‌شده را تشخیص دهید:")
                return [(c.id, f"{c.title_fa} ({c.title_en})") for c in subset]
            self._explanation = f"Chord {midi_to_name(root)[:-1]}{target_ch.suffix} ({names}): {target_ch.explanation_en}"
            self.prompt_lbl.setText("Identify the chord quality:")
            return [(c.id, c.title_en) for c in subset]

        # melody_seq
        seq_len = 3 if self._difficulty == "beginner" else 4
        scale_steps = (0, 2, 4, 5, 7, 9, 11)
        patterns: list[tuple[int, ...]] = []
        while len(patterns) < 4:
            cand = tuple(root + self._rng.choice(scale_steps) for _ in range(seq_len))
            if cand not in patterns:
                patterns.append(cand)
        target_seq = patterns[0]
        self._current_notes = target_seq
        self._current_play_mode = "scale"
        self._correct_id = ",".join(str(x) for x in target_seq)
        label_seq = " → ".join(midi_to_name(x) for x in target_seq)
        if self._is_fa:
            self._explanation = f"توالی صحیح عبارت بود از: {label_seq}"
            self.prompt_lbl.setText("کدام توالی ملودیک پخش شد؟")
        else:
            self._explanation = f"Correct sequence: {label_seq}"
            self.prompt_lbl.setText("Which melodic sequence was played?")
        self._rng.shuffle(patterns)
        return [
            (",".join(str(x) for x in p), " → ".join(midi_to_name(x) for x in p))
            for p in patterns
        ]

    def next_question(self, autoplay: bool = True) -> None:
        self._answered = False
        self.result_lbl.setText("")
        self.explain_lbl.setText("")
        self._clear_options()
        options = self._build_question()

        for i in range(0, len(options), 3):
            row = QHBoxLayout()
            row.setSpacing(8)
            for oid, label in options[i : i + 3]:
                btn = QPushButton(label)
                btn.setFocusPolicy(Qt.NoFocus)
                btn.clicked.connect(lambda _=False, ans=oid: self.submit_answer(ans))
                self._option_buttons.append(btn)
                row.addWidget(btn)
            self.options_holder.addLayout(row)

        if autoplay:
            self.play_sample()

    def play_sample(self) -> None:
        if self._current_notes:
            self.on_play_notes(self._current_notes, self._current_play_mode)

    def submit_answer(self, choice_id: str) -> None:
        if self._answered:
            return
        self._answered = True
        is_right = choice_id == self._correct_id
        if is_right:
            self._correct_count += 1
            self.beta_config.setdefault("stats", {})["ear_correct"] = self._correct_count
            self.result_lbl.setText(
                "آفرین! پاسخ شما صحیح است." if self._is_fa else "Correct! Great ear."
            )
        else:
            self._wrong_count += 1
            self.beta_config.setdefault("stats", {})["ear_wrong"] = self._wrong_count
            self.result_lbl.setText(
                "پاسخ اشتباه بود — روی «تکرار صدای نمونه» بزنید و مقایسه کنید."
                if self._is_fa
                else "Incorrect — click Replay Sample to compare."
            )
        save_beta_config(self.beta_config)
        self.explain_lbl.setText(self._explanation)
        self._update_stats()

    def _update_stats(self) -> None:
        total = self._correct_count + self._wrong_count
        pct = round((self._correct_count / max(1, total)) * 100)
        if self._is_fa:
            self.stats_lbl.setText(
                f"تشخیص‌های صحیح: {self._correct_count}   |   اشتباه: {self._wrong_count}   |   دقت: {pct}%"
            )
        else:
            self.stats_lbl.setText(
                f"Correct: {self._correct_count}   |   Wrong: {self._wrong_count}   |   Accuracy: {pct}%"
            )

    def cleanup(self) -> None:
        self.on_stop_audio()

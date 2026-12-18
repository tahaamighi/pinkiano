"""Modular, crash-isolated Beta Lab workspace UI integrated with Pinkiano."""
from __future__ import annotations

from typing import Callable, Iterable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .ear_training import EarTrainingWidget
from .feedback import BetaFeedbackWidget
from .practice_game import PianoPracticeGameWidget
from .sight_reading import SightReadingWidget
from .smart_metronome import SmartMetronomeWidget
from .storage import (
    BETA_FEATURES,
    feature_status,
    is_feature_enabled,
    load_beta_config,
    save_beta_config,
)

BETA_NOTICE_EN = (
    "Pinkiano Beta Lab\n"
    "Explore experimental features, test new ideas, and help improve Pinkiano.\n\n"
    "These features are experimental and may contain bugs or unexpected behavior."
)

BETA_NOTICE_FA = (
    "آزمایشگاه بتای Pinkiano\n"
    "قابلیت‌های جدید را امتحان کنید، آن‌ها را آزمایش کنید و در بهبود Pinkiano مشارکت داشته باشید.\n\n"
    "این قابلیت‌ها آزمایشی هستند و ممکن است دارای خطا یا رفتار غیرمنتظره باشند."
)

STATUS_FA = {
    "Experimental": "آزمایش اولیه (Experimental)",
    "Beta Testing": "آماده تست کاربر (Beta Testing)",
    "Under Development": "در حال توسعه (Under Development)",
}

STATUS_EN = {
    "Experimental": "Experimental",
    "Beta Testing": "Beta Testing",
    "Under Development": "Under Development",
}


class BetaLabView(QWidget):
    """Top-level Beta Lab container managing modular experimental widgets safely."""

    def __init__(
        self,
        settings: dict,
        themes: dict,
        on_back: Callable[[], None],
        on_highlight_notes: Callable[[Sequence[int], int | None], None],
        on_play_notes: Callable[[Sequence[int], str], None],
        on_stop_audio: Callable[[], None],
        on_metronome_tick: Callable[[int, int, tuple[int, int], bool], None],
        on_metronome_stop: Callable[[], None],
        on_language_change: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.themes = themes
        self.on_back = on_back
        self.on_highlight_notes = on_highlight_notes
        self.on_play_notes = on_play_notes
        self.on_stop_audio = on_stop_audio
        self.on_metronome_tick = on_metronome_tick
        self.on_metronome_stop = on_metronome_stop
        self.on_language_change = on_language_change

        # Keep language in sync with Pinkiano's main settings while keeping feature flags isolated
        self.beta_config = load_beta_config()
        if self.settings.get("language") in ("en", "fa"):
            self.beta_config["language"] = self.settings["language"]
        self._active_feature_id: str | None = None
        self._active_widget: QWidget | None = None
        self._enter_buttons: dict[str, QPushButton] = {}
        self._flag_checks: dict[str, QCheckBox] = {}
        self._card_frames: dict[str, QFrame] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # --- Top Bar with prominent BETA badge & quick navigation
        header = QFrame()
        header.setObjectName("header")
        h_row = QHBoxLayout(header)
        h_row.setContentsMargins(15, 8, 15, 8)
        h_row.setSpacing(8)

        badge = QLabel("  BETA  ")
        badge.setObjectName("noteChip")
        bf = QFont(badge.font())
        bf.setBold(True)
        badge.setFont(bf)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.title_lbl = QLabel("Pinkiano Beta Lab")
        self.title_lbl.setObjectName("brand")
        self.sub_lbl = QLabel("")
        self.sub_lbl.setObjectName("subtitle")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.sub_lbl)

        self.lang_btn = QPushButton("فارسی / EN")
        self.lang_btn.setFocusPolicy(Qt.NoFocus)
        self.lang_btn.clicked.connect(lambda _=False: self._toggle_language())

        self.bug_btn = QPushButton("")
        self.bug_btn.setFocusPolicy(Qt.NoFocus)
        self.bug_btn.clicked.connect(lambda _=False: self.open_feedback("bug"))

        self.fb_btn = QPushButton("")
        self.fb_btn.setFocusPolicy(Qt.NoFocus)
        self.fb_btn.clicked.connect(lambda _=False: self.open_feedback("feedback"))

        self.home_btn = QPushButton("")
        self.home_btn.setFocusPolicy(Qt.NoFocus)
        self.home_btn.clicked.connect(lambda _=False: self.show_hub())
        self.home_btn.hide()

        self.back_btn = QPushButton("")
        self.back_btn.setFocusPolicy(Qt.NoFocus)
        self.back_btn.clicked.connect(lambda _=False: self._handle_back())

        h_row.addWidget(badge)
        h_row.addLayout(title_col, 1)
        h_row.addWidget(self.lang_btn)
        h_row.addWidget(self.bug_btn)
        h_row.addWidget(self.fb_btn)
        h_row.addWidget(self.home_btn)
        h_row.addWidget(self.back_btn)
        root.addWidget(header)

        # --- Workspace body (either Cards Hub or active Beta Tool)
        self.workspace = QWidget()
        self.ws_layout = QVBoxLayout(self.workspace)
        self.ws_layout.setContentsMargins(0, 0, 0, 0)
        self.ws_layout.setSpacing(10)
        root.addWidget(self.workspace, 1)

        self._notice_label: QLabel | None = None
        self.refresh_language()

    def _lang(self) -> str:
        val = self.settings.get("language", self.beta_config.get("language", "en"))
        return "fa" if val == "fa" else "en"

    def set_language(self, lang: str) -> None:
        norm = "fa" if lang == "fa" else "en"
        self.settings["language"] = norm
        self.beta_config["language"] = norm
        save_beta_config(self.beta_config)
        self.refresh_language()

    def refresh_language(self) -> None:
        is_fa = self._lang() == "fa"
        self.setLayoutDirection(Qt.RightToLeft if is_fa else Qt.LeftToRight)
        self.title_lbl.setText("آزمایشگاه بتا · Beta Lab" if is_fa else "Pinkiano Beta Lab")
        self.lang_btn.setText("EN / فارسی" if is_fa else "فارسی / EN")
        self.bug_btn.setText("گزارش خطا" if is_fa else "Report Bug")
        self.fb_btn.setText("ارسال پیشنهاد" if is_fa else "Send Feedback")
        self.home_btn.setText("صفحه اصلی Beta Lab" if is_fa else "Beta Lab Home")
        self.back_btn.setText("بازگشت به پیانو" if is_fa else "Back to Piano")

        if self._active_feature_id is not None:
            self.open_feature(self._active_feature_id)
        else:
            self.show_hub()

    def _clear_workspace(self) -> None:
        if self._active_widget is not None:
            try:
                cleaner = getattr(self._active_widget, "cleanup", None)
                if callable(cleaner):
                    cleaner()
            except Exception:
                pass
            self._active_widget = None
        while self.ws_layout.count():
            item = self.ws_layout.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._notice_label = None
        self._enter_buttons.clear()
        self._flag_checks.clear()
        self._card_frames.clear()

    def _toggle_language(self) -> None:
        new_lang = "en" if self._lang() == "fa" else "fa"
        self.set_language(new_lang)
        if self.on_language_change is not None:
            self.on_language_change(new_lang)

    def _notice_text(self) -> str:
        return BETA_NOTICE_FA if self._lang() == "fa" else BETA_NOTICE_EN

    def show_hub(self) -> None:
        is_fa = self._lang() == "fa"
        self._clear_workspace()
        self._active_feature_id = None
        self.home_btn.hide()
        self.sub_lbl.setText(
            "محیط آزمایشی مستقل — امکانات این بخش هنوز پایدار نیستند"
            if is_fa
            else "Experimental Sandbox — features here are in active testing"
        )

        # Notice banner
        notice_card = QFrame()
        notice_card.setObjectName("card")
        n_col = QVBoxLayout(notice_card)
        n_col.setContentsMargins(16, 12, 16, 12)
        n_col.setSpacing(6)
        n_eye = QLabel(
            "محیط آزمایشی (BETA NOTICE)" if is_fa else "EXPERIMENTAL SANDBOX · BETA NOTICE"
        )
        n_eye.setObjectName("eyebrow")
        n_col.addWidget(n_eye)

        self._notice_label = QLabel(self._notice_text())
        self._notice_label.setWordWrap(True)
        nf = QFont(self._notice_label.font())
        nf.setBold(True)
        self._notice_label.setFont(nf)
        n_col.addWidget(self._notice_label)
        self.ws_layout.addWidget(notice_card)

        # Scrollable modular feature cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        holder = QWidget()
        holder_col = QVBoxLayout(holder)
        holder_col.setContentsMargins(0, 0, 4, 4)
        holder_col.setSpacing(10)

        for idx in range(0, len(BETA_FEATURES), 2):
            row = QHBoxLayout()
            row.setSpacing(10)
            for spec in BETA_FEATURES[idx : idx + 2]:
                card = self._build_feature_card(spec)
                self._card_frames[spec.id] = card
                row.addWidget(card, 1)
            if len(BETA_FEATURES[idx : idx + 2]) == 1:
                row.addStretch(1)
            holder_col.addLayout(row)

        holder_col.addStretch(1)
        scroll.setWidget(holder)
        self.ws_layout.addWidget(scroll, 1)

    def _build_feature_card(self, spec) -> QFrame:
        is_fa = self._lang() == "fa"
        card = QFrame()
        card.setObjectName("card")
        col = QVBoxLayout(card)
        col.setContentsMargins(15, 13, 15, 13)
        col.setSpacing(8)

        status = feature_status(self.beta_config, spec.id)
        enabled = is_feature_enabled(self.beta_config, spec.id)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(spec.title_fa if is_fa else spec.title_en)
        tf = QFont(title.font())
        tf.setPointSize(11)
        tf.setBold(True)
        title.setFont(tf)
        title.setWordWrap(True)

        beta_tag = QLabel(f"BETA · {status}")
        beta_tag.setObjectName("eyebrow")
        top.addWidget(title, 1)
        top.addWidget(beta_tag)
        col.addLayout(top)

        st_txt = (
            f"وضعیت آزمایش: {STATUS_FA.get(status, status)}"
            if is_fa
            else f"Status: {STATUS_EN.get(status, status)}"
        )
        st_lbl = QLabel(st_txt)
        st_lbl.setObjectName("muted")
        col.addWidget(st_lbl)

        desc = QLabel(spec.short_desc_fa if is_fa else spec.short_desc_en)
        desc.setWordWrap(True)
        col.addWidget(desc)

        col.addStretch(1)

        actions = QHBoxLayout()
        actions.setSpacing(8)

        flag_cb = QCheckBox("فعال (Feature Flag)" if is_fa else "Enabled")
        flag_cb.setChecked(enabled)
        flag_cb.setFocusPolicy(Qt.NoFocus)
        flag_cb.toggled.connect(lambda checked, fid=spec.id: self.set_feature_enabled(fid, checked))
        self._flag_checks[spec.id] = flag_cb

        if is_fa:
            enter_text = "ورود به قابلیت" if spec.id != "beta_feedback" else "باز کردن فرم بازخورد"
        else:
            enter_text = "Open Feature" if spec.id != "beta_feedback" else "Open Feedback Form"
        enter_btn = QPushButton(enter_text)
        enter_btn.setFocusPolicy(Qt.NoFocus)
        enter_btn.setEnabled(enabled)
        enter_btn.clicked.connect(lambda _=False, fid=spec.id: self.open_feature(fid))
        self._enter_buttons[spec.id] = enter_btn

        actions.addWidget(flag_cb)
        actions.addStretch(1)
        actions.addWidget(enter_btn)
        col.addLayout(actions)
        return card

    def set_feature_enabled(self, feature_id: str, enabled: bool) -> None:
        flags = self.beta_config.setdefault("feature_flags", {})
        cur = flags.get(feature_id, {"status": feature_status(self.beta_config, feature_id)})
        cur["enabled"] = bool(enabled)
        flags[feature_id] = cur
        save_beta_config(self.beta_config)
        btn = self._enter_buttons.get(feature_id)
        if btn is not None:
            btn.setEnabled(bool(enabled))

    def _create_feature_widget(self, feature_id: str, extra: dict | None = None) -> QWidget:
        if feature_id == "practice_game":
            return PianoPracticeGameWidget(
                beta_config=self.beta_config,
                on_highlight_notes=self.on_highlight_notes,
                on_play_notes=self.on_play_notes,
                on_stop_audio=self.on_stop_audio,
                settings=self.settings,
            )
        if feature_id == "smart_metronome":
            return SmartMetronomeWidget(
                on_tick_sound=self.on_metronome_tick,
                on_stop_sound=self.on_metronome_stop,
                settings=self.settings,
                themes=self.themes,
            )
        if feature_id == "sight_reading":
            return SightReadingWidget(
                settings=self.settings,
                themes=self.themes,
                beta_config=self.beta_config,
                on_play_note=lambda n: self.on_play_notes((n,), "note"),
            )
        if feature_id == "ear_training":
            return EarTrainingWidget(
                beta_config=self.beta_config,
                on_play_notes=self.on_play_notes,
                on_stop_audio=self.on_stop_audio,
                settings=self.settings,
            )
        if feature_id == "beta_feedback":
            opts = extra or {}
            return BetaFeedbackWidget(
                preselect_feature=opts.get("feature", "beta_lab_general"),
                default_kind=opts.get("kind", "bug"),
                settings=self.settings,
            )
        raise KeyError(f"Unknown beta feature: {feature_id}")

    def open_feature(self, feature_id: str, extra: dict | None = None) -> None:
        if not is_feature_enabled(self.beta_config, feature_id):
            return
        is_fa = self._lang() == "fa"
        self._clear_workspace()
        self._active_feature_id = feature_id
        self.home_btn.show()

        spec = next((s for s in BETA_FEATURES if s.id == feature_id), None)
        if spec:
            self.sub_lbl.setText(
                f"BETA · {spec.title_fa} — حالت آزمایشی"
                if is_fa
                else f"BETA · {spec.title_en} — Experimental Mode"
            )

        try:
            widget = self._create_feature_widget(feature_id, extra=extra)
            self._active_widget = widget
            self.ws_layout.addWidget(widget, 1)
        except Exception as exc:
            self._show_isolation_error(feature_id, exc)

    def open_feedback(self, kind: str = "bug") -> None:
        target = self._active_feature_id or "beta_lab_general"
        if target == "beta_feedback":
            if isinstance(self._active_widget, BetaFeedbackWidget):
                self._active_widget.set_kind(kind)
            return
        if not is_feature_enabled(self.beta_config, "beta_feedback"):
            self.set_feature_enabled("beta_feedback", True)
        self.open_feature("beta_feedback", extra={"feature": target, "kind": kind})

    def _show_isolation_error(self, feature_id: str, exc: Exception) -> None:
        """Error boundary: prevents any Beta module crash from closing Pinkiano."""
        is_fa = self._lang() == "fa"
        self._active_widget = None
        box = QFrame()
        box.setObjectName("card")
        col = QVBoxLayout(box)
        col.setContentsMargins(18, 16, 18, 16)
        col.setSpacing(10)

        head = QLabel(
            "خطای آزمایشی مهار شد (Beta Isolation)"
            if is_fa
            else "Experimental Error Contained (Beta Isolation)"
        )
        hf = QFont(head.font())
        hf.setPointSize(13)
        hf.setBold(True)
        head.setFont(hf)
        col.addWidget(head)

        msg = QLabel(
            (
                f"ماژول «{feature_id}» دچار خطا شد، اما برنامه اصلی Pinkiano کاملاً پایدار و فعال است.\n"
                f"جزئیات فنی: {type(exc).__name__}: {exc}"
            )
            if is_fa
            else (
                f"Module '{feature_id}' encountered an error, while main Pinkiano remains stable.\n"
                f"Technical details: {type(exc).__name__}: {exc}"
            )
        )
        msg.setWordWrap(True)
        col.addWidget(msg)

        row = QHBoxLayout()
        row.setSpacing(8)
        rep = QPushButton("گزارش این خطا" if is_fa else "Report This Bug")
        rep.setFocusPolicy(Qt.NoFocus)
        rep.clicked.connect(
            lambda _=False: self.open_feature("beta_feedback", extra={"feature": feature_id, "kind": "bug"})
        )
        hub = QPushButton("بازگشت به کارت‌های Beta Lab" if is_fa else "Back to Beta Lab")
        hub.setFocusPolicy(Qt.NoFocus)
        hub.clicked.connect(lambda _=False: self.show_hub())
        row.addWidget(rep)
        row.addWidget(hub)
        row.addStretch(1)
        col.addLayout(row)

        self.ws_layout.addWidget(box)

    def handle_notes_input(self, active_notes: Iterable[int]) -> None:
        """Safely forward virtual/PC/MIDI note input to the active Beta module."""
        if self._active_widget is None:
            return
        handler = getattr(self._active_widget, "handle_notes_input", None)
        if callable(handler):
            try:
                handler(active_notes)
            except Exception as exc:
                fid = self._active_feature_id or "unknown"
                self._clear_workspace()
                self._show_isolation_error(fid, exc)

    def refresh_theme(self) -> None:
        if self._active_widget is None:
            return
        ref = getattr(self._active_widget, "refresh_theme", None)
        if callable(ref):
            try:
                ref()
            except Exception:
                pass

    def _handle_back(self) -> None:
        self.cleanup()
        self.on_back()

    def cleanup(self) -> None:
        """Cleanly free timers, audio clicks, and guide highlights."""
        self.on_metronome_stop()
        self.on_stop_audio()
        self.on_highlight_notes((), None)
        if self._active_widget is not None:
            try:
                cleaner = getattr(self._active_widget, "cleanup", None)
                if callable(cleaner):
                    cleaner()
            except Exception:
                pass
        if self._active_feature_id is not None:
            self.show_hub()

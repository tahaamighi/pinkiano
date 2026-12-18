"""Beta Lab Feedback & Bug Reporting panel (local, structured, privacy-safe)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .storage import BETA_FEATURES, BETA_FEEDBACK_FILE, load_feedback_entries, save_feedback_entry


class BetaFeedbackWidget(QWidget):
    """Allows submitting local bug reports or suggestions without recording sensitive data."""

    def __init__(
        self,
        preselect_feature: str = "beta_lab_general",
        default_kind: str = "bug",
        settings: dict | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings or {}
        self._lang = "fa" if self.settings.get("language") == "fa" else "en"
        self._is_fa = self._lang == "fa"
        self._kind = "bug" if default_kind == "bug" else "feedback"
        self.setLayoutDirection(Qt.RightToLeft if self._is_fa else Qt.LeftToRight)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        card = QFrame()
        card.setObjectName("card")
        col = QVBoxLayout(card)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(10)

        eyebrow = QLabel(
            "گزارش محلی بازخورد (BETA FEEDBACK)" if self._is_fa else "BETA FEEDBACK & BUG TRACKER"
        )
        eyebrow.setObjectName("eyebrow")
        col.addWidget(eyebrow)

        kind_row = QHBoxLayout()
        kind_row.setSpacing(8)
        self.bug_btn = QPushButton("گزارش خطا" if self._is_fa else "Report Bug")
        self.bug_btn.setCheckable(True)
        self.bug_btn.setFocusPolicy(Qt.NoFocus)
        self.bug_btn.clicked.connect(lambda _=False: self.set_kind("bug"))

        self.fb_btn = QPushButton("ارسال پیشنهاد" if self._is_fa else "Send Feedback")
        self.fb_btn.setCheckable(True)
        self.fb_btn.setFocusPolicy(Qt.NoFocus)
        self.fb_btn.clicked.connect(lambda _=False: self.set_kind("feedback"))

        kind_row.addWidget(self.bug_btn)
        kind_row.addWidget(self.fb_btn)
        kind_row.addStretch(1)
        col.addLayout(kind_row)

        feat_row = QHBoxLayout()
        feat_row.setSpacing(8)
        self.feature_combo = QComboBox()
        self.feature_combo.addItem(
            "کلی آزمایشگاه بتا (Beta Lab)" if self._is_fa else "Beta Lab (General)",
            "beta_lab_general",
        )
        for spec in BETA_FEATURES:
            if spec.id != "beta_feedback":
                self.feature_combo.addItem(
                    spec.title_fa if self._is_fa else spec.title_en,
                    spec.id,
                )
        self.feature_combo.setFocusPolicy(Qt.NoFocus)
        self.select_feature(preselect_feature)
        feat_row.addWidget(QLabel("قابلیت مربوطه:" if self._is_fa else "Feature:"))
        feat_row.addWidget(self.feature_combo, 1)
        col.addLayout(feat_row)

        col.addWidget(
            QLabel(
                "توضیحات (هیچ اطلاعات شخصی یا سیستمی ذخیره نمی‌شود):"
                if self._is_fa
                else "Description (no personal or system data is stored):"
            )
        )
        self.desc_input = QLineEdit()
        self.desc_input.setPlaceholderText(
            "شرح خطا، رفتار غیرمنتظره یا پیشنهاد بهبود را اینجا بنویسید..."
            if self._is_fa
            else "Describe the bug, unexpected behavior, or improvement idea..."
        )
        self.desc_input.setMinimumHeight(40)
        col.addWidget(self.desc_input)

        sub_row = QHBoxLayout()
        sub_row.setSpacing(8)
        self.submit_btn = QPushButton("ثبت گزارش" if self._is_fa else "Submit")
        self.submit_btn.setFocusPolicy(Qt.NoFocus)
        self.submit_btn.clicked.connect(lambda _=False: self.submit_report())

        self.status_lbl = QLabel(
            f"مسیر ذخیره محلی: data/{BETA_FEEDBACK_FILE.name}"
            if self._is_fa
            else f"Saved locally to: data/{BETA_FEEDBACK_FILE.name}"
        )
        self.status_lbl.setObjectName("muted")
        self.status_lbl.setWordWrap(True)
        sub_row.addWidget(self.submit_btn)
        sub_row.addWidget(self.status_lbl, 1)
        col.addLayout(sub_row)
        root.addWidget(card)

        hist = QFrame()
        hist.setObjectName("header")
        h_col = QVBoxLayout(hist)
        h_col.setContentsMargins(16, 12, 16, 12)
        h_col.setSpacing(6)
        h_head = QLabel("گزارش‌های ثبت‌شده محلی (اخیر)" if self._is_fa else "RECENT LOCAL REPORTS")
        h_head.setObjectName("eyebrow")
        h_col.addWidget(h_head)
        self.history_lbl = QLabel("")
        self.history_lbl.setObjectName("muted")
        self.history_lbl.setWordWrap(True)
        hf = QFont(self.history_lbl.font())
        hf.setPointSize(9)
        self.history_lbl.setFont(hf)
        h_col.addWidget(self.history_lbl)
        root.addWidget(hist, 1)

        self.set_kind(self._kind)
        self.refresh_history()

    def set_kind(self, kind: str) -> None:
        self._kind = "bug" if kind == "bug" else "feedback"
        self.bug_btn.setChecked(self._kind == "bug")
        self.fb_btn.setChecked(self._kind == "feedback")
        if self._is_fa:
            self.submit_btn.setText("ثبت گزارش خطا" if self._kind == "bug" else "ارسال پیشنهاد")
        else:
            self.submit_btn.setText("Submit Bug Report" if self._kind == "bug" else "Submit Feedback")

    def select_feature(self, feature_id: str) -> None:
        idx = self.feature_combo.findData(feature_id)
        if idx >= 0:
            self.feature_combo.setCurrentIndex(idx)

    def submit_report(self) -> None:
        feat = self.feature_combo.currentData() or "beta_lab_general"
        ok, res = save_feedback_entry(
            self._kind, feat, self.desc_input.text(), lang=self._lang
        )
        if ok:
            self.desc_input.clear()
            ts = res.get("timestamp_utc", "") if isinstance(res, dict) else ""
            if self._is_fa:
                self.status_lbl.setText(
                    f"گزارش با موفقیت در data/{BETA_FEEDBACK_FILE.name} ثبت شد ({ts}). سپاس از همراهی شما!"
                )
            else:
                self.status_lbl.setText(
                    f"Saved to data/{BETA_FEEDBACK_FILE.name} ({ts}). Thank you for helping improve Pinkiano!"
                )
            self.refresh_history()
        else:
            self.status_lbl.setText(str(res))

    def refresh_history(self) -> None:
        entries = load_feedback_entries()
        if not entries:
            self.history_lbl.setText(
                "هنوز هیچ گزارشی ثبت نشده است." if self._is_fa else "No local reports saved yet."
            )
            return
        lines = []
        for item in entries[:5]:
            tag = (
                ("🐞 خطا" if self._is_fa else "🐞 Bug")
                if item.get("kind") == "bug"
                else ("💡 پیشنهاد" if self._is_fa else "💡 Feedback")
            )
            lines.append(
                f"• [{tag}] ({item.get('feature_id', '-')}) — {item.get('timestamp_utc', '')}: {item.get('description', '')}"
            )
        self.history_lbl.setText("\n".join(lines))

    def cleanup(self) -> None:
        pass

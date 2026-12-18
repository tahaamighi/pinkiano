"""Interactive bilingual First Launch Onboarding Guide for Pinkiano."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.i18n import lang_of, tr

from .theme import paint_glass_background
from .widgets import NeuButton

_GUIDE_STEPS = {
    "en": (
        (
            "STEP 1 · QUICK STUDIO LAYOUT",
            "Left Sidebar & Instrument Library",
            "Browse instruments in the Left Sidebar using categories, quick search (Ctrl+F), Previous/Next arrows, and the Star button to save Favorites.\n\n"
            "You can also switch between Left Sidebar, Unified Studio Deck, or Focus Minimal in Settings.",
        ),
        (
            "STEP 2 · LAYER & MASTER SOUND",
            "Layer Two Instruments & Persistent Volume",
            "Use the Layer button directly on the main screen to blend two instruments together in real time.\n\n"
            "Master Volume starts at 100% and automatically remembers every change you make across restarts.",
        ),
        (
            "STEP 3 · KEYBOARD, LABELS & F12",
            "Play Your Way with 6 Key Label Systems",
            "Play using mouse clicks/drag, computer keyboard (Spacebar = Sustain pedal), or a USB/MIDI keyboard.\n\n"
            "Choose English (C D E), Solfège (Do Re Mi), German (C..H), MIDI numbers, QWERTY keys, or None in Settings. Press F12 anytime for Piano Only mode.",
        ),
        (
            "STEP 4 · SOUNDFONTS & EFFECTS",
            "SF2 / SF3 SoundFonts & Audio Effects",
            "Drop any .sf2 or .sf3 file into the soundfonts/ folder (with any filename) or import files via Settings -> Audio & SoundFonts and switch between them anytime.\n\n"
            "All audio effects start OFF by default — enable Reverb, Chorus, Brightness, Resonance, Vibrato, Detune, Envelope, or Stereo Pan whenever you need them.",
        ),
        (
            "STEP 5 · BETA LAB & UPDATES",
            "Settings, Backup & Updates",
            "Experimental Beta Lab tools now live neatly inside Settings -> Beta Lab. Use Save All Settings (.json) to back up your entire setup.\n\n"
            "Visit Settings -> About anytime to check GitHub Releases manually for new versions or view this guide again.",
        ),
    ),
    "fa": (
        (
            "مرحله ۱ · محیط استودیو",
            "نوار کناری (Left Sidebar) و کتابخانه سازها",
            "در نوار کناری سمت چپ می‌توانید دسته‌بندی سازها را انتخاب کنید، با Ctrl+F سریع جستجو کنید، با فلش‌ها جابه‌جا شوید و سازهای دلخواه را ستاره‌دار (علاقه‌مندی) کنید.\n\n"
            "در تنظیمات امکان تغییر چیدمان بین Left Sidebar، میز استودیو و حالت فشرده نیز وجود دارد.",
        ),
        (
            "مرحله ۲ · لایه دو ساز و صدا",
            "ترکیب دو ساز (Layer) و ذخیره صدای اصلی",
            "با دکمه «لایه دو ساز» در صفحه اصلی، می‌توانید به‌سرعت دو ساز را هم‌زمان با هم بنوازید.\n\n"
            "صدای اصلی (Master Volume) در اولین اجرا روی ۱۰۰٪ است و با هر بار تغییر به‌صورت خودکار ذخیره و در اجرای بعدی بازیابی می‌شود.",
        ),
        (
            "مرحله ۳ · نوازندگی و برچسب کلاویه‌ها",
            "۶ سیستم نام‌گذاری کلاویه‌ها و حالت F12",
            "با ماوس، کیبورد کامپیوتر (دکمه Space برای پدال ساستین) یا کیبورد MIDI نوازندگی کنید.\n\n"
            "در تنظیمات می‌توانید برچسب کلاویه‌ها را روی انگلیسی (C D E)، سلفژ (دو ر می)، آلمانی (H)، شماره MIDI یا کلیدهای QWERTY بگذارید. کلید F12 حالت فقط پیانو را فعال می‌کند.",
        ),
        (
            "مرحله ۴ · SoundFont و افکت‌های صوتی",
            "پشتیبانی کامل از SF2 / SF3 و افکت‌ها",
            "هر فایل .sf2 یا .sf3 با هر نامی را در پوشه soundfonts قرار دهید تا خودکار شناسایی شود، یا از تنظیمات فایل‌های جدید اضافه و ذخیره کنید.\n\n"
            "تمام افکت‌ها پیش‌فرض خاموش (OFF) هستند و در تب افکت‌ها می‌توانید Reverb، Chorus، شفافیت، رزونانس، ویبراتو، دی‌تیون، Attack/Release و پن استریو را فعال کنید.",
        ),
        (
            "مرحله ۵ · آزمایشگاه بتا و بروزرسانی",
            "تنظیمات، پشتیبان‌گیری و آپدیت",
            "بخش آزمایشگاه بتا (Beta Lab) اکنون در تنظیمات قرار دارد. با گزینه Save All Settings می‌توانید از تمام تنظیمات فایل پشتیبان (.json) بگیرید.\n\n"
            "در تب «درباره برنامه» می‌توانید به صفحه گیت‌هاب سازنده بروید و در صورت نیاز بروزرسانی‌ها را بررسی کنید.",
        ),
    ),
}


class FirstLaunchGuideDialog(QDialog):
    """Step-by-step first-launch guide with Skip button available on every step."""

    def paintEvent(self, _event) -> None:
        paint_glass_background(self, self.settings)

    def __init__(self, parent: QWidget | None, settings: dict) -> None:
        super().__init__(parent)
        self.settings = settings
        lang = lang_of(settings)
        is_fa = lang == "fa"
        self.setLayoutDirection(Qt.RightToLeft if is_fa else Qt.LeftToRight)
        self.setWindowTitle(tr(settings, "guide_title"))
        self.setMinimumWidth(520)

        self._steps = _GUIDE_STEPS[lang]

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        header = QLabel(tr(settings, "guide_title"))
        header.setObjectName("brand")
        root.addWidget(header)

        self._stack = QStackedWidget()
        for eyebrow_txt, heading_txt, body_txt in self._steps:
            card = QFrame()
            card.setObjectName("card")
            col = QVBoxLayout(card)
            col.setContentsMargins(18, 16, 18, 16)
            col.setSpacing(10)

            eb = QLabel(eyebrow_txt)
            eb.setObjectName("eyebrow")
            col.addWidget(eb)

            heading = QLabel(heading_txt)
            h_font = QFont(heading.font())
            h_font.setPointSize(13)
            h_font.setBold(True)
            heading.setFont(h_font)
            heading.setWordWrap(True)
            col.addWidget(heading)

            body = QLabel(body_txt)
            body.setWordWrap(True)
            body.setMinimumHeight(130)
            body.setAlignment(Qt.AlignTop | (Qt.AlignRight if is_fa else Qt.AlignLeft))
            col.addWidget(body, 1)

            self._stack.addWidget(card)

        root.addWidget(self._stack, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)

        self.skip_btn = NeuButton(tr(settings, "guide_skip"), settings)
        self.skip_btn.clicked.connect(self._on_skip)
        footer.addWidget(self.skip_btn)

        footer.addStretch(1)

        self._counter_lbl = QLabel("")
        self._counter_lbl.setObjectName("muted")
        footer.addWidget(self._counter_lbl)

        footer.addStretch(1)

        self.back_btn = NeuButton(tr(settings, "guide_back"), settings)
        self.back_btn.clicked.connect(self._on_back)
        self.next_btn = NeuButton(tr(settings, "guide_next"), settings)
        self.next_btn.clicked.connect(self._on_next)
        footer.addWidget(self.back_btn)
        footer.addWidget(self.next_btn)

        root.addLayout(footer)
        self._sync_step(0)

    def current_step(self) -> int:
        return self._stack.currentIndex()

    def _sync_step(self, index: int) -> None:
        total = self._stack.count()
        idx = max(0, min(total - 1, index))
        self._stack.setCurrentIndex(idx)
        self._counter_lbl.setText(f"{idx + 1} / {total}")
        self.back_btn.setEnabled(idx > 0)
        is_last = idx == total - 1
        self.next_btn.setText(
            tr(self.settings, "guide_finish" if is_last else "guide_next")
        )

    def _on_skip(self) -> None:
        self.reject()

    def _on_back(self) -> None:
        self._sync_step(self._stack.currentIndex() - 1)

    def _on_next(self) -> None:
        idx = self._stack.currentIndex()
        if idx >= self._stack.count() - 1:
            self.accept()
        else:
            self._sync_step(idx + 1)

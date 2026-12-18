"""Modal Settings dialog (with Effects, SoundFonts, Save/Load All, Beta Lab, and About + Updates)."""
from __future__ import annotations

import sys
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressDialog,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.audio.devices import midi_devices
from app.audio.engine import Sound
from app.core.i18n import (
    THEMES,
    THEMES_FA,
    UI_LAYOUTS,
    UI_LAYOUTS_FA,
    lang_of,
    tr,
)
from app.core.music import NOTE_NAMES
from app.core.paths import BUNDLE, ROOT, scan_soundfonts
from app.core.settings import (
    DEFAULTS,
    MAX_FAVORITE_SLOTS,
    OVERLAY_POSITION_UNSET,
    RANGES,
)
from app.core.updater import (
    APP_VERSION,
    AUTHOR_GITHUB_URL,
    ReleaseInfo,
    UpdateCancelled,
    download_release_asset,
    fetch_latest_release,
    is_newer_version,
    schedule_exe_replacement,
)

from .chord_overlay import OVERLAY_COLOR_THEMES
from .theme import paint_glass_background
from .widgets import GlassComboBox, NeuButton, ShortcutCaptureButton


class _UpdateBridge(QObject):
    checked = Signal(object)
    check_failed = Signal(str)
    download_progress = Signal(int)
    download_done = Signal(str)
    download_failed = Signal(str)
    download_cancelled = Signal()


class SettingsDialog(QDialog):
    def paintEvent(self, _event) -> None:
        paint_glass_background(self, self.settings)

    def __init__(
        self,
        parent: QWidget,
        sound: Sound,
        apply,
        select_sf_cb,
        add_sf_cb,
        remove_sf_cb,
        save_all_cb,
        load_all_cb,
        open_beta_cb,
        show_guide_cb,
    ) -> None:
        super().__init__(parent)
        settings = self.settings = sound.settings
        is_fa = lang_of(settings) == "fa"
        self.setLayoutDirection(Qt.RightToLeft if is_fa else Qt.LeftToRight)
        self.setWindowTitle(tr(settings, "settings_win"))
        self.setMinimumSize(460, 240)
        self._initial_sized = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 16)
        outer.setSpacing(14)
        tabs = QTabWidget()
        self._tabs = tabs
        outer.addWidget(tabs, 1)

        self._ui_sync_hooks = []
        self._tab_inners: list[QWidget] = []

        def page(title: str, scrollable: bool = False) -> QFormLayout:
            inner = QWidget()
            form = QFormLayout(inner)
            form.setContentsMargins(16, 16, 16, 16)
            form.setHorizontalSpacing(16)
            form.setVerticalSpacing(11)
            self._tab_inners.append(inner)
            if scrollable:
                scroll = QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(QFrame.NoFrame)
                scroll.setFocusPolicy(Qt.NoFocus)
                scroll.setWidget(inner)
                tabs.addTab(scroll, title)
            else:
                tabs.addTab(inner, title)
            return form

        def combo(form, key, text, items):
            box = GlassComboBox()
            for label, data in items:
                box.addItem(label, data)
            box.setCurrentIndex(max(0, box.findData(settings.get(key))))
            box.currentIndexChanged.connect(lambda _: apply(key, box.currentData()))
            form.addRow(text, box)

            def sync() -> None:
                box.blockSignals(True)
                box.setCurrentIndex(max(0, box.findData(settings.get(key))))
                box.blockSignals(False)

            self._ui_sync_hooks.append(sync)
            return box

        def slider(form, key, text, suffix="", scale_div: float | None = None):
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(10)
            bar = QSlider(Qt.Horizontal)
            bar.setRange(*RANGES[key])
            bar.setValue(settings[key])

            def fmt_val(v: int) -> str:
                if scale_div:
                    return f"{v / scale_div:.2f}{suffix}"
                return f"{v}{suffix}"

            readout = QLabel(fmt_val(settings[key]))
            readout.setObjectName("volLabel")
            readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

            def changed(value: int) -> None:
                readout.setText(fmt_val(value))
                apply(key, value)

            bar.valueChanged.connect(changed)
            row.addWidget(bar, 1)
            row.addWidget(readout)
            form.addRow(text, holder)

            def sync() -> None:
                bar.blockSignals(True)
                bar.setValue(settings[key])
                readout.setText(fmt_val(settings[key]))
                bar.blockSignals(False)

            self._ui_sync_hooks.append(sync)
            return bar

        def check(form, key, text):
            box = QCheckBox(text)
            box.setChecked(bool(settings[key]))
            box.toggled.connect(lambda value: apply(key, value))
            form.addRow(box)

            def sync() -> None:
                box.blockSignals(True)
                box.setChecked(bool(settings[key]))
                box.blockSignals(False)

            self._ui_sync_hooks.append(sync)
            return box

        def instrument(form, prefix, text):
            box = GlassComboBox()
            box.setMaxVisibleItems(15)
            from app.core.paths import scan_soundfont_presets
            aggregate_presets = scan_soundfont_presets(settings.get("saved_soundfonts", []))
            if not aggregate_presets:
                aggregate_presets = sound.presets
            for bank, preset, name in aggregate_presets:
                box.addItem(f"{name}   ({bank}:{preset})", f"{bank}:{preset}")
            current = f'{settings[prefix + "_bank"]}:{settings[prefix + "_preset"]}'
            box.setCurrentIndex(max(0, box.findData(current)))

            def changed(_):
                data = box.currentData()
                if not data:
                    return
                bank, preset = map(int, data.split(":"))
                if not any(p[:2] == (bank, preset) for p in sound.presets):
                    if sound.presets:
                        bank, preset = sound.presets[0][:2]
                    else:
                        return
                apply(prefix + "_bank", bank)
                apply(prefix + "_preset", preset)

            box.currentIndexChanged.connect(changed)
            form.addRow(text, box)

            def sync() -> None:
                cur = f'{settings[prefix + "_bank"]}:{settings[prefix + "_preset"]}'
                box.blockSignals(True)
                box.setCurrentIndex(max(0, box.findData(cur)))
                box.blockSignals(False)

            self._ui_sync_hooks.append(sync)

        # --- Tab 1: UI & Layout
        ui_tab = page(tr(settings, "tab_ui"), scrollable=True)
        combo(
            ui_tab,
            "language",
            tr(settings, "lbl_language"),
            [("English", "en"), ("فارسی (Persian)", "fa")],
        )
        combo(
            ui_tab,
            "ui_layout",
            tr(settings, "lbl_ui_layout"),
            [(UI_LAYOUTS_FA.get(k, v) if is_fa else v, k) for k, v in UI_LAYOUTS.items()],
        )
        combo(
            ui_tab,
            "theme",
            tr(settings, "lbl_theme"),
            [(THEMES_FA.get(k, v[0]) if is_fa else v[0], k) for k, v in THEMES.items()],
        )
        combo(
            ui_tab,
            "label_mode",
            tr(settings, "lbl_label_mode"),
            [
                (tr(settings, "label_notes"), "notes"),
                (tr(settings, "label_solfege"), "solfege"),
                (tr(settings, "label_german"), "german"),
                (tr(settings, "label_midi"), "midi"),
                (tr(settings, "label_computer"), "computer"),
                (tr(settings, "label_none"), "none"),
            ],
        )
        slider(ui_tab, "glass_alpha", tr(settings, "lbl_glass_alpha"))
        check(ui_tab, "gradient_animation", tr(settings, "chk_grad_anim"))
        check(ui_tab, "start_piano_only", tr(settings, "chk_start_po"))
        if sys.platform == "win32":
            check(ui_tab, "start_with_windows", tr(settings, "chk_start_with_windows"))
            check(ui_tab, "minimize_to_tray", tr(settings, "chk_minimize_to_tray"))

        overlay_tab = page(tr(settings, "tab_chord_overlay"), scrollable=True)

        def overlay_group(title_key: str) -> QFormLayout:
            group = QGroupBox(tr(settings, title_key))
            form = QFormLayout(group)
            form.setContentsMargins(12, 14, 12, 10)
            form.setVerticalSpacing(8)
            overlay_tab.addRow(group)
            return form

        display_form = overlay_group("chord_overlay_display_group")
        check(
            display_form,
            "chord_overlay_enabled",
            tr(settings, "chord_overlay_enabled"),
        )
        combo(
            display_form,
            "chord_overlay_size",
            tr(settings, "chord_overlay_size"),
            [
                (tr(settings, "overlay_size_compact"), "compact"),
                (tr(settings, "overlay_size_medium"), "medium"),
                (tr(settings, "overlay_size_large"), "large"),
            ],
        )

        appearance_form = overlay_group("chord_overlay_appearance_group")
        slider(
            appearance_form,
            "chord_overlay_font_size",
            tr(settings, "chord_overlay_font_size"),
            " pt",
        )
        slider(
            appearance_form,
            "chord_overlay_opacity",
            tr(settings, "chord_overlay_opacity"),
            "%",
        )
        combo(
            appearance_form,
            "chord_overlay_style",
            tr(settings, "chord_overlay_style"),
            [
                (tr(settings, "overlay_style_minimal"), "minimal"),
                (tr(settings, "overlay_style_modern"), "modern"),
                (tr(settings, "overlay_style_transparent"), "transparent"),
            ],
        )

        color_theme_box = GlassComboBox()
        color_theme_box.setObjectName("chordOverlayColorTheme")
        for label_key, theme in (
            ("overlay_theme_custom", "custom"),
            ("overlay_theme_midnight", "midnight"),
            ("overlay_theme_rose", "rose"),
            ("overlay_theme_ocean", "ocean"),
            ("overlay_theme_forest", "forest"),
            ("overlay_theme_sunset", "sunset"),
        ):
            color_theme_box.addItem(tr(settings, label_key), theme)
        color_theme_box.setCurrentIndex(
            max(
                0,
                color_theme_box.findData(
                    settings.get("chord_overlay_color_theme", "custom")
                ),
            )
        )
        overlay_color_refreshers = []

        def sync_color_theme() -> None:
            color_theme_box.blockSignals(True)
            color_theme_box.setCurrentIndex(
                max(
                    0,
                    color_theme_box.findData(
                        settings.get("chord_overlay_color_theme", "custom")
                    ),
                )
            )
            color_theme_box.blockSignals(False)

        def change_color_theme(_index: int) -> None:
            theme = color_theme_box.currentData() or "custom"
            apply("chord_overlay_color_theme", theme)
            colors = OVERLAY_COLOR_THEMES.get(theme)
            if colors is not None:
                apply("chord_overlay_background", colors[0])
                apply("chord_overlay_text", colors[1])
                for refresh in overlay_color_refreshers:
                    refresh()

        color_theme_box.currentIndexChanged.connect(change_color_theme)
        appearance_form.addRow(
            tr(settings, "chord_overlay_color_theme"), color_theme_box
        )
        self._ui_sync_hooks.append(sync_color_theme)

        def color_button(form: QFormLayout, key: str, label_key: str) -> None:
            button = NeuButton(settings[key], settings)

            def refresh_color() -> None:
                color = settings[key]
                button.setText(color)
                button.setToolTip(color)
                button.setStyleSheet(
                    "color: #F7F5FC; background-color: #23202C;"
                    f"border-left: 5px solid {color};"
                )

            def choose_color() -> None:
                selected = QColorDialog.getColor(QColor(settings[key]), self)
                if selected.isValid():
                    color = selected.name()
                    apply("chord_overlay_color_theme", "custom")
                    sync_color_theme()
                    apply(key, color)
                    refresh_color()

            button.clicked.connect(choose_color)
            refresh_color()
            form.addRow(tr(settings, label_key), button)
            overlay_color_refreshers.append(refresh_color)
            self._ui_sync_hooks.append(refresh_color)

        color_button(
            appearance_form, "chord_overlay_background", "chord_overlay_background"
        )
        color_button(appearance_form, "chord_overlay_text", "chord_overlay_text")
        behavior_form = overlay_group("chord_overlay_behavior_group")
        check(
            behavior_form,
            "chord_overlay_always_on_top",
            tr(settings, "chord_overlay_always_on_top"),
        )
        check(
            behavior_form,
            "chord_overlay_position_locked",
            tr(settings, "chord_overlay_position_locked"),
        )

        overlay_position = QWidget()
        overlay_position_row = QHBoxLayout(overlay_position)
        overlay_position_row.setContentsMargins(0, 0, 0, 0)
        overlay_position_row.setSpacing(8)
        overlay_position_hint = QLabel(tr(settings, "chord_overlay_move_hint"))
        overlay_position_hint.setWordWrap(True)
        reset_overlay_position = NeuButton(
            tr(settings, "chord_overlay_reset"), settings
        )
        overlay_position_row.addWidget(overlay_position_hint, 1)
        overlay_position_row.addWidget(reset_overlay_position)
        position_form = overlay_group("chord_overlay_position_group")
        position = getattr(parent, "_chord_overlay", None)
        default_x = position.x() if position is not None else 0
        default_y = position.y() if position is not None else 0

        def position_value(key: str, default: int) -> int:
            value = settings.get(key, OVERLAY_POSITION_UNSET)
            return default if value == OVERLAY_POSITION_UNSET else value

        position_x = QSpinBox()
        position_x.setObjectName("chordOverlayPositionX")
        position_x.setRange(-32767, 32767)
        position_x.setValue(position_value("chord_overlay_x", default_x))
        position_y = QSpinBox()
        position_y.setObjectName("chordOverlayPositionY")
        position_y.setRange(-32767, 32767)
        position_y.setValue(position_value("chord_overlay_y", default_y))

        def sync_position_controls() -> None:
            current = getattr(parent, "_chord_overlay", None)
            x = current.x() if current is not None else position_value(
                "chord_overlay_x", default_x
            )
            y = current.y() if current is not None else position_value(
                "chord_overlay_y", default_y
            )
            position_x.blockSignals(True)
            position_y.blockSignals(True)
            position_x.setValue(x)
            position_y.setValue(y)
            position_x.blockSignals(False)
            position_y.blockSignals(False)

        def apply_position(_value: int) -> None:
            apply("chord_overlay_x", position_x.value())
            apply("chord_overlay_y", position_y.value())
            sync_position_controls()

        position_x.valueChanged.connect(apply_position)
        position_y.valueChanged.connect(apply_position)
        position_form.addRow(tr(settings, "chord_overlay_x"), position_x)
        position_form.addRow(tr(settings, "chord_overlay_y"), position_y)
        position_form.addRow(overlay_position)

        def reset_position() -> None:
            apply("chord_overlay_x", OVERLAY_POSITION_UNSET)
            apply("chord_overlay_y", OVERLAY_POSITION_UNSET)
            sync_position_controls()

        reset_overlay_position.clicked.connect(reset_position)
        self._ui_sync_hooks.append(sync_position_controls)

        io_holder = QWidget()
        io_row = QHBoxLayout(io_holder)
        io_row.setContentsMargins(0, 0, 0, 0)
        io_row.setSpacing(8)
        save_all_btn = NeuButton(tr(settings, "btn_save_all"), settings, icon_kind="save")
        save_all_btn.clicked.connect(lambda: save_all_cb(self))
        load_all_btn = NeuButton(tr(settings, "btn_load_all"), settings)
        load_all_btn.clicked.connect(lambda: load_all_cb(self))
        io_row.addWidget(save_all_btn)
        io_row.addWidget(load_all_btn)
        io_row.addStretch(1)
        ui_tab.addRow(tr(settings, "lbl_all_settings"), io_holder)

        # --- Tab 2: Audio & SoundFonts
        general = page(tr(settings, "tab_audio"), scrollable=True)
        slider(general, "volume", tr(settings, "lbl_volume"), "%")
        slider(general, "velocity", tr(settings, "lbl_velocity"))

        driver_box = GlassComboBox()
        for label, drv_val in sound.audio_drivers():
            driver_box.addItem(label, drv_val)
        cur_drv_idx = driver_box.findData(settings.get("audio_driver", "default"))
        driver_box.setCurrentIndex(max(0, cur_drv_idx))

        audio_dev_box = GlassComboBox()
        audio_dev_box.setMaxVisibleItems(15)

        def fill_audio_devices(target_driver: str | None = None) -> None:
            audio_dev_box.blockSignals(True)
            audio_dev_box.clear()
            audio_dev_box.addItem(tr(settings, "dev_default"), "default")
            drv = target_driver if target_driver is not None else driver_box.currentData()
            for dev_name in sound.audio_devices(drv):
                audio_dev_box.addItem(dev_name, dev_name)
            idx = audio_dev_box.findData(settings.get("audio_device", "default"))
            audio_dev_box.setCurrentIndex(max(0, idx))
            audio_dev_box.blockSignals(False)

        def on_driver_changed() -> None:
            drv = driver_box.currentData() or "default"
            settings["audio_device"] = "default"
            fill_audio_devices(drv)
            apply("audio_driver", drv)

        def on_audio_device_changed() -> None:
            dev = audio_dev_box.currentData() or "default"
            apply("audio_device", dev)

        fill_audio_devices(settings.get("audio_driver", "default"))
        driver_box.currentIndexChanged.connect(lambda _: on_driver_changed())
        audio_dev_box.currentIndexChanged.connect(lambda _: on_audio_device_changed())

        dev_holder = QWidget()
        dev_row = QHBoxLayout(dev_holder)
        dev_row.setContentsMargins(0, 0, 0, 0)
        dev_row.setSpacing(6)
        dev_refresh = NeuButton(tr(settings, "btn_refresh"), settings)
        dev_refresh.clicked.connect(lambda: fill_audio_devices())
        dev_row.addWidget(audio_dev_box, 1)
        dev_row.addWidget(dev_refresh)

        general.addRow(tr(settings, "lbl_audio_driver"), driver_box)
        general.addRow(tr(settings, "lbl_audio_device"), dev_holder)

        engine_box = GlassComboBox()
        engine_modes = (
            (tr(settings, "engine_low_latency"), "low_latency"),
            (tr(settings, "engine_balanced"), "balanced"),
            (tr(settings, "engine_high_quality"), "high_quality"),
        )
        for label, mode in engine_modes:
            engine_box.addItem(label, mode)
        engine_box.setCurrentIndex(max(0, engine_box.findData(settings.get("audio_engine_mode", "balanced"))))
        engine_box.currentIndexChanged.connect(
            lambda _=0: apply("audio_engine_mode", engine_box.currentData() or "balanced")
        )
        general.addRow(tr(settings, "lbl_audio_engine"), engine_box)

        # SoundFont selector + Add/Remove buttons
        sf_holder = QWidget()
        sf_col = QVBoxLayout(sf_holder)
        sf_col.setContentsMargins(0, 0, 0, 0)
        sf_col.setSpacing(6)

        sf_top = QHBoxLayout()
        sf_top.setSpacing(6)
        sf_box = GlassComboBox()
        sf_box.setMaxVisibleItems(15)
        add_sf_btn = NeuButton(tr(settings, "btn_browse"), settings)
        remove_sf_btn = NeuButton(tr(settings, "btn_remove_sf"), settings)

        def _is_inside_soundfonts_dir(p: Path) -> bool:
            try:
                resolved = p.resolve()
                for d in (ROOT / "soundfonts", ROOT / "SoundFonts", BUNDLE / "soundfonts", BUNDLE / "SoundFonts"):
                    if d.is_dir() and resolved.parent == d.resolve():
                        return True
            except OSError:
                pass
            return False

        def fill_soundfonts() -> None:
            sf_box.blockSignals(True)
            sf_box.clear()
            discovered = scan_soundfonts(settings.get("saved_soundfonts", []))
            cur_resolved = ""
            try:
                cur_resolved = str(sound.current_soundfont.resolve()).lower()
            except OSError:
                cur_resolved = str(sound.current_soundfont).lower()

            target_idx = 0
            for idx, p in enumerate(discovered):
                tag = tr(settings, "sf_tag_folder" if _is_inside_soundfonts_dir(p) else "sf_tag_saved")
                sf_box.addItem(f"{p.name}   [{tag}]", str(p))
                try:
                    if str(p.resolve()).lower() == cur_resolved:
                        target_idx = idx
                except OSError:
                    if str(p).lower() == cur_resolved:
                        target_idx = idx
            if not discovered:
                sf_box.addItem(sound.current_soundfont.name, str(sound.current_soundfont))
            sf_box.setCurrentIndex(target_idx)
            sf_box.blockSignals(False)
            _sync_remove_state()

        def _sync_remove_state() -> None:
            raw = sf_box.currentData()
            can_remove = False
            if raw:
                p = Path(raw)
                saved = {str(Path(x)).lower() for x in settings.get("saved_soundfonts", [])}
                can_remove = (str(p).lower() in saved) and not _is_inside_soundfonts_dir(p)
            remove_sf_btn.setEnabled(can_remove)

        def on_sf_selected() -> None:
            raw = sf_box.currentData()
            _sync_remove_state()
            if not raw:
                return
            chosen = Path(raw)
            try:
                if chosen.resolve() == sound.current_soundfont.resolve():
                    return
            except OSError:
                pass
            select_sf_cb(self, chosen)

        fill_soundfonts()
        sf_box.currentIndexChanged.connect(lambda _: on_sf_selected())
        add_sf_btn.clicked.connect(lambda: add_sf_cb(self))
        remove_sf_btn.clicked.connect(
            lambda: remove_sf_cb(self, sf_box.currentData() or "")
        )
        self._ui_sync_hooks.append(fill_soundfonts)

        sf_top.addWidget(sf_box, 1)
        sf_top.addWidget(add_sf_btn)
        sf_top.addWidget(remove_sf_btn)
        sf_col.addLayout(sf_top)

        general.addRow(tr(settings, "lbl_soundfont"), sf_holder)
        check(general, "remember", tr(settings, "chk_remember"))
        check(general, "keep_awake", tr(settings, "chk_keep_awake"))

        restart_audio_btn = NeuButton(tr(settings, "btn_restart_audio"), settings)
        restart_audio_btn.clicked.connect(lambda: sound.restart_audio())
        general.addRow(tr(settings, "lbl_audio_recovery"), restart_audio_btn)

        # --- Tab 3: Effects (all default OFF)
        effects = page(tr(settings, "tab_effects"), scrollable=True)
        eff_hint = QLabel(tr(settings, "eff_hint"))
        eff_hint.setObjectName("muted")
        eff_hint.setWordWrap(True)
        effects.addRow(eff_hint)

        check(effects, "reverb_on", tr(settings, "chk_reverb"))
        slider(effects, "reverb", tr(settings, "lbl_reverb"))
        slider(effects, "reverb_room", tr(settings, "lbl_reverb_room"), "%")
        slider(effects, "reverb_damp", tr(settings, "lbl_reverb_damp"), "%")

        check(effects, "chorus_on", tr(settings, "chk_chorus"))
        slider(effects, "chorus", tr(settings, "lbl_chorus"))
        slider(effects, "chorus_depth", tr(settings, "lbl_chorus_depth"), "%")
        slider(effects, "chorus_speed", tr(settings, "lbl_chorus_speed"), " Hz", scale_div=100.0)

        check(effects, "brightness_on", tr(settings, "chk_brightness"))
        slider(effects, "brightness", tr(settings, "lbl_brightness"))

        check(effects, "resonance_on", tr(settings, "chk_resonance"))
        slider(effects, "resonance", tr(settings, "lbl_resonance"))

        check(effects, "vibrato_on", tr(settings, "chk_vibrato"))
        slider(effects, "vibrato", tr(settings, "lbl_vibrato"))

        check(effects, "detune_on", tr(settings, "chk_detune"))
        slider(effects, "detune", tr(settings, "lbl_detune"))

        check(effects, "envelope_on", tr(settings, "chk_envelope"))
        slider(effects, "attack", tr(settings, "lbl_attack"))
        slider(effects, "release", tr(settings, "lbl_release"))

        check(effects, "pan_on", tr(settings, "chk_pan"))
        slider(effects, "pan", tr(settings, "lbl_pan"))

        # --- Tab 4: Split Keyboard
        mix = page(tr(settings, "tab_mix"))
        check(mix, "split", tr(settings, "chk_split"))
        combo(
            mix,
            "split_note",
            tr(settings, "lbl_split_note"),
            [(f"{NOTE_NAMES[n % 12]}{n // 12 - 1}", n) for n in range(37, 97)],
        )
        instrument(mix, "left", tr(settings, "lbl_left_sound"))

        # --- Tab 5: MIDI
        midi = page(tr(settings, "tab_midi"))
        device = GlassComboBox()

        def fill_devices() -> None:
            device.blockSignals(True)
            device.clear()
            device.addItem(tr(settings, "midi_default"), "default")
            for name in midi_devices():
                device.addItem(name, name)
            device.setCurrentIndex(max(0, device.findData(settings["midi_device"])))
            device.blockSignals(False)

        def reconnect() -> None:
            apply("midi_device", device.currentData())

        fill_devices()
        device.currentIndexChanged.connect(lambda _: reconnect())
        refresh = NeuButton(tr(settings, "btn_rescan"), settings)
        refresh.clicked.connect(lambda: (fill_devices(), reconnect()))
        midi.addRow(tr(settings, "lbl_midi_dev"), device)
        midi.addRow(refresh)

        # --- Tab 6: Favorites & Shortcuts
        fav_tab = page(tr(settings, "tab_fav"), scrollable=True)
        fav_hint = QLabel(tr(settings, "fav_hint"))
        fav_hint.setObjectName("muted")
        fav_hint.setWordWrap(True)
        fav_tab.addRow(fav_hint)

        preset_names = {(b, p): n for b, p, n in sound.presets}
        fav_buttons: list[ShortcutCaptureButton] = []

        def sync_shortcut_buttons() -> None:
            sc_list = settings["favorite_shortcuts"]
            for i, btn in enumerate(fav_buttons):
                btn.set_shortcut(sc_list[i] if i < len(sc_list) else "")
            prev_btn.set_shortcut(settings.get("favorite_prev_shortcut", ""))
            next_btn.set_shortcut(settings.get("favorite_next_shortcut", ""))

        def assign_slot_shortcut(slot: int, seq: str) -> None:
            sc_list = list(settings["favorite_shortcuts"])
            if seq:
                for i in range(len(sc_list)):
                    if i != slot and sc_list[i] == seq:
                        sc_list[i] = ""
                if settings.get("favorite_prev_shortcut") == seq:
                    apply("favorite_prev_shortcut", "")
                if settings.get("favorite_next_shortcut") == seq:
                    apply("favorite_next_shortcut", "")
            sc_list[slot] = seq
            apply("favorite_shortcuts", sc_list)
            sync_shortcut_buttons()

        def assign_step_shortcut(key: str, other_key: str, seq: str) -> None:
            if seq:
                sc_list = list(settings["favorite_shortcuts"])
                changed = False
                for i in range(len(sc_list)):
                    if sc_list[i] == seq:
                        sc_list[i] = ""
                        changed = True
                if changed:
                    apply("favorite_shortcuts", sc_list)
                if settings.get(other_key) == seq:
                    apply(other_key, "")
            apply(key, seq)
            sync_shortcut_buttons()

        favorites = settings.get("favorites", [])
        for slot in range(MAX_FAVORITE_SLOTS):
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            cur_seq = (
                settings["favorite_shortcuts"][slot]
                if slot < len(settings["favorite_shortcuts"])
                else ""
            )
            sc_btn = ShortcutCaptureButton(cur_seq, settings)
            sc_btn.shortcut_changed.connect(
                lambda seq, s=slot: assign_slot_shortcut(s, seq)
            )
            clr_btn = NeuButton(tr(settings, "btn_clear"), settings)
            clr_btn.clicked.connect(lambda _=False, s=slot: assign_slot_shortcut(s, ""))
            row.addWidget(sc_btn, 1)
            row.addWidget(clr_btn)
            fav_buttons.append(sc_btn)
            if slot < len(favorites):
                fb, fp = favorites[slot]
                inst_name = preset_names.get((fb, fp), f"{fb}:{fp}")
                row_label = tr(settings, "fav_slot", slot=slot + 1, name=inst_name)
            else:
                row_label = tr(
                    settings, "fav_slot", slot=slot + 1, name=tr(settings, "fav_empty")
                )
            fav_tab.addRow(row_label, holder)

        prev_holder = QWidget()
        pr_row = QHBoxLayout(prev_holder)
        pr_row.setContentsMargins(0, 0, 0, 0)
        pr_row.setSpacing(6)
        prev_btn = ShortcutCaptureButton(settings.get("favorite_prev_shortcut", ""), settings)
        prev_btn.shortcut_changed.connect(
            lambda seq: assign_step_shortcut("favorite_prev_shortcut", "favorite_next_shortcut", seq)
        )
        prev_clr = NeuButton(tr(settings, "btn_clear"), settings)
        prev_clr.clicked.connect(
            lambda _=False: assign_step_shortcut("favorite_prev_shortcut", "favorite_next_shortcut", "")
        )
        pr_row.addWidget(prev_btn, 1)
        pr_row.addWidget(prev_clr)
        fav_tab.addRow(tr(settings, "lbl_prev_fav"), prev_holder)

        next_holder = QWidget()
        nx_row = QHBoxLayout(next_holder)
        nx_row.setContentsMargins(0, 0, 0, 0)
        nx_row.setSpacing(6)
        next_btn = ShortcutCaptureButton(settings.get("favorite_next_shortcut", ""), settings)
        next_btn.shortcut_changed.connect(
            lambda seq: assign_step_shortcut("favorite_next_shortcut", "favorite_prev_shortcut", seq)
        )
        next_clr = NeuButton(tr(settings, "btn_clear"), settings)
        next_clr.clicked.connect(
            lambda _=False: assign_step_shortcut("favorite_next_shortcut", "favorite_prev_shortcut", "")
        )
        nx_row.addWidget(next_btn, 1)
        nx_row.addWidget(next_clr)
        fav_tab.addRow(tr(settings, "lbl_next_fav"), next_holder)

        def reset_fav_shortcuts() -> None:
            apply("favorite_shortcuts", list(DEFAULTS["favorite_shortcuts"]))
            apply("favorite_prev_shortcut", "")
            apply("favorite_next_shortcut", "")
            sync_shortcut_buttons()

        reset_btn = NeuButton(tr(settings, "btn_reset_fav"), settings)
        reset_btn.clicked.connect(reset_fav_shortcuts)
        fav_tab.addRow("", reset_btn)

        po_tip = QLabel(tr(settings, "fav_po_tip"))
        po_tip.setObjectName("muted")
        po_tip.setWordWrap(True)
        fav_tab.addRow(po_tip)

        # --- Tab 7: Beta Lab (moved from main UI into Settings)
        beta_widget = QWidget()
        beta_col = QVBoxLayout(beta_widget)
        beta_col.setContentsMargins(18, 18, 18, 18)
        beta_col.setSpacing(14)

        beta_card = QFrame()
        beta_card.setObjectName("card")
        bc_col = QVBoxLayout(beta_card)
        bc_col.setContentsMargins(18, 16, 18, 16)
        bc_col.setSpacing(10)

        beta_tag = QLabel("EXPERIMENTAL WORKSPACE")
        beta_tag.setObjectName("eyebrow")
        bc_col.addWidget(beta_tag)

        beta_title = QLabel(tr(settings, "beta_btn"))
        bt_font = QFont(beta_title.font())
        bt_font.setPointSize(14)
        bt_font.setBold(True)
        beta_title.setFont(bt_font)
        bc_col.addWidget(beta_title)

        beta_desc = QLabel(tr(settings, "beta_tab_desc"))
        beta_desc.setObjectName("muted")
        beta_desc.setWordWrap(True)
        bc_col.addWidget(beta_desc)

        open_beta_btn = NeuButton(
            tr(settings, "btn_open_beta"), settings, icon_kind="beta"
        )
        open_beta_btn.clicked.connect(lambda: open_beta_cb(self))
        bc_col.addWidget(open_beta_btn, 0, Qt.AlignLeft)

        beta_col.addWidget(beta_card)
        beta_col.addStretch(1)
        self._tab_inners.append(beta_widget)
        tabs.addTab(beta_widget, tr(settings, "tab_beta"))

        # --- Tab 8 (LAST TAB): About + Developer GitHub + Manual Updates + First Launch Guide
        about_widget = QWidget()
        about_col = QVBoxLayout(about_widget)
        about_col.setContentsMargins(18, 16, 18, 16)
        about_col.setSpacing(12)

        about_card = QFrame()
        about_card.setObjectName("card")
        ac_col = QVBoxLayout(about_card)
        ac_col.setContentsMargins(18, 15, 18, 15)
        ac_col.setSpacing(8)

        ab_brand = QLabel("Pinkiano")
        ab_brand.setObjectName("brand")
        ac_col.addWidget(ab_brand)

        ab_ver = QLabel(f"{tr(settings, 'about_version')}: v{APP_VERSION}")
        ab_ver.setObjectName("eyebrow")
        ac_col.addWidget(ab_ver)

        ab_desc = QLabel(tr(settings, "about_desc"))
        ab_desc.setWordWrap(True)
        ab_desc.setObjectName("muted")
        ac_col.addWidget(ab_desc)

        gh_row = QHBoxLayout()
        gh_row.setSpacing(10)
        gh_lbl = QLabel(f"{tr(settings, 'about_author')}: {AUTHOR_GITHUB_URL}")
        gh_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gh_btn = NeuButton(tr(settings, "about_open_github"), settings)
        gh_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(AUTHOR_GITHUB_URL))
        )
        gh_row.addWidget(gh_lbl, 1)
        gh_row.addWidget(gh_btn)
        ac_col.addLayout(gh_row)

        guide_btn = NeuButton(tr(settings, "about_show_guide"), settings)
        guide_btn.clicked.connect(lambda: show_guide_cb(self))
        ac_col.addWidget(guide_btn, 0, Qt.AlignLeft)

        about_col.addWidget(about_card)

        upd_card = QFrame()
        upd_card.setObjectName("card")
        uc_col = QVBoxLayout(upd_card)
        uc_col.setContentsMargins(18, 14, 18, 14)
        uc_col.setSpacing(8)

        uc_title = QLabel(tr(settings, "about_updates"))
        uc_title.setObjectName("eyebrow")
        uc_col.addWidget(uc_title)

        upd_status = QLabel("")
        upd_status.setObjectName("muted")
        upd_status.setWordWrap(True)
        upd_status.hide()
        uc_col.addWidget(upd_status)

        upd_btns = QHBoxLayout()
        upd_btns.setSpacing(8)
        check_upd_btn = NeuButton(tr(settings, "btn_check_updates"), settings)
        upd_action_btn = NeuButton("", settings)
        skip_upd_btn = NeuButton(tr(settings, "upd_skip_version"), settings)
        notes_btn = NeuButton(tr(settings, "upd_view_notes"), settings)
        upd_action_btn.hide()
        skip_upd_btn.hide()
        notes_btn.hide()
        upd_btns.addWidget(check_upd_btn)
        upd_btns.addWidget(upd_action_btn)
        upd_btns.addWidget(skip_upd_btn)
        upd_btns.addWidget(notes_btn)
        upd_btns.addStretch(1)
        uc_col.addLayout(upd_btns)

        self._update_bridge = _UpdateBridge(self)
        self._latest_release: ReleaseInfo | None = None
        self._update_cancel_event: threading.Event | None = None
        self._update_progress_dialog: QProgressDialog | None = None

        def _cancel_update_on_close(_result: int) -> None:
            if self._update_cancel_event is not None:
                self._update_cancel_event.set()

        self.finished.connect(_cancel_update_on_close)

        def _on_check_clicked() -> None:
            check_upd_btn.setEnabled(False)
            upd_action_btn.hide()
            skip_upd_btn.hide()
            notes_btn.hide()
            upd_status.setText(tr(settings, "upd_checking"))
            upd_status.show()

            def worker() -> None:
                try:
                    info = fetch_latest_release()
                    self._update_bridge.checked.emit(info)
                except Exception as exc:
                    self._update_bridge.check_failed.emit(str(exc))

            threading.Thread(target=worker, daemon=True).start()

        def _on_checked(info: ReleaseInfo) -> None:
            check_upd_btn.setEnabled(True)
            self._latest_release = info
            if is_newer_version(info.version, APP_VERSION):
                if settings.get("update_skipped_version") == info.version:
                    upd_status.setText(
                        tr(settings, "upd_skipped", version=info.version)
                    )
                    upd_action_btn.hide()
                    skip_upd_btn.hide()
                    notes_btn.hide()
                    self._fit_to_content()
                    return
                upd_status.setText(
                    tr(
                        settings,
                        "upd_available",
                        latest=info.version,
                        current=APP_VERSION,
                    )
                )
                is_frozen = bool(getattr(sys, "frozen", False))
                upd_action_btn.setText(
                    tr(
                        settings,
                        "upd_btn_download"
                        if (is_frozen and info.asset_url)
                        else "upd_btn_open_release",
                    )
                )
                upd_action_btn.show()
                skip_upd_btn.show()
                notes_btn.setVisible(bool(info.notes))
            else:
                upd_status.setText(tr(settings, "upd_up_to_date", version=APP_VERSION))
                upd_action_btn.hide()
                skip_upd_btn.hide()
                notes_btn.hide()
            self._fit_to_content()

        def _on_check_failed(detail: str) -> None:
            check_upd_btn.setEnabled(True)
            upd_action_btn.hide()
            skip_upd_btn.hide()
            notes_btn.hide()
            upd_status.setText(tr(settings, "upd_error", detail=detail))
            upd_status.show()
            self._fit_to_content()

        def _on_action_clicked() -> None:
            info = self._latest_release
            if info is None:
                return
            is_frozen = bool(getattr(sys, "frozen", False))
            if not (is_frozen and info.asset_url):
                QDesktopServices.openUrl(QUrl(info.html_url))
                return
            upd_action_btn.setEnabled(False)
            check_upd_btn.setEnabled(False)
            upd_status.setText(tr(settings, "upd_downloading", pct=0))
            self._update_cancel_event = threading.Event()
            progress_dialog = QProgressDialog(
                tr(settings, "upd_downloading", pct=0),
                tr(settings, "cancel"),
                0,
                100,
                self,
            )
            progress_dialog.setWindowTitle(tr(settings, "about_updates"))
            progress_dialog.setWindowModality(Qt.NonModal)
            progress_dialog.setAutoClose(False)
            progress_dialog.setAutoReset(False)
            progress_dialog.canceled.connect(self._update_cancel_event.set)
            progress_dialog.show()
            self._update_progress_dialog = progress_dialog

            def dl_worker() -> None:
                try:
                    asset_name = Path(info.asset_name).name
                    dest = Path(tempfile.gettempdir()) / (
                        f"pinkiano-update-{info.version}-{asset_name}"
                    )
                    download_release_asset(
                        info.asset_url,
                        dest,
                        on_progress=lambda p: self._update_bridge.download_progress.emit(p),
                        cancel_event=self._update_cancel_event,
                        expected_sha256=info.asset_sha256,
                    )
                    if self._update_cancel_event.is_set():
                        dest.unlink(missing_ok=True)
                        raise UpdateCancelled("Update download cancelled.")
                    self._update_bridge.download_done.emit(str(dest))
                except UpdateCancelled:
                    self._update_bridge.download_cancelled.emit()
                except Exception as exc:
                    self._update_bridge.download_failed.emit(str(exc))

            threading.Thread(target=dl_worker, daemon=True).start()

        def _on_dl_done(path_str: str) -> None:
            if self._update_progress_dialog is not None:
                self._update_progress_dialog.close()
                self._update_progress_dialog = None
            new_exe = Path(path_str)
            if (
                self._update_cancel_event is not None
                and self._update_cancel_event.is_set()
            ):
                new_exe.unlink(missing_ok=True)
                _on_dl_cancelled()
                return
            info = self._latest_release
            if info is None:
                check_upd_btn.setEnabled(True)
                upd_action_btn.setEnabled(True)
                upd_status.setText(
                    tr(settings, "upd_error", detail="The selected release is no longer available.")
                )
                return
            answer = QMessageBox.question(
                self,
                "Pinkiano",
                tr(settings, "upd_install_question", version=info.version),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                new_exe.unlink(missing_ok=True)
                check_upd_btn.setEnabled(True)
                upd_action_btn.setEnabled(True)
                upd_status.setText(tr(settings, "upd_cancelled"))
                return
            try:
                scheduled = schedule_exe_replacement(
                    new_exe, info.version, info.asset_sha256
                )
            except (OSError, ValueError) as exc:
                check_upd_btn.setEnabled(True)
                upd_action_btn.setEnabled(True)
                upd_status.setText(tr(settings, "upd_error", detail=str(exc)))
                return
            if not scheduled:
                check_upd_btn.setEnabled(True)
                upd_action_btn.setEnabled(True)
                upd_status.setText(
                    tr(
                        settings,
                        "upd_error",
                        detail="Automatic installation is available only in packaged Windows builds.",
                    )
                )
                return
            QMessageBox.information(self, "Pinkiano", tr(settings, "upd_ready_restart"))
            app = QApplication.instance()
            if app is not None:
                app.quit()

        def _on_dl_failed(detail: str) -> None:
            if self._update_progress_dialog is not None:
                self._update_progress_dialog.close()
                self._update_progress_dialog = None
            check_upd_btn.setEnabled(True)
            upd_action_btn.setEnabled(True)
            upd_status.setText(tr(settings, "upd_error", detail=detail))
            self._fit_to_content()

        def _on_dl_cancelled() -> None:
            if self._update_progress_dialog is not None:
                self._update_progress_dialog.close()
                self._update_progress_dialog = None
            check_upd_btn.setEnabled(True)
            upd_action_btn.setEnabled(True)
            upd_status.setText(tr(settings, "upd_cancelled"))
            self._fit_to_content()

        def _show_release_notes() -> None:
            info = self._latest_release
            if info is None or not info.notes:
                return
            message = QMessageBox(self)
            message.setWindowTitle(
                tr(settings, "upd_release_notes_title", version=info.version)
            )
            message.setTextFormat(Qt.PlainText)
            message.setText(info.notes)
            message.setStandardButtons(QMessageBox.Ok)
            message.exec()

        def _skip_release() -> None:
            info = self._latest_release
            if info is None:
                return
            apply("update_skipped_version", info.version)
            upd_status.setText(tr(settings, "upd_skipped", version=info.version))
            upd_action_btn.hide()
            skip_upd_btn.hide()
            notes_btn.hide()
            self._fit_to_content()

        self._update_bridge.checked.connect(_on_checked)
        self._update_bridge.check_failed.connect(_on_check_failed)
        def _on_download_progress(pct: int) -> None:
            upd_status.setText(tr(settings, "upd_downloading", pct=pct))
            if self._update_progress_dialog is not None:
                self._update_progress_dialog.setValue(pct)
                self._update_progress_dialog.setLabelText(
                    tr(settings, "upd_downloading", pct=pct)
                )

        self._update_bridge.download_progress.connect(_on_download_progress)
        self._update_bridge.download_done.connect(_on_dl_done)
        self._update_bridge.download_failed.connect(_on_dl_failed)
        self._update_bridge.download_cancelled.connect(_on_dl_cancelled)
        check_upd_btn.clicked.connect(_on_check_clicked)
        upd_action_btn.clicked.connect(_on_action_clicked)
        skip_upd_btn.clicked.connect(_skip_release)
        notes_btn.clicked.connect(_show_release_notes)

        about_col.addWidget(upd_card)
        about_col.addStretch(1)
        self._tab_inners.append(about_widget)
        tabs.addTab(about_widget, tr(settings, "tab_about"))

        close = NeuButton(tr(settings, "btn_close"), settings)
        close.clicked.connect(self.reject)
        self._close_btn = close
        outer.addWidget(close, 0, Qt.AlignRight)

        tabs.currentChanged.connect(lambda idx: self._fit_to_content(idx))
        self._fit_to_content(0)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._initial_sized:
            self._initial_sized = True
            self._fit_to_content()

    def _fit_to_content(self, tab_index: int | None = None) -> None:
        """Size SettingsDialog tightly to active tab content while fitting within screen bounds."""
        idx = self._tabs.currentIndex() if tab_index is None else tab_index
        if idx < 0 or idx >= len(self._tab_inners):
            return

        avail_w, avail_h = 1280, 760
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            if geo is not None and geo.width() > 200 and geo.height() > 200:
                avail_w, avail_h = geo.width(), geo.height()

        max_w = max(560, int(avail_w * 0.88))
        max_h = max(420, int(avail_h * 0.88))

        max_inner_w = 0
        for inner in self._tab_inners:
            inner.ensurePolished()
            if inner.layout() is not None:
                inner.layout().activate()
            sz = inner.sizeHint()
            if sz is not None:
                max_inner_w = max(max_inner_w, sz.width())

        tab_bar = self._tabs.tabBar()
        tab_bar_sz = tab_bar.sizeHint() if tab_bar is not None else None
        tab_bar_w = tab_bar_sz.width() + 24 if tab_bar_sz is not None else 0
        tab_bar_h = max(36, tab_bar_sz.height() if tab_bar_sz is not None else 38)

        active_inner = self._tab_inners[idx]
        active_sz = active_inner.sizeHint()
        active_h = active_sz.height() if active_sz is not None else 320

        close_sz = self._close_btn.sizeHint() if hasattr(self, "_close_btn") else None
        close_h = close_sz.height() if close_sz is not None else 36

        # 36px horizontal margins + 16px tab-pane border; vertical chrome = margins + gaps + tabBar + close
        target_w = min(max_w, max(540, max_inner_w + 52, min(max_w, tab_bar_w + 48)))
        chrome_h = 18 + 16 + 14 + tab_bar_h + close_h + 18
        target_h = min(max_h, max(260, active_h + chrome_h))

        self.resize(target_w, target_h)

    def sync_ui_fields(self) -> None:
        for hook in self._ui_sync_hooks:
            hook()

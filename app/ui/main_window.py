"""Compatibility loader for the restored MainWindow implementation."""
import ctypes
import marshal
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QAction, QPaintEvent
from PySide6.QtWidgets import (
    QDialog,
    QMessageBox,
    QMenu,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from app.core.i18n import THEMES, tr
from app.core.settings import save_settings
from app.core.windows_startup import configure_windows_startup
from app.ui.chord_overlay import ChordOverlay
from app.ui.theme import paint_glass_background
from app.ui.widgets import NeuButton


class _SecondaryWindow(QDialog):
    def __init__(self, parent, settings: dict) -> None:
        super().__init__(parent, Qt.Window)
        self.settings = settings
        self.setWindowModality(Qt.NonModal)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, False)

    def paintEvent(self, _event: QPaintEvent) -> None:
        paint_glass_background(self, self.settings)


_COMPILED_MAIN_WINDOW = Path(__file__).with_name("main_window.compiled")
if not _COMPILED_MAIN_WINDOW.is_file():
    raise ImportError("Missing restored MainWindow bytecode")
with _COMPILED_MAIN_WINDOW.open("rb") as _compiled:
    exec(marshal.load(_compiled), globals(), globals())


_RestoredMainWindow = MainWindow


class MainWindow(_RestoredMainWindow):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._in_tray = False
        self._chord_overlay = ChordOverlay(self.settings)
        self._chord_overlay.position_changed.connect(
            self._save_chord_overlay_position
        )
        self.piano.notes_changed.connect(self._chord_overlay.set_notes)
        self._tray_exit_requested = False
        self._display_power_state = None
        self._audio_recovery_timer = QTimer(self)
        self._audio_recovery_timer.setSingleShot(True)
        self._audio_recovery_timer.timeout.connect(self._restore_audio_after_wake)
        self._audio_retry_timer = QTimer(self)
        self._audio_retry_timer.setInterval(15000)
        self._audio_retry_timer.timeout.connect(self._monitor_preferred_audio)
        if (
            sys.platform == "win32"
            and self.settings.get("audio_device", "default") != "default"
        ):
            self._audio_retry_timer.start()
        if sys.platform == "win32" and QSystemTrayIcon.isSystemTrayAvailable():
            self._create_system_tray()
        self._connect_layer_button()
        self._apply_control_geometry()

    def _create_system_tray(self) -> None:
        self._tray_icon = QSystemTrayIcon(self.windowIcon(), self)
        self._tray_icon.setToolTip("Pinkiano")
        menu = QMenu(self)
        self._tray_restore_action = QAction("", menu)
        self._tray_restore_action.triggered.connect(self._restore_from_tray)
        self._tray_exit_action = QAction("", menu)
        self._tray_exit_action.triggered.connect(self._exit_from_tray)
        menu.addAction(self._tray_restore_action)
        menu.addSeparator()
        menu.addAction(self._tray_exit_action)
        self._tray_icon.setContextMenu(menu)
        self._tray_icon.activated.connect(self._on_tray_activated)
        self._refresh_tray_labels()
        if self.settings.get("minimize_to_tray", False):
            self._tray_icon.show()

    def _refresh_tray_labels(self) -> None:
        if hasattr(self, "_tray_restore_action"):
            self._tray_restore_action.setText(tr(self.settings, "tray_restore"))
            self._tray_exit_action.setText(tr(self.settings, "tray_exit"))

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self._restore_from_tray()

    def _restore_from_tray(self, *_args) -> None:
        self._in_tray = False
        if hasattr(self, "_chord_overlay"):
            self._chord_overlay.set_tray_mode(False)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _exit_from_tray(self, *_args) -> None:
        self._tray_exit_requested = True
        self.close()

    def _hide_to_tray(self) -> bool:
        if (
            sys.platform != "win32"
            or not self.settings.get("minimize_to_tray", False)
            or not hasattr(self, "_tray_icon")
            or not QSystemTrayIcon.isSystemTrayAvailable()
        ):
            return False
        self.hide()
        self._tray_icon.show()
        self._in_tray = True
        if hasattr(self, "_chord_overlay"):
            self._chord_overlay.set_tray_mode(True)
        return True

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if (
            event.type() == QEvent.WindowStateChange
            and self.isMinimized()
            and self._hide_to_tray()
        ):
            event.accept()

    def closeEvent(self, event) -> None:
        if not self._tray_exit_requested and self._hide_to_tray():
            event.ignore()
            return
        if hasattr(self, "_tray_icon"):
            self._tray_icon.hide()
        super().closeEvent(event)
        if event.isAccepted() and hasattr(self, "_chord_overlay"):
            self._in_tray = False
            self._chord_overlay.set_tray_mode(False)
            self._chord_overlay.close()

    def apply(self, key, value) -> None:
        if key == "start_with_windows" and sys.platform == "win32":
            try:
                configure_windows_startup(bool(value))
            except OSError as exc:
                QMessageBox.warning(
                    self,
                    "Pinkiano",
                    f"Could not update the Windows startup setting: {exc}",
                )
                return
        super().apply(key, value)
        if (
            (key.startswith("chord_overlay_") or key == "language")
            and hasattr(self, "_chord_overlay")
        ):
            self._chord_overlay.update_settings()
        if key == "minimize_to_tray":
            if bool(value) and sys.platform == "win32":
                if (
                    not hasattr(self, "_tray_icon")
                    and QSystemTrayIcon.isSystemTrayAvailable()
                ):
                    self._create_system_tray()
                elif hasattr(self, "_tray_icon"):
                    self._tray_icon.show()
            elif hasattr(self, "_tray_icon"):
                self._tray_icon.hide()
        if key in ("audio_driver", "audio_device") and sys.platform == "win32":
            if self.settings.get("audio_device", "default") != "default":
                self._audio_retry_timer.start()
            else:
                self._audio_retry_timer.stop()
        if key == "language":
            self._refresh_tray_labels()

    def _save_chord_overlay_position(self, x: int, y: int) -> None:
        self.settings["chord_overlay_x"] = x
        self.settings["chord_overlay_y"] = y
        save_settings(self.settings)

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32":
            try:
                class _Point(ctypes.Structure):
                    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

                class _Message(ctypes.Structure):
                    _fields_ = [
                        ("hwnd", ctypes.c_void_p),
                        ("message", ctypes.c_uint),
                        ("wParam", ctypes.c_size_t),
                        ("lParam", ctypes.c_ssize_t),
                        ("time", ctypes.c_uint),
                        ("pt", _Point),
                    ]

                native_message = _Message.from_address(int(message))
                if native_message.message == 0x0218:
                    if native_message.wParam in (7, 18):
                        self._schedule_audio_recovery(1000)
                    elif native_message.wParam == 0x8013:
                        self._handle_display_power_change(native_message.lParam)
                elif (
                    native_message.message == 0x0219
                    and native_message.wParam in (0x0007, 0x8000, 0x8004)
                    and self.settings.get("audio_device", "default") != "default"
                ):
                    QTimer.singleShot(1000, self._monitor_preferred_audio)
            except (TypeError, ValueError, OSError):
                pass
        return QWidget.nativeEvent(self, event_type, message)

    def _handle_display_power_change(self, pointer: int) -> None:
        class _Guid(ctypes.Structure):
            _fields_ = [
                ("data1", ctypes.c_uint32),
                ("data2", ctypes.c_uint16),
                ("data3", ctypes.c_uint16),
                ("data4", ctypes.c_ubyte * 8),
            ]

        class _PowerSetting(ctypes.Structure):
            _fields_ = [("guid", _Guid), ("data_length", ctypes.c_uint32)]

        setting = _PowerSetting.from_address(pointer)
        guid = setting.guid
        if (
            guid.data1 != 0x6FE69556
            or guid.data2 != 0x704A
            or guid.data3 != 0x47A0
            or bytes(guid.data4)
            != bytes((0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F, 0xDA, 0x47))
            or setting.data_length < 4
        ):
            return
        state = ctypes.c_uint32.from_address(
            pointer + ctypes.sizeof(_PowerSetting)
        ).value
        previous = self._display_power_state
        self._display_power_state = state
        if state != 0 and previous == 0:
            self._schedule_audio_recovery(1000)

    def _schedule_audio_recovery(self, delay_ms: int) -> None:
        self._audio_recovery_timer.start(delay_ms)

    def _restore_audio_after_wake(self) -> None:
        sound = self.sound
        if not sound.ready:
            return
        if (
            self.settings.get("audio_device", "default") != "default"
            and sound.audio_preference_active()
            and sound.audio_output_running()
        ):
            return
        if not self._preferred_audio_available():
            sound.restart_audio(strict=False)
            self._schedule_audio_retry()
            return
        sound.restart_audio(strict=True)
        if not sound.audio_preference_active() or not sound.audio_output_running():
            self._schedule_audio_retry()

    def _preferred_audio_available(self) -> bool:
        driver = self.settings.get("audio_driver", "default")
        device = self.settings.get("audio_device", "default")
        if driver != "default":
            available_drivers = {value for _, value in self.sound.audio_drivers()}
            if driver not in available_drivers:
                return False
            return device == "default" or device in self.sound.audio_devices(driver)
        if device == "default":
            return True
        return any(
            device in self.sound.audio_devices(candidate)
            for _, candidate in self.sound.audio_drivers()
            if candidate != "default"
        )

    def _schedule_audio_retry(self) -> None:
        self._audio_retry_timer.start(15000)

    def _monitor_preferred_audio(self) -> None:
        if not self.sound.ready:
            return
        if not self._preferred_audio_available():
            if (
                self.sound.audio_preference_active()
                or not self.sound.audio_output_running()
            ):
                self.sound.restart_audio(strict=False)
            return
        if (
            not self.sound.audio_preference_active()
            or not self.sound.audio_output_running()
        ):
            self.sound.restart_audio(strict=True)
        if (
            not self.sound.audio_preference_active()
            or not self.sound.audio_output_running()
        ):
            self._schedule_audio_retry()

    def toggle_theory_mode(self, _on: bool | None = None) -> None:
        self._open_music_theory()

    def apply_style(self) -> None:
        super().apply_style()
        for dialog_name, view_name in (
            ("_music_finder_dialog", "_music_finder_view"),
            ("_music_theory_dialog", "_music_theory_view"),
        ):
            dialog = getattr(self, dialog_name, None)
            if dialog is None:
                continue
            dialog.setStyleSheet(self.styleSheet())
            view = getattr(self, view_name, None)
            if view is not None:
                refresh = getattr(view, "apply_theme", None) or getattr(
                    view, "refresh_theme", None
                )
                if refresh is not None:
                    refresh()

    def rebuild_ui(self) -> None:
        super().rebuild_ui()
        self._connect_layer_button()
        self._apply_control_geometry()

    def moveEvent(self, event) -> None:
        self._pause_gradient_during_motion()
        super().moveEvent(event)

    def resizeEvent(self, event) -> None:
        self._pause_gradient_during_motion()
        super().resizeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        timer = getattr(self, "_motion_resume_timer", None)
        if (
            timer is not None
            and timer.isActive()
            and isinstance(getattr(self, "settings", None), dict)
            and self.settings.get("gradient_animation", True)
        ):
            static_settings = dict(self.settings, gradient_animation=False)
            paint_glass_background(self, static_settings)
            return
        super().paintEvent(event)

    def _pause_gradient_during_motion(self) -> None:
        if (
            not isinstance(getattr(self, "settings", None), dict)
            or not self.settings.get("gradient_animation", True)
        ):
            return
        gradient_timer = getattr(self, "_grad_timer", None)
        if gradient_timer is None:
            return
        gradient_timer.stop()
        timer = getattr(self, "_motion_resume_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._resume_gradient_after_motion)
            self._motion_resume_timer = timer
        timer.start(140)

    def _resume_gradient_after_motion(self) -> None:
        if self.isVisible() and self.settings.get("gradient_animation", True):
            self.set_gradient_animation(True)

    def _fit_after_layer_toggle(self, _checked: bool) -> None:
        QTimer.singleShot(0, self._fit_window_to_contents)

    def _connect_layer_button(self) -> None:
        button = getattr(self, "layer_button", None)
        if button is None or getattr(self, "_connected_layer_button", None) is button:
            return
        button.toggled.connect(self._fit_after_layer_toggle)
        self._connected_layer_button = button

    def _apply_control_geometry(self) -> None:
        self._ensure_music_finder_button()
        if not hasattr(self, "box"):
            return

        sidebar = self.settings.get("ui_layout") == "sidebar"
        instrument_max = 200 if sidebar else 420
        layer_max = 200 if sidebar else 360
        instrument_min = 120 if sidebar else 180
        layer_min = 120 if sidebar else 150

        for combo, minimum, maximum in (
            (self.box, instrument_min, instrument_max),
            (self.layer_box, layer_min, layer_max),
        ):
            combo.setMinimumWidth(minimum)
            combo.setMaximumWidth(maximum)
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.volume_slider.setObjectName("masterVolumeSlider")
        self.volume_slider.setMinimumWidth(120 if sidebar else 170)
        self.volume_slider.setMaximumWidth(230 if sidebar else 280)
        self.volume_slider.setFixedHeight(30)
        self.volume_slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.layer_volume_slider.setMinimumWidth(110 if sidebar else 150)
        self.layer_volume_slider.setMaximumWidth(230 if sidebar else 280)
        self.layer_volume_slider.setFixedHeight(30)
        self.layer_volume_slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.volume_slider.style().unpolish(self.volume_slider)
        self.volume_slider.style().polish(self.volume_slider)
        self.volume_slider.update()

    def _ensure_music_finder_button(self) -> None:
        if not isinstance(getattr(self, "settings", None), dict):
            return

        button = getattr(self, "music_finder_button", None)
        if button is None:
            button = NeuButton(tr(self.settings, "music_finder_btn"), self.settings)
            button.setToolTip(tr(self.settings, "music_finder_tip"))
            button.clicked.connect(self._open_music_finder)
            self.music_finder_button = button
            self._persistent_widgets = [*self._persistent_widgets, button]
            self._non_piano_widgets = [*self._non_piano_widgets, button]
        else:
            button.setText(tr(self.settings, "music_finder_btn"))
            button.setToolTip(tr(self.settings, "music_finder_tip"))

        theory_button = getattr(self, "theory_button", None)
        if theory_button is None:
            button.hide()
            return

        layout = theory_button.parentWidget().layout()
        if layout is None:
            button.hide()
            return

        index = layout.indexOf(theory_button)
        if index < 0:
            button.hide()
            return

        if layout.indexOf(button) < 0:
            layout.insertWidget(index + 1, button)
        button.show()

    def _open_music_finder(self) -> None:
        if not hasattr(self, "_music_finder_dialog"):
            try:
                from app.music_finder import MusicFinder
            except ImportError as exc:
                QMessageBox.warning(self, "Pinkiano", str(exc))
                return

            dialog = _SecondaryWindow(self, self.settings)
            dialog.setWindowTitle(tr(self.settings, "music_finder_btn"))
            dialog.setMinimumSize(550, 550)
            dialog.setStyleSheet(self.styleSheet())
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(0, 0, 0, 0)
            music_finder = MusicFinder(dialog, self.settings)
            music_finder.scale_requested.connect(self.piano.set_scale_highlight)
            music_finder.scale_cleared.connect(self.piano.clear_scale_highlight)
            layout.addWidget(music_finder)
            self._music_finder_view = music_finder
            self._music_finder_dialog = dialog

        self._music_finder_dialog.show()
        self._music_finder_dialog.raise_()
        self._music_finder_dialog.activateWindow()

    def _open_music_theory(self) -> None:
        if not hasattr(self, "_music_theory_dialog"):
            try:
                from app.theory.ui import MusicTheoryView
            except ImportError as exc:
                QMessageBox.warning(
                    self,
                    "Pinkiano",
                    tr(self.settings, "err_theory_load", detail=str(exc)),
                )
                return

            dialog = _SecondaryWindow(self, self.settings)
            dialog.setWindowTitle(tr(self.settings, "win_title_theory"))
            dialog.setMinimumSize(820, 560)
            dialog.resize(1080, 720)
            dialog.setStyleSheet(self.styleSheet())
            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(14, 14, 14, 14)
            layout.setSpacing(0)
            theory_view = MusicTheoryView(
                settings=self.settings,
                themes=THEMES,
                on_back=dialog.close,
                on_highlight_notes=self.piano.set_theory_highlight,
                on_play_example=self._play_theory_example,
                on_play_single_note=self._play_theory_note,
                on_stop_playback=self.piano.stop_preview,
            )
            layout.addWidget(theory_view)
            dialog.finished.connect(self._on_music_theory_closed)
            self._music_theory_dialog = dialog
            self._music_theory_view = theory_view

        self._music_theory_dialog.show()
        self._music_theory_dialog.raise_()
        self._music_theory_dialog.activateWindow()

    def _play_theory_example(self, example) -> None:
        self.piano.preview_notes(
            example.notes,
            mode=example.playback_mode,
            durations_ms=example.durations_ms,
        )

    def _play_theory_note(self, note: int) -> None:
        self.piano.preview_notes((note,), mode="note")

    def _on_music_theory_closed(self, _result: int) -> None:
        self.piano.stop_preview()
        self.piano.clear_theory_highlight()

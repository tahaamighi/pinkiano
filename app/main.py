"""Application startup entrypoint for Pinkiano."""
from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from app.audio.devices import set_keep_awake
from app.audio.engine import Sound
from app.core.i18n import tr
from app.core.icon_util import ensure_ico_from_png, load_app_icon
from app.core.paths import IS_FROZEN
from app.core.settings import load_settings
from app.core.single_instance import SingleInstanceGuard
from app.core.updater import consume_update_status
from app.core.windows_startup import configure_windows_startup
from app.ui.main_window import MainWindow


class _SoundBridge(QObject):
    ready = Signal()
    failed = Signal(str)


def _set_windows_app_id() -> None:
    """Assign a dedicated AppUserModelID so Windows Taskbar shows Pinkiano's icon, not python.exe."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Pinkiano.PianoStudio")
    except Exception:
        pass


def _report_startup_error(message: str) -> None:
    if sys.stderr is not None:
        print(message, file=sys.stderr)
    elif sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "Pinkiano", 0x10)


def main() -> int:
    instance_guard = SingleInstanceGuard()
    try:
        acquired = instance_guard.acquire()
    except OSError as exc:
        _report_startup_error(f"Could not acquire the Pinkiano instance lock: {exc}")
        return 1
    if not acquired:
        return 0

    try:
        return _run_application()
    finally:
        instance_guard.release()


def _run_application() -> int:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("Pinkiano")
    app.setApplicationDisplayName("Pinkiano")

    if not IS_FROZEN:
        try:
            ensure_ico_from_png()
        except Exception:
            pass
    app_icon = load_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    settings = load_settings()
    if sys.platform == "win32":
        try:
            configure_windows_startup(settings["start_with_windows"])
        except OSError as exc:
            QMessageBox.warning(
                None,
                "Pinkiano",
                f"Could not update the Windows startup setting: {exc}",
            )
    bridge = _SoundBridge()
    try:
        sound = Sound(
            settings,
            async_init=True,
            on_ready=bridge.ready.emit,
            on_error=bridge.failed.emit,
        )
    except Exception as exc:
        QMessageBox.critical(None, "Pinkiano", str(exc))
        return 1

    window = MainWindow(sound)
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    bridge.ready.connect(window.on_audio_ready)

    def _on_audio_failed(msg: str) -> None:
        QMessageBox.critical(window, "Pinkiano", msg)
        app.quit()

    bridge.failed.connect(_on_audio_failed)
    if sound.ready:
        window.on_audio_ready()
    window.show()
    window.piano.setFocus()
    try:
        update_status = consume_update_status()
    except (OSError, ValueError) as exc:
        QMessageBox.warning(window, "Pinkiano", f"Could not read update status: {exc}")
    else:
        if update_status is not None:
            status, version = update_status
            message_key = "upd_success" if status == "success" else "upd_rollback"
            QMessageBox.information(
                window,
                "Pinkiano",
                tr(settings, message_key, version=version),
            )
    code = app.exec()
    set_keep_awake(False)
    sound.close()
    return code

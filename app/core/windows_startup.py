"""Windows logon startup registration."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .paths import IS_FROZEN, ROOT

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Pinkiano"


def _startup_command() -> str:
    executable = Path(sys.executable)
    if not IS_FROZEN:
        pythonw = executable.with_name("pythonw.exe")
        if pythonw.is_file():
            executable = pythonw
        arguments = [str(executable), str(ROOT / "pinkiano.py")]
    else:
        arguments = [str(executable)]
    return subprocess.list2cmdline(arguments)


def configure_windows_startup(enabled: bool) -> None:
    """Create or remove the current-user Run entry to match the saved preference."""
    if sys.platform != "win32":
        return

    import winreg

    if enabled:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _startup_command())
        return

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE)
    except FileNotFoundError:
        return
    with key:
        try:
            winreg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            pass

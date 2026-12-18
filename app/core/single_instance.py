"""Cross-platform single-instance guard for Pinkiano."""
from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QLockFile

from .paths import DATA_DIR, ensure_data_dir


_WINDOWS_MUTEX_NAME = "Global\\Pinkiano.SingleInstance"
_ERROR_ALREADY_EXISTS = 183


class SingleInstanceGuard:
    """Owns a native Windows mutex or Qt inter-process lock while the app runs."""

    def __init__(self) -> None:
        self._handle = None
        self._kernel32 = None
        self._lock_file: QLockFile | None = None

    def acquire(self) -> bool:
        if sys.platform == "win32":
            return self._acquire_windows_mutex()

        ensure_data_dir()
        lock_file = QLockFile(str(DATA_DIR / "Pinkiano.lock"))
        lock_file.setStaleLockTime(0)
        if lock_file.tryLock(0):
            self._lock_file = lock_file
            return True
        if lock_file.error() == QLockFile.LockFailedError:
            return False
        raise OSError(
            f"Could not acquire the Pinkiano instance lock: {lock_file.error()}"
        )

    def _acquire_windows_mutex(self) -> bool:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
        create_mutex.restype = ctypes.c_void_p
        kernel32.ReleaseMutex.argtypes = (ctypes.c_void_p,)
        kernel32.ReleaseMutex.restype = ctypes.c_bool
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel32.CloseHandle.restype = ctypes.c_bool

        ctypes.set_last_error(0)
        handle = create_mutex(None, True, _WINDOWS_MUTEX_NAME)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False

        self._kernel32 = kernel32
        self._handle = handle
        return True

    def release(self) -> None:
        if self._lock_file is not None:
            self._lock_file.unlock()
            self._lock_file = None
        if self._handle is not None:
            handle = self._handle
            kernel32 = self._kernel32
            self._handle = None
            self._kernel32 = None
            released = kernel32.ReleaseMutex(handle)
            closed = kernel32.CloseHandle(handle)
            if not released:
                raise ctypes.WinError(ctypes.get_last_error())
            if not closed:
                raise ctypes.WinError(ctypes.get_last_error())

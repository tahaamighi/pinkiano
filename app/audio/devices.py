"""FluidSynth DLL loading, SoundFont header parsing, device discovery, and power keep-awake."""
from __future__ import annotations

import ctypes
import ctypes.util
import importlib
import os
import struct
import sys
from pathlib import Path

from app.core.paths import BUNDLE, ROOT, resource

AUDIO_DRIVER_LABELS = {
    "wasapi": "WASAPI (Low Latency)",
    "dsound": "DirectSound",
    "waveout": "WaveOut",
    "pulseaudio": "PulseAudio",
    "pipewire": "PipeWire",
    "alsa": "ALSA",
    "coreaudio": "CoreAudio",
    "jack": "JACK",
    "sdl3": "SDL3",
    "sdl2": "SDL2",
    "oss": "OSS",
}

_FLUIDSYNTH_DLL_NAMES = (
    "libfluidsynth-3.dll",
    "libfluidsynth-2.dll",
    "libfluidsynth.dll",
    "fluidsynth.dll",
)

# Keep Windows os.add_dll_directory handles alive for the lifetime of the process
_DLL_DIR_HANDLES: list = []


def _candidate_dll_dirs() -> list[Path]:
    """Collect candidate FluidSynth DLL directories across source, Portable, and OneFile bundles."""
    raw_dirs = [
        resource("fluidsynth"),
        resource("fluidsynth") / "bin",
        ROOT / "fluidsynth",
        ROOT / "fluidsynth" / "bin",
        BUNDLE / "fluidsynth",
        BUNDLE / "fluidsynth" / "bin",
        BUNDLE,
        ROOT,
    ]
    out: list[Path] = []
    seen: set[str] = set()
    for d in raw_dirs:
        if not d.is_dir():
            continue
        try:
            key = str(d.resolve()).lower()
        except OSError:
            key = str(d).lower()
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def find_fluidsynth_dll() -> tuple[Path | None, list[Path]]:
    """Locate the FluidSynth shared library and all active DLL search directories."""
    dirs = _candidate_dll_dirs()
    for d in dirs:
        for name in _FLUIDSYNTH_DLL_NAMES:
            candidate = d / name
            if candidate.is_file():
                return candidate, dirs
    return None, dirs


def _register_dll_dirs(dirs: list[Path]) -> None:
    add = getattr(os, "add_dll_directory", None)
    path_parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    for d in dirs:
        s = str(d)
        if s not in path_parts:
            path_parts.insert(0, s)
        if add is not None and d.is_dir():
            try:
                handle = add(s)
                if handle is not None:
                    _DLL_DIR_HANDLES.append(handle)
            except OSError:
                pass
    os.environ["PATH"] = os.pathsep.join(path_parts)


def load_fluidsynth():
    add = getattr(os, "add_dll_directory", None)
    if add is None:
        return _import_fluidsynth()

    def add_if_present(path):  # pyfluidsynth asks for C:\tools\... even if missing
        if os.path.isdir(path):
            handle = add(path)
            if handle is not None:
                _DLL_DIR_HANDLES.append(handle)
            return handle
        return None

    os.add_dll_directory = add_if_present
    try:
        return _import_fluidsynth()
    finally:
        os.add_dll_directory = add


def _import_fluidsynth():
    dll, dirs = find_fluidsynth_dll()
    if dirs:
        _register_dll_dirs(dirs)
    if dll is not None:
        original = ctypes.util.find_library
        ctypes.util.find_library = (
            lambda name: str(dll)
            if "fluidsynth" in str(name).lower()
            else original(name)
        )
        try:
            # Pre-load DLL so dependent codecs inside fluidsynth/ resolve immediately
            try:
                ctypes.CDLL(str(dll))
            except OSError:
                pass
            return importlib.import_module("fluidsynth")
        finally:
            ctypes.util.find_library = original
    try:
        return importlib.import_module("fluidsynth")
    except Exception as exc:
        searched = ", ".join(str(d) for d in dirs) if dirs else "fluidsynth/"
        raise RuntimeError(
            f"FluidSynth could not be loaded ({exc}).\n"
            f"Ensure pyfluidsynth is installed and libfluidsynth-3.dll exists in: {searched}"
        ) from exc


def read_presets(path: Path) -> list[tuple[int, int, str]]:
    """All (bank, preset, name) stored in an .sf2 / .sf3 file."""
    with open(path, "rb") as f:
        f.seek(12)  # RIFF header
        while len(head := f.read(8)) == 8:
            chunk, size = struct.unpack("<4sI", head)
            if chunk == b"LIST":
                if f.read(4) != b"pdta":
                    f.seek(size - 4 + (size & 1), 1)
            elif chunk == b"phdr":
                data = f.read(size)
                if size < 76:
                    break
                records = [
                    struct.unpack_from("<20sHH", data, i)
                    for i in range(0, size - 38, 38)  # last one is a terminator
                ]
                return sorted(
                    (bank, preset, name.split(b"\0")[0].decode("latin-1"))
                    for name, preset, bank in records
                )
            else:
                f.seek(size + (size & 1), 1)
    raise RuntimeError("No instruments found in the sound file.")


def midi_devices() -> list[str]:
    if sys.platform != "win32":
        return []

    class Caps(ctypes.Structure):
        _fields_ = [
            ("mid", ctypes.c_ushort),
            ("pid", ctypes.c_ushort),
            ("version", ctypes.c_uint),
            ("name", ctypes.c_wchar * 32),
            ("support", ctypes.c_uint),
        ]

    names: list[str] = []
    try:
        winmm = ctypes.windll.winmm
        count = winmm.midiInGetNumDevs()
        for index in range(count):
            caps = Caps()
            if winmm.midiInGetDevCapsW(index, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                clean = caps.name.strip()
                if clean:
                    names.append(clean)
    except Exception:
        pass
    return names


def winmm_output_devices() -> list[str]:
    if sys.platform != "win32":
        return []

    class OutCaps(ctypes.Structure):
        _fields_ = [
            ("mid", ctypes.c_ushort),
            ("pid", ctypes.c_ushort),
            ("version", ctypes.c_uint),
            ("name", ctypes.c_wchar * 32),
            ("formats", ctypes.c_uint),
            ("channels", ctypes.c_ushort),
            ("reserved", ctypes.c_ushort),
            ("support", ctypes.c_uint),
        ]

    names: list[str] = []
    try:
        winmm = ctypes.windll.winmm
        for index in range(winmm.waveOutGetNumDevs()):
            caps = OutCaps()
            if winmm.waveOutGetDevCapsW(index, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                clean = caps.name.strip()
                if clean and clean not in names:
                    names.append(clean)
    except Exception:
        pass
    return names


def fluid_setting_options(fs_mod, fluid_settings, setting_name: str) -> list[str]:
    """Query FluidSynth enumerated options for a given setting name safely."""
    if not fs_mod or not fluid_settings:
        return []
    options: list[str] = []
    try:
        foreach_fn = getattr(fs_mod, "fluid_settings_foreach_option", None)
        if foreach_fn is None:
            foreach_fn = fs_mod.cfunc(
                "fluid_settings_foreach_option",
                None,
                ("settings", ctypes.c_void_p, 1),
                ("name", ctypes.c_char_p, 1),
                ("data", ctypes.c_void_p, 1),
                ("func", ctypes.c_void_p, 1),
            )
        cb_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p)

        @cb_type
        def _collect(_data, _name, option) -> None:
            if option:
                val = option.decode("utf-8", errors="replace").strip()
                if val and val not in options:
                    options.append(val)

        foreach_fn(
            fluid_settings,
            setting_name.encode("utf-8"),
            None,
            ctypes.cast(_collect, ctypes.c_void_p),
        )
    except Exception:
        return []
    return options


def set_keep_awake(enabled: bool) -> None:
    """Prevent Windows from turning off the display/audio endpoint during idle play."""
    if sys.platform != "win32":
        return
    try:
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ES_DISPLAY_REQUIRED = 0x00000002
        flags = (
            ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
            if enabled
            else ES_CONTINUOUS
        )
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass

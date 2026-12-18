# Pinkiano

Pinkiano is a Windows desktop piano application built with Python, PySide6, and
FluidSynth. The desktop entry point is `pinkiano.py`; the separate Vite/React
piano-roll prototype in `src/` is not the packaged application.

## Run and build

- Install Python 3.10 or newer and the packages in `requirements.txt`.
- Run `run.bat` (or launch `pinkiano.py` directly).
- Run `build.bat` to build the standard or portable Windows package.

Run the test suite with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

## Live chord display

Enable **Settings → Floating Chord Display** to show a detected chord in a
small independent window. It appears only while the main window is minimized
to the system tray, and is hidden when no chord is detected. It can be
dragged, locked, or repositioned with the X/Y controls in settings; size, font,
color themes, custom colors, style, opacity, and always-on-top behavior are
saved with the other application settings.

## Music Theory

The Music Theory window includes a selectable-root scale and mode reference and
an interactive Circle of Fifths. Selecting a key in either view synchronizes
the other.

## In-app updates

The updater checks public GitHub Releases manually from **Settings → About**.
It selects a stable semantic-version release matching the running Windows x64
executable (`Pinkiano.exe` or `Pinkiano-Portable.exe`), requires the SHA-256
digest exposed by GitHub for that asset, and verifies the download before
offering installation. Installation requires confirmation; the helper keeps a
backup and restores it if the new executable fails to launch. Users can inspect
release notes or skip a version.

To publish an update, create a `vMAJOR.MINOR.PATCH` tag and attach the matching
executable asset name for the distribution. Releases without a matching
executable and GitHub-provided SHA-256 digest are treated as incompatible.
Automatic startup checks and non-Windows updates are not enabled.

# 🎹 Pinkiano

A lightweight virtual piano for Windows with a glassmorphism interface. Play it with your computer keyboard, mouse or a MIDI keyboard.

![Pinkiano screenshot](screenshot.png)

## Features

- **Every instrument in your SoundFont**, grouped by category, with search and favorites
- **MIDI keyboard support** with velocity, sustain pedal, pitch bend and device selection
- **Layer** two sounds or **split** the keyboard between your hands
- **Reverb and Chorus**, each with its own on/off switch
- **Metronome** with adjustable tempo and beats per bar
- **Live note and chord display**
- **12 color themes and 12 background patterns**
- Custom SoundFont loading (`.sf2` / `.sf3`)
- Settings are saved automatically

## Run from source

Requirements: Windows, Python 3.10+ and [FluidSynth](https://github.com/FluidSynth/fluidsynth/releases).

1. Extract the FluidSynth DLLs to `C:\tools\fluidsynth\bin` (or a `fluidsynth` folder next to `pinkiano.py`).
2. Put a General MIDI SoundFont at `soundfonts/default.sf3`.
3. Install and run:

```bat
py -m pip install -r requirements.txt
py pinkiano.py
```

## Build an executable

FluidSynth must be in `C:\tools\fluidsynth\bin` for this step.

```bat
py -m pip install pyinstaller
build.bat
```

Choose **F** for a folder build (faster start) or **S** for a single `.exe`. Optionally add `icon.png` or `icon.ico` before building.

## Controls

| Key | Action |
|---|---|
| Number and letter keys (with Shift for sharps) | Play notes (C2 to C7) |
| Space | Sustain pedal |
| Left / Right | Previous / next instrument |
| F1 to F8 | Favorite instruments |
| F9 | Start / stop metronome |
| Ctrl+F | Search instruments |
| Esc | Leave search |

## Credits and license

Pinkiano is based on **OpenPiano** by Justagwas and is released under **GPL-3.0-or-later**.

It uses [FluidSynth](https://www.fluidsynth.org/) (LGPL-2.1), [pyfluidsynth](https://github.com/nwhitehead/pyfluidsynth) and [PySide6](https://doc.qt.io/qtforpython/) (LGPL). SoundFonts have their own licenses; check the license of any SoundFont you redistribute.

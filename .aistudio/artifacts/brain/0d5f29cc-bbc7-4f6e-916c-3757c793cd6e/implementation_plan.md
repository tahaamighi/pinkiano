# Pinkiano Windows Launcher, Build & Audio/MIDI Parity Plan

Rewrite Pinkiano's Windows launch and build pipeline while fixing the underlying audio library discovery, MIDI driver initialization, and icon packaging gaps so source execution, Single-EXE, and Portable builds behave identically.

## User Review & Critical Decisions

> [!IMPORTANT]
> All launcher, build mode, icon conversion, and Python environment choices below reflect your confirmed preferences. Review and approve to begin implementation.

- **Audio & MIDI Scope**: Audit and fix both the direct launcher audio/MIDI pipeline and the frozen Single-EXE / Portable build packaging so device discovery, note input, and SoundFont synthesis work identically everywhere.
- **Builder Interface**: Preserve the two-option interactive selector in the Windows builder (Single Standalone EXE vs Portable Folder Edition), with clear pre-flight diagnostics and error reporting.
- **Automatic Icon Generation**: Automatically convert the root PNG icon into a multi-resolution Windows ICO using Python and PySide6 whenever missing or outdated—requiring no extra third-party software or image packages.
- **Python Environment**: Use system-installed Python exclusively (`py -3` launcher or `python` in `PATH`) for both direct launch and builds.

## 1. Overview & Core Concept

- **What It Delivers**: Reliable one-click launching and reproducible Windows packaging where the custom piano icon renders in the executable, window titlebar, and Windows taskbar, and where FluidSynth audio synthesis and hardware MIDI input work consistently across direct execution, Standalone EXE, and Portable distributions.
- **Root Causes Identified**:
  1. **Dynamic Import Blind Spot**: The synthesizer bridge imports the `fluidsynth` Python package dynamically, so the bundler never collected `fluidsynth` bindings or native `ctypes` helpers into Standalone EXE or Portable builds—causing silent audio and MIDI failure in frozen builds.
  2. **DLL Search & Driver Fragility**: The native library loader only checked a single flat directory for two filenames, did not retain Windows DLL directory handles across import/runtime, and did not fall back gracefully across Windows audio driver sample-rate/device constraints or explicitly bind the Windows MIDI driver (`winmidi`) on startup.
  3. **Missing Icon Pipeline**: Only a PNG icon existed in the project root while the build script looked solely for an ICO file, did not embed the icon asset inside frozen data, and did not set a Windows AppUserModelID for proper taskbar grouping and icon display.

## 2. User Experience & Execution Flows

- **Direct Launch Flow**:
  - User runs the launcher from the project folder using system Python.
  - Script verifies Python version and required runtime packages, automatically refreshes the multi-size ICO asset from the root PNG if needed, checks SoundFont and FluidSynth availability with clear actionable warnings if missing, and starts the studio with full window and taskbar icon identity.
- **Windows Build Flow**:
  - User opens the builder and chooses Mode `1` (Single Standalone EXE using AppData configuration) or Mode `2` (Portable Folder Edition using local configuration).
  - Pre-flight validation ensures Python, PyInstaller, runtime libraries, default settings, SoundFonts, FluidSynth native binaries, and the generated ICO asset are present before compiling.
  - PyInstaller builds the selected target with all hidden synthesizer/MIDI imports and native binaries embedded, copies external Portable resources safely without overwriting user data, and runs post-build verification checks.

## 3. Key Product Decisions & Trade-Offs

- **Decision 1: Bundled Native Synthesizer & Explicit Hidden Imports**
  - *Chosen Approach*: Instruct the bundler to explicitly collect the entire `fluidsynth` module and `ctypes` helpers alongside all FluidSynth DLLs as both native binaries and bundled data, while hardening the runtime DLL loader to keep directory handles active and scan both flat and nested binary locations.
  - *Why*: Eliminates the gap between dynamic imports at dev time and frozen packaging, and guarantees codec DLLs needed for SF2/SF3 playback resolve cleanly inside temporary extraction folders and portable directories.
  - *Alternatives Considered*: Requiring users to manually install FluidSynth system-wide—rejected because Portable and Standalone builds must run on clean Windows machines without dev tooling.

- **Decision 2: Zero-Dependency Multi-Size ICO Conversion**
  - *Chosen Approach*: Generate a standard multi-resolution Windows ICO container (scaling 16 px through 256 px PNG frames via PySide6 `QImage`) directly through a lightweight Python helper invoked by both scripts, combined with setting a dedicated Windows AppUserModelID before `QApplication` initialization.
  - *Why*: Meets your requirement of zero extra packages beyond PySide6 while producing sharp icons at every Windows Explorer, EXE, titlebar, and taskbar DPI scale.
  - *Alternatives Considered*: Adding Pillow to runtime dependencies—unnecessary overhead when PySide6 already handles PNG decoding and high-quality smooth scaling.

- **Decision 3: Hardened Audio/MIDI Initialization & Parity Diagnostics**
  - *Chosen Approach*: Ensure Windows audio driver selection tries compatible drivers cleanly without forcing invalid `"default"` device overrides, keep SoundFont preset loading resilient for both SF2 and SF3, explicitly initialize the Windows MIDI driver (`winmidi`) on startup and rescan, and surface clear startup diagnostics if SoundFonts or native DLLs are missing.
  - *Why*: Guarantees identical synthesis and MIDI behavior across source runs and compiled executables.

## 4. Technical Architecture & Verification Strategy

### Architecture & Runtime Pipeline

```
┌──────────────────────────────────────────────────────────────────────┐
│                  Launcher / Builder Entry (System Python)            │
│   1. Detect py -3 / python   2. Verify deps   3. PNG ─► Multi-ICO    │
└───────────────────┬──────────────────────────────┬───────────────────┘
                    │                              │
        Direct Run  ▼                              ▼ Frozen Build (EXE / Portable)
┌───────────────────────────────────┐  ┌───────────────────────────────────────┐
│        Source Runtime             │  │     PyInstaller + Hidden Collect      │
│ • AppUserModelID + Window Icon    │  │ • Embedded ICO/PNG + Default Settings │
│ • Local SoundFonts & FluidSynth   │  │ • fluidsynth pkg + ctypes + all DLLs  │
└───────────────────┬───────────────┘  └───────────────────┬───────────────────┘
                    │                                      │
                    └──────────────────┬───────────────────┘
                                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                   Unified Audio & MIDI Engine                        │
│ • Persistent DLL Dir Handles (fluidsynth/, bin/, bundled _MEIPASS)   │
│ • Safe Windows Audio Driver Fallback (WASAPI / DirectSound / WaveOut)│
│ • SF2 & SF3 Preset Scanner + Persistent User SoundFont Paths         │
│ • WinMM MIDI Device Discovery + Explicit WinMIDI Input Router        │
└──────────────────────────────────────────────────────────────────────┘
```

### Key State & Integration Mapping

- **Icon Lifecycle**: On every launch or build, a lightweight helper compares timestamps between the source PNG and target ICO; if missing or stale, PySide6 scales smooth RGBA frames into a standard ICO container. At application startup, Windows `SetCurrentProcessExplicitAppUserModelID` runs before `QApplication` creation, and the resolved icon applies to both application and main window instances.
- **Native DLL & SoundFont Resolution**: At backend initialization, candidate FluidSynth folders (adjacent folder, nested `bin` folder, and frozen extraction directory) are registered with persistent Windows DLL directory handles and prepended to `PATH`. SoundFont discovery resolves external user SoundFonts first, followed by bundled fallback `.sf2`/`.sf3` archives.
- **MIDI Input Parity**: Device enumeration queries Windows Multimedia (`winmm`) cleanly, while `Sound` ensures the FluidSynth MIDI driver (`winmidi` on Windows) starts active even on `"default"` routing and cleanly rebinds when users rescan or select specific hardware controllers.
- **Verification Scope**: Verify all Python modules compile cleanly, run automated checks validating PNG-to-ICO generation (header, multi-size entries), DLL discovery resolution, SF2/SF3 scanning, MIDI driver setup, and PyInstaller script integrity in this Linux environment, and document any Windows-only runtime checks (real FluidSynth audio output, live Windows EXE execution, physical MIDI keyboard events) clearly for final confirmation on Windows.

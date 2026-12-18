@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

title Pinkiano Launcher

if not exist "pinkiano.py" (
    echo [ERROR] Entry point pinkiano.py was not found in "%~dp0".
    pause
    exit /b 1
)

rem --- Detect system Python 3.10+ (py -3 or python) ---
set "PY_CMD="
where py >nul 2>&1
if %errorlevel%==0 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if !errorlevel!==0 set "PY_CMD=py -3"
)
if not defined PY_CMD (
    where python >nul 2>&1
    if %errorlevel%==0 (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if !errorlevel!==0 set "PY_CMD=python"
    )
)
if not defined PY_CMD (
    echo [ERROR] System Python 3.10+ was not found in PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

rem --- Verify required Python packages without breaking on FluidSynth DLL paths ---
%PY_CMD% -c "import importlib.util, PySide6, Pillow; raise SystemExit(0 if importlib.util.find_spec('fluidsynth') else 1)" >nul 2>&1
if not %errorlevel%==0 (
    echo [INFO] Installing missing dependencies from requirements.txt...
    %PY_CMD% -m pip install -r requirements.txt
    if not !errorlevel!==0 (
        echo [ERROR] Failed to install dependencies from requirements.txt.
        pause
        exit /b 1
    )
)

rem --- Auto-convert icon.png to multi-resolution icon.ico for Window & Taskbar ---
if exist "icon.png" (
    %PY_CMD% -m app.core.icon_util "icon.png" "icon.ico"
)

rem --- Prepend local FluidSynth DLL folder and check audio/SoundFont readiness ---
if exist "fluidsynth" set "PATH=%~dp0fluidsynth;%~dp0fluidsynth\bin;%PATH%"

set "HAS_FS_DLL=0"
if exist "fluidsynth\libfluidsynth-3.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\libfluidsynth-2.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\libfluidsynth.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\fluidsynth.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\bin\libfluidsynth-3.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\bin\libfluidsynth-2.dll" set "HAS_FS_DLL=1"
if "!HAS_FS_DLL!"=="0" (
    echo [INFO] fluidsynth\ DLL folder not found; trying system FluidSynth if available.
)

set "HAS_SF=0"
for %%D in ("soundfonts" "SoundFonts") do (
    if exist "%%~D\*.sf2" set "HAS_SF=1"
    if exist "%%~D\*.sf3" set "HAS_SF=1"
)
if "!HAS_SF!"=="0" (
    echo [WARNING] No .sf2 or .sf3 SoundFont file found in soundfonts\ folder.
    echo Place any .sf2 or .sf3 file inside soundfonts\ to enable audio playback.
)

%PY_CMD% -c "from app.audio.devices import load_fluidsynth; load_fluidsynth()" >nul 2>&1
if not %errorlevel%==0 (
    echo [ERROR] FluidSynth audio library could not be loaded.
    %PY_CMD% -c "from app.audio.devices import load_fluidsynth; load_fluidsynth()"
    pause
    exit /b 1
)

echo Launching Pinkiano...
%PY_CMD% pinkiano.py
if not %errorlevel%==0 (
    echo.
    echo [ERROR] Pinkiano exited with error code %errorlevel%.
    pause
    exit /b %errorlevel%
)
endlocal

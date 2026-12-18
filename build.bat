@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

title Pinkiano Builder

if not exist "pinkiano.py" (
    echo [ERROR] Entry point pinkiano.py was not found in "%~dp0".
    pause
    exit /b 1
)
if not exist "app\core\default_settings.json" (
    echo [ERROR] Missing required config resource: app\core\default_settings.json
    pause
    exit /b 1
)

set "MODE=%~1"
if not defined MODE (
    echo ============================================
    echo            Pinkiano Windows Builder
    echo ============================================
    echo   1^) Single Standalone EXE  ^(AppData config^)
    echo   2^) Portable Folder Build  ^(local data\ config^)
    echo ============================================
    set /p "CHOICE=Select build mode [1/2]: "
    if "!CHOICE!"=="1" set "MODE=exe"
    if "!CHOICE!"=="2" set "MODE=portable"
)

if /i not "!MODE!"=="exe" if /i not "!MODE!"=="portable" (
    echo [ERROR] Invalid choice. Use: build.bat exe   OR   build.bat portable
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
for /f "delims=" %%V in ('%PY_CMD% --version 2^>^&1') do echo [INFO] Using %%V

rem --- Ensure PySide6, pyfluidsynth, and PyInstaller ---
%PY_CMD% -c "import importlib.util, PySide6, PyInstaller; raise SystemExit(0 if importlib.util.find_spec('fluidsynth') else 1)" >nul 2>&1
if not %errorlevel%==0 (
    echo [INFO] Installing build and runtime dependencies...
    %PY_CMD% -m pip install -r requirements.txt pyinstaller
    if not !errorlevel!==0 (
        echo [ERROR] Dependency installation failed.
        pause
        exit /b 1
    )
)

rem --- Auto-convert icon.png to multi-resolution icon.ico ---
if exist "icon.png" (
    echo [INFO] Preparing Windows icon from icon.png...
    %PY_CMD% -m app.core.icon_util "icon.png" "icon.ico"
    if not !errorlevel!==0 (
        echo [ERROR] Failed to convert icon.png to icon.ico.
        pause
        exit /b 1
    )
) else (
    echo [WARNING] icon.png was not found in "%~dp0".
)

rem --- Validate audio DLLs and SoundFonts ---
set "HAS_FS_DLL=0"
if exist "fluidsynth\libfluidsynth-3.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\libfluidsynth-2.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\libfluidsynth.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\fluidsynth.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\bin\libfluidsynth-3.dll" set "HAS_FS_DLL=1"
if exist "fluidsynth\bin\libfluidsynth-2.dll" set "HAS_FS_DLL=1"
if "!HAS_FS_DLL!"=="0" (
    echo [WARNING] FluidSynth DLL ^(libfluidsynth-3.dll / libfluidsynth-2.dll^) was not found in fluidsynth\.
    echo [WARNING] Built builds require FluidSynth DLLs inside fluidsynth\ to play audio on other PCs.
)

set "HAS_SF=0"
for %%D in ("soundfonts" "SoundFonts") do (
    if exist "%%~D\*.sf2" set "HAS_SF=1"
    if exist "%%~D\*.sf3" set "HAS_SF=1"
)
if "!HAS_SF!"=="0" (
    echo [WARNING] No .sf2 or .sf3 SoundFont files found in soundfonts\.
)

rem --- Prepend local FluidSynth directory so PyInstaller hooks inspect cleanly ---
if exist "fluidsynth" set "PATH=%~dp0fluidsynth;%~dp0fluidsynth\bin;%PATH%"

rem --- Assemble PyInstaller resource & hidden-import flags ---
set "EXTRA_ARGS="
if exist "icon.ico" (
    set "EXTRA_ARGS=!EXTRA_ARGS! --icon icon.ico --add-data icon.ico;."
)
if exist "icon.png" (
    set "EXTRA_ARGS=!EXTRA_ARGS! --add-data icon.png;."
)
if exist "soundfonts" set "EXTRA_ARGS=!EXTRA_ARGS! --add-data soundfonts;soundfonts"
if exist "SoundFonts" set "EXTRA_ARGS=!EXTRA_ARGS! --add-data SoundFonts;SoundFonts"
if exist "fluidsynth\*.dll" set "EXTRA_ARGS=!EXTRA_ARGS! --add-binary fluidsynth\*.dll;fluidsynth"
if exist "fluidsynth\bin\*.dll" set "EXTRA_ARGS=!EXTRA_ARGS! --add-binary fluidsynth\bin\*.dll;fluidsynth\bin"
if not exist "fluidsynth\*.dll" if not exist "fluidsynth\bin\*.dll" if exist "fluidsynth" (
    set "EXTRA_ARGS=!EXTRA_ARGS! --add-data fluidsynth;fluidsynth"
)

set "COMMON_PYINSTALLER=--noconfirm --clean --windowed --add-data app\core\default_settings.json;app\core --add-data app\ui\main_window.compiled;app\ui --hidden-import fluidsynth --collect-all fluidsynth --hidden-import ctypes --hidden-import ctypes.util --hidden-import ctypes.wintypes --hidden-import app.beta_lab --hidden-import app.theory --collect-submodules app"

if /i "!MODE!"=="exe" (
    echo.
    echo [BUILD] Building Single Standalone EXE ^(dist\Pinkiano.exe^)...
    %PY_CMD% -m PyInstaller !COMMON_PYINSTALLER! --onefile --name Pinkiano !EXTRA_ARGS! pinkiano.py
    if not !errorlevel!==0 (
        echo.
        echo [ERROR] PyInstaller Single-EXE build failed. Check the messages above.
        pause
        exit /b 1
    )
    if not exist "dist\Pinkiano.exe" (
        echo [ERROR] Build finished but dist\Pinkiano.exe was not created.
        pause
        exit /b 1
    )
    echo.
    echo [SUCCESS] Built dist\Pinkiano.exe
    echo [INFO] Config defaults are packed inside the EXE; changes save to %%LOCALAPPDATA%%\Pinkiano
    goto :done
)

echo.
echo [BUILD] Building Portable Folder Edition ^(dist\Pinkiano-Portable\^)...
%PY_CMD% -m PyInstaller !COMMON_PYINSTALLER! --onedir --name Pinkiano-Portable !EXTRA_ARGS! pinkiano.py
if not !errorlevel!==0 (
    echo.
    echo [ERROR] PyInstaller Portable build failed. Check the messages above.
    pause
    exit /b 1
)
if not exist "dist\Pinkiano-Portable\Pinkiano-Portable.exe" (
    echo [ERROR] Build finished but dist\Pinkiano-Portable\Pinkiano-Portable.exe was not created.
    pause
    exit /b 1
)

if not exist "dist\Pinkiano-Portable\data" mkdir "dist\Pinkiano-Portable\data"
type nul > "dist\Pinkiano-Portable\portable.flag"
rem Runtime resources are bundled automatically under dist\Pinkiano-Portable\_internal.

echo.
echo [SUCCESS] Built dist\Pinkiano-Portable\
echo [INFO] Portable mode saves settings inside dist\Pinkiano-Portable\data\

:done
pause
endlocal

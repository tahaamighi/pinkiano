@echo off
setlocal
cd /d "%~dp0"
title Pinkiano - Premium Dark

 echo.
 echo  ========================================
 echo       PINKIANO - PREMIUM DARK
 echo  ========================================
 echo.

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python Launcher was not found.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/windows/
    echo Make sure the Python Launcher is selected during installation.
    pause
    exit /b 1
)

py -3 --version
if errorlevel 1 (
    echo [ERROR] Python 3.10 or newer is required.
    pause
    exit /b 1
)

if not exist "pinkiano_premium.py" (
    echo [ERROR] pinkiano_premium.py was not found in this folder.
    echo Keep this BAT file next to pinkiano_premium.py.
    pause
    exit /b 1
)

REM Install the Python packages only if they are missing.
py -3 -c "import PySide6, fluidsynth" >nul 2>nul
if errorlevel 1 (
    echo [INFO] Installing required Python packages...
    py -3 -m pip install --upgrade pip
    if errorlevel 1 goto :pip_error
    py -3 -m pip install PySide6 pyfluidsynth
    if errorlevel 1 goto :pip_error
)

REM Add the common FluidSynth DLL folder to PATH when it exists.
if exist "C:\tools\fluidsynth\bin" set "PATH=C:\tools\fluidsynth\bin;%PATH%"
if exist "%~dp0fluidsynth" set "PATH=%~dp0fluidsynth;%PATH%"

if not exist "soundfonts\default.sf3" if not exist "soundfonts\default.sf2" (
    echo [WARNING] No default SoundFont was found.
    echo Add a licensed .sf2 or .sf3 file at:
    echo   %~dp0soundfonts\default.sf3
    echo Or choose a SoundFont from the app, if the app can start.
    echo.
)

 echo [INFO] Starting Pinkiano...
py -3 "pinkiano_premium.py"
if errorlevel 1 (
    echo.
    echo [ERROR] Pinkiano exited with an error. Check the message above.
    pause
    exit /b 1
)
exit /b 0

:pip_error
echo.
echo [ERROR] Could not install the required Python packages.
echo Check your internet connection and try again.
pause
exit /b 1

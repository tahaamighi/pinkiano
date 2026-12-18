@echo off
cd /d "%~dp0"
if not exist soundfonts\default.sf3 (echo Missing soundfonts\default.sf3 & pause & exit /b 1)
if not exist C:\tools\fluidsynth\bin\libfluidsynth*.dll (echo Missing FluidSynth in C:\tools\fluidsynth\bin & pause & exit /b 1)
set MODE=--onedir
choice /c FS /m "F = fast start (folder), S = single exe file (slower start)"
if errorlevel 2 set MODE=--onefile
set ICON=
if exist icon.ico set ICON=--icon icon.ico --add-data "icon.ico;."
if exist icon.png py -m pip install pillow
if exist icon.png set ICON=--icon icon.png --add-data "icon.png;."
py -m PyInstaller --noconfirm --clean %MODE% --noupx --exclude-module numpy --exclude-module tkinter --optimize 1 --windowed --name Pinkiano --hidden-import fluidsynth --add-data "soundfonts\default.sf3;soundfonts" --add-data "C:\tools\fluidsynth\bin\*.dll;fluidsynth" %ICON% pinkiano.py
if errorlevel 1 (echo BUILD FAILED) else (echo Done. Look in the dist folder.)
pause

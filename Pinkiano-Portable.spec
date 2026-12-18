# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

datas = [('app/core/default_settings.json', 'app/core'), ('app/ui/main_window.compiled', 'app/ui'), ('icon.ico', '.'), ('icon.png', '.'), ('soundfonts', 'soundfonts'), ('SoundFonts', 'SoundFonts')]
binaries = [('fluidsynth/*.dll', 'fluidsynth')]
hiddenimports = ['fluidsynth', 'ctypes', 'ctypes.util', 'ctypes.wintypes', 'app.beta_lab', 'app.theory']
hiddenimports += collect_submodules('app')
tmp_ret = collect_all('fluidsynth')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['pinkiano.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Pinkiano-Portable',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Pinkiano-Portable',
)

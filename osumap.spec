# -*- mode: python ; coding: utf-8 -*-


import os
import subprocess
from pathlib import Path

helper = Path("build/updater/osumap-updater.exe")
helper.parent.mkdir(parents=True, exist_ok=True)
compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
subprocess.run([str(compiler), "/nologo", "/target:winexe", "/optimize+", "/codepage:65001",
                "/out:" + str(helper), "updater.cs"], check=True)

a = Analysis(
    ['osumap.py'],
    pathex=[],
    binaries=[],
    datas=[(str(helper), '.'), ('LICENSE', '.'), ('assets/fonts', 'assets/fonts'),
           ('assets/osumap.ico', 'assets'), ('assets/catalog.json.gz', 'assets')],
    hiddenimports=[],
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
    a.binaries,
    a.datas,
    [],
    name='osumap',
    icon='assets/osumap.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

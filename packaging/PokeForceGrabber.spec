# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
ICON = ROOT / "packaging" / "grabber.ico"
STARTER = ROOT / "packaging" / "starter"
VERSION = ROOT / "packaging" / "file_version_info.txt"
README = ROOT / "README.txt"

a = Analysis(
    [str(ROOT / "grabber.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=(
        ([(str(STARTER), "starter")] if STARTER.is_dir() else [])
        + ([(str(README), ".")] if README.is_file() else [])
    ),
    hiddenimports=["PIL._tkinter_finder", "PIL.ImageTk", "zstandard"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PokeForceGrabber",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON) if ICON.is_file() else None,
    version=str(VERSION) if VERSION.is_file() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PokeForceGrabber",
)

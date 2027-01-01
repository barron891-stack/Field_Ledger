# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
ICON = ROOT / "packaging" / "grabber.ico"
STARTER_JSON = ROOT / "packaging" / "starter" / "starter.json"
SHOP_JSON = ROOT / "grabber" / "shop_inventories.json"
ABILITY_JSON = ROOT / "grabber" / "ability_gen7.json"
VERSION = ROOT / "packaging" / "file_version_info.txt"
README = ROOT / "README.txt"
WEB = ROOT / "web"

a = Analysis(
    [str(ROOT / "grabber.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=(
        ([(str(STARTER_JSON), "starter")] if STARTER_JSON.is_file() else [])
        + ([(str(SHOP_JSON), "grabber")] if SHOP_JSON.is_file() else [])
        + ([(str(ABILITY_JSON), "grabber")] if ABILITY_JSON.is_file() else [])
        + ([(str(README), ".")] if README.is_file() else [])
        + ([(str(WEB), "web")] if WEB.is_dir() else [])
    ),
    hiddenimports=["PIL._tkinter_finder", "PIL.ImageTk", "zstandard", "webview", "webview.platforms.edgechromium"],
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
    name="FieldLedger",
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
    name="FieldLedger",
)

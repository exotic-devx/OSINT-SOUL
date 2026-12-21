# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for OSINT SOUL (single-file lightweight Windows executable)."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

project_root = Path(SPECPATH).resolve()

datas = [
    (str(project_root / "assets"), "assets"),
]
# Include phonenumbers metadata tables cleanly
datas += collect_data_files("phonenumbers")

hiddenimports = [
    "osint_soul",
    "osint_soul.config",
    "osint_soul.models",
    "osint_soul.detector",
    "osint_soul.database",
    "osint_soul.tool_locator",
    "osint_soul.marketplace_catalog",
    "osint_soul.installer",
    "osint_soul.workers",
    "osint_soul.exporters",
    "osint_soul.tools",
    "osint_soul.tools.base",
    "osint_soul.tools.sherlock_tool",
    "osint_soul.tools.holehe_tool",
    "osint_soul.tools.phoneinfoga_tool",
    "PySide6.QtSvg",
    "PySide6.QtXml",
    "reportlab.graphics.barcode",
    "reportlab.platypus",
]

excludes = [
    "tkinter",
    "unittest",
    "pytest",
    "matplotlib",
    "numpy",
    "scipy",
    "pandas",
    "PyQt5",
    "PyQt6",
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtMultimedia",
    "PySide6.QtSql",
]

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root), str(project_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="OSINT-SOUL",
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
    icon=str(project_root / "assets" / "app_icon.ico"),
)

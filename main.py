"""OSINT SOUL — Desktop Application Entry Point."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Allow running directly via `python main.py` from source tree
_ROOT = Path(__file__).resolve().parent
_SRC = _ROOT / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from osint_soul.config import APP_ICON_PATH, APP_NAME, DEFAULT_DB_PATH
from osint_soul.database import Database
from osint_soul.ui.main_window import MainWindow
from osint_soul.ui.startup_window import StartupWindow
from osint_soul.ui.theme import build_stylesheet


def _build_dark_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#070709"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#f5f5f7"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#0e0e12"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#121217"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#16161b"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#f5f5f7"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#f5f5f7"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#16161b"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#f5f5f7"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#3f3f46"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#71717a"))
    return palette


def main() -> int:
    if sys.platform == "win32":
        os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("OSINT SOUL")
    app.setStyle("Fusion")
    app.setPalette(_build_dark_palette())
    app.setStyleSheet(build_stylesheet())
    if APP_ICON_PATH.is_file():
        app.setWindowIcon(QIcon(str(APP_ICON_PATH)))

    db = Database(DEFAULT_DB_PATH)
    settings = db.get_all_settings()

    main_win_holder: dict[str, MainWindow] = {}

    def _open_main(tool_infos: dict) -> None:
        win = MainWindow(db, initial_tool_infos=tool_infos)
        main_win_holder["win"] = win
        win.show()

    # Optional `--skip-startup` CLI flag for direct launches
    if "--skip-startup" in sys.argv:
        _open_main({})
    else:
        startup = StartupWindow(settings)
        startup.ready_to_launch.connect(_open_main)
        startup.show()
        startup.start_verification()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

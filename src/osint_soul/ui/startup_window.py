"""Modern dark startup verification and core-tool installer screen."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_ICON_PATH, APP_NAME, APP_VERSION
from ..models import ToolId, ToolInfo
from ..workers import StartupVerificationWorker
from .icons import load_logo_pixmap
from .widgets import GlassCard, StatusBadge


class StartupWindow(QWidget):
    """Lightweight pre-launch screen checking dependencies and installing missing core tools."""

    ready_to_launch = Signal(dict)  # dict[ToolId, ToolInfo]

    def __init__(self, settings: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = dict(settings)
        self._tool_infos: dict[ToolId, ToolInfo] = {}
        self._thread: QThread | None = None
        self._worker: StartupVerificationWorker | None = None

        self.setWindowTitle(f"{APP_NAME} — Startup Verification")
        self.setFixedSize(560, 480)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowTitleHint | Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName("RootWindow")
        if APP_ICON_PATH.is_file():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 28, 28, 24)
        outer.setSpacing(16)

        # Logo & Header
        logo_lbl = QLabel()
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_lbl.setPixmap(load_logo_pixmap(96, corner_radius=14))
        outer.addWidget(logo_lbl)

        title = QLabel("OSINT SOUL")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #ffffff; font-size: 22px; font-weight: 700; letter-spacing: 3px;")
        outer.addWidget(title)

        sub = QLabel(f"v{APP_VERSION}  •  Unified Open Source Intelligence Platform")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        outer.addWidget(sub)

        # Tool status card
        card = GlassCard()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(18, 14, 18, 14)
        cl.setSpacing(10)

        self._rows: dict[str, tuple[StatusBadge, QLabel]] = {}
        for key, display in (
            (ToolId.SHERLOCK.value, "Sherlock (Username OSINT)"),
            (ToolId.HOLEHE.value, "Holehe (Email Discovery)"),
            (ToolId.PHONEINFOGA.value, "PhoneInfoga (Phone OSINT)"),
        ):
            row = QHBoxLayout()
            name_lbl = QLabel(display)
            name_lbl.setStyleSheet("color: #f4f4f5; font-size: 13px; font-weight: 500;")
            detail_lbl = QLabel("Pending")
            detail_lbl.setStyleSheet("color: #71717a; font-size: 11px;")
            detail_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            badge = StatusBadge("WAITING", "muted")
            badge.setFixedWidth(96)
            row.addWidget(name_lbl, 1)
            row.addWidget(detail_lbl)
            row.addWidget(badge)
            cl.addLayout(row)
            self._rows[key] = (badge, detail_lbl)

        outer.addWidget(card)

        # Progress bar & current task
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        outer.addWidget(self.progress)

        self.task_label = QLabel("Preparing startup verification...")
        self.task_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.task_label.setWordWrap(True)
        self.task_label.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        outer.addWidget(self.task_label)

        # Error details (hidden unless a tool fails)
        self.error_box = QFrame()
        self.error_box.setStyleSheet(
            "background-color: rgba(248, 113, 113, 0.08); "
            "border: 1px solid rgba(248, 113, 113, 0.28); border-radius: 10px;"
        )
        eb_lay = QVBoxLayout(self.error_box)
        eb_lay.setContentsMargins(12, 8, 12, 8)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #fca5a5; font-size: 11px;")
        eb_lay.addWidget(self.error_label)
        self.error_box.hide()
        outer.addWidget(self.error_box)

        # Action buttons (shown on failure or manual skip)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setObjectName("GhostButton")
        self.retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_btn.clicked.connect(self.start_verification)
        self.retry_btn.hide()

        self.continue_btn = QPushButton("Continue with Available Tools")
        self.continue_btn.setObjectName("PrimaryButton")
        self.continue_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.continue_btn.clicked.connect(self._emit_launch)
        self.continue_btn.hide()

        btn_row.addStretch(1)
        btn_row.addWidget(self.retry_btn)
        btn_row.addWidget(self.continue_btn)
        btn_row.addStretch(1)
        outer.addLayout(btn_row)

    def start_verification(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self.error_box.hide()
        self.retry_btn.hide()
        self.continue_btn.hide()
        self.progress.setValue(0)
        auto_install = bool(self.settings.get("auto_install_on_startup", True))

        self._thread = QThread(self)
        self._worker = StartupVerificationWorker(self.settings, auto_install=auto_install)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.task_changed.connect(self._on_task)
        self._worker.tool_status.connect(self._on_tool_status)
        self._worker.finished.connect(self._on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()

    def _on_task(self, msg: str, pct: int) -> None:
        self.task_label.setText(msg)
        self.progress.setValue(max(0, min(100, pct)))

    def _on_tool_status(self, key: str, status: str, detail: str) -> None:
        pair = self._rows.get(key)
        if not pair:
            return
        badge, detail_lbl = pair
        detail_lbl.setText(detail[:34])
        if status == "ready":
            badge.set_variant("ready", "READY")
        elif status == "installing":
            badge.set_variant("warn", "INSTALLING")
        elif status == "checking":
            badge.set_variant("muted", "CHECKING")
        elif status == "missing":
            badge.set_variant("warn", "MISSING")
        else:
            badge.set_variant("error", "FAILED")

    def _on_finished(self, all_ok: bool, infos: dict[ToolId, ToolInfo], errors: list[str]) -> None:
        self._tool_infos = infos
        if all_ok:
            self.task_label.setText("All core tools verified. Launching OSINT SOUL...")
            self._emit_launch()
        else:
            self.error_label.setText("\n".join(errors[:4]))
            self.error_box.show()
            self.retry_btn.show()
            self.continue_btn.show()
            self.task_label.setText("Some components could not be verified automatically.")

    def _emit_launch(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(2000)
        self.ready_to_launch.emit(self._tool_infos)
        self.close()

    def _cleanup_thread(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None

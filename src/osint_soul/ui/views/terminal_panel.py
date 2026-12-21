"""Integrated real subprocess terminal panel for launching installed OSINT tools."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...workers import TerminalProcessWorker
from ..icons import get_icon, icon_size
from ..widgets import GlassCard, StatusBadge


class TerminalPanel(GlassCard):
    """Lightweight streaming terminal with bounded output buffer and command templates."""

    toast_requested = Signal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)
        self._thread: QThread | None = None
        self._worker: TerminalProcessWorker | None = None
        self._current_exe = ""
        self._current_python = ""
        self._current_cwd = ""
        self._tool_name = "None"
        self._templates: list[tuple[str, str]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        title = QLabel("Integrated Terminal")
        title.setObjectName("SectionTitle")
        self.tool_label = QLabel("No module selected")
        self.tool_label.setObjectName("MutedLabel")
        self.exit_badge = StatusBadge("IDLE", "muted")

        hdr.addWidget(title)
        hdr.addWidget(self.tool_label, 1)
        hdr.addWidget(self.exit_badge)

        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setObjectName("GhostButton")
        self.copy_btn.setIcon(get_icon("copy", "#e4e4e7", 13))
        self.copy_btn.setIconSize(icon_size(12))
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_output)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setObjectName("GhostButton")
        self.clear_btn.setIcon(get_icon("trash", "#e4e4e7", 13))
        self.clear_btn.setIconSize(icon_size(12))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_output)

        hdr.addWidget(self.copy_btn)
        hdr.addWidget(self.clear_btn)
        lay.addLayout(hdr)

        # Controls row: templates + args + run/stop
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)

        self.template_combo = QComboBox()
        self.template_combo.setMinimumWidth(210)
        self.template_combo.setPlaceholderText("Command templates...")
        self.template_combo.currentIndexChanged.connect(self._apply_template)
        ctrl.addWidget(self.template_combo)

        self.args_input = QLineEdit()
        self.args_input.setPlaceholderText("Arguments (e.g. --help or -d example.com)")
        self.args_input.returnPressed.connect(self.run_command)
        ctrl.addWidget(self.args_input, 1)

        self.run_btn = QPushButton("Run")
        self.run_btn.setObjectName("PrimaryButton")
        self.run_btn.setIcon(get_icon("play", "#09090b", 13, "#09090b"))
        self.run_btn.setIconSize(icon_size(12))
        self.run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.run_btn.setEnabled(False)
        self.run_btn.clicked.connect(self.run_command)
        ctrl.addWidget(self.run_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.setIcon(get_icon("stop", "#fca5a5", 13))
        self.stop_btn.setIconSize(icon_size(12))
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.clicked.connect(self.stop_command)
        self.stop_btn.hide()
        ctrl.addWidget(self.stop_btn)
        lay.addLayout(ctrl)

        # Output area (capped at 2,500 lines to keep memory low on 8 GB RAM)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(2500)
        self.output.setMinimumHeight(190)
        mono = QFont("Cascadia Mono", 10)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.output.setFont(mono)
        self.output.setStyleSheet(
            "QPlainTextEdit {"
            "  background-color: rgba(6, 6, 8, 0.96);"
            "  border: 1px solid rgba(255, 255, 255, 0.10);"
            "  border-radius: 10px;"
            "  color: #e4e4e7;"
            "  padding: 10px;"
            "}"
        )
        self.output.setPlaceholderText(
            "Select any installed module and click 'Launch in Terminal'.\n"
            "Commands run only when you explicitly click Run."
        )
        lay.addWidget(self.output, 1)

    def load_tool(
        self,
        name: str,
        executable_path: str,
        templates: list[tuple[str, str]] | None = None,
        python_path: str = "",
        cwd: str = "",
    ) -> None:
        self._tool_name = name
        self._current_exe = executable_path
        self._current_python = python_path
        self._current_cwd = cwd
        self._templates = list(templates or [])
        self.tool_label.setText(f"{name}  •  {executable_path}")
        self.run_btn.setEnabled(bool(executable_path) and self._thread is None)

        self.template_combo.blockSignals(True)
        self.template_combo.clear()
        self.template_combo.addItem("Choose template...", "")
        for label, arg_tpl in self._templates:
            self.template_combo.addItem(label, arg_tpl)
        self.template_combo.blockSignals(False)

        if self._templates and not self.args_input.text().strip():
            self.args_input.setText(self._templates[0][1])

        self.output.appendPlainText(f"[READY] Loaded {name}: {executable_path}")

    def _apply_template(self) -> None:
        val = str(self.template_combo.currentData() or "")
        if val:
            self.args_input.setText(val)

    def run_command(self) -> None:
        if not self._current_exe:
            self.toast_requested.emit("Select an installed module first.", "alert_triangle")
            return
        if self._thread is not None and self._thread.isRunning():
            self.toast_requested.emit("A process is already running. Stop it first.", "alert_triangle")
            return

        raw_args = self.args_input.text().strip()
        self.output.appendPlainText(f"\n> {self._tool_name} {raw_args}".rstrip())
        self.exit_badge.set_variant("warn", "RUNNING")
        self.run_btn.setEnabled(False)
        self.stop_btn.show()

        self._thread = QThread(self)
        self._worker = TerminalProcessWorker(
            self._current_exe,
            raw_args,
            python_path=self._current_python,
            cwd=self._current_cwd,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.output_line.connect(self.output.appendPlainText)
        self._worker.process_finished.connect(self._on_finished)
        self._worker.process_finished.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup)
        self._thread.start()

    def stop_command(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.output.appendPlainText("[STOPPING] Termination requested...")

    def _on_finished(self, exit_code: int, cancelled: bool) -> None:
        self.stop_btn.hide()
        self.run_btn.setEnabled(bool(self._current_exe))
        if cancelled:
            self.exit_badge.set_variant("muted", "STOPPED")
            self.output.appendPlainText("[STOPPED] Process cancelled by user.")
        elif exit_code == 0:
            self.exit_badge.set_variant("ready", "EXIT 0")
            self.output.appendPlainText("[DONE] Process exited with code 0.")
        else:
            self.exit_badge.set_variant("error", f"EXIT {exit_code}")
            self.output.appendPlainText(f"[EXITED] Process exited with code {exit_code}.")

    def _cleanup(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None

    def clear_output(self) -> None:
        self.output.clear()

    def _copy_output(self) -> None:
        text = self.output.toPlainText()
        if not text:
            self.toast_requested.emit("Terminal output is empty.", "alert_triangle")
            return
        QGuiApplication.clipboard().setText(text)
        self.toast_requested.emit("Copied terminal output.", "copy")

    def shutdown(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(2500)

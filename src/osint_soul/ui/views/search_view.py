"""Unified Search view with automatic input detection and manual module fallback."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...detector import detect_input
from ...models import (
    DetectionResult,
    InputType,
    ResultStatus,
    ScanOutcome,
    ScanProgressEvent,
    ScanRecord,
    SearchResult,
    ToolAvailability,
    ToolId,
    ToolInfo,
)
from ..animations import apply_subtle_glow
from ..icons import get_icon, icon_size, render_svg_pixmap
from ..widgets import GlassCard, StatCard, StatusBadge
from .results_panel import ResultsTablePanel


class SearchView(QWidget):
    """Primary Unified Search workspace."""

    scan_requested = Signal(str, str, str, object)  # raw_query, normalized, input_type, ToolId
    cancel_requested = Signal()
    toast_requested = Signal(str, str)
    save_toggled = Signal(int, bool)
    open_modules_requested = Signal()

    def __init__(
        self,
        *,
        export_dir_provider=None,
        auto_open_export_provider=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._tool_infos: dict[ToolId, ToolInfo] = {}
        self._is_scanning = False
        self._live_total = 0
        self._live_found = 0
        self._live_info = 0
        self._live_err = 0
        self._current_detection: DetectionResult = detect_input("")

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 16)
        root.setSpacing(16)

        # Page header
        hdr_row = QHBoxLayout()
        hdr_col = QVBoxLayout()
        hdr_col.setSpacing(3)
        title = QLabel("Unified Search")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Enter a username, email address, or phone number — input is detected automatically with manual override."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        hdr_col.addWidget(title)
        hdr_col.addWidget(subtitle)
        hdr_row.addLayout(hdr_col, 1)

        self.active_mode_badge = StatusBadge("AUTO DETECT", "muted")
        hdr_row.addWidget(self.active_mode_badge, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(hdr_row)

        # Hero search card
        search_card = GlassCard()
        apply_subtle_glow(search_card, blur_radius=28, alpha=26)
        sc_layout = QVBoxLayout(search_card)
        sc_layout.setContentsMargins(18, 16, 18, 16)
        sc_layout.setSpacing(12)

        input_row = QHBoxLayout()
        input_row.setSpacing(10)

        self.query_input = QLineEdit()
        self.query_input.setObjectName("UnifiedSearchInput")
        self.query_input.setPlaceholderText("e.g. octocat  •  alice@example.com  •  +1 415 555 2671")
        self.query_input.setClearButtonEnabled(True)
        self.query_input.addAction(
            get_icon("search", "#a1a1aa", 18), QLineEdit.ActionPosition.LeadingPosition
        )
        input_row.addWidget(self.query_input, 1)

        self.scan_btn = QPushButton("Start Scan")
        self.scan_btn.setObjectName("PrimaryButton")
        self.scan_btn.setIcon(get_icon("play", "#09090b", 15, "#09090b"))
        self.scan_btn.setIconSize(icon_size(14))
        self.scan_btn.setMinimumHeight(44)
        self.scan_btn.setMinimumWidth(132)
        self.scan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        input_row.addWidget(self.scan_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setIcon(get_icon("stop", "#fca5a5", 14, "#fee2e2"))
        self.cancel_btn.setIconSize(icon_size(13))
        self.cancel_btn.setMinimumHeight(44)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.hide()
        input_row.addWidget(self.cancel_btn)

        sc_layout.addLayout(input_row)

        # Detection + Manual module fallback row
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        mode_defs = [
            ("auto", "Auto Detect", "auto_detect"),
            (ToolId.SHERLOCK.value, "Sherlock", "user"),
            (ToolId.HOLEHE.value, "Holehe", "mail"),
            (ToolId.PHONEINFOGA.value, "PhoneInfoga", "phone"),
        ]
        self.mode_buttons: dict[str, QPushButton] = {}
        for key, label, icon_name in mode_defs:
            btn = QPushButton(label)
            btn.setObjectName("PillToggle")
            btn.setCheckable(True)
            btn.setIcon(get_icon(icon_name, "#a1a1aa", 14, "#ffffff"))
            btn.setIconSize(icon_size(13))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.mode_group.addButton(btn)
            self.mode_buttons[key] = btn
            ctrl_row.addWidget(btn)
        self.mode_buttons["auto"].setChecked(True)

        ctrl_row.addStretch(1)

        self.detect_icon = QLabel()
        self.detect_icon.setPixmap(render_svg_pixmap("auto_detect", "#a1a1aa", 15))
        ctrl_row.addWidget(self.detect_icon)

        self.detect_label = QLabel("Type a target to detect module automatically.")
        self.detect_label.setObjectName("SecondaryLabel")
        ctrl_row.addWidget(self.detect_label)

        sc_layout.addLayout(ctrl_row)

        # Module warning banner (shown only when resolved tool is missing/error)
        self.warning_banner = GlassCard(subtle=True)
        self.warning_banner.setStyleSheet(
            """
            QFrame#GlassCardSubtle {
                background-color: rgba(250, 204, 21, 0.07);
                border: 1px solid rgba(250, 204, 21, 0.25);
                border-radius: 10px;
            }
            """
        )
        wb_layout = QHBoxLayout(self.warning_banner)
        wb_layout.setContentsMargins(12, 8, 12, 8)
        wb_layout.setSpacing(10)
        wb_icon = QLabel()
        wb_icon.setPixmap(render_svg_pixmap("alert_triangle", "#fde68a", 16))
        self.warning_text = QLabel("")
        self.warning_text.setWordWrap(True)
        self.warning_text.setStyleSheet("color: #fde68a; font-size: 12px;")
        wb_btn = QPushButton("View Modules")
        wb_btn.setObjectName("GhostButton")
        wb_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        wb_btn.clicked.connect(self.open_modules_requested.emit)
        wb_layout.addWidget(wb_icon)
        wb_layout.addWidget(self.warning_text, 1)
        wb_layout.addWidget(wb_btn)
        self.warning_banner.hide()
        sc_layout.addWidget(self.warning_banner)

        # Progress bar + live status line
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.hide()
        sc_layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("MutedLabel")
        self.progress_label.hide()
        sc_layout.addWidget(self.progress_label)

        root.addWidget(search_card)

        # Compact live KPI strip
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_total = StatCard("Total Entries", "results")
        self.stat_found = StatCard("Found Matches", "check_circle")
        self.stat_info = StatCard("Metadata Items", "shield")
        self.stat_errors = StatCard("Limited / Errors", "alert_triangle")
        stats_row.addWidget(self.stat_total)
        stats_row.addWidget(self.stat_found)
        stats_row.addWidget(self.stat_info)
        stats_row.addWidget(self.stat_errors)
        root.addLayout(stats_row)

        # Results table panel
        self.results_panel = ResultsTablePanel(
            empty_title="Ready for investigation",
            empty_subtitle="Public results streamed from Sherlock, Holehe, or PhoneInfoga will appear here in real time.",
            export_dir_provider=export_dir_provider,
            auto_open_export_provider=auto_open_export_provider,
        )
        self.results_panel.toast_requested.connect(self.toast_requested.emit)
        self.results_panel.save_toggled.connect(self.save_toggled.emit)
        root.addWidget(self.results_panel, 1)

        # Signals
        self.query_input.textChanged.connect(self._update_detection)
        self.query_input.returnPressed.connect(self._on_scan_clicked)
        self.scan_btn.clicked.connect(self._on_scan_clicked)
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        for btn in self.mode_buttons.values():
            btn.clicked.connect(self._update_detection)

    def set_tool_infos(self, infos: dict[ToolId, ToolInfo]) -> None:
        self._tool_infos = infos
        self._update_detection()

    def set_compact_mode(self, compact: bool) -> None:
        self.results_panel.set_compact_mode(compact)

    def load_query(self, query: str, module: str = "auto") -> None:
        """Populate input from history or re-run shortcut."""
        if module in self.mode_buttons:
            self.mode_buttons[module].setChecked(True)
        else:
            self.mode_buttons["auto"].setChecked(True)
        self.query_input.setText(query)
        self.query_input.setFocus()
        self._update_detection()

    def show_scan_record(self, scan: ScanRecord, results: list[SearchResult]) -> None:
        self._reset_counters_from(results)
        self.results_panel.set_scan_context(scan, results)
        self.progress_label.setText(scan.summary or f"Loaded scan #{scan.id}: {scan.normalized_query}")
        self.progress_label.show()

    def _selected_mode(self) -> str:
        for key, btn in self.mode_buttons.items():
            if btn.isChecked():
                return key
        return "auto"

    def _resolve_tool(self) -> tuple[ToolId | None, str]:
        mode = self._selected_mode()
        det = self._current_detection
        if mode == "auto":
            return det.recommended_module, det.detected_type.value
        mapping = {
            ToolId.SHERLOCK.value: (ToolId.SHERLOCK, InputType.USERNAME.value),
            ToolId.HOLEHE.value: (ToolId.HOLEHE, InputType.EMAIL.value),
            ToolId.PHONEINFOGA.value: (ToolId.PHONEINFOGA, InputType.PHONE.value),
        }
        return mapping.get(mode, (None, InputType.UNKNOWN.value))

    def _update_detection(self) -> None:
        self._current_detection = detect_input(self.query_input.text())
        mode = self._selected_mode()
        tool_id, _ = self._resolve_tool()

        if mode == "auto":
            det = self._current_detection
            self.detect_label.setText(det.reason)
            if det.detected_type == InputType.EMAIL:
                self.active_mode_badge.set_variant("ready", "AUTO • EMAIL")
                self.detect_icon.setPixmap(render_svg_pixmap("mail", "#ffffff", 15))
            elif det.detected_type == InputType.PHONE:
                self.active_mode_badge.set_variant("ready", "AUTO • PHONE")
                self.detect_icon.setPixmap(render_svg_pixmap("phone", "#ffffff", 15))
            elif det.detected_type == InputType.USERNAME:
                self.active_mode_badge.set_variant("ready", "AUTO • USERNAME")
                self.detect_icon.setPixmap(render_svg_pixmap("user", "#ffffff", 15))
            else:
                self.active_mode_badge.set_variant("muted", "AUTO DETECT")
                self.detect_icon.setPixmap(render_svg_pixmap("auto_detect", "#a1a1aa", 15))
        else:
            label_map = {
                ToolId.SHERLOCK.value: ("MANUAL • SHERLOCK", "user"),
                ToolId.HOLEHE.value: ("MANUAL • HOLEHE", "mail"),
                ToolId.PHONEINFOGA.value: ("MANUAL • PHONEINFOGA", "phone"),
            }
            badge_text, icon_name = label_map.get(mode, ("MANUAL", "auto_detect"))
            self.active_mode_badge.set_variant("found", badge_text)
            self.detect_icon.setPixmap(render_svg_pixmap(icon_name, "#ffffff", 15))
            self.detect_label.setText(f"Manual override active — scan will run with {badge_text.split('• ')[1].title()}.")

        # Update warning banner based on tool availability
        if tool_id is not None and tool_id in self._tool_infos:
            info = self._tool_infos[tool_id]
            if info.availability != ToolAvailability.READY:
                extra = (
                    " Offline validation via Google's phonenumbers library remains available (clearly labeled)."
                    if tool_id == ToolId.PHONEINFOGA
                    else ""
                )
                self.warning_text.setText(f"{info.display_name}: {info.status_message}{extra}")
                self.warning_banner.show()
                return
        self.warning_banner.hide()

    def _on_scan_clicked(self) -> None:
        if self._is_scanning:
            return
        raw = self.query_input.text().strip()
        if not raw:
            self.toast_requested.emit("Enter a username, email, or phone number.", "alert_triangle")
            return
        tool_id, input_type = self._resolve_tool()
        if tool_id is None:
            self.toast_requested.emit(
                "Could not auto-detect input. Choose a module manually.", "alert_triangle"
            )
            return
        normalized = (
            self._current_detection.normalized_query
            if self._selected_mode() == "auto" and self._current_detection.normalized_query
            else raw
        )
        self.scan_requested.emit(raw, normalized, input_type, tool_id)

    def on_scan_started(self, scan_id: int, module: str, target: str) -> None:
        self._is_scanning = True
        self._live_total = self._live_found = self._live_info = self._live_err = 0
        self._apply_counters()
        self.scan_btn.setEnabled(False)
        self.cancel_btn.show()
        self.query_input.setEnabled(False)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()
        self.progress_label.setText(f"Initializing {module.title()} scan for '{target}' (Scan #{scan_id})...")
        self.progress_label.show()
        stub = ScanRecord(
            id=scan_id,
            query=target,
            normalized_query=target,
            input_type="",
            module=module,
            status="running",
        )
        self.results_panel.set_scan_context(stub, [])

    def on_live_result(self, result: SearchResult) -> None:
        self._live_total += 1
        if result.status == ResultStatus.FOUND.value:
            self._live_found += 1
        elif result.status == ResultStatus.INFO.value:
            self._live_info += 1
        elif result.status in (ResultStatus.ERROR.value, ResultStatus.RATE_LIMITED.value):
            self._live_err += 1
        self._apply_counters()
        self.results_panel.append_live_result(result)

    def on_progress(self, evt: ScanProgressEvent) -> None:
        if evt.percent is None:
            if self.progress_bar.maximum() != 0:
                self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(evt.percent)
        self.progress_label.setText(evt.message)

    def on_scan_finished(self, scan: ScanRecord, outcome: ScanOutcome, results: list[SearchResult]) -> None:
        self._is_scanning = False
        self.scan_btn.setEnabled(True)
        self.cancel_btn.hide()
        self.query_input.setEnabled(True)
        self.progress_bar.hide()
        self._reset_counters_from(results)
        self.results_panel.set_scan_context(scan, results)

        msg = outcome.summary
        if outcome.error_message:
            msg = f"{msg} — {outcome.error_message}"
        self.progress_label.setText(msg)
        self.progress_label.show()

    def _reset_counters_from(self, results: list[SearchResult]) -> None:
        self._live_total = len(results)
        self._live_found = sum(1 for r in results if r.status == ResultStatus.FOUND.value)
        self._live_info = sum(1 for r in results if r.status == ResultStatus.INFO.value)
        self._live_err = sum(
            1 for r in results if r.status in (ResultStatus.ERROR.value, ResultStatus.RATE_LIMITED.value)
        )
        self._apply_counters()

    def _apply_counters(self) -> None:
        self.stat_total.set_value(self._live_total)
        self.stat_found.set_value(self._live_found)
        self.stat_info.set_value(self._live_info)
        self.stat_errors.set_value(self._live_err)

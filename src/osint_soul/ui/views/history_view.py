"""Search History view with filtering, reopening, bookmarking, and deletion."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...database import Database
from ...models import ScanRecord
from ..icons import get_icon, icon_size
from ..widgets import EmptyStateWidget, GlassCard

_HIST_HEADERS = ["Query", "Module", "Type", "Status", "Found / Total", "Duration", "Timestamp", "Saved"]


class HistoryView(QWidget):
    """Browse, filter, inspect, re-run, bookmark, and manage local scan history."""

    open_scan_requested = Signal(int)  # scan_id
    rerun_requested = Signal(str, str)  # query, module
    toast_requested = Signal(str, str)
    history_changed = Signal()

    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self._scans: list[ScanRecord] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 16)
        root.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        title = QLabel("Search History")
        title.setObjectName("PageTitle")
        sub = QLabel("All scans are stored locally in SQLite on this machine. Nothing is uploaded anywhere.")
        sub.setObjectName("PageSubtitle")
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col, 1)

        self.clear_btn = QPushButton("Clear Unsaved")
        self.clear_btn.setObjectName("DangerButton")
        self.clear_btn.setIcon(get_icon("trash", "#fca5a5", 14))
        self.clear_btn.setIconSize(icon_size(13))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._on_clear_history)
        hdr.addWidget(self.clear_btn)
        root.addLayout(hdr)

        # Main card
        card = GlassCard()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search past queries or summaries...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.addAction(
            get_icon("search", "#71717a", 15), QLineEdit.ActionPosition.LeadingPosition
        )
        toolbar.addWidget(self.search_input, 1)

        self.module_combo = QComboBox()
        self.module_combo.addItem("All modules", "all")
        self.module_combo.addItem("Sherlock", "sherlock")
        self.module_combo.addItem("Holehe", "holehe")
        self.module_combo.addItem("PhoneInfoga", "phoneinfoga")
        self.module_combo.setMinimumWidth(130)
        toolbar.addWidget(self.module_combo)

        self.saved_only_chk = QCheckBox("Saved only")
        toolbar.addWidget(self.saved_only_chk)

        self.inspect_btn = QPushButton("Inspect")
        self.inspect_btn.setObjectName("PrimaryButton")
        self.inspect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.inspect_btn.clicked.connect(self._on_inspect)
        toolbar.addWidget(self.inspect_btn)

        self.rerun_btn = QPushButton("Re-run")
        self.rerun_btn.setObjectName("GhostButton")
        self.rerun_btn.setIcon(get_icon("play", "#e4e4e7", 13))
        self.rerun_btn.setIconSize(icon_size(12))
        self.rerun_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rerun_btn.clicked.connect(self._on_rerun)
        toolbar.addWidget(self.rerun_btn)

        self.bookmark_btn = QPushButton("Toggle Save")
        self.bookmark_btn.setObjectName("GhostButton")
        self.bookmark_btn.setIcon(get_icon("bookmark", "#e4e4e7", 13))
        self.bookmark_btn.setIconSize(icon_size(12))
        self.bookmark_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bookmark_btn.clicked.connect(self._on_toggle_save)
        toolbar.addWidget(self.bookmark_btn)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("GhostButton")
        self.delete_btn.setIcon(get_icon("trash", "#fca5a5", 13))
        self.delete_btn.setIconSize(icon_size(12))
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._on_delete_selected)
        toolbar.addWidget(self.delete_btn)

        lay.addLayout(toolbar)

        self.table = QTableWidget(0, len(_HIST_HEADERS))
        self.table.setHorizontalHeaderLabels(_HIST_HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 108)
        self.table.setColumnWidth(2, 92)
        self.table.setColumnWidth(3, 102)
        self.table.setColumnWidth(4, 108)
        self.table.setColumnWidth(5, 82)
        self.table.setColumnWidth(6, 152)
        self.table.setColumnWidth(7, 70)

        self.empty_state = EmptyStateWidget(
            "history",
            "No scan history found",
            "Completed, cancelled, and saved scans will appear here automatically.",
        )
        lay.addWidget(self.empty_state, 1)
        lay.addWidget(self.table, 1)
        self.table.hide()

        self.count_label = QLabel("0 scans")
        self.count_label.setObjectName("MutedLabel")
        lay.addWidget(self.count_label)

        root.addWidget(card, 1)

        # Signals
        self.search_input.textChanged.connect(self.refresh)
        self.module_combo.currentIndexChanged.connect(self.refresh)
        self.saved_only_chk.stateChanged.connect(self.refresh)
        self.table.doubleClicked.connect(lambda _idx: self._on_inspect())

    def refresh(self) -> None:
        scans = self.db.list_scans(
            search_text=self.search_input.text(),
            module_filter=str(self.module_combo.currentData() or "all"),
            saved_only=self.saved_only_chk.isChecked(),
            limit=300,
        )
        self._scans = scans
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(scans))

        for row_idx, scan in enumerate(scans):
            q_item = QTableWidgetItem(scan.normalized_query)
            q_item.setData(Qt.ItemDataRole.UserRole, scan.id)
            q_item.setToolTip(scan.summary or scan.error_message)

            mod_item = QTableWidgetItem(scan.module.upper())
            type_item = QTableWidgetItem(scan.input_type.upper())
            status_item = QTableWidgetItem(scan.status.upper())
            status_color = {
                "completed": "#ffffff",
                "running": "#e4e4e7",
                "partial": "#fde68a",
                "cancelled": "#a1a1aa",
                "failed": "#fca5a5",
            }.get(scan.status, "#a1a1aa")
            status_item.setForeground(QColor(status_color))
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            count_item = QTableWidgetItem(f"{scan.found_count} / {scan.total_results}")
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            dur_item = QTableWidgetItem(f"{scan.duration_seconds:.1f}s")
            dur_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            ts_item = QTableWidgetItem(scan.started_at.replace("T", " ")[:19])
            saved_item = QTableWidgetItem("Yes" if scan.is_saved else "No")
            saved_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            saved_item.setForeground(QColor("#ffffff" if scan.is_saved else "#71717a"))

            self.table.setItem(row_idx, 0, q_item)
            self.table.setItem(row_idx, 1, mod_item)
            self.table.setItem(row_idx, 2, type_item)
            self.table.setItem(row_idx, 3, status_item)
            self.table.setItem(row_idx, 4, count_item)
            self.table.setItem(row_idx, 5, dur_item)
            self.table.setItem(row_idx, 6, ts_item)
            self.table.setItem(row_idx, 7, saved_item)

        self.table.setSortingEnabled(True)
        has_rows = len(scans) > 0
        self.table.setVisible(has_rows)
        self.empty_state.setVisible(not has_rows)
        self.count_label.setText(f"{len(scans)} scan record(s)")

    def _selected_scan(self) -> ScanRecord | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        scan_id = item.data(Qt.ItemDataRole.UserRole)
        for scan in self._scans:
            if scan.id == scan_id:
                return scan
        return None

    def _on_inspect(self) -> None:
        scan = self._selected_scan()
        if scan and scan.id is not None:
            self.open_scan_requested.emit(scan.id)
        else:
            self.toast_requested.emit("Select a scan record to inspect.", "alert_triangle")

    def _on_rerun(self) -> None:
        scan = self._selected_scan()
        if scan:
            self.rerun_requested.emit(scan.query, scan.module)
        else:
            self.toast_requested.emit("Select a scan record to re-run.", "alert_triangle")

    def _on_toggle_save(self) -> None:
        scan = self._selected_scan()
        if not scan or scan.id is None:
            self.toast_requested.emit("Select a scan record first.", "alert_triangle")
            return
        new_state = not scan.is_saved
        self.db.set_scan_saved(scan.id, new_state)
        self.toast_requested.emit(
            "Scan saved to Saved Results." if new_state else "Removed from Saved Results.",
            "bookmark",
        )
        self.refresh()
        self.history_changed.emit()

    def _on_delete_selected(self) -> None:
        scan = self._selected_scan()
        if not scan or scan.id is None:
            self.toast_requested.emit("Select a scan record to delete.", "alert_triangle")
            return
        reply = QMessageBox.question(
            self,
            "Delete Scan",
            f"Delete scan '{scan.normalized_query}' and all its stored results?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_scan(scan.id)
            self.refresh()
            self.history_changed.emit()
            self.toast_requested.emit("Scan deleted.", "trash")

    def _on_clear_history(self) -> None:
        reply = QMessageBox.question(
            self,
            "Clear Unsaved History",
            "Remove all unsaved scan records from the local database? Bookmarked scans will be kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            removed = self.db.clear_history(keep_saved=True)
            self.refresh()
            self.history_changed.emit()
            self.toast_requested.emit(f"Cleared {removed} unsaved scan(s).", "check_circle")

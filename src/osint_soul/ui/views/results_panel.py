"""Reusable filterable, sortable, exportable results table panel."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ...config import DEFAULT_EXPORTS_DIR
from ...exporters import export_html, export_json, export_pdf
from ...models import ResultStatus, ScanRecord, SearchResult
from ..icons import get_icon, icon_size
from ..widgets import EmptyStateWidget, GlassCard, open_safe_url, status_display_meta

_HEADERS = ["Platform / Field", "Status", "Source", "URL", "Details"]


class ResultsTableModel(QAbstractTableModel):
    """Lightweight Qt model for streaming scan results without lag."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[SearchResult] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(_HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return _HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        row = self._rows[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return row.platform
            if col == 1:
                label, _, _ = status_display_meta(row.status)
                return label
            if col == 2:
                return row.source_tool
            if col == 3:
                return row.url or "—"
            if col == 4:
                return row.details or "—"

        elif role == Qt.ItemDataRole.UserRole:
            return row

        elif role == Qt.ItemDataRole.UserRole + 1:
            # Sort key
            if col == 1:
                order = {
                    ResultStatus.FOUND.value: 0,
                    ResultStatus.INFO.value: 1,
                    ResultStatus.RATE_LIMITED.value: 2,
                    ResultStatus.ERROR.value: 3,
                    ResultStatus.NOT_FOUND.value: 4,
                }
                return order.get(row.status, 9)
            return str(self.data(index, Qt.ItemDataRole.DisplayRole) or "").lower()

        elif role == Qt.ItemDataRole.ForegroundRole:
            if col == 1:
                _, _, color = status_display_meta(row.status)
                return color
            if col == 3 and row.url.startswith(("http://", "https://")):
                return QColor("#e4e4e7")
            if col in (2, 4):
                return QColor("#a1a1aa")
            return QColor("#f5f5f7")

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col == 1:
                return int(Qt.AlignmentFlag.AlignCenter)
            return int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

        elif role == Qt.ItemDataRole.ToolTipRole:
            if col == 3 and row.url:
                return f"{row.url}\n(Double-click to open)"
            if col == 4 and row.details:
                return row.details
            return None

        return None

    def set_results(self, results: list[SearchResult]) -> None:
        self.beginResetModel()
        self._rows = list(results)
        self.endResetModel()

    def append_result(self, result: SearchResult) -> None:
        pos = len(self._rows)
        self.beginInsertRows(QModelIndex(), pos, pos)
        self._rows.append(result)
        self.endInsertRows()

    def clear(self) -> None:
        self.set_results([])

    def all_results(self) -> list[SearchResult]:
        return list(self._rows)


class ResultsFilterProxy(QSortFilterProxyModel):
    """Case-insensitive text and status filter with custom status ordering."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = ""
        self._status = "all"
        self.setSortRole(Qt.ItemDataRole.UserRole + 1)

    def set_filter_text(self, text: str) -> None:
        self._text = text.strip().lower()
        self.invalidateFilter()

    def set_status_filter(self, status: str) -> None:
        self._status = status
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if not isinstance(model, ResultsTableModel):
            return True
        idx = model.index(source_row, 0, source_parent)
        result: SearchResult | None = model.data(idx, Qt.ItemDataRole.UserRole)
        if result is None:
            return False
        if self._status != "all" and result.status != self._status:
            return False
        if self._text:
            haystack = f"{result.platform} {result.source_tool} {result.url} {result.details}".lower()
            if self._text not in haystack:
                return False
        return True


def _safe_filename_stem(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._\-]+", "_", text.strip())
    return (cleaned[:48] or "scan").strip("_")


class ResultsTablePanel(GlassCard):
    """Complete table card with filtering, sorting, URL actions, save, and exports."""

    toast_requested = Signal(str, str)  # message, icon_name
    save_toggled = Signal(int, bool)  # scan_id, is_saved

    def __init__(
        self,
        *,
        empty_title: str = "No results yet",
        empty_subtitle: str = "Run a unified search to inspect live findings from integrated OSINT modules.",
        show_save_button: bool = True,
        export_dir_provider=None,
        auto_open_export_provider=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent)
        self._current_scan: ScanRecord | None = None
        self._export_dir_provider = export_dir_provider or (lambda: str(DEFAULT_EXPORTS_DIR))
        self._auto_open_export_provider = auto_open_export_provider or (lambda: False)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Toolbar row
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter platform, URL, or details...")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.addAction(
            get_icon("filter", "#71717a", 15), QLineEdit.ActionPosition.LeadingPosition
        )
        self.filter_input.setMinimumWidth(200)
        toolbar.addWidget(self.filter_input, 1)

        self.status_combo = QComboBox()
        self.status_combo.addItem("All statuses", "all")
        self.status_combo.addItem("Found only", ResultStatus.FOUND.value)
        self.status_combo.addItem("Metadata", ResultStatus.INFO.value)
        self.status_combo.addItem("Rate limited", ResultStatus.RATE_LIMITED.value)
        self.status_combo.addItem("Errors", ResultStatus.ERROR.value)
        self.status_combo.addItem("Not found", ResultStatus.NOT_FOUND.value)
        self.status_combo.setMinimumWidth(135)
        toolbar.addWidget(self.status_combo)

        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setObjectName("GhostButton")
        self.copy_btn.setIcon(get_icon("copy", "#e4e4e7", 15))
        self.copy_btn.setIconSize(icon_size(14))
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setToolTip("Copy selected row URL (or details)")
        toolbar.addWidget(self.copy_btn)

        self.open_btn = QPushButton("Open URL")
        self.open_btn.setObjectName("GhostButton")
        self.open_btn.setIcon(get_icon("external_link", "#e4e4e7", 15))
        self.open_btn.setIconSize(icon_size(14))
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.setToolTip("Open selected public URL in your browser")
        toolbar.addWidget(self.open_btn)

        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("GhostButton")
        self.save_btn.setIcon(get_icon("bookmark", "#e4e4e7", 15))
        self.save_btn.setIconSize(icon_size(14))
        self.save_btn.setCheckable(True)
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.setVisible(show_save_button)
        self.save_btn.setEnabled(False)
        toolbar.addWidget(self.save_btn)

        self.export_btn = QPushButton("Export")
        self.export_btn.setObjectName("GhostButton")
        self.export_btn.setIcon(get_icon("download", "#e4e4e7", 15))
        self.export_btn.setIconSize(icon_size(14))
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setEnabled(False)
        export_menu = QMenu(self.export_btn)
        act_json = QAction("Export as JSON...", self)
        act_html = QAction("Export as HTML...", self)
        act_pdf = QAction("Export as PDF...", self)
        act_json.triggered.connect(lambda: self.export_current("json"))
        act_html.triggered.connect(lambda: self.export_current("html"))
        act_pdf.triggered.connect(lambda: self.export_current("pdf"))
        export_menu.addAction(act_json)
        export_menu.addAction(act_html)
        export_menu.addAction(act_pdf)
        self.export_btn.setMenu(export_menu)
        toolbar.addWidget(self.export_btn)

        root.addLayout(toolbar)

        # Table + Empty state
        self.model = ResultsTableModel(self)
        self.proxy = ResultsFilterProxy(self)
        self.proxy.setSourceModel(self.model)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setShowGrid(False)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 175)
        self.table.setColumnWidth(1, 108)
        self.table.setColumnWidth(2, 130)
        self.table.setColumnWidth(4, 230)

        self.empty_state = EmptyStateWidget("results", empty_title, empty_subtitle)
        root.addWidget(self.empty_state, 1)
        root.addWidget(self.table, 1)
        self.table.hide()

        self.count_label = QLabel("0 entries shown")
        self.count_label.setObjectName("MutedLabel")
        root.addWidget(self.count_label)

        # Signals
        self.filter_input.textChanged.connect(self._on_filter_changed)
        self.status_combo.currentIndexChanged.connect(self._on_filter_changed)
        self.copy_btn.clicked.connect(self.copy_selected)
        self.open_btn.clicked.connect(self.open_selected_url)
        self.save_btn.clicked.connect(self._on_save_clicked)
        self.table.doubleClicked.connect(lambda _idx: self.open_selected_url())
        self.table.customContextMenuRequested.connect(self._show_context_menu)

    def set_compact_mode(self, compact: bool) -> None:
        self.table.verticalHeader().setDefaultSectionSize(30 if compact else 38)

    def set_scan_context(self, scan: ScanRecord | None, results: list[SearchResult] | None = None) -> None:
        self._current_scan = scan
        if results is not None:
            self.model.set_results(results)
        has_scan = scan is not None and scan.id is not None
        self.save_btn.setEnabled(has_scan)
        self.save_btn.setChecked(bool(scan.is_saved) if scan else False)
        self.save_btn.setText("Saved" if (scan and scan.is_saved) else "Save")
        self.export_btn.setEnabled(bool(self.model.rowCount() > 0 and scan is not None))
        self._refresh_visibility()

    def append_live_result(self, result: SearchResult) -> None:
        self.model.append_result(result)
        if self._current_scan is not None:
            self.export_btn.setEnabled(True)
        self._refresh_visibility()

    def clear_results(self) -> None:
        self._current_scan = None
        self.model.clear()
        self.save_btn.setEnabled(False)
        self.save_btn.setChecked(False)
        self.save_btn.setText("Save")
        self.export_btn.setEnabled(False)
        self._refresh_visibility()

    def _on_filter_changed(self) -> None:
        self.proxy.set_filter_text(self.filter_input.text())
        self.proxy.set_status_filter(str(self.status_combo.currentData() or "all"))
        self._refresh_visibility()

    def _refresh_visibility(self) -> None:
        total = self.model.rowCount()
        shown = self.proxy.rowCount()
        if total == 0:
            self.table.hide()
            self.empty_state.show()
            self.count_label.setText("0 entries")
        else:
            self.empty_state.hide()
            self.table.show()
            self.count_label.setText(f"Showing {shown} of {total} entries")

    def _selected_result(self) -> SearchResult | None:
        sel = self.table.selectionModel().selectedRows()
        if not sel:
            return None
        source_idx = self.proxy.mapToSource(sel[0])
        return self.model.data(source_idx, Qt.ItemDataRole.UserRole)

    def copy_selected(self) -> None:
        res = self._selected_result()
        if res is None:
            self.toast_requested.emit("Select a result row first.", "alert_triangle")
            return
        value = res.url or res.details or res.platform
        QGuiApplication.clipboard().setText(value)
        self.toast_requested.emit("Copied to clipboard.", "copy")

    def copy_all_found_urls(self) -> None:
        urls = [
            r.url
            for r in self.model.all_results()
            if r.status == ResultStatus.FOUND.value and r.url.startswith(("http://", "https://"))
        ]
        if not urls:
            self.toast_requested.emit("No found URLs to copy.", "alert_triangle")
            return
        QGuiApplication.clipboard().setText("\n".join(urls))
        self.toast_requested.emit(f"Copied {len(urls)} found URL(s).", "copy")

    def open_selected_url(self) -> None:
        res = self._selected_result()
        if res is None:
            return
        if res.url and open_safe_url(res.url):
            self.toast_requested.emit("Opened URL in default browser.", "external_link")
        else:
            self.toast_requested.emit("Selected row has no public HTTP/HTTPS URL.", "alert_triangle")

    def _show_context_menu(self, pos) -> None:
        idx = self.table.indexAt(pos)
        if not idx.isValid():
            return
        self.table.selectRow(idx.row())
        res = self._selected_result()
        if res is None:
            return
        menu = QMenu(self)
        act_open = QAction("Open URL in Browser", self)
        act_open.setEnabled(res.url.startswith(("http://", "https://")))
        act_open.triggered.connect(self.open_selected_url)
        act_copy_url = QAction("Copy URL / Value", self)
        act_copy_url.triggered.connect(self.copy_selected)
        act_copy_row = QAction("Copy Row Summary", self)
        act_copy_row.triggered.connect(
            lambda: (
                QGuiApplication.clipboard().setText(
                    f"{res.platform} | {res.status} | {res.source_tool} | {res.url} | {res.details}"
                ),
                self.toast_requested.emit("Copied row summary.", "copy"),
            )
        )
        act_copy_all = QAction("Copy All Found URLs", self)
        act_copy_all.triggered.connect(self.copy_all_found_urls)
        menu.addAction(act_open)
        menu.addAction(act_copy_url)
        menu.addAction(act_copy_row)
        menu.addSeparator()
        menu.addAction(act_copy_all)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _on_save_clicked(self) -> None:
        if not self._current_scan or self._current_scan.id is None:
            return
        new_state = self.save_btn.isChecked()
        self._current_scan.is_saved = new_state
        self.save_btn.setText("Saved" if new_state else "Save")
        self.save_toggled.emit(self._current_scan.id, new_state)

    def export_current(self, fmt: str) -> None:
        if self._current_scan is None:
            return
        results = self.model.all_results()
        if not results:
            self.toast_requested.emit("No results available to export.", "alert_triangle")
            return

        default_dir = Path(self._export_dir_provider() or str(DEFAULT_EXPORTS_DIR))
        default_dir.mkdir(parents=True, exist_ok=True)
        stem = f"osint_soul_{self._current_scan.module}_{_safe_filename_stem(self._current_scan.normalized_query)}"
        filters = {
            "json": ("JSON Report (*.json)", f"{stem}.json"),
            "html": ("HTML Report (*.html)", f"{stem}.html"),
            "pdf": ("PDF Report (*.pdf)", f"{stem}.pdf"),
        }
        file_filter, filename = filters[fmt]
        out_path_str, _ = QFileDialog.getSaveFileName(
            self,
            f"Export {fmt.upper()} Report",
            str(default_dir / filename),
            file_filter,
        )
        if not out_path_str:
            return
        try:
            if fmt == "json":
                out_path = export_json(out_path_str, self._current_scan, results)
            elif fmt == "html":
                out_path = export_html(out_path_str, self._current_scan, results)
            else:
                out_path = export_pdf(out_path_str, self._current_scan, results)
            self.toast_requested.emit(f"Exported {fmt.upper()} report to {out_path.name}", "check_circle")
            if self._auto_open_export_provider():
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices

                QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_path)))
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", f"Failed to export {fmt.upper()} report:\n{exc}")

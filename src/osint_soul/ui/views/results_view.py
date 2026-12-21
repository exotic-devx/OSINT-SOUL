"""Saved Results view for bookmarked investigations."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...database import Database
from ...models import ScanRecord
from ..icons import get_icon, icon_size
from ..widgets import GlassCard
from .results_panel import ResultsTablePanel


class SavedResultsView(QWidget):
    """Side-by-side explorer for bookmarked scans and their stored results."""

    toast_requested = Signal(str, str)
    save_toggled = Signal(int, bool)
    rerun_requested = Signal(str, str)  # query, module

    def __init__(
        self,
        db: Database,
        *,
        export_dir_provider=None,
        auto_open_export_provider=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self._scans: dict[int, ScanRecord] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 16)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        title = QLabel("Saved Results")
        title.setObjectName("PageTitle")
        sub = QLabel("Inspect, filter, and export bookmarked OSINT investigations stored locally in SQLite.")
        sub.setObjectName("PageSubtitle")
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col, 1)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("GhostButton")
        self.refresh_btn.setIcon(get_icon("refresh", "#e4e4e7", 15))
        self.refresh_btn.setIconSize(icon_size(14))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.refresh)
        hdr.addWidget(self.refresh_btn)
        root.addLayout(hdr)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(10)

        # Left list panel
        left_card = GlassCard()
        left_card.setMinimumWidth(240)
        left_card.setMaximumWidth(330)
        l_lay = QVBoxLayout(left_card)
        l_lay.setContentsMargins(14, 14, 14, 14)
        l_lay.setSpacing(10)

        l_title = QLabel("BOOKMARKED SCANS")
        l_title.setObjectName("StatLabel")
        l_lay.addWidget(l_title)

        self.scan_list = QListWidget()
        self.scan_list.setStyleSheet(
            """
            QListWidget {
                background: transparent;
                border: none;
                outline: none;
            }
            QListWidget::item {
                padding: 10px 12px;
                border-radius: 10px;
                border: 1px solid rgba(255, 255, 255, 0.06);
                background-color: rgba(255, 255, 255, 0.025);
                margin-bottom: 6px;
                color: #e4e4e7;
            }
            QListWidget::item:hover {
                background-color: rgba(255, 255, 255, 0.06);
            }
            QListWidget::item:selected {
                background-color: rgba(255, 255, 255, 0.13);
                border: 1px solid rgba(255, 255, 255, 0.30);
                color: #ffffff;
            }
            """
        )
        self.scan_list.currentItemChanged.connect(self._on_scan_selected)
        l_lay.addWidget(self.scan_list, 1)

        self.rerun_btn = QPushButton("Re-run Selected")
        self.rerun_btn.setObjectName("GhostButton")
        self.rerun_btn.setIcon(get_icon("play", "#e4e4e7", 14))
        self.rerun_btn.setIconSize(icon_size(13))
        self.rerun_btn.setEnabled(False)
        self.rerun_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rerun_btn.clicked.connect(self._on_rerun)
        l_lay.addWidget(self.rerun_btn)

        splitter.addWidget(left_card)

        # Right results table
        self.results_panel = ResultsTablePanel(
            empty_title="No saved scan selected",
            empty_subtitle="Click Save on any scan result to bookmark it for quick offline review and reporting.",
            export_dir_provider=export_dir_provider,
            auto_open_export_provider=auto_open_export_provider,
        )
        self.results_panel.toast_requested.connect(self.toast_requested.emit)
        self.results_panel.save_toggled.connect(self._on_save_toggled)
        splitter.addWidget(self.results_panel)
        splitter.setStretchFactor(1, 1)

        root.addWidget(splitter, 1)

    def set_compact_mode(self, compact: bool) -> None:
        self.results_panel.set_compact_mode(compact)

    def refresh(self) -> None:
        scans = self.db.list_scans(saved_only=True, limit=200)
        selected_id = None
        if self.scan_list.currentItem() is not None:
            selected_id = self.scan_list.currentItem().data(Qt.ItemDataRole.UserRole)

        self.scan_list.clear()
        self._scans.clear()
        restore_row = 0 if scans else -1
        for idx, scan in enumerate(scans):
            if scan.id is None:
                continue
            self._scans[scan.id] = scan
            item = QListWidgetItem(
                f"{scan.normalized_query}\n{scan.module.upper()}  •  {scan.found_count} found  •  {scan.started_at[:10]}"
            )
            item.setData(Qt.ItemDataRole.UserRole, scan.id)
            self.scan_list.addItem(item)
            if selected_id == scan.id:
                restore_row = idx

        if restore_row >= 0:
            self.scan_list.setCurrentRow(restore_row)
        else:
            self.rerun_btn.setEnabled(False)
            self.results_panel.clear_results()

    def _on_scan_selected(self, current: QListWidgetItem | None) -> None:
        if current is None:
            self.rerun_btn.setEnabled(False)
            self.results_panel.clear_results()
            return
        scan_id = current.data(Qt.ItemDataRole.UserRole)
        scan = self._scans.get(scan_id)
        if scan is None or scan.id is None:
            return
        results = self.db.get_results_for_scan(scan.id)
        self.results_panel.set_scan_context(scan, results)
        self.rerun_btn.setEnabled(True)

    def _on_save_toggled(self, scan_id: int, is_saved: bool) -> None:
        self.save_toggled.emit(scan_id, is_saved)
        self.refresh()

    def _on_rerun(self) -> None:
        current = self.scan_list.currentItem()
        if current is None:
            return
        scan = self._scans.get(current.data(Qt.ItemDataRole.UserRole))
        if scan:
            self.rerun_requested.emit(scan.query, scan.module)

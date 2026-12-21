"""OSINT SOUL Marketplace — internal store for installing & managing extra OSINT tools."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...installer import detect_marketplace_tool, uninstall_marketplace_tool
from ...marketplace_catalog import MARKETPLACE_CATALOG, MARKETPLACE_CATEGORIES, MarketplaceToolSpec
from ...workers import MarketplaceInstallWorker, MarketplaceVersionCheckWorker
from ..icons import get_icon, icon_size, render_svg_pixmap
from ..widgets import Divider, GlassCard, StatusBadge, open_safe_url


class MarketplaceCard(GlassCard):
    """Single store card for a Marketplace OSINT tool."""

    install_clicked = Signal(str, str)  # tool_id, action
    uninstall_clicked = Signal(str)
    launch_clicked = Signal(str)
    details_clicked = Signal(str)

    def __init__(self, spec: MarketplaceToolSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)
        self.spec = spec
        self.setMinimumWidth(290)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        # Header
        top = QHBoxLayout()
        top.setSpacing(10)
        icon_box = GlassCard(subtle=True)
        icon_box.setFixedSize(36, 36)
        ib = QVBoxLayout(icon_box)
        ib.setContentsMargins(0, 0, 0, 0)
        ib.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic = QLabel()
        ic.setPixmap(render_svg_pixmap(spec.icon_name, "#ffffff", 17))
        ib.addWidget(ic)
        top.addWidget(icon_box)

        col = QVBoxLayout()
        col.setSpacing(1)
        name_lbl = QLabel(spec.name)
        name_lbl.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: 600;")
        cat_lbl = QLabel(spec.category)
        cat_lbl.setStyleSheet("color: #71717a; font-size: 11px;")
        col.addWidget(name_lbl)
        col.addWidget(cat_lbl)
        top.addLayout(col, 1)

        self.badge = StatusBadge("NOT INSTALLED", "muted")
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        desc = QLabel(spec.description)
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #a1a1aa; font-size: 12px;")
        desc.setMinimumHeight(48)
        lay.addWidget(desc)

        self.meta_lbl = QLabel(f"By {spec.developer}  •  {spec.expected_size_hint or spec.license_name}")
        self.meta_lbl.setStyleSheet("color: #71717a; font-size: 11px;")
        lay.addWidget(self.meta_lbl)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        lay.addWidget(self.progress)

        # Action buttons
        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.details_btn = QPushButton("Details")
        self.details_btn.setObjectName("GhostButton")
        self.details_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.details_btn.clicked.connect(lambda: self.details_clicked.emit(spec.tool_id))

        self.primary_btn = QPushButton("Install")
        self.primary_btn.setObjectName("PrimaryButton")
        self.primary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.primary_btn.clicked.connect(self._on_primary)

        self.remove_btn = QPushButton("Uninstall")
        self.remove_btn.setObjectName("DangerButton")
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.clicked.connect(lambda: self.uninstall_clicked.emit(spec.tool_id))
        self.remove_btn.hide()

        btns.addWidget(self.details_btn)
        btns.addStretch(1)
        btns.addWidget(self.remove_btn)
        btns.addWidget(self.primary_btn)
        lay.addLayout(btns)

        self._installed = False
        self._update_available = False

    def _on_primary(self) -> None:
        if not self._installed:
            self.install_clicked.emit(self.spec.tool_id, "install")
        elif self._update_available:
            self.install_clicked.emit(self.spec.tool_id, "update")
        else:
            self.launch_clicked.emit(self.spec.tool_id)

    def apply_status(self, info: dict) -> None:
        self._installed = bool(info.get("installed"))
        self._update_available = info.get("update_status") == "update_available"
        ver = info.get("version") or ""
        latest = info.get("latest_version") or ""

        if self._installed:
            if self._update_available and latest:
                self.badge.set_variant("warn", f"UPDATE {latest}")
                self.primary_btn.setText("Update")
            else:
                self.badge.set_variant("ready", "INSTALLED")
                self.primary_btn.setText("Launch")
            self.remove_btn.setVisible(info.get("source_type") == "portable")
            size_part = f"v{ver.lstrip('vV')}" if ver else "Installed"
            self.meta_lbl.setText(f"{size_part}  •  By {self.spec.developer}")
        else:
            self.badge.set_variant("muted", "AVAILABLE")
            self.primary_btn.setText("Install")
            self.remove_btn.hide()
            self.meta_lbl.setText(
                f"By {self.spec.developer}  •  {self.spec.expected_size_hint or self.spec.license_name}"
            )
        self.progress.hide()
        self.primary_btn.setEnabled(True)

    def set_busy(self, busy: bool, pct: int = -1, text: str = "") -> None:
        self.primary_btn.setEnabled(not busy)
        self.remove_btn.setEnabled(not busy)
        if busy:
            self.progress.show()
            if pct < 0:
                self.progress.setRange(0, 0)
            else:
                self.progress.setRange(0, 100)
                self.progress.setValue(pct)
            if text:
                self.meta_lbl.setText(text[:64])
        else:
            self.progress.hide()


class MarketplaceView(QWidget):
    """Internal OSINT tool marketplace replacing Saved Results in the sidebar."""

    marketplace_changed = Signal()
    launch_tool_requested = Signal(str)  # tool_id
    toast_requested = Signal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: dict[str, MarketplaceCard] = {}
        self._install_thread: QThread | None = None
        self._install_worker: MarketplaceInstallWorker | None = None
        self._ver_thread: QThread | None = None
        self._ver_worker: MarketplaceVersionCheckWorker | None = None
        self._active_install_id = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 16)
        root.setSpacing(14)

        # Header
        hdr = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        title = QLabel("Marketplace")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Discover, install, update, and launch additional OSINT tools from official GitHub and PyPI sources."
        )
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col, 1)

        self.check_updates_btn = QPushButton("Check Updates")
        self.check_updates_btn.setObjectName("GhostButton")
        self.check_updates_btn.setIcon(get_icon("refresh", "#e4e4e7", 14))
        self.check_updates_btn.setIconSize(icon_size(13))
        self.check_updates_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_updates_btn.clicked.connect(self.check_latest_versions)
        hdr.addWidget(self.check_updates_btn)
        root.addLayout(hdr)

        # Filter bar
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search Marketplace tools, categories, or developers...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.addAction(
            get_icon("search", "#71717a", 15), QLineEdit.ActionPosition.LeadingPosition
        )
        bar.addWidget(self.search_input, 1)

        self.cat_combo = QComboBox()
        for cat in MARKETPLACE_CATEGORIES:
            self.cat_combo.addItem(cat, cat)
        self.cat_combo.setMinimumWidth(175)
        bar.addWidget(self.cat_combo)

        self.state_combo = QComboBox()
        self.state_combo.addItem("All tools", "all")
        self.state_combo.addItem("Installed", "installed")
        self.state_combo.addItem("Not installed", "not_installed")
        self.state_combo.setMinimumWidth(135)
        bar.addWidget(self.state_combo)
        root.addLayout(bar)

        # Grid + details drawer
        body_row = QHBoxLayout()
        body_row.setSpacing(14)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        grid_host = QWidget()
        self.grid = QGridLayout(grid_host)
        self.grid.setContentsMargins(0, 2, 6, 8)
        self.grid.setSpacing(12)

        for spec in MARKETPLACE_CATALOG:
            card = MarketplaceCard(spec)
            card.install_clicked.connect(self.start_install)
            card.uninstall_clicked.connect(self._uninstall)
            card.launch_clicked.connect(self.launch_tool_requested.emit)
            card.details_clicked.connect(self._show_details)
            self._cards[spec.tool_id] = card

        scroll.setWidget(grid_host)
        body_row.addWidget(scroll, 1)

        # Tool details side panel
        self.details_card = GlassCard()
        self.details_card.setFixedWidth(290)
        dl = QVBoxLayout(self.details_card)
        dl.setContentsMargins(18, 16, 18, 16)
        dl.setSpacing(10)
        self.det_title = QLabel("Select a tool")
        self.det_title.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: 600;")
        self.det_cat = QLabel("")
        self.det_cat.setObjectName("MutedLabel")
        self.det_desc = QLabel("Click Details on any Marketplace card to inspect its official repository, version, and command templates.")
        self.det_desc.setWordWrap(True)
        self.det_desc.setStyleSheet("color: #d4d4d8; font-size: 12px;")
        self.det_meta = QLabel("")
        self.det_meta.setWordWrap(True)
        self.det_meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.det_meta.setStyleSheet("color: #a1a1aa; font-size: 11px;")
        self.det_repo_btn = QPushButton("Open Official Repo")
        self.det_repo_btn.setObjectName("GhostButton")
        self.det_repo_btn.setIcon(get_icon("external_link", "#e4e4e7", 13))
        self.det_repo_btn.setIconSize(icon_size(12))
        self.det_repo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.det_repo_btn.hide()
        self._det_repo_url = ""
        self.det_repo_btn.clicked.connect(lambda: open_safe_url(self._det_repo_url))

        dl.addWidget(self.det_title)
        dl.addWidget(self.det_cat)
        dl.addWidget(Divider())
        dl.addWidget(self.det_desc)
        dl.addWidget(self.det_meta)
        dl.addWidget(self.det_repo_btn)
        dl.addStretch(1)
        body_row.addWidget(self.details_card)

        root.addLayout(body_row, 1)

        # Signals
        self.search_input.textChanged.connect(self._relayout)
        self.cat_combo.currentIndexChanged.connect(self._relayout)
        self.state_combo.currentIndexChanged.connect(self._relayout)

        self.refresh()

    def refresh(self) -> None:
        for spec in MARKETPLACE_CATALOG:
            info = detect_marketplace_tool(spec)
            self._cards[spec.tool_id].apply_status(info)
        self._relayout()

    def _relayout(self) -> None:
        # Clear grid positions without deleting card widgets (fast, zero flicker)
        while self.grid.count():
            self.grid.takeAt(0)

        text = self.search_input.text().strip().lower()
        cat = str(self.cat_combo.currentData() or "All Categories")
        state = str(self.state_combo.currentData() or "all")

        visible: list[MarketplaceCard] = []
        for spec in MARKETPLACE_CATALOG:
            card = self._cards[spec.tool_id]
            if cat != "All Categories" and spec.category != cat:
                card.hide()
                continue
            if state == "installed" and not card._installed:
                card.hide()
                continue
            if state == "not_installed" and card._installed:
                card.hide()
                continue
            if text:
                hay = f"{spec.name} {spec.category} {spec.description} {spec.developer}".lower()
                if text not in hay:
                    card.hide()
                    continue
            card.show()
            visible.append(card)

        cols = 2
        for idx, card in enumerate(visible):
            self.grid.addWidget(card, idx // cols, idx % cols)
        self.grid.setRowStretch((len(visible) // cols) + 1, 1)

    def _show_details(self, tool_id: str) -> None:
        for spec in MARKETPLACE_CATALOG:
            if spec.tool_id == tool_id:
                info = detect_marketplace_tool(spec)
                self.det_title.setText(spec.name)
                self.det_cat.setText(f"{spec.category}  •  {spec.license_name}")
                self.det_desc.setText(spec.description)
                lines = [
                    f"Developer: {spec.developer}",
                    f"Repository: {spec.repo_url}",
                    f"Install Path: {info['install_dir']}",
                    f"Version: {info['version'] or 'Not installed'}",
                ]
                if info.get("latest_version"):
                    lines.append(f"Latest: {info['latest_version']}")
                if spec.notes:
                    lines.append(f"\nNote: {spec.notes}")
                self.det_meta.setText("\n".join(lines))
                self._det_repo_url = spec.repo_url
                self.det_repo_btn.show()
                break

    def start_install(self, tool_id: str, action: str = "install") -> None:
        if self._install_thread is not None and self._install_thread.isRunning():
            self.toast_requested.emit("Another installation is already running.", "alert_triangle")
            return
        self._active_install_id = tool_id
        card = self._cards.get(tool_id)
        if card:
            card.set_busy(True, -1, f"Starting {action}...")
        self._install_thread = QThread(self)
        self._install_worker = MarketplaceInstallWorker(tool_id, action=action)
        self._install_worker.moveToThread(self._install_thread)
        self._thread_connect()
        self._install_thread.start()

    def _thread_connect(self) -> None:
        assert self._install_thread is not None and self._install_worker is not None
        self._install_thread.started.connect(self._install_worker.run)
        self._install_worker.progress.connect(self._on_install_progress)
        self._install_worker.finished.connect(self._on_install_finished)
        self._install_worker.finished.connect(self._install_thread.quit)
        self._install_thread.finished.connect(self._cleanup_install)

    def _on_install_progress(self, tool_id: str, _stage: str, msg: str, pct: int) -> None:
        card = self._cards.get(tool_id)
        if card:
            card.set_busy(True, pct, msg)

    def _on_install_finished(self, tool_id: str, ok: bool, msg: str, _exe: str) -> None:
        card = self._cards.get(tool_id)
        if card:
            card.set_busy(False)
        self.refresh()
        self.marketplace_changed.emit()
        self.toast_requested.emit(msg[:80], "check_circle" if ok else "x_circle")
        if not ok:
            QMessageBox.warning(self, "Installation Failed", msg)

    def _cleanup_install(self) -> None:
        if self._install_worker is not None:
            self._install_worker.deleteLater()
            self._install_worker = None
        if self._install_thread is not None:
            self._install_thread.deleteLater()
            self._install_thread = None
        self._active_install_id = ""

    def _uninstall(self, tool_id: str) -> None:
        card = self._cards.get(tool_id)
        if not card:
            return
        reply = QMessageBox.question(
            self,
            "Uninstall Tool",
            f"Remove {card.spec.name} and its isolated folder from OSINT SOUL?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        ok, msg = uninstall_marketplace_tool(tool_id)
        self.refresh()
        self.marketplace_changed.emit()
        self.toast_requested.emit(msg, "check_circle" if ok else "x_circle")

    def check_latest_versions(self) -> None:
        if self._ver_thread is not None and self._ver_thread.isRunning():
            return
        self.check_updates_btn.setEnabled(False)
        self.check_updates_btn.setText("Checking...")
        self._ver_thread = QThread(self)
        self._ver_worker = MarketplaceVersionCheckWorker()
        self._ver_worker.moveToThread(self._ver_thread)
        self._ver_thread.started.connect(self._ver_worker.run)
        self._ver_worker.versions_ready.connect(self._on_versions_ready)
        self._ver_worker.versions_ready.connect(self._ver_thread.quit)
        self._ver_thread.finished.connect(self._cleanup_ver)
        self._ver_thread.start()

    def _on_versions_ready(self, _versions: dict) -> None:
        self.check_updates_btn.setEnabled(True)
        self.check_updates_btn.setText("Check Updates")
        self.refresh()
        self.toast_requested.emit("Marketplace version check complete.", "check_circle")

    def _cleanup_ver(self) -> None:
        if self._ver_worker is not None:
            self._ver_worker.deleteLater()
            self._ver_worker = None
        if self._ver_thread is not None:
            self._ver_thread.deleteLater()
            self._ver_thread = None

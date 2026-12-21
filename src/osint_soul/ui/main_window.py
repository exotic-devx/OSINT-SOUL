"""Main responsive window with sleek sidebar navigation, Marketplace, Modules, and workers."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_ICON_PATH, APP_NAME, APP_VERSION
from ..database import Database
from ..installer import uninstall_marketplace_tool
from ..models import (
    InstallProgressEvent,
    InstallResult,
    ScanOutcome,
    ScanProgressEvent,
    SearchResult,
    ToolAvailability,
    ToolId,
    ToolInfo,
)
from ..workers import CoreInstallWorker, ScanWorker, ToolCheckWorker
from .animations import fade_in_widget
from .icons import load_logo_pixmap
from .views.history_view import HistoryView
from .views.marketplace_view import MarketplaceView
from .views.modules_view import ModulesView
from .views.search_view import SearchView
from .views.settings_view import SettingsView
from .widgets import SidebarNavButton, ToastNotification


class MainWindow(QMainWindow):
    """OSINT SOUL primary desktop window."""

    def __init__(self, db: Database, initial_tool_infos: dict[ToolId, ToolInfo] | None = None) -> None:
        super().__init__()
        self.db = db
        self.settings: dict[str, Any] = self.db.get_all_settings()
        self._tool_infos: dict[ToolId, ToolInfo] = dict(initial_tool_infos or {})

        # Background worker handles
        self._scan_thread: QThread | None = None
        self._scan_worker: ScanWorker | None = None
        self._check_thread: QThread | None = None
        self._check_worker: ToolCheckWorker | None = None
        self._install_thread: QThread | None = None
        self._install_worker: CoreInstallWorker | None = None

        self.setWindowTitle(f"{APP_NAME} — Unified Open Source Intelligence Platform")
        self.setMinimumSize(1040, 660)
        self.resize(1280, 780)
        if APP_ICON_PATH.is_file():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))

        root = QWidget()
        root.setObjectName("RootWindow")
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Sidebar ──
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(248)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(14, 20, 14, 16)
        sb.setSpacing(6)

        # Brand block using official logo_osint.jpg
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(load_logo_pixmap(38, corner_radius=8))
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_col = QVBoxLayout()
        brand_col.setSpacing(1)
        b_title = QLabel("OSINT SOUL")
        b_title.setObjectName("BrandTitle")
        b_sub = QLabel("INTELLIGENCE PLATFORM")
        b_sub.setObjectName("BrandSubtitle")
        brand_col.addWidget(b_title)
        brand_col.addWidget(b_sub)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand_col, 1)
        sb.addLayout(brand_row)
        sb.addSpacing(18)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        nav_defs = [
            ("Unified Search", "search"),
            ("Marketplace", "modules"),
            ("Search History", "history"),
            ("Modules", "results"),
            ("Settings", "settings"),
        ]
        self.nav_buttons: list[SidebarNavButton] = []
        for idx, (label, icon_name) in enumerate(nav_defs):
            btn = SidebarNavButton(f"  {label}", icon_name)
            btn.clicked.connect(lambda _checked, i=idx: self._switch_page(i))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            sb.addWidget(btn)
        self.nav_buttons[0].setChecked(True)

        sb.addStretch(1)

        # Footer module health summary card
        footer = QFrame()
        footer.setObjectName("SidebarFooter")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(5)
        f_title = QLabel("CORE ENGINE STATUS")
        f_title.setObjectName("StatLabel")
        fl.addWidget(f_title)
        self.footer_dots: dict[ToolId, QLabel] = {}
        for tid, label in (
            (ToolId.SHERLOCK, "Sherlock"),
            (ToolId.HOLEHE, "Holehe"),
            (ToolId.PHONEINFOGA, "PhoneInfoga"),
        ):
            row = QLabel(f"• {label}: Checking...")
            row.setStyleSheet("color: #a1a1aa; font-size: 11px;")
            self.footer_dots[tid] = row
            fl.addWidget(row)
        sb.addWidget(footer)

        ver_lbl = QLabel(f"v{APP_VERSION}  •  Portable Mode")
        ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver_lbl.setObjectName("MutedLabel")
        ver_lbl.setStyleSheet("color: #52525b; font-size: 11px; margin-top: 4px;")
        sb.addWidget(ver_lbl)

        outer.addWidget(sidebar)

        # ── Stacked Views ──
        self.stack = QStackedWidget()
        self.search_view = SearchView(
            export_dir_provider=lambda: self.settings.get("export_directory", ""),
            auto_open_export_provider=lambda: bool(self.settings.get("auto_open_export", False)),
        )
        self.marketplace_view = MarketplaceView()
        self.history_view = HistoryView(self.db)
        self.modules_view = ModulesView()
        self.settings_view = SettingsView(self.db)

        for view in (
            self.search_view,
            self.marketplace_view,
            self.history_view,
            self.modules_view,
            self.settings_view,
        ):
            self.stack.addWidget(view)

        outer.addWidget(self.stack, 1)

        # ── Status Bar ──
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready — local mode, public sources only.")

        # ── Toast Notification ──
        self.toast = ToastNotification(self)

        # ── Wire signals ──
        self.search_view.scan_requested.connect(self._start_scan)
        self.search_view.cancel_requested.connect(self._cancel_scan)
        self.search_view.toast_requested.connect(self.show_toast)
        self.search_view.save_toggled.connect(self._on_save_toggled)
        self.search_view.open_modules_requested.connect(lambda: self._switch_page(3))

        self.marketplace_view.marketplace_changed.connect(self._on_marketplace_changed)
        self.marketplace_view.launch_tool_requested.connect(self._launch_marketplace_in_modules)
        self.marketplace_view.toast_requested.connect(self.show_toast)

        self.history_view.open_scan_requested.connect(self._inspect_scan_by_id)
        self.history_view.rerun_requested.connect(self._rerun_from_view)
        self.history_view.toast_requested.connect(self.show_toast)

        self.modules_view.recheck_requested.connect(lambda: self._run_tool_check(check_latest=True))
        self.modules_view.open_settings_requested.connect(lambda: self._switch_page(4))
        self.modules_view.core_action_requested.connect(self._on_core_tool_action)
        self.modules_view.marketplace_action_requested.connect(self._on_marketplace_tool_action)
        self.modules_view.toast_requested.connect(self.show_toast)

        self.settings_view.settings_saved.connect(self._on_settings_saved)
        self.settings_view.toast_requested.connect(self.show_toast)
        self.settings_view.core_tool_action.connect(self._on_core_tool_action)
        self.settings_view.install_all_core_requested.connect(self._install_all_core_tools)
        self.settings_view.update_all_marketplace_requested.connect(self._update_marketplace_versions)
        self.settings_view.marketplace_tool_action.connect(self._on_marketplace_tool_action)

        self._apply_compact_mode()

        if self._tool_infos:
            self._on_tools_detected(self._tool_infos)
        else:
            self._run_tool_check(check_latest=False)

    def show_toast(self, message: str, icon_name: str = "check_circle") -> None:
        self.toast.show_message(message, icon_name)

    def _switch_page(self, index: int) -> None:
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setChecked(True)
        if index == 1:
            self.marketplace_view.refresh()
        elif index == 2:
            self.history_view.refresh()
        elif index == 3:
            self.modules_view.refresh_marketplace_modules()
        elif index == 4:
            self.settings_view.refresh_tool_manager(self._tool_infos)
        target = self.stack.widget(index)
        self.stack.setCurrentIndex(index)
        fade_in_widget(target, duration_ms=140)

    def _apply_compact_mode(self) -> None:
        compact = bool(self.settings.get("compact_table", False))
        self.search_view.set_compact_mode(compact)

    # ── Tool Diagnostics & Installation ──────────────────────────────────────
    def _run_tool_check(self, check_latest: bool = False) -> None:
        if self._check_thread is not None and self._check_thread.isRunning():
            return
        self.modules_view.set_checking(True)
        self._check_thread = QThread(self)
        self._check_worker = ToolCheckWorker(self.settings, probe=True, check_latest=check_latest)
        self._check_worker.moveToThread(self._check_thread)
        self._check_thread.started.connect(self._check_worker.run)
        self._check_worker.tools_detected.connect(self._on_tools_detected)
        self._check_worker.tools_detected.connect(self._check_thread.quit)
        self._check_thread.finished.connect(self._cleanup_check_thread)
        self._check_thread.start()

    def _on_tools_detected(self, infos: dict[ToolId, ToolInfo]) -> None:
        self._tool_infos = infos
        self.modules_view.set_checking(False)
        self.modules_view.update_tool_infos(infos)
        self.search_view.set_tool_infos(infos)
        self.settings_view.refresh_tool_manager(infos)

        ready_count = 0
        for tid, info in infos.items():
            lbl = self.footer_dots.get(tid)
            if lbl is None:
                continue
            if info.availability == ToolAvailability.READY:
                ready_count += 1
                lbl.setText(f"● {info.display_name}: Ready")
                lbl.setStyleSheet("color: #f4f4f5; font-size: 11px;")
            elif info.availability == ToolAvailability.ERROR:
                lbl.setText(f"● {info.display_name}: Error")
                lbl.setStyleSheet("color: #fca5a5; font-size: 11px;")
            else:
                lbl.setText(f"○ {info.display_name}: Missing")
                lbl.setStyleSheet("color: #fde68a; font-size: 11px;")

        self.status_bar.showMessage(
            f"Module check complete — {ready_count}/{len(infos)} core tools ready."
        )

    def _cleanup_check_thread(self) -> None:
        if self._check_worker is not None:
            self._check_worker.deleteLater()
            self._check_worker = None
        if self._check_thread is not None:
            self._check_thread.deleteLater()
            self._check_thread = None

    def _on_core_tool_action(self, tool_key: str, action: str) -> None:
        try:
            tid = ToolId(tool_key)
        except ValueError:
            return
        self._start_core_install([tid], action)

    def _install_all_core_tools(self) -> None:
        self._start_core_install([ToolId.SHERLOCK, ToolId.HOLEHE, ToolId.PHONEINFOGA], "install")

    def _start_core_install(self, tool_ids: list[ToolId], action: str) -> None:
        if self._install_thread is not None and self._install_thread.isRunning():
            self.show_toast("An installation is already in progress.", "alert_triangle")
            return
        self.status_bar.showMessage(f"Starting {action} for {len(tool_ids)} core tool(s)...")
        self.show_toast(f"Starting {action}...", "download")
        self._install_thread = QThread(self)
        self._install_worker = CoreInstallWorker(tool_ids, action=action)
        self._install_worker.moveToThread(self._install_thread)
        self._install_thread.started.connect(self._install_worker.run)
        self._install_worker.progress.connect(self._on_core_install_progress)
        self._install_worker.all_done.connect(self._on_core_install_done)
        self._install_worker.all_done.connect(self._install_thread.quit)
        self._install_thread.finished.connect(self._cleanup_install_thread)
        self._install_thread.start()

    def _on_core_install_progress(self, evt: InstallProgressEvent) -> None:
        self.status_bar.showMessage(evt.message)

    def _on_core_install_done(self, results: list[InstallResult]) -> None:
        ok_count = sum(1 for r in results if r.success)
        failed = [r for r in results if not r.success]
        self._run_tool_check(check_latest=True)
        if not failed:
            self.show_toast(f"Installed/updated {ok_count} core tool(s).", "check_circle")
        else:
            detail = "\n".join(f"{r.tool_id.value}: {r.message} {r.error_detail}".strip() for r in failed)
            QMessageBox.warning(self, "Core Tool Installation Issues", detail)

    def _cleanup_install_thread(self) -> None:
        if self._install_worker is not None:
            self._install_worker.deleteLater()
            self._install_worker = None
        if self._install_thread is not None:
            self._install_thread.deleteLater()
            self._install_thread = None

    def _on_marketplace_changed(self) -> None:
        self.modules_view.refresh_marketplace_modules()
        self.settings_view.refresh_tool_manager(self._tool_infos)

    def _on_marketplace_tool_action(self, tool_id: str, action: str) -> None:
        if action == "uninstall":
            ok, msg = uninstall_marketplace_tool(tool_id)
            self._on_marketplace_changed()
            self.marketplace_view.refresh()
            self.show_toast(msg, "check_circle" if ok else "x_circle")
        else:
            self._switch_page(1)
            self.marketplace_view.start_install(tool_id, action="update")

    def _update_marketplace_versions(self) -> None:
        self._switch_page(1)
        self.marketplace_view.check_latest_versions()

    def _launch_marketplace_in_modules(self, tool_id: str) -> None:
        self._switch_page(3)
        self.modules_view.launch_marketplace_tool(tool_id)

    # ── Scan Lifecycle ───────────────────────────────────────────────────────
    def _start_scan(self, raw_query: str, normalized: str, input_type: str, tool_id: ToolId) -> None:
        if self._scan_thread is not None and self._scan_thread.isRunning():
            self.show_toast("A scan is already running. Cancel it first.", "alert_triangle")
            return

        self._scan_thread = QThread(self)
        self._scan_worker = ScanWorker(
            db=self.db,
            target=normalized,
            raw_query=raw_query,
            input_type=input_type,
            tool_id=tool_id,
            settings=self.settings,
        )
        self._scan_worker.moveToThread(self._scan_thread)
        self._scan_thread.started.connect(self._scan_worker.run)
        self._scan_worker.scan_started.connect(self._on_scan_started)
        self._scan_worker.result_found.connect(self.search_view.on_live_result)
        self._scan_worker.progress_updated.connect(self._on_scan_progress)
        self._scan_worker.scan_finished.connect(self._on_scan_finished)
        self._scan_worker.scan_finished.connect(self._scan_thread.quit)
        self._scan_thread.finished.connect(self._cleanup_scan_thread)
        self._scan_thread.start()

    def _on_scan_started(self, scan_id: int, module: str, target: str) -> None:
        self.search_view.on_scan_started(scan_id, module, target)
        self.status_bar.showMessage(f"Running {module.title()} scan #{scan_id} for '{target}'...")

    def _on_scan_progress(self, evt: ScanProgressEvent) -> None:
        self.search_view.on_progress(evt)
        self.status_bar.showMessage(evt.message)

    def _on_scan_finished(self, scan_id: int, outcome: ScanOutcome, results: list[SearchResult]) -> None:
        scan = self.db.get_scan(scan_id)
        if scan is not None:
            self.search_view.on_scan_finished(scan, outcome, results)
        self.status_bar.showMessage(outcome.summary)
        icon = {
            "completed": "check_circle",
            "partial": "alert_triangle",
            "cancelled": "stop",
            "failed": "x_circle",
        }.get(outcome.status.value, "check_circle")
        self.show_toast(outcome.summary[:72], icon)

    def _cancel_scan(self) -> None:
        if self._scan_worker is not None:
            self._scan_worker.cancel()
            self.status_bar.showMessage("Cancelling active scan...")
            self.show_toast("Cancelling scan...", "stop")

    def _cleanup_scan_thread(self) -> None:
        if self._scan_worker is not None:
            self._scan_worker.deleteLater()
            self._scan_worker = None
        if self._scan_thread is not None:
            self._scan_thread.deleteLater()
            self._scan_thread = None

    # ── Navigation Helpers ───────────────────────────────────────────────────
    def _on_save_toggled(self, scan_id: int, is_saved: bool) -> None:
        self.db.set_scan_saved(scan_id, is_saved)
        self.show_toast(
            "Saved to local database." if is_saved else "Removed bookmark.", "bookmark"
        )

    def _inspect_scan_by_id(self, scan_id: int) -> None:
        scan = self.db.get_scan(scan_id)
        if scan is None:
            return
        results = self.db.get_results_for_scan(scan_id)
        self._switch_page(0)
        self.search_view.show_scan_record(scan, results)
        self.status_bar.showMessage(f"Inspecting scan #{scan_id}: {scan.normalized_query}")

    def _rerun_from_view(self, query: str, module: str) -> None:
        self._switch_page(0)
        self.search_view.load_query(query, module)
        self.show_toast("Query loaded — click Start Scan to re-run.", "play")

    def _on_settings_saved(self, new_settings: dict[str, Any]) -> None:
        self.settings = dict(new_settings)
        self._apply_compact_mode()
        self._run_tool_check(check_latest=True)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._scan_thread is not None and self._scan_thread.isRunning():
            reply = QMessageBox.question(
                self,
                "Scan in Progress",
                "An OSINT scan is still running. Cancel it and exit OSINT SOUL?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            if self._scan_worker is not None:
                self._scan_worker.cancel()
            self._scan_thread.quit()
            self._scan_thread.wait(4000)

        self.modules_view.shutdown()
        for t in (self._check_thread, self._install_thread):
            if t is not None and t.isRunning():
                t.quit()
                t.wait(2000)

        self.db.close()
        event.accept()

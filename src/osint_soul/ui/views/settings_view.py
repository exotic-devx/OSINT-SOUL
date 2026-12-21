"""Settings view for binary overrides, timeouts, exports, DB, and licenses."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...config import APP_DATA_DIR, DEFAULT_SETTINGS, THIRD_PARTY_LICENSES, TOOLS_DIR
from ...database import Database
from ...installer import list_installed_marketplace_tools
from ...models import ToolAvailability, ToolId, ToolInfo
from ..icons import get_icon, icon_size
from ..widgets import Divider, GlassCard, StatusBadge


class SettingsView(QWidget):
    """Configuration editor + internal Tool Manager persisted in local SQLite settings."""

    settings_saved = Signal(dict)
    toast_requested = Signal(str, str)
    core_tool_action = Signal(str, str)  # tool_id, action (install|update|repair|reinstall)
    install_all_core_requested = Signal()
    update_all_marketplace_requested = Signal()
    marketplace_tool_action = Signal(str, str)  # tool_id, action (update|uninstall)

    def __init__(self, db: Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db = db

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 16)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        sub = QLabel("Configure local tool executables, timeouts, scan options, and export preferences.")
        sub.setObjectName("PageSubtitle")
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col, 1)

        self.reset_btn = QPushButton("Reset Defaults")
        self.reset_btn.setObjectName("GhostButton")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(self._reset_defaults)
        hdr.addWidget(self.reset_btn)

        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setIcon(get_icon("check_circle", "#09090b", 14, "#09090b"))
        self.save_btn.setIconSize(icon_size(13))
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._save)
        hdr.addWidget(self.save_btn)
        root.addLayout(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 4, 6, 12)
        bl.setSpacing(14)

        # ── Card 0: Internal Tool Manager ──
        tm_card = GlassCard()
        tm_lay = QVBoxLayout(tm_card)
        tm_lay.setContentsMargins(20, 16, 20, 16)
        tm_lay.setSpacing(10)
        tm_hdr = QHBoxLayout()
        tm_col = QVBoxLayout()
        tm_title = QLabel("Tool Manager")
        tm_title.setObjectName("SectionTitle")
        tm_sub = QLabel(f"Manage core OSINT engines and installed Marketplace tools inside {TOOLS_DIR}")
        tm_sub.setObjectName("MutedLabel")
        tm_sub.setWordWrap(True)
        tm_col.addWidget(tm_title)
        tm_col.addWidget(tm_sub)
        tm_hdr.addLayout(tm_col, 1)

        self.install_all_btn = QPushButton("Install All Core Tools")
        self.install_all_btn.setObjectName("PrimaryButton")
        self.install_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_all_btn.clicked.connect(self.install_all_core_requested.emit)
        tm_hdr.addWidget(self.install_all_btn)

        self.update_mkt_btn = QPushButton("Update Marketplace")
        self.update_mkt_btn.setObjectName("GhostButton")
        self.update_mkt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_mkt_btn.clicked.connect(self.update_all_marketplace_requested.emit)
        tm_hdr.addWidget(self.update_mkt_btn)
        tm_lay.addLayout(tm_hdr)
        tm_lay.addWidget(Divider())

        self._tm_rows_layout = QVBoxLayout()
        self._tm_rows_layout.setSpacing(8)
        tm_lay.addLayout(self._tm_rows_layout)

        self.chk_auto_install = QCheckBox(
            "Automatically check and install missing core tools on startup"
        )
        tm_lay.addWidget(self.chk_auto_install)
        bl.addWidget(tm_card)

        # ── Card 1: Tool Executable Paths ──
        paths_card = GlassCard()
        pl = QVBoxLayout(paths_card)
        pl.setContentsMargins(20, 16, 20, 16)
        pl.setSpacing(10)
        p_title = QLabel("External Tool Executables")
        p_title.setObjectName("SectionTitle")
        p_sub = QLabel("Leave blank for automatic discovery in PATH, ~/.local/bin, and app folders.")
        p_sub.setObjectName("MutedLabel")
        pl.addWidget(p_title)
        pl.addWidget(p_sub)
        pl.addWidget(Divider())

        p_form = QFormLayout()
        p_form.setSpacing(10)
        self.sherlock_path_edit, sherlock_row = self._path_row("Auto-detect sherlock.exe")
        self.holehe_path_edit, holehe_row = self._path_row("Auto-detect holehe.exe")
        self.phoneinfoga_path_edit, phone_row = self._path_row("Auto-detect phoneinfoga.exe")
        p_form.addRow("Sherlock binary:", sherlock_row)
        p_form.addRow("Holehe binary:", holehe_row)
        p_form.addRow("PhoneInfoga binary:", phone_row)
        pl.addLayout(p_form)
        bl.addWidget(paths_card)

        # ── Card 2: Scan Behavior & Timeouts ──
        scan_card = GlassCard()
        sl = QVBoxLayout(scan_card)
        sl.setContentsMargins(20, 16, 20, 16)
        sl.setSpacing(10)
        s_title = QLabel("Scan Behavior & Timeouts")
        s_title.setObjectName("SectionTitle")
        sl.addWidget(s_title)
        sl.addWidget(Divider())

        t_form = QFormLayout()
        t_form.setSpacing(10)
        self.sherlock_timeout = QSpinBox()
        self.sherlock_timeout.setRange(5, 120)
        self.sherlock_timeout.setSuffix(" s")
        self.sherlock_timeout.setMaximumWidth(140)
        self.holehe_timeout = QSpinBox()
        self.holehe_timeout.setRange(3, 60)
        self.holehe_timeout.setSuffix(" s")
        self.holehe_timeout.setMaximumWidth(140)
        self.phoneinfoga_timeout = QSpinBox()
        self.phoneinfoga_timeout.setRange(10, 180)
        self.phoneinfoga_timeout.setSuffix(" s")
        self.phoneinfoga_timeout.setMaximumWidth(140)
        self.max_scan_seconds = QSpinBox()
        self.max_scan_seconds.setRange(30, 900)
        self.max_scan_seconds.setSuffix(" s")
        self.max_scan_seconds.setMaximumWidth(140)
        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("Optional (e.g. socks5://127.0.0.1:1080) — Sherlock only")

        t_form.addRow("Sherlock per-site timeout:", self.sherlock_timeout)
        t_form.addRow("Holehe request timeout:", self.holehe_timeout)
        t_form.addRow("PhoneInfoga timeout:", self.phoneinfoga_timeout)
        t_form.addRow("Maximum total scan time:", self.max_scan_seconds)
        t_form.addRow("Proxy URL (optional):", self.proxy_edit)
        sl.addLayout(t_form)

        self.chk_sherlock_local = QCheckBox("Sherlock: use local site list (--local) for faster offline startup")
        self.chk_sherlock_nsfw = QCheckBox("Sherlock: include NSFW platforms (--nsfw)")
        self.chk_holehe_only_used = QCheckBox("Holehe: show only registered/used accounts (--only-used)")
        self.chk_holehe_no_recovery = QCheckBox("Holehe: skip password recovery requests (-NP, quieter)")
        self.chk_phone_local = QCheckBox(
            "Phone: include offline validation via phonenumbers library (clearly labeled as local metadata)"
        )
        for chk in (
            self.chk_sherlock_local,
            self.chk_sherlock_nsfw,
            self.chk_holehe_only_used,
            self.chk_holehe_no_recovery,
            self.chk_phone_local,
        ):
            sl.addWidget(chk)
        bl.addWidget(scan_card)

        # ── Card 3: Export & Interface ──
        exp_card = GlassCard()
        el = QVBoxLayout(exp_card)
        el.setContentsMargins(20, 16, 20, 16)
        el.setSpacing(10)
        e_title = QLabel("Exports & Local Storage")
        e_title.setObjectName("SectionTitle")
        el.addWidget(e_title)
        el.addWidget(Divider())

        e_form = QFormLayout()
        e_form.setSpacing(10)
        self.export_dir_edit, exp_row = self._dir_row("Default exports folder")
        e_form.addRow("Export directory:", exp_row)
        el.addLayout(e_form)

        self.chk_auto_open = QCheckBox("Open exported JSON / HTML / PDF report after saving")
        self.chk_compact = QCheckBox("Compact table row density")
        el.addWidget(self.chk_auto_open)
        el.addWidget(self.chk_compact)

        storage_row = QHBoxLayout()
        db_lbl = QLabel(f"Local data directory: {APP_DATA_DIR}")
        db_lbl.setObjectName("MutedLabel")
        db_lbl.setWordWrap(True)
        open_data_btn = QPushButton("Open Data Folder")
        open_data_btn.setObjectName("GhostButton")
        open_data_btn.setIcon(get_icon("folder", "#e4e4e7", 14))
        open_data_btn.setIconSize(icon_size(13))
        open_data_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_data_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(APP_DATA_DIR)))
        )
        storage_row.addWidget(db_lbl, 1)
        storage_row.addWidget(open_data_btn)
        el.addLayout(storage_row)
        bl.addWidget(exp_card)

        # ── Card 4: Third-Party Licenses ──
        lic_card = GlassCard(subtle=True)
        ll = QVBoxLayout(lic_card)
        ll.setContentsMargins(20, 14, 20, 14)
        ll.setSpacing(6)
        l_title = QLabel("Third-Party Tools & Licenses")
        l_title.setObjectName("SectionTitle")
        ll.addWidget(l_title)
        for item in THIRD_PARTY_LICENSES:
            line = QLabel(f"<b>{item['name']}</b> — {item['license']}  •  {item['purpose']}")
            line.setObjectName("SecondaryLabel")
            line.setWordWrap(True)
            ll.addWidget(line)
        bl.addWidget(lic_card)

        bl.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        self.load_from_db()

    def _path_row(self, placeholder: str) -> tuple[QLineEdit, QWidget]:
        wrap = QWidget()
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setClearButtonEnabled(True)
        btn = QPushButton("Browse")
        btn.setObjectName("GhostButton")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)

        def _browse() -> None:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Select Tool Executable",
                "",
                "Executables (*.exe);;All Files (*.*)",
            )
            if path:
                edit.setText(path)

        btn.clicked.connect(_browse)
        lay.addWidget(edit, 1)
        lay.addWidget(btn)
        return edit, wrap

    def _dir_row(self, placeholder: str) -> tuple[QLineEdit, QWidget]:
        wrap = QWidget()
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        btn = QPushButton("Browse")
        btn.setObjectName("GhostButton")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)

        def _browse() -> None:
            folder = QFileDialog.getExistingDirectory(self, "Select Export Directory", edit.text())
            if folder:
                edit.setText(folder)

        btn.clicked.connect(_browse)
        lay.addWidget(edit, 1)
        lay.addWidget(btn)
        return edit, wrap

    def load_from_db(self) -> None:
        self._apply_values(self.db.get_all_settings())

    def _apply_values(self, cfg: dict[str, Any]) -> None:
        self.sherlock_path_edit.setText(str(cfg.get("sherlock_path", "")))
        self.holehe_path_edit.setText(str(cfg.get("holehe_path", "")))
        self.phoneinfoga_path_edit.setText(str(cfg.get("phoneinfoga_path", "")))
        self.sherlock_timeout.setValue(int(cfg.get("sherlock_timeout", 15)))
        self.holehe_timeout.setValue(int(cfg.get("holehe_timeout", 10)))
        self.phoneinfoga_timeout.setValue(int(cfg.get("phoneinfoga_timeout", 30)))
        self.max_scan_seconds.setValue(int(cfg.get("max_scan_seconds", 240)))
        self.proxy_edit.setText(str(cfg.get("proxy_url", "")))
        self.chk_sherlock_local.setChecked(bool(cfg.get("sherlock_local_data", False)))
        self.chk_sherlock_nsfw.setChecked(bool(cfg.get("sherlock_include_nsfw", False)))
        self.chk_holehe_only_used.setChecked(bool(cfg.get("holehe_only_used", True)))
        self.chk_holehe_no_recovery.setChecked(bool(cfg.get("holehe_no_password_recovery", False)))
        self.chk_phone_local.setChecked(bool(cfg.get("phone_enable_local_metadata", True)))
        self.export_dir_edit.setText(str(cfg.get("export_directory", "")))
        self.chk_auto_open.setChecked(bool(cfg.get("auto_open_export", False)))
        self.chk_compact.setChecked(bool(cfg.get("compact_table", False)))
        self.chk_auto_install.setChecked(bool(cfg.get("auto_install_on_startup", True)))

    def refresh_tool_manager(self, core_infos: dict[ToolId, ToolInfo]) -> None:
        while self._tm_rows_layout.count():
            item = self._tm_rows_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for tid in (ToolId.SHERLOCK, ToolId.HOLEHE, ToolId.PHONEINFOGA):
            info = core_infos.get(tid)
            if info is None:
                continue
            row_card = GlassCard(subtle=True)
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(12, 8, 12, 8)
            rl.setSpacing(10)

            text_col = QVBoxLayout()
            text_col.setSpacing(1)
            nm = QLabel(f"<b>{info.display_name}</b> <span style='color:#71717a;'>(Core)</span>")
            meta = QLabel(
                f"Installed: {info.version or '—'}  •  Latest: {info.latest_version or 'check'}  •  {info.install_dir}"
            )
            meta.setStyleSheet("color: #a1a1aa; font-size: 11px;")
            meta.setWordWrap(True)
            text_col.addWidget(nm)
            text_col.addWidget(meta)
            rl.addLayout(text_col, 1)

            if info.availability == ToolAvailability.READY:
                badge = StatusBadge("READY", "ready")
            elif info.availability == ToolAvailability.ERROR:
                badge = StatusBadge("ERROR", "error")
            else:
                badge = StatusBadge("MISSING", "warn")
            rl.addWidget(badge)

            btn_label = "Install" if info.availability != ToolAvailability.READY else "Update"
            btn_action = "install" if info.availability != ToolAvailability.READY else "update"
            act_btn = QPushButton(btn_label)
            act_btn.setObjectName("GhostButton")
            act_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            act_btn.clicked.connect(lambda _c=False, k=tid.value, a=btn_action: self.core_tool_action.emit(k, a))
            rl.addWidget(act_btn)

            rep_btn = QPushButton("Repair")
            rep_btn.setObjectName("GhostButton")
            rep_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rep_btn.clicked.connect(lambda _c=False, k=tid.value: self.core_tool_action.emit(k, "repair"))
            rl.addWidget(rep_btn)

            self._tm_rows_layout.addWidget(row_card)

        for spec, m_info in list_installed_marketplace_tools():
            row_card = GlassCard(subtle=True)
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(12, 8, 12, 8)
            rl.setSpacing(10)

            text_col = QVBoxLayout()
            text_col.setSpacing(1)
            nm = QLabel(f"<b>{spec.name}</b> <span style='color:#71717a;'>(Marketplace)</span>")
            meta = QLabel(
                f"Installed: {m_info.get('version') or '—'}  •  {m_info.get('install_dir')}"
            )
            meta.setStyleSheet("color: #a1a1aa; font-size: 11px;")
            meta.setWordWrap(True)
            text_col.addWidget(nm)
            text_col.addWidget(meta)
            rl.addLayout(text_col, 1)

            rl.addWidget(StatusBadge("INSTALLED", "ready"))
            upd_btn = QPushButton("Update")
            upd_btn.setObjectName("GhostButton")
            upd_btn.clicked.connect(lambda _c=False, k=spec.tool_id: self.marketplace_tool_action.emit(k, "update"))
            rl.addWidget(upd_btn)
            if m_info.get("source_type") == "portable":
                rm_btn = QPushButton("Uninstall")
                rm_btn.setObjectName("DangerButton")
                rm_btn.clicked.connect(lambda _c=False, k=spec.tool_id: self.marketplace_tool_action.emit(k, "uninstall"))
                rl.addWidget(rm_btn)
            self._tm_rows_layout.addWidget(row_card)

    def _collect_values(self) -> dict[str, Any]:
        return {
            "sherlock_path": self.sherlock_path_edit.text().strip(),
            "holehe_path": self.holehe_path_edit.text().strip(),
            "phoneinfoga_path": self.phoneinfoga_path_edit.text().strip(),
            "sherlock_timeout": int(self.sherlock_timeout.value()),
            "holehe_timeout": int(self.holehe_timeout.value()),
            "phoneinfoga_timeout": int(self.phoneinfoga_timeout.value()),
            "max_scan_seconds": int(self.max_scan_seconds.value()),
            "proxy_url": self.proxy_edit.text().strip(),
            "sherlock_local_data": self.chk_sherlock_local.isChecked(),
            "sherlock_include_nsfw": self.chk_sherlock_nsfw.isChecked(),
            "holehe_only_used": self.chk_holehe_only_used.isChecked(),
            "holehe_no_password_recovery": self.chk_holehe_no_recovery.isChecked(),
            "phone_enable_local_metadata": self.chk_phone_local.isChecked(),
            "export_directory": self.export_dir_edit.text().strip() or DEFAULT_SETTINGS["export_directory"],
            "auto_open_export": self.chk_auto_open.isChecked(),
            "compact_table": self.chk_compact.isChecked(),
            "auto_install_on_startup": self.chk_auto_install.isChecked(),
        }

    def _save(self) -> None:
        values = self._collect_values()
        self.db.update_settings(values)
        self.settings_saved.emit(values)
        self.toast_requested.emit("Settings saved. Re-checking modules...", "check_circle")

    def _reset_defaults(self) -> None:
        self._apply_values(DEFAULT_SETTINGS)
        self.toast_requested.emit("Defaults loaded. Click Save Settings to apply.", "refresh")

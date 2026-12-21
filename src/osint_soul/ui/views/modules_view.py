"""Central Modules view listing core + installed Marketplace tools with integrated terminal."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...installer import list_installed_marketplace_tools, load_manifest
from ...marketplace_catalog import MarketplaceToolSpec
from ...models import ToolAvailability, ToolId, ToolInfo
from ..icons import get_icon, icon_size, render_svg_pixmap
from ..widgets import Divider, GlassCard, StatusBadge, open_safe_url
from .terminal_panel import TerminalPanel

_CORE_TEMPLATES: dict[ToolId, list[tuple[str, str]]] = {
    ToolId.SHERLOCK: [
        ("Single-site check (GitHub)", "octocat --site GitHub --print-found --no-color"),
        ("Standard username scan", "octocat --print-found --no-color"),
        ("Show version", "--version"),
    ],
    ToolId.HOLEHE: [
        ("Email check (used only)", "example@gmail.com --only-used --no-color --no-clear"),
        ("Email check (full output)", "example@gmail.com --no-color --no-clear"),
        ("Show help", "--help"),
    ],
    ToolId.PHONEINFOGA: [
        ("Scan phone number", "scan -n +14155552671"),
        ("Show version", "version"),
        ("Show help", "--help"),
    ],
}


class ModuleCard(GlassCard):
    """Card presenting status, version, executable path, Launch, and Repair/Update actions."""

    launch_requested = Signal(str, str, list, str, str)  # name, exe, templates, python_path, cwd
    action_requested = Signal(str, str)  # tool_id, action

    def __init__(self, icon_name: str, is_core: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)
        self.homepage_url = ""
        self._tool_key = ""
        self._exe_path = ""
        self._python_path = ""
        self._cwd = ""
        self._display_name = ""
        self._templates: list[tuple[str, str]] = []
        self._is_core = is_core

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(12)

        icon_box = GlassCard(subtle=True)
        icon_box.setFixedSize(38, 38)
        ib_lay = QVBoxLayout(icon_box)
        ib_lay.setContentsMargins(0, 0, 0, 0)
        ib_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label = QLabel()
        self.icon_label.setPixmap(render_svg_pixmap(icon_name, "#ffffff", 18))
        ib_lay.addWidget(self.icon_label)
        top.addWidget(icon_box)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.name_label = QLabel("")
        self.name_label.setStyleSheet("color: #ffffff; font-size: 15px; font-weight: 600;")
        self.desc_label = QLabel("")
        self.desc_label.setObjectName("SecondaryLabel")
        self.desc_label.setWordWrap(True)
        title_col.addWidget(self.name_label)
        title_col.addWidget(self.desc_label)
        top.addLayout(title_col, 1)

        self.badge = StatusBadge("CHECKING", "muted")
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)

        lay.addWidget(Divider())

        self.meta_label = QLabel("")
        self.meta_label.setWordWrap(True)
        self.meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.meta_label.setStyleSheet("color: #d4d4d8; font-size: 12px;")
        lay.addWidget(self.meta_label)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self.license_label = QLabel("")
        self.license_label.setObjectName("MutedLabel")
        bottom.addWidget(self.license_label, 1)

        self.repo_btn = QPushButton("Repo")
        self.repo_btn.setObjectName("GhostButton")
        self.repo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.repo_btn.clicked.connect(lambda: open_safe_url(self.homepage_url))
        bottom.addWidget(self.repo_btn)

        self.action_btn = QPushButton("Repair")
        self.action_btn.setObjectName("GhostButton")
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.clicked.connect(self._on_action)
        bottom.addWidget(self.action_btn)

        self.launch_btn = QPushButton("Launch in Terminal")
        self.launch_btn.setObjectName("PrimaryButton")
        self.launch_btn.setIcon(get_icon("play", "#09090b", 12, "#09090b"))
        self.launch_btn.setIconSize(icon_size(11))
        self.launch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launch_btn.clicked.connect(self._on_launch)
        bottom.addWidget(self.launch_btn)
        lay.addLayout(bottom)

    def _on_action(self) -> None:
        if not self._exe_path:
            self.action_requested.emit(self._tool_key, "install")
        else:
            self.action_requested.emit(self._tool_key, "repair")

    def _on_launch(self) -> None:
        if self._exe_path:
            self.launch_requested.emit(
                self._display_name,
                self._exe_path,
                self._templates,
                self._python_path,
                self._cwd,
            )

    def update_core_info(self, info: ToolInfo) -> None:
        self._tool_key = info.tool_id.value
        self._display_name = info.display_name
        self._exe_path = info.executable_path
        self._cwd = info.install_dir
        self._python_path = ""
        self._templates = list(_CORE_TEMPLATES.get(info.tool_id, []))
        self.homepage_url = info.homepage
        self.name_label.setText(info.display_name)
        self.desc_label.setText(info.description)
        self.license_label.setText(f"Core  •  {info.license_name}  •  {info.input_type.value.upper()}")

        if info.availability == ToolAvailability.READY:
            self.badge.set_variant("ready", "READY")
            self.meta_label.setText(
                f"Version: {info.version or 'Detected'}\nExecutable: {info.executable_path}"
            )
            self.action_btn.setText("Repair / Update")
            self.launch_btn.setEnabled(True)
        elif info.availability == ToolAvailability.ERROR:
            self.badge.set_variant("error", "ERROR")
            self.meta_label.setText(f"Status: {info.status_message}\nExecutable: {info.executable_path or '—'}")
            self.action_btn.setText("Repair")
            self.launch_btn.setEnabled(False)
        else:
            self.badge.set_variant("warn", "NOT INSTALLED")
            self.meta_label.setText(f"Status: {info.status_message}\n{info.install_hint}")
            self.action_btn.setText("Install")
            self.launch_btn.setEnabled(False)

    def update_marketplace_info(self, spec: MarketplaceToolSpec, info: dict, manifest_entry: dict) -> None:
        self._tool_key = spec.tool_id
        self._display_name = spec.name
        self._exe_path = info.get("executable_path", "")
        self._python_path = str(manifest_entry.get("python_path", ""))
        self._cwd = info.get("install_dir", "")
        self._templates = list(spec.templates)
        self.homepage_url = spec.repo_url
        self.name_label.setText(spec.name)
        self.desc_label.setText(spec.description)
        self.license_label.setText(f"Marketplace  •  {spec.category}  •  {spec.license_name}")
        self.badge.set_variant("ready", "INSTALLED")
        self.meta_label.setText(
            f"Version: {info.get('version') or 'Installed'}\nExecutable: {self._exe_path}"
        )
        self.action_btn.setText("Update")
        self.launch_btn.setEnabled(bool(self._exe_path))


class ModulesView(QWidget):
    """Unified Modules hub with core tools, installed Marketplace tools, and integrated terminal."""

    recheck_requested = Signal()
    open_settings_requested = Signal()
    core_action_requested = Signal(str, str)  # tool_id, action
    marketplace_action_requested = Signal(str, str)  # tool_id, action
    toast_requested = Signal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._core_infos: dict[ToolId, ToolInfo] = {}
        self._mkt_cards: list[ModuleCard] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 20, 28, 14)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel("Modules & Integrated Terminal")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Manage core engines and installed Marketplace tools. Launch any module directly in the integrated terminal."
        )
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)
        col.addWidget(title)
        col.addWidget(sub)
        hdr.addLayout(col, 1)

        self.settings_btn = QPushButton("Tool Manager")
        self.settings_btn.setObjectName("GhostButton")
        self.settings_btn.setIcon(get_icon("settings", "#e4e4e7", 14))
        self.settings_btn.setIconSize(icon_size(13))
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self.open_settings_requested.emit)
        hdr.addWidget(self.settings_btn)

        self.recheck_btn = QPushButton("Re-check All")
        self.recheck_btn.setObjectName("PrimaryButton")
        self.recheck_btn.setIcon(get_icon("refresh", "#09090b", 14, "#09090b"))
        self.recheck_btn.setIconSize(icon_size(13))
        self.recheck_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.recheck_btn.clicked.connect(self.recheck_requested.emit)
        hdr.addWidget(self.recheck_btn)
        root.addLayout(hdr)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(8)

        # Scrollable cards area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.cards_layout = QVBoxLayout(container)
        self.cards_layout.setContentsMargins(0, 2, 6, 8)
        self.cards_layout.setSpacing(10)

        core_lbl = QLabel("CORE MODULES")
        core_lbl.setObjectName("StatLabel")
        self.cards_layout.addWidget(core_lbl)

        self.core_cards: dict[ToolId, ModuleCard] = {
            ToolId.SHERLOCK: ModuleCard("user", is_core=True),
            ToolId.HOLEHE: ModuleCard("mail", is_core=True),
            ToolId.PHONEINFOGA: ModuleCard("phone", is_core=True),
        }
        for card in self.core_cards.values():
            card.launch_requested.connect(self._launch_in_terminal)
            card.action_requested.connect(self.core_action_requested.emit)
            self.cards_layout.addWidget(card)

        self.mkt_header = QLabel("INSTALLED MARKETPLACE MODULES")
        self.mkt_header.setObjectName("StatLabel")
        self.cards_layout.addSpacing(6)
        self.cards_layout.addWidget(self.mkt_header)

        self.mkt_host_layout = QVBoxLayout()
        self.mkt_host_layout.setSpacing(10)
        self.cards_layout.addLayout(self.mkt_host_layout)

        self.mkt_empty = QLabel("No Marketplace tools installed yet. Visit Marketplace to add more modules.")
        self.mkt_empty.setObjectName("MutedLabel")
        self.cards_layout.addWidget(self.mkt_empty)

        self.cards_layout.addStretch(1)
        scroll.setWidget(container)
        splitter.addWidget(scroll)

        # Integrated terminal dock
        self.terminal = TerminalPanel()
        self.terminal.toast_requested.connect(self.toast_requested.emit)
        splitter.addWidget(self.terminal)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        root.addWidget(splitter, 1)
        self.refresh_marketplace_modules()

    def set_checking(self, checking: bool) -> None:
        self.recheck_btn.setEnabled(not checking)
        self.recheck_btn.setText("Checking..." if checking else "Re-check All")

    def update_tool_infos(self, infos: dict[ToolId, ToolInfo]) -> None:
        self._core_infos = dict(infos)
        for tool_id, card in self.core_cards.items():
            if tool_id in infos:
                card.update_core_info(infos[tool_id])

    def refresh_marketplace_modules(self) -> None:
        for old_card in self._mkt_cards:
            self.mkt_host_layout.removeWidget(old_card)
            old_card.deleteLater()
        self._mkt_cards.clear()

        manifest = load_manifest()
        installed = list_installed_marketplace_tools()
        self.mkt_empty.setVisible(len(installed) == 0)
        for spec, info in installed:
            card = ModuleCard(spec.icon_name, is_core=False)
            card.update_marketplace_info(spec, info, manifest.get(spec.tool_id, {}))
            card.launch_requested.connect(self._launch_in_terminal)
            card.action_requested.connect(self.marketplace_action_requested.emit)
            self.mkt_host_layout.addWidget(card)
            self._mkt_cards.append(card)

    def launch_marketplace_tool(self, tool_id: str) -> None:
        manifest = load_manifest()
        for spec, info in list_installed_marketplace_tools():
            if spec.tool_id == tool_id:
                entry = manifest.get(spec.tool_id, {})
                self._launch_in_terminal(
                    spec.name,
                    info.get("executable_path", ""),
                    list(spec.templates),
                    str(entry.get("python_path", "")),
                    info.get("install_dir", ""),
                )
                return

    def _launch_in_terminal(
        self,
        name: str,
        exe_path: str,
        templates: list,
        python_path: str,
        cwd: str,
    ) -> None:
        self.terminal.load_tool(name, exe_path, templates, python_path=python_path, cwd=cwd)
        self.terminal.args_input.setFocus()
        self.toast_requested.emit(f"Loaded {name} in Integrated Terminal.", "play")

    def shutdown(self) -> None:
        self.terminal.shutdown()

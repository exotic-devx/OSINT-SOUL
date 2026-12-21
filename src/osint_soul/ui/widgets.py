"""Reusable liquid-glass UI components for OSINT SOUL."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..models import ResultStatus, SearchResult
from .animations import pulse_widget_temporarily
from .icons import get_icon, icon_size, render_svg_pixmap


class GlassCard(QFrame):
    """Rounded translucent panel with subtle border."""

    def __init__(self, subtle: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GlassCardSubtle" if subtle else "GlassCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)


class StatusBadge(QLabel):
    """Compact pill badge with dynamic visual variants."""

    def __init__(self, text: str = "", variant: str = "muted", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("StatusBadge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(26)
        self.set_variant(variant)

    def set_variant(self, variant: str, text: str | None = None) -> None:
        if text is not None:
            self.setText(text)
        self.setProperty("variant", variant)
        self.style().unpolish(self)
        self.style().polish(self)


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Divider")
        self.setFixedHeight(1)
        self.setStyleSheet(
            "background-color: rgba(255, 255, 255, 0.09); border: none; margin: 0px;"
        )


class StatCard(GlassCard):
    """Small metric card displaying a key KPI with monochrome SVG icon."""

    def __init__(self, label: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(subtle=True, parent=parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(render_svg_pixmap(icon_name, "#d4d4d8", 20))
        icon_lbl.setFixedSize(28, 28)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.value_label = QLabel("0")
        self.value_label.setObjectName("StatValue")
        self.title_label = QLabel(label.upper())
        self.title_label.setObjectName("StatLabel")
        text_col.addWidget(self.value_label)
        text_col.addWidget(self.title_label)
        layout.addLayout(text_col, 1)

    def set_value(self, value: str | int) -> None:
        self.value_label.setText(str(value))


class EmptyStateWidget(QWidget):
    """Minimal monochrome placeholder when a table or view has no records."""

    def __init__(self, icon_name: str, title: str, subtitle: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)
        layout.setContentsMargins(24, 36, 24, 36)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(render_svg_pixmap(icon_name, "#52525b", 40))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        title_lbl = QLabel(title)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet("color: #d4d4d8; font-size: 15px; font-weight: 600;")
        layout.addWidget(title_lbl)

        sub_lbl = QLabel(subtitle)
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setWordWrap(True)
        sub_lbl.setMaximumWidth(460)
        sub_lbl.setStyleSheet("color: #71717a; font-size: 12px;")
        layout.addWidget(sub_lbl)


class ToastNotification(QFrame):
    """Subtle floating bottom notification chip."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("GlassCard")
        self.setStyleSheet(
            """
            QFrame#GlassCard {
                background-color: rgba(24, 24, 30, 0.96);
                border: 1px solid rgba(255, 255, 255, 0.25);
                border-radius: 10px;
            }
            """
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(8)
        self.icon_label = QLabel()
        self.msg_label = QLabel("")
        self.msg_label.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 500;")
        layout.addWidget(self.icon_label)
        layout.addWidget(self.msg_label)
        self.hide()

    def show_message(self, message: str, icon_name: str = "check_circle") -> None:
        self.icon_label.setPixmap(render_svg_pixmap(icon_name, "#f4f4f5", 15))
        self.msg_label.setText(message)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            x = (parent.width() - self.width()) // 2
            y = parent.height() - self.height() - 42
            self.move(max(16, x), max(16, y))
        pulse_widget_temporarily(self, delay_ms=2200)


class SidebarNavButton(QPushButton):
    """Sidebar navigation item with custom SVG icon."""

    def __init__(self, text: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIcon(get_icon(icon_name, "#a1a1aa", 18, "#ffffff"))
        self.setIconSize(icon_size(18))
        self.setMinimumHeight(40)


def status_display_meta(status: str) -> tuple[str, str, QColor]:
    """Return (label, badge_variant, text_color) for a result status."""
    mapping = {
        ResultStatus.FOUND.value: ("FOUND", "found", QColor("#ffffff")),
        ResultStatus.INFO.value: ("METADATA", "muted", QColor("#d4d4d8")),
        ResultStatus.NOT_FOUND.value: ("NOT FOUND", "muted", QColor("#71717a")),
        ResultStatus.RATE_LIMITED.value: ("RATE LIMIT", "warn", QColor("#fde68a")),
        ResultStatus.ERROR.value: ("ERROR", "error", QColor("#fca5a5")),
    }
    return mapping.get(status, (status.upper(), "muted", QColor("#a1a1aa")))


def open_safe_url(url: str) -> bool:
    """Open only http/https URLs in the user's default browser."""
    clean = (url or "").strip()
    if not clean.startswith(("http://", "https://")):
        return False
    return QDesktopServices.openUrl(QUrl(clean))

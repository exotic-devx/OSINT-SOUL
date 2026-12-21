"""Dark liquid-glass design system and stylesheet for OSINT SOUL."""

from __future__ import annotations

PALETTE = {
    "bg_obsidian": "#060608",
    "bg_charcoal": "#0d0d10",
    "bg_sidebar": "#0a0a0d",
    "surface_glass": "rgba(255, 255, 255, 0.042)",
    "surface_glass_hover": "rgba(255, 255, 255, 0.075)",
    "surface_glass_strong": "rgba(255, 255, 255, 0.095)",
    "surface_input": "rgba(18, 18, 22, 0.88)",
    "border_subtle": "rgba(255, 255, 255, 0.10)",
    "border_bright": "rgba(255, 255, 255, 0.24)",
    "border_glow": "rgba(255, 255, 255, 0.36)",
    "text_primary": "#f5f5f7",
    "text_secondary": "#a1a1aa",
    "text_muted": "#71717a",
    "accent_white": "#ffffff",
    "ok_text": "#f4f4f5",
    "ok_bg": "rgba(255, 255, 255, 0.14)",
    "warn_text": "#fde68a",
    "warn_bg": "rgba(250, 204, 21, 0.12)",
    "err_text": "#fca5a5",
    "err_bg": "rgba(248, 113, 113, 0.12)",
}

APP_QSS = """
/* ── Global base ─────────────────────────────────────────────── */
QWidget {
    background-color: transparent;
    color: #f5f5f7;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    selection-background-color: rgba(255, 255, 255, 0.22);
    selection-color: #ffffff;
}

QMainWindow, QWidget#RootWindow {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 1,
        stop: 0 #09090c,
        stop: 0.45 #060608,
        stop: 1 #0c0c10
    );
}

/* ── Sidebar ─────────────────────────────────────────────────── */
QFrame#Sidebar {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 rgba(20, 20, 26, 0.92),
        stop: 1 rgba(10, 10, 14, 0.96)
    );
    border-right: 1px solid rgba(255, 255, 255, 0.08);
}

QLabel#BrandTitle {
    color: #ffffff;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 1.8px;
}

QLabel#BrandSubtitle {
    color: #71717a;
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 0.7px;
}

QPushButton#NavButton {
    text-align: left;
    padding: 10px 14px;
    border-radius: 10px;
    border: 1px solid transparent;
    background-color: transparent;
    color: #a1a1aa;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: rgba(255, 255, 255, 0.055);
    color: #f4f4f5;
    border: 1px solid rgba(255, 255, 255, 0.07);
}

QPushButton#NavButton:checked {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 rgba(255, 255, 255, 0.14),
        stop: 1 rgba(255, 255, 255, 0.05)
    );
    color: #ffffff;
    font-weight: 600;
    border: 1px solid rgba(255, 255, 255, 0.22);
}

/* ── Glass Cards ─────────────────────────────────────────────── */
QFrame#GlassCard {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 rgba(255, 255, 255, 0.062),
        stop: 1 rgba(255, 255, 255, 0.028)
    );
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 16px;
}

QFrame#GlassCardSubtle {
    background-color: rgba(255, 255, 255, 0.032);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
}

QFrame#SidebarFooter {
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 12px;
}

QFrame#Divider {
    background-color: rgba(255, 255, 255, 0.08);
    border: none;
    max-height: 1px;
    min-height: 1px;
}

/* ── Typography ──────────────────────────────────────────────── */
QLabel#PageTitle {
    color: #ffffff;
    font-size: 24px;
    font-weight: 600;
    letter-spacing: -0.3px;
}

QLabel#PageSubtitle {
    color: #a1a1aa;
    font-size: 13px;
}

QLabel#SectionTitle {
    color: #f4f4f5;
    font-size: 14px;
    font-weight: 600;
}

QLabel#MutedLabel {
    color: #71717a;
    font-size: 12px;
}

QLabel#SecondaryLabel {
    color: #a1a1aa;
    font-size: 12px;
}

QLabel#StatValue {
    color: #ffffff;
    font-size: 22px;
    font-weight: 600;
}

QLabel#StatLabel {
    color: #8e8e98;
    font-size: 11px;
    font-weight: 500;
    letter-spacing: 0.7px;
}

/* ── Badges ──────────────────────────────────────────────────── */
QLabel#StatusBadge {
    padding: 3px 12px;
    min-height: 18px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.4px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background-color: rgba(255, 255, 255, 0.07);
    color: #e4e4e7;
}

QLabel#StatusBadge[variant="ready"],
QLabel#StatusBadge[variant="found"] {
    background-color: rgba(255, 255, 255, 0.15);
    border: 1px solid rgba(255, 255, 255, 0.36);
    color: #ffffff;
}

QLabel#StatusBadge[variant="warn"] {
    background-color: rgba(250, 204, 21, 0.12);
    border: 1px solid rgba(250, 204, 21, 0.35);
    color: #fde68a;
}

QLabel#StatusBadge[variant="error"] {
    background-color: rgba(248, 113, 113, 0.12);
    border: 1px solid rgba(248, 113, 113, 0.35);
    color: #fca5a5;
}

QLabel#StatusBadge[variant="muted"] {
    background-color: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.10);
    color: #a1a1aa;
}

/* ── Inputs ──────────────────────────────────────────────────── */
QLineEdit, QSpinBox, QComboBox {
    background-color: rgba(16, 16, 20, 0.92);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 10px;
    padding: 8px 12px;
    color: #f5f5f7;
    font-size: 13px;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 1px solid rgba(255, 255, 255, 0.45);
    background-color: rgba(22, 22, 28, 0.98);
}

QLineEdit#UnifiedSearchInput {
    background-color: rgba(14, 14, 18, 0.96);
    border: 1px solid rgba(255, 255, 255, 0.18);
    border-radius: 12px;
    padding: 12px 16px;
    font-size: 15px;
    color: #ffffff;
}

QLineEdit#UnifiedSearchInput:focus {
    border: 1px solid rgba(255, 255, 255, 0.55);
    background-color: rgba(20, 20, 26, 1.0);
}

QComboBox::drop-down {
    border: none;
    width: 26px;
}

QComboBox QAbstractItemView {
    background-color: #131318;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 8px;
    color: #f4f4f5;
    selection-background-color: rgba(255, 255, 255, 0.14);
    selection-color: #ffffff;
    outline: none;
    padding: 4px;
}

QSpinBox::up-button, QSpinBox::down-button {
    width: 20px;
    border: none;
    background: transparent;
}

/* ── Buttons ─────────────────────────────────────────────────── */
QPushButton#PrimaryButton {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #ffffff,
        stop: 1 #d4d4d8
    );
    color: #09090b;
    border: 1px solid #ffffff;
    border-radius: 10px;
    padding: 9px 18px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background: #ffffff;
    border: 1px solid #ffffff;
}

QPushButton#PrimaryButton:pressed {
    background: #d4d4d8;
}

QPushButton#PrimaryButton:disabled {
    background: rgba(255, 255, 255, 0.12);
    color: rgba(255, 255, 255, 0.35);
    border: 1px solid rgba(255, 255, 255, 0.08);
}

QPushButton#GhostButton {
    background-color: rgba(255, 255, 255, 0.05);
    color: #e4e4e7;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    padding: 7px 13px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#GhostButton:hover {
    background-color: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.24);
    color: #ffffff;
}

QPushButton#GhostButton:pressed {
    background-color: rgba(255, 255, 255, 0.14);
}

QPushButton#GhostButton:disabled {
    color: #52525b;
    border: 1px solid rgba(255, 255, 255, 0.06);
    background-color: rgba(255, 255, 255, 0.02);
}

QPushButton#DangerButton {
    background-color: rgba(248, 113, 113, 0.10);
    color: #fca5a5;
    border: 1px solid rgba(248, 113, 113, 0.30);
    border-radius: 10px;
    padding: 8px 15px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#DangerButton:hover {
    background-color: rgba(248, 113, 113, 0.20);
    border: 1px solid rgba(248, 113, 113, 0.55);
    color: #fee2e2;
}

QPushButton#PillToggle {
    background-color: rgba(255, 255, 255, 0.04);
    color: #a1a1aa;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 14px;
    padding: 5px 13px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#PillToggle:hover {
    color: #f4f4f5;
    border: 1px solid rgba(255, 255, 255, 0.22);
    background-color: rgba(255, 255, 255, 0.07);
}

QPushButton#PillToggle:checked {
    background-color: rgba(255, 255, 255, 0.16);
    color: #ffffff;
    border: 1px solid rgba(255, 255, 255, 0.42);
    font-weight: 600;
}

/* ── Checkboxes ──────────────────────────────────────────────── */
QCheckBox {
    spacing: 8px;
    color: #d4d4d8;
    font-size: 13px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid rgba(255, 255, 255, 0.22);
    background-color: rgba(255, 255, 255, 0.04);
}

QCheckBox::indicator:checked {
    background-color: #f4f4f5;
    border: 1px solid #ffffff;
    image: url("__CHECK_ICON_PATH__");
}

/* ── Tables ──────────────────────────────────────────────────── */
QTableView, QTableWidget {
    background-color: transparent;
    border: none;
    gridline-color: rgba(255, 255, 255, 0.05);
    alternate-background-color: rgba(255, 255, 255, 0.018);
    outline: none;
}

QTableView::item, QTableWidget::item {
    padding: 8px 10px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
    color: #e4e4e7;
}

QTableView::item:selected, QTableWidget::item:selected {
    background-color: rgba(255, 255, 255, 0.11);
    color: #ffffff;
}

QHeaderView::section {
    background-color: rgba(255, 255, 255, 0.035);
    color: #a1a1aa;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.10);
    padding: 9px 10px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}

QHeaderView::section:hover {
    color: #ffffff;
    background-color: rgba(255, 255, 255, 0.06);
}

/* ── Progress Bar ────────────────────────────────────────────── */
QProgressBar {
    background-color: rgba(255, 255, 255, 0.06);
    border: none;
    border-radius: 3px;
    max-height: 5px;
    min-height: 5px;
    text-align: center;
}

QProgressBar::chunk {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 rgba(255, 255, 255, 0.35),
        stop: 0.5 #ffffff,
        stop: 1 rgba(255, 255, 255, 0.35)
    );
    border-radius: 3px;
}

/* ── Scrollbars ──────────────────────────────────────────────── */
QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 0.16);
    border-radius: 4px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: rgba(255, 255, 255, 0.30);
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0px;
}

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 2px;
}

QScrollBar::handle:horizontal {
    background: rgba(255, 255, 255, 0.16);
    border-radius: 4px;
    min-width: 30px;
}

QScrollBar::handle:horizontal:hover {
    background: rgba(255, 255, 255, 0.30);
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
    width: 0px;
}

/* ── Status bar & Tooltips ───────────────────────────────────── */
QStatusBar {
    background-color: rgba(8, 8, 11, 0.96);
    border-top: 1px solid rgba(255, 255, 255, 0.07);
    color: #8e8e98;
    font-size: 11px;
    padding: 2px 10px;
}

QToolTip {
    background-color: #16161b;
    color: #f4f4f5;
    border: 1px solid rgba(255, 255, 255, 0.18);
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}

QMessageBox {
    background-color: #101014;
}

QMenu {
    background-color: #141419;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 10px;
    padding: 5px;
    color: #f4f4f5;
}

QMenu::item {
    padding: 7px 14px;
    border-radius: 6px;
}

QMenu::item:selected {
    background-color: rgba(255, 255, 255, 0.12);
    color: #ffffff;
}
"""


def build_stylesheet() -> str:
    """Return APP_QSS with resolved local icon asset paths."""
    from ..config import ICONS_DIR

    check_path = (ICONS_DIR / "check_dark.svg").as_posix()
    return APP_QSS.replace("__CHECK_ICON_PATH__", check_path)


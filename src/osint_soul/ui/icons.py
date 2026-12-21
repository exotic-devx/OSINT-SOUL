"""Cached SVG icon renderer and official logo loader (aspect-ratio preserved)."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..config import APP_LOGO_PATH, ICONS_DIR


@lru_cache(maxsize=128)
def render_svg_pixmap(name: str, color: str = "#f4f4f5", size: int = 20) -> QPixmap:
    """Render an SVG icon from assets/icons/<name>.svg tinted to `color`."""
    path = ICONS_DIR / f"{name}.svg"
    if not path.is_file():
        empty = QPixmap(size, size)
        empty.fill(Qt.GlobalColor.transparent)
        return empty

    raw_svg = path.read_text(encoding="utf-8")
    tinted = raw_svg.replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(tinted.encode("utf-8")))

    scale = 2
    px = QPixmap(size * scale, size * scale)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    px.setDevicePixelRatio(scale)
    return px


@lru_cache(maxsize=16)
def load_logo_pixmap(max_size: int = 44, corner_radius: int = 8) -> QPixmap:
    """Load the official logo_osint image preserving aspect ratio, with optional rounded mask."""
    if not APP_LOGO_PATH.is_file():
        return render_svg_pixmap("brand_soul", "#ffffff", max_size)

    raw = QPixmap(str(APP_LOGO_PATH))
    if raw.isNull():
        return render_svg_pixmap("brand_soul", "#ffffff", max_size)

    scale = 2
    target = max_size * scale
    scaled = raw.scaled(
        target,
        target,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    if corner_radius <= 0:
        scaled.setDevicePixelRatio(scale)
        return scaled

    rounded = QPixmap(scaled.size())
    rounded.fill(Qt.GlobalColor.transparent)
    painter = QPainter(rounded)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    clip = QPainterPath()
    clip.addRoundedRect(
        QRectF(0, 0, scaled.width(), scaled.height()),
        corner_radius * scale,
        corner_radius * scale,
    )
    painter.setClipPath(clip)
    painter.drawPixmap(0, 0, scaled)
    painter.end()
    rounded.setDevicePixelRatio(scale)
    return rounded


def get_icon(name: str, color: str = "#e4e4e7", size: int = 20, active_color: str = "#ffffff") -> QIcon:
    """Return a QIcon with normal and active/selected tint variants."""
    icon = QIcon()
    icon.addPixmap(render_svg_pixmap(name, color, size), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(render_svg_pixmap(name, active_color, size), QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(render_svg_pixmap(name, active_color, size), QIcon.Mode.Active, QIcon.State.Off)
    icon.addPixmap(render_svg_pixmap(name, "#52525b", size), QIcon.Mode.Disabled, QIcon.State.Off)
    return icon


def icon_size(px: int = 18) -> QSize:
    return QSize(px, px)

"""Lightweight, smooth Qt animations tuned for 8 GB RAM laptops."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QWidget


def fade_in_widget(widget: QWidget, duration_ms: int = 160) -> QPropertyAnimation:
    """Apply a short, clean fade-in transition and remove the effect afterwards.

    Removing the QGraphicsOpacityEffect when finished keeps text/tables crisp
    and avoids permanent offscreen compositor buffers on 8 GB RAM machines.
    """
    prev = getattr(widget, "_fade_anim", None)
    if isinstance(prev, QPropertyAnimation):
        prev.stop()
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
    effect.setOpacity(0.35)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.35)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _cleanup() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)

    anim.finished.connect(_cleanup)
    anim.start()
    widget._fade_anim = anim  # type: ignore[attr-defined]
    return anim


def apply_subtle_glow(widget: QWidget, blur_radius: float = 24.0, alpha: int = 38) -> None:
    """Attach a restrained white ambient glow to key focal cards/buttons."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur_radius)
    shadow.setOffset(0, 0)
    shadow.setColor(QColor(255, 255, 255, alpha))
    widget.setGraphicsEffect(shadow)


def pulse_widget_temporarily(widget: QWidget, delay_ms: int = 2200) -> None:
    """Fade a transient toast widget in, wait, then fade out and hide."""
    widget.show()
    widget.raise_()
    fade_in_widget(widget, duration_ms=160)

    def _fade_out() -> None:
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            widget.hide()
            return
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(220)
        anim.setStartValue(effect.opacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(widget.hide)
        anim.start()
        widget._fade_anim = anim  # type: ignore[attr-defined]

    QTimer.singleShot(delay_ms, _fade_out)

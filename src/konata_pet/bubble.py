"""Floating translucent anime-style speech bubble widget."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class SpeechBubbleWidget(QWidget):
    """A click-through, non-focusing speech bubble positioned above the pet."""

    PADDING_X = 14
    PADDING_Y = 10
    TAIL_HEIGHT = 10
    RADIUS = 13
    MAX_TEXT_WIDTH = 220

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._text: str = ""
        self._tail_offset_x: float = 0.5  # Normalized 0..1 position of tail pointer
        self._font = QFont("Microsoft YaHei UI", 10)
        self._font.setWeight(QFont.Weight.Medium)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._start_fade_out)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(260)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)

    def set_always_on_top(self, enabled: bool) -> None:
        was_visible = self.isVisible()
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if enabled:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if was_visible:
            self.show()

    def show_message(self, text: str, duration_ms: int = 4200) -> None:
        """Display text with auto fade-out after duration_ms."""
        cleaned = text.strip()
        if not cleaned:
            return
        self._text = cleaned
        self._fade_anim.stop()
        self.setWindowOpacity(1.0)
        self._update_size()
        self.update()
        self.show()
        self._hide_timer.start(max(1200, duration_ms))

    def hide_immediately(self) -> None:
        self._hide_timer.stop()
        self._fade_anim.stop()
        self.hide()

    def reposition_above(self, pet_rect: QRect, screen_rect: QRect) -> None:
        """Keep the bubble neatly floating above the pet's head inside screen bounds."""
        if not self.isVisible():
            return
        pet_center_x = pet_rect.center().x()
        desired_x = pet_center_x - self.width() // 2
        desired_y = pet_rect.top() - self.height() + 18

        clamped_x = max(screen_rect.left() + 8, min(screen_rect.right() - self.width() - 8, desired_x))
        clamped_y = max(screen_rect.top() + 8, desired_y)

        # Aim the tail tip toward the pet center even when clamped near screen edge
        rel_x = (pet_center_x - clamped_x) / max(1, self.width())
        self._tail_offset_x = max(0.16, min(0.84, rel_x))

        self.move(QPoint(clamped_x, clamped_y))
        self.update()

    def _update_size(self) -> None:
        metrics = QFontMetrics(self._font)
        text_rect = metrics.boundingRect(
            QRect(0, 0, self.MAX_TEXT_WIDTH, 400),
            Qt.TextFlag.TextWordWrap,
            self._text,
        )
        w = max(72, text_rect.width() + self.PADDING_X * 2 + 8)
        h = text_rect.height() + self.PADDING_Y * 2 + self.TAIL_HEIGHT + 6
        self.resize(w, h)

    def _start_fade_out(self) -> None:
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        if self.windowOpacity() <= 0.02:
            self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._text:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = 3.0
        body_h = self.height() - self.TAIL_HEIGHT - margin * 2
        body_rect = QRectF(margin, margin, self.width() - margin * 2, body_h)

        # Build speech bubble path with rounded body + bottom tail
        tail_cx = body_rect.left() + body_rect.width() * self._tail_offset_x
        tail_half_w = 7.0
        tail_tip_y = body_rect.bottom() + self.TAIL_HEIGHT - 1.0

        bubble_path = QPainterPath()
        bubble_path.addRoundedRect(body_rect, self.RADIUS, self.RADIUS)

        tail_path = QPainterPath()
        tail_path.moveTo(tail_cx - tail_half_w, body_rect.bottom() - 1.5)
        tail_path.lineTo(tail_cx, tail_tip_y)
        tail_path.lineTo(tail_cx + tail_half_w, body_rect.bottom() - 1.5)
        tail_path.closeSubpath()

        combined = bubble_path.united(tail_path)

        # Soft subtle drop shadow
        painter.save()
        painter.translate(0, 1.5)
        painter.fillPath(combined, QColor(36, 62, 108, 35))
        painter.restore()

        # Konata winter palette: warm cream fill + cobalt-blue anime outline
        painter.setBrush(QColor(255, 253, 246, 245))
        painter.setPen(QPen(QColor(74, 137, 220, 235), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(combined)

        # Text
        painter.setFont(self._font)
        painter.setPen(QColor(42, 54, 72))
        text_rect = body_rect.adjusted(self.PADDING_X, self.PADDING_Y - 2, -self.PADDING_X, -self.PADDING_Y + 2)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            self._text,
        )

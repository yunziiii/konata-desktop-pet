"""Compact translucent floating task-progress HUD pill for active AGY / parallel tasks."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class TaskHudWidget(QWidget):
    """Non-focusing, click-through compact status pill showing active task progress."""

    PADDING_X = 11
    PADDING_Y = 5
    DOT_RADIUS = 4.0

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
        self._accent = QColor(74, 137, 220)
        self._pulse_phase: int = 0
        self._font = QFont("Microsoft YaHei UI", 9)
        self._font.setWeight(QFont.Weight.DemiBold)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(450)
        self._pulse_timer.timeout.connect(self._tick_pulse)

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

    def set_status(self, text: str, *, level: int = 1, activity: str = "") -> None:
        """Update displayed HUD text and accent color, or hide when text is empty."""
        cleaned = text.strip()
        if not cleaned:
            self.hide_hud()
            return

        self._text = cleaned
        if activity in ("oops", "error"):
            self._accent = QColor(229, 83, 83)  # Coral red
        elif activity == "asking":
            self._accent = QColor(235, 168, 45)  # Warm amber
        elif level >= 3:
            self._accent = QColor(147, 88, 224)  # Overdrive violet
        elif level == 2:
            self._accent = QColor(59, 130, 246)  # Cobalt blue
        else:
            self._accent = QColor(34, 177, 128)  # Active emerald

        self._resize_to_text()
        if not self._pulse_timer.isActive():
            self._pulse_timer.start()
        self.show()
        self.update()

    def hide_hud(self) -> None:
        self._pulse_timer.stop()
        self._text = ""
        self.hide()

    def reposition_near(self, pet_rect: QRect, screen_rect: QRect) -> None:
        """Position cleanly just above Konata's head inside screen bounds."""
        if not self.isVisible():
            return
        cx = pet_rect.center().x()
        desired_x = cx - self.width() // 2
        desired_y = pet_rect.top() - self.height() + 6

        clamped_x = max(screen_rect.left() + 6, min(screen_rect.right() - self.width() - 6, desired_x))
        clamped_y = max(screen_rect.top() + 6, desired_y)
        self.move(QPoint(clamped_x, clamped_y))

    def _resize_to_text(self) -> None:
        metrics = QFontMetrics(self._font)
        text_w = min(280, metrics.horizontalAdvance(self._text))
        text_h = metrics.height()
        dot_space = int(self.DOT_RADIUS * 2 + 8)
        w = text_w + self.PADDING_X * 2 + dot_space + 4
        h = text_h + self.PADDING_Y * 2 + 4
        self.resize(w, h)

    def _tick_pulse(self) -> None:
        self._pulse_phase = (self._pulse_phase + 1) % 2
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._text:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(2.0, 2.0, self.width() - 4.0, self.height() - 4.0)
        radius = rect.height() / 2.0

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        # Soft translucent dark slate pill with crisp accent border
        painter.fillPath(path, QColor(24, 32, 48, 224))
        border_color = QColor(self._accent)
        border_color.setAlpha(210)
        painter.setPen(QPen(border_color, 1.5))
        painter.drawPath(path)

        # Pulsing live indicator dot
        dot_cx = rect.left() + self.PADDING_X + self.DOT_RADIUS
        dot_cy = rect.center().y()
        if self._pulse_phase == 0:
            halo = QColor(self._accent)
            halo.setAlpha(85)
            painter.setBrush(halo)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPoint(int(dot_cx), int(dot_cy)), int(self.DOT_RADIUS + 2.5), int(self.DOT_RADIUS + 2.5))

        painter.setBrush(self._accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPoint(int(dot_cx), int(dot_cy)), int(self.DOT_RADIUS), int(self.DOT_RADIUS))

        # Status text (elided safely if very long)
        painter.setFont(self._font)
        painter.setPen(QColor(245, 249, 255))
        text_left = dot_cx + self.DOT_RADIUS + 7.0
        text_rect = QRectF(text_left, rect.top(), rect.right() - text_left - self.PADDING_X, rect.height())
        elided = QFontMetrics(self._font).elidedText(
            self._text,
            Qt.TextElideMode.ElideRight,
            int(text_rect.width()),
        )
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

"""Adaptive 64-channel electrode map widget."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from core.channels import CHANNELS_64, channel_by_name
from core.types import ChannelDefinition
from ui.styles import COLORS, MONO_FONT


class ElectrodeMap(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(280, 260)
        self._selected: set[str] = set()
        self._analysis_channels: set[str] = set()
        self._bad_channels: set[str] = set()
        self._hovered: str | None = None

    def set_analysis_channels(self, channels: list[str]) -> None:
        self._analysis_channels = {ch.upper() for ch in channels}
        self.update()

    def set_bad_channels(self, channels: list[str]) -> None:
        self._bad_channels = {ch.upper() for ch in channels}
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        width = self.width()
        height = self.height()
        cx, cy = width / 2, height / 2
        radius = min(width, height) * 0.42

        # head circle
        pen = QPen(QColor(COLORS["line"]))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        # nose
        nose_len = radius * 0.12
        painter.drawLine(int(cx), int(cy - radius), int(cx), int(cy - radius - nose_len))

        # ears
        ear_w = radius * 0.08
        painter.drawEllipse(QPointF(cx - radius - ear_w, cy), ear_w, ear_w * 1.3)
        painter.drawEllipse(QPointF(cx + radius + ear_w, cy), ear_w, ear_w * 1.3)

        # electrodes
        for ch in CHANNELS_64:
            x = cx + (ch.x - 0.5) * 2 * radius
            y = cy + (ch.y - 0.5) * 2 * radius
            self._draw_electrode(painter, ch, x, y)

        # hovered label
        if self._hovered:
            painter.setPen(QColor(COLORS["text_primary"]))
            painter.setFont(QFont(MONO_FONT.strip('"').split(",")[0], 10))
            painter.drawText(10, height - 10, f"通道: {self._hovered}")

    def _draw_electrode(self, painter: QPainter, ch: ChannelDefinition, x: float, y: float) -> None:
        name = ch.name.upper()
        is_analysis = name in self._analysis_channels
        is_bad = name in self._bad_channels
        is_hovered = name == self._hovered

        radius = 5 if not is_hovered else 7
        if is_bad:
            color = QColor(COLORS["danger"])
            pen = QPen(color)
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(int(x - radius), int(y - radius), int(x + radius), int(y + radius))
            painter.drawLine(int(x + radius), int(y - radius), int(x - radius), int(y + radius))
        else:
            color = QColor(COLORS["accent"]) if is_analysis else QColor(COLORS["info"])
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(color if is_analysis else Qt.NoBrush))
            if not is_analysis:
                pen = QPen(color)
                pen.setWidth(1.5)
                painter.setPen(pen)
            painter.drawEllipse(QPointF(x, y), radius, radius)

        painter.setPen(QColor(COLORS["text_secondary"]))
        painter.setFont(QFont(MONO_FONT.strip('"').split(",")[0], 7))
        painter.drawText(int(x) + 8, int(y) + 3, ch.name)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        width, height = self.width(), self.height()
        cx, cy = width / 2, height / 2
        radius = min(width, height) * 0.42
        found = None
        for ch in CHANNELS_64:
            x = cx + (ch.x - 0.5) * 2 * radius
            y = cy + (ch.y - 0.5) * 2 * radius
            if (event.position().x() - x) ** 2 + (event.position().y() - y) ** 2 <= 100:
                found = ch.name.upper()
                break
        if found != self._hovered:
            self._hovered = found
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = None
        self.update()

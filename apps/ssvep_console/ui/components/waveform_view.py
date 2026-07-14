"""Multi-channel EEG waveform view."""

from __future__ import annotations

from collections import deque
from typing import Deque, Dict, List

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from core.types import EEGWaveformPacket
from ui.styles import COLORS, MONO_FONT


class WaveformView(QWidget):
    def __init__(self, channels: List[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(300, 180)
        self._channels = [ch.upper() for ch in channels]
        self._buffers: Dict[str, Deque[float]] = {ch: deque(maxlen=500) for ch in self._channels}
        self._gain = 30.0  # pixels per uV approx
        self._paused = False

    def set_channels(self, channels: List[str]) -> None:
        self._channels = [ch.upper() for ch in channels]
        self._buffers = {ch: deque(maxlen=500) for ch in self._channels}
        self.update()

    def append_packet(self, packet: EEGWaveformPacket) -> None:
        if self._paused:
            return
        for sample in packet.samples:
            for i, ch in enumerate(packet.channels):
                key = ch.upper()
                if key in self._buffers:
                    self._buffers[key].append(sample[i])
        self.update()

    def set_paused(self, paused: bool) -> None:
        self._paused = paused

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        width = self.width()
        height = self.height()

        # background
        painter.fillRect(self.rect(), QColor(COLORS["surface_1"]))

        n = len(self._channels)
        if n == 0:
            return
        row_h = height / n

        pen = QPen(QColor(COLORS["line"]))
        pen.setWidth(1)
        painter.setPen(pen)
        for i in range(1, n):
            painter.drawLine(0, int(i * row_h), width, int(i * row_h))

        painter.setFont(QFont(MONO_FONT.strip('"').split(",")[0], 8))
        for idx, ch in enumerate(self._channels):
            buf = self._buffers[ch]
            y_center = (idx + 0.5) * row_h
            # channel label
            painter.setPen(QColor(COLORS["text_secondary"]))
            painter.drawText(6, int(y_center - row_h * 0.35), ch)

            if len(buf) < 2:
                continue
            arr = np.array(buf)
            mean = np.mean(arr)
            arr = arr - mean
            samples = len(arr)
            xs = np.linspace(0, width, samples)
            ys = y_center - arr * self._gain
            ys = np.clip(ys, idx * row_h + 2, (idx + 1) * row_h - 2)

            painter.setPen(QPen(QColor(COLORS["signal"]), 1.5))
            for i in range(1, samples):
                painter.drawLine(int(xs[i - 1]), int(ys[i - 1]), int(xs[i]), int(ys[i]))

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self._paused = not self._paused
        self.update()

"""Confusion matrix widget."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget

from core.types import TrialResult
from ui.styles import COLORS, MONO_FONT


class ConfusionMatrix(QWidget):
    def __init__(self, labels: List[str] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 320)
        self._labels = labels or list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        self._matrix: Dict[str, Dict[str, int]] = {
            t: {p: 0 for p in self._labels} for t in self._labels
        }
        self._max_count = 1

    def update_trials(self, trials: List[TrialResult]) -> None:
        self._matrix = {t: {p: 0 for p in self._labels} for t in self._labels}
        for trial in trials:
            if trial.target and trial.predicted:
                self._matrix[trial.target][trial.predicted] += 1
        counts = [v for row in self._matrix.values() for v in row.values()]
        self._max_count = max(counts) if counts else 1
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        n = len(self._labels)
        cell_w = (w - 40) / n
        cell_h = (h - 40) / n
        offset_x = 30
        offset_y = 10

        painter.setFont(QFont(MONO_FONT.strip('"').split(",")[0], 7))
        for i, label in enumerate(self._labels):
            # top labels
            painter.setPen(QColor(COLORS["text_muted"]))
            painter.drawText(int(offset_x + i * cell_w + cell_w / 2 - 3), int(offset_y - 2), label)
            # left labels
            painter.drawText(int(offset_x - 20), int(offset_y + i * cell_h + cell_h / 2 + 3), label)

        for i, t in enumerate(self._labels):
            for j, p in enumerate(self._labels):
                count = self._matrix[t][p]
                x = offset_x + j * cell_w
                y = offset_y + i * cell_h
                intensity = count / self._max_count if self._max_count else 0
                color = QColor(COLORS["accent"])
                color.setAlphaF(0.1 + intensity * 0.9)
                painter.fillRect(int(x), int(y), int(cell_w - 1), int(cell_h - 1), color)
                if count > 0:
                    painter.setPen(QColor(COLORS["text_primary"]))
                    painter.drawText(int(x + 2), int(y + cell_h - 4), str(count))

        painter.setPen(QColor(COLORS["line"]))
        painter.drawRect(int(offset_x), int(offset_y), int(n * cell_w), int(n * cell_h))

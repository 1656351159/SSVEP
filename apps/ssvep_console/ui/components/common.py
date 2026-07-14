"""Reusable UI components for the SSVEP console."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.styles import COLORS, MONO_FONT, SANS_FONT, severity_color


class StatusBadge(QWidget):
    """Text + colored dot indicator."""

    SHAPES = {"ok": "●", "info": "●", "warning": "▲", "danger": "■", "muted": "○"}

    def __init__(
        self, text: str = "未检查", severity: str = "muted", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

        self._icon = QLabel(self.SHAPES.get(severity, "○"))
        self._icon.setStyleSheet(f"color: {severity_color(severity)}; font-size: 12px;")

        self._label = QLabel(text)
        self._label.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")

        self._layout.addWidget(self._icon)
        self._layout.addWidget(self._label)
        self._layout.addStretch()

    def set_state(self, text: str, severity: str) -> None:
        self._icon.setText(self.SHAPES.get(severity, "○"))
        self._icon.setStyleSheet(f"color: {severity_color(severity)}; font-size: 12px;")
        self._label.setText(text)


class MetricTile(QFrame):
    """Numeric metric card with label and unit."""

    def __init__(
        self, label: str, value: str = "--", unit: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setFrameStyle(QFrame.StyledPanel | QFrame.Plain)
        self.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border: 1px solid {COLORS['line']}; border-radius: 2px;"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        self._label = QLabel(label)
        self._label.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 11px;")
        layout.addWidget(self._label)

        hbox = QHBoxLayout()
        self._value = QLabel(value)
        self._value.setFont(QFont(MONO_FONT.strip('"').split(",")[0], 20))
        self._value.setStyleSheet(f"color: {COLORS['accent']}; font-weight: bold;")
        hbox.addWidget(self._value)

        if unit:
            self._unit = QLabel(unit)
            self._unit.setStyleSheet(
                f"color: {COLORS['text_muted']}; font-size: 11px; padding-bottom: 3px;"
            )
            hbox.addWidget(self._unit)
        hbox.addStretch()
        layout.addLayout(hbox)

    def set_value(self, value: str) -> None:
        self._value.setText(value)


class SimulatedBanner(QWidget):
    """Persistent 'SIMULATED DATA' warning banner."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        self._label = QLabel("模拟数据 / SIMULATED DATA — 不可用于科研结论")
        self._label.setStyleSheet(
            f"color: {COLORS['surface_0']}; background-color: {COLORS['warning']}; font-weight: bold; padding: 4px 10px; border-radius: 2px;"
        )
        layout.addWidget(self._label)
        layout.addStretch()

    def set_real_device(self, model: str) -> None:
        self._label.setText(f"真实设备 / {model}")
        self._label.setStyleSheet(
            f"color: {COLORS['surface_0']}; background-color: {COLORS['signal']}; font-weight: bold; padding: 4px 10px; border-radius: 2px;"
        )

    def set_simulated(self) -> None:
        self._label.setText("模拟数据 / SIMULATED DATA — 不可用于科研结论")
        self._label.setStyleSheet(
            f"color: {COLORS['surface_0']}; background-color: {COLORS['warning']}; font-weight: bold; padding: 4px 10px; border-radius: 2px;"
        )


class ControlButton(QPushButton):
    """Button with explicit loading / disabled / success / error states."""

    def __init__(self, text: str, color_key: str = "accent", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._color_key = color_key
        self._base_text = text
        self._apply_style()

    def _apply_style(self) -> None:
        c = COLORS[self._color_key]
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLORS['surface_2']};
                color: {c};
                border: 1px solid {c};
                padding: 10px 20px;
                font-weight: bold;
                border-radius: 2px;
            }}
            QPushButton:hover {{ background-color: {COLORS['surface_3']}; }}
            QPushButton:pressed {{ background-color: {c}; color: {COLORS['surface_0']}; }}
            QPushButton:disabled {{ color: {COLORS['text_muted']}; border-color: {COLORS['surface_2']}; }}
        """)

    def set_loading(self, loading: bool) -> None:
        self.setEnabled(not loading)
        self.setText("加载中..." if loading else self._base_text)

    def set_success(self, text: str) -> None:
        self.setText(text)
        self.setStyleSheet(f"color: {COLORS['signal']};")

    def set_error(self, text: str) -> None:
        self.setText(text)
        self.setStyleSheet(f"color: {COLORS['danger']};")

    def reset(self) -> None:
        self.setText(self._base_text)
        self.setEnabled(True)
        self._apply_style()

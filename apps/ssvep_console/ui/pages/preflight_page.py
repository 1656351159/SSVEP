"""Preflight check page."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.types import CheckState, PreflightCheck, SystemState
from services.app_controller import AppController
from ui.components.common import ControlButton
from ui.styles import COLORS, TITLE_FONT_SIZE, severity_color


class PreflightPage(QWidget):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller
        self._too_small = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        self._size_warning = QLabel("窗口宽度不足 800px，禁止开始正式实验")
        self._size_warning.setStyleSheet(
            f"color: {COLORS['danger']}; font-size: {TITLE_FONT_SIZE}px; font-weight: bold; padding: 8px; border: 1px solid {COLORS['danger']};"
        )
        self._size_warning.hide()
        layout.addWidget(self._size_warning)

        layout.addWidget(QLabel("实验前检查"))
        self._summary = QLabel("0 / 0 已通过")
        layout.addWidget(self._summary)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._checks_widget = QWidget()
        self._checks_layout = QVBoxLayout(self._checks_widget)
        self._checks_layout.setSpacing(8)
        self._checks_layout.addStretch()
        scroll.setWidget(self._checks_widget)
        layout.addWidget(scroll, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        self._run_btn = ControlButton("运行检查", "info")
        self._run_btn.clicked.connect(self._run)
        self._start_btn = ControlButton("开始正式实验", "accent")
        self._start_btn.clicked.connect(self._start)
        self._start_btn.setEnabled(False)
        actions.addWidget(self._run_btn)
        actions.addWidget(self._start_btn)
        layout.addLayout(actions)

        controller.preflight_changed.connect(self._on_preflight)
        controller.state_changed.connect(self._on_state_change)

    def _run(self) -> None:
        self._run_btn.set_loading(True)
        self._controller.run_preflight()

    def _on_preflight(self, checks: list[PreflightCheck]) -> None:
        # clear existing rows (keep stretch)
        while self._checks_layout.count() > 1:
            item = self._checks_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        passed = sum(1 for c in checks if c.state == CheckState.PASSED)
        self._summary.setText(f"{passed} / {len(checks)} 已通过")

        for c in checks:
            row = QFrame()
            row.setStyleSheet(
                f"background-color: {COLORS['surface_1']}; border: 1px solid {COLORS['line']};"
            )
            hbox = QHBoxLayout(row)
            hbox.setContentsMargins(12, 10, 12, 10)

            icon = QLabel(self._icon_for(c.state))
            icon.setStyleSheet(
                f"color: {severity_color(self._severity_for(c.state))}; font-size: 16px;"
            )
            hbox.addWidget(icon)

            text = QLabel(f"{c.label}\n{c.detail}")
            text.setWordWrap(True)
            text.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 12px;")
            hbox.addWidget(text, 1)

            if c.blocking:
                badge = QLabel("阻断项")
                badge.setStyleSheet(
                    f"color: {COLORS['danger']}; font-size: 10px; border: 1px solid {COLORS['danger']}; padding: 2px 6px; border-radius: 2px;"
                )
                hbox.addWidget(badge)

            self._checks_layout.insertWidget(self._checks_layout.count() - 1, row)

        blocking_failed = any(c.blocking and c.state != CheckState.PASSED for c in checks)
        self._start_btn.setEnabled(not blocking_failed and not self._too_small)
        self._run_btn.reset()

    def set_size_constraint(self, too_small: bool) -> None:
        self._too_small = too_small
        if too_small:
            self._size_warning.show()
            self._start_btn.setEnabled(False)
        else:
            self._size_warning.hide()

    def _icon_for(self, state: CheckState) -> str:
        mapping = {
            CheckState.PENDING: "○",
            CheckState.RUNNING: "⟳",
            CheckState.PASSED: "✓",
            CheckState.WARNING: "▲",
            CheckState.FAILED: "✕",
        }
        return mapping.get(state, "○")

    def _severity_for(self, state: CheckState) -> str:
        mapping = {
            CheckState.PENDING: "muted",
            CheckState.RUNNING: "info",
            CheckState.PASSED: "ok",
            CheckState.WARNING: "warning",
            CheckState.FAILED: "danger",
        }
        return mapping.get(state, "muted")

    def _start(self) -> None:
        if self._too_small:
            return
        self._controller.start_session()

    def _on_state_change(self, old: SystemState, new: SystemState) -> None:
        if new == SystemState.RUNNING:
            self._start_btn.set_success("实验中")
            parent = self
            while parent and not hasattr(parent, "navigate"):
                parent = parent.parent()
            if parent:
                parent.navigate(3)

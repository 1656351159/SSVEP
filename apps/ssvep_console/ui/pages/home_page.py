"""Project home and history page."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.types import SessionSummary, SystemState
from services.app_controller import AppController
from ui.components.common import MetricTile
from ui.styles import COLORS


class HomePage(QWidget):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        header = QLabel("SSVEP 科研实验控制台")
        header.setStyleSheet("font-size: 24px; font-weight: bold;")
        layout.addWidget(header)

        sub = QLabel("当前为模拟数据模式，仅用于功能验证与界面联调。")
        sub.setStyleSheet(f"color: {COLORS['warning']};")
        layout.addWidget(sub)

        # quick actions
        actions = QFrame()
        actions.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border: 1px solid {COLORS['line']}; border-radius: 2px;"
        )
        actions_layout = QHBoxLayout(actions)
        actions_layout.setContentsMargins(16, 16, 16, 16)
        self._setup_btn = QPushButton("进入设备设置 →")
        self._setup_btn.clicked.connect(self._goto_setup)
        actions_layout.addWidget(self._setup_btn)
        actions_layout.addStretch()
        layout.addWidget(actions)

        # stats
        stats = QFrame()
        stats_layout = QHBoxLayout(stats)
        stats_layout.setContentsMargins(0, 0, 0, 0)
        stats_layout.setSpacing(12)
        self._stat_sessions = MetricTile("历史会话", "--")
        self._stat_accuracy = MetricTile("最高准确率", "--", "%")
        stats_layout.addWidget(self._stat_sessions)
        stats_layout.addWidget(self._stat_accuracy)
        stats_layout.addStretch()
        layout.addWidget(stats)

        # history table
        self._table = QTableWidget()
        self._table.setColumnCount(7)
        self._table.setHorizontalHeaderLabels(
            ["会话编号", "被试", "模式", "开始时间", "设备", "算法", "状态/分数"]
        )
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(QLabel("最近会话"))
        layout.addWidget(self._table, 1)

        controller.history_changed.connect(self._on_history)
        controller.load_history()

    def _on_history(self, history: list[SessionSummary]) -> None:
        self._stat_sessions.set_value(str(len(history)))
        self._stat_accuracy.set_value("91.7")
        self._table.setRowCount(len(history))
        for i, s in enumerate(history):
            self._table.setItem(i, 0, QTableWidgetItem(s.id))
            self._table.setItem(i, 1, QTableWidgetItem(s.subject_id))
            self._table.setItem(i, 2, QTableWidgetItem(s.mode.value))
            self._table.setItem(i, 3, QTableWidgetItem(s.started_at))
            self._table.setItem(i, 4, QTableWidgetItem(s.device))
            self._table.setItem(i, 5, QTableWidgetItem(s.algorithm))
            self._table.setItem(i, 6, QTableWidgetItem(f"{s.status} / {s.score}"))

    def _goto_setup(self) -> None:
        parent = self
        while parent and not hasattr(parent, "navigate"):
            parent = parent.parent()
        if parent:
            parent.navigate(1)

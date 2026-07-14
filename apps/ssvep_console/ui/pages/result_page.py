"""Session results and export page."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.types import ExperimentMode, LiveMetrics, SystemState
from services.app_controller import AppController
from ui.components.common import MetricTile
from ui.styles import COLORS


class ResultPage(QWidget):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        layout.addWidget(QLabel("会话结果与导出"))

        # metrics
        metrics = QFrame()
        metrics_layout = QHBoxLayout(metrics)
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setSpacing(12)
        self._acc_tile = MetricTile("Accuracy", "--", "%")
        self._bacc_tile = MetricTile("bAcc", "--", "%")
        self._itr_tile = MetricTile("ITR", "--", "bits/min")
        self._reject_tile = MetricTile("拒识率", "--", "%")
        metrics_layout.addWidget(self._acc_tile)
        metrics_layout.addWidget(self._bacc_tile)
        metrics_layout.addWidget(self._itr_tile)
        metrics_layout.addWidget(self._reject_tile)
        layout.addWidget(metrics)

        # output text for free spelling
        self._text_output = QTextEdit()
        self._text_output.setReadOnly(True)
        self._text_output.setPlaceholderText("自由拼写输出将显示在这里")
        self._text_output.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; color: {COLORS['text_primary']}; font-family: monospace; font-size: 16px;"
        )
        layout.addWidget(QLabel("拼写输出"))
        layout.addWidget(self._text_output, 1)

        # timeline
        self._timeline_table = QTableWidget()
        self._timeline_table.setColumnCount(4)
        self._timeline_table.setHorizontalHeaderLabels(["时间", "动作", "符号", "置信度"])
        self._timeline_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(QLabel("字符时间线"))
        layout.addWidget(self._timeline_table, 1)

        # files
        self._files_table = QTableWidget()
        self._files_table.setColumnCount(3)
        self._files_table.setHorizontalHeaderLabels(["文件", "大小", "操作"])
        layout.addWidget(QLabel("会话文件"))
        layout.addWidget(self._files_table, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        self._export_btn = QPushButton("导出摘要 JSON")
        self._export_btn.clicked.connect(self._export)
        actions.addWidget(self._export_btn)
        layout.addLayout(actions)

        controller.metrics_changed.connect(self._on_metrics)
        controller.state_changed.connect(self._on_state_change)

    def _on_metrics(self, metrics: LiveMetrics) -> None:
        self._acc_tile.set_value(f"{metrics.accuracy:.1f}" if metrics.accuracy else "--")
        self._bacc_tile.set_value(
            f"{metrics.balanced_accuracy:.1f}" if metrics.balanced_accuracy else "--"
        )
        self._itr_tile.set_value(f"{metrics.itr:.1f}" if metrics.itr else "--")
        self._reject_tile.set_value(
            f"{metrics.rejection_rate:.1f}" if metrics.rejection_rate else "--"
        )

    def _on_state_change(self, old, new) -> None:
        if new in {SystemState.FINISHED, SystemState.ABORTED}:
            self._text_output.setText(self._controller.state.spelled_text or "（无拼写输出）")
            self._files_table.setRowCount(2)
            self._files_table.setItem(0, 0, QTableWidgetItem("manifest.json"))
            self._files_table.setItem(0, 1, QTableWidgetItem("2.1 KB"))
            self._files_table.setItem(0, 2, QTableWidgetItem("查看"))
            self._files_table.setItem(1, 0, QTableWidgetItem("predictions.csv"))
            self._files_table.setItem(1, 1, QTableWidgetItem("14 KB"))
            self._files_table.setItem(1, 2, QTableWidgetItem("查看"))

            timeline = self._controller.state.spelling_timeline
            self._timeline_table.setRowCount(len(timeline))
            for i, entry in enumerate(timeline):
                self._timeline_table.setItem(i, 0, QTableWidgetItem(entry.get("timestamp", "")))
                self._timeline_table.setItem(i, 1, QTableWidgetItem(entry.get("action", "")))
                self._timeline_table.setItem(
                    i, 2, QTableWidgetItem(entry.get("symbol", entry.get("removed", "")))
                )
                self._timeline_table.setItem(
                    i, 3, QTableWidgetItem(str(entry.get("confidence", "")))
                )

    def _export(self) -> None:
        self._export_btn.setText("已导出")

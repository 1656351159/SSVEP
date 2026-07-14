"""Real-time experiment console page."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.channels import OCCIPITAL_CHANNELS
from core.types import EEGWaveformPacket, ExperimentMode, LiveMetrics, SystemState, TrialResult
from services.app_controller import AppController
from ui.components.common import ControlButton, MetricTile, StatusBadge
from ui.components.confusion_matrix import ConfusionMatrix
from ui.components.waveform_view import WaveformView
from ui.styles import COLORS, TITLE_FONT_SIZE


class RunPage(QWidget):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller
        self._too_small = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        self._size_warning = QLabel("窗口宽度不足 800px，仅允许查看和配置，禁止开始正式实验")
        self._size_warning.setStyleSheet(
            f"color: {COLORS['danger']}; font-size: {TITLE_FONT_SIZE}px; font-weight: bold; padding: 8px; border: 1px solid {COLORS['danger']};"
        )
        self._size_warning.hide()
        layout.addWidget(self._size_warning)
        header = QHBoxLayout()
        self._state_label = QLabel("IDLE")
        self._state_label.setStyleSheet("font-size: 20px; font-weight: bold;")
        header.addWidget(self._state_label)
        self._trial_label = QLabel("Trial 0 / 0")
        self._trial_label.setStyleSheet(
            f"color: {COLORS['text_secondary']}; font-family: monospace;"
        )
        header.addWidget(self._trial_label)
        header.addStretch()
        self._device_badge = StatusBadge("设备未连接", "muted")
        header.addWidget(self._device_badge)
        layout.addLayout(header)

        # main grid
        main = QHBoxLayout()
        main.setSpacing(16)

        # left: trial status + metrics
        left = QVBoxLayout()
        left.setSpacing(12)

        status_card = QFrame()
        status_card.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border: 1px solid {COLORS['line']}; border-radius: 2px;"
        )
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(16, 16, 16, 16)
        self._target_label = QLabel("目标：—")
        self._target_label.setStyleSheet("font-size: 28px; font-weight: bold; color: #50E3C2;")
        self._prediction_label = QLabel("预测：—")
        self._prediction_label.setStyleSheet("font-size: 20px;")
        self._confidence_label = QLabel("置信度：—")
        self._spelling_output = QTextEdit()
        self._spelling_output.setReadOnly(True)
        self._spelling_output.setPlaceholderText("自由拼写输出将显示在这里")
        self._spelling_output.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; color: {COLORS['text_primary']}; font-family: monospace; font-size: 18px;"
        )
        self._spelling_output.hide()
        self._task_progress_label = QLabel("任务进度：—")
        self._task_progress_label.setStyleSheet("font-size: 16px; color: #50E3C2;")
        self._task_progress_label.hide()
        status_layout.addWidget(self._task_progress_label)
        status_layout.addWidget(self._target_label)
        status_layout.addWidget(self._prediction_label)
        status_layout.addWidget(self._confidence_label)
        status_layout.addWidget(self._spelling_output)
        left.addWidget(status_card)

        metrics = QFrame()
        metrics_layout = QHBoxLayout(metrics)
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setSpacing(12)
        self._acc_tile = MetricTile("Accuracy", "--", "%")
        self._itr_tile = MetricTile("ITR", "--", "bits/min")
        self._cpm_tile = MetricTile("速度", "--", "char/min")
        self._reject_tile = MetricTile("拒识率", "--", "%")
        metrics_layout.addWidget(self._acc_tile)
        metrics_layout.addWidget(self._itr_tile)
        metrics_layout.addWidget(self._cpm_tile)
        metrics_layout.addWidget(self._reject_tile)
        left.addWidget(metrics)

        # Feedback card: large current result and last prediction
        feedback_card = QFrame()
        feedback_card.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border: 1px solid {COLORS['line']}; border-radius: 2px;"
        )
        feedback_layout = QHBoxLayout(feedback_card)
        feedback_layout.setContentsMargins(16, 16, 16, 16)
        self._feedback_target = QLabel("目标：—")
        self._feedback_target.setStyleSheet("font-size: 22px; font-weight: bold; color: #50E3C2;")
        self._feedback_pred = QLabel("预测：—")
        self._feedback_pred.setStyleSheet("font-size: 22px; font-weight: bold; color: #F5A623;")
        self._feedback_result = QLabel("结果：—")
        self._feedback_result.setStyleSheet("font-size: 22px; font-weight: bold;")
        feedback_layout.addWidget(self._feedback_target)
        feedback_layout.addWidget(self._feedback_pred)
        feedback_layout.addWidget(self._feedback_result)
        feedback_layout.addStretch()
        left.addWidget(feedback_card)

        self._waveform = WaveformView(OCCIPITAL_CHANNELS[:3])
        left.addWidget(QLabel("实时波形（双击暂停/继续）"))
        left.addWidget(self._waveform, 1)

        # right: history + confusion
        right = QVBoxLayout()
        right.setSpacing(12)
        self._history_table = QTableWidget()
        self._history_table.setColumnCount(5)
        self._history_table.setHorizontalHeaderLabels(["试次", "目标", "预测", "置信度", "结果"])
        self._history_table.setEditTriggers(QTableWidget.NoEditTriggers)
        right.addWidget(QLabel("最近试次"))
        right.addWidget(self._history_table, 1)
        self._confusion = ConfusionMatrix()
        right.addWidget(QLabel("混淆矩阵"))
        right.addWidget(self._confusion, 1)

        main.addLayout(left, 2)
        main.addLayout(right, 1)
        layout.addLayout(main, 1)

        # controls
        controls = QHBoxLayout()
        controls.addStretch()
        self._start_btn = ControlButton("开始", "accent")
        self._pause_btn = ControlButton("暂停", "warning")
        self._resume_btn = ControlButton("继续", "accent")
        self._stop_btn = ControlButton("停止", "danger")
        self._abort_btn = ControlButton("紧急停止", "danger")
        controls.addWidget(self._start_btn)
        controls.addWidget(self._pause_btn)
        controls.addWidget(self._resume_btn)
        controls.addWidget(self._stop_btn)
        controls.addWidget(self._abort_btn)
        layout.addLayout(controls)

        # spelling controls
        self._spelling_controls = QHBoxLayout()
        self._spelling_controls.addStretch()
        self._space_btn = QPushButton("空格")
        self._backspace_btn = QPushButton("删除")
        self._clear_btn = QPushButton("清空")
        self._space_btn.clicked.connect(lambda: controller.apply_spelling_action("space"))
        self._backspace_btn.clicked.connect(lambda: controller.apply_spelling_action("backspace"))
        self._clear_btn.clicked.connect(lambda: controller.apply_spelling_action("clear"))
        self._spelling_controls.addWidget(self._space_btn)
        self._spelling_controls.addWidget(self._backspace_btn)
        self._spelling_controls.addWidget(self._clear_btn)
        layout.addLayout(self._spelling_controls)

        self._start_btn.clicked.connect(controller.start_session)
        self._pause_btn.clicked.connect(controller.pause_session)
        self._resume_btn.clicked.connect(controller.resume_session)
        self._stop_btn.clicked.connect(controller.stop_session)
        self._abort_btn.clicked.connect(controller.abort_session)

        # signals
        controller.state_changed.connect(self._on_state_change)
        controller.waveform_packet.connect(self._waveform.append_packet)
        controller.trial_added.connect(self._on_trial)
        controller.metrics_changed.connect(self._on_metrics)
        controller.quality_changed.connect(self._on_quality)
        controller.current_cue_target_changed.connect(self._on_cue_target)

        self._update_controls(SystemState.IDLE)

    def _on_state_change(self, old: SystemState, new: SystemState) -> None:
        self._state_label.setText(new.name)
        self._update_controls(new)
        if new in {SystemState.RUNNING, SystemState.PAUSED}:
            self._update_spelling_visibility()

    def _update_spelling_visibility(self) -> None:
        is_free = self._controller.state.mode == ExperimentMode.FREE_SPELLING
        is_comp = self._controller.state.mode in {ExperimentMode.COMPETITION_SPELLING, ExperimentMode.COMPETITION_ROBOT_COMMAND}
        self._spelling_output.setVisible(is_free)
        self._target_label.setVisible(not is_free)
        self._space_btn.setVisible(is_free)
        self._backspace_btn.setVisible(is_free)
        self._clear_btn.setVisible(is_free)
        self._task_progress_label.setVisible(is_comp)

    def _update_controls(self, state: SystemState) -> None:
        can_start = state in {SystemState.SESSION_READY, SystemState.PAUSED} and not self._too_small
        self._start_btn.setEnabled(can_start)
        self._pause_btn.setEnabled(state == SystemState.RUNNING)
        self._resume_btn.setEnabled(state == SystemState.PAUSED and not self._too_small)
        self._stop_btn.setEnabled(state in {SystemState.RUNNING, SystemState.PAUSED})
        self._abort_btn.setEnabled(state in {SystemState.RUNNING, SystemState.PAUSED})

    def set_size_constraint(self, too_small: bool) -> None:
        self._too_small = too_small
        if too_small:
            self._size_warning.show()
        else:
            self._size_warning.hide()
        self._update_controls(self._controller.state.system_state)

    def _on_cue_target(self, symbol: str) -> None:
        self._target_label.setText(f"目标：{symbol}")
        self._feedback_target.setText(f"目标：{symbol}")
        self._feedback_pred.setText("预测：—")
        self._feedback_result.setText("结果：—")
        self._feedback_result.setStyleSheet("font-size: 22px; font-weight: bold; color: #FFFFFF;")

    def _on_trial(self, trial: TrialResult) -> None:
        self._trial_label.setText(f"Trial {trial.id}")
        target = trial.target or "—"
        pred = trial.predicted or "拒识"
        self._prediction_label.setText(f"预测：{pred}")
        self._confidence_label.setText(f"置信度：{trial.confidence:.2f}")
        self._spelling_output.setText(self._controller.state.spelled_text)

        self._feedback_pred.setText(f"预测：{pred}")
        if trial.correct is True:
            self._feedback_result.setText("结果：✓ 正确")
            self._feedback_result.setStyleSheet("font-size: 22px; font-weight: bold; color: #50E3C2;")
        elif trial.correct is False:
            self._feedback_result.setText("结果：✕ 错误")
            self._feedback_result.setStyleSheet("font-size: 22px; font-weight: bold; color: #FF6B6B;")
        else:
            self._feedback_result.setText(f"结果：{pred}")
            self._feedback_result.setStyleSheet("font-size: 22px; font-weight: bold; color: #F5A623;")

        row = self._history_table.rowCount()
        self._history_table.insertRow(0)
        self._history_table.setItem(0, 0, QTableWidgetItem(str(trial.id)))
        self._history_table.setItem(0, 1, QTableWidgetItem(target))
        self._history_table.setItem(0, 2, QTableWidgetItem(pred))
        self._history_table.setItem(0, 3, QTableWidgetItem(f"{trial.confidence:.2f}"))
        result = "✓" if trial.correct else ("✕" if trial.correct is False else "—")
        self._history_table.setItem(0, 4, QTableWidgetItem(result))
        if row > 50:
            self._history_table.removeRow(row)

        self._confusion.update_trials(self._controller.state.trials)

    def _on_metrics(self, metrics: LiveMetrics) -> None:
        self._acc_tile.set_value(f"{metrics.accuracy:.1f}" if metrics.n_accepted else "--")
        self._itr_tile.set_value(f"{metrics.itr:.1f}" if metrics.n_accepted else "--")
        self._cpm_tile.set_value(f"{metrics.characters_per_minute:.1f}" if metrics.n_accepted else "--")
        self._reject_tile.set_value(
            f"{metrics.rejection_rate:.1f}" if metrics.n_total else "--"
        )
        if metrics.task_progress:
            self._task_progress_label.setText(f"任务进度：{metrics.task_progress}")

    def _on_quality(self, quality) -> None:
        if quality.counter_gaps or quality.frame_drops:
            self._device_badge.set_state(f"counter gaps {quality.counter_gaps}", "warning")
        else:
            self._device_badge.set_state("设备正常", "ok")

"""Setup page for device and experiment configuration."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.channels import OCCIPITAL_CHANNELS
from core.types import Algorithm, DeviceCapabilities, ExperimentMode, StimulusSet, SystemState
from services.app_controller import AppController
from ui.components.common import ControlButton, StatusBadge
from ui.components.electrode_map import ElectrodeMap
from ui.styles import COLORS


class SetupPage(QWidget):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller
        self._device: DeviceCapabilities | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        layout.addWidget(QLabel("设备与实验设置"))
        layout.addWidget(QLabel("设备能力由连接后动态发现，当前不写入放大器型号。"))

        content = QHBoxLayout()

        # left column
        left = QVBoxLayout()
        self._device_card = QFrame()
        self._device_card.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border: 1px solid {COLORS['line']}; border-radius: 2px;"
        )
        device_layout = QVBoxLayout(self._device_card)
        device_layout.setContentsMargins(16, 16, 16, 16)
        device_layout.setSpacing(8)
        self._device_title = QLabel("未发现设备")
        self._device_title.setStyleSheet("font-size: 16px; font-weight: bold;")
        device_layout.addWidget(self._device_title)
        self._device_status = StatusBadge("未连接", "muted")
        device_layout.addWidget(self._device_status)
        self._device_info = QLabel("点击扫描设备以发现 eego 放大器或模拟设备。")
        self._device_info.setWordWrap(True)
        self._device_info.setStyleSheet(f"color: {COLORS['text_secondary']};")
        device_layout.addWidget(self._device_info)

        btns = QHBoxLayout()
        self._scan_btn = ControlButton("扫描设备", "info")
        self._scan_btn.clicked.connect(self._scan)
        self._connect_btn = ControlButton("连接", "accent")
        self._connect_btn.clicked.connect(self._connect)
        self._connect_btn.setEnabled(False)
        btns.addWidget(self._scan_btn)
        btns.addWidget(self._connect_btn)
        btns.addStretch()
        device_layout.addLayout(btns)
        left.addWidget(self._device_card)

        # experiment config
        config_card = QFrame()
        config_card.setStyleSheet(self._device_card.styleSheet())
        config_layout = QFormLayout(config_card)
        config_layout.setContentsMargins(16, 16, 16, 16)
        self._subject_edit = QLineEdit("sub-001")
        self._mode_combo = QComboBox()
        self._mode_combo.addItem("指定目标评测", ExperimentMode.CUED_EVALUATION)
        self._mode_combo.addItem("自由拼写", ExperimentMode.FREE_SPELLING)
        self._mode_combo.addItem("比赛拼写任务", ExperimentMode.COMPETITION_SPELLING)
        self._mode_combo.addItem("比赛机器人指令", ExperimentMode.COMPETITION_ROBOT_COMMAND)
        self._mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self._stimulus_combo = QComboBox()
        self._stimulus_combo.addItem("字母 + 数字", StimulusSet.ALPHANUMERIC)
        self._stimulus_combo.addItem("表情符号 (Emoji)", StimulusSet.EMOJI)
        self._stimulus_combo.addItem("图片文件夹", StimulusSet.IMAGES)
        self._algo_combo = QComboBox()
        self._algo_combo.addItem("FBSCCA", Algorithm.FBSCCA)
        self._algo_combo.addItem("FBTRCA", Algorithm.FBTRCA)
        self._algo_combo.addItem("FBTDCA", Algorithm.FBTDCA)
        self._latency_edit = QLineEdit("0")
        self._latency_edit.setPlaceholderText("毫秒")
        self._image_dir_edit = QLineEdit()
        self._image_dir_edit.setPlaceholderText("图片文件夹路径（仅图片模式需要）")
        self._task_combo = QComboBox()
        self._task_combo.addItem("WRC SSVEP 36-class spelling", "wrc_ssvep_spelling_36")
        self._task_combo.addItem("WRC SSVEP 40-class spelling", "wrc_ssvep_spelling_40")
        self._task_combo.addItem("Robot command basic", "robot_command_basic")
        self._task_combo.setEnabled(False)
        config_layout.addRow("被试匿名编号", self._subject_edit)
        config_layout.addRow("实验模式", self._mode_combo)
        config_layout.addRow("刺激类型", self._stimulus_combo)
        config_layout.addRow("图片目录", self._image_dir_edit)
        config_layout.addRow("比赛任务", self._task_combo)
        config_layout.addRow("算法", self._algo_combo)
        config_layout.addRow("光电延迟 (ms)", self._latency_edit)
        left.addWidget(config_card)
        left.addStretch()

        # right column: electrode map
        right = QVBoxLayout()
        right.addWidget(QLabel("电极图（枕区分析通道高亮）"))
        self._map = ElectrodeMap()
        self._map.set_analysis_channels(OCCIPITAL_CHANNELS)
        right.addWidget(self._map)

        content.addLayout(left, 1)
        content.addLayout(right, 1)
        layout.addLayout(content, 1)

        # next step
        next_layout = QHBoxLayout()
        next_layout.addStretch()
        self._skip_btn = ControlButton("跳过检查，直接开始", "warning")
        self._skip_btn.clicked.connect(self._go_run)
        self._next_btn = ControlButton("进入实验检查 →", "accent")
        self._next_btn.clicked.connect(self._go_preflight)
        next_layout.addWidget(self._skip_btn)
        next_layout.addWidget(self._next_btn)
        layout.addLayout(next_layout)

        controller.device_changed.connect(self._on_device)
        controller.state_changed.connect(self._on_state_change)

    def _scan(self) -> None:
        self._scan_btn.set_loading(True)
        self._controller.discover_device()

    def _connect(self) -> None:
        self._connect_btn.set_loading(True)
        self._controller.connect_device()

    def _on_device(self, device: DeviceCapabilities) -> None:
        self._device = device
        self._device_title.setText(device.device_id)
        self._device_status.set_state("已发现", "info")
        info = (
            f"厂商: {device.vendor}\n"
            f"型号: {device.model or '等待实机读取'}\n"
            f"参考通道: {device.reference_channel_count} | 双极通道: {device.bipolar_channel_count}\n"
            f"采样率: {device.sampling_rates}\n"
            f"trigger: {'有' if device.has_trigger else '无'} | counter: {'有' if device.has_sample_counter else '无'}"
        )
        self._device_info.setText(info)
        self._connect_btn.setEnabled(True)
        self._scan_btn.reset()

    def _on_state_change(self, old, new) -> None:
        if new == SystemState.DEVICE_READY:
            self._device_status.set_state("设备已就绪", "ok")
            self._connect_btn.reset()
            self._connect_btn.setText("已连接")
            self._connect_btn.setEnabled(False)

    def _on_mode_changed(self, index: int) -> None:
        mode = self._mode_combo.currentData()
        is_comp = mode in {ExperimentMode.COMPETITION_SPELLING, ExperimentMode.COMPETITION_ROBOT_COMMAND}
        self._task_combo.setEnabled(is_comp)

    def _go_run(self) -> None:
        # Create session if not already created, then start immediately
        if self._controller.state.system_state == SystemState.IDLE:
            self._go_preflight()
        if self._controller.state.system_state == SystemState.DEVICE_READY:
            try:
                self._controller._state_machine.transition(SystemState.SESSION_READY)
            except Exception:
                pass
        if self._controller.state.system_state in {SystemState.SESSION_READY, SystemState.PAUSED}:
            self._controller.start_session()
        parent = self
        while parent and not hasattr(parent, "navigate"):
            parent = parent.parent()
        if parent:
            parent.navigate(3)

    def _go_preflight(self) -> None:
        mode = self._mode_combo.currentData()
        stimulus_set = self._stimulus_combo.currentData()
        subject = self._subject_edit.text() or "sub-001"
        algorithm = self._algo_combo.currentData()
        latency_ms = 0
        try:
            latency_ms = int(self._latency_edit.text() or "0")
        except ValueError:
            latency_ms = 0
        image_dir = self._image_dir_edit.text() or None
        task_id = self._task_combo.currentData() if self._task_combo.isEnabled() else None
        self._controller.state.algorithm = algorithm
        self._controller.state.visual_delay_ms = latency_ms
        self._controller.create_session(subject, mode, stimulus_set=stimulus_set, image_dir=image_dir, task_id=task_id)
        parent = self
        while parent and not hasattr(parent, "navigate"):
            parent = parent.parent()
        if parent:
            parent.navigate(2)

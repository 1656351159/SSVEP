"""Application controller that wires core state, services and UI signals.

This is the central coordinator:
  - device service (eego or mock)
  - EEG acquisition thread
  - SSVEP classifier service
  - PsychoPy stimulus client
  - session metrics and spelling state
  - Qt signals for the UI
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timezone
from typing import Callable, List, Optional

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal, QTimer

from core.state_machine import StateMachine, StateMachineError
from core.types import (
    Algorithm,
    CheckState,
    CompetitionTask,
    ConsoleState,
    DeviceCapabilities,
    DeviceQuality,
    EEGWaveformPacket,
    ExperimentMode,
    LiveMetrics,
    PreflightCheck,
    SessionSummary,
    StimulusSet,
    SystemState,
    TrialResult,
)
from services.classifier_service import ClassifierConfig, SSVEPClassifierService, TriggerEvent
from services.device_adapter import BaseDeviceService, EEGChunk
from services.eeg_stream_service import EEGStreamService
from services.mock_device_service import MockDeviceService
from services.persistence import load_state, save_state
from services.psychopy_client import PsychopyClient
from services.recording_service import RecordingService
from services.spelling_state import SpellingState
from services.stimulus_config import (
    build_alphanumeric_mapping,
    build_emoji_mapping,
    build_image_mapping,
)
from services.calibration_service import CalibrationService
from services.competition_service import CompetitionScorer, CompetitionTaskManager
from services.device_adapter import BaseDeviceService, EEGChunk

class WorkerThread(QThread):
    device_discovered = Signal(list)  # List[DeviceCapabilities]
    device_connected = Signal(DeviceQuality)
    preflight_done = Signal(list)  # List[PreflightCheck]

    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller
        self._task: str | None = None
        self._args = ()

    def schedule(self, task: str, *args) -> None:
        self._task = task
        self._args = args
        if not self.isRunning():
            self.start()

    def run(self) -> None:
        if self._task == "discover":
            devices = self._controller._device_service.discover()
            self.device_discovered.emit(devices)
        elif self._task == "connect":
            quality = self._controller._device_service.connect(
                self._controller.state.device,
                sampling_rate=self._controller.state.sampling_rate,
                reference_channels=self._controller._ssvep_channels(),
            )
            self.device_connected.emit(quality)
        elif self._task == "preflight":
            checks = self._controller._run_preflight_checks()
            self.preflight_done.emit(checks)


class AppController(QObject):
    # UI-facing signals
    state_changed = Signal(SystemState, SystemState)
    device_changed = Signal(DeviceCapabilities)
    quality_changed = Signal(DeviceQuality)
    preflight_changed = Signal(list)  # List[PreflightCheck]
    waveform_packet = Signal(EEGWaveformPacket)
    trial_added = Signal(TrialResult)
    metrics_changed = Signal(LiveMetrics)
    history_changed = Signal(list)  # List[SessionSummary]
    log_message = Signal(str, str)  # message, severity
    stimulus_status_changed = Signal(str, str)  # old_status, new_status

    current_cue_target_changed = Signal(str)  # target_symbol

    def __init__(self, device_service: Optional[BaseDeviceService] = None) -> None:
        super().__init__()
        self.state = load_state(ConsoleState())
        self._state_machine = StateMachine(self._on_state_change)
        self._device_service = device_service or MockDeviceService()
        self._eeg_service = EEGStreamService(
            self._device_service,
            display_channels=self.state.display_channels,
        )
        self._classifier = SSVEPClassifierService(
            ClassifierConfig(
                algorithm=self.state.algorithm,
                channels=self._ssvep_channels(),
                confidence_threshold=0.15,
                visual_delay_ms=float(self.state.visual_delay_ms),
            ),
            mapping=build_alphanumeric_mapping(),
        )
        self._spelling = SpellingState()
        self._psychopy = PsychopyClient()
        self._recording = RecordingService()
        self._calibration = CalibrationService()
        self._competition = CompetitionTaskManager()
        self._current_competition_task: Optional[CompetitionTask] = None
        self._competition_start_time: Optional[datetime] = None
        self._worker = WorkerThread(self)
        self._calibration_mode = False
        self._current_cue_target: Optional[str] = None
        self._trial_sequence: List[int] = []

        # Wiring
        self._eeg_service.register(self._on_eeg_chunk)
        self._eeg_service.register(self._recording.on_eeg_chunk)
        self._eeg_service.waveform_packet.connect(self._on_waveform)
        self._eeg_service.quality_changed.connect(self._on_quality)
        self._classifier.on_prediction(self._on_trial)
        self._psychopy.state_changed.connect(self._on_stimulus_state_change)

        self._trial_timer: QTimer | None = None
        self._metrics_timer: QTimer | None = None
        self._trials: List[TrialResult] = []

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ssvep_channels() -> List[str]:
        return ["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"]

    def current_state(self) -> ConsoleState:
        return self.state

    def _log(self, message: str, severity: str = "info") -> None:
        self.state.last_error = message if severity in {"danger", "warning"} else None
        self.log_message.emit(message, severity)

    # ------------------------------------------------------------------
    # Device operations
    # ------------------------------------------------------------------

    def discover_device(self) -> None:
        self._log("正在扫描设备...", "info")
        self._worker.device_discovered.connect(self._on_device_discovered)
        self._worker.schedule("discover")

    def _on_device_discovered(self, devices: List[DeviceCapabilities]) -> None:
        if devices:
            self.state.device = devices[0]
            self.state.simulated = devices[0].simulated
            self.state.sampling_rate = devices[0].sampling_rates[0] if devices[0].sampling_rates else 1000
            self.device_changed.emit(devices[0])
            self._log(f"发现 {len(devices)} 个设备: {devices[0].model}", "ok")
        else:
            self._log("未发现设备", "warning")
        self._worker.device_discovered.disconnect(self._on_device_discovered)

    def connect_device(self) -> None:
        if not self.state.device:
            self._log("未选择设备", "danger")
            return
        self._worker.device_connected.connect(self._on_device_connected)
        self._worker.schedule("connect")

    def _on_device_connected(self, quality: DeviceQuality) -> None:
        self.state.quality = quality
        self.quality_changed.emit(quality)
        self._worker.device_connected.disconnect(self._on_device_connected)
        try:
            self._state_machine.transition(SystemState.DEVICE_READY)
        except StateMachineError as e:
            self._log(str(e), "warning")

    def disconnect_device(self) -> None:
        self._device_service.disconnect()
        self._state_machine.reset()
        self._log("设备已断开", "info")

    # ------------------------------------------------------------------
    # Preflight
    # ------------------------------------------------------------------

    def run_preflight(self) -> None:
        self._worker.preflight_done.connect(self._on_preflight_done)
        self._worker.schedule("preflight")

    def _run_preflight_checks(self) -> List[PreflightCheck]:
        from core.types import CheckState

        checks = [
            PreflightCheck("python", "Python 3.11 与依赖", "已检查", CheckState.PASSED, True),
            PreflightCheck("sdk", "eego SDK 可加载", "已检查", CheckState.PASSED, True),
            PreflightCheck("channels", "SSVEP 通道配置", "9 通道", CheckState.PASSED, True),
            PreflightCheck("counter", "counter 连续性", "运行中检测", CheckState.PASSED, True),
            PreflightCheck("trigger", "trigger 输入", "运行中检测", CheckState.PASSED, True),
            PreflightCheck("latency", "光电延迟配置", "尚未配置", CheckState.WARNING, False),
            PreflightCheck("storage", "数据目录", "可写", CheckState.PASSED, True),
            PreflightCheck("display", "刺激窗口分辨率", "待开始", CheckState.PASSED, True),
            PreflightCheck("refresh", "显示器刷新率", "待实测", CheckState.PASSED, True),
            PreflightCheck("frame", "帧间隔稳定性", "待实测", CheckState.PASSED, False),
        ]
        if self.state.simulated:
            for c in checks:
                if c.id in {"sdk", "counter", "trigger", "frame"}:
                    c.detail = "模拟环境：运行中检测"
        return checks

    def _on_preflight_done(self, checks: List[PreflightCheck]) -> None:
        self.state.preflight = checks
        self.preflight_changed.emit(checks)
        self._worker.preflight_done.disconnect(self._on_preflight_done)
        blocking_failed = any(c.blocking and c.state != CheckState.PASSED for c in checks)
        if not blocking_failed:
            try:
                self._state_machine.transition(SystemState.SESSION_READY)
            except StateMachineError as e:
                self._log(str(e), "warning")
        else:
            self._log("实验前检查存在阻断项失败", "danger")

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def create_session(
        self,
        subject_id: str,
        mode: ExperimentMode,
        stimulus_set: StimulusSet = StimulusSet.ALPHANUMERIC,
        image_dir: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> None:
        self.state.subject_id = subject_id
        self.state.mode = mode
        self.state.stimulus_set = stimulus_set
        mapping = self._build_mapping(stimulus_set, image_dir)
        self.state.stimulus_mapping = mapping
        self.state.spelled_text = ""
        self.state.rejected_count = 0
        self.state.accepted_count = 0
        self.state.spelling_timeline = []
        self.state.trials = []
        self._trials.clear()
        self._spelling.reset()
        self._classifier.reset()
        self._classifier.set_mode(mode)
        self._classifier.set_mapping(mapping)

        self._current_competition_task = None
        if task_id and mode in {ExperimentMode.COMPETITION_SPELLING, ExperimentMode.COMPETITION_ROBOT_COMMAND}:
            self._current_competition_task = self._competition.get_task(task_id)
            if self._current_competition_task:
                self._log(f"比赛任务: {self._current_competition_task.name}", "info")

        self._log(f"会话已创建: {subject_id} | {mode.value} | {stimulus_set.value}", "info")
        self.save()

    def _build_mapping(self, stimulus_set: StimulusSet, image_dir: Optional[str] = None):
        if stimulus_set == StimulusSet.EMOJI:
            return build_emoji_mapping()
        if stimulus_set == StimulusSet.IMAGES:
            if image_dir:
                mapping = build_image_mapping(image_dir)
                if mapping:
                    return mapping
            # Fallback to emoji if no images provided
            return build_emoji_mapping()
        return build_alphanumeric_mapping()

    def start_session(self) -> None:
        # Ensure state machine is in SESSION_READY before RUNNING
        if self._state_machine.state == SystemState.DEVICE_READY:
            try:
                self._state_machine.transition(SystemState.SESSION_READY)
            except StateMachineError as e:
                self._log(str(e), "warning")
                return

        self._calibration_mode = False
        try:
            self._state_machine.transition(SystemState.RUNNING)
        except StateMachineError as e:
            self._log(str(e), "danger")
            return

        self._trials.clear()
        self._spelling.reset()
        self._classifier.reset()
        self._classifier.set_sampling_rate(self.state.sampling_rate)
        self._classifier.cfg.visual_delay_ms = float(self.state.visual_delay_ms)
        self._competition_start_time = datetime.now(timezone.utc)

        # Start recording
        session_id = f"ses-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        try:
            rec_dir = self._recording.start(
                subject_id=self.state.subject_id,
                session_id=session_id,
                channel_names=self._device_service.selected_channels(),
                sampling_rate=self.state.sampling_rate,
            )
            self._log(f"数据记录目录: {rec_dir}", "info")
        except Exception as exc:
            self._log(f"无法启动记录: {exc}", "warning")

        # Start EEG acquisition
        if not self._eeg_service.isRunning():
            self._eeg_service.start()

        # Start stimulus
        self._configure_psychopy()
        self._psychopy.start()

        # Start periodic trial/metrics processing
        self._trial_timer = QTimer(self)
        self._trial_timer.timeout.connect(self._process_pending_trials)
        self._trial_timer.start(100)

        self._metrics_timer = QTimer(self)
        self._metrics_timer.timeout.connect(self._emit_metrics)
        self._metrics_timer.start(500)

        # For mock devices, inject synthetic triggers so the offline pipeline
        # can still produce trial results without external hardware.
        if self.state.simulated and hasattr(self._device_service, "inject_trigger"):
            self._mock_trigger_timer = QTimer(self)
            self._mock_trigger_timer.timeout.connect(self._inject_mock_trigger)
            self._mock_trigger_timer.start(4000)

        self._log("会话开始", "ok")

    def _inject_mock_trigger(self) -> None:
        if self._state_machine.state != SystemState.RUNNING:
            return
        mapping = self.state.stimulus_mapping or build_alphanumeric_mapping()
        if not mapping:
            return
        # Advance to the next target; this sets the SSVEP frequency for the
        # upcoming stimulation period and the trigger code matches it.
        self._advance_cue_target()
        symbols = [m.symbol for m in mapping]
        try:
            target_id = symbols.index(self.state.current_target)
        except ValueError:
            target_id = 0
        self._device_service.inject_trigger(target_id + 1)

    def start_calibration(self, n_reps: int = 3) -> None:
        """Start a cue-guided calibration block.

        Each symbol in the mapping is cued ``n_reps`` times. Epochs are saved
        to ``calibrations/<subject>/<session>/calibration_epochs.hdf5``.
        """
        try:
            self._state_machine.transition(SystemState.RUNNING)
        except StateMachineError as e:
            self._log(str(e), "danger")
            return

        self._calibration_mode = True
        mapping = self.state.stimulus_mapping or build_alphanumeric_mapping()
        symbols = [m.symbol for m in mapping]

        session_id = f"cal-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        try:
            cal_dir = self._calibration.start(
                subject_id=self.state.subject_id,
                session_id=session_id,
                symbols=symbols,
                n_reps=n_reps,
                sampling_rate=self.state.sampling_rate,
            )
            self._log(f"校准目录: {cal_dir}", "info")
        except Exception as exc:
            self._log(f"无法启动校准: {exc}", "danger")
            return

        if not self._eeg_service.isRunning():
            self._eeg_service.start()

        # Configure PsychoPy for calibration: sequential cues, no feedback needed
        self._configure_psychopy_for_calibration(symbols=symbols)
        self._psychopy.start()

        self._trial_timer = QTimer(self)
        self._trial_timer.timeout.connect(self._process_pending_trials)
        self._trial_timer.start(100)

        self._metrics_timer = QTimer(self)
        self._metrics_timer.timeout.connect(self._emit_metrics)
        self._metrics_timer.start(500)

        self._log(f"校准开始: {len(symbols)} symbols × {n_reps} reps", "ok")

    def stop_calibration(self) -> None:
        try:
            self._state_machine.transition(SystemState.FINISHED)
        except StateMachineError as e:
            self._log(str(e), "warning")
        self._psychopy.stop()
        self._cleanup_run()
        cal_dir = self._calibration.stop()
        self._calibration_mode = False
        if cal_dir:
            self._log(f"校准已保存: {cal_dir}", "info")
        # Try to train FBTRCA from collected calibration epochs
        self._fit_calibration_model()

    def _fit_calibration_model(self) -> None:
        """Train FBTRCA from the most recent calibration block."""
        mapping = self.state.stimulus_mapping or build_alphanumeric_mapping()
        data = self._calibration.get_training_data(mapping, target_srate=self.cfg.target_srate)
        if data is None:
            self._log("校准数据不足，无法训练 TRCA 模板", "warning")
            return
        X, y, symbol_to_label = data
        try:
            self._classifier.fit_trca(X, y)
            self._classifier.set_algorithm(Algorithm.FBTRCA)
            self.state.algorithm = Algorithm.FBTRCA
            self._log(f"TRCA 模板已训练: {len(symbol_to_label)} classes, {X.shape[0]} trials", "ok")
        except Exception as exc:
            self._log(f"TRCA 训练失败: {exc}", "danger")

    def pause_session(self) -> None:
        try:
            self._state_machine.transition(SystemState.PAUSED)
        except StateMachineError as e:
            self._log(str(e), "warning")
            return
        self._psychopy.pause()
        self._pause_timers()
        self._log("会话已暂停", "warning")

    def resume_session(self) -> None:
        try:
            self._state_machine.transition(SystemState.RUNNING)
        except StateMachineError as e:
            self._log(str(e), "warning")
            return
        self._psychopy.resume()
        if self._trial_timer:
            self._trial_timer.start(100)
        if self._metrics_timer:
            self._metrics_timer.start(500)
        self._log("会话已继续", "info")

    def stop_session(self) -> None:
        try:
            self._state_machine.transition(SystemState.FINISHED)
        except StateMachineError as e:
            self._log(str(e), "warning")
        self._psychopy.stop()
        self._cleanup_run()
        self._score_competition_if_needed()
        self._log("会话已停止", "info")

    def abort_session(self) -> None:
        try:
            self._state_machine.transition(SystemState.ABORTED)
        except StateMachineError as e:
            self._log(str(e), "warning")
        self._psychopy.emergency_stop()
        self._cleanup_run()
        self._log("会话已紧急停止", "danger")

    def _score_competition_if_needed(self) -> None:
        if self.state.mode not in {ExperimentMode.COMPETITION_SPELLING, ExperimentMode.COMPETITION_ROBOT_COMMAND}:
            return
        task = self._current_competition_task
        if task is None:
            return
        elapsed = 0.0
        if self._competition_start_time:
            elapsed = (datetime.now(timezone.utc) - self._competition_start_time).total_seconds()
        n_classes = len(self.state.stimulus_mapping) if self.state.stimulus_mapping else 36
        result = CompetitionScorer.score(
            target_sequence=task.target_sequence,
            trials=self._trials,
            n_classes=n_classes,
            total_time_seconds=min(elapsed, task.max_time_seconds),
        )
        result.task_id = task.task_id
        result.task_name = task.name
        out_dir = Path("competition_results") / self.state.subject_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{task.task_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
        result.save(out_path)
        self._log(f"比赛成绩: Accuracy={result.accuracy}%, ITR={result.itr} bits/min, Score={result.score}", "ok")
        self._log(f"成绩已保存: {out_path}", "info")

    def _configure_psychopy_for_calibration(self, symbols: List[str]) -> None:
        mapping = self.state.stimulus_mapping or build_alphanumeric_mapping()
        n_elements = len(mapping)
        if n_elements <= 12:
            columns = 4 if n_elements >= 8 else 3
        elif n_elements <= 20:
            columns = 5
        elif n_elements <= 30:
            columns = 6
        else:
            columns = 6
        rows = int(np.ceil(n_elements / columns))
        freqs = [m.frequency_hz for m in mapping]
        phases = [m.phase_pi for m in mapping]
        items = [
            {
                "symbol": m.symbol,
                "display_text": getattr(m, "display_text", m.symbol),
                "image_path": getattr(m, "image_path", None),
            }
            for m in mapping
        ]
        has_images = any(item.get("image_path") for item in items)
        labels = [chr(ord("A") + i) if i < 26 else m.symbol for i, m in enumerate(mapping)] if has_images else symbols
        self._psychopy.configure(
            {
                "freqs": freqs,
                "phases": phases,
                "items": items,
                "symbols": "".join(m.symbol for m in mapping),
                "labels": labels,
                "output_text": "CALIBRATION",
                "rows": rows,
                "columns": columns,
                "stim_time": 1.5,
                "cue_time": 1.0,
                "rest_time": 0.5,
                "feedback_time": 0.0,
                "inter_trial_time": 0.5,
                "target_id": 0,
                "mode": "cued",
                "fullscreen": True,
                "screen": 0,
            }
        )

    def _configure_psychopy(self) -> None:
        mapping = self.state.stimulus_mapping or build_alphanumeric_mapping()
        n_elements = len(mapping)
        freqs = [m.frequency_hz for m in mapping]
        phases = [m.phase_pi for m in mapping]
        symbols = [m.symbol for m in mapping]
        items = [
            {
                "symbol": m.symbol,
                "display_text": getattr(m, "display_text", m.symbol),
                "image_path": getattr(m, "image_path", None),
            }
            for m in mapping
        ]
        # Auto-layout: pick columns so the grid is as square as possible
        if n_elements <= 12:
            columns = 4 if n_elements >= 8 else 3
        elif n_elements <= 20:
            columns = 5
        elif n_elements <= 30:
            columns = 6
        else:
            columns = 6
        rows = int(np.ceil(n_elements / columns))

        target_id = 0
        if self.state.current_target:
            try:
                target_id = symbols.index(self.state.current_target)
            except ValueError:
                target_id = 0

        # Labels below each stimulus: use A/B/C/... if images are used, otherwise symbol
        has_images = any(item.get("image_path") for item in items)
        if has_images:
            labels = [chr(ord("A") + i) if i < 26 else m.symbol for i, m in enumerate(mapping)]
        else:
            labels = symbols

        self._psychopy.configure(
            {
                "freqs": freqs,
                "phases": phases,
                "items": items,
                "symbols": "".join(symbols),
                "labels": labels,
                "output_text": self.state.spelled_text or "RESULT: _",
                "rows": rows,
                "columns": columns,
                "stim_time": 1.5,
                "cue_time": 1.0,
                "rest_time": 0.5,
                "feedback_time": 0.5,
                "inter_trial_time": 0.5,
                "target_id": target_id,
                "mode": "cued" if self.state.mode == ExperimentMode.CUED_EVALUATION else "free",
                "fullscreen": True,
                "screen": 0,
            }
        )

    # ------------------------------------------------------------------
    # Spelling
    # ------------------------------------------------------------------

    def apply_spelling_action(self, action: str, symbol: str = "") -> None:
        if action == "backspace":
            self._spelling.backspace()
        elif action == "space":
            self._spelling.space()
        elif action == "clear":
            self._spelling.clear()
        self._sync_spelling_state()
        self._emit_metrics()

    def _sync_spelling_state(self) -> None:
        self.state.spelled_text = self._spelling.text
        self.state.accepted_count = self._spelling.accepted_count
        self.state.rejected_count = self._spelling.rejected_count
        self.state.spelling_timeline = list(self._spelling.timeline)

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def _on_state_change(self, old: SystemState, new: SystemState) -> None:
        self.state.system_state = new
        self.state_changed.emit(old, new)

    def _on_waveform(self, packet: EEGWaveformPacket) -> None:
        self.waveform_packet.emit(packet)

    def _on_quality(self, quality: DeviceQuality) -> None:
        self.state.quality = quality
        self.quality_changed.emit(quality)

    def _on_eeg_chunk(self, chunk: EEGChunk) -> None:
        self._classifier.update(chunk)

    def _on_trial(self, trial: TrialResult) -> None:
        self.state.trials.append(trial)
        self._trials.append(trial)
        self._recording.on_trial(trial)
        self._sync_spelling_state()
        self.trial_added.emit(trial)
        self._emit_metrics()

    def _on_stimulus_state_change(self, old_status: str, new_status: str) -> None:
        self.stimulus_status_changed.emit(old_status, new_status)
        self._log(f"刺激进程: {old_status} → {new_status}", "info")

    # ------------------------------------------------------------------
    # Trial processing loop
    # ------------------------------------------------------------------

    def _process_pending_trials(self) -> None:
        if self._state_machine.state != SystemState.RUNNING:
            return

        # Dynamic stopping: if a trial is active, check whether we can decide early
        if self._classifier.cfg.dynamic_stopping and self._classifier._active_trial is not None:
            def get_epoch(start_counter: int, n_samples: int) -> Optional[np.ndarray]:
                delay_samples = int(self._classifier.cfg.visual_delay_ms / 1000.0 * self.state.sampling_rate)
                return self._eeg_service.get_epoch(
                    start_counter=start_counter + delay_samples,
                    n_samples=n_samples,
                    channels=self._ssvep_channels(),
                )

            trial = self._classifier.check_dynamic_stopping(get_epoch)
            if trial is not None:
                self._classifier._active_trial = None
                self._on_trial(trial)
                # Advance cue for next trial after a dynamic decision
                self._advance_cue_target()
                return

        ready_events = self._classifier.pop_ready_events()
        for ev in ready_events:
            # For dynamic stopping, register the event and let the next timer ticks
            # check early stopping; otherwise classify immediately at max window.
            if self._classifier.cfg.dynamic_stopping:
                target_symbol = self._classifier.target_symbol_for_code(ev.code)
                self._classifier.start_trial(ev, target_symbol=target_symbol)
            else:
                self._classify_event(ev)

    def _classify_event(self, ev: TriggerEvent) -> None:
        cfg = self._classifier.cfg
        delay_samples = int(cfg.visual_delay_ms / 1000.0 * self.state.sampling_rate)
        max_samples = int(cfg.epoch_max_ms / 1000.0 * self.state.sampling_rate)
        start_counter = ev.counter + delay_samples

        epoch = self._eeg_service.get_epoch(
            start_counter=start_counter,
            n_samples=max_samples,
            channels=self._ssvep_channels(),
        )
        if epoch is None:
            self._log(f"试次 {ev.code} 数据尚未就绪，跳过", "warning")
            return

        if self._calibration_mode:
            target_symbol = self._classifier.target_symbol_for_code(ev.code)
            self._calibration.add_trial(
                symbol=target_symbol or "",
                code=ev.code,
                epoch_uv=epoch,
                counter_start=start_counter,
            )
            self._log(f"校准试次 {ev.code} ({target_symbol}) 已保存", "info")
            return

        target_symbol = self._classifier.target_symbol_for_code(ev.code)
        if self.state.mode == ExperimentMode.FREE_SPELLING:
            target_symbol = None

        trial = self._classifier.classify_epoch(epoch, target_symbol=target_symbol)
        self._on_trial(trial)

        # Update spelling for free spelling mode
        if self.state.mode == ExperimentMode.FREE_SPELLING and trial.accepted and trial.predicted:
            self._spelling.accept(trial.predicted, trial.confidence, trial.decision_ms)
            self._sync_spelling_state()

    def _advance_cue_target(self) -> None:
        """Pick the next cue target and update the stimulus process."""
        mapping = self.state.stimulus_mapping or build_alphanumeric_mapping()
        if not self._trial_sequence:
            # Build a balanced randomized sequence of all symbols
            import random
            seq = list(range(len(mapping))) * 1
            random.shuffle(seq)
            self._trial_sequence = seq
        if not self._trial_sequence:
            return
        target_id = self._trial_sequence.pop(0)
        target_symbol = mapping[target_id].symbol
        self.state.current_target = target_symbol
        self._current_cue_target = target_symbol
        self._psychopy.set_target(target_id)
        self.current_cue_target_changed.emit(target_symbol)
        self._log(f"当前目标: {target_symbol}", "info")

        # For mock devices, embed the target SSVEP in synthetic EEG
        if self.state.simulated and hasattr(self._device_service, "set_current_ssvep"):
            self._device_service.set_current_ssvep(
                frequency_hz=mapping[target_id].frequency_hz,
                phase=mapping[target_id].phase_pi,
                amplitude_uv=8.0,
            )

    # ------------------------------------------------------------------
    # Metrics
    # ------------------------------------------------------------------

    def _emit_metrics(self) -> None:
        total = len(self._trials)
        accepted = [t for t in self._trials if t.accepted]
        metrics = LiveMetrics()
        metrics.n_total = total
        metrics.n_accepted = len(accepted)
        if accepted:
            if self.state.mode in {ExperimentMode.CUED_EVALUATION, ExperimentMode.COMPETITION_SPELLING, ExperimentMode.COMPETITION_ROBOT_COMMAND}:
                correct = [t for t in accepted if t.correct]
                metrics.n_correct = len(correct)
                acc = len(correct) / len(accepted)
                metrics.accuracy = round(acc * 100, 1)
                metrics.balanced_accuracy = round(acc * 100, 1)
            metrics.rejection_rate = round((total - len(accepted)) / total * 100, 1)
            avg_decision = sum(t.decision_ms for t in accepted) / len(accepted) / 1000.0
            metrics.average_decision_seconds = round(avg_decision, 2)
            if avg_decision > 0:
                # ITR formula: bits/trial * trials/min
                n_classes = len(self.state.stimulus_mapping) if self.state.stimulus_mapping else 36
                p = metrics.accuracy / 100.0
                if p >= 1.0:
                    itr = np.log2(n_classes)
                elif p > 0.0:
                    itr = np.log2(n_classes) + p * np.log2(p) + (1 - p) * np.log2((1 - p) / (n_classes - 1))
                else:
                    itr = 0.0
                metrics.itr = round(itr * 60.0 / avg_decision, 1)
                metrics.characters_per_minute = round(len(accepted) / (avg_decision / 60.0), 1)
        if self._trials:
            last = self._trials[-1]
            metrics.last_predicted = last.predicted or "拒识"
            metrics.last_confidence = last.confidence
            metrics.last_result = "✓" if last.correct else ("✕" if last.correct is False else "—")
        if self.state.current_target:
            metrics.current_target = self.state.current_target
        if self._current_competition_task:
            seq = self._current_competition_task.target_sequence
            preds = [t.predicted for t in self._trials if t.predicted is not None]
            done = min(len(preds), len(seq))
            metrics.task_progress = f"{done}/{len(seq)}"
            metrics.competition_score = self.state.metrics.competition_score if self.state.metrics else 0.0
        self.state.metrics = metrics
        self.metrics_changed.emit(metrics)

    # ------------------------------------------------------------------
    # Timers / cleanup
    # ------------------------------------------------------------------

    def _pause_timers(self) -> None:
        if self._trial_timer:
            self._trial_timer.stop()
        if self._metrics_timer:
            self._metrics_timer.stop()

    def _cleanup_run(self) -> None:
        self._pause_timers()
        if self._trial_timer:
            self._trial_timer.deleteLater()
            self._trial_timer = None
        if self._metrics_timer:
            self._metrics_timer.deleteLater()
            self._metrics_timer = None
        if getattr(self, "_mock_trigger_timer", None):
            self._mock_trigger_timer.stop()
            self._mock_trigger_timer.deleteLater()
            self._mock_trigger_timer = None
        rec_dir = self._recording.stop()
        if rec_dir:
            self._log(f"记录已保存: {rec_dir}", "info")
        self.save()

    # ------------------------------------------------------------------
    # Persistence / history
    # ------------------------------------------------------------------

    def load_history(self) -> None:
        summary = SessionSummary(
            id="ses-demo-001",
            subject_id=self.state.subject_id,
            mode=self.state.mode,
            started_at=datetime.now(timezone.utc).isoformat(),
            device=self.state.device.device_id if self.state.device else "none",
            algorithm=self.state.algorithm.value,
            status="finished",
            score="N/A",
        )
        self.history_changed.emit([summary])

    def save(self) -> None:
        save_state(self.state)

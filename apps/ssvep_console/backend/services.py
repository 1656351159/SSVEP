"""Backend service implementations.

This version delegates to the same real/eego-aware services used by the local
PyQt console, so the FastAPI backend can also drive real amplifiers and
classifiers.
"""

from __future__ import annotations

import random
import time
from datetime import datetime, timezone
from typing import Dict, List

from backend.models import (
    DeviceCapabilities,
    DeviceQuality,
    SessionConfig,
    SessionState,
    StimulusMapping,
    TrialResult,
    WaveformPacket,
)
from core.types import Algorithm, ExperimentMode, SystemState
from services.classifier_service import ClassifierConfig, SSVEPClassifierService
from services.device_adapter import BaseDeviceService, EEGChunk
from services.eeg_stream_service import EEGStreamService
from services.mock_device_service import MockDeviceService
from services.session_service import SessionService
from services.spelling_state import SpellingState
from services.stimulus_config import build_az_mapping


class DeviceService:
    """Device service for the FastAPI backend."""

    def __init__(self, impl: BaseDeviceService | None = None) -> None:
        self._impl = impl or MockDeviceService()
        self._quality = DeviceQuality()

    def discover(self) -> List[DeviceCapabilities]:
        return self._impl.discover()

    def connect(self, cap: DeviceCapabilities) -> DeviceQuality:
        self._quality = self._impl.connect(
            cap,
            sampling_rate=cap.sampling_rates[0] if cap.sampling_rates else 1000,
            reference_channels=["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"],
        )
        return self._quality

    def disconnect(self) -> None:
        self._impl.disconnect()

    def tick_quality(self) -> DeviceQuality:
        return self._impl.tick_quality()


class SessionServiceBackend:
    """Session service for the FastAPI backend."""

    def __init__(self, device_service: DeviceService) -> None:
        self._device_service = device_service
        self._session_id = ""
        self._spelling = SpellingState()
        self._classifier = SSVEPClassifierService(ClassifierConfig())
        self._system_state = "IDLE"
        self._mode = "cued_evaluation"
        self._subject_id = "sub-001"
        self._algorithm = "fbscca"
        self._trials: List[TrialResult] = []

    def create(self, cfg: SessionConfig) -> str:
        mode_enum = (
            ExperimentMode.CUED_EVALUATION
            if cfg.mode == "cued_evaluation"
            else ExperimentMode.FREE_SPELLING
        )
        self._mode = cfg.mode
        self._subject_id = cfg.subject_id
        self._algorithm = cfg.algorithm
        self._session_id = f"ses-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        self._spelling.reset()
        self._classifier.reset()
        self._classifier.set_mode(mode_enum)
        self._trials.clear()
        return self._session_id

    def control(self, action: str) -> None:
        self._system_state = {
            "start": "RUNNING",
            "pause": "PAUSED",
            "resume": "RUNNING",
            "stop": "FINISHED",
            "abort": "ABORTED",
        }.get(action, self._system_state)

    def get_state(self) -> SessionState:
        metrics = self._compute_metrics()
        return SessionState(
            session_id=self._session_id,
            system_state=self._system_state,
            mode=self._mode,
            subject_id=self._subject_id,
            algorithm=self._algorithm,
            spelled_text=self._spelling.text,
            metrics={
                "accuracy": metrics.accuracy,
                "balanced_accuracy": metrics.balanced_accuracy,
                "itr": metrics.itr,
                "rejection_rate": metrics.rejection_rate,
                "average_decision_seconds": metrics.average_decision_seconds,
                "characters_per_minute": metrics.characters_per_minute,
            },
        )

    def _compute_metrics(self) -> Dict[str, float]:
        from core.types import LiveMetrics

        total = len(self._trials)
        accepted = [t for t in self._trials if t.accepted]
        metrics = LiveMetrics()
        if accepted:
            mode_enum = ExperimentMode.CUED_EVALUATION if self._mode == "cued_evaluation" else ExperimentMode.FREE_SPELLING
            if mode_enum == ExperimentMode.CUED_EVALUATION:
                correct = [t for t in accepted if t.correct]
                acc = len(correct) / len(accepted)
                metrics.accuracy = round(acc * 100, 1)
                metrics.balanced_accuracy = round(acc * 100, 1)
            metrics.rejection_rate = round((total - len(accepted)) / total * 100, 1)
            avg_decision = sum(t.decision_ms for t in accepted) / len(accepted) / 1000.0
            metrics.average_decision_seconds = round(avg_decision, 2)
            if avg_decision > 0:
                metrics.itr = round(60.0 * (metrics.accuracy / 100.0) / avg_decision, 1)
                metrics.characters_per_minute = round(len(accepted) / (avg_decision / 60.0), 1)
        return metrics

    def get_stimulus_mapping(self) -> List[StimulusMapping]:
        return [
            StimulusMapping(
                target_id=m.target_id,
                symbol=m.symbol,
                frequency_hz=m.frequency_hz,
                phase_pi=m.phase_pi,
                row=m.row,
                column=m.column,
            )
            for m in build_az_mapping()
        ]


class WaveformService:
    """Waveform generator for the FastAPI backend (mock until eego is connected)."""

    def next_packet(self, channels: List[str]) -> WaveformPacket:
        samples = []
        t_base = time.time()
        for k in range(10):
            t = t_base + k / 100.0
            frame = []
            for idx, _ in enumerate(channels):
                import math

                alpha = 0.8 * math.sin(2 * math.pi * 10 * t)
                ssvep = 0.5 * math.sin(2 * math.pi * (8 + idx * 0.5) * t)
                noise = random.gauss(0, 0.3)
                frame.append(round(alpha + ssvep + noise, 3))
            samples.append(frame)
        return WaveformPacket(
            channels=channels,
            unit="uV",
            display_sampling_rate=100,
            start_counter=int(t_base * 1000),
            samples=samples,
        )


class BackendApp:
    def __init__(self) -> None:
        self.devices = DeviceService()
        self.sessions = SessionServiceBackend(self.devices)
        self.waveforms = WaveformService()

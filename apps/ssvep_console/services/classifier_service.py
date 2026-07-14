"""Event-driven SSVEP classification service.

Subscribes to EEG chunks from EEGStreamService, detects trigger onsets, extracts
trials aligned to the stimulus onset, and classifies them using MetaBCI's
filter-bank CCA (FBSCCA) or TRCA/TDCA after calibration.

For the first milestone this runs without subject-specific calibration:
FBSCCA uses only sinusoidal reference signals. FBTRCA/FBTDCA require labelled
epochs collected during a calibration block.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

import numpy as np
from mne.filter import resample

from core.types import Algorithm, ExperimentMode, StimulusItem, TrialResult
from services.device_adapter import EEGChunk
from services.stimulus_config import build_alphanumeric_mapping


@dataclass
class ClassifierConfig:
    algorithm: Algorithm = Algorithm.FBSCCA
    channels: List[str] = None
    target_srate: int = 250
    n_harmonics: int = 5
    visual_delay_ms: float = 140.0
    epoch_min_ms: float = 500.0
    epoch_max_ms: float = 1500.0
    confidence_threshold: float = 0.3
    dynamic_stopping: bool = True
    ds_min_ms: float = 500.0
    ds_max_ms: float = 1500.0
    ds_confidence_threshold: float = 0.6

    def __post_init__(self):
        if self.channels is None:
            self.channels = ["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"]


@dataclass
class TriggerEvent:
    code: int
    counter: int
    host_timestamp: float


class SSVEPClassifierService:
    """Classifies SSVEP trials from streamed EEG chunks."""

    def __init__(self, cfg: Optional[ClassifierConfig] = None, mapping: Optional[List[StimulusItem]] = None):
        self.cfg = cfg or ClassifierConfig()
        self._mapping = mapping or build_alphanumeric_mapping()
        self._freqs = np.array([m.frequency_hz for m in self._mapping], dtype=np.float64)
        self._phases = np.array([m.phase_pi for m in self._mapping], dtype=np.float64)
        self._estimator = None
        self._references = None
        self._trca_estimator = None
        self._calibration_data: Optional[Dict[int, List[np.ndarray]]] = None
        self._pending_triggers: List[TriggerEvent] = []
        self._trial_counter = 0
        self._mode = ExperimentMode.CUED_EVALUATION
        self._callbacks: List[Callable[[TrialResult], None]] = []
        self._sampling_rate = 1000
        self._latest_chunk_counter = 0
        self._active_trial: Optional[Dict[str, Any]] = None
        self._build_estimator()

    def set_mapping(self, mapping: List[StimulusItem]) -> None:
        """Update the stimulus mapping (e.g. when switching from A-Z to alphanumeric)."""
        self._mapping = mapping
        self._freqs = np.array([m.frequency_hz for m in mapping], dtype=np.float64)
        self._phases = np.array([m.phase_pi for m in mapping], dtype=np.float64)
        self._build_estimator()

    def set_algorithm(self, algorithm: Algorithm) -> None:
        """Switch algorithm at runtime (e.g. after calibration select FBTRCA)."""
        self.cfg.algorithm = algorithm
        self._build_estimator()

    def fit_trca(self, X: np.ndarray, y: np.ndarray) -> None:
        """Fit FBTRCA on calibrated epochs.

        Args:
            X: (n_trials, n_channels, n_samples)
            y: (n_trials,) integer class labels aligned with current mapping order.
        """
        try:
            from metabci.brainda.algorithms.decomposition import FBTRCA
            from metabci.brainda.algorithms.decomposition.base import generate_filterbank

            high = min(88.0, self.cfg.target_srate / 2.0 - 5.0)
            passbands, stopbands = [], []
            for low in [6.0, 14.0, 22.0, 30.0, 38.0]:
                if low + 4.0 >= high:
                    continue
                passbands.append([low, high])
                stopbands.append([max(1.0, low - 2.0), min(high + 2.0, self.cfg.target_srate / 2.0 - 1.0)])
            if not passbands:
                raise ValueError("Sampling rate too low for filter bank")

            filterweights = np.arange(1, len(passbands) + 1, dtype=np.float64) ** (-1.25) + 0.25
            filterbank = generate_filterbank(passbands, stopbands, self.cfg.target_srate)
            self._trca_estimator = FBTRCA(
                filterbank, n_components=1, ensemble=True, filterweights=filterweights, n_jobs=1
            )
            self._trca_estimator.fit(X, y)
        except Exception as exc:
            self._trca_estimator = None
            import warnings
            warnings.warn(f"FBTRCA fit failed: {exc}")

    def on_prediction(self, callback: Callable[[TrialResult], None]) -> None:
        self._callbacks.append(callback)

    def unregister(self, callback: Callable[[TrialResult], None]) -> None:
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def set_sampling_rate(self, srate: int) -> None:
        self._sampling_rate = int(srate)
        self._build_estimator()

    def set_mode(self, mode: ExperimentMode) -> None:
        self._mode = mode

    def reset(self) -> None:
        self._pending_triggers.clear()
        self._trial_counter = 0
        self._active_trial = None

    def update(self, chunk: EEGChunk) -> None:
        """Detect trigger onsets and queue them for classification.

        AppController must poll ``pop_ready_events()`` and supply EEG epochs via
        ``classify_epoch()``.
        """
        if chunk.eeg.shape[0] == 0:
            return
        self._latest_chunk_counter = int(chunk.counter[-1])

        trigger = chunk.trigger
        if trigger[0] != 0 and len(self._pending_triggers) == 0:
            self._pending_triggers.append(
                TriggerEvent(
                    code=int(trigger[0]),
                    counter=int(chunk.counter[0]),
                    host_timestamp=float(chunk.host_timestamp[0]),
                )
            )
        onsets = np.where((trigger[1:] != 0) & (trigger[:-1] == 0))[0]
        for idx in onsets:
            self._pending_triggers.append(
                TriggerEvent(
                    code=int(trigger[idx + 1]),
                    counter=int(chunk.counter[idx + 1]),
                    host_timestamp=float(chunk.host_timestamp[idx + 1]),
                )
            )

    def pop_ready_events(self) -> List[TriggerEvent]:
        """Return events whose maximum epoch window has elapsed."""
        delay_samples = int(self.cfg.epoch_max_ms / 1000.0 * self._sampling_rate)
        ready = [
            ev for ev in self._pending_triggers
            if self._latest_chunk_counter >= ev.counter + delay_samples
        ]
        self._pending_triggers = [
            ev for ev in self._pending_triggers
            if self._latest_chunk_counter < ev.counter + delay_samples
        ]
        return ready

    def check_dynamic_stopping(
        self,
        get_epoch_callback: Callable[[int, int], Optional[np.ndarray]],
    ) -> Optional[TrialResult]:
        """Periodically check if the active trial can be decided early.

        Args:
            get_epoch_callback: callable(start_counter, n_samples) -> epoch array.

        Returns a TrialResult if a decision has been made, otherwise None.
        """
        if not self.cfg.dynamic_stopping or not self._active_trial:
            return None

        ev = self._active_trial["event"]
        target_symbol = self._active_trial.get("target_symbol")
        min_samples = int(self.cfg.ds_min_ms / 1000.0 * self._sampling_rate)
        max_samples = int(self.cfg.ds_max_ms / 1000.0 * self._sampling_rate)
        elapsed = self._latest_chunk_counter - ev.counter

        if elapsed < min_samples:
            return None
        if elapsed >= max_samples:
            # Force final decision at max window
            epoch = get_epoch_callback(ev.counter, max_samples)
            if epoch is None:
                return None
            return self.classify_epoch(epoch, target_symbol=target_symbol)

        # Try with current available window
        epoch = get_epoch_callback(ev.counter, elapsed)
        if epoch is None:
            return None
        trial = self.classify_epoch(epoch, target_symbol=target_symbol)
        if trial.accepted and trial.confidence >= self.cfg.ds_confidence_threshold:
            return trial
        return None

    def start_trial(self, event: TriggerEvent, target_symbol: Optional[str] = None) -> None:
        """Mark a trigger event as the currently active trial for dynamic stopping."""
        self._active_trial = {"event": event, "target_symbol": target_symbol}

    def target_symbol_for_code(self, code: int) -> Optional[str]:
        target_id = code - 1 if code > 0 and code <= len(self._mapping) else None
        return self._mapping[target_id].symbol if target_id is not None else None

    def classify_epoch(
        self,
        epoch_uv: np.ndarray,
        target_symbol: Optional[str] = None,
    ) -> TrialResult:
        """Classify a single trial epoch.

        Args:
            epoch_uv: (n_samples, n_channels) array in microvolts.
            target_symbol: Ground-truth symbol for cued evaluation; None for free spelling.

        Returns:
            TrialResult with prediction, confidence, and timing.
        """
        start = time.perf_counter()
        self._trial_counter += 1

        x = self._preprocess(epoch_uv)
        if x is None:
            return TrialResult(
                id=self._trial_counter,
                target=target_symbol,
                predicted=None,
                confidence=0.0,
                accepted=False,
                correct=None if self._mode == ExperimentMode.FREE_SPELLING else (target_symbol == None),
                decision_ms=0.0,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

        features = self._extract_features(x)
        pred_index = int(np.argmax(features))
        confidence = self._confidence_from_features(features)
        # For dynamic stopping, use the higher ds threshold; for fixed window use cfg threshold
        accepted = confidence >= self.cfg.confidence_threshold
        predicted_symbol = self._mapping[pred_index].symbol if accepted else None

        decision_ms = (time.perf_counter() - start) * 1000
        correct = None
        if self._mode == ExperimentMode.CUED_EVALUATION and target_symbol is not None:
            correct = predicted_symbol == target_symbol

        return TrialResult(
            id=self._trial_counter,
            target=target_symbol,
            predicted=predicted_symbol,
            confidence=round(confidence, 3),
            accepted=accepted,
            correct=correct,
            decision_ms=round(decision_ms, 1),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def _preprocess(self, epoch_uv: np.ndarray) -> Optional[np.ndarray]:
        if epoch_uv.ndim != 2 or epoch_uv.shape[0] == 0:
            return None
        x = epoch_uv.T  # (channels, samples)
        x = x - np.mean(x, axis=-1, keepdims=True)
        std = np.std(x)
        if std > 0:
            x = x / std

        # Infer the sampling rate from the epoch length so offline/tests work
        # even before the first EEG chunk arrives.
        inferred_srate = int(round(x.shape[-1] / (self.cfg.epoch_max_ms / 1000.0)))
        if inferred_srate != self.cfg.target_srate:
            x = resample(x, up=self.cfg.target_srate, down=inferred_srate)
        return x

    def _build_estimator(self) -> None:
        try:
            from metabci.brainda.algorithms.decomposition import FBSCCA
            from metabci.brainda.algorithms.decomposition.base import (
                generate_cca_references,
                generate_filterbank,
            )

            high = min(88.0, self.cfg.target_srate / 2.0 - 5.0)
            passbands, stopbands = [], []
            for low in [6.0, 14.0, 22.0, 30.0, 38.0]:
                if low + 4.0 >= high:
                    continue
                passbands.append([low, high])
                stopbands.append([max(1.0, low - 2.0), min(high + 2.0, self.cfg.target_srate / 2.0 - 1.0)])

            if not passbands:
                raise ValueError("Sampling rate too low for filter bank")

            filterweights = np.arange(1, len(passbands) + 1, dtype=np.float64) ** (-1.25) + 0.25
            filterbank = generate_filterbank(passbands, stopbands, self.cfg.target_srate)
            references = generate_cca_references(
                self._freqs,
                srate=self.cfg.target_srate,
                T=epoch_duration(self.cfg.epoch_max_ms / 1000.0),
                n_harmonics=self.cfg.n_harmonics,
                phases=self._phases,
            )
            self._estimator = FBSCCA(filterbank, n_components=1, filterweights=filterweights, n_jobs=1)
            fit_placeholder = np.zeros((1, 1, references.shape[-1]), dtype=np.float64)
            self._estimator.fit(X=fit_placeholder, Yf=references)
            self._references = references
        except Exception as exc:
            self._estimator = None
            self._references = None
            # Do not raise: allow the app to start and use the harmonic-power fallback.
            import warnings

            warnings.warn(f"FBSCCA unavailable, using harmonic-power fallback: {exc}")

    def _extract_features(self, x: np.ndarray) -> np.ndarray:
        """Return feature vector over all classes."""
        if self.cfg.algorithm in {Algorithm.FBTRCA, Algorithm.FBTDCA} and self._trca_estimator is not None:
            trial = x[np.newaxis, :, :]
            features = np.asarray(self._trca_estimator.transform(trial))[0]
            # FBTRCA transform returns (n_trials, n_classes * n_banks). Sum per-class.
            n_classes = len(self._mapping)
            n_banks = features.size // n_classes
            if n_banks > 1:
                features = features.reshape(n_banks, n_classes).sum(axis=0)
            return features

        if self._estimator is None:
            # Harmonic-power fallback
            return self._harmonic_power_features(x)

        # x shape: (channels, samples); add trial/batch dimension
        trial = x[np.newaxis, :, :]
        features = np.asarray(self._estimator.transform(trial))[0]
        return features

    def _harmonic_power_features(self, x: np.ndarray) -> np.ndarray:
        n_samples = x.shape[-1]
        window = np.hanning(n_samples)
        spectrum = np.fft.rfft(x * window, axis=-1)
        freqs = np.fft.rfftfreq(n_samples, d=1.0 / self.cfg.target_srate)
        power = np.mean(np.abs(spectrum) ** 2, axis=0)

        features = []
        for freq in self._freqs:
            score = 0.0
            for harmonic in range(1, self.cfg.n_harmonics + 1):
                target = freq * harmonic
                if target >= freqs[-1]:
                    continue
                idx = int(np.argmin(np.abs(freqs - target)))
                score += (1.0 / harmonic) * power[idx]
            features.append(score)
        features = np.asarray(features, dtype=np.float64)
        if np.max(features) > 0:
            features = features / np.max(features)
        return features

    @staticmethod
    def _confidence_from_features(features: np.ndarray) -> float:
        if features.size < 2:
            return 0.0
        sorted_features = np.sort(features)
        best = float(sorted_features[-1])
        second = float(sorted_features[-2])
        if best <= 0:
            return 0.0
        return float(np.clip((best - second) / best, 0.0, 1.0))


def epoch_duration(seconds: float) -> float:
    """Return a sane analysis window duration for reference generation."""
    return max(0.5, min(2.0, seconds))

"""Strict MetaBCI FBSCCA classifier for the fixed 12-target paradigm."""

from __future__ import annotations

import inspect
import sys
import time
import types
from dataclasses import dataclass

import numpy as np
from scipy.signal import resample_poly

from .config import TARGET_FREQUENCIES, TARGET_LABELS, TARGET_PHASES_PI, OnlineConfig


def _install_asyncio_import_fallback() -> None:
    """Handle WinError 10106 while importing joblib on locked-down Windows hosts."""
    try:
        import asyncio  # noqa: F401
    except OSError as exc:
        if getattr(exc, "winerror", None) != 10106:
            raise
        fallback = types.ModuleType("asyncio")
        fallback.iscoroutine = inspect.isawaitable  # type: ignore[attr-defined]
        sys.modules["asyncio"] = fallback


@dataclass(frozen=True)
class Prediction:
    predicted_index: int
    predicted_label: str
    predicted_frequency_hz: float
    confidence: float
    features: tuple[float, ...]
    decision_time_ms: float


class MetaBCIFBSCCA:
    def __init__(self, config: OnlineConfig):
        _install_asyncio_import_fallback()
        from metabci.brainda.algorithms.decomposition import FBSCCA
        from metabci.brainda.algorithms.decomposition.base import (
            generate_cca_references,
            generate_filterbank,
        )

        self.config = config
        high = min(90.0, config.target_sampling_rate / 2.0 - 5.0)
        passbands = [[low, high] for low in (6.0, 14.0, 22.0, 30.0, 38.0) if low + 4.0 < high]
        stopbands = [
            [max(1.0, low - 2.0), min(high + 2.0, config.target_sampling_rate / 2.0 - 1.0)]
            for low, _ in passbands
        ]
        if not passbands:
            raise ValueError("Target sampling rate is too low for the SSVEP filter bank")

        filterbank = generate_filterbank(passbands, stopbands, config.target_sampling_rate)
        weights = np.arange(1, len(filterbank) + 1, dtype=np.float64) ** (-1.25) + 0.25
        references = generate_cca_references(
            np.asarray(TARGET_FREQUENCIES),
            srate=config.target_sampling_rate,
            T=config.analysis_window_seconds,
            phases=np.asarray(TARGET_PHASES_PI),
            n_harmonics=config.n_harmonics,
        )
        target_samples = int(round(config.analysis_window_seconds * config.target_sampling_rate))
        self.estimator = FBSCCA(
            filterbank=filterbank,
            n_components=1,
            filterweights=weights,
            n_jobs=1,
        )
        self.estimator.fit(X=np.zeros((1, 1, target_samples)), Yf=references)

    def predict(self, epoch_uv: np.ndarray) -> Prediction:
        started = time.perf_counter()
        epoch = np.asarray(epoch_uv, dtype=np.float64)
        expected = self.config.analysis_samples
        if epoch.ndim != 2 or epoch.shape[0] != expected:
            raise ValueError(f"Expected epoch shape ({expected}, channels), got {epoch.shape}")
        if not np.all(np.isfinite(epoch)):
            raise ValueError("Epoch contains NaN or infinite values")

        x = epoch.T
        x -= np.mean(x, axis=-1, keepdims=True)
        divisor = np.std(x, axis=-1, keepdims=True)
        x /= np.maximum(divisor, 1e-8)
        if self.config.sampling_rate != self.config.target_sampling_rate:
            x = resample_poly(
                x,
                up=self.config.target_sampling_rate,
                down=self.config.sampling_rate,
                axis=-1,
            )

        features = np.asarray(self.estimator.transform(x[np.newaxis, :, :]))[0]
        best_index = int(np.argmax(features))
        ordered = np.sort(features)
        best = float(ordered[-1])
        second = float(ordered[-2]) if ordered.size > 1 else 0.0
        confidence = float(np.clip((best - second) / max(abs(best), 1e-12), 0.0, 1.0))
        return Prediction(
            predicted_index=best_index,
            predicted_label=TARGET_LABELS[best_index],
            predicted_frequency_hz=TARGET_FREQUENCIES[best_index],
            confidence=confidence,
            features=tuple(float(value) for value in features),
            decision_time_ms=(time.perf_counter() - started) * 1000.0,
        )


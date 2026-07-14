"""SSVEP calibration data collection service.

Collects labelled epochs for each target symbol in a cue-guided block.
The saved data can later be used to train subject-specific classifiers
such as FBTRCA/FBTDCA.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from core.types import StimulusItem
from core.paths import CALIBRATIONS_DIR


@dataclass
class CalibrationTrial:
    symbol: str
    code: int
    epoch_uv: np.ndarray
    counter_start: int
    sampling_rate: int
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class CalibrationService:
    """Collect labelled epochs during a calibration block.

    Usage:
        svc = CalibrationService()
        svc.start(subject_id, session_id, symbols, n_reps)
        # For each cue trial, after epoch is available:
        svc.add_trial(symbol, code, epoch_uv, counter_start, sampling_rate)
        svc.stop()
    """

    def __init__(self, base_dir: Path | str | None = None) -> None:
        self._base_dir = Path(base_dir) if base_dir is not None else CALIBRATIONS_DIR
        self._session_dir: Optional[Path] = None
        self._trials: List[CalibrationTrial] = []
        self._symbols: List[str] = []
        self._n_reps: int = 0
        self._is_recording = False

    def start(
        self,
        subject_id: str,
        session_id: str,
        symbols: List[str],
        n_reps: int = 3,
        sampling_rate: int = 1000,
    ) -> Path:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self._session_dir = self._base_dir / subject_id / f"{session_id}_{timestamp}"
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._symbols = list(symbols)
        self._n_reps = n_reps
        self._sampling_rate = sampling_rate
        self._trials = []
        self._is_recording = True

        meta = {
            "subject_id": subject_id,
            "session_id": session_id,
            "symbols": symbols,
            "n_reps": n_reps,
            "sampling_rate": sampling_rate,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        (self._session_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return self._session_dir

    def add_trial(
        self,
        symbol: str,
        code: int,
        epoch_uv: np.ndarray,
        counter_start: int,
    ) -> None:
        if not self._is_recording:
            return
        self._trials.append(
            CalibrationTrial(
                symbol=symbol,
                code=code,
                epoch_uv=np.asarray(epoch_uv, dtype=np.float32),
                counter_start=int(counter_start),
                sampling_rate=self._sampling_rate,
            )
        )

    @property
    def trial_count(self) -> int:
        return len(self._trials)

    @property
    def expected_trials(self) -> int:
        return len(self._symbols) * self._n_reps

    def is_ready(self, min_trials_per_class: int = 2) -> bool:
        """Return True if enough epochs are collected to train a model."""
        if not self._trials:
            return False
        counts: Dict[str, int] = {}
        for t in self._trials:
            counts[t.symbol] = counts.get(t.symbol, 0) + 1
        return all(counts.get(s, 0) >= min_trials_per_class for s in self._symbols)

    def get_training_data(
        self,
        mapping: List[StimulusItem],
        target_srate: int = 250,
    ) -> Optional[tuple]:
        """Return (X, y, symbol_to_label) ready for MetaBCI FBTRCA training.

        X shape: (n_trials, n_channels, n_samples)
        y shape: (n_trials,)
        """
        from mne.filter import resample

        if not self.is_ready():
            return None

        symbol_to_label = {m.symbol: i for i, m in enumerate(mapping)}
        X_list: List[np.ndarray] = []
        y_list: List[int] = []
        for trial in self._trials:
            symbol = trial.symbol
            if symbol not in symbol_to_label:
                continue
            label = symbol_to_label[symbol]
            ep = trial.epoch_uv
            # Trim/pad to fixed length and transpose to (channels, samples)
            n_samples_target = int(trial.epoch_uv.shape[0])
            if ep.shape[0] < n_samples_target:
                continue
            x = ep[:n_samples_target].T
            if trial.sampling_rate != target_srate:
                x = resample(x, up=target_srate, down=trial.sampling_rate)
            X_list.append(x)
            y_list.append(label)
        if not X_list:
            return None
        X = np.stack(X_list, axis=0)
        y = np.asarray(y_list, dtype=np.int64)
        return X, y, symbol_to_label

    def stop(self) -> Optional[Path]:
        if not self._is_recording:
            return None
        self._is_recording = False
        if not self._trials:
            return self._session_dir

        try:
            import h5py
        except ImportError as exc:
            raise RuntimeError("h5py is required for calibration storage") from exc

        h5_path = self._session_dir / "calibration_epochs.hdf5"
        with h5py.File(h5_path, "w") as f:
            for idx, trial in enumerate(self._trials):
                grp = f.create_group(f"trial_{idx:04d}")
                grp.create_dataset("epoch", data=trial.epoch_uv)
                grp.attrs["symbol"] = trial.symbol
                grp.attrs["code"] = trial.code
                grp.attrs["counter_start"] = trial.counter_start
                grp.attrs["sampling_rate"] = trial.sampling_rate
                grp.attrs["timestamp"] = trial.timestamp

        summary = {
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "expected_trials": self.expected_trials,
            "actual_trials": self.trial_count,
            "symbols": self._symbols,
        }
        (self._session_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return self._session_dir

    @property
    def session_dir(self) -> Optional[Path]:
        return self._session_dir

    @property
    def is_recording(self) -> bool:
        return self._is_recording

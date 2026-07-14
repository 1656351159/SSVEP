"""Session recording service.

Records three data products for each session:
  1. raw_eeg.hdf5   : continuous EEG (microvolts), trigger, counter, host timestamp
  2. trials.csv     : one row per classified trial
  3. events.json    : stimulus / control events with timestamps

All files are written under sessions/<subject_id>/<session_id>/.
"""

from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from core.types import TrialResult
from core.paths import SESSIONS_DIR
from services.device_adapter import EEGChunk


@dataclass
class SessionEvent:
    timestamp: str  # ISO 8601 UTC
    event_type: str
    payload: Dict[str, Any]


class RecordingService:
    """Record EEG, trials and events for a single session."""

    def __init__(self, base_dir: Path | str | None = None):
        self._base_dir = Path(base_dir) if base_dir is not None else SESSIONS_DIR
        self._session_dir: Optional[Path] = None
        self._eeg_file: Optional[Any] = None
        self._trials_file: Optional[Path] = None
        self._events_file: Optional[Path] = None
        self._trial_writer: Optional[Any] = None
        self._events: List[SessionEvent] = []
        self._eeg_buffer: List[np.ndarray] = []
        self._trigger_buffer: List[np.ndarray] = []
        self._counter_buffer: List[np.ndarray] = []
        self._host_ts_buffer: List[np.ndarray] = []
        self._channel_names: List[str] = []
        self._sampling_rate: int = 1000
        self._flush_samples = 1000
        self._is_recording = False

    def start(
        self,
        subject_id: str,
        session_id: str,
        channel_names: List[str],
        sampling_rate: int,
    ) -> Path:
        """Create session directory and open all recorders."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self._session_dir = self._base_dir / subject_id / f"{session_id}_{timestamp}"
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._channel_names = list(channel_names)
        self._sampling_rate = sampling_rate

        self._eeg_file = self._session_dir / "raw_eeg.hdf5"
        self._trials_file = self._session_dir / "trials.csv"
        self._events_file = self._session_dir / "events.json"

        # Initialize trials CSV with header
        with self._trials_file.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "id", "target", "predicted", "confidence",
                "accepted", "correct", "decision_ms", "timestamp",
            ])

        self._events = []
        self._eeg_buffer = []
        self._trigger_buffer = []
        self._counter_buffer = []
        self._host_ts_buffer = []
        self._is_recording = True

        self._log_event("recording_started", {
            "subject_id": subject_id,
            "session_id": session_id,
            "channel_names": channel_names,
            "sampling_rate": sampling_rate,
        })
        return self._session_dir

    def stop(self) -> Optional[Path]:
        """Flush buffers and close all recorders."""
        if not self._is_recording:
            return None
        self._is_recording = False
        self._flush_eeg()
        self._save_events()
        self._log_event("recording_stopped", {})
        self._save_events()
        return self._session_dir

    def on_eeg_chunk(self, chunk: EEGChunk) -> None:
        if not self._is_recording:
            return
        self._eeg_buffer.append(np.asarray(chunk.eeg, dtype=np.float32))
        self._trigger_buffer.append(np.asarray(chunk.trigger, dtype=np.int64))
        self._counter_buffer.append(np.asarray(chunk.counter, dtype=np.int64))
        self._host_ts_buffer.append(np.asarray(chunk.host_timestamp, dtype=np.float64))

        total = sum(len(b) for b in self._eeg_buffer)
        if total >= self._flush_samples:
            self._flush_eeg()

    def on_trial(self, trial: TrialResult) -> None:
        if not self._is_recording or self._trials_file is None:
            return
        with self._trials_file.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                trial.id,
                trial.target or "",
                trial.predicted or "",
                trial.confidence,
                trial.accepted,
                trial.correct if trial.correct is not None else "",
                trial.decision_ms,
                trial.timestamp,
            ])

    def log_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        self._log_event(event_type, payload)

    def _log_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        if not self._is_recording:
            return
        self._events.append(
            SessionEvent(
                timestamp=datetime.now(timezone.utc).isoformat(),
                event_type=event_type,
                payload=payload,
            )
        )

    def _flush_eeg(self) -> None:
        if not self._eeg_buffer:
            return
        try:
            import h5py
        except ImportError as exc:
            raise RuntimeError("h5py is required for EEG recording") from exc

        eeg = np.concatenate(self._eeg_buffer, axis=0)
        trigger = np.concatenate(self._trigger_buffer, axis=0)
        counter = np.concatenate(self._counter_buffer, axis=0)
        host_ts = np.concatenate(self._host_ts_buffer, axis=0)

        with h5py.File(self._eeg_file, "a") as f:
            if "eeg" not in f:
                f.create_dataset("eeg", data=eeg, maxshape=(None, eeg.shape[1]), chunks=True)
                f.create_dataset("trigger", data=trigger, maxshape=(None,), chunks=True)
                f.create_dataset("counter", data=counter, maxshape=(None,), chunks=True)
                f.create_dataset("host_timestamp", data=host_ts, maxshape=(None,), chunks=True)
                f.attrs["channel_names"] = json.dumps(self._channel_names)
                f.attrs["sampling_rate"] = self._sampling_rate
                f.attrs["created_at"] = datetime.now(timezone.utc).isoformat()
            else:
                for name, data in [("eeg", eeg), ("trigger", trigger), ("counter", counter), ("host_timestamp", host_ts)]:
                    ds = f[name]
                    old_len = ds.shape[0]
                    new_len = old_len + data.shape[0]
                    ds.resize(new_len, axis=0)
                    ds[old_len:] = data

        self._eeg_buffer = []
        self._trigger_buffer = []
        self._counter_buffer = []
        self._host_ts_buffer = []

    def _save_events(self) -> None:
        if self._events_file is None:
            return
        payload = [
            {
                "timestamp": ev.timestamp,
                "event_type": ev.event_type,
                "payload": ev.payload,
            }
            for ev in self._events
        ]
        self._events_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    @property
    def session_dir(self) -> Optional[Path]:
        return self._session_dir

    @property
    def is_recording(self) -> bool:
        return self._is_recording

"""Append-only session storage for EEG, events, results and metadata."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import h5py
import numpy as np


class SessionWriter:
    def __init__(self, session_dir: Path, channel_names: tuple[str, ...], sampling_rate: int):
        self.session_dir = Path(session_dir)
        self.session_dir.mkdir(parents=True, exist_ok=False)
        self.events_path = self.session_dir / "events.jsonl"
        self.results_path = self.session_dir / "results.jsonl"
        self.session_path = self.session_dir / "session.json"
        self._events_file = self.events_path.open("a", encoding="utf-8", buffering=1)
        self._results_file = self.results_path.open("a", encoding="utf-8", buffering=1)
        self._h5 = h5py.File(self.session_dir / "raw_eeg.hdf5", "w")
        self._h5.attrs["channel_names"] = json.dumps(channel_names, ensure_ascii=False)
        self._h5.attrs["sampling_rate"] = int(sampling_rate)
        self._h5.attrs["eeg_unit"] = "microvolt"
        self._h5.attrs["created_at"] = datetime.now(timezone.utc).isoformat()
        chunk_rows = max(1, int(sampling_rate))
        self.eeg = self._h5.create_dataset(
            "eeg_uv", shape=(0, len(channel_names)), maxshape=(None, len(channel_names)),
            dtype="f4", chunks=(chunk_rows, len(channel_names)),
        )
        self.software_event = self._vector_dataset("software_event", "i1", chunk_rows)
        self.hardware_trigger = self._vector_dataset("hardware_trigger", "i4", chunk_rows)
        self.counter = self._vector_dataset("counter", "i8", chunk_rows)
        self.sample_time_ns = self._vector_dataset("sample_time_ns", "i8", chunk_rows)
        self.sample_count = 0
        self._closed = False

    def _vector_dataset(self, name: str, dtype: str, chunk_rows: int):
        return self._h5.create_dataset(name, shape=(0,), maxshape=(None,), dtype=dtype, chunks=(chunk_rows,))

    def append_chunk(
        self,
        eeg_uv: np.ndarray,
        hardware_trigger: np.ndarray,
        counter: np.ndarray,
        sample_time_ns: np.ndarray,
    ) -> int:
        eeg = np.asarray(eeg_uv, dtype=np.float32)
        trigger = np.asarray(hardware_trigger, dtype=np.int32)
        counters = np.asarray(counter, dtype=np.int64)
        timestamps = np.asarray(sample_time_ns, dtype=np.int64)
        n_samples = eeg.shape[0]
        if eeg.ndim != 2 or eeg.shape[1] != self.eeg.shape[1]:
            raise ValueError(f"Unexpected EEG chunk shape: {eeg.shape}")
        if any(array.shape != (n_samples,) for array in (trigger, counters, timestamps)):
            raise ValueError("EEG and vector datasets must have the same sample count")

        start = self.sample_count
        end = start + n_samples
        self.eeg.resize(end, axis=0)
        self.eeg[start:end] = eeg
        for dataset, values in (
            (self.software_event, np.zeros(n_samples, dtype=np.int8)),
            (self.hardware_trigger, trigger),
            (self.counter, counters),
            (self.sample_time_ns, timestamps),
        ):
            dataset.resize(end, axis=0)
            dataset[start:end] = values
        self.sample_count = end
        return start

    def mark_software_event(self, sample_index: int, code: int) -> None:
        if not 0 <= sample_index < self.sample_count:
            raise IndexError(f"Event sample {sample_index} outside 0..{self.sample_count - 1}")
        self.software_event[sample_index] = np.int8(code)
        self._h5.flush()

    def read_eeg(self, start: int, end: int, channel_indices: tuple[int, ...]) -> np.ndarray:
        if not 0 <= start < end <= self.sample_count:
            raise IndexError(f"Epoch [{start}, {end}) outside saved samples {self.sample_count}")
        return np.asarray(self.eeg[start:end, list(channel_indices)], dtype=np.float64)

    def log_event(self, payload: dict[str, Any]) -> None:
        self._events_file.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._events_file.flush()

    def log_result(self, payload: dict[str, Any]) -> None:
        self._results_file.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._results_file.flush()

    def write_session(self, payload: dict[str, Any]) -> None:
        temporary = self.session_path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.session_path)

    def flush(self) -> None:
        self._h5.flush()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._h5.flush()
        self._h5.close()
        self._events_file.close()
        self._results_file.close()

    def __enter__(self) -> "SessionWriter":
        return self

    def __exit__(self, *_args) -> None:
        self.close()


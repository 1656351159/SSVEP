"""Standalone test of RecordingService without Qt/AppController."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np

from core.types import TrialResult
from services.device_adapter import EEGChunk
from services.recording_service import RecordingService


def main():
    svc = RecordingService(base_dir=Path("sessions_test"))
    session_dir = svc.start(
        subject_id="sub-test",
        session_id="ses-001",
        channel_names=["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"],
        sampling_rate=1000,
    )
    print(f"Session dir: {session_dir}")

    # Simulate 3 EEG chunks
    for i in range(3):
        n = 400
        eeg = np.random.randn(n, 9).astype(np.float32)
        trigger = np.zeros(n, dtype=np.int64)
        if i == 1:
            trigger[50:55] = 1
        counter = np.arange(n, dtype=np.int64) + i * 400
        host_ts = np.linspace(0, n / 1000.0, n, dtype=np.float64) + i * 0.4
        svc.on_eeg_chunk(EEGChunk(eeg=eeg, trigger=trigger, counter=counter, host_timestamp=host_ts))

    # Simulate 2 trials
    svc.on_trial(TrialResult(id=1, target="A", predicted="A", confidence=0.85, accepted=True, correct=True, decision_ms=120.0, timestamp="2026-07-10T10:00:00+00:00"))
    svc.on_trial(TrialResult(id=2, target="B", predicted="C", confidence=0.42, accepted=False, correct=False, decision_ms=200.0, timestamp="2026-07-10T10:00:02+00:00"))

    svc.stop()

    for name in ["raw_eeg.hdf5", "trials.csv", "events.json"]:
        path = session_dir / name
        print(f"{name}: exists={path.exists()}, size={path.stat().st_size if path.exists() else 0} bytes")

    # Inspect HDF5
    try:
        import h5py
        with h5py.File(session_dir / "raw_eeg.hdf5", "r") as f:
            print(f"HDF5 keys: {list(f.keys())}")
            for key in f.keys():
                print(f"  {key}: shape={f[key].shape}")
            print(f"  channel_names: {f.attrs.get('channel_names')}")
            print(f"  sampling_rate: {f.attrs.get('sampling_rate')}")
    except Exception as exc:
        print(f"HDF5 inspect error: {exc}")

    # Inspect CSV
    with (session_dir / "trials.csv").open("r", encoding="utf-8") as f:
        print("trials.csv:")
        print(f.read())

    # Inspect events
    with (session_dir / "events.json").open("r", encoding="utf-8") as f:
        print("events.json:")
        print(f.read())


if __name__ == "__main__":
    main()

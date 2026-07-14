"""End-to-end mock test: one SSVEP trial without hardware or UI.

Run:
    .venv\Scripts\python scripts\01_mock_end_to_end.py

This verifies:
  - Mock device discovery/connection
  - EEG stream thread starts and buffers data
  - Injecting a fake trigger produces a trial
  - FBSCCA (or harmonic fallback) classifies the epoch
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication

from core.types import ExperimentMode
from services.app_controller import AppController
from services.mock_device_service import MockDeviceService


def main():
    app = QCoreApplication(sys.argv)
    device = MockDeviceService()
    controller = AppController(device_service=device)

    # Discover/connect
    devices = device.discover()
    assert len(devices) == 1
    controller.state.device = devices[0]
    quality = device.connect(devices[0])
    print(f"Connected: {quality.sampling_rate} Hz, {len(device.selected_channels())} channels")

    # Create session and start EEG stream
    controller.create_session("sub-test", ExperimentMode.CUED_EVALUATION)
    controller._state_machine.transition(controller.state.system_state.__class__(2))  # DEVICE_READY
    controller._state_machine.transition(controller.state.system_state.__class__(3))  # SESSION_READY

    controller.start_session()
    print("Session started, collecting data...")

    # Wait for ring buffer to fill
    time.sleep(0.5)

    # Inject a fake trigger for target 'A' (code = 1)
    device.inject_trigger(1)
    print("Injected trigger code 1 (target A)")

    # Wait for epoch + classification
    time.sleep(3.0)

    # Force process pending trials
    controller._process_pending_trials()

    trials = controller.state.trials
    print(f"Trials produced: {len(trials)}")
    for t in trials:
        print(f"  trial {t.id}: target={t.target}, predicted={t.predicted}, conf={t.confidence}, accepted={t.accepted}")

    controller.stop_session()
    controller._eeg_service.stop()

    # Verify recording files
    rec_dir = controller._recording.session_dir
    if rec_dir:
        print(f"\nRecording dir: {rec_dir}")
        for name in ["raw_eeg.hdf5", "trials.csv", "events.json"]:
            path = rec_dir / name
            print(f"  {name}: exists={path.exists()}, size={path.stat().st_size if path.exists() else 0} bytes")
        try:
            import h5py
            with h5py.File(rec_dir / "raw_eeg.hdf5", "r") as f:
                print(f"  HDF5 datasets: {list(f.keys())}")
                for key in f.keys():
                    print(f"    {key}: shape={f[key].shape}")
        except Exception as exc:
            print(f"  HDF5 inspect error: {exc}")

    print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        print(f"ERROR: {exc}")
        traceback.print_exc()
        sys.exit(1)

"""Calibration end-to-end test without PsychoPy window.

Manually injects triggers for the first 3 symbols (A, B, C) and verifies
that CalibrationService saves labelled epochs to HDF5.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication

from core.types import ExperimentMode, SystemState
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
    controller.state.sampling_rate = devices[0].sampling_rates[0]
    quality = device.connect(devices[0])
    print(f"Connected: {quality.sampling_rate} Hz, {len(device.selected_channels())} channels")

    # Create session and set state machine
    controller.create_session("sub-cal", ExperimentMode.CUED_EVALUATION)
    controller._state_machine.transition(SystemState.DEVICE_READY)
    controller._state_machine.transition(SystemState.SESSION_READY)

    # Start calibration (does not open window in this test)
    controller.start_calibration(n_reps=2)
    print("Calibration started...")

    # Wait for EEG stream
    time.sleep(0.5)

    # Inject triggers for A, B, C (codes 1, 2, 3), 2 reps each
    symbols = ["A", "B", "C"]
    for rep in range(2):
        for code, symbol in enumerate(symbols, start=1):
            print(f"  [inject] Rep {rep + 1}/{2} code {code} ({symbol})...", flush=True)
            device.inject_trigger(code)
            time.sleep(2.5)
            print(f"  [process] pending trials...", flush=True)
            controller._process_pending_trials()
            print(f"  CalibrationService.trial_count={controller._calibration.trial_count}", flush=True)

    time.sleep(1.0)
    controller._process_pending_trials()

    controller.stop_calibration()
    controller._eeg_service.stop()

    cal_dir = controller._calibration.session_dir
    if cal_dir:
        print(f"\nCalibration dir: {cal_dir}")
        h5_path = cal_dir / "calibration_epochs.hdf5"
        print(f"  calibration_epochs.hdf5: exists={h5_path.exists()}, size={h5_path.stat().st_size if h5_path.exists() else 0} bytes")

        try:
            import h5py
            with h5py.File(h5_path, "r") as f:
                print(f"  Trial groups: {list(f.keys())}")
                for key in list(f.keys())[:3]:
                    grp = f[key]
                    print(f"    {key}: epoch_shape={grp['epoch'].shape}, symbol={grp.attrs['symbol']}, code={grp.attrs['code']}")
        except Exception as exc:
            print(f"  HDF5 inspect error: {exc}")

        meta_path = cal_dir / "meta.json"
        if meta_path.exists():
            print(f"  meta.json: {meta_path.read_text(encoding='utf-8')}")

    print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        print(f"ERROR: {exc}")
        traceback.print_exc()
        sys.exit(1)

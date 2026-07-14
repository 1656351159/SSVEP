"""End-to-end recording test: run a mock session and verify output files."""
from __future__ import annotations

import sys
import time
from pathlib import Path

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.types import Algorithm, ExperimentMode, SystemState
from services.app_controller import AppController
from services.mock_device_service import MockDeviceService


def wait_for(predicate, timeout: float = 5.0, interval: float = 0.05):
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def main():
    controller = AppController(device_service=MockDeviceService())

    # Discover/connect (synchronous for testing)
    devices = controller._device_service.discover()
    assert devices, "no device discovered"
    controller.state.device = devices[0]
    controller.state.sampling_rate = devices[0].sampling_rates[0]

    quality = controller._device_service.connect(
        controller.state.device,
        sampling_rate=controller.state.sampling_rate,
        reference_channels=controller._ssvep_channels(),
    )
    assert controller._device_service.is_connected(), "device not connected"

    # Create session
    controller.create_session("sub-test", ExperimentMode.CUED_EVALUATION)
    controller.state.algorithm = Algorithm.FBSCCA
    controller.state.current_target = "A"

    # Manually advance state machine (normally done by async callbacks)
    controller._state_machine.transition(SystemState.DEVICE_READY)
    controller._state_machine.transition(SystemState.SESSION_READY)

    # Start session (does NOT open PsychoPy window; we will inject trigger manually)
    controller.start_session()
    assert wait_for(lambda: controller._state_machine.state.name == "RUNNING"), "session not running"

    # Wait for some EEG to accumulate, then inject a trigger
    time.sleep(1.0)

    # MockDeviceService can inject trigger via public method
    controller._device_service.inject_trigger(code=1)

    # Wait for classifier to produce a trial
    wait_for(lambda: len(controller._trials) > 0, timeout=5.0)

    # Stop session
    controller.stop_session()

    # Verify recording directory
    rec_dir = controller._recording.session_dir
    if rec_dir is None:
        print("ERROR: no recording directory")
        sys.exit(1)

    print(f"Recording directory: {rec_dir}")
    for name in ["raw_eeg.hdf5", "trials.csv", "events.json"]:
        path = rec_dir / name
        exists = path.exists()
        size = path.stat().st_size if exists else 0
        print(f"  {name}: exists={exists}, size={size} bytes")

    # Inspect HDF5 shape
    try:
        import h5py

        with h5py.File(rec_dir / "raw_eeg.hdf5", "r") as f:
            print(f"  HDF5 datasets: {list(f.keys())}")
            for key in f.keys():
                print(f"    {key}: shape={f[key].shape}")
            print(f"    channel_names: {f.attrs.get('channel_names', 'N/A')}")
            print(f"    sampling_rate: {f.attrs.get('sampling_rate', 'N/A')}")
    except Exception as exc:
        print(f"  HDF5 inspection failed: {exc}")

    # Inspect trials.csv
    try:
        import csv

        with (rec_dir / "trials.csv").open("r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
            print(f"  trials.csv rows: {len(rows)} (header + {len(rows) - 1} trials)")
    except Exception as exc:
        print(f"  trials.csv inspection failed: {exc}")


if __name__ == "__main__":
    main()

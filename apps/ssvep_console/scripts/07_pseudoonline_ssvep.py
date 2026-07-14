"""Pseudo-online SSVEP test: run PsychoPy stimulus while recording real EEG,
then align offline by timestamps and run FBSCCA.

Usage:
    .venv\Scripts\python scripts\07_pseudoonline_ssvep.py

This requires:
  - EE225 amplifier connected
  - A monitor that can display the flickering speller
  - Subject looking at the cued target

No hardware trigger is used; alignment is by host timestamp.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import h5py
import numpy as np
from PySide6.QtCore import QCoreApplication

from core.types import ExperimentMode
from services.app_controller import AppController
from services.eego_device_service import EegoDeviceService
from services.stimulus_config import build_az_mapping

CHANNEL_MAP = {
    "PZ": "EEG_32",
    "PO5": "EEG_29",
    "PO3": "EEG_30",
    "POZ": "EEG_31",
    "PO4": "EEG_33",
    "PO6": "EEG_34",
    "O1": "EEG_27",
    "OZ": "EEG_28",
    "O2": "EEG_35",
}


def main():
    app = QCoreApplication(sys.argv)

    device = EegoDeviceService()
    devices = device.discover()
    if not devices:
        print("ERROR: no amplifier found")
        sys.exit(1)

    cap = devices[0]
    sampling_rate = 1000 if 1000 in cap.sampling_rates else cap.sampling_rates[0]
    device.connect(cap, sampling_rate=sampling_rate, reference_channels=list(CHANNEL_MAP.values()))
    print(f"Connected: {cap.model} at {sampling_rate} Hz")

    controller = AppController(device_service=device)
    controller.state.subject_id = "sub-pseudo"
    controller.state.sampling_rate = sampling_rate
    controller.state.algorithm = controller.state.algorithm  # keep default
    controller.create_session("sub-pseudo", ExperimentMode.CUED_EVALUATION)

    # Start EEG stream
    controller._eeg_service.start()

    # Start stimulus (this opens the full-screen PsychoPy window)
    controller._state_machine.transition(controller.state.system_state.__class__(2))  # DEVICE_READY
    controller._state_machine.transition(controller.state.system_state.__class__(3))  # SESSION_READY
    controller._configure_psychopy()
    controller._psychopy.start()

    # Let the subject look at the speller for a few trials
    run_seconds = 30.0
    print(f"Recording {run_seconds} seconds of EEG + stimulus...")
    time.sleep(run_seconds)

    # Stop everything
    controller._psychopy.stop()
    controller._eeg_service.stop()
    device.disconnect()

    # Save raw EEG to HDF5
    out_dir = PROJECT_ROOT / "sessions_test" / "pseudo_online"
    out_dir.mkdir(parents=True, exist_ok=True)
    h5_path = out_dir / "pseudo_online.hdf5"

    chunks = controller._eeg_service._buffer.chunks_since(0)
    if not chunks:
        print("ERROR: no EEG chunks buffered")
        sys.exit(1)

    eeg = np.concatenate([c.eeg for c in chunks], axis=0)
    counter = np.concatenate([c.counter for c in chunks], axis=0)
    host_ts = np.concatenate([c.host_timestamp for c in chunks], axis=0)

    with h5py.File(h5_path, "w") as f:
        f.create_dataset("eeg", data=eeg)
        f.create_dataset("counter", data=counter)
        f.create_dataset("host_timestamp", data=host_ts)
        f.attrs["channel_names"] = json.dumps(device.selected_channels())
        f.attrs["sampling_rate"] = sampling_rate

    print(f"Saved EEG to: {h5_path}")

    # Pull stimulus status for rough timing
    status = controller._psychopy.current_status()
    print(f"Stimulus status: {status.status}, trials={status.trial}, mean_interval_ms={status.mean_frame_interval_ms:.2f}")

    # Get stimulus event log if available
    trigger_path = PROJECT_ROOT / "stimulus" / "triggers.csv"
    if trigger_path.exists():
        lines = trigger_path.read_text(encoding="utf-8").strip().splitlines()
        print(f"Stimulus trigger log entries: {len(lines)}")

    print("\nNext: run offline alignment and classification on this HDF5 file.")
    print("See scripts/08_offline_ssvep_classify.py (to be implemented).")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        print(f"ERROR: {exc}")
        traceback.print_exc()
        sys.exit(1)

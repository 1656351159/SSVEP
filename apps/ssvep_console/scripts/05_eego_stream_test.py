"""Real EE225 streaming test: verify data quality without stimulus.

Run with the amplifier connected:
    .venv\Scripts\python scripts\05_eego_stream_test.py

Outputs:
    - device info JSON
    - 10 seconds of EEG sampled to HDF5
    - counter continuity / gap report
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import json

from services.eego_device_service import EegoDeviceService

# Standard SSVEP occipital channels mapped to EEG_ index.
# Layout assumes EEG_01..EEG_64 in the cap order shipped with the device.
# Adjust this mapping if your cap layout differs.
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
    device = EegoDeviceService()
    devices = device.discover()
    if not devices:
        print("ERROR: no amplifier found")
        sys.exit(1)

    cap = devices[0]
    print(f"Found: {cap.model} | serial={cap.serial_number or 'unknown'} | rates={cap.sampling_rates}")

    # Use 1000 Hz as a good balance between SSVEP frequency resolution and data size
    sampling_rate = 1000 if 1000 in cap.sampling_rates else cap.sampling_rates[0]
    reference_channels = list(CHANNEL_MAP.values())

    quality = device.connect(cap, sampling_rate=sampling_rate, reference_channels=reference_channels)
    selected_channels = list(device.selected_channels())
    print(f"Connected at {quality.sampling_rate} Hz, channels={selected_channels}")

    # Collect 10 seconds of data
    duration = 10.0
    chunks = []
    start = time.perf_counter()
    while time.perf_counter() - start < duration:
        chunk = device.read_chunk()
        if chunk is not None:
            chunks.append(chunk)
        time.sleep(0.01)

    device.disconnect()

    if not chunks:
        print("ERROR: no EEG chunks received")
        sys.exit(1)

    eeg = np.concatenate([c.eeg for c in chunks], axis=0)
    trigger = np.concatenate([c.trigger for c in chunks], axis=0)
    counter = np.concatenate([c.counter for c in chunks], axis=0)
    host_ts = np.concatenate([c.host_timestamp for c in chunks], axis=0)

    print(f"Samples received: {eeg.shape[0]} ({eeg.shape[0] / sampling_rate:.2f} s)")
    print(f"Channels: {eeg.shape[1]}")
    print(f"EEG range (uV): min={eeg.min():.2f}, max={eeg.max():.2f}, mean={eeg.mean():.2f}")

    # Counter continuity check
    expected = np.arange(counter[0], counter[0] + len(counter))
    gaps = int(np.count_nonzero(counter != expected))
    duplicates = int(len(counter) - len(np.unique(counter)))
    print(f"Counter gaps: {gaps}, duplicates: {duplicates}")

    # Trigger summary
    unique, counts = np.unique(trigger, return_counts=True)
    print(f"Trigger codes: {dict(zip(unique.tolist(), counts.tolist()))}")

    # Save to HDF5
    out_dir = PROJECT_ROOT / "sessions_test" / "eego_stream_test"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "real_eeg_sample.hdf5"
    try:
        import h5py
        with h5py.File(out_path, "w") as f:
            f.create_dataset("eeg", data=eeg)
            f.create_dataset("trigger", data=trigger)
            f.create_dataset("counter", data=counter)
            f.create_dataset("host_timestamp", data=host_ts)
            f.attrs["channel_names"] = json.dumps(selected_channels)
            f.attrs["sampling_rate"] = sampling_rate
            f.attrs["device_model"] = cap.model or "unknown"
            f.attrs["duration_s"] = duration
        print(f"Saved to: {out_path}")
    except Exception as exc:
        print(f"HDF5 save failed: {exc}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        print(f"ERROR: {exc}")
        traceback.print_exc()
        sys.exit(1)

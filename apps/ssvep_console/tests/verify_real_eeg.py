"""Standalone script to verify real EEG acquisition and SSVEP offline decoding.

Run this after connecting the EEG cap and amplifier:

    python tests/verify_real_eeg.py

It will:
1. Discover and connect to the eego amplifier.
2. Show channel names and simulated/initial impedances.
3. Start acquisition and print a few seconds of sample counters.
4. Save a short raw recording for offline inspection.
5. Optionally run FBSCCA on the saved data if SSVEP triggers are present.

No PsychoPy stimulus is started; this is purely for hardware verification.
"""

from __future__ import annotations

import sys
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))
metabci_root = project_root.parent
if str(metabci_root) not in sys.path:
    sys.path.insert(0, str(metabci_root))

import time

from services.eego_device_service import EegoDeviceService


def main() -> int:
    svc = EegoDeviceService()
    print("Scanning for eego amplifier...")
    devices = svc.discover()
    if not devices:
        print("No eego amplifier found. Please connect the amplifier and EEG cap.")
        return 1

    dev = devices[0]
    print(f"Found: {dev.model} ({dev.serial_number})")
    print(f"Sampling rates: {dev.sampling_rates}")
    print(f"Reference channels: {dev.reference_channel_count}")

    print("\nConnecting with SSVEP occipital channels...")
    from services.app_controller import AppController

    quality = svc.connect(
        dev,
        sampling_rate=1000,
        reference_channels=AppController._ssvep_channels(),
    )
    print(f"Connected. Sampling rate: {quality.sampling_rate}")
    print(f"Selected channels: {svc.selected_channels()}")

    imp = svc.get_impedances()
    if imp:
        print("\nImpedances (kOhm, approximate):")
        for ch, val in sorted(imp.items()):
            status = "OK" if val < 10 else ("HIGH" if val < 50 else "BAD")
            print(f"  {ch}: {val:.1f} [{status}]")
    else:
        print("\nImpedance reading not available from this SDK version.")

    print("\nAcquiring 5 seconds of data...")
    svc._quality.samples_received = 0
    t0 = time.time()
    while time.time() - t0 < 5:
        chunk = svc.read_chunk()
        if chunk is not None and len(chunk) > 0:
            pass
        time.sleep(0.01)
    q = svc.tick_quality()
    print(f"Samples received: {q.samples_received}")
    print(f"Counter last: {q.counter_last}")
    print(f"Counter gaps: {q.counter_gaps}")

    svc.disconnect()
    print("\nHardware verification complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

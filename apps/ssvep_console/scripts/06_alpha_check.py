"""Alpha rhythm check from a recorded HDF5 file.

Usage:
    .venv\Scripts\python scripts\06_alpha_check.py --file sessions_test/eego_stream_test/real_eeg_sample.hdf5

This plots the 8-12 Hz power at OZ for the whole recording.
If you have epochs of eyes-closed vs eyes-open, the closed epochs should
show clearly higher alpha power.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import h5py
import numpy as np
from scipy.signal import welch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True, help="Path to raw_eeg.hdf5")
    parser.add_argument("--channel", default="OZ", help="Channel name to analyze")
    args = parser.parse_args()

    with h5py.File(args.file, "r") as f:
        eeg = np.asarray(f["eeg"])
        channel_names = json.loads(str(f.attrs["channel_names"]))
        sampling_rate = int(f.attrs["sampling_rate"])

    if args.channel not in channel_names:
        # Allow lookup by canonical SSVEP name via CHANNEL_MAP
        from scripts.eeg_channel_map import SSVEP_CHANNEL_MAP
        mapped = SSVEP_CHANNEL_MAP.get(args.channel)
        if mapped and mapped in channel_names:
            args.channel = mapped
        else:
            print(f"ERROR: channel {args.channel} not in {channel_names}")
            sys.exit(1)

    ch_idx = channel_names.index(args.channel)
    x = eeg[:, ch_idx]

    # Bandpass 1-40 Hz for plotting
    from scipy.signal import butter, filtfilt

    b, a = butter(4, [1, 40], btype="bandpass", fs=sampling_rate)
    x_filt = filtfilt(b, a, x)

    # Welch PSD
    freqs, psd = welch(x_filt, fs=sampling_rate, nperseg=min(2048, len(x) // 4))
    alpha_idx = (freqs >= 8) & (freqs <= 12)
    alpha_power = float(np.mean(psd[alpha_idx]))
    print(f"Channel {args.channel}: alpha (8-12 Hz) power = {alpha_power:.4f} uV^2/Hz")
    print(f"Peak alpha frequency: {freqs[alpha_idx][np.argmax(psd[alpha_idx])]:.2f} Hz")

    # Optional plot
    try:
        import matplotlib.pyplot as plt

        plt.figure(figsize=(10, 4))
        plt.semilogy(freqs, psd)
        plt.axvspan(8, 12, color="red", alpha=0.2, label="alpha band")
        plt.xlabel("Frequency (Hz)")
        plt.ylabel("PSD (µV²/Hz)")
        plt.title(f"{args.channel} power spectrum")
        plt.legend()
        plt.xlim(1, 40)
        plt.tight_layout()
        plot_path = Path(args.file).with_suffix(".alpha.png")
        plt.savefig(plot_path, dpi=150)
        print(f"Plot saved to: {plot_path}")
    except Exception as exc:
        print(f"Plotting skipped: {exc}")


if __name__ == "__main__":
    import json

    main()

"""Minimal eego amplifier probe script.

Run inside the project venv:
    .venv\Scripts\python scripts\00_probe_eego.py

Outputs amplifier type, serial, sampling rates, channel counts and ranges.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure the workspace eego binding is importable.
EEGO_ROOT = Path(__file__).resolve().parents[3] / "dependencies" / "timeflux_eego"
if str(EEGO_ROOT) not in sys.path:
    sys.path.insert(0, str(EEGO_ROOT))

import eego
import eego.glue


def probe():
    dll_path = eego.sdk.default_dll()
    print(f"DLL path: {dll_path}")
    print(f"DLL exists: {Path(dll_path).exists()}")

    factory = eego.glue.factory(dll_path, None)
    amplifiers = factory.amplifiers
    print(f"Amplifiers found: {len(amplifiers)}")

    report = []
    for idx, amp in enumerate(amplifiers):
        info = {
            "index": idx,
            "type": str(getattr(amp, "type", "unknown")),
            "serial": str(getattr(amp, "serial", "unknown")),
            "firmware_version": str(getattr(amp, "firmware_version", "unknown")),
            "sampling_rates": list(getattr(amp, "sampling_rates", [])),
            "reference_ranges": list(getattr(amp, "reference_ranges", [])),
            "bipolar_ranges": list(getattr(amp, "bipolar_ranges", [])),
        }
        report.append(info)
        print(f"\n[{idx}] {info['type']} | serial={info['serial']}")
        print(f"    sampling_rates={info['sampling_rates']}")
        print(f"    reference_ranges={info['reference_ranges']}")
        print(f"    bipolar_ranges={info['bipolar_ranges']}")

        # Determine channel counts from known model map
        config = eego.sdk.EegoAmplifiers.get(info["type"])
        if config:
            print(f"    reference_channels={config.n_ref}, bipolar_channels={config.n_bip}")
            info["reference_channels"] = config.n_ref
            info["bipolar_channels"] = config.n_bip
        else:
            print("    unknown amplifier model; cannot infer channel counts")

    out_path = Path(__file__).resolve().parent / "probe_result.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nProbe result saved to: {out_path.resolve()}")


if __name__ == "__main__":
    try:
        probe()
    except Exception as exc:
        print(f"ERROR: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

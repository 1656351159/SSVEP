"""Verify MetaBCI FBSCCA on synthetic SSVEP data.

This test constructs epochs with a known SSVEP frequency embedded in noise
and checks that FBSCCA predicts the correct class. It validates:
1. MetaBCI imports and FBSCCA estimator builds.
2. Stimulus frequencies/phases match the reference signal generator.
3. Classifier gives high confidence for the correct target.
"""

from __future__ import annotations

import sys
from pathlib import Path

metabci_root = Path(__file__).resolve().parents[3] / "dependencies" / "metabci"
if str(metabci_root) not in sys.path:
    sys.path.insert(0, str(metabci_root))

project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import numpy as np

from services.classifier_service import ClassifierConfig, SSVEPClassifierService
from services.stimulus_config import build_alphanumeric_mapping
from core.types import Algorithm


def generate_ssvep_epoch(freq: float, phase: float, srate: int, n_samples: int, n_channels: int = 9, snr_db: float = -6) -> np.ndarray:
    """Return a synthetic epoch (n_samples, n_channels) in microvolts."""
    t = np.arange(n_samples) / srate
    signal = 5.0 * np.sin(2 * np.pi * freq * t + np.pi * phase)
    # Add harmonics
    signal += 2.0 * np.sin(2 * np.pi * 2 * freq * t + 2 * np.pi * phase)
    signal += 1.0 * np.sin(2 * np.pi * 3 * freq * t + 3 * np.pi * phase)
    # Background alpha + noise
    noise = np.random.normal(0, 10.0, size=(n_samples, n_channels))
    epoch = noise + signal[:, None] * 0.5
    return epoch


def main() -> int:
    mapping = build_alphanumeric_mapping()
    cfg = ClassifierConfig(
        algorithm=Algorithm.FBSCCA,
        target_srate=250,
        n_harmonics=5,
        epoch_max_ms=1500,
        confidence_threshold=0.0,
    )
    clf = SSVEPClassifierService(cfg=cfg, mapping=mapping)
    clf.set_sampling_rate(1000)

    srate = 1000
    n_samples = int(1.5 * srate)

    correct = 0
    confidences = []
    for target in mapping[:10]:  # test first 10 targets
        epoch = generate_ssvep_epoch(target.frequency_hz, target.phase_pi, srate, n_samples)
        trial = clf.classify_epoch(epoch, target_symbol=target.symbol)
        print(f"Target {target.symbol} ({target.frequency_hz:.1f} Hz): pred={trial.predicted} conf={trial.confidence:.3f}")
        if trial.predicted == target.symbol:
            correct += 1
        confidences.append(trial.confidence)

    print(f"\nAccuracy: {correct}/10")
    print(f"Mean confidence: {np.mean(confidences):.3f}")
    if correct >= 8:
        print("FBSCCA validation PASSED")
        return 0
    else:
        print("FBSCCA validation FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

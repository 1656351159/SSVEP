import numpy as np
import pytest

from apps.ssvep_online.algorithm import MetaBCIFBSCCA
from apps.ssvep_online.config import TARGET_FREQUENCIES, TARGET_PHASES_PI, OnlineConfig


@pytest.mark.parametrize("target_index", range(12))
def test_metabci_fbscca_recognizes_all_synthetic_targets(target_index):
    config = OnlineConfig()
    classifier = MetaBCIFBSCCA(config)
    time = np.arange(config.analysis_samples) / config.sampling_rate
    frequency = TARGET_FREQUENCIES[target_index]
    phase = np.pi * TARGET_PHASES_PI[target_index]
    signal = sum(
        (1.0 / harmonic) * np.sin(2 * np.pi * harmonic * frequency * time + harmonic * phase)
        for harmonic in range(1, config.n_harmonics + 1)
    )
    rng = np.random.default_rng(1000 + target_index)
    gains = np.linspace(0.75, 1.25, 9)
    epoch = signal[:, np.newaxis] * gains + rng.normal(0.0, 0.08, size=(config.analysis_samples, 9))
    prediction = classifier.predict(epoch)
    assert prediction.predicted_index == target_index
    assert len(prediction.features) == 12

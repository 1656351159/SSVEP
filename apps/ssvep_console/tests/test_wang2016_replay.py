import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module():
    path = ROOT / "scripts" / "08_wang2016_12class_replay.py"
    spec = importlib.util.spec_from_file_location("wang_replay", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_jfpm_parameter_count_and_edges():
    module = load_module()
    events, freqs, phases = module.jfpm_parameters()
    assert len(events) == len(freqs) == len(phases) == 12
    assert freqs[:4] == [8.0, 9.0, 10.0, 11.0]
    assert freqs[-1] == 11.2


def test_synthetic_12class_replay_is_real_classifier_output():
    module = load_module()
    X, y, events = module.synthetic_trials(repeats=1)
    results = module.evaluate_trials(X, y, events, mode="SYNTHETIC SELF-TEST")
    assert len(results) == 12
    assert sum(result.correct for result in results) >= 11
    assert all(result.mode == "SYNTHETIC SELF-TEST" for result in results)


def test_integer_labels_from_metabci_paradigm_are_supported():
    module = load_module()
    X, _, events = module.synthetic_trials(repeats=1)
    integer_y = module.np.arange(12)
    results = module.evaluate_trials(X, integer_y, events, mode="PUBLIC DATA REPLAY")
    assert len(results) == 12
    assert results[0].target_label == events[0]
    assert results[-1].target_label == events[-1]

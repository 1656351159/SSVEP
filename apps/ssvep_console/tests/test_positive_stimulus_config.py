import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_script_module():
    path = ROOT / "scripts" / "run_positive_stimulus_random.py"
    spec = importlib.util.spec_from_file_location("positive_stimulus_script", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_positive_images_have_fixed_slot_order():
    module = _load_script_module()
    paths = module.discover_images(ROOT / "assets" / "stimuli" / "positive")
    assert [Path(path).stem for path in paths] == list(module.POSITIVE_IMAGE_ORDER)


def test_four_and_twelve_target_jfpm_pairs():
    module = _load_script_module()
    freqs4, phases4 = module.make_default_frequencies(4)
    assert freqs4 == [8.0, 9.0, 10.0, 11.0]
    assert phases4 == [0.0, 0.5, 1.0, 1.5]
    freqs12, phases12 = module.make_default_frequencies(12)
    assert len(freqs12) == len(phases12) == 12
    assert freqs12[-4:] == [8.2, 9.2, 10.2, 11.2]

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

MetaBCI is an open-source Python platform for non-invasive brain-computer interfaces (BCI), led by Tianjin University. It is organized as a single installable package (`metabci`) with three semi-independent modules:

- `metabci.brainda` — offline **data and algorithms**: dataset loaders, preprocessing hooks, decoding algorithms, deep-learning models, paradigms, and evaluation utilities.
- `metabci.brainflow` — **online signal acquisition and processing**: LSL-based amplifiers, ring buffers/markers, and multiprocessing workers for real-time pipelines.
- `metabci.brainstim` — **stimulus presentation**: PsychoPy-based experiment framework and ready-made paradigms (SSVEP, P300, AVEP, MI).

The package is configured in `pyproject.toml`; `setup.py` is only a backward-compatibility shim.

## Common development commands

### Installation

Install everything needed for development and documentation:

```powershell
pip install -e ".[all,dev,docs]"
```

Or use the requirements files (the project also supports modular installs like `pip install -e ".[brainda,brainflow]"`):

```powershell
pip install -r requirements-dev.txt
pip install -e .
```

On Windows, `brainstim`/`psychopy` can be finicky to install; for offline/algorithm work you usually only need `[brainda,brainflow]`.

### Run tests

The test suite uses `pytest` over a small `unittest`-based helper (`tests/base_tmpl.py`):

```powershell
# Run all tests
pytest tests/ -v --tb=short

# Run a single test file
pytest tests/test_demo.py -v

# Run a single test method
pytest tests/test_demo.py::TestDemo::test_add -v
```

### Lint and type check

The CI lint job uses `flake8` and `mypy`:

```powershell
flake8 metabci/ --per-file-ignores="__init__.py:F401" --extend-ignore=E203,W605 --max-line-length=127 --statistics --count
mypy metabci/ --ignore-missing-imports
```

### Build documentation

Docs are in `docs/` and use Sphinx:

```powershell
cd docs
make html
```

The built HTML will be in `docs/build/html`.

### Build a wheel

```powershell
python -m build
```

## High-level architecture

### `brainda`: offline analysis pipeline

The typical offline flow is:

1. **Dataset** (`metabci.brainda.datasets.base.BaseDataset`) — describes a BCI dataset (subjects, events, channels, sampling rate, paradigm) and knows how to download/load raw MNE `Raw` objects. Concrete datasets live in `metabci.brainda.datasets/`.
2. **Paradigm** (`metabci.brainda.paradigms.base.BaseParadigm`) — selects channels, events, and time intervals from a dataset and turns raw data into `(epochs, labels, metadata)`. It validates whether a dataset is compatible (e.g., an SSVEP paradigm rejects an MI-only dataset). Concrete paradigms are in `metabci.brainda.paradigms/`.
3. **Algorithm / model** — scikit-learn compatible estimators in `metabci.brainda.algorithms/`. Major groups:
   - `decomposition/` — spatial/spectral methods (CSP, FBCSP, CCA family, TRCA, TDCA, SSCOR, DSP, etc.).
   - `deep_learning/` — PyTorch networks (EEGNet, ShallowConvNet, ConvCA, GuneyNet) wrapped with `skorch`.
   - `manifold/` — Riemannian geometry and RPA.
   - `transfer_learning/` — MEKT, LST, SAME.
   - `dynamic_stopping/` — dynamic stopping criteria.
   - `feature_analysis/` — time/frequency analysis helpers.
4. **Evaluation** — helpers in `metabci.brainda.utils.performance` and `model_selection` to run within-subject / cross-subject / cross-dataset validation.

The framework is heavily scikit-learn flavored: algorithms expose `fit`/`transform`/`predict`, and `BaseParadigm.get_data(dataset)` produces data that can be fed directly into them.

### `brainflow`: online processing

Built around three concepts:

- **Amplifiers** (`metabci.brainflow.amplifiers`) — read streaming EEG, usually via LSL (`pylsl`). The `Marker` class epochs incoming continuous data around event markers, and `RingBuffer` holds a sliding window.
- **Workers** (`metabci.brainflow.workers`) — `ProcessWorker` is a `multiprocessing.Process` subclass that defines `pre()` (offline model training/setup), `consume()` (per-trial online prediction), and `post()` (cleanup). Implement these three methods to build a real-time decoder.
- **Logger** (`metabci.brainflow.logger`) — shared logging helper.

The intended online flow is: amplifier thread collects LSL samples → `Marker` buffers epochs → worker process consumes epochs and pushes results back (often as LSL markers or to a stimulus UI).

### `brainstim`: experiments

- `metabci.brainstim.framework.Experiment` — PsychoPy window manager and paradigm launcher. You register paradigms with `register_paradigm(name, func, ...)` and it shows a selection screen.
- `metabci.brainstim.paradigm` — concrete BCI paradigms (`SSVEP`, `P300`, `AVEP`, `MI`) that draw stimuli, send trigger markers, and can interface with `brainflow` for closed-loop experiments.

### Module interaction

`brainda` is used offline to train a model. That model is then serialized or instantiated inside a `brainflow.ProcessWorker.pre()` method. `brainflow` collects data while `brainstim` presents stimuli and sends markers, closing the loop. They are not tightly coupled through code, but through data formats (NumPy arrays, LSL streams, marker values).

## Notes for contributors

- Keep algorithm implementations scikit-learn compatible when possible so they plug into `BaseParadigm` and the evaluation utilities.
- New datasets should subclass `BaseDataset` and implement `data_path` and `_get_single_subject_data`.
- The project supports Python 3.9–3.13. CI tests core, `brainda`, `brainflow`, and full installs on Ubuntu/macOS/Windows; `brainstim`/`psychopy` is excluded from CI because of display/wxPython requirements.
- Pull requests trigger the `lint.yml` workflow (`flake8` + `mypy`) on Ubuntu.

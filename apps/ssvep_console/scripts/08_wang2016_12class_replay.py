"""Wang2016 12-class FBSCCA baseline and pseudo-online console replay.

Examples:
    python scripts/08_wang2016_12class_replay.py --synthetic
    python scripts/08_wang2016_12class_replay.py --subject 1
    python scripts/08_wang2016_12class_replay.py --subject 1 --replay --delay 0.2

The first real-data run downloads one Wang2016 subject.  PUBLIC DATA REPLAY
means that predictions come from recorded EEG; it does not mean the current
positive images produced that EEG.
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
import time
import types
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np


def _install_asyncio_import_fallback() -> None:
    """Work around a broken Windows socket provider during offline analysis.

    Some locked-down Windows sessions fail while importing ``_overlapped``.
    Joblib's synchronous memory module only needs ``asyncio.iscoroutine``.
    Normal environments keep the real asyncio module unchanged.
    """
    try:
        import asyncio  # noqa: F401
    except OSError as exc:
        if getattr(exc, "winerror", None) != 10106:
            raise
        fallback = types.ModuleType("asyncio")
        fallback.iscoroutine = inspect.isawaitable  # type: ignore[attr-defined]
        sys.modules["asyncio"] = fallback


_install_asyncio_import_fallback()

APP_ROOT = Path(__file__).resolve().parents[1]
METABCI_ROOT = Path(__file__).resolve().parents[3] / "dependencies" / "metabci"
for path in (METABCI_ROOT, APP_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from metabci.brainda.algorithms.decomposition import FBSCCA
from metabci.brainda.algorithms.decomposition.base import (
    generate_cca_references,
    generate_filterbank,
)
from metabci.brainda.datasets import Wang2016
from metabci.brainda.paradigms import SSVEP


CHANNELS = ["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"]
SRATE = 250
DURATION = 2.0
N_CLASSES = 12


@dataclass(frozen=True)
class ReplayResult:
    trial: int
    target_index: int
    prediction_index: int
    target_label: str
    prediction_label: str
    correct: bool
    processing_ms: float
    mode: str = "PUBLIC DATA REPLAY"


def jfpm_parameters() -> tuple[list[str], list[float], list[float]]:
    dataset = Wang2016()
    events = list(dataset.events.keys())[:N_CLASSES]
    return (
        events,
        [dataset.get_freq(event) for event in events],
        [dataset.get_phase(event) for event in events],
    )


def build_classifier(duration: float = DURATION) -> tuple[FBSCCA, np.ndarray]:
    events, freqs, phases = jfpm_parameters()
    del events
    filterbank = generate_filterbank(
        [[8, 90], [16, 90], [24, 90]],
        [[6, 95], [14, 95], [22, 95]],
        SRATE,
        order=4,
        rp=1,
    )
    weights = np.arange(1, len(filterbank) + 1) ** (-1.25) + 0.25
    references = generate_cca_references(
        freqs, SRATE, duration, phases=phases, n_harmonics=5
    )
    model = FBSCCA(filterbank, filterweights=weights, n_jobs=1)
    # SCCA learns reference signals, not subject-specific EEG templates.
    model.fit(np.empty((0, 1, int(SRATE * duration))), np.empty(0), Yf=references)
    return model, references


def load_wang2016(subject: int, duration: float = DURATION):
    dataset = Wang2016()
    events = list(dataset.events.keys())[:N_CLASSES]
    paradigm = SSVEP(
        srate=SRATE,
        channels=CHANNELS,
        intervals=[(0.14, 0.14 + duration)],
        events=events,
    )
    X, y, metadata = paradigm.get_data(
        dataset, subjects=[subject], return_concat=True, n_jobs=1, verbose=False
    )
    return np.asarray(X), np.asarray(y), metadata, events


def synthetic_trials(duration: float = DURATION, repeats: int = 2):
    events, freqs, phases = jfpm_parameters()
    t = np.arange(int(SRATE * duration)) / SRATE
    trials, labels = [], []
    rng = np.random.default_rng(20260712)
    for class_index, (freq, phase) in enumerate(zip(freqs, phases)):
        for _ in range(repeats):
            channels = []
            for channel_index in range(len(CHANNELS)):
                signal = np.sin(2 * np.pi * freq * t + np.pi * phase)
                signal += 0.45 * np.sin(2 * np.pi * 2 * freq * t + np.pi * phase)
                signal += rng.normal(0, 0.08 + channel_index * 0.002, len(t))
                channels.append(signal)
            trials.append(channels)
            labels.append(events[class_index])
    return np.asarray(trials), np.asarray(labels), events


def evaluate_trials(
    X: np.ndarray,
    y: np.ndarray,
    events: list[str],
    delay: float = 0.0,
    mode: str = "PUBLIC DATA REPLAY",
):
    model, _ = build_classifier(X.shape[-1] / SRATE)
    event_to_index = {event: index for index, event in enumerate(events)}
    results: list[ReplayResult] = []
    for trial_index, (trial, target) in enumerate(zip(X, y), start=1):
        started = time.perf_counter()
        prediction_index = int(model.predict(trial[np.newaxis, ...])[0])
        processing_ms = (time.perf_counter() - started) * 1000
        # MetaBCI's Paradigm encodes y as zero-based integer class indices,
        # while some custom loaders return the event/frequency string itself.
        if isinstance(target, (int, np.integer)):
            target_index = int(target)
            if not 0 <= target_index < len(events):
                raise ValueError(f"target class index out of range: {target_index}")
            target_text = events[target_index]
        else:
            target_text = str(target)
            target_index = event_to_index[target_text]
        result = ReplayResult(
            trial=trial_index,
            target_index=target_index,
            prediction_index=prediction_index,
            target_label=target_text,
            prediction_label=events[prediction_index],
            correct=target_index == prediction_index,
            processing_ms=processing_ms,
            mode=mode,
        )
        results.append(result)
        if delay:
            print(json.dumps(asdict(result), ensure_ascii=False))
            time.sleep(delay)
    return results


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--subject", type=int, default=1)
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def main():
    args = parse_args()
    if args.synthetic:
        X, y, events = synthetic_trials()
        mode = "SYNTHETIC SELF-TEST"
        metadata = None
    else:
        X, y, metadata, events = load_wang2016(args.subject)
        mode = "PUBLIC DATA REPLAY"
    if args.limit > 0:
        X, y = X[: args.limit], y[: args.limit]
    print(f"MODE: {mode}")
    print(f"X shape={X.shape}, y shape={y.shape}, classes={len(events)}")
    if metadata is not None:
        print(f"metadata rows={len(metadata)}, columns={list(metadata.columns)}")
    results = evaluate_trials(
        X, y, events, args.delay if args.replay else 0.0, mode=mode
    )
    accuracy = np.mean([result.correct for result in results]) if results else 0.0
    print(f"accuracy={accuracy:.4f} ({sum(r.correct for r in results)}/{len(results)})")
    output = APP_ROOT / "logs" / "wang2016_replay_results.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "".join(json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in results),
        encoding="utf-8",
    )
    print(f"results={output}")


if __name__ == "__main__":
    main()

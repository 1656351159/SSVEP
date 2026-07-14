"""Headless end-to-end smoke test for the two-process worker path."""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import queue
import shutil
import time
import uuid
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import h5py

from .config import TARGET_FREQUENCIES, TARGET_LABELS, TARGET_PHASES_PI, OnlineConfig
from .protocol import START_CODE, STOP_CODE, shutdown_message, stimulus_event
from .worker import run_worker


def _wait_kind(result_queue, kinds: set[str], timeout: float) -> dict:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        try:
            message = result_queue.get(timeout=0.25)
        except queue.Empty:
            continue
        if message.get("type") in kinds:
            return message
    raise TimeoutError(f"Timed out waiting for {sorted(kinds)}")


def run_smoke(trials: int, keep: bool) -> Path:
    session_id = f"smoke_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"
    config = replace(OnlineConfig(), device_mode="mock", session_id=session_id)
    context = mp.get_context("spawn")
    events = context.Queue()
    results = context.Queue()
    process = context.Process(target=run_worker, args=(config.to_dict(), events, results))
    process.start()
    session_dir: Path | None = None
    seq = 0
    try:
        ready = _wait_kind(results, {"READY", "ERROR"}, 30.0)
        if ready["type"] == "ERROR":
            raise RuntimeError(ready["message"])
        session_dir = Path(ready["session_dir"])
        predictions = []
        for trial_id in range(1, trials + 1):
            target_index = (trial_id - 1) % 12
            seq += 1
            events.put(stimulus_event(
                seq=seq, trial_id=trial_id, code=START_CODE, target_index=target_index,
                target_label=TARGET_LABELS[target_index],
                frequency_hz=TARGET_FREQUENCIES[target_index],
                phase_pi=TARGET_PHASES_PI[target_index],
            ))
            prediction = _wait_kind(results, {"PREDICTION", "INVALID", "ERROR"}, 8.0)
            if prediction["type"] != "PREDICTION":
                raise RuntimeError(str(prediction))
            predictions.append(prediction)
            seq += 1
            events.put(stimulus_event(
                seq=seq, trial_id=trial_id, code=STOP_CODE, target_index=target_index,
                target_label=TARGET_LABELS[target_index],
                frequency_hz=TARGET_FREQUENCIES[target_index],
                phase_pi=TARGET_PHASES_PI[target_index],
            ))
            time.sleep(0.05)

        seq += 1
        events.put(shutdown_message(seq))
        stopped = _wait_kind(results, {"STOPPED", "ERROR"}, 15.0)
        if stopped["type"] == "ERROR":
            raise RuntimeError(stopped["message"])
        process.join(timeout=5.0)
        if process.exitcode != 0:
            raise RuntimeError(f"Worker exit code: {process.exitcode}")

        lines = [json.loads(line) for line in (session_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        saved_predictions = [item for item in lines if item.get("type") == "PREDICTION"]
        if len(saved_predictions) != trials:
            raise AssertionError(f"Expected {trials} saved predictions, got {len(saved_predictions)}")
        with h5py.File(session_dir / "raw_eeg.hdf5", "r") as h5:
            lengths = {name: len(h5[name]) for name in h5}
            if len(set(lengths.values())) != 1:
                raise AssertionError(f"HDF5 lengths differ: {lengths}")
        print(f"PASS: {trials} trials, {len(saved_predictions)} predictions, HDF5={lengths}")
        return session_dir
    finally:
        if process.is_alive():
            seq += 1
            events.put(shutdown_message(seq))
            process.join(timeout=5.0)
        if process.is_alive():
            process.terminate()
            process.join()
        events.close()
        results.close()
        if session_dir is not None and not keep and session_dir.exists():
            shutil.rmtree(session_dir)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=11)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    run_smoke(max(1, args.trials), args.keep)
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())

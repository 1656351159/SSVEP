"""EEGO acquisition, software-event alignment, FBSCCA and persistence worker."""

from __future__ import annotations

import json
import queue
import sys
import time
import traceback
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from .algorithm import MetaBCIFBSCCA, Prediction
from .config import (
    CAP_CHANNELS_64,
    DATA_ROOT,
    OCCIPITAL_CHANNELS,
    OCCIPITAL_ZERO_BASED,
    TARGET_FREQUENCIES,
    OnlineConfig,
)
from .protocol import START_CODE, STOP_CODE, status_message
from .storage import SessionWriter


class EegoReader:
    """Minimal EE225 reader that keeps EEG, trigger and counter separate."""

    def __init__(self, config: OnlineConfig):
        dependency_root = Path(__file__).resolve().parents[2] / "dependencies" / "timeflux_eego"
        if str(dependency_root) not in sys.path:
            sys.path.insert(0, str(dependency_root))
        import eego
        import eego.glue

        self.config = config
        self._eego = eego
        self._factory = eego.glue.factory(eego.sdk.default_dll(), None)
        amplifiers = list(self._factory.amplifiers)
        if not amplifiers:
            raise RuntimeError("EEGO SDK did not find an amplifier")

        chosen = None
        for amplifier in amplifiers:
            serial = str(getattr(amplifier, "serial", ""))
            model = str(getattr(amplifier, "type", ""))
            if serial == config.expected_serial and model == config.expected_model:
                chosen = amplifier
                break
        if chosen is None:
            available = [
                {"model": str(getattr(amp, "type", "")), "serial": str(getattr(amp, "serial", ""))}
                for amp in amplifiers
            ]
            raise RuntimeError(
                f"Expected {config.expected_model} serial {config.expected_serial}; found {available}"
            )
        self.amplifier = chosen
        rates = list(self.amplifier.sampling_rates)
        if config.sampling_rate not in rates:
            raise RuntimeError(f"Sampling rate {config.sampling_rate} unavailable; supported: {rates}")

        self.reference_config = self.amplifier.get_default_config(
            "reference", names=list(CAP_CHANNELS_64), signal_range=config.reference_range
        )
        model_config = eego.sdk.EegoAmplifiers.get(str(self.amplifier.type))
        n_bipolar = model_config.n_bip if model_config is not None else 0
        self.bipolar_config = self.amplifier.get_default_config(
            "bipolar",
            names=[None] * n_bipolar,
            signal_range=max(self.amplifier.bipolar_ranges),
        )
        self.stream = self.amplifier.open_eeg_stream(
            config.sampling_rate,
            self.reference_config.range,
            self.bipolar_config.range,
            self.reference_config.mask,
            self.bipolar_config.mask,
        )
        self._discard_first_buffer = True

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "device_mode": "eego",
            "model": str(self.amplifier.type),
            "serial": str(getattr(self.amplifier, "serial", "")),
            "sampling_rate": self.config.sampling_rate,
            "reference_channels": list(self.reference_config.channels),
            "reference_mask": int(self.reference_config.mask),
            "reference_range": float(self.reference_config.range),
            "bipolar_mask": int(self.bipolar_config.mask),
        }

    def read_chunk(self) -> Optional[tuple[np.ndarray, np.ndarray, np.ndarray]]:
        try:
            buffer = self.stream.get_data()
        except RuntimeError:
            return None
        n_samples, n_columns = buffer.shape
        if self._discard_first_buffer:
            self._discard_first_buffer = False
            return None
        if n_samples <= 0:
            return None
        data = np.fromiter(buffer, dtype=np.float64).reshape(n_samples, n_columns)
        n_reference = len(self.reference_config.channels)
        n_bipolar = len(self.bipolar_config.channels)
        if n_reference != 64:
            raise RuntimeError(f"Expected 64 reference channels, got {n_reference}")
        eeg_uv = data[:, :n_reference] * 1e6
        trigger = data[:, n_reference + n_bipolar].astype(np.int32)
        counter = data[:, n_reference + n_bipolar + 1].astype(np.int64)
        return eeg_uv, trigger, counter

    def set_target(self, _target_index: Optional[int]) -> None:
        return

    def close(self) -> None:
        self.stream = None
        self.amplifier = None
        self._factory = None


class SyntheticReader:
    """Real-time 64-channel synthetic source used only by tests."""

    def __init__(self, config: OnlineConfig):
        self.config = config
        self.counter = 0
        self.target_index: Optional[int] = None
        self.rng = np.random.default_rng(20260714)
        self.chunk_samples = max(5, config.sampling_rate // 100)
        self.next_time = time.perf_counter()

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "device_mode": "mock",
            "model": "SYNTHETIC_EE225",
            "serial": "MOCK",
            "sampling_rate": self.config.sampling_rate,
            "reference_channels": list(CAP_CHANNELS_64),
            "reference_mask": (1 << 64) - 1,
            "reference_range": self.config.reference_range,
            "bipolar_mask": 0,
        }

    def set_target(self, target_index: Optional[int]) -> None:
        self.target_index = target_index

    def read_chunk(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        duration = self.chunk_samples / self.config.sampling_rate
        self.next_time += duration
        wait = self.next_time - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        counters = np.arange(self.counter, self.counter + self.chunk_samples, dtype=np.int64)
        t = counters / self.config.sampling_rate
        eeg = self.rng.normal(0.0, 4.0, size=(self.chunk_samples, 64))
        if self.target_index is not None:
            frequency = TARGET_FREQUENCIES[self.target_index]
            signal = 8.0 * np.sin(2.0 * np.pi * frequency * t)
            signal += 3.0 * np.sin(4.0 * np.pi * frequency * t)
            eeg[:, list(OCCIPITAL_ZERO_BASED)] += signal[:, np.newaxis]
        trigger = np.zeros(self.chunk_samples, dtype=np.int32)
        self.counter += self.chunk_samples
        return eeg, trigger, counters

    def close(self) -> None:
        return


class SampleAligner:
    def __init__(self, max_samples: int):
        self.max_samples = max_samples
        self._times: deque[np.ndarray] = deque()
        self._counters: deque[np.ndarray] = deque()
        self._indices: deque[np.ndarray] = deque()
        self._count = 0

    def add(self, sample_time_ns: np.ndarray, counters: np.ndarray, start_index: int) -> None:
        indices = np.arange(start_index, start_index + len(counters), dtype=np.int64)
        self._times.append(np.asarray(sample_time_ns, dtype=np.int64))
        self._counters.append(np.asarray(counters, dtype=np.int64))
        self._indices.append(indices)
        self._count += len(counters)
        while self._count > self.max_samples and len(self._times) > 1:
            self._count -= len(self._times.popleft())
            self._counters.popleft()
            self._indices.popleft()

    @property
    def latest_time_ns(self) -> Optional[int]:
        return int(self._times[-1][-1]) if self._times else None

    def align(self, event_time_ns: int) -> Optional[dict[str, int | float]]:
        if not self._times or int(self._times[-1][-1]) < event_time_ns:
            return None
        times = np.concatenate(self._times)
        counters = np.concatenate(self._counters)
        indices = np.concatenate(self._indices)
        position = int(np.searchsorted(times, event_time_ns, side="left"))
        position = min(position, len(times) - 1)
        mapped_time = int(times[position])
        return {
            "sample_index": int(indices[position]),
            "counter": int(counters[position]),
            "sample_time_ns": mapped_time,
            "mapping_error_ms": (mapped_time - event_time_ns) / 1e6,
        }


def _make_reader(config: OnlineConfig):
    if config.device_mode == "mock":
        return SyntheticReader(config)
    if config.device_mode != "eego":
        raise ValueError(f"Unknown device mode: {config.device_mode}")
    return EegoReader(config)


def _result_payload(context: dict[str, Any], prediction: Prediction) -> dict[str, Any]:
    target_index = int(context["target_index"])
    return {
        "type": "PREDICTION",
        "trial_id": int(context["trial_id"]),
        "predicted_index": prediction.predicted_index,
        "predicted_label": prediction.predicted_label,
        "predicted_frequency_hz": prediction.predicted_frequency_hz,
        "confidence": prediction.confidence,
        "features": list(prediction.features),
        "target_index": target_index,
        "target_label": context["target_label"],
        "correct": prediction.predicted_index == target_index,
        "window_start_counter": int(context["window_start_counter"]),
        "window_end_counter": int(context["window_end_counter"]),
        "decision_time_ms": prediction.decision_time_ms,
        "source": "EEGO_METABCI_FBSCCA" if context["device_mode"] == "eego" else "MOCK_METABCI_FBSCCA",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def run_worker(config_value: dict, event_queue, result_queue) -> None:
    """Multiprocessing target. All hardware and persistence stay in this process."""
    config = OnlineConfig.from_dict(config_value)
    reader = None
    writer = None
    executor: Optional[ThreadPoolExecutor] = None
    futures: dict[Future, dict[str, Any]] = {}
    session_started = datetime.now(timezone.utc).isoformat()
    session_dir = DATA_ROOT / "sessions" / "online" / config.session_id
    pending_events: list[dict[str, Any]] = []
    active_trial: Optional[dict[str, Any]] = None
    last_seq = 0
    last_counter: Optional[int] = None
    counter_gaps = 0
    counter_duplicates = 0
    hardware_trigger_events = 0
    shutdown_requested = False
    shutdown_deadline = 0.0
    frame_report: dict[str, Any] = {}

    try:
        reader = _make_reader(config)
        classifier = MetaBCIFBSCCA(config)
        writer = SessionWriter(session_dir, CAP_CHANNELS_64, config.sampling_rate)
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fbscca")
        aligner = SampleAligner(max_samples=config.sampling_rate * 5)
        session_meta = {
            "status": "running",
            "started_at": session_started,
            "config": config.to_dict(),
            "device": reader.metadata,
            "classification_channels": list(OCCIPITAL_CHANNELS),
            "classification_one_based_inputs": [index + 1 for index in OCCIPITAL_ZERO_BASED],
            "sync_mode": "software_flip_time_to_nearest_eeg_sample",
            "hardware_trigger_is_authoritative": False,
        }
        writer.write_session(session_meta)
        result_queue.put(status_message("READY", session_dir=str(session_dir), device=reader.metadata))

        while True:
            while True:
                try:
                    message = event_queue.get_nowait()
                except queue.Empty:
                    break
                seq = int(message.get("seq", 0))
                if seq <= last_seq:
                    result_queue.put(status_message("ERROR", message=f"Discarded duplicate/out-of-order seq {seq}"))
                    continue
                if last_seq and seq != last_seq + 1:
                    result_queue.put(status_message("ERROR", message=f"Event sequence gap: {last_seq} -> {seq}"))
                last_seq = seq
                if message.get("type") == "SHUTDOWN":
                    shutdown_requested = True
                    shutdown_deadline = time.perf_counter() + 5.0
                    continue
                if message.get("type") == "FRAME_REPORT":
                    frame_report = {key: value for key, value in message.items() if key != "type"}
                    writer.log_event(message)
                    continue
                if message.get("type") == "STIMULUS_EVENT":
                    pending_events.append(message)
                    if int(message["code"]) == START_CODE:
                        reader.set_target(int(message["target_index"]))
                    elif int(message["code"]) == STOP_CODE:
                        reader.set_target(None)

            chunk = reader.read_chunk()
            if chunk is not None:
                eeg_uv, hardware_trigger, counters = chunk
                n_samples = len(counters)
                read_time_ns = time.perf_counter_ns()
                period_ns = int(round(1e9 / config.sampling_rate))
                sample_times = read_time_ns - np.arange(n_samples - 1, -1, -1, dtype=np.int64) * period_ns

                differences = np.diff(counters)
                counter_gaps += int(np.sum(np.maximum(differences - 1, 0)))
                counter_duplicates += int(np.sum(differences <= 0))
                if last_counter is not None:
                    boundary = int(counters[0]) - last_counter
                    if boundary > 1:
                        counter_gaps += boundary - 1
                    elif boundary <= 0:
                        counter_duplicates += 1
                last_counter = int(counters[-1])
                hardware_trigger_events += int(np.count_nonzero(hardware_trigger))

                start_index = writer.append_chunk(eeg_uv, hardware_trigger, counters, sample_times)
                aligner.add(sample_times, counters, start_index)

                still_pending = []
                for event_message in pending_events:
                    aligned = aligner.align(int(event_message["flip_time_ns"]))
                    if aligned is None:
                        still_pending.append(event_message)
                        continue
                    code = int(event_message["code"])
                    writer.mark_software_event(int(aligned["sample_index"]), code)
                    event_record = {**event_message, **aligned, "mapped_at": datetime.now(timezone.utc).isoformat()}
                    writer.log_event(event_record)

                    if code == START_CODE:
                        if active_trial is not None and active_trial.get("stop_index") is None:
                            result_queue.put(status_message("ERROR", message="New START arrived before previous STOP"))
                        analysis_start = int(aligned["sample_index"]) + config.visual_delay_samples
                        active_trial = {
                            **event_message,
                            "start_index": int(aligned["sample_index"]),
                            "start_counter": int(aligned["counter"]),
                            "analysis_start": analysis_start,
                            "required_end": analysis_start + config.analysis_samples,
                            "submitted": False,
                            "stop_index": None,
                        }
                    elif (
                        code == STOP_CODE
                        and active_trial is not None
                        and int(event_message["trial_id"]) == int(active_trial["trial_id"])
                    ):
                        active_trial["stop_index"] = int(aligned["sample_index"])
                        if not active_trial["submitted"] and active_trial["required_end"] > active_trial["stop_index"]:
                            invalid = {
                                "type": "INVALID",
                                "trial_id": int(active_trial["trial_id"]),
                                "target_index": int(active_trial["target_index"]),
                                "target_label": active_trial["target_label"],
                                "reason": "STOP arrived before the complete analysis window",
                                "source": "EEGO_METABCI_FBSCCA",
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            }
                            writer.log_result(invalid)
                            result_queue.put(invalid)
                            active_trial = None
                pending_events = still_pending

                if (
                    active_trial is not None
                    and not active_trial["submitted"]
                    and writer.sample_count >= active_trial["required_end"]
                ):
                    if active_trial.get("stop_index") is None or active_trial["stop_index"] >= active_trial["required_end"]:
                        window_start = active_trial["analysis_start"]
                        window_end = active_trial["required_end"]
                        window_counters = np.asarray(writer.counter[window_start:window_end], dtype=np.int64)
                        if len(window_counters) != config.analysis_samples or not np.all(
                            np.diff(window_counters) == 1
                        ):
                            invalid = {
                                "type": "INVALID",
                                "trial_id": int(active_trial["trial_id"]),
                                "target_index": int(active_trial["target_index"]),
                                "target_label": active_trial["target_label"],
                                "reason": "EEGO counter is discontinuous inside the analysis window",
                                "source": "EEGO_METABCI_FBSCCA",
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            }
                            writer.log_result(invalid)
                            result_queue.put(invalid)
                            active_trial["submitted"] = True
                        else:
                            epoch = writer.read_eeg(window_start, window_end, OCCIPITAL_ZERO_BASED)
                            context = {
                                **active_trial,
                                "window_start_counter": int(window_counters[0]),
                                "window_end_counter": int(window_counters[-1]),
                                "device_mode": config.device_mode,
                            }
                            future = executor.submit(classifier.predict, epoch.copy())
                            futures[future] = context
                            active_trial["submitted"] = True

            for future in list(futures):
                if not future.done():
                    continue
                context = futures.pop(future)
                try:
                    payload = _result_payload(context, future.result())
                except Exception as exc:
                    payload = {
                        "type": "INVALID",
                        "trial_id": int(context["trial_id"]),
                        "target_index": int(context["target_index"]),
                        "target_label": context["target_label"],
                        "reason": f"FBSCCA failed: {exc}",
                        "source": "EEGO_METABCI_FBSCCA",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                writer.log_result(payload)
                result_queue.put(payload)

            if writer is not None and writer.sample_count % max(config.sampling_rate, 1) == 0:
                writer.flush()
            if shutdown_requested and not futures and not pending_events:
                break
            if shutdown_requested and time.perf_counter() >= shutdown_deadline:
                break
            if chunk is None:
                time.sleep(0.002)

        session_meta.update(
            {
                "status": "completed",
                "stopped_at": datetime.now(timezone.utc).isoformat(),
                "samples_saved": writer.sample_count,
                "counter_gaps": counter_gaps,
                "counter_duplicates": counter_duplicates,
                "hardware_trigger_events": hardware_trigger_events,
                "display_frame_report": frame_report,
            }
        )
        writer.write_session(session_meta)
        result_queue.put(status_message("STOPPED", session_dir=str(session_dir), samples=writer.sample_count))
    except Exception as exc:
        error_payload = status_message("ERROR", message=str(exc), traceback=traceback.format_exc())
        try:
            result_queue.put(error_payload)
        except Exception:
            pass
        if writer is not None:
            try:
                writer.write_session(
                    {
                        "status": "failed",
                        "started_at": session_started,
                        "stopped_at": datetime.now(timezone.utc).isoformat(),
                        "config": config.to_dict(),
                        "error": str(exc),
                        "traceback": error_payload["traceback"],
                    }
                )
            except Exception:
                pass
    finally:
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
        if writer is not None:
            writer.close()
        if reader is not None:
            reader.close()

"""JSON-compatible inter-process messages used by the online application."""

from __future__ import annotations

import time
from typing import Any


START_CODE = 2
STOP_CODE = 1


def stimulus_event(
    *,
    seq: int,
    trial_id: int,
    code: int,
    target_index: int,
    target_label: str,
    frequency_hz: float,
    phase_pi: float,
) -> dict[str, Any]:
    if code not in {START_CODE, STOP_CODE}:
        raise ValueError(f"Unsupported stimulus event code: {code}")
    return {
        "type": "STIMULUS_EVENT",
        "seq": int(seq),
        "trial_id": int(trial_id),
        "code": int(code),
        "target_index": int(target_index),
        "target_label": str(target_label),
        "frequency_hz": float(frequency_hz),
        "phase_pi": float(phase_pi),
        "flip_time_ns": time.perf_counter_ns(),
    }


def shutdown_message(seq: int) -> dict[str, Any]:
    return {"type": "SHUTDOWN", "seq": int(seq), "time_ns": time.perf_counter_ns()}


def frame_report_message(seq: int, **payload: Any) -> dict[str, Any]:
    """Send display timing diagnostics to the session writer before shutdown."""
    return {
        "type": "FRAME_REPORT",
        "seq": int(seq),
        "time_ns": time.perf_counter_ns(),
        **payload,
    }


def status_message(kind: str, **payload: Any) -> dict[str, Any]:
    return {"type": kind, "time_ns": time.perf_counter_ns(), **payload}

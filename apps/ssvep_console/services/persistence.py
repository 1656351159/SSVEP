"""Local state persistence for recovery after restart."""

from __future__ import annotations

import json
from typing import Any, Dict

from core.paths import CONFIG_DIR
from core.types import Algorithm, ConsoleState, ExperimentMode

STATE_FILE = CONFIG_DIR / "app_state.json"


def _ensure_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def save_state(state: ConsoleState) -> None:
    _ensure_dir()
    payload: Dict[str, Any] = {
        "subject_id": state.subject_id,
        "mode": state.mode.value,
        "algorithm": state.algorithm.value,
        "sampling_rate": state.sampling_rate,
        "reference_range": state.reference_range,
        "display_channels": state.display_channels,
        "simulated": state.simulated,
    }
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_state(default: ConsoleState | None = None) -> ConsoleState:
    if not STATE_FILE.exists():
        return default or ConsoleState()
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        state = default or ConsoleState()
        state.subject_id = data.get("subject_id", state.subject_id)
        state.mode = ExperimentMode(data.get("mode", state.mode.value))
        state.algorithm = Algorithm(data.get("algorithm", state.algorithm.value))
        state.sampling_rate = data.get("sampling_rate", state.sampling_rate)
        state.reference_range = data.get("reference_range", state.reference_range)
        state.display_channels = data.get("display_channels", state.display_channels)
        state.simulated = data.get("simulated", state.simulated)
        return state
    except Exception:
        return default or ConsoleState()

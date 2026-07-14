"""Basic tests for state machine and core services."""

from __future__ import annotations

import pytest

from core.state_machine import StateMachine, StateMachineError
from core.types import Algorithm, ExperimentMode, SystemState
from services.session_service import SessionService
from services.spelling_state import SpellingState
from services.stimulus_config import build_az_mapping


def test_state_machine_valid_transition() -> None:
    sm = StateMachine()
    sm.transition(SystemState.DEVICE_READY)
    assert sm.state == SystemState.DEVICE_READY


def test_state_machine_invalid_transition() -> None:
    sm = StateMachine()
    with pytest.raises(StateMachineError):
        sm.transition(SystemState.RUNNING)


def test_az_mapping_has_26_targets() -> None:
    mapping = build_az_mapping()
    assert len(mapping) == 26
    assert mapping[0].symbol == "A"
    assert mapping[-1].symbol == "Z"


def test_preflight_checks_have_blocking_items() -> None:
    svc = SessionService()
    checks = svc.get_preflight_checks(simulated=True)
    assert any(c.blocking for c in checks)


def test_spelling_state_tracks_text() -> None:
    sp = SpellingState()
    sp.cooldown_seconds = 0.0
    sp.accept("A", 0.9, 500.0)
    sp.accept("B", 0.9, 500.0)
    assert sp.text == "AB"
    sp.backspace()
    assert sp.text == "A"
    sp.clear()
    assert sp.text == ""

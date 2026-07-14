"""Finite state machine for the SSVEP experiment console."""

from __future__ import annotations

from typing import Callable, Dict, List, Set, Tuple

from core.types import SystemState


class StateMachineError(Exception):
    pass


class StateMachine:
    """Explicit state machine for the experiment lifecycle."""

    _valid_transitions: Dict[SystemState, Set[SystemState]] = {
        SystemState.IDLE: {SystemState.DEVICE_READY, SystemState.ERROR},
        SystemState.DEVICE_READY: {
            SystemState.IDLE,
            SystemState.SESSION_READY,
            SystemState.ERROR,
        },
        SystemState.SESSION_READY: {
            SystemState.RUNNING,
            SystemState.DEVICE_READY,
            SystemState.ERROR,
            SystemState.ABORTED,
        },
        SystemState.RUNNING: {
            SystemState.PAUSED,
            SystemState.FINISHED,
            SystemState.ERROR,
            SystemState.ABORTED,
        },
        SystemState.PAUSED: {
            SystemState.RUNNING,
            SystemState.FINISHED,
            SystemState.ERROR,
            SystemState.ABORTED,
        },
        SystemState.FINISHED: {SystemState.IDLE},
        SystemState.ERROR: {SystemState.IDLE},
        SystemState.ABORTED: {SystemState.IDLE},
    }

    def __init__(self, on_change: Callable[[SystemState, SystemState], None] | None = None) -> None:
        self._state = SystemState.IDLE
        self._on_change = on_change

    @property
    def state(self) -> SystemState:
        return self._state

    def can_transition(self, target: SystemState) -> bool:
        return target in self._valid_transitions.get(self._state, set())

    def transition(self, target: SystemState, reason: str = "") -> None:
        if not self.can_transition(target):
            raise StateMachineError(
                f"Invalid transition from {self._state.name} to {target.name}: {reason}"
            )
        old = self._state
        self._state = target
        if self._on_change:
            self._on_change(old, target)

    def reset(self) -> None:
        self._state = SystemState.IDLE

    @classmethod
    def allowed_targets(cls, state: SystemState) -> List[SystemState]:
        return sorted(cls._valid_transitions.get(state, set()), key=lambda s: s.name)

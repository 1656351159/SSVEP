"""Core dataclasses shared across the PyQt SSVEP console.

These types mirror the semantic intent of 001ssvep/frontend/src/types.ts,
but use Python dataclasses for Qt signal/slot compatibility.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple


class SystemState(Enum):
    IDLE = auto()
    DEVICE_READY = auto()
    SESSION_READY = auto()
    RUNNING = auto()
    PAUSED = auto()
    FINISHED = auto()
    ERROR = auto()
    ABORTED = auto()


class ExperimentMode(Enum):
    CUED_EVALUATION = "cued_evaluation"
    FREE_SPELLING = "free_spelling"
    COMPETITION_SPELLING = "competition_spelling"
    COMPETITION_ROBOT_COMMAND = "competition_robot_command"


class Severity(Enum):
    OK = "ok"
    INFO = "info"
    WARNING = "warning"
    DANGER = "danger"
    MUTED = "muted"


class CheckState(Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"


class Algorithm(Enum):
    FBSCCA = "fbscca"
    FBTRCA = "fbtrca"
    FBTDCA = "fbtdca"


class StimulusSet(Enum):
    ALPHANUMERIC = "alphanumeric"
    EMOJI = "emoji"
    IMAGES = "images"
    CUSTOM = "custom"


@dataclass
class DeviceCapabilities:
    device_id: str
    vendor: str
    model: Optional[str]
    serial_number: Optional[str]
    firmware_version: Optional[str]
    sdk_version: str
    sampling_rates: List[int]
    reference_channel_count: int
    bipolar_channel_count: int
    reference_ranges: List[float]
    bipolar_ranges: List[float]
    has_trigger: bool
    has_sample_counter: bool
    supports_impedance: bool
    simulated: bool = True
    channel_names: List[str] = field(default_factory=list)


@dataclass
class DeviceQuality:
    sampling_rate: int = 1000
    samples_received: int = 0
    counter_last: int = 0
    counter_gaps: int = 0
    counter_duplicates: int = 0
    trigger_events: int = 0
    acquisition_lag_ms: float = 0.0
    writer_queue_fill: float = 0.0
    frame_drops: int = 0


@dataclass
class ChannelDefinition:
    name: str
    x: float
    y: float
    kind: str = "reference"  # reference | auxiliary


@dataclass
class TrialResult:
    id: int
    target: Optional[str]
    predicted: Optional[str]
    confidence: float
    accepted: bool
    correct: Optional[bool]
    decision_ms: float
    timestamp: str


@dataclass
class LiveMetrics:
    accuracy: float = 0.0
    balanced_accuracy: float = 0.0
    itr: float = 0.0
    rejection_rate: float = 0.0
    average_decision_seconds: float = 0.0
    characters_per_minute: float = 0.0
    n_total: int = 0
    n_accepted: int = 0
    n_correct: int = 0
    current_target: str = ""
    last_predicted: str = ""
    last_confidence: float = 0.0
    last_result: str = ""
    competition_score: float = 0.0
    fpr: float = 0.0
    task_progress: str = ""


@dataclass
class CompetitionTask:
    task_id: str
    name: str
    target_sequence: List[str]
    max_time_seconds: float = 300.0
    instructions: str = ""


@dataclass
class PreflightCheck:
    id: str
    label: str
    detail: str
    state: CheckState = CheckState.PENDING
    blocking: bool = True


@dataclass
class SessionSummary:
    id: str
    subject_id: str
    mode: ExperimentMode
    started_at: str
    device: str
    algorithm: str
    status: str  # finished | aborted | running
    score: str


@dataclass
class StimulusItem:
    """One SSVEP target: text label + optional image asset.

    The ``symbol`` is the canonical identifier used by the classifier and
    spelling state. ``display_text`` is shown if no image is provided.
    ``image_path`` points to a PNG/JPG/SVG on disk; when present the stimulus
    renders the image instead of (or behind) text.
    """

    target_id: int
    symbol: str
    display_text: str = ""
    image_path: Optional[str] = None
    frequency_hz: float = 8.0
    phase_pi: float = 0.0
    row: int = 0
    column: int = 0


@dataclass
class StimulusMapping:
    """Legacy alias: maps one SSVEP target to a symbol, frequency, phase and grid position."""

    target_id: int
    symbol: str
    frequency_hz: float
    phase_pi: float
    row: int
    column: int


@dataclass
class ExperimentConfig:
    config_id: str
    name: str
    mode: ExperimentMode
    symbols: str
    rows: int = 5
    columns: int = 6
    warmup_seconds: float = 1.0
    cue_seconds: float = 0.5
    rest_seconds: float = 0.5
    stimulus_min_seconds: float = 0.5
    stimulus_max_seconds: float = 2.0
    feedback_seconds: float = 0.5
    inter_trial_seconds: float = 0.5
    algorithm: Algorithm = Algorithm.FBSCCA
    channels: List[str] = field(
        default_factory=lambda: ["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"]
    )
    target_sampling_rate: int = 256
    n_harmonics: int = 5
    dynamic_stopping: bool = False


@dataclass
class ConsoleState:
    system_state: SystemState = SystemState.IDLE
    mode: ExperimentMode = ExperimentMode.CUED_EVALUATION
    stimulus_set: StimulusSet = StimulusSet.ALPHANUMERIC
    subject_id: str = "sub-001"
    selected_channels: List[str] = field(default_factory=list)
    display_channels: List[str] = field(default_factory=lambda: ["PZ", "POZ", "OZ"])
    sampling_rate: int = 1000
    reference_range: float = 1.0
    algorithm: Algorithm = Algorithm.FBSCCA
    device: Optional[DeviceCapabilities] = None
    quality: DeviceQuality = field(default_factory=DeviceQuality)
    preflight: List[PreflightCheck] = field(default_factory=list)
    trials: List[TrialResult] = field(default_factory=list)
    metrics: LiveMetrics = field(default_factory=LiveMetrics)
    current_target: str = ""
    current_prediction: Optional[str] = None
    current_confidence: float = 0.0
    current_trial: int = 0
    total_trials: int = 0
    spelled_text: str = ""
    rejected_count: int = 0
    accepted_count: int = 0
    last_accepted_at: float = 0.0
    spelling_timeline: List[Dict[str, Any]] = field(default_factory=list)
    last_error: Optional[str] = None
    stimulus_mapping: List[StimulusMapping] = field(default_factory=list)
    simulated: bool = True
    visual_delay_ms: int = 0


@dataclass
class EEGWaveformPacket:
    channels: List[str]
    unit: str
    display_sampling_rate: int
    start_counter: int
    samples: List[List[float]]  # [time][channel]

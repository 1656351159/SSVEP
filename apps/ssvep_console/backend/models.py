"""Backend models / shared types between PyQt client and Python backend."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel


class DeviceCapabilities(BaseModel):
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


class DeviceQuality(BaseModel):
    sampling_rate: int = 1000
    samples_received: int = 0
    counter_last: int = 0
    counter_gaps: int = 0
    counter_duplicates: int = 0
    trigger_events: int = 0
    acquisition_lag_ms: float = 0.0
    writer_queue_fill: float = 0.0
    frame_drops: int = 0


class SessionConfig(BaseModel):
    subject_id: str = "sub-001"
    mode: str = "cued_evaluation"
    algorithm: str = "fbscca"


class SessionState(BaseModel):
    session_id: str
    system_state: str
    mode: str
    subject_id: str
    algorithm: str
    spelled_text: str = ""
    metrics: dict = {}
    device: Optional[DeviceCapabilities] = None
    quality: DeviceQuality = DeviceQuality()


class ControlCommand(BaseModel):
    command_id: str
    reason: str = "operator_request"


class APIResponse(BaseModel):
    ok: bool
    data: dict = {}
    request_id: str = ""


class WaveformPacket(BaseModel):
    channels: List[str]
    unit: str
    display_sampling_rate: int
    start_counter: int
    samples: List[List[float]]


class TrialResult(BaseModel):
    id: int
    target: Optional[str]
    predicted: Optional[str]
    confidence: float
    accepted: bool
    correct: Optional[bool]
    decision_ms: float
    timestamp: str


class StimulusMapping(BaseModel):
    target_id: int
    symbol: str
    frequency_hz: float
    phase_pi: float
    row: int
    column: int

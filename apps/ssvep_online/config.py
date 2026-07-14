"""Fixed configuration for the first real-time EEGO SSVEP milestone."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = WORKSPACE_ROOT / "data"
POSITIVE_ASSET_DIR = WORKSPACE_ROOT / "apps" / "ssvep_console" / "assets" / "stimuli" / "positive"

POSITIVE_IMAGE_ORDER = (
    "smile",
    "sun",
    "heart",
    "trophy",
    "flower",
    "star",
    "thumbs_up",
    "muscle",
    "rainbow",
    "balloon",
    "butterfly",
    "tree",
)

TARGET_LABELS = tuple("ABCDEFGHIJKL")
TARGET_FREQUENCIES = (8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 8.2, 9.2, 10.2, 11.2)
TARGET_PHASES_PI = (0.0, 0.5, 1.0, 1.5, 0.0, 0.5, 1.0, 1.5, 0.5, 1.0, 1.5, 0.0)

# Confirmed one-based physical input order for the 64-channel cap.
CAP_CHANNELS_64 = (
    "FP1", "FPZ", "FP2", "AF3", "AF4",
    "F7", "F5", "F3", "F1", "FZ", "F2", "F4", "F6", "F8",
    "FT7", "FC5", "FC3", "FC1", "FCZ", "FC2", "FC4", "FC6", "FT8",
    "T7", "C5", "C3", "C1", "CZ", "C2", "C4", "C6", "T8",
    "TP7", "CP5", "CP3", "CP1", "CPZ", "CP2", "CP4", "CP6", "TP8",
    "P7", "P5", "P3", "P1", "PZ", "P2", "P4", "P6", "P8",
    "PO7", "PO5", "PO3", "POZ", "PO4", "PO6", "PO8",
    "O1", "OZ", "O2", "CB1", "CB2", "M1", "M2",
)

OCCIPITAL_CHANNELS = ("PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2")
OCCIPITAL_ONE_BASED = (46, 52, 53, 54, 55, 56, 58, 59, 60)
OCCIPITAL_ZERO_BASED = tuple(index - 1 for index in OCCIPITAL_ONE_BASED)


@dataclass(frozen=True)
class OnlineConfig:
    sampling_rate: int = 1000
    target_sampling_rate: int = 250
    visual_delay_seconds: float = 0.140
    analysis_window_seconds: float = 2.0
    cue_seconds: float = 0.5
    stimulus_seconds: float = 2.5
    feedback_seconds: float = 0.75
    inter_trial_seconds: float = 0.5
    n_harmonics: int = 5
    reference_range: float = 1.0
    amplifier_index: int = 0
    expected_model: str = "EE225"
    expected_serial: str = "300068"
    screen: int = 0
    fullscreen: bool = True
    window_width: int = 1280
    window_height: int = 720
    max_trials: int = 0
    device_mode: str = "eego"
    session_id: str = ""

    @property
    def analysis_samples(self) -> int:
        return int(round(self.analysis_window_seconds * self.sampling_rate))

    @property
    def visual_delay_samples(self) -> int:
        return int(round(self.visual_delay_seconds * self.sampling_rate))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict) -> "OnlineConfig":
        fields = cls.__dataclass_fields__
        return cls(**{key: item for key, item in value.items() if key in fields})


def validate_static_configuration() -> None:
    if len(CAP_CHANNELS_64) != 64 or len(set(CAP_CHANNELS_64)) != 64:
        raise ValueError("CAP_CHANNELS_64 must contain 64 unique channel names")
    if not (len(TARGET_LABELS) == len(TARGET_FREQUENCIES) == len(TARGET_PHASES_PI) == 12):
        raise ValueError("The online milestone requires exactly 12 stimulus targets")
    for name, one_based in zip(OCCIPITAL_CHANNELS, OCCIPITAL_ONE_BASED):
        if CAP_CHANNELS_64[one_based - 1] != name:
            raise ValueError(f"Channel map mismatch: input {one_based} is not {name}")


validate_static_configuration()


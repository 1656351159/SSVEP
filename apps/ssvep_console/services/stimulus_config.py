"""MetaBCI / Wang2016 SSVEP frequency-phase mapping helpers.

These helpers bridge MetaBCI configuration and the PyQt console's stimulus
mapping model. They do not import MetaBCI directly in the mock stage, but the
values mirror Wang2016 exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from core.types import StimulusItem, StimulusMapping

__all__ = [
    "build_az_mapping",
    "build_alphanumeric_mapping",
    "build_emoji_mapping",
    "build_image_mapping",
    "all_frequencies",
    "all_phases",
]

# Wang2016 40-target configuration, copied from metabci/brainda/datasets/tsinghua.py
_WANG2016_FREQS = [
    8.0,
    9.0,
    10.0,
    11.0,
    12.0,
    13.0,
    14.0,
    15.0,
    8.2,
    9.2,
    10.2,
    11.2,
    12.2,
    13.2,
    14.2,
    15.2,
    8.4,
    9.4,
    10.4,
    11.4,
    12.4,
    13.4,
    14.4,
    15.4,
    8.6,
    9.6,
    10.6,
    11.6,
    12.6,
    13.6,
    14.6,
    15.6,
    8.8,
    9.8,
    10.8,
    11.8,
    12.8,
    13.8,
    14.8,
    15.8,
]

_WANG2016_PHASES = [
    0.0,
    0.5,
    1.0,
    1.5,
    0.0,
    0.5,
    1.0,
    1.5,
    0.5,
    1.0,
    1.5,
    0.0,
    0.5,
    1.0,
    1.5,
    0.0,
    1.0,
    1.5,
    0.0,
    0.5,
    1.0,
    1.5,
    0.0,
    0.5,
    1.5,
    0.0,
    0.5,
    1.0,
    1.5,
    0.0,
    0.5,
    1.0,
    0.0,
    0.5,
    1.0,
    1.5,
    0.0,
    0.5,
    1.0,
    1.5,
]


def build_az_mapping(rows: int = 5, columns: int = 6, n_targets: int = 26) -> List[StimulusMapping]:
    """Build A-Z stimulus mapping from the first n_targets Wang2016 entries."""
    symbols = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")[:n_targets]
    mapping: List[StimulusMapping] = []
    for i, symbol in enumerate(symbols):
        mapping.append(
            StimulusMapping(
                target_id=i + 1,
                symbol=symbol,
                frequency_hz=_WANG2016_FREQS[i],
                phase_pi=_WANG2016_PHASES[i],
                row=i // columns,
                column=i % columns,
            )
        )
    return mapping


def build_alphanumeric_mapping(rows: int = 6, columns: int = 6) -> List[StimulusItem]:
    """Build a 6x6 alphanumeric SSVEP keyboard: A-Z + 0-9."""
    symbols = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    mapping: List[StimulusItem] = []
    for i, symbol in enumerate(symbols):
        mapping.append(
            StimulusItem(
                target_id=i,
                symbol=symbol,
                display_text=symbol,
                frequency_hz=_WANG2016_FREQS[i],
                phase_pi=_WANG2016_PHASES[i],
                row=i // columns,
                column=i % columns,
            )
        )
    return mapping


def build_emoji_mapping(rows: int = 6, columns: int = 6) -> List[StimulusItem]:
    """Build a 6x6 emoji-based SSVEP keyboard using Unicode emoji as text labels.

    No external images are required; PsychoPy can render these as text glyphs if
    a supporting font (e.g. Segoe UI Emoji on Windows) is available.
    """
    emojis = [
        "😀", "😂", "😍", "😎", "🤔", "😴",
        "👍", "👎", "🙏", "💪", "🎉", "🔥",
        "❤️", "💔", "⭐", "🌙", "☀️", "🌧️",
        "🍎", "🍕", "🍺", "☕", "🎵", "🎮",
        "🏀", "⚽", "🏆", "🚗", "✈️", "🏠",
        "📱", "💻", "🔑", "🔔", "📧", "🛒",
    ]
    mapping: List[StimulusItem] = []
    for i, emoji in enumerate(emojis):
        mapping.append(
            StimulusItem(
                target_id=i,
                symbol=f"E{i:02d}",
                display_text=emoji,
                frequency_hz=_WANG2016_FREQS[i],
                phase_pi=_WANG2016_PHASES[i],
                row=i // columns,
                column=i % columns,
            )
        )
    return mapping


def build_image_mapping(image_dir: str, rows: int = 6, columns: int = 6) -> List[StimulusItem]:
    """Build a stimulus mapping from image files in ``image_dir``.

    Images are sorted alphabetically and paired with Wang2016 frequencies.
    The file stem (without extension) is used as the symbol.
    """
    image_root = Path(image_dir)
    if not image_root.exists():
        return []
    exts = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
    images = sorted([p for p in image_root.iterdir() if p.suffix.lower() in exts])
    mapping: List[StimulusItem] = []
    for i, img in enumerate(images[: rows * columns]):
        symbol = img.stem
        mapping.append(
            StimulusItem(
                target_id=i,
                symbol=symbol,
                display_text=symbol,
                image_path=str(img),
                frequency_hz=_WANG2016_FREQS[i],
                phase_pi=_WANG2016_PHASES[i],
                row=i // columns,
                column=i % columns,
            )
        )
    return mapping


def all_frequencies() -> List[float]:
    return list(_WANG2016_FREQS)


def all_phases() -> List[float]:
    return list(_WANG2016_PHASES)

"""Channel coordinates and default SSVEP channel selections.

Coordinates are normalized to a 0..1 top-view head circle (nose up).
Based on the standard 10-20 layout used in the original PyQt viewer.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from core.types import ChannelDefinition

CHANNELS_64: List[ChannelDefinition] = [
    # Frontal
    ChannelDefinition("FP1", 0.270, 0.154),
    ChannelDefinition("FPZ", 0.500, 0.120),
    ChannelDefinition("FP2", 0.730, 0.154),
    # Frontal-temporal
    ChannelDefinition("AF7", 0.150, 0.215),
    ChannelDefinition("AF3", 0.320, 0.200),
    ChannelDefinition("AF4", 0.680, 0.200),
    ChannelDefinition("AF8", 0.850, 0.215),
    # Frontal-central
    ChannelDefinition("F7", 0.095, 0.315),
    ChannelDefinition("F5", 0.175, 0.290),
    ChannelDefinition("F3", 0.270, 0.270),
    ChannelDefinition("F1", 0.375, 0.265),
    ChannelDefinition("FZ", 0.500, 0.260),
    ChannelDefinition("F2", 0.625, 0.265),
    ChannelDefinition("F4", 0.730, 0.270),
    ChannelDefinition("F6", 0.825, 0.290),
    ChannelDefinition("F8", 0.905, 0.315),
    # Temporal-central
    ChannelDefinition("FT7", 0.060, 0.420),
    ChannelDefinition("FC5", 0.135, 0.390),
    ChannelDefinition("FC3", 0.245, 0.370),
    ChannelDefinition("FC1", 0.375, 0.365),
    ChannelDefinition("FCZ", 0.500, 0.360),
    ChannelDefinition("FC2", 0.625, 0.365),
    ChannelDefinition("FC4", 0.755, 0.370),
    ChannelDefinition("FC6", 0.865, 0.390),
    ChannelDefinition("FT8", 0.940, 0.420),
    # Central
    ChannelDefinition("T7", 0.030, 0.500),
    ChannelDefinition("C5", 0.115, 0.500),
    ChannelDefinition("C3", 0.245, 0.500),
    ChannelDefinition("C1", 0.375, 0.500),
    ChannelDefinition("CZ", 0.500, 0.500),
    ChannelDefinition("C2", 0.625, 0.500),
    ChannelDefinition("C4", 0.755, 0.500),
    ChannelDefinition("C6", 0.885, 0.500),
    ChannelDefinition("T8", 0.970, 0.500),
    # Temporal-parietal
    ChannelDefinition("TP7", 0.060, 0.580),
    ChannelDefinition("CP5", 0.135, 0.610),
    ChannelDefinition("CP3", 0.245, 0.630),
    ChannelDefinition("CP1", 0.375, 0.635),
    ChannelDefinition("CPZ", 0.500, 0.640),
    ChannelDefinition("CP2", 0.625, 0.635),
    ChannelDefinition("CP4", 0.755, 0.630),
    ChannelDefinition("CP6", 0.865, 0.610),
    ChannelDefinition("TP8", 0.940, 0.580),
    # Parietal
    ChannelDefinition("P7", 0.095, 0.685),
    ChannelDefinition("P5", 0.175, 0.710),
    ChannelDefinition("P3", 0.270, 0.730),
    ChannelDefinition("P1", 0.375, 0.735),
    ChannelDefinition("PZ", 0.500, 0.740),
    ChannelDefinition("P2", 0.625, 0.735),
    ChannelDefinition("P4", 0.730, 0.730),
    ChannelDefinition("P6", 0.825, 0.710),
    ChannelDefinition("P8", 0.905, 0.685),
    # Parieto-occipital
    ChannelDefinition("PO7", 0.150, 0.785),
    ChannelDefinition("PO5", 0.245, 0.800),
    ChannelDefinition("PO3", 0.355, 0.810),
    ChannelDefinition("POZ", 0.500, 0.815),
    ChannelDefinition("PO4", 0.645, 0.810),
    ChannelDefinition("PO6", 0.755, 0.800),
    ChannelDefinition("PO8", 0.850, 0.785),
    # Occipital
    ChannelDefinition("O1", 0.305, 0.875),
    ChannelDefinition("OZ", 0.500, 0.885),
    ChannelDefinition("O2", 0.695, 0.875),
    # Mastoids / extra
    ChannelDefinition("CB1", 0.230, 0.935),
    ChannelDefinition("CB2", 0.770, 0.935),
]

OCCIPITAL_CHANNELS: List[str] = ["PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"]


def channel_by_name(name: str) -> ChannelDefinition | None:
    for ch in CHANNELS_64:
        if ch.name == name.upper():
            return ch
    return None

"""Mock device service compatible with BaseDeviceService.

This is used for UI development and offline debugging when no amplifier is
connected. It generates synthetic SSVEP-like data and can inject fake triggers
so that the rest of the pipeline (epoch slicing, classification, spelling) can
be tested without hardware.
"""

from __future__ import annotations

import math
import random
import time
from typing import List, Optional

import numpy as np

from core.types import DeviceCapabilities, DeviceQuality
from services.device_adapter import BaseDeviceService, EEGChunk


class MockDeviceService(BaseDeviceService):
    """Simulated EEG amplifier for offline development."""

    # 64-channel 10-20-ish names used for the mock
    CHANNELS_64 = [
        "FP1", "FPZ", "FP2", "AF3", "AF4", "F7", "F5", "F3", "F1", "FZ",
        "F2", "F4", "F6", "F8", "FT7", "FC5", "FC3", "FC1", "FCZ", "FC2",
        "FC4", "FC6", "FT8", "T7", "C5", "C3", "C1", "CZ", "C2", "C4",
        "C6", "T8", "TP7", "CP5", "CP3", "CP1", "CPZ", "CP2", "CP4", "CP6",
        "TP8", "P7", "P5", "P3", "P1", "PZ", "P2", "P4", "P6", "P8",
        "PO7", "PO5", "PO3", "POZ", "PO4", "PO6", "PO8", "O1", "OZ", "O2",
        "CB1", "CB2", "M1", "M2",
    ]

    def __init__(self) -> None:
        self._connected = False
        self._capabilities: Optional[DeviceCapabilities] = None
        self._quality = DeviceQuality()
        self._last_discovered: List[DeviceCapabilities] = []
        self._sample_counter = 0
        self._sampling_rate = 1000
        self._selected_channels: List[str] = []
        self._pending_trigger: int = 0
        self._ssvep_frequency: Optional[float] = None
        self._ssvep_phase: float = 0.0
        self._ssvep_amplitude_uv: float = 5.0

    def discover(self) -> List[DeviceCapabilities]:
        self._last_discovered = [
            DeviceCapabilities(
                device_id="mock:eego:0",
                vendor="PsyTech",
                model="Mock eego",
                serial_number="MOCK-0000",
                firmware_version="mock",
                sdk_version="mock",
                sampling_rates=[500, 1000],
                reference_channel_count=64,
                bipolar_channel_count=24,
                reference_ranges=[1.0, 4.0, 8.0],
                bipolar_ranges=[4.0],
                has_trigger=True,
                has_sample_counter=True,
                supports_impedance=True,
                simulated=True,
                channel_names=list(self.CHANNELS_64),
            )
        ]
        return self._last_discovered

    def connect(
        self,
        capabilities: DeviceCapabilities,
        sampling_rate: Optional[int] = None,
        reference_channels: Optional[List[str]] = None,
        reference_range: Optional[float] = None,
        bipolar_channels: Optional[List[str]] = None,
        bipolar_range: Optional[float] = None,
    ) -> DeviceQuality:
        self._connected = True
        self._capabilities = capabilities
        self._sampling_rate = sampling_rate or 1000
        self._selected_channels = reference_channels or list(self.CHANNELS_64)
        self._sample_counter = 0
        self._quality = DeviceQuality(
            sampling_rate=self._sampling_rate,
            samples_received=0,
            counter_last=0,
            counter_gaps=0,
            counter_duplicates=0,
            trigger_events=0,
            acquisition_lag_ms=2.1,
            writer_queue_fill=0.0,
            frame_drops=0,
        )
        return self._quality

    def disconnect(self) -> None:
        self._connected = False
        self._capabilities = None
        self._selected_channels = []

    def is_connected(self) -> bool:
        return self._connected

    def capabilities(self) -> Optional[DeviceCapabilities]:
        return self._capabilities

    def selected_channels(self) -> List[str]:
        return list(self._selected_channels)

    def read_chunk(self, n_samples: int = 50) -> Optional[EEGChunk]:
        """Generate a synthetic chunk.

        n_samples corresponds to ~50 ms at 1000 Hz.
        """
        if not self._connected:
            return None

        t = np.arange(n_samples) / self._sampling_rate
        n_ch = len(self._selected_channels)
        eeg = np.zeros((n_samples, n_ch), dtype=np.float64)

        for idx, ch in enumerate(self._selected_channels):
            if ch in {"PZ", "PO5", "PO3", "POZ", "PO4", "PO6", "O1", "OZ", "O2"} and self._ssvep_frequency is not None:
                # Deterministic SSVEP response on occipital channels
                signal = self._ssvep_amplitude_uv * np.sin(
                    2 * math.pi * self._ssvep_frequency * t + math.pi * self._ssvep_phase
                )
                signal += 0.3 * self._ssvep_amplitude_uv * np.sin(
                    2 * math.pi * 2 * self._ssvep_frequency * t + 2 * math.pi * self._ssvep_phase
                )
                signal += 0.1 * self._ssvep_amplitude_uv * np.sin(
                    2 * math.pi * 3 * self._ssvep_frequency * t + 3 * math.pi * self._ssvep_phase
                )
                signal += np.random.normal(0, 3.0, size=n_samples)
            else:
                # Background alpha-like activity on other channels / no SSVEP
                signal = 0.8 * np.sin(2 * math.pi * 10 * t)
                signal += np.random.normal(0, 0.3, size=n_samples)
            eeg[:, idx] = signal

        trigger = np.zeros(n_samples, dtype=np.int64)
        if self._pending_trigger:
            trigger[0] = self._pending_trigger
            self._pending_trigger = 0

        counter = np.arange(
            self._sample_counter, self._sample_counter + n_samples, dtype=np.int64
        )
        self._sample_counter += n_samples

        self._quality.samples_received += n_samples
        self._quality.counter_last = int(counter[-1])
        self._quality.trigger_events += int(np.count_nonzero(trigger))
        self._quality.acquisition_lag_ms = round(1.5 + random.random() * 2.0, 2)

        host_ts = np.full(n_samples, time.perf_counter())
        return EEGChunk(eeg=eeg, trigger=trigger, counter=counter, host_timestamp=host_ts)

    def tick_quality(self) -> DeviceQuality:
        if self._connected:
            self._quality.acquisition_lag_ms = round(1.5 + random.random() * 2.0, 2)
            self._quality.writer_queue_fill = round(random.random() * 0.1, 3)
        return self._quality

    def inject_trigger(self, code: int = 1) -> None:
        """Queue a fake trigger to be emitted on the next read_chunk."""
        self._pending_trigger = code

    def get_impedances(self) -> Dict[str, float]:
        """Return simulated impedances for all selected channels."""
        return {ch: round(2.0 + hash(ch) % 8, 1) for ch in self._selected_channels}

    def set_current_ssvep(self, frequency_hz: Optional[float], phase: float = 0.0, amplitude_uv: float = 5.0) -> None:
        """Set the SSVEP frequency/phase to embed in occipital channels."""
        self._ssvep_frequency = frequency_hz
        self._ssvep_phase = phase
        self._ssvep_amplitude_uv = amplitude_uv

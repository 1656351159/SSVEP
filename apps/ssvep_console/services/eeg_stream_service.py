"""EEG acquisition and streaming service.

Runs in a dedicated QThread, polls the device service for new samples,
maintains a ring buffer of raw data, and emits decimated waveform packets for
the UI. The same ring buffer is read by the classifier service for epoch
extraction.
"""

from __future__ import annotations

from collections import deque
from typing import Callable, List, Optional

import numpy as np
from PySide6.QtCore import QThread, Signal

from core.channels import OCCIPITAL_CHANNELS
from core.types import DeviceQuality, EEGWaveformPacket
from services.device_adapter import BaseDeviceService, EEGChunk


# Map canonical SSVEP channel names to the EEG_xx labels used by the eego SDK.
# Based on the standard 64-channel 10-20 layout indices (1-based in eego).
SSVEP_TO_EEGO: Dict[str, str] = {
    "PZ": "EEG_32",
    "PO5": "EEG_27",
    "PO3": "EEG_28",
    "POZ": "EEG_35",
    "PO4": "EEG_30",
    "PO6": "EEG_31",
    "O1": "EEG_33",
    "OZ": "EEG_36",
    "O2": "EEG_34",
}


def _resolve_channel_name(ch: str, available: List[str]) -> str:
    """Return the name as-is if available, otherwise try the eego mapping."""
    key = ch.upper()
    if key in available:
        return key
    mapped = SSVEP_TO_EEGO.get(key)
    if mapped and mapped in available:
        return mapped
    # Try the reverse (eego -> canonical) so the same helper works both ways
    reverse = {v: k for k, v in SSVEP_TO_EEGO.items()}
    mapped_back = reverse.get(key)
    if mapped_back and mapped_back in available:
        return mapped_back
    return key


class EEGStreamService(QThread):
    """Background acquisition thread.

    Signals:
        waveform_packet: decimated EEG packet for live plotting.
        quality_changed: current DeviceQuality metrics.
    """

    waveform_packet = Signal(EEGWaveformPacket)
    quality_changed = Signal(DeviceQuality)

    def __init__(
        self,
        device_service: BaseDeviceService,
        display_channels: Optional[List[str]] = None,
        display_sampling_rate: int = 100,
        ring_buffer_seconds: float = 30.0,
        parent=None,
    ):
        super().__init__(parent)
        self._device = device_service
        self._running = False
        self._display_channels = display_channels or ["PZ", "POZ", "OZ"]
        self._display_sampling_rate = display_sampling_rate
        self._display_interval_ms = int(1000 / display_sampling_rate)
        self._chunk_samples = max(1, int(display_sampling_rate / 10))  # ~100 ms worth

        self._sampling_rate = 1000
        self._ring_buffer: Optional[deque] = None
        self._ring_trigger: Optional[deque] = None
        self._ring_counter: Optional[deque] = None
        self._ring_buffer_seconds = ring_buffer_seconds
        self._max_ring_samples = int(ring_buffer_seconds * self._sampling_rate)

        self._callbacks: List[Callable[[EEGChunk], None]] = []

    def register(self, callback: Callable[[EEGChunk], None]) -> None:
        self._callbacks.append(callback)

    def unregister(self, callback: Callable[[EEGChunk], None]) -> None:
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def set_display_channels(self, channels: List[str]) -> None:
        self._display_channels = channels

    def run(self) -> None:
        """Main acquisition loop."""
        self._running = True
        cap = self._device.capabilities()
        if cap is not None:
            self._sampling_rate = cap.sampling_rates[0] if cap.sampling_rates else 1000
            self._max_ring_samples = int(self._ring_buffer_seconds * self._sampling_rate)

        self._ring_buffer = deque(maxlen=self._max_ring_samples)
        self._ring_trigger = deque(maxlen=self._max_ring_samples)
        self._ring_counter = deque(maxlen=self._max_ring_samples)

        sample_budget = 0.0
        display_buffer: List[List[float]] = []

        while self._running:
            chunk = self._device.read_chunk()
            if chunk is None or len(chunk) == 0:
                self.msleep(5)
                continue

            # Notify subscribers (classifier service)
            for cb in self._callbacks:
                try:
                    cb(chunk)
                except Exception:
                    pass

            # Append to ring buffer
            for row, trig, cnt in zip(chunk.eeg, chunk.trigger, chunk.counter):
                self._ring_buffer.append(row)
                self._ring_trigger.append(trig)
                self._ring_counter.append(cnt)

            # Decimate for display
            selected_indices = self._channel_indices(chunk)
            for row in chunk.eeg:
                display_row = [row[idx] for idx in selected_indices]
                display_buffer.append(display_row)

            sample_budget += len(chunk)
            # Emit roughly every display interval worth of samples
            if sample_budget >= self._sampling_rate / self._display_sampling_rate:
                if display_buffer:
                    packet = EEGWaveformPacket(
                        channels=self._display_channels,
                        unit="uV",
                        display_sampling_rate=self._display_sampling_rate,
                        start_counter=int(chunk.counter[-1]) - len(display_buffer),
                        samples=display_buffer,
                    )
                    self.waveform_packet.emit(packet)
                    display_buffer = []
                sample_budget = 0.0

            # Emit quality metrics
            quality = self._device.tick_quality()
            self.quality_changed.emit(quality)

            self.msleep(1)

    def stop(self) -> None:
        self._running = False
        self.wait(2000)

    def _channel_indices(self, chunk: EEGChunk) -> List[int]:
        """Map display channel names to chunk column indices."""
        names = self._device.selected_channels()
        if not names:
            names = self._display_channels
        indices = []
        for ch in self._display_channels:
            resolved = _resolve_channel_name(ch, names)
            try:
                indices.append(names.index(resolved))
            except ValueError:
                # Channel not available: pad with zeros
                indices.append(0)
        return indices

    def get_epoch(
        self,
        start_counter: int,
        n_samples: int,
        channels: Optional[List[str]] = None,
    ) -> Optional[np.ndarray]:
        """Return an epoch from the ring buffer aligned by sample counter.

        Returns array of shape (n_samples, n_channels) or None if not available.
        """
        if self._ring_counter is None or len(self._ring_counter) < n_samples:
            return None

        counters = np.asarray(self._ring_counter)
        end_idx = int(np.searchsorted(counters, start_counter + n_samples, side="right"))
        start_idx = end_idx - n_samples
        if start_idx < 0:
            return None

        selected = channels or self._display_channels
        names = self._device.selected_channels()
        indices = []
        for ch in selected:
            resolved = _resolve_channel_name(ch, names)
            try:
                indices.append(names.index(resolved))
            except ValueError:
                indices.append(0)

        data = np.asarray(self._ring_buffer)[start_idx:end_idx, indices]
        return data

    def latest_samples(self, n_samples: int, channels: Optional[List[str]] = None) -> Optional[np.ndarray]:
        """Return the latest n_samples for sliding-window analysis."""
        if self._ring_buffer is None or len(self._ring_buffer) < n_samples:
            return None
        selected = channels or self._display_channels
        names = self._device.selected_channels()
        indices = []
        for ch in selected:
            resolved = _resolve_channel_name(ch, names)
            try:
                indices.append(names.index(resolved))
            except ValueError:
                indices.append(0)
        return np.asarray(self._ring_buffer)[-n_samples:, indices]

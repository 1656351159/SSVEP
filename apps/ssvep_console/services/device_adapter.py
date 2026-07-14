"""Device adapter abstraction for EEG amplifiers.

This module defines the minimal interface that the PyQt console expects from
any amplifier backend (eego, mock, future LSL/BrainFlow sources).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

from core.types import DeviceCapabilities, DeviceQuality


class EEGChunk:
    """One chunk of samples returned by the amplifier.

    Attributes:
        eeg: (n_samples, n_eeg_channels) array in microvolts.
        trigger: (n_samples,) array of trigger event codes.
        counter: (n_samples,) array of device sample counters.
        host_timestamp: (n_samples,) array of host receive times (seconds).
    """

    def __init__(
        self,
        eeg,
        trigger,
        counter,
        host_timestamp=None,
    ):
        self.eeg = eeg
        self.trigger = trigger
        self.counter = counter
        self.host_timestamp = host_timestamp

    def __len__(self) -> int:
        return self.eeg.shape[0]


class BaseDeviceService(ABC):
    """Abstract device service.

    Implementations must be thread-safe for read_chunk() and must release
    hardware resources in disconnect().
    """

    @abstractmethod
    def discover(self) -> List[DeviceCapabilities]:
        """Return a list of available amplifiers."""
        raise NotImplementedError

    @abstractmethod
    def connect(self, capabilities: DeviceCapabilities) -> DeviceQuality:
        """Open the amplifier stream and return initial quality info."""
        raise NotImplementedError

    @abstractmethod
    def disconnect(self) -> None:
        """Close stream and release resources."""
        raise NotImplementedError

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if a stream is currently open."""
        raise NotImplementedError

    @abstractmethod
    def read_chunk(self) -> Optional[EEGChunk]:
        """Non-blocking read of all currently available samples.

        Returns None when no new data is available.
        """
        raise NotImplementedError

    @abstractmethod
    def tick_quality(self) -> DeviceQuality:
        """Return current data quality metrics."""
        raise NotImplementedError

    @abstractmethod
    def capabilities(self) -> Optional[DeviceCapabilities]:
        """Return the currently connected device capabilities."""
        raise NotImplementedError

    def get_impedances(self) -> Dict[str, float]:
        """Return electrode impedance map if available."""
        return {}

    def selected_channels(self) -> List[str]:
        """Return the list of EEG channel names currently being acquired."""
        cap = self.capabilities()
        if cap is None:
            return []
        return cap.channel_names or []

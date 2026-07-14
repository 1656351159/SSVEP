"""PsyTech / eego amplifier service implementation.

Wraps the timeflux_eego Python binding (`eego.glue`) in the console's
`BaseDeviceService` interface. Keeps EEG data in microvolts, trigger/counter
separate, and uses the device sample counter to detect gaps.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from core.types import DeviceCapabilities, DeviceQuality
from services.device_adapter import BaseDeviceService, EEGChunk

# Make the bundled eego SDK binding importable.
_EEGO_ROOT = Path(__file__).resolve().parents[3] / "dependencies" / "timeflux_eego"
if str(_EEGO_ROOT) not in sys.path:
    sys.path.insert(0, str(_EEGO_ROOT))

import eego
import eego.glue


class EegoDeviceService(BaseDeviceService):
    """Device service for PsyTech / eego amplifiers via the official SDK."""

    def __init__(self) -> None:
        self._factory: Optional[eego.glue.factory] = None
        self._amplifier: Optional[eego.glue.amplifier] = None
        self._stream: Optional[eego.glue.eeg_stream] = None
        self._capabilities: Optional[DeviceCapabilities] = None
        self._quality = DeviceQuality()
        self._connected = False
        self._reference_config = None
        self._bipolar_config = None
        self._channel_names: List[str] = []
        self._last_counter: Optional[int] = None
        self._dll_path = eego.sdk.default_dll()

    def discover(self) -> List[DeviceCapabilities]:
        """Enumerate amplifiers attached to the host."""
        try:
            self._factory = eego.glue.factory(self._dll_path, None)
        except Exception as exc:
            raise RuntimeError(f"Failed to load eego SDK factory: {exc}") from exc

        devices: List[DeviceCapabilities] = []
        for idx, amp in enumerate(self._factory.amplifiers):
            amp_type = getattr(amp, "type", "unknown")
            config = eego.sdk.EegoAmplifiers.get(amp_type)
            devices.append(
                DeviceCapabilities(
                    device_id=f"eego:{amp_type}:{idx}",
                    vendor="PsyTech",
                    model=str(amp_type),
                    serial_number=str(getattr(amp, "serial", None) or ""),
                    firmware_version=str(getattr(amp, "firmware_version", None) or ""),
                    sdk_version=str(getattr(amp, "sdk_version", None) or ""),
                    sampling_rates=list(getattr(amp, "sampling_rates", [])),
                    reference_channel_count=config.n_ref if config else 0,
                    bipolar_channel_count=config.n_bip if config else 0,
                    reference_ranges=list(getattr(amp, "reference_ranges", [])),
                    bipolar_ranges=list(getattr(amp, "bipolar_ranges", [])),
                    has_trigger=True,
                    has_sample_counter=True,
                    supports_impedance=True,
                    simulated=False,
                )
            )
        return devices

    def connect(
        self,
        capabilities: DeviceCapabilities,
        sampling_rate: Optional[int] = None,
        reference_channels: Optional[List[str]] = None,
        reference_range: Optional[float] = None,
        bipolar_channels: Optional[List[str]] = None,
        bipolar_range: Optional[float] = None,
    ) -> DeviceQuality:
        """Configure and open the eego stream."""
        if self._factory is None:
            self.discover()

        # Pick the amplifier matching the requested device_id
        index = int(capabilities.device_id.split(":")[-1])
        self._amplifier = self._factory.amplifiers[index]
        amp_type = getattr(self._amplifier, "type", "unknown")
        config = eego.sdk.EegoAmplifiers.get(amp_type)

        # Default: acquire all reference channels, no bipolar
        if reference_channels is None and config is not None:
            reference_channels = [f"EEG_{i:02d}" for i in range(config.n_ref)]
        if bipolar_channels is None:
            bipolar_channels = []

        # Default sampling rate: pick the closest standard to 1000 Hz
        if sampling_rate is None:
            rates = list(getattr(self._amplifier, "sampling_rates", []))
            sampling_rate = min(rates, key=lambda r: abs(r - 1000)) if rates else 1000

        # Default range: smallest available
        ref_ranges = list(getattr(self._amplifier, "reference_ranges", []))
        bip_ranges = list(getattr(self._amplifier, "bipolar_ranges", []))
        if reference_range is None:
            reference_range = min(ref_ranges) if ref_ranges else 1.0
        if bipolar_range is None:
            bipolar_range = min(bip_ranges) if bip_ranges else 4.0

        self._reference_config = self._amplifier.get_default_config(
            "reference",
            names=reference_channels,
            signal_range=reference_range,
        )
        self._bipolar_config = self._amplifier.get_default_config(
            "bipolar",
            names=bipolar_channels,
            signal_range=bipolar_range,
        )

        if sampling_rate not in self._amplifier.sampling_rates:
            raise ValueError(
                f"Sampling rate {sampling_rate} not supported. "
                f"Available: {list(self._amplifier.sampling_rates)}"
            )

        self._stream = self._amplifier.open_eeg_stream(
            sampling_rate,
            self._reference_config.range,
            self._bipolar_config.range,
            self._reference_config.mask,
            self._bipolar_config.mask,
        )
        self._connected = True
        self._channel_names = list(self._reference_config.channels)
        self._capabilities = DeviceCapabilities(
            device_id=capabilities.device_id,
            vendor=capabilities.vendor,
            model=capabilities.model,
            serial_number=capabilities.serial_number,
            firmware_version=capabilities.firmware_version,
            sdk_version=capabilities.sdk_version,
            sampling_rates=capabilities.sampling_rates,
            reference_channel_count=len(self._channel_names),
            bipolar_channel_count=len(self._bipolar_config.channels),
            reference_ranges=capabilities.reference_ranges,
            bipolar_ranges=capabilities.bipolar_ranges,
            has_trigger=capabilities.has_trigger,
            has_sample_counter=capabilities.has_sample_counter,
            supports_impedance=capabilities.supports_impedance,
            simulated=False,
            channel_names=self._channel_names,
        )
        self._quality = DeviceQuality(
            sampling_rate=sampling_rate,
            samples_received=0,
            counter_last=0,
            counter_gaps=0,
            counter_duplicates=0,
            trigger_events=0,
            acquisition_lag_ms=0.0,
            writer_queue_fill=0.0,
            frame_drops=0,
        )
        return self._quality

    def disconnect(self) -> None:
        self._connected = False
        self._stream = None
        self._amplifier = None
        self._capabilities = None
        self._channel_names = []
        self._last_counter = None

    def is_connected(self) -> bool:
        return self._connected

    def capabilities(self) -> Optional[DeviceCapabilities]:
        return self._capabilities

    def selected_channels(self) -> List[str]:
        return list(self._channel_names)

    def read_chunk(self) -> Optional[EEGChunk]:
        if not self._connected or self._stream is None:
            return None

        try:
            buffer = self._stream.get_data()
        except RuntimeError:
            # SDK may emit transient errors; keep running
            return None

        n_samples, n_cols = buffer.shape
        if n_samples <= 0:
            return None

        data = np.fromiter(buffer, dtype=np.float64).reshape(n_samples, n_cols)
        del buffer

        n_ref = len(self._reference_config.channels)
        n_bip = len(self._bipolar_config.channels)

        # Column layout: [ref_channels, bip_channels, trigger, counter]
        eeg = data[:, :n_ref] * 1e6  # Volts -> microvolts
        trigger = data[:, n_ref + n_bip].astype(np.int64)
        counter = data[:, n_ref + n_bip + 1].astype(np.int64)

        self._quality.samples_received += n_samples
        self._detect_counter_issues(counter)
        self._quality.trigger_events += int(np.count_nonzero(trigger))
        self._quality.counter_last = int(counter[-1])

        host_ts = np.full(n_samples, time.perf_counter())
        return EEGChunk(eeg=eeg, trigger=trigger, counter=counter, host_timestamp=host_ts)

    def _detect_counter_issues(self, counter: np.ndarray) -> None:
        if self._last_counter is None:
            self._last_counter = int(counter[-1])
            return

        expected = self._last_counter + 1
        actual_first = int(counter[0])
        if actual_first > expected:
            self._quality.counter_gaps += actual_first - expected
        elif actual_first < expected:
            self._quality.counter_duplicates += 1
        self._last_counter = int(counter[-1])

    def tick_quality(self) -> DeviceQuality:
        return self._quality

    def inject_trigger(self) -> None:
        """No-op for real device: triggers come from hardware/parallel port."""
        pass

    def get_impedances(self) -> Dict[str, float]:
        """Return electrode impedance map if supported by the SDK.

        eego SDK does not always expose per-electrode impedance during acquisition.
        This method attempts to read it; returns an empty dict if unavailable.
        """
        if not self._connected or self._stream is None:
            return {}
        try:
            imp = self._stream.get_impedance()
            if imp is None:
                return {}
            names = self._channel_names
            if isinstance(imp, (list, tuple, np.ndarray)) and len(imp) == len(names):
                return {name: float(v) for name, v in zip(names, imp)}
        except Exception:
            pass
        return {}

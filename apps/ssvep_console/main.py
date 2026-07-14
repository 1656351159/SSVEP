"""Application entry point."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Keep the bundled MetaBCI dependency importable before the environment is installed.
_workspace_root = Path(__file__).resolve().parents[2]
_metabci_root = _workspace_root / "dependencies" / "metabci"
if str(_metabci_root) not in sys.path:
    sys.path.insert(0, str(_metabci_root))

from PySide6.QtWidgets import QApplication

from services.app_controller import AppController
from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # SSVEP_DEVICE=mock guarantees a hardware-independent startup. The default
    # "auto" mode tries eego first and falls back to the mock device.
    device_service = None
    if os.environ.get("SSVEP_DEVICE", "auto").lower() != "mock":
        try:
            from services.eego_device_service import EegoDeviceService

            device_service = EegoDeviceService()
            devices = device_service.discover()
            if not devices:
                print("No eego amplifier found, falling back to mock device")
                device_service = None
        except Exception as exc:
            print(f"eego discover failed ({exc}), falling back to mock device")
            device_service = None

    controller = AppController(device_service=device_service)
    print(f"[DEBUG] device_service type: {type(controller._device_service).__name__}")
    print(f"[DEBUG] state.simulated: {controller.state.simulated}")
    print(f"[DEBUG] state.device: {controller.state.device}")
    if device_service is not None and controller.state.device is None:
        # main() discovered the device synchronously; update state so UI shows real device
        devices = device_service.discover()
        if devices:
            controller.state.device = devices[0]
            controller.state.simulated = devices[0].simulated
            controller.state.sampling_rate = devices[0].sampling_rates[0] if devices[0].sampling_rates else 1000
            controller.device_changed.emit(devices[0])
    window = MainWindow(controller)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

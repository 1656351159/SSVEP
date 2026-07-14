"""End-to-end mock SSVEP session test.

This script runs a full experiment without the UI:
1. Create a mock device session.
2. Start the PsychoPy stimulus (36-target alphanumeric keyboard).
3. Let a few trials run.
4. Stop and print summary.

Run:
    python tests/test_mock_session.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))
# Add the workspace MetaBCI dependency when running this file directly.
metabci_root = project_root.parents[1] / "dependencies" / "metabci"
if str(metabci_root) not in sys.path:
    sys.path.insert(0, str(metabci_root))

from PySide6.QtCore import QCoreApplication, QTimer

from core.types import ExperimentMode, SystemState
from services.app_controller import AppController
from services.mock_device_service import MockDeviceService


def main() -> int:
    app = QCoreApplication(sys.argv)
    controller = AppController(device_service=MockDeviceService())

    # Discover/connect mock device
    devices = controller._device_service.discover()
    if not devices:
        print("No mock device found")
        return 1
    controller.state.device = devices[0]
    controller.state.simulated = True
    controller.state.sampling_rate = 1000

    quality = controller._device_service.connect(
        devices[0],
        sampling_rate=1000,
        reference_channels=controller._ssvep_channels(),
    )
    controller.state.quality = quality
    from core.types import SystemState

    controller._state_machine.transition(SystemState.DEVICE_READY)

    # Create session
    controller.create_session("mock-sub-001", ExperimentMode.CUED_EVALUATION)
    controller._state_machine.transition(SystemState.SESSION_READY)

    # Listen for trials
    controller.trial_added.connect(lambda t: print(f"Trial {t.id}: target={t.target} pred={t.predicted} conf={t.confidence} accepted={t.accepted}"))
    controller.log_message.connect(lambda msg, sev: print(f"[{sev}] {msg}"))

    # Start full session (records EEG, starts stimulus, starts timers)
    controller.start_session()

    # Stop after 12 seconds (shorter because stim is now 1.5s)
    QTimer.singleShot(12000, controller.stop_session)
    QTimer.singleShot(13000, app.quit)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

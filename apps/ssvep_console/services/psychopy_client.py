"""HTTP client to control the independent PsychoPy stimulus process."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, Signal

from core.paths import LOGS_DIR


@dataclass
class StimulusStatus:
    status: str
    message: str
    trial: int
    last_trigger: int
    frame_intervals_ms: List[float]
    n_intervals: int
    mean_frame_interval_ms: float
    std_frame_interval_ms: float
    max_frame_interval_ms: float


class PsychopyClient(QObject):
    state_changed = Signal(str, str)  # old_status, new_status
    frame_report = Signal(list)  # frame_intervals_ms
    trigger_report = Signal(int)  # last_trigger_code

    def __init__(self, port: int = 5003) -> None:
        super().__init__()
        self._port = port
        self._base_url = f"http://127.0.0.1:{port}"
        self._process: Optional[subprocess.Popen] = None
        self._status = "stopped"
        self._poll_timer: Optional[threading.Timer] = None
        self._enabled = True  # can be disabled in mock-only mode

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self._enabled:
            return {"ok": True, "mock": True}
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self._base_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return {"error": str(exc)}

    def _get(self, path: str) -> Dict[str, Any]:
        if not self._enabled:
            return {
                "status": self._status,
                "message": "mock",
                "trial": 0,
                "last_trigger": 0,
                "frame_intervals_ms": [],
                "n_intervals": 0,
                "mean_frame_interval_ms": 0.0,
                "std_frame_interval_ms": 0.0,
                "max_frame_interval_ms": 0.0,
            }
        try:
            with urllib.request.urlopen(f"{self._base_url}{path}", timeout=1.0) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return {"error": str(exc)}

    def configure(self, config: Dict[str, Any]) -> None:
        self._post("/config", config)

    def set_target(self, target_id: int) -> None:
        self._post("/target", {"target_id": target_id})

    def start(self) -> None:
        if not self._enabled:
            self._set_status("running")
            return
        self._ensure_clean_start()
        if self._process is None or self._process.poll() is not None:
            project_root = Path(__file__).resolve().parents[1]
            log_dir = LOGS_DIR
            log_dir.mkdir(parents=True, exist_ok=True)
            stderr_path = log_dir / "stimulus_stderr.log"
            stdout_path = log_dir / "stimulus_stdout.log"
            # Use a new console window so PsychoPy can create its window and errors are visible.
            self._process = subprocess.Popen(
                [sys.executable, "-m", "stimulus.psychopy_stimulus", "--file-trigger"],
                stdout=open(stdout_path, "w", encoding="utf-8"),
                stderr=open(stderr_path, "w", encoding="utf-8"),
                cwd=str(project_root),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            # wait for HTTP server to come up
            for _ in range(30):
                status = self._get("/status")
                if "error" not in status:
                    break
                time.sleep(0.1)
            else:
                self._set_status("error")
                return
        self._post("/control", {"action": "start"})
        self._set_status("starting")
        self._start_polling()

    def _ensure_clean_start(self) -> None:
        """Kill any leftover stimulus process listening on our port."""
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None
        try:
            import urllib.request

            with urllib.request.urlopen(self._base_url + "/status", timeout=0.5):
                pass
            # If something responded, kill all python processes on the port
            self._kill_port_processes()
            time.sleep(0.5)
        except Exception:
            pass

    @staticmethod
    def _kill_port_processes() -> None:
        """Best-effort kill any python process using port 5003."""
        try:
            import subprocess as sp

            # Find the PID listening on port 5003 and kill only that PID
            result = sp.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True,
                text=True,
                check=False,
            )
            for line in result.stdout.splitlines():
                if ":5003" in line and ("LISTENING" in line or "ESTABLISHED" in line):
                    parts = line.rsplit(None, 1)
                    if parts:
                        pid = parts[-1]
                        if pid.isdigit():
                            sp.run(["taskkill", "/F", "/PID", pid], capture_output=True, check=False)
        except Exception:
            pass

    def pause(self) -> None:
        self._post("/control", {"action": "pause"})
        self._set_status("paused")

    def resume(self) -> None:
        self._post("/control", {"action": "resume"})
        self._set_status("running")

    def stop(self) -> None:
        self._post("/control", {"action": "stop"})
        self._set_status("stopped")
        self._stop_polling()

    def emergency_stop(self) -> None:
        self._post("/control", {"action": "stop"})
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None
        self._set_status("stopped")
        self._stop_polling()

    def _set_status(self, new: str) -> None:
        old = self._status
        if old != new:
            self._status = new
            self.state_changed.emit(old, new)

    def _start_polling(self) -> None:
        self._stop_polling()
        self._poll()

    def _poll(self) -> None:
        status = self._get("/status")
        if "status" in status:
            self._set_status(status["status"])
            self.frame_report.emit(status.get("frame_intervals_ms", []))
            self.trigger_report.emit(status.get("last_trigger", 0))
        self._poll_timer = threading.Timer(0.5, self._poll)
        self._poll_timer.daemon = True
        self._poll_timer.start()

    def _stop_polling(self) -> None:
        if self._poll_timer:
            self._poll_timer.cancel()
            self._poll_timer = None

    def current_status(self) -> StimulusStatus:
        s = self._get("/status")
        return StimulusStatus(
            status=s.get("status", self._status),
            message=s.get("message", ""),
            trial=s.get("trial", 0),
            last_trigger=s.get("last_trigger", 0),
            frame_intervals_ms=s.get("frame_intervals_ms", []),
            n_intervals=s.get("n_intervals", 0),
            mean_frame_interval_ms=s.get("mean_frame_interval_ms", 0.0),
            std_frame_interval_ms=s.get("std_frame_interval_ms", 0.0),
            max_frame_interval_ms=s.get("max_frame_interval_ms", 0.0),
        )

"""HTTP/WebSocket client to talk to the real Python backend.

If USE_BACKEND is False or the backend is unreachable, operations fall back to
the local Mock services for development and UI testing.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import httpx
from PySide6.QtCore import QObject, QThread, Signal


@dataclass
class BackendState:
    system_state: str
    mode: str
    spelled_text: str
    metrics: Dict[str, Any]
    quality: Dict[str, Any]
    waveform: Optional[Dict[str, Any]]


class WebSocketThread(QThread):
    state_update = Signal(dict)
    waveform_update = Signal(dict)
    quality_update = Signal(dict)
    disconnected = Signal()

    def __init__(self, url: str = "ws://127.0.0.1:5001/ws/v1/live") -> None:
        super().__init__()
        self._url = url
        self._running = True

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        while self._running:
            try:
                import websockets

                async def _listen():
                    async with websockets.connect(self._url) as ws:
                        while self._running:
                            msg = await ws.recv()
                            data = json.loads(msg)
                            self.state_update.emit(data.get("payload", {}))
                            if "waveform" in data.get("payload", {}):
                                self.waveform_update.emit(data["payload"]["waveform"])
                            if "quality" in data.get("payload", {}):
                                self.quality_update.emit(data["payload"]["quality"])

                asyncio = __import__("asyncio")
                asyncio.run(_listen())
            except Exception:
                self.disconnected.emit()
                time.sleep(2)


class BackendClient(QObject):
    state_changed = Signal(str, str)
    device_changed = Signal(dict)
    quality_changed = Signal(dict)
    waveform_packet = Signal(dict)
    session_changed = Signal(dict)

    def __init__(self, base_url: str = "http://127.0.0.1:5001") -> None:
        super().__init__()
        self._base = base_url
        self._client = httpx.Client(timeout=2.0)
        self._ws_thread: Optional[WebSocketThread] = None
        self._use_backend = True

    def set_enabled(self, enabled: bool) -> None:
        self._use_backend = enabled

    @property
    def enabled(self) -> bool:
        return self._use_backend

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self._use_backend:
            return {"ok": True, "mock": True}
        try:
            resp = self._client.post(f"{self._base}{path}", json=payload)
            return resp.json()
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _get(self, path: str) -> Dict[str, Any]:
        if not self._use_backend:
            return {"ok": True, "mock": True}
        try:
            resp = self._client.get(f"{self._base}{path}")
            return resp.json()
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def health(self) -> bool:
        try:
            return self._get("/api/v1/health").get("ok", False)
        except Exception:
            return False

    def start_live(self) -> None:
        if not self._use_backend:
            return
        self._ws_thread = WebSocketThread(self._base.replace("http", "ws") + "/ws/v1/live")
        self._ws_thread.state_update.connect(self._on_state_update)
        self._ws_thread.waveform_update.connect(self.waveform_packet.emit)
        self._ws_thread.quality_update.connect(self.quality_changed.emit)
        self._ws_thread.start()

    def stop_live(self) -> None:
        if self._ws_thread:
            self._ws_thread.stop()
            self._ws_thread.wait(2000)
            self._ws_thread = None

    def _on_state_update(self, payload: Dict[str, Any]) -> None:
        system_state = payload.get("system_state", "IDLE")
        if system_state != getattr(self, "_last_state", None):
            old = getattr(self, "_last_state", "IDLE")
            self._last_state = system_state
            self.state_changed.emit(old, system_state)
        self.session_changed.emit(payload)

    def discover_devices(self) -> List[Dict[str, Any]]:
        resp = self._get("/api/v1/devices")
        return resp.get("data", {}).get("devices", [])

    def connect_device(self, device_id: str) -> Dict[str, Any]:
        return self._post(f"/api/v1/devices/{device_id}/connect", {})

    def disconnect_device(self) -> Dict[str, Any]:
        return self._post("/api/v1/devices/mock/disconnect", {})

    def create_session(self, config: Dict[str, Any]) -> str:
        resp = self._post("/api/v1/sessions", config)
        return resp.get("data", {}).get("session_id", "")

    def control_session(self, session_id: str, action: str, command_id: str = "") -> Dict[str, Any]:
        return self._post(
            f"/api/v1/sessions/{session_id}/{action}",
            {"command_id": command_id or f"cmd_{time.time()}"},
        )

    def get_session(self, session_id: str) -> Dict[str, Any]:
        return self._get(f"/api/v1/sessions/{session_id}")

    def get_mapping(self, session_id: str) -> List[Dict[str, Any]]:
        resp = self._get(f"/api/v1/sessions/{session_id}/mapping")
        return resp.get("data", {}).get("mapping", [])

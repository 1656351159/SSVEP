"""FastAPI backend for the SSVEP PyQt console.

Run:
    python -m uvicorn backend.main:app --host 127.0.0.1 --port 5001
"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Dict, List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.models import (
    APIResponse,
    ControlCommand,
    DeviceCapabilities,
    SessionConfig,
)
from backend.services import BackendApp

app = FastAPI(title="SSVEP Backend", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_backend = BackendApp()


def _ok(data: Dict[str, Any] = {}) -> APIResponse:
    return APIResponse(ok=True, data=data, request_id=f"req_{uuid.uuid4().hex[:12]}")


def _err(message: str) -> APIResponse:
    return APIResponse(ok=False, data={"error": message}, request_id=f"req_{uuid.uuid4().hex[:12]}")


@app.get("/api/v1/health")
def health() -> APIResponse:
    return _ok({"status": "ready", "backend_version": "0.1.0"})


@app.get("/api/v1/devices")
def list_devices() -> APIResponse:
    devices = _backend.devices.discover()
    return _ok({"devices": [d.model_dump() for d in devices]})


@app.post("/api/v1/devices/{device_id}/connect")
def connect_device(device_id: str) -> APIResponse:
    caps = [d for d in _backend.devices.discover() if d.device_id == device_id]
    if not caps:
        return _err("device not found")
    quality = _backend.devices.connect(caps[0])
    return _ok({"quality": quality.model_dump(), "capabilities": caps[0].model_dump()})


@app.post("/api/v1/devices/{device_id}/disconnect")
def disconnect_device(device_id: str) -> APIResponse:
    _backend.devices.disconnect()
    return _ok({})


@app.post("/api/v1/sessions")
def create_session(cfg: SessionConfig) -> APIResponse:
    session_id = _backend.sessions.create(cfg)
    return _ok({"session_id": session_id, "state": _backend.sessions.get_state().model_dump()})


@app.post("/api/v1/sessions/{session_id}/start")
def start_session(session_id: str, cmd: ControlCommand) -> APIResponse:
    _backend.sessions.control("start")
    return _ok({"state": _backend.sessions.get_state().model_dump()})


@app.post("/api/v1/sessions/{session_id}/pause")
def pause_session(session_id: str, cmd: ControlCommand) -> APIResponse:
    _backend.sessions.control("pause")
    return _ok({"state": _backend.sessions.get_state().model_dump()})


@app.post("/api/v1/sessions/{session_id}/resume")
def resume_session(session_id: str, cmd: ControlCommand) -> APIResponse:
    _backend.sessions.control("resume")
    return _ok({"state": _backend.sessions.get_state().model_dump()})


@app.post("/api/v1/sessions/{session_id}/stop")
def stop_session(session_id: str, cmd: ControlCommand) -> APIResponse:
    _backend.sessions.control("stop")
    return _ok({"state": _backend.sessions.get_state().model_dump()})


@app.post("/api/v1/sessions/{session_id}/abort")
def abort_session(session_id: str, cmd: ControlCommand) -> APIResponse:
    _backend.sessions.control("abort")
    return _ok({"state": _backend.sessions.get_state().model_dump()})


@app.get("/api/v1/sessions/{session_id}")
def get_session(session_id: str) -> APIResponse:
    return _ok({"state": _backend.sessions.get_state().model_dump()})


@app.get("/api/v1/sessions/{session_id}/mapping")
def get_mapping(session_id: str) -> APIResponse:
    mapping = _backend.sessions.get_stimulus_mapping()
    return _ok({"mapping": [m.model_dump() for m in mapping]})


@app.websocket("/ws/v1/live")
async def live_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    display_channels = ["PZ", "POZ", "OZ"]
    try:
        while True:
            state = _backend.sessions.get_state()
            quality = _backend.devices.tick_quality()
            packet = _backend.waveforms.next_packet(display_channels)
            await websocket.send_json(
                {
                    "v": 1,
                    "type": "state.update",
                    "session_id": state.session_id,
                    "payload": {
                        "system_state": state.system_state,
                        "mode": state.mode,
                        "spelled_text": state.spelled_text,
                        "metrics": state.metrics,
                        "quality": quality.model_dump(),
                        "waveform": packet.model_dump(),
                    },
                }
            )
            await asyncio.sleep(0.1)
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=5001)

"""Independent PsychoPy SSVEP stimulus process.

Run directly:
    python stimulus/psychopy_stimulus.py

HTTP control endpoints (default port 5003):
    POST /control {"action": "start"|"pause"|"resume"|"stop"}
    POST /config  {
        "freqs": [...], "phases": [...], "symbols": "ABC...",
        "rows": 5, "columns": 6,
        "stim_time": 2.0, "cue_time": 0.5, "rest_time": 0.5,
        "feedback_time": 0.5, "inter_trial_time": 0.5,
        "target_id": 0, "mode": "cued"|"free",
        "screen": 0, "fullscreen": true
    }
    GET  /status

The stimulus window runs in the main thread (required by PsychoPy). HTTP
requests are handled in a background thread and update a thread-safe state
object consumed by the rendering loop.
"""

from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from psychopy import core, event, logging, visual

# Import MetaBCI helper if available; otherwise fall back to local copy.
try:
    from metabci.brainstim.paradigm import sinusoidal_sample
except Exception:  # pragma: no cover
    def sinusoidal_sample(freqs, phases, srate, frames, stim_color):
        t = np.linspace(0, (frames - 1) / srate, frames)
        color = np.zeros((frames, len(freqs), 3))
        for ne, (freq, phase) in enumerate(zip(freqs, phases)):
            sinw = np.sin(2 * math.pi * freq * t + math.pi * phase) + 1
            color[:, ne, :] = np.vstack(
                (sinw * stim_color[0], sinw * stim_color[1], sinw * stim_color[2])
            ).T
        return color


# ---------------------------------------------------------------------------
# Trigger adapter interface
# ---------------------------------------------------------------------------


class TriggerAdapter:
    def send(self, code: int) -> None:
        raise NotImplementedError


class NoopTriggerAdapter(TriggerAdapter):
    def send(self, code: int) -> None:
        pass


class FileTriggerAdapter(TriggerAdapter):
    """Writes trigger events to a file for development/debugging."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._lock = threading.Lock()

    def send(self, code: int) -> None:
        with self._lock:
            with self._path.open("a", encoding="utf-8") as f:
                f.write(f"{time.time():.6f},{code}\n")


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


@dataclass
class StimulusState:
    action: str = "stop"  # start | pause | resume | stop
    config: Dict[str, Any] = field(default_factory=dict)
    status: str = "stopped"  # stopped | running | paused | finished | error
    message: str = ""
    frame_intervals: List[float] = field(default_factory=list)
    last_trigger: int = 0
    trial: int = 0

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def set_action(self, action: str) -> None:
        with self._lock:
            self.action = action

    def get_action(self) -> str:
        with self._lock:
            return self.action

    def set_config(self, config: Dict[str, Any]) -> None:
        with self._lock:
            self.config = config

    def get_config(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self.config)

    def set_target_id(self, target_id: int) -> None:
        with self._lock:
            self.config["target_id"] = int(target_id)

    def set_status(self, status: str, message: str = "") -> None:
        with self._lock:
            self.status = status
            self.message = message

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            intervals = self.frame_intervals[-100:]
            # Guard against invalid values that can appear after window close
            clean_intervals = [v for v in intervals if 0 < v < 100]
            if clean_intervals:
                mean_interval = float(sum(clean_intervals) / len(clean_intervals))
                std_interval = float(np.std(clean_intervals) * 1000)
                max_interval = float(np.max(clean_intervals) * 1000)
            else:
                mean_interval = 0.0
                std_interval = 0.0
                max_interval = 0.0
            return {
                "status": self.status,
                "message": self.message,
                "trial": self.trial,
                "last_trigger": self.last_trigger,
                "frame_intervals_ms": clean_intervals,
                "n_intervals": len(clean_intervals),
                "sum_intervals_ms": float(sum(clean_intervals)),
                "mean_frame_interval_ms": mean_interval,
                "std_frame_interval_ms": std_interval,
                "max_frame_interval_ms": max_interval,
            }

    def record_frame_interval(self, interval_ms: float) -> None:
        with self._lock:
            self.frame_intervals.append(interval_ms)
            if len(self.frame_intervals) > 1000:
                self.frame_intervals = self.frame_intervals[-1000:]

    def set_frame_intervals(self, intervals: List[float]) -> None:
        with self._lock:
            clean = [v for v in intervals if 0 < v < 100]
            self.frame_intervals = clean[-1000:]

    def record_trigger(self, code: int, trial: int) -> None:
        with self._lock:
            self.last_trigger = code
            self.trial = trial

    def reset(self) -> None:
        with self._lock:
            self.frame_intervals.clear()
            self.last_trigger = 0
            self.trial = 0
            self.status = "stopped"
            self.message = ""


STATE = StimulusState()


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_json(self, data: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/status":
            self._send_json(STATE.get_status())
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json({"error": "invalid json"}, 400)
            return

        if self.path == "/control":
            action = payload.get("action")
            if action in {"start", "pause", "resume", "stop"}:
                STATE.set_action(action)
                self._send_json({"ok": True, "action": action})
            else:
                self._send_json({"error": f"unknown action {action}"}, 400)
        elif self.path == "/config":
            STATE.set_config(payload)
            self._send_json({"ok": True})
        elif self.path == "/target":
            STATE.set_target_id(payload.get("target_id", 0))
            self._send_json({"ok": True})
        else:
            self._send_json({"error": "not found"}, 404)


def start_http_server(port: int = 5003) -> None:
    server = HTTPServer(("127.0.0.1", port), RequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()


# ---------------------------------------------------------------------------
# Configuration and layout
# ---------------------------------------------------------------------------


def build_config(raw: Dict[str, Any]) -> Dict[str, Any]:
    items = raw.get("items", [])
    symbols = raw.get("symbols", "")
    if not items and symbols:
        items = [{"symbol": s, "display_text": s} for s in symbols]
    if not items:
        symbols = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        items = [{"symbol": s, "display_text": s} for s in symbols]
    n_elements = len(items)
    rows = int(raw.get("rows", 5))
    columns = int(raw.get("columns", 6))
    stim_time = float(raw.get("stim_time", 2.0))
    cue_time = float(raw.get("cue_time", 0.5))
    rest_time = float(raw.get("rest_time", 0.5))
    feedback_time = float(raw.get("feedback_time", 0.5))
    inter_trial_time = float(raw.get("inter_trial_time", 0.5))
    freqs = raw.get("freqs", [])
    phases = raw.get("phases", [])
    if len(freqs) < n_elements:
        freqs = list(np.linspace(8.0, 15.8, n_elements))
        phases = [0.0] * n_elements
    freqs = freqs[:n_elements]
    phases = phases[:n_elements]

    return {
        "items": items,
        "symbols": "".join(i.get("symbol", "") for i in items),
        "labels": raw.get("labels", [item.get("symbol", "") for item in items]),
        "output_text": raw.get("output_text", ""),
        "n_elements": n_elements,
        "rows": rows,
        "columns": columns,
        "stim_time": stim_time,
        "cue_time": cue_time,
        "rest_time": rest_time,
        "feedback_time": feedback_time,
        "inter_trial_time": inter_trial_time,
        "freqs": freqs,
        "phases": phases,
        "target_id": int(raw.get("target_id", 0)),
        "mode": raw.get("mode", "cued"),
        "screen": int(raw.get("screen", 0)),
        "fullscreen": bool(raw.get("fullscreen", True)),
        "stim_color": raw.get("stim_color", [1, 1, 1]),
        "bg_color": raw.get("bg_color", [-1, -1, -1]),
    }


def compute_layout(
    win_size: np.ndarray, rows: int, columns: int, n_elements: int
) -> tuple:
    """Compute a row-major grid with reserved space for output and labels.

    All dimensions are relative to the actual PsychoPy window.  The returned
    ``stim_length`` is deliberately smaller than a grid cell so the image,
    cue and static label cannot overlap neighbouring targets.
    """
    if rows <= 0 or columns <= 0 or n_elements <= 0:
        raise ValueError("rows, columns and n_elements must be positive")
    if n_elements > rows * columns:
        raise ValueError("grid is too small for all stimulus elements")

    width, height = map(float, win_size)
    side_margin = width * 0.06
    grid_top = height * 0.32
    grid_bottom = -height * 0.45
    usable_width = width - 2 * side_margin
    usable_height = grid_top - grid_bottom
    cell_w = usable_width / columns
    cell_h = usable_height / rows
    # A cell also contains a label below and a cue above the image.
    stim_length = min(cell_w * 0.68, cell_h * 0.58)

    stim_pos = np.zeros((n_elements, 2))
    for idx in range(n_elements):
        row, column = divmod(idx, columns)
        stim_pos[idx] = (
            -width / 2 + side_margin + (column + 0.5) * cell_w,
            grid_top - (row + 0.45) * cell_h,
        )
    sizes = np.full((n_elements, 2), stim_length)
    return stim_pos, sizes, stim_length


def compute_output_box_position(win_size: np.ndarray) -> tuple:
    """Return center and size for the top output box."""
    cx = 0.0
    cy = win_size[1] * 0.42
    width = win_size[0] * 0.7
    height = win_size[1] * 0.10
    return (cx, cy), (width, height)


def compute_output_text_position(win_size: np.ndarray) -> tuple:
    """Return position for the output text inside the box."""
    return (0.0, win_size[1] * 0.42)


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------


def _send_trigger(trigger: TriggerAdapter, code: int, trial: int) -> None:
    try:
        trigger.send(code)
        STATE.record_trigger(code, trial)
    except Exception as exc:
        STATE.set_status("error", f"trigger failed: {exc}")


def _handle_events(win: visual.Window) -> bool:
    keys = event.getKeys(["escape", "q"])
    if "escape" in keys or "q" in keys:
        STATE.set_action("stop")
        return True
    return False


def _maybe_record_frame(win: visual.Window) -> None:
    if win.frameIntervals:
        interval_ms = win.frameIntervals[-1] * 1000
        STATE.record_frame_interval(interval_ms)
        win.frameIntervals.clear()


def _draw_static(win: visual.Window, stimuli: List[visual.BaseVisualStim]) -> None:
    for stim in stimuli:
        stim.setOpacity(1.0)
        stim.setColor([1, 1, 1])
        stim.draw()
    win.flip()


def _wait_seconds(
    win: visual.Window,
    stimuli: List[visual.BaseVisualStim],
    seconds: float,
) -> bool:
    """Draw static speller for a fixed duration. Returns True if user requested stop."""
    t0 = core.getTime()
    while core.getTime() - t0 < seconds:
        for stim in stimuli:
            stim.setOpacity(1.0)
            stim.setColor([1, 1, 1])
            stim.draw()
        win.flip()
        if _handle_events(win):
            return True
        _maybe_record_frame(win)
        if STATE.get_action() in {"stop", "pause"}:
            return True
    return False


# ---------------------------------------------------------------------------
# Main SSVEP render loop
# ---------------------------------------------------------------------------


def render_ssvep(config: Dict[str, Any], trigger: TriggerAdapter) -> None:
    screen = config["screen"]
    fullscreen = config["fullscreen"]
    win = visual.Window(
        fullscr=fullscreen,
        screen=screen,
        color=config["bg_color"],
        colorSpace="rgb",
        units="pix",
        allowGUI=False,
        waitBlanking=True,
    )
    win.recordFrameIntervals = True

    actual_frame_rate = win.getActualFrameRate()
    if actual_frame_rate is None or actual_frame_rate < 30:
        actual_frame_rate = 60.0
    win.refreshThreshold = 1 / actual_frame_rate + 0.001

    win_size = np.array(win.size)
    stim_pos, stim_sizes, stim_width = compute_layout(
        win_size, config["rows"], config["columns"], config["n_elements"]
    )

    # Labels displayed directly below each flickering stimulus (static, no flicker)
    labels = config.get("labels", [])
    if len(labels) < config["n_elements"]:
        labels = [item.get("symbol", "") for item in config.get("items", [])]
    label_pos = stim_pos.copy()
    label_pos[:, 1] -= stim_width * 0.75
    label_stimuli = []
    for idx, (label, pos) in enumerate(zip(labels, label_pos)):
        txt = visual.TextStim(
            win=win,
            text=str(label),
            font="Arial",
            pos=pos,
            color=[0.9, 0.9, 0.9],
            units="pix",
            height=stim_width * 0.22,
            bold=True,
            name=f"label_{label}",
        )
        label_stimuli.append(txt)

    # Top output box: shows the decoded result/spelled text
    (box_cx, box_cy), (box_w, box_h) = compute_output_box_position(win_size)
    output_box = visual.Rect(
        win=win,
        pos=(box_cx, box_cy),
        size=(box_w, box_h),
        fillColor=[-0.2, -0.2, -0.2],
        lineColor=[0.5, 0.5, 0.5],
        lineWidth=2,
        units="pix",
    )
    output_text = visual.TextStim(
        win=win,
        text=config.get("output_text", ""),
        font="Arial",
        pos=compute_output_text_position(win_size),
        color=[0.2, 1.0, 0.4],
        units="pix",
        height=stim_width * 0.28,
        bold=True,
        name="output_text",
        wrapWidth=box_w * 0.95,
    )

    # Build per-target flicker stimuli (image or text).  Each stimulus will
    # modulate in opacity/brightness according to its own SSVEP frequency.
    stimuli = []
    for item, pos in zip(config.get("items", []), stim_pos):
        image_path = item.get("image_path")
        display_text = item.get("display_text", item.get("symbol", "?"))
        if image_path:
            from pathlib import Path

            stim = visual.ImageStim(
                win=win,
                image=Path(image_path),
                pos=pos,
                size=stim_width * 0.8,
                units="pix",
                name=item.get("symbol", ""),
                colorSpace="rgb",
            )
        else:
            stim = visual.TextStim(
                win=win,
                text=display_text,
                font="Arial",
                pos=pos,
                color=[1, 1, 1],
                units="pix",
                height=stim_width / 2,
                bold=True,
                name=item.get("symbol", ""),
                colorSpace="rgb",
            )
        stimuli.append(stim)

    stim_frames = int(round(config["stim_time"] * actual_frame_rate))
    freqs = np.asarray(config["freqs"], dtype=np.float64)
    phases = np.asarray(config["phases"], dtype=np.float64)
    # Baseline stimulus color (white).  We will modulate opacity/brightness per target.
    stim_color = np.asarray(config.get("stim_color", [1, 1, 1]), dtype=np.float64)

    cue_symbol = "▼"
    cue_stim = visual.TextStim(
        win=win,
        text=cue_symbol,
        font="Arial",
        color=[1.0, -1.0, -1.0],
        units="pix",
        height=stim_width * 0.6,
        bold=True,
        autoLog=False,
    )

    symbols = config["symbols"]
    mode = config["mode"]
    current_target = int(config.get("target_id", 0))
    if current_target < 0 or current_target >= config["n_elements"]:
        current_target = 0

    # Local frame interval bookkeeping for this run only
    frame_intervals: List[float] = []
    last_flip_time: Optional[float] = None

    def record_interval():
        nonlocal last_flip_time
        now = core.getTime()
        if last_flip_time is not None:
            interval_ms = (now - last_flip_time) * 1000
            if 0 < interval_ms < 100:
                frame_intervals.append(interval_ms)
        last_flip_time = now

    def _draw_frame(stimuli_list, with_output: bool = True) -> None:
        output_box.draw()
        output_text.draw()
        for stim in stimuli_list:
            stim.draw()
        for lbl in label_stimuli:
            lbl.draw()

    def _draw_static() -> None:
        for stim in stimuli:
            stim.setOpacity(1.0)
            stim.setColor([1, 1, 1])
        _draw_frame(stimuli)

    STATE.set_status("running", f"刷新率 {actual_frame_rate:.2f} Hz")

    trial = 0
    while STATE.get_action() != "stop":
        if STATE.get_action() == "pause":
            STATE.set_status("paused", "刺激已暂停")
            core.wait(0.05)
            continue

        trial += 1

        # Update output text if controller changed it
        cfg = STATE.get_config()
        new_output = cfg.get("output_text", "")
        if new_output != output_text.text:
            output_text.setText(new_output)

        # Determine target for this trial (refresh config each trial)
        fixed_target = int(cfg.get("target_id", current_target))
        mode = cfg.get("mode", config["mode"])
        if mode == "cued":
            current_target = fixed_target
            if current_target < 0 or current_target >= config["n_elements"]:
                current_target = 0
        else:
            current_target = 0

        STATE.set_status("running", f"trial {trial} target {current_target}")

        # Cue phase
        if mode == "cued":
            cue_pos = stim_pos[current_target] + np.array([0, stim_width / 2])
            cue_stim.setPos(cue_pos)
            t0 = core.getTime()
            while core.getTime() - t0 < config["cue_time"]:
                _draw_static()
                cue_stim.draw()
                win.flip()
                if _handle_events(win):
                    break
                record_interval()
                if STATE.get_action() in {"stop", "pause"}:
                    break
        if STATE.get_action() in {"stop", "pause"}:
            break

        # Rest phase
        t0 = core.getTime()
        while core.getTime() - t0 < config["rest_time"]:
            _draw_static()
            win.flip()
            if _handle_events(win):
                break
            record_interval()
            if STATE.get_action() in {"stop", "pause"}:
                break
        if STATE.get_action() in {"stop", "pause"}:
            break

        # Stimulation phase: each target flickers at its own frequency/phase.
        # The stimulus content (face/icon/text) remains visible; only its
        # brightness/opacity modulates sinusoidally.
        trigger_code = current_target + 1 if mode == "cued" else 30
        first_frame = True
        t0_stim = core.getTime()
        for frame_idx in range(stim_frames):
            if _handle_events(win):
                break
            t = frame_idx / actual_frame_rate
            for idx, stim in enumerate(stimuli):
                # Sinusoidal luminance modulation, range 0.2..1.0 to keep face visible
                modulation = 0.5 + 0.5 * np.sin(2 * math.pi * freqs[idx] * t + math.pi * phases[idx])
                opacity = 0.2 + 0.8 * modulation
                stim.setOpacity(float(opacity))
                # Also scale color slightly for stronger flicker
                color = stim_color * (0.4 + 0.6 * modulation)
                stim.setColor([float(c) for c in color])
            _draw_frame(stimuli)
            if first_frame:
                win.callOnFlip(lambda c=trigger_code, t=trial: _send_trigger(trigger, c, t))
                first_frame = False
            win.flip()
            record_interval()
            if STATE.get_action() in {"stop", "pause"}:
                break
        if STATE.get_action() == "stop":
            break

        # Feedback phase
        t0 = core.getTime()
        while core.getTime() - t0 < config["feedback_time"]:
            _draw_static()
            win.flip()
            if _handle_events(win):
                break
            record_interval()
            if STATE.get_action() in {"stop", "pause"}:
                break
        if STATE.get_action() in {"stop", "pause"}:
            break

        # Inter-trial interval
        t0 = core.getTime()
        while core.getTime() - t0 < config["inter_trial_time"]:
            _draw_static()
            win.flip()
            if _handle_events(win):
                break
            record_interval()
            if STATE.get_action() in {"stop", "pause"}:
                break
        if STATE.get_action() in {"stop", "pause"}:
            break

    STATE.set_frame_intervals(frame_intervals)
    win.close()
    # Do not call core.quit() here; let the outer loop handle process lifecycle.


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    logging.console.setLevel(logging.WARNING)
    start_http_server(port=5003)

    trigger: TriggerAdapter = NoopTriggerAdapter()
    if __import__("sys").argv[1:2] == ["--file-trigger"]:
        trigger = FileTriggerAdapter("stimulus/triggers.csv")

    STATE.set_status("stopped", "等待控制命令")

    while True:
        action = STATE.get_action()
        if action == "start":
            raw_cfg = STATE.get_config()
            cfg = build_config(raw_cfg)
            STATE.reset()
            # Preserve target_id/mode across reset so first trial uses configured target
            initial_target = raw_cfg.get("target_id", cfg["target_id"])
            STATE.set_target_id(initial_target)
            STATE.set_config({**cfg, "target_id": initial_target})
            STATE.set_status("running", "初始化刺激窗口")
            try:
                render_ssvep(cfg, trigger)
            except Exception as exc:
                import traceback

                STATE.set_status("error", f"{exc}\n{traceback.format_exc()}")
                try:
                    core.wait(0.5)
                except Exception:
                    pass
            STATE.set_action("stop")
            STATE.set_status("stopped", "刺激已停止")
        elif action == "stop":
            STATE.set_status("stopped", "刺激已停止")
            try:
                core.wait(0.1)
            except Exception:
                pass
        else:
            try:
                core.wait(0.05)
            except Exception:
                pass


if __name__ == "__main__":
    main()

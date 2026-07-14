"""PsychoPy stimulus and real-prediction display for the online SSVEP loop."""

from __future__ import annotations

import math
import queue
import random
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np

from .config import (
    POSITIVE_ASSET_DIR,
    POSITIVE_IMAGE_ORDER,
    TARGET_FREQUENCIES,
    TARGET_LABELS,
    TARGET_PHASES_PI,
    OnlineConfig,
)
from .protocol import START_CODE, STOP_CODE, stimulus_event


class UserQuit(Exception):
    """Raised internally when ESC or Q is pressed."""


class StimulusApplication:
    def __init__(self, config: OnlineConfig, event_queue, result_queue):
        from psychopy import core, event, logging, visual

        logging.console.setLevel(logging.ERROR)
        self.core = core
        self.event = event
        self.visual = visual
        self.config = config
        self.event_queue = event_queue
        self.result_queue = result_queue
        self.seq = 0
        self.active_trial: dict[str, Any] | None = None
        self.recent_results: deque[dict[str, Any]] = deque(maxlen=10)
        self.prediction_count = 0
        self.errors: deque[str] = deque(maxlen=2)

        size = None if config.fullscreen else (config.window_width, config.window_height)
        self.win = visual.Window(
            size=size,
            fullscr=config.fullscreen,
            screen=config.screen,
            units="height",
            color=(-0.92, -0.92, -0.92),
            colorSpace="rgb",
            waitBlanking=True,
            allowGUI=not config.fullscreen,
        )
        measured = self.win.getActualFrameRate(nIdentical=20, nMaxFrames=120, nWarmUpFrames=20)
        self.frame_rate = float(measured or 60.0)
        self.win.recordFrameIntervals = False
        self.stimulus_frame_intervals: list[float] = []

        self.positions = tuple(
            (x, y)
            for y in (0.17, -0.09, -0.35)
            for x in (-0.62, -0.21, 0.21, 0.62)
        )
        self.images = []
        self.labels = []
        for index, (stem, position) in enumerate(zip(POSITIVE_IMAGE_ORDER, self.positions)):
            path = POSITIVE_ASSET_DIR / f"{stem}.png"
            if not path.exists():
                raise FileNotFoundError(f"Missing positive stimulus image: {path}")
            self.images.append(visual.ImageStim(self.win, image=str(path), pos=position, size=(0.20, 0.20)))
            self.labels.append(
                visual.TextStim(
                    self.win,
                    text=f"{TARGET_LABELS[index]}  {TARGET_FREQUENCIES[index]:g} Hz",
                    pos=(position[0], position[1] - 0.116),
                    height=0.021,
                    color="white",
                )
            )
        self.header_box = visual.Rect(
            self.win, width=1.70, height=0.17, pos=(0, 0.405), fillColor=(-0.72, -0.72, -0.72),
            lineColor=(0.1, 0.8, 0.95), lineWidth=2,
        )
        self.title = visual.TextStim(
            self.win,
            text="EEGO + MetaBCI 真实在线识别 | 等待第一条结果",
            pos=(0, 0.465),
            height=0.026,
            bold=True,
            color=(0.3, 1.0, 0.55),
        )
        self.result_columns = (
            visual.TextStim(self.win, text="", pos=(-0.80, 0.43), height=0.019, color="white", alignText="left", anchorHoriz="left", anchorVert="top"),
            visual.TextStim(self.win, text="", pos=(0.03, 0.43), height=0.019, color="white", alignText="left", anchorHoriz="left", anchorVert="top"),
        )
        self.arrow = visual.TextStim(self.win, text="▼", height=0.055, color="red", bold=True)
        self.status = visual.TextStim(self.win, text="", pos=(0, -0.49), height=0.020, color=(1.0, 0.8, 0.1))

    def _poll_results(self) -> None:
        while True:
            try:
                message = self.result_queue.get_nowait()
            except queue.Empty:
                break
            kind = message.get("type")
            if kind == "PREDICTION":
                self.recent_results.append(message)
                self.prediction_count += 1
            elif kind in {"ERROR", "INVALID"}:
                self.errors.append(str(message.get("message") or message.get("reason") or kind))

    def _check_quit(self) -> None:
        if any(key in {"escape", "q"} for key in self.event.getKeys(keyList=["escape", "q"])):
            raise UserQuit

    def _draw_header(self) -> None:
        self._poll_results()
        self.header_box.draw()
        if self.recent_results:
            latest = self.recent_results[-1]
            correct = "正确" if latest["correct"] else "错误"
            self.title.text = (
                f"实际识别：{latest['predicted_label']} / {latest['predicted_frequency_hz']:g} Hz"
                f"　目标：{latest['target_label']}　{correct}　来源：{latest['source']}"
            )
        self.title.draw()
        rows = []
        for item in self.recent_results:
            mark = "✓" if item["correct"] else "✗"
            rows.append(
                f"#{item['trial_id']:03d} 目标{item['target_label']} → {item['predicted_label']} "
                f"{mark}  conf={item['confidence']:.2f}"
            )
        self.result_columns[0].text = "\n".join(rows[:5])
        self.result_columns[1].text = "\n".join(rows[5:10])
        self.result_columns[0].draw()
        self.result_columns[1].draw()
        if self.errors:
            self.status.text = self.errors[-1]
            self.status.draw()

    def _draw_targets(self, elapsed: float | None = None) -> None:
        for index, image in enumerate(self.images):
            if elapsed is None:
                image.opacity = 0.78
            else:
                phase = math.pi * TARGET_PHASES_PI[index]
                image.opacity = 0.05 + 0.95 * (0.5 + 0.5 * math.sin(
                    2.0 * math.pi * TARGET_FREQUENCIES[index] * elapsed + phase
                ))
            image.draw()
            self.labels[index].draw()

    def _draw_scene(self, elapsed: float | None = None, cue_index: int | None = None) -> None:
        self._draw_header()
        self._draw_targets(elapsed)
        if cue_index is not None:
            x, y = self.positions[cue_index]
            self.arrow.pos = (x, y + 0.125)
            self.arrow.draw()

    def _next_event(self, trial_id: int, code: int, target_index: int) -> None:
        self.seq += 1
        message_seq = self.seq

        def publish() -> None:
            self.event_queue.put(
                stimulus_event(
                    seq=message_seq,
                    trial_id=trial_id,
                    code=code,
                    target_index=target_index,
                    target_label=TARGET_LABELS[target_index],
                    frequency_hz=TARGET_FREQUENCIES[target_index],
                    phase_pi=TARGET_PHASES_PI[target_index],
                )
            )

        self.win.callOnFlip(publish)

    def _timed_static(self, seconds: float, cue_index: int | None = None) -> None:
        clock = self.core.Clock()
        while clock.getTime() < seconds:
            self._check_quit()
            self._draw_scene(cue_index=cue_index)
            self.win.flip()

    def _stop_active_trial_on_flip(self) -> None:
        if self.active_trial is None:
            return
        trial_id = int(self.active_trial["trial_id"])
        target_index = int(self.active_trial["target_index"])
        self._draw_scene()
        self._next_event(trial_id, STOP_CODE, target_index)
        self.win.flip()
        if self.win.recordFrameIntervals:
            self.win.recordFrameIntervals = False
            self.stimulus_frame_intervals.extend(float(value) for value in self.win.frameIntervals)
        self.active_trial = None

    def run(self) -> dict[str, Any]:
        trial_id = 0
        order = list(range(12))
        try:
            while self.config.max_trials <= 0 or trial_id < self.config.max_trials:
                if not order:
                    order = list(range(12))
                random.shuffle(order)
                target_index = order.pop()
                trial_id += 1

                self._timed_static(self.config.cue_seconds, cue_index=target_index)
                self.active_trial = {"trial_id": trial_id, "target_index": target_index}
                stim_clock = self.core.Clock()
                self.win.frameIntervals = []
                self.win.recordFrameIntervals = True
                self._draw_scene(elapsed=0.0)
                self._next_event(trial_id, START_CODE, target_index)
                self.win.callOnFlip(stim_clock.reset)
                self.win.flip()
                while stim_clock.getTime() < self.config.stimulus_seconds:
                    self._check_quit()
                    self._draw_scene(elapsed=stim_clock.getTime())
                    self.win.flip()

                self._stop_active_trial_on_flip()
                self._timed_static(self.config.feedback_seconds)
                self._timed_static(self.config.inter_trial_seconds)
        except (UserQuit, KeyboardInterrupt):
            self._stop_active_trial_on_flip()
        finally:
            if self.active_trial is not None:
                try:
                    self._stop_active_trial_on_flip()
                except Exception:
                    pass
            intervals = np.asarray(self.stimulus_frame_intervals, dtype=np.float64)
            report = {
                "measured_frame_rate_hz": self.frame_rate,
                "recorded_frames": int(intervals.size),
                "mean_frame_interval_ms": float(intervals.mean() * 1000.0) if intervals.size else None,
                "max_frame_interval_ms": float(intervals.max() * 1000.0) if intervals.size else None,
                "dropped_frame_count": int(np.sum(intervals > (1.5 / self.frame_rate))) if intervals.size else 0,
                "trials_started": trial_id,
                "predictions_received": self.prediction_count,
            }
            self.win.close()
        return report

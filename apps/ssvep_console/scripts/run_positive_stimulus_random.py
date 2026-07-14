"""Standalone positive-image SSVEP stimulus demo with standard trial structure.

Run:
    python scripts/run_positive_stimulus_random.py

Each trial follows: Cue -> Stim -> Feedback -> ITI.
The red cue arrow and top output box indicate the current random target.
Press ESC or Q to quit.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from psychopy import core, event, logging, visual

# Windows-specific display placement helper
if sys.platform == "win32":
    try:
        import win32api
        import win32gui
        import win32con
    except Exception:
        win32api = None  # type: ignore[assignment]
        win32gui = None  # type: ignore[assignment]
        win32con = None  # type: ignore[assignment]
else:
    win32api = None
    win32gui = None
    win32con = None

# Add project root to path so we can import stimulus module
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from stimulus.psychopy_stimulus import (
    compute_layout,
    compute_output_box_position,
    compute_output_text_position,
)
from services.stimulus_config import all_frequencies, all_phases
from services.spelling_state import SpellingState
from services.stimulus_pages import page_labels


POSITIVE_IMAGE_ORDER = (
    "smile",
    "sun",
    "heart",
    "trophy",
    "flower",
    "star",
    "thumbs_up",
    "muscle",
    "rainbow",
    "balloon",
    "butterfly",
    "tree",
)


def discover_images(image_dir: Path) -> list[str]:
    """Return positive images in the experiment's explicit slot order."""
    if not image_dir.exists():
        raise FileNotFoundError(f"Image directory not found: {image_dir}")
    exts = {".png", ".jpg", ".jpeg", ".bmp", ".gif"}
    by_stem = {
        p.stem: p for p in image_dir.iterdir() if p.is_file() and p.suffix.lower() in exts
    }
    missing = [name for name in POSITIVE_IMAGE_ORDER if name not in by_stem]
    if missing:
        raise FileNotFoundError(f"Missing positive stimulus images: {', '.join(missing)}")
    return [str(by_stem[name]) for name in POSITIVE_IMAGE_ORDER]


def _get_screen_rects() -> list[tuple[int, int, int, int]]:
    """Return monitor rectangles (left, top, right, bottom) using win32api."""
    if win32api is None:
        return []
    rects: list[tuple[int, int, int, int]] = []
    for handle, _, _ in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(handle)
        rects.append(info["Monitor"])
    return rects


def _probe_screens(max_screen: int = 3) -> list[int]:
    """Return screen indices that visual.Window can actually open on.

    PsychoPy's monitors.getAllMonitors() only lists calibrated monitors and
    often misses extended displays.  We probe by opening tiny windows and
    comparing their reported screen index plus on-screen position.
    """
    available: list[int] = []
    primary_pos: tuple[int, int] | None = None
    for idx in range(max_screen + 1):
        try:
            probe = visual.Window(
                fullscr=False,
                screen=idx,
                size=(64, 64),
                color=[-1, -1, -1],
                colorSpace="rgb",
                allowGUI=True,
                waitBlanking=False,
            )
            pos = tuple(probe.pos)
            reported = probe.screen
            probe.close()
            # screen=3 often silently falls back to screen=0 with the same pos.
            if reported == idx and (primary_pos is None or pos != primary_pos):
                available.append(idx)
                if idx == 0:
                    primary_pos = pos
        except Exception:
            pass
    return available


def list_screens() -> None:
    """Print available PsychoPy screen indices and their reported positions."""
    print("Probing screens, please wait...")
    available = _probe_screens()
    if not available:
        print("  No screens detected.")
        return
    print("Available screens:")
    for idx in available:
        print(f"  screen={idx}")
    print("Note: screen=0 is usually the primary monitor, screen=1 the first extended monitor, etc.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Positive-image JFPM SSVEP stimulus")
    parser.add_argument(
        "--targets",
        type=int,
        choices=(4, 12),
        default=12,
        help="4 for the baseline validation, 12 for the full grid (default: 12)",
    )
    parser.add_argument(
        "--windowed",
        action="store_true",
        help="run in a draggable windowed mode (default is fullscreen)",
    )
    parser.add_argument(
        "--fullscreen",
        action="store_true",
        help=argparse.SUPPRESS,  # kept for backward compatibility; fullscreen is the default
    )
    parser.add_argument(
        "--width",
        type=int,
        default=1280,
        help="window width in pixels when not fullscreen (default: 1280)",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=720,
        help="window height in pixels when not fullscreen (default: 720)",
    )
    parser.add_argument(
        "--screen",
        type=int,
        default=0,
        help="PsychoPy display number: default 0 (primary screen); use --list-screens to check",
    )
    parser.add_argument(
        "--list-screens",
        action="store_true",
        help="list detected screen numbers and exit",
    )
    return parser.parse_args()


def make_default_frequencies(n: int) -> tuple[list[float], list[float]]:
    """Return the first *n* Wang2016 JFPM frequency/phase pairs.

    ``phase`` is expressed in multiples of pi, matching MetaBCI's reference
    generator and the formula ``sin(2*pi*f*t + pi*phase)`` below.
    """
    freqs = all_frequencies()
    phases = all_phases()
    if n > len(freqs):
        raise ValueError(f"JFPM table only contains {len(freqs)} targets")
    return freqs[:n], phases[:n]


def render_trial_paradigm(config: dict[str, Any]) -> None:
    """Render standard SSVEP trials: cue -> stim -> feedback -> ITI."""
    # PsychoPy's built-in warnings are English and mostly concern monitor
    # profiles/frame timing.  We perform our own checks below and present the
    # actionable warning in Chinese, so keep the console readable for users.
    logging.console.setLevel(logging.ERROR)
    n_elements = config["n_elements"]
    labels = config.get("labels", [])
    if len(labels) < n_elements:
        labels = [item.get("symbol", "") for item in config.get("items", [])]

    requested_screen = int(config.get("screen", 0))
    # Windows multi-monitor: PsychoPy's screen= parameter often falls back to
    # the primary display for fullscreen windows.  We use win32api to get the
    # real monitor coordinates, then force the native window onto that monitor
    # before switching to fullscreen.
    screen_rects = _get_screen_rects()
    target_rect = screen_rects[requested_screen] if requested_screen < len(screen_rects) else None
    if target_rect is None:
        print(f"WARNING: screen={requested_screen} not found via win32api, using primary display.")

    win_width = int(config.get("win_width", 1280))
    win_height = int(config.get("win_height", 720))
    is_fullscreen = bool(config.get("fullscreen", False))

    try:
        win = visual.Window(
            fullscr=False,
            screen=requested_screen,
            size=(win_width, win_height),
            color=config["bg_color"],
            colorSpace="rgb",
            units="pix",
            allowGUI=True,
            waitBlanking=True,
        )
    except Exception as exc:
        print(f"WARNING: cannot open screen={requested_screen}, using primary. Reason: {exc}")
        win = visual.Window(
            fullscr=False,
            screen=0,
            size=(win_width, win_height),
            color=config["bg_color"],
            colorSpace="rgb",
            units="pix",
            allowGUI=True,
            waitBlanking=True,
        )

    # Explicitly place the native window on the target monitor.  This fixes the
    # common case where the window only appears in the taskbar / "docker bar"
    # but is invisible because it was created off-screen.
    if win32gui is not None and win32con is not None:
        try:
            hwnd = win.winHandle._hwnd
            if target_rect is not None:
                x, y = target_rect[0], target_rect[1]
            else:
                x, y = 0, 0
            win32gui.SetWindowPos(
                hwnd,
                win32con.HWND_TOP,
                x,
                y,
                0,
                0,
                win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW,
            )
            # In windowed mode, maximize on the target screen so the stimulus
            # fills the monitor but still keeps the title bar for dragging.
            if not is_fullscreen:
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
                # After maximizing, refresh PsychoPy's cached window size so
                # compute_layout() uses the actual on-screen dimensions rather
                # than the initial 1280x720.  Without this the stimulus grid
                # appears offset (e.g. shifted left) on the real screen.
                _ = win.size
                win.update()
        except Exception as exc:
            print(f"WARNING: native window placement failed: {exc}")

    if is_fullscreen:
        win.fullscr = True
        try:
            if hasattr(win, "winHandle"):
                win.winHandle.set_fullscreen(True)
            _ = win.size
            win.update()
        except Exception as exc:
            print(f"WARNING: fullscreen switch failed: {exc}")
    win.recordFrameIntervals = True

    measured_frame_rate = win.getActualFrameRate()
    if measured_frame_rate is None or measured_frame_rate < 30:
        measured_frame_rate = 60.0
    target_frame_rate = float(config.get("target_frame_rate", 60.0))

    refresh_error = abs(measured_frame_rate - target_frame_rate)
    manual_frame_pacing = refresh_error > 1.0
    if manual_frame_pacing:
        print(
            f"警告：PsychoPy测得窗口刷新速度为 {measured_frame_rate:.2f} Hz；"
            f"刺激内容将按 {target_frame_rate:.2f} Hz 更新。"
            "正式实验仍需使用光电二极管或帧检测确认。"
        )

    win_size = np.array(win.size)
    stim_pos, _stim_sizes, stim_width = compute_layout(
        win_size, config["rows"], config["columns"], n_elements
    )

    # Static labels below each stimulus
    label_pos = stim_pos.copy()
    label_pos[:, 1] -= stim_width * 0.72
    def make_label_stimuli(current_labels: list[str]) -> list[visual.TextStim]:
        result = []
        for label, pos in zip(current_labels, label_pos):
            result.append(visual.TextStim(
                win=win,
                text=str(label),
                font="Arial",
                pos=pos,
                color=[0.9, 0.9, 0.9],
                units="pix",
                height=stim_width * 0.22,
                bold=True,
            ))
        return result

    label_stimuli = make_label_stimuli(labels)

    # Top output box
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
    output_text_pos = compute_output_text_position(win_size)

    def make_output_text(text: str) -> visual.TextStim:
        return visual.TextStim(
            win=win,
            text=text,
            font="Arial",
            pos=output_text_pos,
            color=[0.2, 1.0, 0.4],
            units="pix",
            # Size is tied to the output box, not stimulus width.  This keeps
            # text inside the box in both 2x2 and 3x4 layouts.
            height=min(box_h * 0.28, 30),
            bold=True,
            wrapWidth=box_w * 0.90,
        )

    output_text = make_output_text("已闪烁目标：（暂无）")

    # Flicker stimuli (image or text)
    stimuli = []
    for item, pos in zip(config.get("items", []), stim_pos):
        image_path = item.get("image_path")
        if image_path:
            stimuli.append(
                visual.ImageStim(
                    win=win,
                    image=Path(image_path),
                    pos=pos,
                size=stim_width,
                    units="pix",
                    colorSpace="rgb",
                )
            )
        else:
            stimuli.append(
                visual.TextStim(
                    win=win,
                    text=item.get("display_text", item.get("symbol", "?")),
                    font="Arial",
                    pos=pos,
                    color=[1, 1, 1],
                    units="pix",
                    height=stim_width / 2,
                    bold=True,
                    colorSpace="rgb",
                )
            )

    freqs = np.asarray(config["freqs"], dtype=np.float64)
    phases = np.asarray(config["phases"], dtype=np.float64)
    stim_color = np.asarray(config.get("stim_color", [1, 1, 1]), dtype=np.float64)

    def make_cue(pos: np.ndarray) -> visual.TextStim:
        return visual.TextStim(
            win=win,
            text="▼",
            font="Arial",
            pos=pos,
            color=[1.0, -1.0, -1.0],
            units="pix",
            height=stim_width * 0.34,
            bold=True,
        )

    cue_time = float(config.get("cue_time", 0.5))
    stim_time = float(config.get("stim_time", 2.0))
    feedback_time = float(config.get("feedback_time", 0.5))
    iti_time = float(config.get("inter_trial_time", 0.5))

    def draw_static() -> None:
        """Draw all stimuli at full brightness (no flicker)."""
        for stim in stimuli:
            stim.setOpacity(1.0)
            stim.setColor([1, 1, 1])
        output_box.draw()
        output_text.draw()
        for stim in stimuli:
            stim.draw()
        for lbl in label_stimuli:
            lbl.draw()

    def draw_frame(with_cue: visual.TextStim | None = None) -> None:
        output_box.draw()
        output_text.draw()
        for stim in stimuli:
            stim.draw()
        for lbl in label_stimuli:
            lbl.draw()
        if with_cue is not None:
            with_cue.draw()

    def handle_events() -> bool:
        keys = event.getKeys(["escape", "q"])
        if "escape" in keys or "q" in keys:
            return True
        return False

    current_target = 0
    trial = 0
    spelling = SpellingState(cooldown_seconds=0)
    flashed_targets: list[str] = []

    def flashed_history() -> str:
        """Keep the top line readable during long-running demonstrations."""
        if not flashed_targets:
            return "（暂无）"
        recent = " ".join(flashed_targets[-16:])
        prefix = "… " if len(flashed_targets) > 16 else ""
        return f"{prefix}{recent}"
    use_pages = bool(config.get("use_pages", False)) and n_elements == 12
    log_path = Path(config.get("trial_log_path", project_root / "logs" / "positive_trials.jsonl"))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(
        f"开始标准SSVEP试次：窗口测量={measured_frame_rate:.2f} Hz，"
        f"刺激更新={target_frame_rate:.2f} Hz"
    )

    while True:
        trial += 1

        # Pick a new random target at the start of each trial
        current_target = random.randint(0, n_elements - 1)
        if use_pages:
            labels = page_labels(spelling.current_page)
            label_stimuli = make_label_stimuli(labels)
        target_label = labels[current_target]
        # This standalone window has no EEG decoder yet.  Keep the result box
        # semantically honest: the mock value is feedback, not the cue target.
        if use_pages:
            output_text = make_output_text(
                f"目标：{target_label}｜已输入：{spelling.text or '（空）'}"
            )
        else:
            output_text = make_output_text(f"已闪烁目标：{flashed_history()}")
        cue_pos = stim_pos[current_target] + np.array([0, stim_width * 0.68])
        cue_stim = make_cue(cue_pos)
        print(f"第 {trial} 轮：目标 → {target_label}")

        # Cue phase: static display + red arrow above target
        t0 = core.getTime()
        while core.getTime() - t0 < cue_time:
            draw_static()
            cue_stim.draw()
            win.flip()
            if handle_events():
                win.close()
                return

        # Stimulation phase: all images flicker at their own frequency
        stim_frames = int(round(stim_time * target_frame_rate))
        t0_stim = core.getTime()
        for frame_idx in range(stim_frames):
            if handle_events():
                win.close()
                return
            t = frame_idx / target_frame_rate
            for idx, stim in enumerate(stimuli):
                modulation = 0.5 + 0.5 * np.sin(
                    2 * math.pi * freqs[idx] * t + math.pi * phases[idx]
                )
                # Never disappear completely: this is gentler than black/white
                # reversal and keeps positive-image content recognisable.
                opacity = 0.35 + 0.65 * modulation
                stim.setOpacity(float(opacity))
                color = stim_color * (0.55 + 0.45 * modulation)
                stim.setColor([float(c) for c in color])
            draw_frame(with_cue=cue_stim)
            if manual_frame_pacing:
                remaining = t0_stim + (frame_idx + 1) / target_frame_rate - core.getTime()
                if remaining > 0:
                    core.wait(remaining, hogCPUperiod=min(remaining, 0.002))
            win.flip()

        # Feedback phase: show result (arrow stays on target)
        page_before = spelling.current_page.value
        prediction_label = target_label
        output_text = make_output_text(
            f"已闪烁目标：{flashed_history()}" if not use_pages else
            f"目标：{target_label}｜已输入：{spelling.text or '（空）'}"
        )
        t0 = core.getTime()
        while core.getTime() - t0 < feedback_time:
            draw_static()
            cue_stim.draw()
            win.flip()
            if handle_events():
                win.close()
                return

        # Apply a character/page command only after feedback.  This guarantees
        # that labels never change during cue, stimulation or feedback.
        if use_pages:
            entry = spelling.apply_slot(current_target)
            prediction_label = entry.label
            labels = page_labels(spelling.current_page)
            label_stimuli = make_label_stimuli(labels)
        else:
            flashed_targets.append(target_label)
        output_text = make_output_text(
            f"已闪烁目标：{flashed_history()}" if not use_pages else
            f"目标：{target_label}｜已输入：{spelling.text or '（空）'}"
        )
        log_record = {
            "trial": trial,
            "mode": "MOCK",
            "target_slot": current_target,
            "target_label": target_label,
            "prediction_slot": current_target,
            "prediction_label": prediction_label,
            "page_before": page_before,
            "page_after": spelling.current_page.value,
            "output": spelling.text,
            "frequency_hz": float(freqs[current_target]),
            "phase_pi": float(phases[current_target]),
            "timestamp": time.time(),
        }
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(log_record, ensure_ascii=False) + "\n")

        # Inter-trial interval: static display only
        t0 = core.getTime()
        while core.getTime() - t0 < iti_time:
            draw_static()
            win.flip()
            if handle_events():
                win.close()
                return

    win.close()


def main() -> None:
    args = parse_args()
    if args.list_screens:
        list_screens()
        return

    # Skip pre-launch screen probing: just use --screen directly.  If the
    # requested monitor is not available, render_trial_paradigm falls back to
    # the primary display with a printed warning.  This avoids the brief
    # black-window flicker that _probe_screens() causes at startup.
    image_dir = project_root / "assets" / "stimuli" / "positive"
    image_paths = discover_images(image_dir)

    n_elements = args.targets
    image_paths = image_paths[:n_elements]

    labels = [chr(ord("A") + i) for i in range(n_elements)]
    freqs, phases = make_default_frequencies(n_elements)

    items = []
    for i, path in enumerate(image_paths):
        items.append(
            {
                "symbol": labels[i],
                "display_text": labels[i],
                "image_path": path,
            }
        )

    config = {
        "items": items,
        "symbols": "".join(labels),
        "labels": labels,
        "n_elements": n_elements,
        "rows": 2 if n_elements == 4 else 3,
        "columns": 2 if n_elements == 4 else 4,
        "freqs": freqs,
        "phases": phases,
        "cue_time": 0.5,
        "stim_time": 2.0,
        "feedback_time": 0.5,
        "inter_trial_time": 0.5,
        "screen": args.screen,
        "fullscreen": args.fullscreen or not args.windowed,
        "win_width": args.width,
        "win_height": args.height,
        "stim_color": [1, 1, 1],
        "bg_color": [-1, -1, -1],
        "target_frame_rate": 60.0,
        "use_pages": n_elements == 12,
        "trial_log_path": str(project_root / "logs" / "positive_trials.jsonl"),
    }

    print(f"启动积极图片SSVEP刺激，共 {n_elements} 个目标。")
    print("JFPM参数（相位以π为单位）：")
    for label, freq, phase in zip(labels, freqs, phases):
        print(f"  {label}: {freq:>4.1f} Hz, {phase:.1f} pi")
    print("标准流程：提示 → 闪烁 → 反馈 → 试次间隔")
    print("按 ESC 或 Q 退出。")
    render_trial_paradigm(config)
    print("刺激程序已结束。")


if __name__ == "__main__":
    main()

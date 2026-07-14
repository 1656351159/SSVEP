"""Command-line entry point for the minimal two-process SSVEP application."""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import queue
import sys
import time
import uuid
from dataclasses import replace
from datetime import datetime

from .config import OnlineConfig
from .protocol import frame_report_message, shutdown_message
from .worker import run_worker


def _ensure_windows_user_directories() -> None:
    """Restore standard variables omitted by some shells before PsychoPy imports."""
    if sys.platform != "win32":
        return
    user_profile = os.environ.get("USERPROFILE")
    if not user_profile:
        return
    os.environ.setdefault("APPDATA", os.path.join(user_profile, "AppData", "Roaming"))
    os.environ.setdefault("LOCALAPPDATA", os.path.join(user_profile, "AppData", "Local"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="EEGO + MetaBCI SSVEP minimal online loop")
    parser.add_argument("--device", choices=("eego", "mock"), default="eego")
    parser.add_argument("--trials", type=int, default=0, help="0 means run until ESC/Q")
    parser.add_argument("--screen", type=int, default=0)
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--session-id", default="")
    parser.add_argument("--ready-timeout", type=float, default=60.0)
    return parser.parse_args()


def _session_id(value: str) -> str:
    if value:
        return value
    return f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"


def _wait_for_ready(process, result_queue, timeout: float) -> dict:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if not process.is_alive():
            raise RuntimeError(f"Acquisition process exited before READY (exit code {process.exitcode})")
        try:
            message = result_queue.get(timeout=min(0.25, max(deadline - time.perf_counter(), 0.01)))
        except queue.Empty:
            continue
        if message.get("type") == "READY":
            return message
        if message.get("type") == "ERROR":
            raise RuntimeError(message.get("message", "Acquisition process failed"))
    raise TimeoutError(f"EEGO acquisition did not become READY within {timeout:g} seconds")


def main() -> int:
    _ensure_windows_user_directories()
    args = parse_args()
    config = replace(
        OnlineConfig(),
        device_mode=args.device,
        max_trials=max(0, args.trials),
        screen=args.screen,
        fullscreen=not args.windowed,
        window_width=args.width,
        window_height=args.height,
        session_id=_session_id(args.session_id),
    )
    context = mp.get_context("spawn")
    event_queue = context.Queue()
    result_queue = context.Queue()
    process = context.Process(
        target=run_worker,
        args=(config.to_dict(), event_queue, result_queue),
        name="eego-fbscca-worker",
    )
    process.start()
    seq = 0
    application = None
    try:
        ready = _wait_for_ready(process, result_queue, args.ready_timeout)
        print(f"采集进程已就绪：{ready['session_dir']}")
        from .stimulus import StimulusApplication

        application = StimulusApplication(config, event_queue, result_queue)
        frame_report = application.run()
        seq = application.seq + 1
        event_queue.put(frame_report_message(seq, **frame_report))
    except KeyboardInterrupt:
        print("收到终止请求，正在保存会话……")
    except Exception as exc:
        print(f"启动或运行失败：{exc}")
        return_code = 1
    else:
        return_code = 0
    finally:
        if application is not None:
            seq = max(seq, application.seq)
        seq += 1
        event_queue.put(shutdown_message(seq))
        process.join(timeout=8.0)
        if process.is_alive():
            process.terminate()
            process.join(timeout=2.0)
            print("警告：采集进程未在8秒内退出，已强制终止。")
        event_queue.close()
        result_queue.close()
    return return_code


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())

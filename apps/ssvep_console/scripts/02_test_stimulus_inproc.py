"""Quick test of the PsychoPy stimulus process in-process.

This avoids subprocess import-path issues by importing the module directly
and running its main loop in a background thread.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def post(path: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:5003{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(path: str) -> dict:
    with urllib.request.urlopen(f"http://127.0.0.1:5003{path}", timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    import stimulus.psychopy_stimulus as ps

    thread = threading.Thread(target=ps.main, daemon=True)
    thread.start()

    # Wait for HTTP server
    for _ in range(30):
        try:
            get("/status")
            break
        except Exception:
            time.sleep(0.1)
    else:
        print("Stimulus HTTP server did not start")
        return

    print("Stimulus HTTP server ready")
    print(f"Module file: {ps.__file__}")

    # Configure short run
    post("/config", {
        "symbols": "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "freqs": [8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 8.2, 9.2, 10.2, 11.2, 12.2, 13.2, 14.2, 15.2,
                  8.4, 9.4, 10.4, 11.4, 12.4, 13.4, 14.4, 15.4, 8.6, 9.6],
        "phases": [0.0, 0.5, 1.0, 1.5, 0.0, 0.5, 1.0, 1.5, 0.5, 1.0, 1.5, 0.0, 0.5, 1.0, 1.5, 0.0,
                   1.0, 1.5, 0.0, 0.5, 1.0, 1.5, 0.0, 0.5, 1.5, 0.0],
        "rows": 5,
        "columns": 6,
        "stim_time": 1.0,
        "cue_time": 0.3,
        "rest_time": 0.3,
        "feedback_time": 0.2,
        "inter_trial_time": 0.2,
        "target_id": 0,
        "mode": "cued",
        "fullscreen": False,
        "screen": 0,
    })

    print("Starting stimulus...")
    post("/control", {"action": "start"})

    # Let it run ~3 seconds (one trial)
    time.sleep(3.5)

    print("Stopping stimulus...")
    post("/control", {"action": "stop"})

    # Wait for the stimulus loop to process stop and update state
    time.sleep(1.0)

    status = get("/status")
    status_path = Path("scripts/stimulus_status.json")
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Status written to: {status_path.resolve()}")
    print(f"Status keys: {list(status.keys())}")

    # Read trigger log
    trigger_path = Path("stimulus/triggers.csv")
    if trigger_path.exists():
        print(f"Trigger log:\n{trigger_path.read_text(encoding='utf-8')}")


if __name__ == "__main__":
    main()

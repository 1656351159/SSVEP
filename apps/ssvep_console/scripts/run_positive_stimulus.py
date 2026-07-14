"""Standalone positive-image SSVEP stimulus demo.

Run:
    python scripts/run_positive_stimulus.py

This opens the flicker paradigm directly without starting the main UI.
Press ESC or Q to quit.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

# Add project root to path so we can import stimulus module
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from stimulus.psychopy_stimulus import build_config, render_ssvep, NoopTriggerAdapter, STATE


def discover_images(image_dir: Path) -> list[str]:
    """Return sorted list of image paths in the given directory."""
    if not image_dir.exists():
        raise FileNotFoundError(f"Image directory not found: {image_dir}")
    exts = {".png", ".jpg", ".jpeg", ".bmp", ".gif"}
    paths = [p for p in image_dir.iterdir() if p.is_file() and p.suffix.lower() in exts]
    paths.sort()
    if not paths:
        raise FileNotFoundError(f"No images found in: {image_dir}")
    return [str(p) for p in paths]


def make_default_frequencies(n: int) -> tuple[list[float], list[float]]:
    """Return SSVEP frequencies and phases for n targets."""
    # Common WRC-BCI frequency range: 8-15.8 Hz
    freqs = np.linspace(8.0, 15.8, n).tolist()
    # Use phase offsets to reduceadjacent-target interference
    phases = [(i * 0.5) % 2.0 for i in range(n)]
    return freqs, phases


def main() -> None:
    image_dir = project_root / "assets" / "stimuli" / "positive"
    image_paths = discover_images(image_dir)

    # Limit to 12 targets arranged 3 rows x 4 columns
    n_elements = min(12, len(image_paths))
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

    config = build_config(
        {
            "items": items,
            "symbols": "".join(labels),
            "labels": labels,
            "output_text": "RESULT: _",
            "rows": 3,
            "columns": 4,
            "freqs": freqs,
            "phases": phases,
            "stim_time": 2.0,
            "cue_time": 0.5,
            "rest_time": 0.5,
            "feedback_time": 0.5,
            "inter_trial_time": 0.5,
            "target_id": 0,
            "mode": "cued",
            "screen": 0,
            "fullscreen": True,
            "stim_color": [1, 1, 1],
            "bg_color": [-1, -1, -1],
        }
    )

    print(f"Starting positive-image SSVEP stimulus with {n_elements} targets.")
    print("Press ESC or Q to quit.")
    STATE.set_action("start")
    render_ssvep(config, NoopTriggerAdapter())
    print("Stimulus finished.")


if __name__ == "__main__":
    main()

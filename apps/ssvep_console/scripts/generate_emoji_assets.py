"""Generate simple emoji face images for SSVEP stimulus demo.

Run:
    python scripts/generate_emoji_assets.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "stimuli" / "emoji"


EMOJIS = [
    ("smile", "😀", "#FFD93D"),
    ("laugh", "😂", "#FFD93D"),
    ("heart_eyes", "😍", "#FFD93D"),
    ("cool", "😎", "#FFD93D"),
    ("think", "🤔", "#FFD93D"),
    ("sleep", "😴", "#FFD93D"),
    ("thumbs_up", "👍", "#4D96FF"),
    ("thumbs_down", "👎", "#FF6B6B"),
    ("pray", "🙏", "#FFD93D"),
    ("muscle", "💪", "#4D96FF"),
    ("party", "🎉", "#FF6B6B"),
    ("fire", "🔥", "#FF6B6B"),
]


def draw_face(name: str, emoji: str, color: str, size: int = 256) -> Image.Image:
    """Draw a circular emoji face on a transparent background."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Face circle
    margin = size // 12
    draw.ellipse(
        [(margin, margin), (size - margin, size - margin)],
        fill=color,
        outline="#333333",
        width=size // 32,
    )

    # Try to use a system emoji font; fallback to text center if unavailable
    font_size = size // 3
    try:
        # Windows common emoji font
        font = ImageFont.truetype("seguiemj.ttf", font_size)
    except Exception:
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), emoji, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (size - text_w) / 2 - bbox[0]
    y = (size - text_h) / 2 - bbox[1]
    draw.text((x, y), emoji, font=font, embedded_color=True)
    return img


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for name, emoji, color in EMOJIS:
        img = draw_face(name, emoji, color)
        out_path = ASSETS_DIR / f"{name}.png"
        img.save(out_path)
        print(f"Saved {out_path}")


if __name__ == "__main__":
    main()

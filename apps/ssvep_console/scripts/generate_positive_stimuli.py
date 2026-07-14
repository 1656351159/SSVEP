"""Generate positive-emotion stimulus images for SSVEP BCI demo.

Run:
    python scripts/generate_positive_stimuli.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "stimuli" / "positive"

# Each tuple: (filename, main_color, draw_function_name)
# We generate 12 distinct positive icons for a 6x2 or 3x4 grid demo.
POSITIVE_ICONS = [
    ("smile", "#FFD93D"),
    ("sun", "#FFA500"),
    ("heart", "#FF6B6B"),
    ("trophy", "#FFD700"),
    ("flower", "#FF69B4"),
    ("star", "#FFD700"),
    ("thumbs_up", "#4D96FF"),
    ("muscle", "#4D96FF"),
    ("rainbow", "#9370DB"),
    ("balloon", "#FF4500"),
    ("butterfly", "#00CED1"),
    ("tree", "#32CD32"),
]


def _get_font(size: int) -> ImageFont.FreeTypeFont:
    for name in ["seguiemj.ttf", "arial.ttf", "msyh.ttc", "simhei.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def draw_smile(draw: ImageDraw.Draw, size: int, color: str) -> None:
    margin = size // 8
    draw.ellipse([(margin, margin), (size - margin, size - margin)], fill=color, outline="#333333", width=size // 32)
    eye_y = size * 0.42
    draw.ellipse([(size * 0.35, eye_y), (size * 0.42, eye_y + size * 0.08)], fill="#333333")
    draw.ellipse([(size * 0.58, eye_y), (size * 0.65, eye_y + size * 0.08)], fill="#333333")
    draw.arc([(size * 0.32, size * 0.45), (size * 0.68, size * 0.72)], start=0, end=180, fill="#333333", width=size // 32)


def draw_sun(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx, cy, r = size // 2, size // 2, size // 5
    draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=color, outline="#FF8C00", width=size // 32)
    n_rays = 12
    for i in range(n_rays):
        import math

        angle = 2 * math.pi * i / n_rays
        x1 = cx + int((r + size // 20) * math.cos(angle))
        y1 = cy + int((r + size // 20) * math.sin(angle))
        x2 = cx + int((r + size // 7) * math.cos(angle))
        y2 = cy + int((r + size // 7) * math.sin(angle))
        draw.line([(x1, y1), (x2, y2)], fill="#FF8C00", width=size // 24)


def draw_heart(draw: ImageDraw.Draw, size: int, color: str) -> None:
    import math

    cx, cy = size // 2, size // 2
    scale = size * 0.35
    pts = []
    for i in range(100):
        t = 2 * math.pi * i / 100
        x = cx + scale * 16 * (math.sin(t) ** 3) / 16
        y = cy - scale * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16
        pts.append((x, y))
    draw.polygon(pts, fill=color, outline="#8B0000", width=size // 32)


def draw_trophy(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx = size // 2
    cup_w, cup_h = size // 3, size // 4
    top = size // 5
    draw.polygon(
        [(cx - cup_w, top), (cx + cup_w, top), (cx + cup_w // 2, top + cup_h), (cx - cup_w // 2, top + cup_h)],
        fill=color,
        outline="#B8860B",
        width=size // 32,
    )
    draw.rectangle([(cx - size // 12, top + cup_h), (cx + size // 12, top + cup_h + size // 5)], fill="#B8860B")
    draw.rectangle([(cx - size // 6, top + cup_h + size // 5), (cx + size // 6, top + cup_h + size // 5 + size // 16)], fill="#B8860B")


def draw_flower(draw: ImageDraw.Draw, size: int, color: str) -> None:
    import math

    cx, cy, r = size // 2, size // 2, size // 6
    for i in range(8):
        angle = 2 * math.pi * i / 8
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        draw.ellipse([(x - size // 10, y - size // 10), (x + size // 10, y + size // 10)], fill=color, outline="#C71585", width=size // 48)
    draw.ellipse([(cx - size // 14, cy - size // 14), (cx + size // 14, cy + size // 14)], fill="#FFD700")


def draw_star(draw: ImageDraw.Draw, size: int, color: str) -> None:
    import math

    cx, cy, r_out, r_in = size // 2, size // 2, size * 0.38, size * 0.18
    pts = []
    for i in range(10):
        angle = math.pi / 2 + 2 * math.pi * i / 10
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(angle), cy - r * math.sin(angle)))
    draw.polygon(pts, fill=color, outline="#DAA520", width=size // 32)


def draw_thumbs_up(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx = size // 2
    thumb_w, thumb_h = size // 5, size // 3
    draw.rounded_rectangle([(cx - thumb_w, size * 0.45), (cx + thumb_w, size * 0.85)], radius=size // 20, fill=color, outline="#333399", width=size // 32)
    draw.rounded_rectangle([(cx - size // 12, size * 0.2), (cx + size // 12, size * 0.5)], radius=size // 24, fill=color, outline="#333399", width=size // 32)


def draw_muscle(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx = size // 2
    draw.ellipse([(cx - size // 6, size * 0.55), (cx + size // 6, size * 0.85)], fill=color, outline="#333399", width=size // 32)
    draw.ellipse([(cx - size // 8, size * 0.3), (cx + size // 8, size * 0.65)], fill=color, outline="#333399", width=size // 32)


def draw_rainbow(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx, cy = size // 2, size * 0.7
    colors = ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#0000FF", "#4B0082", "#9400D3"]
    r = size * 0.35
    band = size * 0.04
    for i, c in enumerate(colors):
        draw.arc([(cx - r + i * band, cy - r + i * band), (cx + r - i * band, cy + r - i * band)], start=0, end=180, fill=c, width=int(band))


def draw_balloon(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx = size // 2
    draw.ellipse([(cx - size // 5, size * 0.15), (cx + size // 5, size * 0.55)], fill=color, outline="#8B0000", width=size // 32)
    draw.line([(cx, size * 0.55), (cx, size * 0.85)], fill="#333333", width=size // 32)
    draw.polygon([(cx, size * 0.85), (cx - size // 16, size * 0.92), (cx + size // 16, size * 0.92)], fill=color, outline="#8B0000", width=size // 48)


def draw_butterfly(draw: ImageDraw.Draw, size: int, color: str) -> None:
    import math

    cx, cy = size // 2, size // 2
    for side in [-1, 1]:
        for wing in [0.7, 1.3]:
            pts = []
            for i in range(20):
                t = math.pi * i / 20
                x = cx + side * size * 0.18 * wing * math.sin(t) * math.sin(t)
                y = cy + size * 0.25 * (i / 20 - 0.5)
                pts.append((x, y))
            pts += pts[::-1]
            draw.polygon(pts, fill=color, outline="#008B8B", width=size // 48)
    draw.line([(cx, cy - size * 0.25), (cx, cy + size * 0.25)], fill="#333333", width=size // 32)


def draw_tree(draw: ImageDraw.Draw, size: int, color: str) -> None:
    cx = size // 2
    draw.rectangle([(cx - size // 16, size * 0.55), (cx + size // 16, size * 0.85)], fill="#8B4513")
    draw.polygon([(cx, size * 0.1), (cx - size // 4, size * 0.6), (cx + size // 4, size * 0.6)], fill=color, outline="#006400", width=size // 32)


DRAWERS = {
    "smile": draw_smile,
    "sun": draw_sun,
    "heart": draw_heart,
    "trophy": draw_trophy,
    "flower": draw_flower,
    "star": draw_star,
    "thumbs_up": draw_thumbs_up,
    "muscle": draw_muscle,
    "rainbow": draw_rainbow,
    "balloon": draw_balloon,
    "butterfly": draw_butterfly,
    "tree": draw_tree,
}


def draw_icon(name: str, color: str, size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    DRAWERS[name](draw, size, color)
    return img


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for name, color in POSITIVE_ICONS:
        img = draw_icon(name, color)
        out_path = ASSETS_DIR / f"{name}.png"
        img.save(out_path)
        print(f"Saved {out_path}")


if __name__ == "__main__":
    main()

"""Convert the official user logo (logo_osint.jpg / .png) into app_icon.ico without distortion."""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
OUT_PATH = ASSETS / "app_icon.ico"


def _find_source_logo() -> Path | None:
    for name in ("logo_osint.png", "logo_osint.jpg", "logo_osint.jpeg"):
        p = ROOT / name
        if p.is_file():
            return p
        pa = ASSETS / name
        if pa.is_file():
            return pa
    return None


def generate_icon() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    src = _find_source_logo()
    if src is None:
        raise FileNotFoundError("Could not find logo_osint.jpg or logo_osint.png in project root or assets/.")

    # Copy original into assets/ preserving exact filename/format if it lives at project root
    dest_logo = ASSETS / src.name
    if src.resolve() != dest_logo.resolve():
        shutil.copy2(src, dest_logo)

    with Image.open(src) as raw:
        im = raw.convert("RGBA")
        w, h = im.size
        # Fit into a 512x512 square preserving aspect ratio on black background
        canvas_size = 512
        canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 255))
        scale = min(canvas_size / w, canvas_size / h)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
        offset_x = (canvas_size - new_w) // 2
        offset_y = (canvas_size - new_h) // 2
        canvas.paste(resized, (offset_x, offset_y), resized)

        canvas.save(
            OUT_PATH,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    print(f"Generated {OUT_PATH} from {src.name} (copied to {dest_logo})")


if __name__ == "__main__":
    generate_icon()

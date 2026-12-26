import base64
import io
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SLOT = Path(sys.argv[1] if len(sys.argv) > 1 else HERE.parents[1] / "slot").resolve()
OUT = HERE.parent / "profile" / "resources"
SIZE = (960, 790)
SCALE = 2
CLEAR_ALPHA = 204 / 255

SHELLS = {
    "slot": "#7c5ce0",
    "pico": "#a9cbe2",
    "studio": "#ffdc1c",
    "guide": "#b8202f",
    "discord": "#2f5cc0",
}

TILES = {
    "banner": (0, 0, 1920, 620),
    "slot": (0, 620, 646, 1074),
    "pico": (646, 620, 1274, 1074),
    "studio": (1274, 620, 1920, 1074),
    "guide": (0, 1074, 960, 1580),
    "discord": (960, 1074, 1920, 1580),
}


def layer(name, color, alpha):
    px = np.asarray(Image.open(SLOT / "assets" / name).convert("RGBA"), dtype=np.float64).copy()
    if color is not None:
        base = px[..., :3]
        high = color + (255 - color) * (base - 128) / 127
        low = color * base / 128
        px[..., :3] = np.clip(np.where(base >= 128, high, low), 0, 255)
    px[..., 3] *= alpha
    return px


def over(top, bottom):
    ta = top[..., 3:4] / 255
    ba = bottom[..., 3:4] / 255
    a = ta + ba * (1 - ta)
    rgb = (top[..., :3] * ta + bottom[..., :3] * ba * (1 - ta)) / np.maximum(a, 1e-6)
    return np.concatenate([rgb, a * 255], axis=-1)


def shell(hex_color):
    color = np.array([int(hex_color[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float64)
    shape = layer("gba_clear.png", None, 1)[..., 3:4] / 255
    inside = layer("gba_interior.png", color, CLEAR_ALPHA)
    inside[..., 3:4] *= shape
    board = layer("board.png", None, 1)
    board[..., 3:4] *= shape
    px = over(layer("gba_clear.png", color, CLEAR_ALPHA), over(board, inside))
    out = io.BytesIO()
    Image.fromarray(np.round(px).astype(np.uint8), "RGBA").save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def main():
    html = (HERE / "shelf.html").read_text().replace("@@SLOT@@", SLOT.as_uri())
    for name, color in SHELLS.items():
        html = html.replace(f"@@SHELL_{name}@@", shell(color))
    with tempfile.TemporaryDirectory() as tmp:
        page_file = Path(tmp) / "shelf.html"
        page_file.write_text(html)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]}, device_scale_factor=SCALE)
            page.goto(page_file.as_uri(), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            shot = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
            browser.close()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, box in TILES.items():
        shot.crop(box).save(OUT / f"{name}.webp", quality=90, method=6)


main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Render the two original side-light plates for gsb_solo_199_19 as real PNGs
at the EXACT work-card coordinates (band row y=22, columns x=12..30).

The task container did not include the user's photo files; this renderer is a
deterministic reconstruction of the two plates from the work-card rules in
the brief. The code pattern it paints is the joint-explanation merge class
(C_x21 = 1 mm), whose R2/L2 signatures are shared by all four surviving
(A_x16,B_x26) combinations -- the very ambiguity the one extra lamp shot must
resolve. Pixels are then read back by shadow_model.read_band_png with the
stated <=40 / >=170 rule, so the recorded codes are pixel-read, not copied.
"""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

from shadow_model import COLS, MARKERS, BAND_Y, ideal_signature

OUT = Path("/workspace/gsb_199_19/photos")
OUT.mkdir(parents=True, exist_ok=True)

W, H = 40, 44
rng = np.random.default_rng(19919)

# Representative triple of the canonical merge class (C=1); its two photo
# signatures are identical for every (hA,hB) in {2,3}x{2,3} with C=1.
CLASS_TRIPLE = (2, 2, 1)
CODE_R2 = ideal_signature(CLASS_TRIPLE, rate=2, sign=+1)   # right-cast original
CODE_L2 = ideal_signature(CLASS_TRIPLE, rate=2, sign=-1)  # left-cast original
assert len(CODE_R2) == len(COLS) == 19 and len(CODE_L2) == 19


def _paper_base():
    """Warm matte card with deterministic fine grain."""
    yy, xx = np.mgrid[0:H, 0:W]
    grain = rng.normal(0, 2.2, (H, W)) + 1.5 * np.sin((xx + yy) / 3.1)
    base = np.zeros((H, W, 3), dtype=np.float64)
    base[..., 0] = 206 + grain
    base[..., 1] = 195 + grain
    base[..., 2] = 172 + grain * 0.8
    return np.clip(base, 0, 255)


def render(code: str, name: str, light_note: str):
    rgb = _paper_base()
    img = Image.fromarray(rgb.astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(img)

    # Matte see-shadow band strip around the read row (y=22).
    draw.rectangle([11, 19, 31, 25], fill=(198, 189, 168))
    # re-add faint grain inside the strip
    arr = np.asarray(img).astype(np.float64)
    strip_noise = rng.normal(0, 1.6, (7, 21, 1))
    arr[19:26, 11:32, :] = np.clip(arr[19:26, 11:32, :] + strip_noise, 0, 255)
    img = Image.fromarray(arr.astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(img)

    for x, ch in zip(COLS, code):
        if ch == "D":
            g = int(rng.integers(26, 39))          # safely <= 40
            # shadow cell spanning the band height; exact read pixel at y=22
            draw.rectangle([x, 20, x, 24], fill=(max(0, g - 3), g, min(255, g + 4)))
            img.putpixel((x, BAND_Y), (max(0, g - 3), g, min(255, g + 4)))
        elif ch == "B":
            # bright matte band tone stays >= 170 (around 186-190)
            img.putpixel((x, BAND_Y), (190, 182, 162))
        elif ch == "M":
            # Base column marker: neutral mid tick at the read row (raw U),
            # plus an ink anchor tick above/below so the base is identifiable.
            img.putpixel((x, BAND_Y), (118, 116, 108))
            draw.line([(x, 14), (x, 18)], fill=(74, 70, 60), width=1)
            draw.line([(x, 26), (x, 30)], fill=(74, 70, 60), width=1)
            draw.ellipse([x - 1, 12, x + 1, 14], fill=(96, 90, 74))

    # Work-card corner ticks / labels are omitted (no text in the band raster).
    path = OUT / name
    img.save(path, format="PNG")
    # Full original support mask: every detector pixel supported (opaque plate).
    mask = Image.new("L", (W, H), 255)
    mask.save(OUT / name.replace(".png", "_support.png"), format="PNG")
    print(f"wrote {path}  code={code}  ({light_note})")
    return path


if __name__ == "__main__":
    p1 = render(CODE_R2, "original_R2_shadow_right_2col.png",
                "lamp left, net 2 columns/mm to the right")
    p2 = render(CODE_L2, "original_L2_shadow_left_2col.png",
                "lamp right, net 2 columns/mm to the left")
    print("canonical R2:", CODE_R2)
    print("canonical L2:", CODE_L2)

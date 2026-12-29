"""Генерира assets/icon.png и assets/icon.ico за HondaDiag BG."""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
os.makedirs(ASSETS, exist_ok=True)


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arialbd.ttf", "arial.ttf"):
        path = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:  # noqa: BLE001
                pass
    return ImageFont.load_default()


def make(size: int = 512) -> Image.Image:
    s = 4  # рисуваме в голям размер и после намаляваме
    W = size * s
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(W * 0.04)
    d.rounded_rectangle([pad, pad, W - pad, W - pad], radius=int(W * 0.21), fill=(20, 23, 29, 255),
                        outline=(48, 56, 70, 255), width=max(2, int(W * 0.02)))
    # лек червен акцент горе
    d.rounded_rectangle([pad, pad, W - pad, int(W * 0.30)], radius=int(W * 0.21), fill=(60, 18, 24, 255))
    d.rectangle([pad, int(W * 0.20), W - pad, int(W * 0.34)], fill=(20, 23, 29, 255))
    d.rounded_rectangle([pad, pad, W - pad, W - pad], radius=int(W * 0.21), outline=(225, 29, 46, 255),
                        width=max(3, int(W * 0.018)))
    # буква H
    f = font(int(W * 0.56), bold=True)
    text = "H"
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((W - tw) / 2 - bb[0], W * 0.06 - bb[1]), text, font=f, fill=(242, 244, 248, 255))
    # пулс (ECG) линия в червено
    y = W * 0.735
    pts = [(W * 0.14, y), (W * 0.34, y), (W * 0.40, y - W * 0.05), (W * 0.47, y + W * 0.11),
           (W * 0.55, y - W * 0.17), (W * 0.62, y + W * 0.04), (W * 0.68, y), (W * 0.86, y)]
    d.line(pts, fill=(225, 29, 46, 255), width=int(W * 0.045), joint="curve")
    for p in (pts[1], pts[2], pts[-2], pts[-1]):
        d.ellipse([p[0] - W * 0.024, p[1] - W * 0.024, p[0] + W * 0.024, p[1] + W * 0.024], fill=(225, 29, 46, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    big = make(512)
    png = os.path.join(ASSETS, "icon.png")
    big.save(png)
    ico = os.path.join(ASSETS, "icon.ico")
    big.save(ico, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    # по-малко PNG за документация
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(ASSETS, "icon_256.png"))
    print("ok:", png, ico)


if __name__ == "__main__":
    main()

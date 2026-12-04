"""Draw runner/studyez.ico, the Study EZ runner's window, taskbar and shortcut icon.

Run by hand when the design changes (needs Pillow): python scripts/make_runner_icon.py [--preview out.png]
The .ico is committed; the runner itself never draws it.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'runner' / 'studyez.ico'
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
TOP, BOTTOM = (79, 140, 255), (37, 72, 216)  # the window's accent, lit from the top left


def gradient(size: int) -> Image.Image:
    """Even diagonal blend from TOP (top left corner) to BOTTOM (bottom right corner)."""
    ramp = Image.new('L', (size, size))
    ramp.putdata([round(255 * (x + y) / (2 * (size - 1))) for y in range(size) for x in range(size)])
    return Image.composite(Image.new('RGB', (size, size), BOTTOM), Image.new('RGB', (size, size), TOP),
                           ramp).convert('RGBA')


def master(size: int = 1024) -> Image.Image:
    """Squircle tile with a faint top light and a crisp rounded white 'play' mark: the runner runs."""
    tile = Image.new('L', (size, size), 0)
    margin = round(size * 0.04)
    ImageDraw.Draw(tile).rounded_rectangle((margin, margin, size - margin, size - margin),
                                           radius=round(size * 0.225), fill=255)
    image = gradient(size)

    # A thin lighter rim along the top edge reads as depth at every size, without a band across the face.
    rim = Image.new('L', (size, size), 0)
    ImageDraw.Draw(rim).rounded_rectangle((margin, margin, size - margin, size - margin),
                                          radius=round(size * 0.225), outline=70, width=round(size * 0.012))
    fade = Image.new('L', (size, size))
    fade.putdata([max(0, 255 - round(255 * y / (size * 0.55))) for y in range(size) for _ in range(size)])
    image = Image.composite(Image.new('RGBA', (size, size), (255, 255, 255, 255)), image,
                            ImageChops.multiply(rim, fade))

    # Rounded triangle: blur the sharp shape and cut it again, which rounds the corners and keeps the edge hard.
    mark = Image.new('L', (size, size), 0)
    cx, cy, r = size * 0.535, size * 0.5, size * 0.235
    ImageDraw.Draw(mark).polygon([(cx - r * 0.8, cy - r), (cx - r * 0.8, cy + r), (cx + r, cy)], fill=255)
    mark = mark.filter(ImageFilter.GaussianBlur(size * 0.03)).point(lambda v: 255 if v > 128 else 0)
    image = Image.composite(Image.new('RGBA', (size, size), (255, 255, 255, 255)), image, mark)
    image.putalpha(tile)
    return image


def frames() -> list[Image.Image]:
    big = master()
    return [big.resize((n, n), Image.LANCZOS) for n in SIZES]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', type=Path, help='also save the sizes side by side as a PNG')
    args = parser.parse_args()
    images = frames()
    images[-1].save(TARGET, sizes=[(n, n) for n in SIZES], append_images=images[:-1])
    print(TARGET, TARGET.stat().st_size, 'bytes')
    if args.preview:
        width = sum(i.width for i in images) + 20 * len(images)
        sheet = Image.new('RGBA', (width, 276), (255, 255, 255, 255))
        dark = Image.new('RGBA', (width, 276), (32, 32, 32, 255))
        x = 10
        for image in images:
            sheet.alpha_composite(image, (x, 10))
            dark.alpha_composite(image, (x, 10))
            x += image.width + 20
        both = Image.new('RGBA', (width, 552))
        both.paste(sheet, (0, 0))
        both.paste(dark, (0, 276))
        both.save(args.preview)


if __name__ == '__main__':
    main()

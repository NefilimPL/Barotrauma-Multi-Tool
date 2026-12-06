"""Rasterize the multitool's projectile ring, impact flash and spark fan."""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".local-tools/python"))
from PIL import Image, ImageDraw

SAMPLES = 3


class Frame:
    def __init__(self, size, origin, pixels_per_unit):
        self.size = size
        self.origin = origin
        self.pixels_per_unit = pixels_per_unit
        self.image = Image.new("RGBA", tuple(length * SAMPLES for length in size))

    def stroke(self, points, width, color):
        layer = Image.new("RGBA", self.image.size)
        vertices = [
            (round((self.origin[0] + x * self.pixels_per_unit) * SAMPLES),
             round((self.origin[1] - y * self.pixels_per_unit) * SAMPLES))
            for x, y in points
        ]
        ImageDraw.Draw(layer).line(
            vertices, fill=color, width=round(width * self.pixels_per_unit * SAMPLES),
            joint="curve",
        )
        self.image.alpha_composite(layer)

    def ellipse(self, radius, squash, width, color, start=0, span=math.tau):
        angles = (start + i * span / 96 for i in range(97))
        self.stroke(
            ((radius * squash * math.cos(angle), radius * math.sin(angle)) for angle in angles),
            width, color,
        )

    def finish(self):
        return self.image.resize(self.size, Image.Resampling.LANCZOS)


def ring(frame, phase):
    radius, squash = 11, .45
    frame.ellipse(radius + 3, squash, 7, (10, 135, 255, 35))
    frame.ellipse(radius, squash, 2, (80, 230, 255, 210))
    frame.ellipse(radius * 1.06, squash, 2, (225, 255, 255, 245), phase, math.pi * .72)
    frame.ellipse(radius * .72, squash, 1, (160, 245, 255, 175), -phase, math.pi * .95)


def flash(frame, age):
    if age < .09:
        brightness = 255 * (1 - age / .09)
        frame.ellipse(12 + age * 140, 1, 9, (100, 225, 255, int(brightness * .65)))
        white = (235, 255, 255, int(brightness))
        frame.stroke(((-15, 0), (15, 0)), 4, white)
        frame.stroke(((0, -15), (0, 15)), 4, white)
    frame.ellipse(6 + age * 100, 1, 2, (90, 220, 255, int(153 * (1 - age / .34))))


def sparks(frame, age):
    color = (150, 245, 255, int(255 * (1 - age / .34)))
    for i in range(12):
        angle = (i - 5.5) * .32 + math.sin(i + 1) * .18
        distance = 4 + age * (100 + i * 13)
        direction = math.cos(angle), math.sin(angle)
        frame.stroke(
            ((direction[0] * r, direction[1] * r) for r in (distance, distance + 9)),
            2, color,
        )


def main():
    atlas = Image.new("RGBA", (1024, 1176))
    # Frame layouts are read by AegisCombat/visuals.lua.
    for paint, size, origin, density, top, columns, count, duration in (
        (ring, (80, 80), (40, 40), 2, 0, 8, 32, math.tau * 31 / 32),
        (flash, (128, 128), (64, 64), 1.5, 320, 8, 16, .34),
        (sparks, (144, 200), (38, 100), 1, 576, 7, 16, .34),
    ):
        for i in range(count):
            frame = Frame(size, origin, density)
            paint(frame, i * duration / (count - 1))
            atlas.paste(frame.finish(), (i % columns * size[0], top + i // columns * size[1]))
    atlas.save(ROOT / "System-Aegis/Assets/AegisCombat/projectile-effects.png", optimize=True)


if __name__ == "__main__":
    main()

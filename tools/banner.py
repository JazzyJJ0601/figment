"""Draw docs/images/banner.png."""
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H = 1600, 520
FONT = "/usr/share/fonts/inter/InterVariable.ttf"
NEON = [(224, 106, 166), (92, 200, 224), (154, 134, 232), (255, 184, 112)]
rng = random.Random(7)


def font(size, weight):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_axes([32, weight])
    return f


def layer():
    im = Image.new("RGB", (W, H))
    return im, ImageDraw.Draw(im)


img, d = layer()
for y in range(H):
    t = y / H
    d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip((9, 12, 26), (24, 22, 48))))

# Out-of-focus city lights
for radius, count, blur, power in ((95, 16, 34, .34), (42, 34, 12, .42), (14, 60, 4, .6)):
    glow, g = layer()
    for _ in range(count):
        x, y = rng.randrange(W), int(H * (0.45 + rng.random() * 0.6))
        r = int(radius * (0.6 + rng.random() * 0.7))
        g.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(c * power) for c in rng.choice(NEON)))
    img = ImageChops.screen(img, glow.filter(ImageFilter.GaussianBlur(blur)))

# Rain
rain, r = layer()
for _ in range(420):
    x, y, n = rng.randrange(-40, W), rng.randrange(-60, H), rng.randrange(18, 80)
    v = rng.randrange(18, 70)
    r.line([(x, y), (x + n * 0.16, y + n)], fill=(v, v + 6, v + 18), width=1)
img = ImageChops.screen(img, rain.filter(ImageFilter.GaussianBlur(0.6)))

# Name, glowing
title, sub = font(168, 700), font(38, 450)
glow, g = layer()
g.text((W / 2, 220), "figment", font=title, fill=(224, 106, 166), anchor="mm")
for blur in (46, 18):
    img = ImageChops.screen(img, glow.filter(ImageFilter.GaussianBlur(blur)))
d = ImageDraw.Draw(img)
d.text((W / 2, 220), "figment", font=title, fill=(250, 240, 250), anchor="mm")
d.text((W / 2, 358), "Imagine it. Then boot it.", font=sub, fill=(190, 205, 232), anchor="mm")
img.save("/figment/docs/images/banner.png", optimize=True)

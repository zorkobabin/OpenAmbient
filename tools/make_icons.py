"""Genera le icone di OpenAmbient (linee bianche su trasparente, poi colorate dall'app).
Uso: python tools/make_icons.py"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

S = 384            # disegno in grande e riduco: bordi morbidi
W = 22             # spessore linea
OUT = Path(__file__).resolve().parent.parent / "icons"
WHITE = (255, 255, 255, 255)


def canvas():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def rrect(d, box, r, w=W, fill=None):
    d.rounded_rectangle(box, r, outline=WHITE, width=w, fill=fill)


def line(d, pts, w=W):
    d.line(pts, fill=WHITE, width=w, joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=WHITE)


def dot(d, x, y, r):
    d.ellipse((x - r, y - r, x + r, y + r), fill=WHITE)


def lampadina(d):
    d.arc((92, 40, 292, 240), 140, 400, fill=WHITE, width=W)
    line(d, [(125, 213), (150, 262)]); line(d, [(259, 213), (234, 262)])
    line(d, [(150, 262), (234, 262)]); line(d, [(158, 298), (226, 298)]); line(d, [(172, 334), (212, 334)])
    d.arc((152, 110, 232, 190), 200, 340, fill=WHITE, width=14)


def bar(d):
    rrect(d, (156, 36, 228, 290), 30)
    line(d, [(192, 290), (192, 330)]); line(d, [(132, 340), (252, 340)])
    for y in (92, 152, 212):
        dot(d, 192, y, 12)


def strisce(d):
    pts = [(40 + i * 6, 192 + 70 * math.sin(i / 8.5)) for i in range(51)]
    line(d, pts)
    for i in range(3, 51, 8):
        x, y = pts[i]
        dot(d, x, y, 15)


def ventola(d):
    rrect(d, (44, 44, 340, 340), 50)
    cx = cy = 192
    for k in range(3):
        a = math.radians(k * 120)
        pts = []
        for t in range(0, 21):
            ang = a + t / 20 * 1.9
            r = 28 + t * 5.6
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        line(d, pts, 20)
    dot(d, cx, cy, 26)


def ram(d):
    rrect(d, (30, 112, 354, 262), 14)
    for x in (66, 136, 206, 276):
        rrect(d, (x, 144, x + 42, 200), 6, 14)
    for x in range(56, 340, 28):
        line(d, [(x, 262), (x, 296)], 10)
    d.rectangle((182, 250, 202, 300), fill=(0, 0, 0, 0))
    line(d, [(36, 112), (348, 112)], W)


def mouse(d):
    rrect(d, (116, 40, 268, 344), 76)
    line(d, [(192, 48), (192, 150)]); line(d, [(124, 150), (260, 150)])
    rrect(d, (180, 82, 204, 124), 10, 10, fill=WHITE)


def tastiera(d):
    rrect(d, (24, 102, 360, 282), 26)
    for row, y in enumerate((140, 184)):
        for i in range(7):
            x = 60 + i * 44 + (row * 18)
            if x < 330:
                rrect(d, (x, y, x + 26, y + 26), 6, 10)
    line(d, [(110, 240), (274, 240)], 22)


def gpu(d):
    rrect(d, (28, 96, 340, 268), 20)
    d.ellipse((60, 128, 168, 236), outline=WHITE, width=16)
    d.ellipse((196, 128, 304, 236), outline=WHITE, width=16)
    dot(d, 114, 182, 14); dot(d, 250, 182, 14)
    line(d, [(340, 120), (360, 120), (360, 300)]); line(d, [(80, 268), (80, 300), (220, 300)], 14)


def cpu(d):
    rrect(d, (96, 96, 288, 288), 22)
    rrect(d, (146, 146, 238, 238), 12, 16)
    for p in (132, 172, 212, 252):
        line(d, [(p, 52), (p, 96)], 14); line(d, [(p, 288), (p, 332)], 14)
        line(d, [(52, p), (96, p)], 14); line(d, [(288, p), (332, p)], 14)


def plafoniera(d):
    line(d, [(40, 60), (344, 60)])
    line(d, [(192, 60), (192, 110)])
    d.chord((62, 40, 322, 260), 0, 180, outline=WHITE, width=W)
    line(d, [(62, 150), (322, 150)])
    for x0, x1 in ((120, 96), (192, 192), (264, 288)):
        line(d, [(x0, 286), (x1, 340)], 16)


def terra(d):
    d.polygon([(132, 40), (252, 40), (290, 140), (94, 140)], outline=WHITE, width=W)
    line(d, [(192, 140), (192, 330)])
    line(d, [(122, 340), (262, 340)])


def tavolo(d):
    line(d, [(88, 340), (232, 340)])
    line(d, [(160, 340), (120, 214), (212, 120)])
    dot(d, 120, 214, 16)
    d.polygon([(196, 92), (268, 64), (324, 168), (252, 196)], outline=WHITE, width=W)
    line(d, [(276, 214), (300, 248)], 14)


ICONS = {"lampadina": lampadina, "bar": bar, "strisce": strisce, "ventola": ventola, "ram": ram,
         "mouse": mouse, "tastiera": tastiera, "gpu": gpu, "cpu": cpu, "plafoniera": plafoniera,
         "terra": terra, "tavolo": tavolo}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, fn in ICONS.items():
        img, d = canvas()
        fn(d)
        img.resize((96, 96), Image.LANCZOS).save(OUT / f"{name}.png")
    print("icone:", ", ".join(ICONS))

#!/usr/bin/env python3
"""Sleepy owl barista pouring a hilariously crooked latte heart.

A deterministic, stdlib-only storybook illustration rendered with a small
scanline rasterizer at 2x supersampling, then box-downsampled to 1024x1024
and written as a PNG. No fonts, no image libraries, no randomness beyond a
fixed-seed generator, so two runs are byte-identical.
"""
import math
import os
import struct
import zlib

SS = 2
W = 1024 * SS
H = 1024 * SS
BUF = bytearray(W * H * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def mix(a, b, t):
    return (clamp(a[0] + (b[0] - a[0]) * t),
            clamp(a[1] + (b[1] - a[1]) * t),
            clamp(a[2] + (b[2] - a[2]) * t))


def shade(c, f):
    return (clamp(c[0] * f), clamp(c[1] * f), clamp(c[2] * f))


# ---- palette: warm morning cafe, storybook browns, sage apron, terracotta mug
CREAM = (250, 238, 214)
PEACH = (246, 205, 160)
WALL_TOP = (252, 231, 196)
WALL_BOT = (238, 190, 140)
WOOD = (146, 92, 58)
WOOD_D = (110, 66, 40)
WOOD_L = (178, 122, 80)
OWL = (146, 98, 62)
OWL_D = (104, 66, 40)
OWL_DD = (76, 47, 29)
OWL_L = (190, 140, 96)
FACE = (250, 232, 200)
FACE_SH = (238, 208, 164)
BELLY = (244, 222, 184)
APRON = (74, 128, 116)
APRON_D = (52, 96, 88)
APRON_L = (108, 162, 148)
MUG = (196, 84, 62)
MUG_D = (156, 58, 42)
MUG_L = (226, 122, 92)
COFFEE = (96, 54, 32)
COFFEE_L = (130, 80, 48)
FOAM = (252, 240, 216)
MILK = (255, 250, 238)
STEEL = (196, 204, 208)
STEEL_D = (138, 150, 158)
STEEL_L = (232, 238, 240)
AMBER = (226, 150, 44)
INK = (48, 32, 24)
PINK = (244, 156, 140)
SAGE = (140, 168, 128)
GOLD = (238, 186, 92)


def span(y, x0, x1, color, alpha=1.0):
    if y < 0 or y >= H:
        return
    if x0 > x1:
        x0, x1 = x1, x0
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    base = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 0.999:
        BUF[base:base + n * 3] = bytes(color) * n
    else:
        ia = 1.0 - alpha
        r, g, b = color
        for i in range(base, base + n * 3, 3):
            BUF[i] = clamp(BUF[i] * ia + r * alpha)
            BUF[i + 1] = clamp(BUF[i + 1] * ia + g * alpha)
            BUF[i + 2] = clamp(BUF[i + 2] * ia + b * alpha)


def poly(points, color, alpha=1.0):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0, a0=0.0, a1=360.0):
    steps = max(20, min(64, int(max(rx, ry) / 3.5)))
    pts = []
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    if a1 - a0 < 359.9:
        pts.append((cx, cy))
    poly(pts, color, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, alpha)


def capsule(x1, y1, x2, y2, w, color, alpha=1.0):
    dx, dy = x2 - x1, y2 - y1
    d = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / d * w / 2, dx / d * w / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
    circle(x1, y1, w / 2, color, alpha)
    circle(x2, y2, w / 2, color, alpha)


def stroke(points, w, color, alpha=1.0):
    for i in range(len(points) - 1):
        capsule(points[i][0], points[i][1],
                points[i + 1][0], points[i + 1][1], w, color, alpha)


def bez(p0, p1, p2, p3, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def arc(cx, cy, rx, ry, a0, a1, w, color, alpha=1.0):
    pts = []
    steps = 30
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    stroke(pts, w, color, alpha)


def rrect(x0, y0, x1, y1, r, color, alpha=1.0):
    poly([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
          (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)], color, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x1 - r, y1 - r), (x0 + r, y1 - r)):
        circle(cx, cy, r, color, alpha)


def heart_points(cx, cy, size, rot_deg, squash=0.42):
    """A deliberately lopsided heart: fat left lobe, shy right lobe,
    tip dragged sideways. squash flattens it onto the coffee surface."""
    pts = []
    cr, sr = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    for i in range(90):
        t = 2 * math.pi * i / 90
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        if x < 0:
            x *= 1.32          # big sleepy lobe
            y += 1.6
        else:
            x *= 0.66          # small shy lobe
            y -= 0.8
        x += 2.6 * (-y / 17.0)  # tip leans like it is nodding off
        px = x * size / 16.0
        py = -y * size / 16.0 * squash
        pts.append((cx + px * cr - py * sr, cy + px * sr + py * cr))
    return pts


class LCG:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF


def background():
    for y in range(1024):
        t = y / 1023
        c = mix(WALL_TOP, WALL_BOT, t * t * 0.9 + t * 0.1)
        for yy in range(y * SS, (y + 1) * SS):
            span(yy, 0, W - 1, c)
    # faint wallpaper dots
    rng = LCG(1234567)
    for _ in range(260):
        x, y = rng.next() * 1024, rng.next() * 830
        circle(x, y, 3.2, (255, 244, 220), 0.35)
    # arched morning window, upper left
    arch = [(70, 540), (70, 250)]
    for i in range(25):
        a = math.pi - math.pi * i / 24
        arch.append((215 + 145 * math.cos(a), 250 - 165 * math.sin(a)))
    arch.append((360, 540))
    poly(arch, (255, 214, 150))
    inner = [(92, 540), (92, 258)]
    for i in range(25):
        a = math.pi - math.pi * i / 24
        inner.append((215 + 123 * math.cos(a), 258 - 145 * math.sin(a)))
    inner.append((338, 540))
    poly(inner, (255, 226, 170))
    circle(150, 215, 52, (255, 196, 96))          # rising sun
    circle(150, 215, 66, (255, 210, 120), 0.45)
    poly([(92, 470), (170, 400), (250, 455), (338, 405), (338, 540),
          (92, 540)], (196, 168, 120))             # soft hills
    poly([(92, 510), (200, 450), (338, 500), (338, 540), (92, 540)],
         (160, 150, 104))
    capsule(215, 118, 215, 540, 10, WOOD_D)        # window cross
    capsule(92, 330, 338, 330, 10, WOOD_D)
    stroke(arch + [arch[0]], 13, WOOD_D)
    # curtains
    poly([(76, 168), (130, 196), (114, 430), (76, 496)], (188, 96, 78))
    poly([(354, 168), (302, 196), (318, 430), (354, 496)], (188, 96, 78))
    for i in range(4):
        capsule(88 + i * 11, 170, 84 + i * 10, 440, 5, (164, 76, 60))
        capsule(344 - i * 11, 170, 348 - i * 10, 440, 5, (164, 76, 60))
    # shelf with cups, upper right (kept quiet)
    rrect(712, 238, 982, 256, 8, WOOD)
    rrect(712, 238, 982, 246, 6, WOOD_L)
    for cx, col in ((762, APRON), (838, MUG), (914, GOLD)):
        rrect(cx - 30, 186, cx + 30, 240, 9, col)
        arc(cx + 36, 212, 15, 17, -80, 80, 8, col)
        ellipse(cx, 188, 30, 7, shade(col, 0.78))
    # hanging lamp
    capsule(872, 0, 872, 74, 6, INK)
    poly([(812, 140), (932, 140), (900, 74), (844, 74)], APRON_D)
    ellipse(872, 142, 60, 12, GOLD)
    circle(872, 152, 17, (255, 226, 150))
    # bunting across the top
    stroke(bez((380, 26), (560, 96), (700, 96), (1010, 18)), 4, WOOD_D)
    cols = [MUG, GOLD, APRON, PINK, SAGE]
    for i in range(9):
        t = 0.06 + i * 0.105
        p = bez((380, 26), (560, 96), (700, 96), (1010, 18), 60)[int(t * 60)]
        poly([(p[0] - 24, p[1]), (p[0] + 24, p[1] + 4),
              (p[0] + 2, p[1] + 52)], cols[i % len(cols)])


def counter():
    poly([(0, 884), (1024, 884), (1024, 1024), (0, 1024)], WOOD)
    poly([(0, 884), (1024, 884), (1024, 908), (0, 908)], WOOD_L)
    capsule(0, 884, 1024, 884, 6, WOOD_D)
    for x in range(60, 1024, 150):
        capsule(x, 916, x - 14, 1024, 5, WOOD_D)
    rng = LCG(4242)
    for _ in range(46):                            # wood grain
        y = 922 + rng.next() * 92
        x = rng.next() * 900
        capsule(x, y, x + 60 + rng.next() * 90, y + rng.next() * 4 - 2,
                3, shade(WOOD, 0.86), 0.7)


def owl_body():
    # soft shadow behind the owl
    ellipse(448, 884, 300, 42, (196, 140, 96))
    # body
    ellipse(438, 690, 252, 262, OWL)
    ellipse(438, 700, 252, 252, OWL)
    # belly
    ellipse(430, 736, 168, 196, BELLY)
    # scalloped belly feathers
    for row in range(6):
        for col in range(5):
            cx = 322 + col * 54 + (27 if row % 2 else 0)
            cy = 612 + row * 44
            if (cx - 430) ** 2 / 150 ** 2 + (cy - 736) ** 2 / 180 ** 2 < 0.92:
                arc(cx, cy, 25, 17, 15, 165, 5, FACE_SH)
    # side feather shading
    for i in range(7):
        arc(238 + i * 4, 560 + i * 44, 34, 24, 100, 255, 7, OWL_D)
        arc(640 - i * 4, 560 + i * 44, 34, 24, -75, 80, 7, OWL_D)


def apron():
    # straps over the shoulders
    capsule(330, 528, 372, 622, 26, APRON_D)
    capsule(532, 528, 496, 622, 26, APRON_D)
    # bib + skirt, following the belly
    poly([(352, 596), (516, 596), (566, 760), (548, 892),
          (322, 892), (304, 760)], APRON)
    poly([(352, 596), (516, 596), (532, 680), (338, 680)], APRON_L)
    stroke([(352, 596), (516, 596), (566, 760), (548, 892),
            (322, 892), (304, 760), (352, 596)], 7, APRON_D)
    # waist ties with a bow at the side
    capsule(312, 726, 238, 762, 15, APRON_D)
    poly([(238, 762), (196, 728), (202, 782)], APRON)
    poly([(238, 762), (200, 800), (252, 806)], APRON)
    circle(238, 762, 13, APRON_D)
    # pocket with a tiny spoon and a heart patch
    rrect(382, 764, 492, 862, 16, APRON_D)
    rrect(392, 774, 482, 852, 12, APRON)
    capsule(458, 774, 476, 724, 9, STEEL_D)
    ellipse(480, 712, 13, 19, STEEL, rot=18)
    poly(heart_points(428, 818, 34, -8, squash=0.95), PINK)
    # stitching
    for x in range(330, 545, 26):
        capsule(x, 876, x + 13, 876, 4, CREAM)


def owl_head():
    # ruffled ear tufts
    for sgn, bx in ((-1, 268), (1, 596)):
        for i, (dx, dy, ln) in enumerate(((0, 0, 96), (34, 22, 76),
                                          (-30, 30, 66))):
            tipx = bx + sgn * (ln * 0.55 + dx * 0.4)
            tipy = 196 - ln * 0.62 + dy
            poly([(bx - 34, 252), (bx + 40, 238), (tipx, tipy)],
                 OWL_D if i else OWL)
    # head
    ellipse(434, 392, 244, 222, OWL)
    ellipse(434, 378, 244, 208, mix(OWL, OWL_L, 0.35))
    # one stray feather curling on top, mid-nod
    stroke(bez((470, 176), (500, 108), (566, 104), (574, 158)), 15, OWL_D)
    stroke(bez((470, 176), (500, 108), (566, 104), (574, 158)), 7, OWL_L)
    circle(574, 162, 13, OWL_D)
    # ruffled feather ticks around the crown
    rng = LCG(777)
    for i in range(13):
        a = math.radians(222 + i * 8.5 + rng.next() * 3)
        x1 = 434 + 232 * math.cos(a)
        y1 = 384 + 208 * math.sin(a)
        x2 = 434 + 250 * math.cos(a)
        y2 = 384 + 224 * math.sin(a)
        capsule(x1, y1, x2, y2, 9, OWL)
    # heart-shaped facial disc: two cream lobes
    ellipse(348, 400, 118, 128, FACE, rot=-9)
    ellipse(522, 400, 118, 128, FACE, rot=9)
    poly([(348, 470), (522, 470), (435, 588)], FACE)
    ellipse(348, 416, 104, 112, mix(FACE, (255, 244, 222), 0.5), rot=-9)
    ellipse(522, 416, 104, 112, mix(FACE, (255, 244, 222), 0.5), rot=9)
    # brow ridges: left droops, right lifts with effort
    stroke(bez((262, 318), (320, 288), (398, 292), (430, 326)), 17, OWL_D)
    stroke(bez((452, 314), (516, 278), (584, 288), (612, 330)), 17, OWL_D)
    # LEFT eye: half-shut, heavy lid, lashes, a sliver of amber
    ellipse(348, 402, 62, 58, (255, 252, 244))
    ellipse(352, 416, 34, 30, AMBER)
    ellipse(354, 420, 18, 17, INK)
    circle(342, 406, 8, (255, 255, 255))
    ellipse(348, 372, 66, 52, OWL_L)                     # drooping lid
    ellipse(348, 362, 62, 44, mix(OWL_L, FACE_SH, 0.45))
    arc(322, 386, 20, 13, 15, 165, 5, OWL)
    arc(372, 386, 20, 13, 15, 165, 5, OWL)
    stroke(bez((286, 408), (330, 436), (382, 434), (414, 404)), 10, INK)
    for i, dx in enumerate((-44, -16, 14, 42)):          # sleepy lashes
        capsule(348 + dx, 430 - abs(dx) * 0.18,
                348 + dx * 1.18, 452 - abs(dx) * 0.18, 7, INK)
    # RIGHT eye: wide open, staring down at the crooked heart
    ellipse(524, 398, 64, 66, (255, 252, 244))
    ellipse(542, 420, 38, 40, AMBER)
    ellipse(546, 426, 21, 22, INK)
    circle(532, 408, 11, (255, 255, 255))
    circle(556, 442, 5, (255, 255, 255))
    arc(524, 398, 64, 66, 180, 360, 9, INK)
    # blush
    ellipse(272, 478, 40, 22, PINK, 0.75, rot=-12)
    ellipse(600, 478, 40, 22, PINK, 0.75, rot=12)
    # tiny beak, tongue tip poking out in concentration
    poly([(404, 472), (466, 472), (435, 516)], (240, 158, 62))
    poly([(404, 472), (466, 472), (435, 492)], (248, 182, 92))
    capsule(435, 514, 435, 524, 6, (206, 116, 44))
    ellipse(462, 506, 17, 10, (244, 130, 140), rot=24)   # tongue tip
    # chin feather scallops
    for i in range(5):
        arc(362 + i * 37, 556, 19, 13, 10, 170, 5, FACE_SH)


def wings_and_pitcher():
    # left wing raised in a careful "steady..." gesture
    poly([(238, 620), (150, 540), (112, 622), (160, 740), (252, 764)],
         OWL_D)
    for i in range(4):
        capsule(150 + i * 8, 560 + i * 6, 196 + i * 14, 720, 7, OWL_DD)
    ellipse(196, 656, 58, 92, OWL, rot=18)
    # right wing reaching out, gripping the pitcher handle
    poly([(612, 612), (700, 540), (748, 586), (668, 700), (606, 700)],
         OWL_D)
    for i in range(4):
        capsule(640 + i * 22, 620 - i * 14, 626 + i * 20, 692, 7, OWL_DD)
    # steel milk pitcher, tilted mid-pour
    poly([(648, 452), (770, 420), (792, 540), (760, 622), (664, 622),
          (632, 540)], STEEL)
    poly([(648, 452), (706, 438), (700, 622), (664, 622), (632, 540)],
         STEEL_L)
    poly([(770, 420), (792, 540), (760, 622), (726, 622), (738, 452)],
         STEEL_D)
    ellipse(709, 438, 64, 17, STEEL_D, rot=-13)          # rim
    ellipse(709, 436, 54, 12, MILK, rot=-13)             # milk surface
    poly([(764, 428), (824, 462), (776, 492)], STEEL)    # spout
    poly([(764, 428), (824, 462), (788, 474)], STEEL_L)
    arc(640, 530, 34, 52, 95, 275, 15, STEEL_D)          # handle
    # wing fingers curled over the handle
    for i in range(3):
        ellipse(626 + i * 6, 500 + i * 34, 20, 15, OWL_D, rot=-24)
    # the careful milk stream, wobbling as the eyelid droops
    stream = bez((818, 468), (812, 544), (778, 606), (758, 668))
    stroke(stream, 14, MILK)
    stroke(bez((814, 472), (806, 546), (776, 608), (756, 664)), 5,
           (255, 255, 255))
    for x, y, r in ((772, 560, 7), (796, 512, 5), (724, 640, 6),
                    (758, 618, 4)):
        circle(x, y, r, MILK)


def mug():
    # saucer + shadow
    ellipse(742, 972, 252, 40, (196, 140, 96))
    ellipse(742, 958, 238, 38, CREAM)
    ellipse(742, 952, 196, 30, FACE_SH)
    # handle behind the body
    arc(934, 806, 66, 88, -78, 82, 34, MUG_D)
    arc(934, 806, 66, 88, -78, 82, 20, MUG)
    # body: big ceramic mug in the foreground
    poly([(548, 700), (936, 700), (916, 918), (872, 952), (612, 952),
          (568, 918)], MUG)
    poly([(548, 700), (652, 700), (640, 952), (612, 952), (568, 918)],
         MUG_L)
    poly([(852, 700), (936, 700), (916, 918), (872, 952), (838, 952)],
         MUG_D)
    # polka dots + a painted stripe
    for row, y in enumerate((782, 842, 900)):
        for i in range(6):
            x = 622 + i * 52 + (26 if row % 2 else 0)
            if x < 892:
                circle(x, y, 11, (255, 226, 196), 0.85)
    capsule(566, 742, 920, 742, 10, (255, 226, 196))
    # rim and coffee surface, tall enough for the heart to read
    ellipse(742, 700, 198, 72, MUG_D)
    ellipse(742, 695, 198, 72, (255, 240, 220))
    ellipse(742, 697, 178, 60, COFFEE)
    ellipse(700, 688, 120, 40, COFFEE_L, 0.8)
    # THE crooked heart: fat lobe, shy lobe, leaning tip. A coffee-dark
    # outline keeps the foam shape unmistakable even at thumbnail size.
    heart = heart_points(736, 700, 96, -13, squash=0.60)
    poly(heart, FOAM)
    stroke(heart + [heart[0]], 7, COFFEE)
    inner = heart_points(732, 698, 62, -13, squash=0.60)
    stroke(inner + [inner[0]], 6, (214, 164, 116))
    # one drip escaping from the shy lobe: the joke's full stop
    stroke(bez((812, 716), (848, 730), (868, 722), (878, 706)), 11, FOAM)
    circle(880, 704, 9, FOAM)
    circle(640, 728, 8, FOAM)                            # stray foam blob
    # milk splash crown where the stream lands, above the heart
    for dx, dy in ((-20, -10), (0, -18), (20, -10)):
        capsule(756, 664, 756 + dx, 664 + dy, 6, MILK)
        circle(756 + dx, 662 + dy, 5, MILK)
    # one faint steam curl at the mug's right edge, against bare wall
    pts = [(902 + 18 * math.sin(i / 20 * 4.2), 648 - i * 5.0)
           for i in range(21)]
    stroke(pts, 9, (255, 252, 246), 0.45)


def props():
    # little alarm clock on the counter: far too early o'clock
    ellipse(158, 934, 86, 20, (196, 140, 96))
    capsule(118, 916, 100, 952, 11, INK)
    capsule(198, 916, 216, 952, 11, INK)
    circle(158, 852, 74, MUG)
    circle(158, 852, 62, CREAM)
    for i in range(12):
        a = math.radians(i * 30)
        capsule(158 + 50 * math.cos(a), 852 + 50 * math.sin(a),
                158 + 57 * math.cos(a), 852 + 57 * math.sin(a), 5, INK)
    capsule(158, 852, 158, 812, 8, INK)                  # hour hand up
    capsule(158, 852, 190, 868, 6, MUG_D)                # minute hand
    circle(158, 852, 8, INK)
    circle(106, 786, 20, GOLD)                           # bells
    circle(210, 786, 20, GOLD)
    capsule(122, 800, 140, 822, 8, INK)
    capsule(194, 800, 176, 822, 8, INK)
    # croissant on a plate, untouched: coffee first
    ellipse(372, 962, 104, 24, CREAM)
    ellipse(372, 956, 82, 18, FACE_SH)
    for i, (dx, r) in enumerate(((-58, 26), (-28, 34), (4, 38),
                                 (36, 32), (62, 23))):
        ellipse(372 + dx, 934 - r * 0.35, r, r * 0.78,
                mix((222, 160, 92), (196, 124, 64), i / 4), rot=-14 + i * 7)
    for dx in (-28, 4, 36):
        arc(372 + dx, 920, 17, 24, -70, 80, 5, (168, 102, 52))
    # sleepy Zzz drifting from the drooping side of the head
    for cx, cy, s, w in ((622, 252, 28, 10), (668, 178, 38, 13),
                         (724, 96, 50, 16)):
        stroke([(cx - s / 2, cy - s / 2), (cx + s / 2, cy - s / 2),
                (cx - s / 2, cy + s / 2), (cx + s / 2, cy + s / 2)],
               w, (122, 108, 168), 0.9)


def grain_and_vignette():
    # paper grain: single supersampled pixels, blended in place (fast)
    rng = LCG(20261217)
    for _ in range(26000):
        x = int(rng.next() * (W - 2))
        y = int(rng.next() * (H - 2))
        c = (255, 250, 240) if rng.next() > 0.5 else (90, 60, 40)
        i = (y * W + x) * 3
        for j in (i, i + 3, i + W * 3, i + W * 3 + 3):
            BUF[j] = clamp(BUF[j] * 0.88 + c[0] * 0.12)
            BUF[j + 1] = clamp(BUF[j + 1] * 0.88 + c[1] * 0.12)
            BUF[j + 2] = clamp(BUF[j + 2] * 0.88 + c[2] * 0.12)
    # (the warm edge vignette is folded into downsample(), where every
    # output pixel is already being touched exactly once)


def downsample():
    out = bytearray(1024 * 1024 * 3)
    src = BUF
    stride = W * 3
    # per-axis vignette factors: 0.86 at the very edge, 1.0 past 190px in
    axis = []
    for i in range(1024):
        d = min(i, 1023 - i)
        axis.append(1.0 - 0.14 * max(0.0, 1.0 - d / 190.0) ** 2)
    for y in range(1024):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * 1024 * 3
        fy = axis[y]
        for x in range(1024):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            f = axis[x] if axis[x] < fy else fy
            out[o] = int(((src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2)
                          >> 2) * f)
            out[o + 1] = int(((src[i0 + 1] + src[i0 + 4] + src[i1 + 1]
                               + src[i1 + 4] + 2) >> 2) * f)
            out[o + 2] = int(((src[i0 + 2] + src[i0 + 5] + src[i1 + 2]
                               + src[i1 + 5] + 2) >> 2) * f)
            o += 3
    return out


def write_png(path, rgb):
    raw = bytearray()
    row = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)


def main():
    background()
    owl_body()
    apron()
    owl_head()
    wings_and_pitcher()
    counter()
    mug()
    props()
    grain_and_vignette()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample())


if __name__ == "__main__":
    main()

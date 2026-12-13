#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

A deterministic, standard-library-only program that draws a 1024x1024 PNG
to /output/entry.png: inside a fridge at 3 a.m., the food has thrown a
surprise birthday party for the mystery leftovers nobody dares open. The
guest of honour (a cheerful green blob in a lidded container marked "?")
is delighted; the milk carton wears a clothespin on its nose, the cheese
wedge pinches its nose shut, and the tomato fans the smell away.

The illustration is rasterized from scratch at runtime: a small span-fill
rasterizer (rects, rounded rects, ellipses, polygons, thick lines, arcs,
alpha glow) renders the scene at 2x supersampling, box-downsamples to
1024x1024, and writes the PNG with zlib/struct. No third-party packages,
no network, no randomness: byte-identical output on every run.
"""

import binascii
import math
import os
import struct
import zlib

# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------

INK = (27, 39, 53)            # cartoon outline
NAVY = (13, 20, 38)           # night background
NAVY_DEEP = (8, 13, 26)       # floor shadow
STAR = (210, 224, 245)
MOON = (250, 224, 150)
CREAM = (253, 246, 227)
FRIDGE = (199, 226, 232)
FRIDGE_DOOR = (216, 238, 242)
DOOR_PANEL = (232, 246, 248)
INTERIOR = (233, 244, 238)
GLOW_WARM = (255, 244, 196)
CRISPER = (188, 221, 228)
CRISPER_HANDLE = (168, 205, 214)
SHELF = (188, 221, 228)
FLOOR_SHADOW = (203, 227, 220)
LAMP = (255, 214, 90)
LAMP_RAY = (245, 183, 49)
PINK = (242, 125, 155)
PINK_LIGHT = (247, 168, 184)
RED = (232, 84, 104)
RED_DEEP = (214, 62, 84)
YELLOW = (245, 183, 49)
TEAL = (32, 178, 170)
GREEN_FLAG = (110, 190, 110)
STREAMER = (90, 180, 90)
JAM = (242, 125, 155)
JAM_LID = (232, 84, 104)
TUB = (168, 205, 235)
TUB_LID = (110, 168, 220)
SLEEP_Z = (120, 140, 180)
MILK_BODY = (252, 252, 250)
MILK_GABLE = (226, 240, 248)
MILK_GABLE_SHADE = (198, 224, 238)
MILK_LABEL = (84, 150, 235)
SKIN = (250, 214, 170)
BLOB = (111, 168, 67)
BLOB_SPOT = (86, 140, 52)
CHEEK = (244, 150, 150)
MOUTH = (120, 50, 50)
TONGUE = (232, 120, 130)
PURPLE = (139, 92, 246)
CONTAINER = (222, 234, 222)
CONTAINER_RIM = (205, 226, 214)
CONTENTS = (150, 180, 110)
CONTENTS_SPOT = (128, 160, 92)
CHEESE = (250, 197, 66)
CHEESE_HOLE = (238, 170, 40)
TOMATO = (229, 72, 77)
TOMATO_HILITE = (244, 120, 120)
FAN = (168, 205, 235)
CAKE = (247, 168, 184)
CAKE_TOP = (253, 246, 227)
FLAME = (250, 160, 50)
FLAME_CORE = (255, 220, 110)
CANDLE_GLOW = (255, 200, 90)
WHITE = (255, 255, 255)

SS = 2          # supersampling factor
SIZE = 1024     # final image is SIZE x SIZE


def lerp_color(a, b, t):
    """Linear interpolation between two RGB tuples."""
    return (
        int(a[0] + (b[0] - a[0]) * t + 0.5),
        int(a[1] + (b[1] - a[1]) * t + 0.5),
        int(a[2] + (b[2] - a[2]) * t + 0.5),
    )


# --------------------------------------------------------------------------
# Rasterizer: span fills on an RGB bytearray, design coords scaled by SS
# --------------------------------------------------------------------------

class Canvas:
    def __init__(self, size=SIZE, ss=SS):
        self.ss = ss
        self.w = size * ss
        self.px = bytearray(self.w * self.w * 3)
        self.clip = (0, 0, self.w, self.w)

    # -- low level ---------------------------------------------------------

    def fill_background(self, color):
        self.px[:] = bytes(color) * (self.w * self.w)

    def set_clip(self, x, y, w, h):
        """Restrict drawing to a design-space rectangle."""
        s = self.ss
        self.clip = (int(x * s), int(y * s), int((x + w) * s), int((y + h) * s))

    def clear_clip(self):
        self.clip = (0, 0, self.w, self.w)

    def _span(self, y, x0, x1, colbytes):
        cx0, cy0, cx1, cy1 = self.clip
        if y < cy0 or y >= cy1:
            return
        if x0 < cx0:
            x0 = cx0
        if x1 > cx1:
            x1 = cx1
        if x1 <= x0:
            return
        base = (y * self.w + x0) * 3
        self.px[base:base + (x1 - x0) * 3] = colbytes * (x1 - x0)

    def _dev(self, v):
        return int(round(v * self.ss))

    # -- filled shapes -----------------------------------------------------

    def rect(self, x, y, w, h, color):
        s = self.ss
        x0, y0 = self._dev(x), self._dev(y)
        x1, y1 = self._dev(x + w), self._dev(y + h)
        cb = bytes(color)
        for row in range(y0, y1):
            self._span(row, x0, x1, cb)

    def rrect(self, x, y, w, h, r, color):
        s = self.ss
        x0, y0 = self._dev(x), self._dev(y)
        x1, y1 = self._dev(x + w), self._dev(y + h)
        rad = min(self._dev(r), (x1 - x0) // 2, (y1 - y0) // 2)
        cb = bytes(color)
        for row in range(y0, y1):
            if row < y0 + rad:
                dy = (y0 + rad) - row - 0.5
                inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
            elif row >= y1 - rad:
                dy = row - (y1 - rad) + 0.5
                inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
            else:
                inset = 0.0
            self._span(row, x0 + int(inset), x1 - int(inset), cb)

    def ellipse(self, cx, cy, rx, ry, color):
        ccx, ccy = self._dev(cx), self._dev(cy)
        rrx, rry = self._dev(rx), self._dev(ry)
        if rrx <= 0 or rry <= 0:
            return
        cb = bytes(color)
        for row in range(ccy - rry, ccy + rry + 1):
            t = (row - ccy) / rry
            if t < -1.0 or t > 1.0:
                continue
            dx = rrx * math.sqrt(1.0 - t * t)
            self._span(row, int(ccx - dx), int(ccx + dx) + 1, cb)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def poly(self, points, color):
        pts = [(self._dev(px), self._dev(py)) for px, py in points]
        ys = [p[1] for p in pts]
        cb = bytes(color)
        n = len(pts)
        for row in range(min(ys), max(ys) + 1):
            nodes = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if y_a == y_b:
                    continue
                if (y_a <= row < y_b) or (y_b <= row < y_a):
                    t = (row - y_a) / (y_b - y_a)
                    nodes.append(x_a + t * (x_b - x_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(row, int(nodes[i]), int(nodes[i + 1]) + 1, cb)

    # -- strokes -----------------------------------------------------------

    def line(self, x1, y1, x2, y2, width, color):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length == 0:
            self.circle(x1, y1, width / 2.0, color)
            return
        nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
        self.poly(
            [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
            color,
        )
        self.circle(x1, y1, width / 2.0, color)
        self.circle(x2, y2, width / 2.0, color)

    def polyline(self, points, width, color):
        for i in range(len(points) - 1):
            self.line(points[i][0], points[i][1],
                      points[i + 1][0], points[i + 1][1], width, color)

    def arc(self, cx, cy, r, a0, a1, width, color):
        """Stroked arc; angles in degrees, 0 = east, clockwise (y down)."""
        sweep = abs(a1 - a0)
        steps = max(4, int(sweep * r / 90.0))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, color)

    def ellipse_outline(self, cx, cy, rx, ry, width, color):
        steps = max(16, int((rx + ry) * 1.2))
        pts = []
        for i in range(steps + 1):
            a = 2.0 * math.pi * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    # -- outlined shapes (dark shell, then fill) ---------------------------

    def orrect(self, x, y, w, h, r, fill, lw=5, outline=INK):
        self.rrect(x - lw, y - lw, w + 2 * lw, h + 2 * lw, r + lw, outline)
        self.rrect(x, y, w, h, r, fill)

    def oellipse(self, cx, cy, rx, ry, fill, lw=5, outline=INK):
        self.ellipse(cx, cy, rx + lw, ry + lw, outline)
        self.ellipse(cx, cy, rx, ry, fill)

    def ocircle(self, cx, cy, r, fill, lw=5, outline=INK):
        self.oellipse(cx, cy, r, r, fill, lw, outline)

    def opoly(self, points, fill, lw=5, outline=INK):
        self.poly(points, fill)
        n = len(points)
        for i in range(n):
            a = points[i]
            b = points[(i + 1) % n]
            self.line(a[0], a[1], b[0], b[1], lw, outline)

    # -- glow --------------------------------------------------------------

    def glow_concentric(self, cx, cy, rx, ry, base, peak, steps=30):
        """Posterized radial gradient of solid ellipses (behind content)."""
        for i in range(steps):
            t = i / float(steps - 1)
            shrink = 1.0 - 0.92 * t
            color = lerp_color(base, peak, t * t)
            self.ellipse(cx, cy, rx * shrink, ry * shrink, color)

    def glow_alpha(self, cx, cy, rx, ry, color, max_alpha):
        """True alpha radial glow, per-pixel over its bounding box."""
        s = self.ss
        ccx, ccy = self._dev(cx), self._dev(cy)
        rrx, rry = self._dev(rx), self._dev(ry)
        cr, cg, cb = color
        px = self.px
        w = self.w
        for row in range(ccy - rry, ccy + rry + 1):
            if row < 0 or row >= w:
                continue
            ty = (row - ccy) / rry
            ty2 = ty * ty
            if ty2 >= 1.0:
                continue
            dx = int(rrx * math.sqrt(1.0 - ty2))
            base = row * w * 3
            for col in range(ccx - dx, ccx + dx + 1):
                if col < 0 or col >= w:
                    continue
                tx = (col - ccx) / rrx
                d2 = tx * tx + ty2
                if d2 >= 1.0:
                    continue
                fall = 1.0 - d2
                alpha = max_alpha * fall * fall
                idx = base + col * 3
                px[idx] = int(px[idx] + (cr - px[idx]) * alpha)
                px[idx + 1] = int(px[idx + 1] + (cg - px[idx + 1]) * alpha)
                px[idx + 2] = int(px[idx + 2] + (cb - px[idx + 2]) * alpha)

    # -- text (tiny 5x7 block glyphs) --------------------------------------

    def text(self, string, cx, cy, scale, color):
        glyph_w = 5 * scale
        gap = 2 * scale
        total = len(string) * glyph_w + (len(string) - 1) * gap
        x = cx - total / 2.0
        y = cy - 7 * scale / 2.0
        for ch in string:
            rows = GLYPHS[ch]
            for ry, row in enumerate(rows):
                for rx, bit in enumerate(row):
                    if bit == "1":
                        self.rect(x + rx * scale, y + ry * scale,
                                  scale, scale, color)
            x += glyph_w + gap

    # -- output ------------------------------------------------------------

    def downsample(self):
        """Box-downsample the supersampled buffer to SIZE x SIZE RGB."""
        s = self.ss
        w = self.w
        out_size = w // s
        px = self.px
        out = bytearray(out_size * out_size * 3)
        area = s * s
        for oy in range(out_size):
            row0 = oy * s * w * 3
            obase = oy * out_size * 3
            for ox in range(out_size):
                r = g = b = 0
                col0 = ox * s * 3
                for dy in range(s):
                    idx = row0 + dy * w * 3 + col0
                    for _ in range(s):
                        r += px[idx]
                        g += px[idx + 1]
                        b += px[idx + 2]
                        idx += 3
                oidx = obase + ox * 3
                out[oidx] = r // area
                out[oidx + 1] = g // area
                out[oidx + 2] = b // area
        return bytes(out)


GLYPHS = {
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
}


def write_png(path, size, rgb):
    """Write an 8-bit RGB PNG using only zlib/struct/binascii."""
    raw = bytearray()
    stride = size * 3
    for y in range(size):
        raw.append(0)  # filter type: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


# --------------------------------------------------------------------------
# Scene pieces
# --------------------------------------------------------------------------

def draw_background(c):
    c.fill_background(NAVY)
    stars = [
        (52, 300), (70, 520), (44, 760), (88, 900), (60, 150),
        (980, 300), (990, 560), (972, 820), (300, 36), (560, 28),
        (760, 40), (150, 40), (36, 430), (996, 160), (920, 962),
        (210, 982), (640, 986), (84, 640), (988, 700), (420, 44),
    ]
    for i, (sx, sy) in enumerate(stars):
        c.circle(sx, sy, 3.2 if i % 3 else 2.2, STAR)
    # a few four-point sparkles
    for sx, sy in ((66, 380), (972, 430), (880, 52)):
        c.line(sx - 9, sy, sx + 9, sy, 3.4, STAR)
        c.line(sx, sy - 9, sx, sy + 9, 3.4, STAR)
    # crescent moon, top right
    c.circle(946, 80, 36, MOON)
    c.circle(968, 64, 32, NAVY)
    # floor shadow under the fridge
    c.ellipse(528, 970, 438, 27, NAVY_DEEP)


def draw_clock(c):
    cx, cy, r = 108, 108, 64
    c.ocircle(cx, cy, r, CREAM, lw=6)
    for i in range(12):
        a = math.radians(i * 30)
        x1 = cx + (r - 13) * math.sin(a)
        y1 = cy - (r - 13) * math.cos(a)
        x2 = cx + (r - 5) * math.sin(a)
        y2 = cy - (r - 5) * math.cos(a)
        c.line(x1, y1, x2, y2, 4, INK)
    c.line(cx, cy, cx, cy - 42, 7, INK)          # minute hand: 12
    c.line(cx, cy, cx + 34, cy, 8, RED_DEEP)     # hour hand: 3 a.m.
    c.circle(cx, cy, 7, INK)


def draw_fridge_shell(c):
    # open door on the right (drawn first, body overlaps its hinge edge)
    c.opoly([(856, 92), (962, 128), (962, 918), (856, 954)],
            FRIDGE_DOOR, lw=6)
    c.opoly([(880, 152), (940, 174), (940, 870), (880, 894)],
            DOOR_PANEL, lw=4)
    # door shelves
    c.line(880, 348, 940, 366, 5, INK)
    c.line(880, 578, 940, 594, 5, INK)
    # bottles on the door shelves, watching the party
    c.orrect(898, 240, 34, 94, 12, RED, lw=4)
    c.orrect(907, 218, 16, 24, 5, RED_DEEP, lw=4)
    c.circle(906, 288, 4.5, INK)
    c.circle(924, 288, 4.5, INK)
    c.orrect(898, 466, 34, 100, 12, YELLOW, lw=4)
    c.orrect(907, 442, 16, 26, 5, YELLOW, lw=4)
    c.arc(906, 520, 7, 15, 165, 4, INK)          # sleepy eyes
    c.arc(924, 520, 7, 15, 165, 4, INK)
    c.orrect(896, 692, 38, 94, 12, GREEN_FLAG, lw=4)
    c.circle(907, 736, 4.5, INK)
    c.circle(923, 736, 4.5, INK)

    # main body and interior cavity
    c.orrect(118, 66, 742, 892, 40, FRIDGE, lw=6)
    c.orrect(146, 94, 686, 712, 26, INTERIOR, lw=5)
    # warm light spilling from the lamp, clipped to the cavity
    c.set_clip(146, 94, 686, 712)
    c.glow_concentric(489, 320, 420, 390, INTERIOR, GLOW_WARM, steps=30)
    c.clear_clip()
    # crisper drawer
    c.orrect(176, 828, 626, 100, 22, CRISPER, lw=5)
    c.orrect(424, 862, 130, 20, 10, CRISPER_HANDLE, lw=4)


def draw_lamp(c):
    for i, spread in enumerate((-64, -32, 0, 32, 64)):
        c.line(489 + spread * 0.45, 158, 489 + spread, 208, 6, LAMP_RAY)
    c.orrect(447, 108, 84, 30, 15, LAMP, lw=5)


def draw_top_shelf(c):
    # sleeping jam jar, left
    c.orrect(198, 208, 82, 100, 18, JAM, lw=5)
    c.orrect(210, 186, 58, 28, 9, JAM_LID, lw=5)
    c.rect(214, 226, 12, 62, PINK_LIGHT)
    c.arc(224, 262, 10, 15, 165, 4.5, INK)
    c.arc(256, 262, 10, 15, 165, 4.5, INK)
    c.arc(240, 282, 9, 25, 155, 4.5, INK)
    c.text("Z", 304, 212, 3.4, SLEEP_Z)
    c.text("Z", 330, 176, 4.6, SLEEP_Z)
    # sleeping tub, right
    c.opoly([(700, 240), (792, 240), (782, 308), (710, 308)], TUB, lw=5)
    c.orrect(692, 214, 108, 30, 11, TUB_LID, lw=5)
    c.arc(728, 276, 10, 15, 165, 4.5, INK)
    c.arc(762, 276, 10, 15, 165, 4.5, INK)
    c.text("Z", 664, 204, 3.8, SLEEP_Z)
    # shelf board
    c.orrect(146, 306, 686, 15, 6, SHELF, lw=4)


def draw_bunting(c):
    x0, x1, y_top, sag = 150, 830, 350, 36

    def string_y(t):
        return y_top + sag * math.sin(math.pi * t)

    pts = []
    for i in range(41):
        t = i / 40.0
        pts.append((x0 + (x1 - x0) * t, string_y(t)))
    c.polyline(pts, 4, INK)
    colors = [RED, YELLOW, TEAL, PINK, GREEN_FLAG,
              RED, YELLOW, TEAL, PINK]
    flag_w, flag_h = 58, 64
    for i, color in enumerate(colors):
        t = (i + 0.5) / len(colors)
        cx = x0 + (x1 - x0) * t
        cy = string_y(t)
        c.opoly([(cx - flag_w / 2, cy), (cx + flag_w / 2, cy),
                 (cx, cy + flag_h)], color, lw=4)
    # curling streamers either side of the guest of honour
    for base_x, phase in ((398, 0.0), (622, 2.1)):
        pts = []
        for i in range(25):
            t = i / 24.0
            pts.append((base_x + 17 * math.sin(phase + t * 9.0),
                        362 + t * 158))
        c.polyline(pts, 12, INK)
        c.polyline(pts, 7, STREAMER)
    # confetti dashes and dots
    confetti = [
        (352, 430, RED, 24), (668, 428, TEAL, -20), (330, 540, YELLOW, 40),
        (692, 536, PINK, 15), (300, 452, TEAL, -35), (724, 452, YELLOW, 30),
        (452, 352, PINK, 10), (580, 348, RED, -14),
    ]
    for cx, cy, color, ang in confetti:
        a = math.radians(ang)
        c.line(cx - 11 * math.cos(a), cy - 11 * math.sin(a),
               cx + 11 * math.cos(a), cy + 11 * math.sin(a), 7, color)
    for cx, cy, color in ((372, 486, YELLOW), (652, 490, RED),
                          (318, 596, PINK), (706, 600, TEAL)):
        c.circle(cx, cy, 6, color)


def draw_floor_shadows(c):
    for cx, rx in ((254, 92), (512, 178), (796, 82), (712, 64)):
        c.ellipse(cx, 800, rx, 13, FLOOR_SHADOW)


def draw_milk(c):
    # feet and stick arms (behind the carton)
    c.ellipse(218, 797, 27, 12, INK)
    c.ellipse(292, 797, 27, 12, INK)
    c.line(194, 656, 152, 722, 13, INK)
    c.line(194, 656, 152, 722, 8, SKIN)
    c.ocircle(150, 726, 11, SKIN, lw=4)
    c.line(316, 646, 360, 620, 13, INK)
    c.line(316, 646, 360, 620, 8, SKIN)
    c.ocircle(363, 618, 11, SKIN, lw=4)
    # carton body and gable top
    c.orrect(188, 528, 132, 268, 10, MILK_BODY, lw=6)
    c.opoly([(188, 530), (254, 446), (320, 530)], MILK_GABLE, lw=6)
    c.poly([(254, 446), (320, 530), (254, 530)], MILK_GABLE_SHADE)
    c.line(254, 446, 254, 530, 4, INK)
    c.line(254, 446, 320, 530, 6, INK)
    c.line(188, 530, 320, 530, 6, INK)
    # party hat perched on the gable
    c.opoly([(204, 462), (272, 448), (212, 364)], TEAL, lw=5)
    c.line(224, 424, 254, 417, 11, YELLOW)
    c.ocircle(212, 358, 13, YELLOW, lw=4)
    # worried face, eyes glancing toward the blob
    c.ocircle(228, 592, 17, WHITE, lw=4)
    c.ocircle(282, 592, 17, WHITE, lw=4)
    c.circle(237, 595, 7.5, INK)
    c.circle(291, 595, 7.5, INK)
    c.line(206, 574, 244, 560, 6.5, INK)     # worried brows, inner ends up
    c.line(304, 574, 266, 560, 6.5, INK)
    # clothespin clamped on the nose
    c.orrect(242, 594, 11, 50, 5, YELLOW, lw=4)
    c.orrect(258, 594, 11, 50, 5, YELLOW, lw=4)
    c.ocircle(255, 618, 7, CREAM, lw=3.5)
    c.arc(255, 670, 13, 205, 335, 5, INK)    # queasy frown
    # label
    c.orrect(192, 688, 124, 58, 10, MILK_LABEL, lw=4)
    c.text("MILK", 254, 717, 4.2, WHITE)


def draw_blob(c):
    # glass container with murky contents
    c.orrect(358, 578, 308, 218, 20, CONTAINER, lw=6)
    c.rrect(372, 660, 280, 122, 16, CONTENTS)
    for sx, sy, sr in ((430, 730, 17), (540, 756, 13), (606, 716, 11),
                       (486, 700, 9)):
        c.ellipse(sx, sy, sr, sr * 0.72, CONTENTS_SPOT)
    # the famous label
    c.orrect(398, 644, 96, 96, 14, CREAM, lw=5)
    c.text("?", 446, 692, 9.5, RED_DEEP)
    # raised arms (behind the body)
    c.polyline([(420, 502), (362, 448), (342, 396)], 32, INK)
    c.polyline([(420, 502), (362, 448), (342, 396)], 24, BLOB)
    c.ocircle(340, 390, 20, BLOB, lw=5)
    c.polyline([(604, 502), (662, 448), (682, 396)], 32, INK)
    c.polyline([(604, 502), (662, 448), (682, 396)], 24, BLOB)
    c.ocircle(684, 390, 20, BLOB, lw=5)
    # body
    c.oellipse(512, 496, 116, 122, BLOB, lw=6)
    for sx, sy, sr in ((448, 566, 14), (580, 552, 11), (544, 592, 9),
                       (462, 446, 8), (574, 448, 7)):
        c.circle(sx, sy, sr, BLOB_SPOT)
    # delighted face
    c.ocircle(474, 480, 21, WHITE, lw=5)
    c.ocircle(550, 480, 21, WHITE, lw=5)
    c.circle(474, 471, 9.5, INK)
    c.circle(550, 471, 9.5, INK)
    c.circle(470, 467, 3.2, WHITE)
    c.circle(546, 467, 3.2, WHITE)
    c.ellipse(436, 524, 16, 11, CHEEK)
    c.ellipse(588, 524, 16, 11, CHEEK)
    c.ellipse(512, 530, 30, 21, MOUTH)       # open smile...
    c.rect(480, 506, 64, 24, BLOB)           # ...top half covered
    c.ellipse(512, 541, 16, 8, TONGUE)
    c.arc(512, 530, 30, 18, 162, 5.5, INK)
    # party hat
    c.opoly([(464, 400), (560, 400), (527, 300)], PURPLE, lw=5)
    c.line(489, 360, 547, 360, 12, PINK)
    c.ocircle(529, 294, 15, PINK, lw=5)
    # container rim in front of the belly: he really is inside
    c.orrect(350, 564, 324, 34, 14, CONTAINER_RIM, lw=5)
    # little feet dangling over the rim
    c.orrect(446, 592, 27, 46, 12, BLOB, lw=5)
    c.orrect(552, 592, 27, 46, 12, BLOB, lw=5)
    # gift box held out to the left
    c.ellipse_outline(392, 530, 15, 11, 6, RED_DEEP)
    c.ellipse_outline(430, 530, 15, 11, 6, RED_DEEP)
    c.orrect(372, 558, 78, 68, 8, PINK_LIGHT, lw=5)
    c.orrect(365, 542, 92, 25, 8, PINK, lw=5)
    c.rect(402, 542, 17, 84, RED)


def draw_cheese(c):
    c.ellipse(810, 798, 25, 11, INK)         # foot
    c.opoly([(724, 792), (848, 792), (848, 548)], CHEESE, lw=6)
    for hx, hy, hr in ((812, 722, 20), (792, 768, 13), (826, 648, 11)):
        c.ocircle(hx, hy, hr, CHEESE_HOLE, lw=4)
    # face near the top corner, eyes watering toward the blob
    c.ocircle(792, 622, 13, WHITE, lw=4)
    c.ocircle(830, 622, 13, WHITE, lw=4)
    c.circle(787, 620, 6, INK)
    c.circle(825, 620, 6, INK)
    c.line(776, 606, 802, 594, 6, INK)       # worried brows
    c.line(844, 606, 820, 594, 6, INK)
    # arm up, hand pinching the nose shut
    c.polyline([(766, 706), (792, 676), (806, 654)], 15, INK)
    c.polyline([(766, 706), (792, 676), (806, 654)], 10, CHEESE)
    c.ocircle(809, 650, 12, CHEESE, lw=4)
    c.line(802, 642, 798, 632, 4.5, INK)     # pinching fingers
    c.line(815, 642, 819, 632, 4.5, INK)
    c.arc(812, 686, 11, 205, 335, 5, INK)    # grimace
    # party hat on the top corner
    c.opoly([(802, 582), (858, 560), (844, 470)], RED, lw=5)
    c.line(820, 528, 852, 518, 10, TEAL)
    c.ocircle(845, 463, 12, TEAL, lw=4)


def draw_tomato(c):
    c.ellipse(688, 797, 19, 9, INK)
    c.ellipse(736, 797, 19, 9, INK)
    # fanning arm and paper fan (behind the body edge)
    c.line(674, 754, 634, 708, 13, INK)
    c.line(674, 754, 634, 708, 8, SKIN)
    c.opoly([(632, 706), (594, 664), (622, 638), (654, 676)], FAN, lw=4)
    c.line(632, 706, 608, 652, 3.5, INK)
    c.line(632, 706, 638, 654, 3.5, INK)
    c.ocircle(632, 706, 10, SKIN, lw=4)
    c.arc(664, 664, 30, 200, 300, 5, FAN)    # wafted air
    c.arc(676, 656, 44, 205, 295, 5, FAN)
    # body
    c.ocircle(712, 742, 50, TOMATO, lw=6)
    c.ellipse(690, 714, 15, 9, TOMATO_HILITE)
    # unimpressed face
    c.ocircle(694, 736, 11, WHITE, lw=4)
    c.ocircle(726, 736, 11, WHITE, lw=4)
    c.circle(690, 732, 5, INK)
    c.circle(722, 732, 5, INK)
    c.line(680, 716, 704, 724, 5.5, INK)
    c.line(740, 716, 716, 724, 5.5, INK)
    c.arc(710, 766, 12, 205, 335, 5, INK)    # frown
    # tiny party hat
    c.opoly([(686, 702), (732, 702), (714, 646)], YELLOW, lw=5)
    c.line(697, 678, 725, 678, 9, RED)
    c.ocircle(714, 640, 10, RED, lw=4)


def draw_cake(c):
    c.glow_alpha(575, 706, 128, 112, CANDLE_GLOW, 0.36)
    # plate
    c.oellipse(575, 820, 98, 17, WHITE, lw=5)
    c.ellipse(575, 818, 68, 10, DOOR_PANEL)
    # cake
    c.orrect(503, 758, 144, 56, 12, CAKE, lw=5)
    c.rrect(509, 762, 132, 18, 8, CAKE_TOP)
    for dx in (528, 562, 596, 628):
        c.circle(dx, 796, 8, RED)
    # candle and flame
    c.orrect(567, 706, 16, 54, 6, TEAL, lw=4)
    c.line(569, 722, 581, 714, 4, WHITE)
    c.line(569, 742, 581, 734, 4, WHITE)
    c.line(575, 706, 575, 696, 4, INK)
    c.oellipse(575, 684, 11, 18, FLAME, lw=4)
    c.ellipse(575, 690, 5.5, 10, FLAME_CORE)


def draw_scene(c):
    draw_background(c)
    draw_fridge_shell(c)
    draw_lamp(c)
    draw_top_shelf(c)
    draw_bunting(c)
    draw_floor_shadows(c)
    draw_milk(c)
    draw_blob(c)
    draw_cheese(c)
    draw_tomato(c)
    draw_cake(c)
    draw_clock(c)      # overlaps the fridge corner, so it goes last


def main():
    canvas = Canvas()
    draw_scene(canvas)
    rgb = canvas.downsample()
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png", SIZE, rgb)


if __name__ == "__main__":
    main()

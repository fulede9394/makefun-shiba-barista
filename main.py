#!/usr/bin/env python3
"""The Shiba Barista: latte art, poured with total concentration.

A row-buffer framebuffer (one bytearray per scanline) at twice the
final resolution, averaged down to 1024x1024. Standard library only;
the cafe signage is blank shapes, so the picture carries no lettering.
"""
import math
import os
import struct
import zlib

FINAL = 1024
ZOOM = 2
PALETTE = {
    "wall": (240, 226, 200), "wall_deep": (226, 206, 172),
    "teal": (64, 128, 128), "teal_dark": (46, 100, 102),
    "wood": (176, 122, 80), "wood_dark": (146, 98, 62),
    "tan": (232, 164, 96), "tan_dark": (206, 132, 68),
    "cream": (255, 246, 230), "ink": (66, 48, 40),
    "red": (206, 76, 76), "steel": (188, 198, 206),
    "steel_dark": (140, 152, 162), "milk": (255, 252, 244),
    "latte": (196, 140, 92), "coffee": (120, 76, 46),
}


class Frame:
    def __init__(self):
        self.side = FINAL * ZOOM
        self.rows = [bytearray(self.side * 3) for _ in range(self.side)]

    def hline(self, y, x0, x1, colour):
        if not 0 <= y < self.side:
            return
        x0, x1 = max(0, x0), min(self.side, x1)
        if x1 > x0:
            self.rows[y][x0 * 3:x1 * 3] = bytes(colour) * (x1 - x0)

    def box(self, x, y, w, h, colour):
        for row in range(int(y * ZOOM), int((y + h) * ZOOM)):
            self.hline(row, int(x * ZOOM), int((x + w) * ZOOM), colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        for row in range(int((cy - ry) * ZOOM), int((cy + ry) * ZOOM) + 1):
            dy = (row / ZOOM - cy) / ry
            if abs(dy) < 1:
                dx = rx * math.sqrt(1 - dy * dy)
                self.hline(row, int((cx - dx) * ZOOM), int((cx + dx) * ZOOM), colour)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def polygon(self, points, colour):
        lo = int(min(y for _, y in points) * ZOOM)
        hi = int(max(y for _, y in points) * ZOOM)
        ring = list(zip(points, points[1:] + points[:1]))
        for row in range(lo, hi + 1):
            y = row / ZOOM
            xs = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                        for (x1, y1), (x2, y2) in ring
                        if min(y1, y2) <= y < max(y1, y2))
            for a, b in zip(xs[::2], xs[1::2]):
                self.hline(row, int(a * ZOOM), int(b * ZOOM), colour)

    def rounded_box(self, x, y, w, h, r, colour):
        self.box(x + r, y, w - 2 * r, h, colour)
        self.box(x, y + r, w, h - 2 * r, colour)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                        (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, colour)

    def path(self, points, width, colour):
        """Thick polyline built from stamped circles along each segment."""
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            n = max(2, int(math.hypot(x2 - x1, y2 - y1) / max(2.0, width * 0.26)))
            for i in range(n + 1):
                t = i / n
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                            width / 2, colour)

    def bezier(self, start, control, end, width, colour):
        pts = []
        for i in range(37):
            t = i / 36
            pts.append(((1 - t) ** 2 * start[0] + 2 * t * (1 - t) * control[0] + t ** 2 * end[0],
                        (1 - t) ** 2 * start[1] + 2 * t * (1 - t) * control[1] + t ** 2 * end[1]))
        self.path(pts, width, colour)

    def heart(self, cx, cy, size, colour):
        pts = []
        for i in range(73):
            t = i / 72 * 2 * math.pi
            x = 16 * math.sin(t) ** 3
            y = (13 * math.cos(t) - 5 * math.cos(2 * t)
                 - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + x * size / 17, cy - y * size / 17))
        self.polygon(pts, colour)

    def export(self, path):
        raw_rows = []
        for y in range(FINAL):
            top, bottom = self.rows[2 * y], self.rows[2 * y + 1]
            line = bytearray(FINAL * 3)
            for x in range(FINAL):
                for c in range(3):
                    line[3 * x + c] = (top[6 * x + c] + top[6 * x + 3 + c] +
                                       bottom[6 * x + c] + bottom[6 * x + 3 + c]) // 4
            raw_rows.append(b"\x00" + bytes(line))

        def part(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        blob = (b"\x89PNG\r\n\x1a\n"
                + part(b"IHDR", struct.pack(">IIBBBBB", FINAL, FINAL, 8, 2, 0, 0, 0))
                + part(b"IDAT", zlib.compress(b"".join(raw_rows), 9))
                + part(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(blob)


def cafe_backdrop(f):
    f.box(0, 0, 1024, 1024, PALETTE["wall"])
    for gx in range(0, 1024, 170):                      # subtle wall panelling
        f.box(gx, 0, 3, 760, PALETTE["wall_deep"])
    # blank chalkboard menu (shapes only)
    f.rounded_box(726, 84, 248, 300, 16, PALETTE["wood_dark"])
    f.rounded_box(742, 100, 216, 268, 10, (74, 96, 92))
    f.circle(850, 168, 34, (240, 226, 196))
    f.ellipse(850, 168, 34, 12, PALETTE["latte"])
    for i, w in enumerate((150, 118, 164, 96)):
        f.rounded_box(776, 228 + i * 34, w, 13, 6, (196, 216, 206))
    # shelves of cups and jars, left
    for sy in (196, 330):
        f.box(48, sy, 252, 14, PALETTE["wood"])
        f.polygon([(70, sy + 14), (94, sy + 14), (70, sy + 52)], PALETTE["wood_dark"])
        f.polygon([(278, sy + 14), (254, sy + 14), (278, sy + 52)], PALETTE["wood_dark"])
    for cx, colour in ((96, PALETTE["red"]), (164, PALETTE["teal"]), (232, (240, 190, 90))):
        f.polygon([(cx - 26, 196), (cx + 26, 196), (cx + 19, 150), (cx - 19, 150)], colour)
        f.bezier((cx + 24, 158), (cx + 46, 172), (cx + 22, 188), 9, colour)
    for jx, jh, colour in ((76, 96, (198, 214, 200)), (148, 122, (232, 198, 160)),
                           (224, 88, (206, 190, 216))):
        f.rounded_box(jx, 330 - jh, 56, jh, 10, colour)
        f.box(jx - 3, 330 - jh - 13, 62, 15, PALETTE["wood_dark"])
        f.box(jx + 8, 330 - jh + 16, 11, jh - 36, (255, 255, 255))
    # hanging pendant lights
    for lx in (190, 512, 850):
        f.path([(lx, 0), (lx, 74)], 6, PALETTE["ink"])
        f.polygon([(lx - 54, 142), (lx + 54, 142), (lx + 24, 74), (lx - 24, 74)],
                  PALETTE["teal"])
        f.circle(lx, 152, 22, (255, 224, 150))
        f.ellipse(lx, 176, 96, 30, (250, 236, 198))
    # potted plant by the board
    f.polygon([(648, 452), (662, 398), (716, 398), (730, 452)], (203, 110, 72))
    for tip in ((646, 340), (690, 318), (732, 342), (668, 362), (712, 362)):
        f.bezier((690, 400), ((690 + tip[0]) / 2, 372), tip, 9, (96, 154, 92))
        f.ellipse(tip[0], tip[1], 20, 12, (120, 180, 110))


def shiba(f):
    tan, dark, cream = PALETTE["tan"], PALETTE["tan_dark"], PALETTE["cream"]
    # body in a teal apron over a cream shirt
    f.ellipse(408, 716, 196, 196, cream)
    f.polygon([(300, 590), (516, 590), (556, 852), (260, 852)], PALETTE["teal"])
    f.polygon([(300, 590), (516, 590), (528, 668), (288, 668)], PALETTE["teal_dark"])
    f.path([(352, 596), (368, 520)], 20, PALETTE["teal"])       # apron straps
    f.path([(464, 596), (448, 520)], 20, PALETTE["teal"])
    f.rounded_box(352, 730, 112, 78, 14, PALETTE["teal_dark"])  # pocket
    f.heart(408, 764, 26, (255, 214, 150))
    # left arm resting toward the counter
    f.bezier((286, 648), (206, 720), (196, 812), 66, tan)
    f.ellipse(198, 826, 48, 30, cream)
    # right arm reaching out with the pitcher
    f.bezier((522, 640), (612, 612), (664, 566), 62, tan)
    # head
    f.polygon([(272, 330), (238, 158), (392, 238)], tan)        # ears
    f.polygon([(544, 330), (578, 158), (424, 238)], tan)
    f.polygon([(288, 296), (268, 196), (356, 246)], (250, 196, 178))
    f.polygon([(528, 296), (548, 196), (460, 246)], (250, 196, 178))
    f.ellipse(408, 392, 176, 158, tan)
    f.ellipse(408, 332, 150, 92, (240, 182, 116))               # forehead glow
    # cream cheeks and muzzle (the classic shiba mask)
    f.ellipse(318, 452, 84, 76, cream)
    f.ellipse(498, 452, 84, 76, cream)
    f.ellipse(408, 486, 92, 66, cream)
    # focused eyes, aimed down-right at the cup
    for ex in (330, 486):
        f.ellipse(ex, 398, 30, 34, (255, 255, 255))
        f.ellipse(ex + 11, 410, 16, 21, (58, 40, 32))
        f.circle(ex + 5, 400, 6, (255, 255, 255))
        f.bezier((ex - 34, 352), (ex + 4, 336), (ex + 36, 356), 11, dark)
    # nose, mouth, tongue tip of concentration
    f.ellipse(408, 470, 30, 21, (52, 40, 38))
    f.ellipse(398, 462, 10, 6, (120, 104, 100))
    f.bezier((408, 490), (408, 512), (382, 520), 7, PALETTE["ink"])
    f.bezier((408, 490), (408, 512), (434, 520), 7, PALETTE["ink"])
    f.ellipse(446, 526, 17, 24, (244, 150, 158))
    f.path([(446, 508), (446, 542)], 5, (222, 116, 128))
    f.ellipse(282, 474, 28, 15, (248, 186, 150))                # blush
    f.ellipse(534, 474, 28, 15, (248, 186, 150))
    # red bowtie at the collar
    f.polygon([(408, 572), (344, 538), (344, 606)], PALETTE["red"])
    f.polygon([(408, 572), (472, 538), (472, 606)], PALETTE["red"])
    f.circle(408, 572, 17, (178, 56, 60))


def counter_and_pour(f):
    # counter top and front
    f.polygon([(0, 806), (1024, 806), (1024, 1024), (0, 1024)], PALETTE["wood"])
    f.polygon([(0, 772), (1024, 772), (1024, 820), (0, 820)], (206, 156, 104))
    f.box(0, 820, 1024, 8, PALETTE["wood_dark"])
    for gx in range(90, 1024, 180):
        f.path([(gx, 860), (gx - 22, 1024)], 5, PALETTE["wood_dark"])
    # a small plate of croissants, left foreground
    f.ellipse(158, 902, 118, 30, (244, 238, 226))
    f.ellipse(158, 894, 96, 22, (232, 222, 204))
    for cx, cy in ((116, 876), (188, 868)):
        f.ellipse(cx, cy, 52, 27, (222, 164, 92))
        f.ellipse(cx, cy - 4, 34, 18, (238, 188, 118))
        for off in (-24, 0, 24):
            f.path([(cx + off, cy - 16), (cx + off, cy + 14)], 6, (196, 132, 66))
    # saucer and cup, right foreground
    f.ellipse(752, 916, 168, 38, (244, 238, 226))
    f.ellipse(752, 908, 132, 28, (226, 216, 198))
    f.bezier((872, 824), (948, 838), (876, 896), 26, PALETTE["red"])   # handle
    f.polygon([(628, 798), (876, 798), (848, 906), (656, 906)], PALETTE["red"])
    f.polygon([(628, 798), (876, 798), (868, 838), (636, 838)], (224, 104, 100))
    f.ellipse(752, 798, 124, 34, (255, 240, 228))               # rim
    f.ellipse(752, 798, 108, 27, PALETTE["latte"])              # coffee surface
    f.ellipse(752, 798, 88, 20, PALETTE["coffee"])
    f.heart(752, 800, 40, PALETTE["milk"])                      # the latte heart
    f.circle(752, 776, 7, PALETTE["milk"])
    # steam curls
    for sx in (700, 806):
        f.bezier((sx, 752), (sx - 26, 706), (sx + 8, 664), 9, (255, 255, 255))
    # milk pitcher, tilted in the shiba's paw, pouring a thin stream
    f.path([(758, 672), (754, 786)], 9, PALETTE["milk"])        # the stream,
    f.path([(758, 672), (754, 786)], 4, (255, 255, 255))        # from the spout tip
    steel, steel_dark = PALETTE["steel"], PALETTE["steel_dark"]
    f.bezier((664, 560), (724, 520), (742, 600), 22, steel_dark)  # handle
    f.polygon([(612, 540), (716, 512), (742, 612), (700, 700), (622, 684),
               (596, 590)], steel)
    f.polygon([(612, 540), (716, 512), (728, 560), (604, 588)], (214, 224, 230))
    f.polygon([(700, 700), (742, 612), (716, 512), (690, 640)], steel_dark)
    f.polygon([(716, 512), (774, 556), (758, 672), (700, 580)], steel)  # spout
    f.ellipse(664, 526, 54, 16, (232, 238, 242))                # milk surface
    f.ellipse(664, 526, 42, 11, PALETTE["milk"])
    # paw gripping the handle
    f.ellipse(672, 562, 44, 36, PALETTE["tan"])
    f.ellipse(688, 578, 30, 22, PALETTE["cream"])
    for off in (-16, 2, 20):
        f.path([(672 + off, 540), (676 + off, 566)], 6, PALETTE["tan_dark"])
    # scattered coffee beans on the counter
    for bx, by, tilt in ((548, 934, 24), (596, 958, -18), (920, 962, 30),
                         (500, 966, 8)):
        f.ellipse(bx, by, 17, 11, PALETTE["coffee"])
        f.path([(bx - 12, by), (bx + 12, by)], 4, (88, 54, 32))


def main():
    frame = Frame()
    cafe_backdrop(frame)
    shiba(frame)
    counter_and_pour(frame)
    if os.path.isdir("/output"):
        destination = "/output/entry.png"
    else:
        os.makedirs("output", exist_ok=True)
        destination = os.path.join("output", "entry.png")
    frame.export(destination)
    print("wrote", destination)


if __name__ == "__main__":
    main()

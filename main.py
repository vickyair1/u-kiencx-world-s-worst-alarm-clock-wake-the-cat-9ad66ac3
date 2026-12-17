#!/usr/bin/env python3
"""Buried Alive at Dawn -- a caption-free cartoon rendered with the stdlib only.

The gag: the alarm clock rang once too often, so the still-asleep orange
cat is calmly burying it in the litter box, exactly the way a cat buries
anything it considers finished business.  The clock panics; the cat does
not even open its eyes.  No text, no letters, no numerals anywhere.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
INK = (58, 36, 24)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(W - 1, int(round(x1)))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, col):
        for y in range(max(0, int(y0)), min(H, int(y1))):
            self.span(y, x0, x1, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        # Scanline fill; rotated case solves the conic per row.
        cr, sr = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2)
        eyt = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
        for y in range(max(0, int(cy - eyt)), min(H, int(cy + eyt) + 1)):
            dy = y - cy
            if rot == 0.0:
                t = 1.0 - (dy / ry) ** 2
                if t < 0:
                    continue
                dx = rx * math.sqrt(t)
                self.span(y, cx - dx, cx + dx, col)
            else:
                # (u/rx)^2+(v/ry)^2=1 with u=dx*cr+dy*sr, v=-dx*sr+dy*cr
                a = (cr / rx) ** 2 + (sr / ry) ** 2
                b = 2 * dy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
                c = (dy * sr / rx) ** 2 + (dy * cr / ry) ** 2 - 1
                disc = b * b - 4 * a * c
                if disc < 0:
                    continue
                sq = math.sqrt(disc)
                self.span(y, cx + (-b - sq) / (2 * a), cx + (-b + sq) / (2 * a), col)

    def poly(self, pts, col):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(H, int(max(ys)) + 1)):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, nodes[i], nodes[i + 1], col)

    def line(self, p, q, width, col):
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n * width / 2, dx / n * width / 2
        self.poly([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny),
                   (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)], col)
        self.ellipse(p[0], p[1], width / 2, width / 2, col)
        self.ellipse(q[0], q[1], width / 2, width / 2, col)

    def curve(self, pts, width, col):
        # Catmull-Rom through pts, stamped as a thick polyline.
        ext = [pts[0]] + list(pts) + [pts[-1]]
        prev = None
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i:i + 4]
            for s in range(25):
                t = s / 25
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                           (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t * t +
                           (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t ** 3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                           (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t * t +
                           (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t ** 3)
                if prev:
                    self.line(prev, (x, y), width, col)
                prev = (x, y)

    def arc(self, cx, cy, r, a0, a1, width, col):
        steps = max(8, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pt = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.line(prev, pt, width, col)
            prev = pt

    def outlined_ellipse(self, cx, cy, rx, ry, col, rot=0.0, ow=7):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
        self.ellipse(cx, cy, rx, ry, col, rot)

    def outlined_poly(self, pts, col, ow=7):
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        big = []
        for x, y in pts:
            d = math.hypot(x - cx, y - cy) or 1
            big.append((x + (x - cx) / d * ow, y + (y - cy) / d * ow))
        self.poly(big, INK)
        self.poly(pts, col)

    def save(self, path):
        raw = b"".join(b"\x00" + bytes(self.px[y * W * 3:(y + 1) * W * 3])
                       for y in range(H))

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n" +
               chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
               chunk(b"IDAT", zlib.compress(raw, 9)) +
               chunk(b"IEND", b""))
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)


def draw(c):
    rng = random.Random(7)
    # --- room: dawn wall, floor, window -------------------------------
    for y in range(760):
        t = y / 760
        c.span(y, 0, W - 1, (int(250 - 26 * t), int(226 - 44 * t), int(178 - 58 * t)))
    c.rect(0, 760, W, H, (176, 116, 72))
    for i, y in enumerate(range(792, H, 46)):
        c.rect(0, y, W, y + 5, (146, 90, 54))
    for x in range(90, W, 240):
        c.rect(x, 760, x + 5, H, (150, 94, 56))
    c.rect(0, 748, W, 764, (120, 74, 44))
    # window with sunrise (top left, kept quiet so the gag owns the frame)
    c.outlined_poly([(64, 64), (336, 64), (336, 356), (64, 356)], (255, 190, 96), 9)
    c.ellipse(200, 316, 128, 62, (255, 150, 80))
    c.ellipse(200, 268, 62, 62, (255, 224, 130))
    c.rect(64, 196, 336, 210, INK)
    c.rect(193, 64, 207, 356, INK)
    c.poly([(64, 64), (140, 64), (112, 356), (64, 356)], (196, 84, 76))
    c.poly([(336, 64), (260, 64), (288, 356), (336, 356)], (196, 84, 76))
    # rug
    c.ellipse(500, 896, 486, 112, (44, 96, 104))
    c.ellipse(500, 896, 430, 92, (58, 122, 130))
    c.ellipse(500, 896, 356, 70, (44, 96, 104))

    orange, dark_orange = (244, 141, 52), (214, 104, 30)
    cream, pink = (255, 238, 214), (244, 150, 150)

    # --- cat tail (behind body), tip flicking with sleepy contempt ----
    c.curve([(880, 700), (962, 640), (958, 470), (884, 392)], 64, INK)
    c.curve([(880, 700), (962, 640), (958, 470), (884, 392)], 48, orange)
    c.curve([(946, 540), (958, 470), (930, 420)], 48, dark_orange)

    # --- cat body: huge, seated, utterly unbothered -------------------
    c.outlined_ellipse(764, 632, 196, 238, orange, rot=-0.10, ow=8)
    c.ellipse(716, 680, 118, 168, cream, rot=-0.10)          # belly
    for i, (sx, sy) in enumerate([(884, 520), (900, 600), (892, 684)]):
        c.arc(sx, sy, 44, 2.6, 4.4, 17, dark_orange)          # flank stripes
    # front leg planted like a statue
    c.line((664, 720), (648, 884), 76, INK)
    c.line((664, 720), (648, 884), 60, orange)
    c.outlined_ellipse(646, 896, 56, 30, orange, ow=6)
    for dx in (-26, 0, 26):
        c.line((646 + dx, 884), (646 + dx, 906), 6, INK)

    # --- cat head: eyes shut, blissful, faintly smug ------------------
    for sgn in (-1, 1):                                       # ears
        ex = 724 + sgn * 128
        c.outlined_poly([(ex - 66, 252), (ex + sgn * 26, 96), (ex + 74, 238)],
                        orange, 8)
        c.poly([(ex - 34, 232), (ex + sgn * 18, 140), (ex + 42, 224)], pink)
    c.outlined_ellipse(724, 336, 188, 164, orange, ow=8)
    c.ellipse(724, 420, 108, 74, cream)                       # muzzle
    for dx in (-58, 0, 58):                                   # forehead stripes
        c.curve([(724 + dx, 196), (724 + dx * 1.15, 238), (724 + dx, 272)],
                15, dark_orange)
    for sgn in (-1, 1):                                       # cheek stripes
        for i in range(3):
            y = 356 + i * 34
            c.curve([(724 + sgn * 176, y), (724 + sgn * 128, y + 10)],
                    13, dark_orange)
    for sgn in (-1, 1):                                       # shut eyes: calm arcs
        c.arc(724 + sgn * 82, 330, 42, 0.25, math.pi - 0.25, 11, INK)
    c.outlined_poly([(700, 398), (748, 398), (724, 428)], (226, 92, 104), 5)
    c.arc(700, 424, 26, 0.15, math.pi * 0.72, 8, INK)         # smug little mouth
    c.arc(750, 424, 26, math.pi * 0.28, math.pi - 0.15, 8, INK)
    c.ellipse(606, 414, 34, 20, (250, 170, 140))              # blush
    c.ellipse(842, 414, 34, 20, (250, 170, 140))
    for sgn in (-1, 1):                                       # whiskers
        for i, dy in enumerate((-16, 4, 24)):
            c.curve([(724 + sgn * 62, 416 + dy),
                     (724 + sgn * 150, 404 + dy * 1.7),
                     (724 + sgn * 216, 398 + dy * 2.1)], 5, (120, 84, 60))
    # sleep bubbles drifting up (circles only -- no letters allowed)
    for bx, by, br in [(548, 210, 14), (500, 150, 21), (444, 76, 29)]:
        c.ellipse(bx, by, br + 5, br + 5, INK)
        c.ellipse(bx, by, br, br, (255, 246, 226))
        c.ellipse(bx - br // 3, by - br // 3, max(4, br // 4),
                  max(4, br // 4), (255, 255, 255))

    # --- litter box ----------------------------------------------------
    c.outlined_poly([(132, 700), (788, 700), (842, 918), (78, 918)],
                    (38, 128, 140), 8)
    c.poly([(132, 700), (788, 700), (806, 792), (114, 792)], (52, 152, 164))
    # inset front panel + carry-handle slot so the box reads as a litter tray
    c.poly([(196, 806), (724, 806), (744, 884), (176, 884)], (44, 140, 152))
    c.ellipse(460, 846, 74, 17, (30, 104, 114))
    c.ellipse(460, 842, 74, 15, (24, 84, 94))
    c.ellipse(460, 706, 332, 64, INK)
    c.ellipse(460, 702, 324, 58, (232, 204, 156))             # litter surface
    for _ in range(260):
        x = rng.gauss(460, 190)
        y = 702 + rng.gauss(0, 26)
        if 150 < x < 780 and 656 < y < 748:
            c.ellipse(x, y, rng.randint(3, 7), rng.randint(2, 4),
                      rng.choice([(206, 174, 118), (246, 224, 180),
                                  (188, 152, 98)]))

    # --- the clock, half-buried and losing its mind --------------------
    cx, cy = 336, 540
    # flailing arms first (behind the body)
    c.curve([(cx - 118, cy - 30), (cx - 216, cy - 128), (cx - 238, cy - 232)],
            34, INK)
    c.curve([(cx - 118, cy - 30), (cx - 216, cy - 128), (cx - 238, cy - 232)],
            20, (70, 70, 84))
    c.outlined_ellipse(cx - 240, cy - 246, 30, 30, cream, ow=6)   # glove hand
    for a in (-0.9, -0.3, 0.35, 0.95):
        c.line((cx - 240, cy - 246),
               (cx - 240 + 52 * math.sin(a), cy - 246 - 52 * math.cos(a)),
               13, INK)
        c.line((cx - 240, cy - 246),
               (cx - 240 + 52 * math.sin(a), cy - 246 - 52 * math.cos(a)),
               7, cream)
    c.curve([(cx + 122, cy - 16), (cx + 196, cy - 110), (cx + 168, cy - 216)],
            34, INK)
    c.curve([(cx + 122, cy - 16), (cx + 196, cy - 110), (cx + 168, cy - 216)],
            20, (70, 70, 84))
    c.outlined_ellipse(cx + 166, cy - 230, 30, 30, cream, ow=6)
    for a in (-0.95, -0.35, 0.3, 0.9):
        c.line((cx + 166, cy - 230),
               (cx + 166 + 52 * math.sin(a), cy - 230 - 52 * math.cos(a)),
               13, INK)
        c.line((cx + 166, cy - 230),
               (cx + 166 + 52 * math.sin(a), cy - 230 - 52 * math.cos(a)),
               7, cream)
    # twin bells, hammer mid-ring
    for sgn in (-1, 1):
        bx, by = cx + sgn * 108, cy - 158
        c.line((cx + sgn * 62, cy - 118), (bx, by + 26), 16, INK)
        c.outlined_ellipse(bx, by, 72, 52, (232, 62, 58), rot=sgn * -0.55, ow=8)
        c.ellipse(bx - 22, by - 20, 26, 13, (255, 140, 128), rot=sgn * -0.55)
    c.line((cx, cy - 138), (cx + 34, cy - 196), 14, INK)
    c.outlined_ellipse(cx + 42, cy - 204, 24, 24, (250, 196, 64), ow=6)
    # body and face
    c.outlined_ellipse(cx, cy, 152, 152, (232, 62, 58), ow=9)
    c.ellipse(cx - 52, cy - 66, 58, 34, (255, 128, 116), rot=-0.6)
    c.outlined_ellipse(cx, cy, 122, 122, cream, ow=6)
    for i in range(12):                                       # tick marks, no numerals
        a = i * math.pi / 6
        r0 = 96 if i % 3 else 88
        c.line((cx + r0 * math.sin(a), cy - r0 * math.cos(a)),
               (cx + 108 * math.sin(a), cy - 108 * math.cos(a)),
               9 if i % 3 == 0 else 5, INK)
    c.line((cx, cy), (cx - 8, cy - 82), 13, INK)              # hands at dawn
    c.line((cx, cy), (cx + 66, cy + 30), 10, INK)
    c.ellipse(cx, cy, 13, 13, (232, 62, 58))
    # panicked face squeezed under the hands
    for sgn in (-1, 1):
        ex = cx + sgn * 46
        c.outlined_ellipse(ex, cy + 34, 27, 32, (255, 255, 255), ow=5)
        c.ellipse(ex + sgn * 6, cy + 22, 11, 14, INK)        # pupils looking up
        c.ellipse(ex + sgn * 6 - 4, cy + 16, 4, 5, (255, 255, 255))
        c.curve([(ex - 30, cy - 8), (ex, cy - 24), (ex + 30, cy - 6)],
                9, INK)                                       # raised brows
    c.outlined_ellipse(cx, cy + 92, 30, 24, (122, 34, 40), ow=5)  # screaming mouth
    c.ellipse(cx, cy + 104, 18, 11, (232, 110, 120))
    # ringing arcs + sweat: maximum effort, zero effect
    for r in (188, 224):
        c.arc(cx, cy - 60, r, math.pi * 1.08, math.pi * 1.42, 11, (196, 84, 76))
        c.arc(cx, cy - 60, r, math.pi * 1.58, math.pi * 1.92, 11, (196, 84, 76))
    for sx, sy in [(cx - 196, cy - 66), (cx + 206, cy - 40), (cx - 168, cy + 40)]:
        c.poly([(sx, sy - 26), (sx - 15, sy + 12), (sx + 15, sy + 12)],
               (110, 190, 235))
        c.ellipse(sx, sy + 12, 15, 15, (110, 190, 235))

    # sand mound swallowing the clock's lower half
    c.ellipse(cx + 6, 716, 196, 62, (232, 204, 156))
    c.ellipse(cx - 60, 688, 108, 44, (240, 216, 170))
    c.ellipse(cx + 92, 692, 92, 40, (240, 216, 170))
    for _ in range(160):
        x = rng.gauss(cx, 120)
        y = 700 + rng.gauss(0, 22)
        if 140 < x < 560 and 650 < y < 756:
            c.ellipse(x, y, rng.randint(3, 7), rng.randint(2, 4),
                      rng.choice([(206, 174, 118), (246, 224, 180)]))

    # --- the kicking hind leg: burying, burying, burying ---------------
    c.curve([(706, 706), (624, 612), (548, 616)], 88, INK)
    c.curve([(706, 706), (624, 612), (548, 616)], 70, orange)
    c.arc(630, 598, 40, 2.4, 4.2, 15, dark_orange)
    c.outlined_ellipse(516, 622, 60, 42, orange, rot=0.55, ow=7)   # paw mid-kick
    for dx, dy in [(-42, 8), (-24, 26), (2, 34)]:
        c.line((516 + dx, 622 + dy), (516 + dx - 12, 622 + dy + 16), 6, INK)
    # pink toe beans on the kicking sole: this paw means business
    c.ellipse(500, 636, 20, 15, pink, rot=0.55)
    for bx, by in [(472, 606), (494, 596), (518, 600)]:
        c.ellipse(bx, by, 9, 11, pink, rot=0.4)
    # light litter splatter arcing from paw onto the clock's lower cheek
    # and the mound -- enough to sell the kick, never enough to hide the face
    for _ in range(46):
        t = rng.random()
        x = 486 - 130 * t + rng.gauss(0, 14)
        y = 640 - 110 * math.sin(t * math.pi * 0.8) + 66 * t * t + rng.gauss(0, 14)
        c.ellipse(x, y, rng.randint(3, 7), rng.randint(2, 5),
                  rng.choice([(206, 174, 118), (232, 204, 156),
                              (188, 152, 98)]))


def main():
    c = Canvas()
    draw(c)
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    try:
        c.save(out)
    except OSError:
        c.save("entry.png")


if __name__ == "__main__":
    main()

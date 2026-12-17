#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

One comic beat, no text anywhere: a HUGE orange cat sleeps in total
bliss on its bed (eyes shut, mouth open, breath bubble swelling at its
nose, paws flopped in the air), while a tiny twin-bell alarm clock
beside it is utterly wrecked -- dented drooping bells, a broken hammer
hanging limp, baggy half-shut eyes, sweat flying -- making one last
hopeless attempt, stretching a skinny arm out to pat the cat's cheek.
Size contrast plus energy contrast is the whole joke.  Spent props on
the floor (a toppled megaphone, a banged pan, a banged pan) say
everything else already failed.  The clock face has tick dots and
drooping hands only -- no numerals, no letters, nothing to read.

Stdlib only: hand-rolled rasterizer (2x supersampling) + PNG encoder.
Deterministic, no network, no assets.
"""
import math, os, struct, zlib

SS = 2
W = H = 1024
CW, CH = W * SS, H * SS

def C(hexs):
    return bytes((int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16)))

class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)
    def span(self, y, x0, x1, col):
        if y < 0 or y >= CH: return
        x0 = max(0, x0); x1 = min(CW - 1, x1)
        if x1 < x0: return
        i = (y * CW + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)
    def rect(self, x, y, w, h, col):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS) - 1, col)
    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        pts = []
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(80):
            t = 2 * math.pi * i / 80
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append(((cx + ex * ca - ey * sa) * SS, (cy + ex * sa + ey * ca) * SS))
        self.poly(pts, col)
    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)
    def poly(self, pts, col):
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(CH - 1, int(max(ys)))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]; x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(math.ceil(xs[i] - 0.5)), int(math.floor(xs[i + 1] - 0.5)), col)
    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)
    def line(self, x1, y1, x2, y2, wdt, col):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L * wdt / 2, dx / L * wdt / 2
        self.poly([((x1 + nx) * SS, (y1 + ny) * SS), ((x2 + nx) * SS, (y2 + ny) * SS),
                   ((x2 - nx) * SS, (y2 - ny) * SS), ((x1 - nx) * SS, (y1 - ny) * SS)], col)
        self.circle(x1, y1, wdt / 2, col); self.circle(x2, y2, wdt / 2, col)
    def arc(self, cx, cy, r, a0, a1, wdt, col):
        steps = max(8, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev: self.line(prev[0], prev[1], p[0], p[1], wdt, col)
            prev = p
    def curve(self, pts, wdt, col):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], wdt, col)
    def gradient(self, top, bot, y0=0, y1=H):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = (y / SS - y0) / max(1, (y1 - y0))
            col = bytes(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self.span(y, 0, CW - 1, col)

def save_png(cv, path):
    raw = bytearray()
    px = cv.px
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * CW * 3; r1 = (2 * y + 1) * CW * 3
        for x in range(W):
            i0 = r0 + 6 * x; i1 = r1 + 6 * x
            raw += bytes(((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2,
                          (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2,
                          (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2))
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)

# palette -- deep night blue vs. warm lamp light and a big orange cat
INK     = C("#2b1a2e")   # plum-black outline
NIGHT_T = C("#232c5e"); NIGHT_B = C("#3a4a8a")
SPOT    = C("#ffdf9e"); SPOT2 = C("#ffeec4")
FLOOR   = C("#4a3468"); FLOOR_D = C("#382650")
MOON    = C("#ffe9a8"); STAR = C("#fff6d8")
CAT     = C("#f59a3c"); CAT_L = C("#ffb45e"); CAT_D = C("#d97316")
CREAM   = C("#fff1d6"); PINK = C("#ff9db0"); PINK_D = C("#e86a86")
BED     = C("#2a9d8f"); BED_D = C("#1f7a6e"); BLANKET = C("#5b5bd6")
BLANKET_D = C("#3f3fa8"); PILLOW = C("#fdf3dd")
RED     = C("#e63946"); RED_D = C("#b91f30")
STEEL   = C("#dfe7ee"); STEEL_D = C("#9fb2c4")
GOLD    = C("#ffc93c"); GOLD_D = C("#e09f1f")
SWEAT   = C("#8fd8f2"); COFFEE = C("#5a3820")

def eo(cv, cx, cy, rx, ry, col, ow=10, rot=0.0):
    """Outlined ellipse."""
    cv.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, INK, rot)
    cv.ellipse(cx, cy, rx, ry, col, rot)

def po(cv, pts, col, ow=10):
    """Outlined polygon (scaled about centroid)."""
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    big = []
    for x, y in pts:
        dx, dy = x - cx, y - cy; L = math.hypot(dx, dy) or 1
        big.append(((x + dx / L * ow / 2) * SS, (y + dy / L * ow / 2) * SS))
    cv.poly(big, INK)
    cv.poly([(x * SS, y * SS) for x, y in pts], col)

def draw():
    cv = Canvas()
    # ---- backdrop: night wall, warm spotlight, moon + stars, floor
    cv.gradient(NIGHT_T, NIGHT_B, 0, 856)
    cv.circle(600, 520, 430, SPOT)
    cv.circle(600, 520, 372, SPOT2)
    # crescent moon top-right (two overlapping circles, bg colour bite)
    cv.circle(902, 118, 58, MOON)
    cv.circle(934, 100, 50, NIGHT_T)
    stars = [(90, 90), (210, 150), (340, 80), (470, 130), (620, 70), (740, 150),
             (150, 260), (60, 380), (960, 300), (850, 220), (300, 210), (540, 180)]
    for i, (x, y) in enumerate(stars):
        r = 7 if i % 3 else 10
        cv.line(x - r, y, x + r, y, 5, STAR)
        cv.line(x, y - r, x, y + r, 5, STAR)
        cv.circle(x, y, 4, STAR)
    cv.rect(0, 856, 1024, 168, FLOOR)
    cv.rect(0, 856, 1024, 14, FLOOR_D)
    for x in range(120, 1024, 190):
        cv.line(x, 884, x - 34, 1024, 6, FLOOR_D)
    # oval rug under the bed
    eo(cv, 610, 928, 400, 66, C("#7a4a8a"), ow=8)
    cv.ellipse(610, 928, 330, 46, C("#8f5aa0"))
    cv.ellipse(610, 928, 240, 30, C("#7a4a8a"))

    # ---- the bed: big teal cushion the cat sprawls across
    eo(cv, 640, 790, 356, 108, BED, ow=12)
    cv.ellipse(640, 752, 330, 76, C("#35b3a2"))
    # cushion buttons / seam dashes
    for x in range(380, 930, 92):
        cv.arc(x, 824, 16, 0.15 * math.pi, 0.85 * math.pi, 6, BED_D)
    # pillow under the cat's head (left end of bed)
    eo(cv, 408, 690, 168, 92, PILLOW, ow=11, rot=-0.10)
    cv.ellipse(408, 678, 140, 66, C("#fffaf0"), rot=-0.10)

    # ---- THE CAT: enormous, orange, dead to the world
    # tail first (curls around the front of the bed, striped tip)
    tail = [(880, 700), (950, 780), (930, 862), (820, 896), (700, 888)]
    cv.curve(tail, 64, INK)
    cv.curve(tail, 48, CAT)
    for (x, y, a) in ((936, 812, 0.5), (896, 868, 1.1), (812, 892, 1.5)):
        cv.line(x - 20 * math.cos(a), y - 20 * math.sin(a),
                x + 20 * math.cos(a), y + 20 * math.sin(a), 13, CAT_D)
    # body: huge loaf sprawled on its back/side, belly up
    eo(cv, 668, 648, 292, 196, CAT, ow=13, rot=-0.05)
    cv.ellipse(668, 596, 252, 140, CAT_L, rot=-0.05)
    # cream belly
    eo(cv, 690, 664, 196, 128, CREAM, ow=0, rot=-0.05)
    cv.ellipse(690, 640, 168, 100, C("#fff8ea"), rot=-0.05)
    # back stripes peeking at the top edge
    for (x, y) in ((560, 478), (660, 462), (762, 478), (848, 522)):
        cv.line(x, y, x + 10, y + 44, 17, CAT_D)
    # hind paw stretched out to the right, toes up, utterly relaxed
    cv.line(872, 668, 958, 600, 92, INK)
    cv.line(872, 668, 958, 600, 74, CAT)
    eo(cv, 966, 592, 52, 46, CAT_L, ow=10, rot=0.6)
    for dx in (-24, 0, 24):
        cv.ellipse(966 + dx, 574, 13, 17, PINK, rot=0.3)
    cv.ellipse(966, 606, 20, 15, PINK)
    # front paws flopped up in the air over the belly
    for (x1, y1, x2, y2) in ((632, 596, 652, 478), (762, 584, 806, 470)):
        cv.line(x1, y1, x2, y2, 84, INK)
        cv.line(x1, y1, x2, y2, 66, CAT)
        eo(cv, x2, y2 - 16, 46, 42, CAT_L, ow=10)
        for dx in (-20, 0, 20):
            cv.ellipse(x2 + dx, y2 - 36, 11, 15, PINK)
        cv.ellipse(x2, y2 - 6, 17, 13, PINK)
        # stripe on each foreleg
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        cv.line(mx - 26, my, mx + 26, my - 8, 13, CAT_D)
    # blanket slipped halfway off, draped over the lower body
    eo(cv, 702, 792, 242, 90, BLANKET, ow=11, rot=-0.03)
    cv.ellipse(702, 766, 214, 62, C("#6f6fe0"), rot=-0.03)
    for (x, y) in ((580, 796), (702, 786), (824, 800), (642, 834), (776, 836)):
        cv.circle(x, y, 13, GOLD)

    # head: big round, sunk into the pillow, blissful
    # ears (one flopped sideways -- deep sleep)
    po(cv, [(318, 470), (300, 356), (408, 408)], CAT, ow=11)
    po(cv, [(330, 452), (322, 388), (386, 420)], PINK, ow=0)
    po(cv, [(520, 420), (596, 356), (588, 478)], CAT, ow=11)
    po(cv, [(534, 430), (578, 390), (572, 458)], PINK, ow=0)
    eo(cv, 452, 548, 168, 150, CAT, ow=13)
    cv.ellipse(452, 516, 140, 112, CAT_L)
    # forehead stripes
    for dx in (-44, 0, 44):
        cv.line(452 + dx, 414, 452 + dx, 456, 15, CAT_D)
    # cream muzzle
    cv.ellipse(452, 616, 104, 70, CREAM)
    # closed eyes: thick happy downward arcs, shut tight
    cv.arc(372, 540, 42, 0.12 * math.pi, 0.88 * math.pi, 15, INK)
    cv.arc(532, 540, 42, 0.12 * math.pi, 0.88 * math.pi, 15, INK)
    # rosy cheeks
    cv.ellipse(330, 606, 34, 20, PINK)
    cv.ellipse(576, 606, 34, 20, PINK)
    # nose + tiny open snoring mouth, tongue tip out
    po(cv, [(428, 592), (476, 592), (452, 620)], PINK_D, ow=6)
    eo(cv, 452, 652, 30, 34, C("#7a2d3e"), ow=8)
    cv.ellipse(452, 672, 20, 14, PINK)
    cv.line(452, 620, 452, 634, 7, INK)
    # whiskers, drooping with sleep
    for (x1, y1, x2, y2) in ((356, 606, 268, 590), (356, 626, 272, 634),
                             (548, 606, 636, 590), (548, 626, 632, 634)):
        cv.line(x1, y1, x2, y2, 7, C("#ffffff"))
    # breath bubble swelling from the nose -- the classic deep-sleep sign
    cv.circle(534, 584, 36, C("#bfe8f7"))
    cv.circle(534, 584, 36, C("#bfe8f7"))
    cv.arc(534, 584, 36, 0, 2 * math.pi, 7, C("#5aa7c9"))
    cv.ellipse(520, 568, 12, 8, C("#ffffff"), rot=-0.6)
    cv.circle(496, 598, 11, C("#bfe8f7"))
    cv.arc(496, 598, 11, 0, 2 * math.pi, 5, C("#5aa7c9"))

    # ---- spent props on the floor (everything already failed)
    # toppled megaphone, bottom-left
    po(cv, [(84, 924), (188, 890), (196, 964), (94, 974)], GOLD, ow=10)
    eo(cv, 192, 926, 20, 42, GOLD_D, ow=9)
    cv.ellipse(192, 926, 11, 30, C("#8a5a10"))
    cv.line(84, 949, 56, 949, 20, INK); cv.line(84, 949, 56, 949, 12, RED)
    # banged pan + spoon, bottom-centre-left
    eo(cv, 330, 944, 76, 30, STEEL_D, ow=9)
    cv.ellipse(330, 938, 64, 22, STEEL)
    cv.line(398, 936, 478, 906, 24, INK); cv.line(398, 936, 478, 906, 15, STEEL_D)
    cv.line(268, 970, 356, 992, 16, INK); cv.line(268, 970, 356, 992, 9, GOLD_D)
    eo(cv, 372, 994, 24, 14, GOLD, ow=7, rot=0.25)
    # impact starbursts by the pan (it was banged HARD)
    for (x, y) in ((262, 892), (404, 884)):
        for a in (0.4, 1.6, 2.8, 4.0, 5.2):
            cv.line(x + 12 * math.cos(a), y + 12 * math.sin(a),
                    x + 30 * math.cos(a), y + 30 * math.sin(a), 7, GOLD)

    # ---- THE ALARM CLOCK: tiny, wrecked, still trying
    # skinny legs, knees buckling, feet splayed
    cv.line(150, 736, 118, 830, 30, INK); cv.line(150, 736, 118, 830, 19, STEEL_D)
    cv.line(228, 736, 262, 826, 30, INK); cv.line(228, 736, 262, 826, 19, STEEL_D)
    eo(cv, 104, 842, 44, 20, RED, ow=9)
    eo(cv, 282, 838, 44, 20, RED, ow=9)
    # far arm hanging limp, dragging on the floor
    cv.line(96, 640, 52, 772, 34, INK); cv.line(96, 640, 52, 772, 22, STEEL_D)
    eo(cv, 50, 788, 26, 22, STEEL, ow=8)
    # body: red twin-bell clock, leaning toward the cat in desperation
    eo(cv, 190, 622, 122, 122, RED, ow=13)
    cv.circle(190, 622, 104, RED_D)
    eo(cv, 190, 622, 96, 96, CREAM, ow=8)
    cv.ellipse(190, 586, 76, 58, C("#fffaf0"))
    # tick dots only -- no numerals, ever
    for i in range(12):
        a = 2 * math.pi * i / 12
        cv.circle(190 + 80 * math.cos(a), 622 + 80 * math.sin(a),
                  8 if i % 3 == 0 else 5, INK)
    # bells: left one dented and tilted, right one drooping off its stalk
    cv.line(118, 528, 84, 462, 26, INK); cv.line(118, 528, 84, 462, 16, STEEL_D)
    eo(cv, 76, 436, 62, 44, GOLD, ow=11, rot=-0.55)
    cv.ellipse(58, 420, 30, 16, C("#ffe08a"), rot=-0.55)
    cv.line(48, 452, 84, 424, 9, GOLD_D)          # dent crease
    cv.line(262, 528, 308, 486, 26, INK); cv.line(262, 528, 308, 486, 16, STEEL_D)
    eo(cv, 330, 500, 58, 42, GOLD, ow=11, rot=0.85)   # flopped right down
    cv.ellipse(318, 482, 26, 14, C("#ffe08a"), rot=0.85)
    # broken hammer: stem snapped, head hanging limp between the bells
    cv.line(190, 506, 196, 452, 22, INK); cv.line(190, 506, 196, 452, 13, STEEL_D)
    cv.line(196, 452, 238, 486, 18, INK); cv.line(196, 452, 238, 486, 10, STEEL_D)
    eo(cv, 246, 494, 24, 24, RED, ow=8)
    # face: baggy half-shut eyes staring at the cat, pleading
    for ex in (148, 232):
        eo(cv, ex, 590, 30, 34, C("#ffffff"), ow=8)
        cv.ellipse(ex, 584, 30, 20, C("#f2d8b8"))       # heavy lid
        cv.line(ex - 30, 592, ex + 30, 592, 8, INK)     # lid line
        cv.circle(ex + 12, 606, 11, INK)                # pupil, fixed on cat
        cv.circle(ex + 16, 602, 4, C("#ffffff"))
        cv.arc(ex, 632, 24, 0.15 * math.pi, 0.85 * math.pi, 7, C("#c9a27a"))  # eye bag
    # raised pleading brows
    cv.line(118, 544, 172, 532, 11, INK)
    cv.line(262, 544, 208, 532, 11, INK)
    # clock hands drooping from the centre like a tired moustache
    cv.line(190, 640, 146, 678, 13, INK)
    cv.line(190, 640, 238, 672, 13, INK)
    cv.circle(190, 640, 13, RED_D); cv.circle(190, 640, 13, RED_D)
    cv.arc(190, 640, 13, 0, 2 * math.pi, 6, INK)
    # small open panting mouth, tongue lolling
    eo(cv, 190, 706, 24, 20, C("#7a2d3e"), ow=7)
    cv.ellipse(202, 722, 13, 10, PINK, rot=0.5)
    # flushed, overheated cheeks
    cv.ellipse(112, 664, 22, 14, PINK)
    cv.ellipse(268, 664, 22, 14, PINK)
    # sweat flying off in every direction (teardrops, tip up)
    for (x, y, r) in ((58, 548, 15), (104, 462, 13), (40, 668, 13), (330, 692, 11)):
        po(cv, [(x, y - r * 1.7), (x + r * 0.85, y + r * 0.55),
                (x - r * 0.85, y + r * 0.55)], SWEAT, ow=5)
        cv.circle(x, y + r * 0.35, r * 0.82, SWEAT)
        cv.circle(x - r * 0.3, y + r * 0.15, r * 0.28, C("#ffffff"))
    # THE LAST ATTEMPT: skinny arm stretched right out, patting the
    # cat's cheek -- drawn last so the hand lands on the cheek
    cv.line(292, 672, 322, 650, 36, INK)
    cv.line(292, 672, 322, 650, 24, STEEL_D)
    for (fx, fy) in ((366, 602), (382, 634), (376, 668)):
        cv.line(340, 644, fx, fy, 19, INK)
        cv.line(340, 644, fx, fy, 12, STEEL)
    eo(cv, 338, 646, 33, 31, STEEL, ow=9)
    # little pat impact arcs on the cheek (soft, hopeless taps)
    cv.arc(338, 646, 58, -0.7, 0.7, 8, C("#ffffff"))
    cv.arc(338, 646, 82, -0.55, 0.55, 7, C("#ffe9b0"))
    return cv

def validate_entry_png(path):
    """Guard: entry.png must be a well-formed 1024x1024 RGB PNG under 1 MiB."""
    size = os.path.getsize(path)
    if not 10_000 <= size <= 1_048_576:
        raise ValueError(f"entry.png size {size} outside expected range")
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("entry.png missing PNG signature")
    if data[12:16] != b"IHDR":
        raise ValueError("entry.png first chunk is not IHDR")
    width, height = struct.unpack(">II", data[16:24])
    if (width, height) != (1024, 1024):
        raise ValueError(f"entry.png is {width}x{height}, expected 1024x1024")
    if data[24] != 8 or data[25] != 2:
        raise ValueError("entry.png is not 8-bit truecolour RGB")
    offset, seen_idat, seen_iend = 8, False, False
    while offset + 12 <= len(data):
        (length,) = struct.unpack(">I", data[offset:offset + 4])
        tag = data[offset + 4:offset + 8]
        body = data[offset + 8:offset + 8 + length]
        if len(body) != length:
            raise ValueError(f"entry.png chunk {tag!r} truncated")
        (stored_crc,) = struct.unpack(">I", data[offset + 8 + length:offset + 12 + length])
        if zlib.crc32(tag + body) & 0xFFFFFFFF != stored_crc:
            raise ValueError(f"entry.png chunk {tag!r} CRC mismatch")
        seen_idat = seen_idat or tag == b"IDAT"
        offset += 12 + length
        if tag == b"IEND":
            seen_iend = True
            break
    if not seen_idat or not seen_iend or offset != len(data):
        raise ValueError("entry.png does not end cleanly with IEND")
    return size

def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "entry.png")
    save_png(draw(), out_path)
    validate_entry_png(out_path)

if __name__ == "__main__":
    main()

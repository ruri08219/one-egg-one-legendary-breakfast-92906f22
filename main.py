"""'Golden Hour Plate' -- make.fun entry: One Egg, One Legendary Breakfast.

Top-down food photo: sunny-side-up egg (ONE egg, glossy yolk) with crispy
lace edge, two sourdough toast triangles (one with a melting butter pat),
two bacon strips, two tomato halves, chives, salt, steam, warm morning
light on a wooden table with a sage linen napkin.

Pure stdlib (python 3.13, no network). Renders at 512, bilinear-upscales
to 1024x1024, writes PNG (zlib level 9). Deterministic: fixed seeds only.
Output: /output/entry.png when writable, else ./entry.png.
"""
import math
import os
import random
import struct
import zlib

W = H = 512
OUT_W = OUT_H = 1024


# ---------------------------------------------------------------- helpers
def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


def ss(a, b, t):
    """smoothstep between a and b."""
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    u = (t - a) / (b - a)
    return u * u * (3.0 - 2.0 * u)


def lerp(a, b, t):
    return a + (b - a) * t


def _hash2(ix, iy, seed=0):
    n = (ix * 374761393 + iy * 668265263 + seed * 974634211) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n = (n ^ (n >> 16)) & 0xFFFFFFFF
    return n / 4294967295.0


def vnoise(x, y, seed=0):
    """Smooth value noise in [0,1]."""
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    sx = fx * fx * (3.0 - 2.0 * fx)
    sy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix + 1, iy, seed)
    c = _hash2(ix, iy + 1, seed)
    d = _hash2(ix + 1, iy + 1, seed)
    return lerp(lerp(a, b, sx), lerp(c, d, sx), sy)


def grain(x, y, seed=7):
    return _hash2(x, y, seed)


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, r, g, b):
        i = (y * self.w + x) * 3
        self.px[i] = clamp(int(r))
        self.px[i + 1] = clamp(int(g))
        self.px[i + 2] = clamp(int(b))

    def get(self, x, y):
        i = (y * self.w + x) * 3
        return self.px[i], self.px[i + 1], self.px[i + 2]

    def blend(self, x, y, r, g, b, a):
        """Blend color over current pixel with alpha a in [0,1]."""
        i = (y * self.w + x) * 3
        ia = 1.0 - a
        self.px[i] = clamp(int(r * a + self.px[i] * ia))
        self.px[i + 1] = clamp(int(g * a + self.px[i + 1] * ia))
        self.px[i + 2] = clamp(int(b * a + self.px[i + 2] * ia))


def upscale_bilinear(src, out_w, out_h, grain_amt=0.0, grain_seed=7):
    """Bilinear upscale + optional per-pixel grain. Returns a Canvas."""
    sw, sh = src.w, src.h
    out = Canvas(out_w, out_h)
    spx = src.px
    opx = out.px
    for y in range(out_h):
        sy = (y + 0.5) * sh / out_h - 0.5
        y0 = int(math.floor(sy))
        fy = sy - y0
        if y0 < 0:
            y0 = 0
            fy = 0.0
        y1 = y0 + 1
        if y1 >= sh:
            y1 = sh - 1
        wy0 = 1.0 - fy
        for x in range(out_w):
            sx = (x + 0.5) * sw / out_w - 0.5
            x0 = int(math.floor(sx))
            fx = sx - x0
            if x0 < 0:
                x0 = 0
                fx = 0.0
            x1 = x0 + 1
            if x1 >= sw:
                x1 = sw - 1
            wx0 = 1.0 - fx
            i00 = (y0 * sw + x0) * 3
            i10 = (y0 * sw + x1) * 3
            i01 = (y1 * sw + x0) * 3
            i11 = (y1 * sw + x1) * 3
            o = (y * out_w + x) * 3
            for c in range(3):
                v = (spx[i00 + c] * wx0 * wy0 + spx[i10 + c] * fx * wy0
                     + spx[i01 + c] * wx0 * fy + spx[i11 + c] * fx * fy)
                if grain_amt:
                    g = (grain(x, y, grain_seed + c) - 0.5) * grain_amt
                    v += g
                opx[o + c] = clamp(int(v))
    return out


def write_png(canvas, path):
    w, h = canvas.w, canvas.h
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += canvas.px[y * w * 3:(y + 1) * w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# --- 5x7 bitmap font (letters needed for captions) ---
_FONT = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    'Y': ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    ' ': ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    ',': ["00000", "00000", "00000", "00000", "00110", "00100", "01000"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "'": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    '-': ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    '\u00b7': ["00000", "00000", "00000", "01100", "01100", "00000", "00000"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    ':': ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
}


def draw_text(canvas, text, cx, y, scale, color, alpha=1.0):
    """Draw text centered at cx, top at y. scale = pixel size multiplier."""
    text = text.upper()
    cw = 6 * scale  # char width incl. spacing
    total = len(text) * cw - scale
    x0 = int(cx - total / 2)
    r, g, b = color
    for ci, ch in enumerate(text):
        glyph = _FONT.get(ch)
        if glyph is None:
            continue
        bx = x0 + ci * cw
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == '1':
                    for dy in range(scale):
                        for dx in range(scale):
                            px = bx + col * scale + dx
                            py = y + row * scale + dy
                            if 0 <= px < canvas.w and 0 <= py < canvas.h:
                                if alpha >= 1.0:
                                    canvas.set(px, py, r, g, b)
                                else:
                                    canvas.blend(px, py, r, g, b, alpha)


# ---------------------------------------------------------------- painting
def paint():
    c = Canvas(W, H)
    # ---------- 1. wooden table ----------
    for y in range(H):
        # warm vertical gradient + plank seams every 86 px
        gy = y / H
        base_r = lerp(133, 88, gy)
        base_g = lerp(90, 56, gy)
        base_b = lerp(52, 30, gy)
        seam = 1.0
        m = y % 86
        if m < 2:
            seam = 0.62
        for x in range(W):
            n = vnoise(x * 0.02, y * 0.09, 3)
            n2 = vnoise(x * 0.11 + 40, y * 0.35, 5)
            f = 0.9 + 0.14 * n + 0.08 * (n2 - 0.5)
            r = base_r * f * seam
            g = base_g * f * seam
            b = base_b * f * seam
            c.set(x, y, r, g, b)

    # ---------- 2. linen napkin (rounded rect, sage, NOT rotated) ----------
    # REVISER: rotation removed (was -6 deg). The tilt lifted the napkin's
    # bottom-right edge so the caption tail "LEGEND" fell off the sage onto
    # dark wood and was illegible. Flat napkin: bottom edge y=495 across
    # the full width, caption (478-492) sits fully on sage.
    cx, cy = 256, 300
    hw, hh = 225, 195
    for y in range(80, 500):
        for x in range(20, 495):
            dx = x - cx
            dy = y - cy
            if abs(dx) > hw or abs(dy) > hh:
                continue
            # rounded corner
            ex = max(0.0, abs(dx) - (hw - 28))
            ey = max(0.0, abs(dy) - (hh - 28))
            ed = math.sqrt(ex * ex + ey * ey)
            if ed > 28:
                continue
            edge = ss(28, 22, ed)
            n = vnoise(x * 0.35, y * 0.35, 9)
            r = lerp(158, 172, n)
            g = lerp(172, 184, n)
            b = lerp(134, 146, n)
            a = 1.0 - edge * 0.55
            c.blend(x, y, r, g, b, a)

    # ---------- 3. plate shadow + plate (shifted up 8 px) ----------
    pcx, pcy, pr = 256, 268, 200
    # plate shadow: crescent outside the plate disc only
    for y in range(60, 512):
        for x in range(40, 480):
            dx = x - (pcx + 7)
            dy = y - (pcy + 12)
            d = math.sqrt(dx * dx + dy * dy)
            dp = math.sqrt((x - pcx) ** 2 + (y - pcy) ** 2)
            if d < pr + 14 and dp > pr - 2:
                a = 0.30 * (1.0 - ss(pr - 2, pr + 14, d))
                if a > 0:
                    cr, cg, cb = c.get(x, y)
                    c.set(x, y, cr * (1 - a), cg * (1 - a), cb * (1 - a))
    # REVISER: loop ranges widened (were y 84..500). The old y-start clipped
    # the plate's top 8 rows -- out_a.png shows wood-coloured pixels at the
    # plate's top edge. Full disc is now painted.
    for y in range(60, 480):
        for x in range(48, 465):
            dx = x - pcx
            dy = y - pcy
            d = math.sqrt(dx * dx + dy * dy)
            if d > pr:
                continue
            # warm white ceramic, brighter rim ring, soft inner well
            t = d / pr
            r = lerp(251, 238, t)
            g = lerp(248, 232, t)
            b = lerp(241, 220, t)
            if 0.88 < t < 0.96:  # rim highlight ring
                r, g, b = 255, 253, 247
            if 0.80 < t < 0.84:  # well ring
                r, g, b = r * 0.94, g * 0.94, b * 0.94
            edge = 1.0 - ss(pr - 3, pr, d)
            c.blend(x, y, r, g, b, edge)

    # ---------- 4. tomato halves (shifted up 8 px) ----------
    def tomato(tx, ty, tr):
        for y in range(int(ty - tr - 2), int(ty + tr + 3)):
            for x in range(int(tx - tr - 2), int(tx + tr + 3)):
                dx = x - tx
                dy = y - ty
                d = math.sqrt(dx * dx + dy * dy)
                if d > tr:
                    continue
                t = d / tr
                r = lerp(226, 178, t)
                g = lerp(72, 44, t)
                b = lerp(40, 26, t)
                if t < 0.62:  # inner flesh
                    r, g, b = 244, 116, 78
                if t < 0.30:
                    r, g, b = 250, 158, 110
                edge = 1.0 - ss(tr - 2, tr, d)
                c.blend(x, y, r, g, b, edge)
        # seeds
        for k in range(5):
            a = k * 1.2566 + 0.5
            sx = int(tx + math.cos(a) * tr * 0.42)
            sy = int(ty + math.sin(a) * tr * 0.42)
            for dy in range(-2, 3):
                for dx in range(-1, 2):
                    c.blend(sx + dx, sy + dy, 247, 205, 160, 0.85)

    # REVISER: tomato 1 nudged inward (388,144) -> (378,147). Pixel probe
    # of out_a.png showed its outer edge reaching ~10 px past the plate rim
    # (red pixels at distance 405-410 from plate centre, rim at 400).
    tomato(378, 147, 27)
    tomato(420, 284, 23)

    # ---------- 5. toast triangles (shifted up 8 px) ----------
    def tri_inside(x, y, v0, v1, v2):
        def sign(ax, ay, bx, by, cx, cy):
            return (ax - cx) * (by - cy) - (bx - cx) * (ay - cy)
        d1 = sign(x, y, v0[0], v0[1], v1[0], v1[1])
        d2 = sign(x, y, v1[0], v1[1], v2[0], v2[1])
        d3 = sign(x, y, v2[0], v2[1], v0[0], v0[1])
        neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
        pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
        return not (neg and pos)

    def toast(v0, v1, v2, butter):
        xs = [v[0] for v in (v0, v1, v2)]
        ys = [v[1] for v in (v0, v1, v2)]
        for y in range(int(min(ys)) - 2, int(max(ys)) + 3):
            for x in range(int(min(xs)) - 2, int(max(xs)) + 3):
                if not tri_inside(x, y, v0, v1, v2):
                    continue
                # distance to nearest edge (approx via min edge distance)
                def edist(px, py, ax, ay, bx, by):
                    vx, vy = bx - ax, by - ay
                    wx, wy = px - ax, py - ay
                    t = max(0.0, min(1.0, (wx * vx + wy * vy) / (vx * vx + vy * vy)))
                    dx, dy = px - (ax + t * vx), py - (ay + t * vy)
                    return math.sqrt(dx * dx + dy * dy)
                de = min(edist(x, y, *v0, *v1), edist(x, y, *v1, *v2),
                         edist(x, y, *v2, *v0))
                n = vnoise(x * 0.25, y * 0.25, 11)
                if de < 7:  # crust
                    r = lerp(150, 120, n)
                    g = lerp(96, 74, n)
                    b = lerp(38, 28, n)
                else:  # crumb
                    r = lerp(228, 210, n)
                    g = lerp(172, 152, n)
                    b = lerp(96, 82, n)
                    # toast speckles
                    if grain(x, y, 21) > 0.93:
                        r, g, b = 120, 76, 26
                c.set(x, y, r, g, b)
        if butter:
            bx, by = butter
            for y in range(by - 8, by + 9):
                for x in range(bx - 11, bx + 12):
                    # small rounded-square butter pat (not a circle: must not
                    # read as a second yolk)
                    ax = abs(x - bx) / 11.0
                    ay = abs(y - by) / 8.0
                    if ax > 1 or ay > 1:
                        continue
                    corner = max(0.0, ax - 0.72) + max(0.0, ay - 0.68)
                    if corner > 0.42:
                        continue
                    r, g, b = 250, 214, 92
                    c.blend(x, y, r, g, b, 0.95)
            # melt drip below the pat
            for y in range(by + 8, by + 15):
                for x in range(bx - 3, bx + 4):
                    c.blend(x, y, 250, 214, 92, 0.55)

    toast((318, 168), (440, 190), (344, 282), (372, 222))
    toast((336, 294), (442, 306), (378, 374), None)

    # ---------- 6. bacon strips (shifted up 8 px) ----------
    def bacon(x0, y0, x1, y1, phase):
        length = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        nx, ny = -uy, ux
        for i in range(int(length)):
            t = i / length
            cx = x0 + ux * i
            cy = y0 + uy * i + 9 * math.sin(t * 5.2 + phase)
            w = 13 + 3 * math.sin(t * 9.0 + phase * 2)
            for off in range(-16, 17):
                px = int(cx + nx * off)
                py = int(cy + ny * off)
                if not (0 <= px < W and 0 <= py < H):
                    continue
                ad = abs(off)
                if ad > w:
                    continue
                # fat stripes along the strip
                stripe = math.sin(off * 0.9 + t * 22.0)
                if stripe > 0.55:
                    r, g, b = 233, 176, 131
                else:
                    r, g, b = 158, 59, 34
                    if ad > w - 3:
                        r, g, b = 110, 36, 19
                # gloss
                if off < -w + 5:
                    r, g, b = min(255, r + 40), min(255, g + 30), min(255, b + 20)
                edge = 1.0 - ss(w - 2, w, ad)
                c.blend(px, py, r, g, b, edge)

    bacon(140, 364, 285, 394, 0.7)
    bacon(148, 398, 290, 426, 2.1)

    # ---------- 7. egg white blob (shifted up 8 px) ----------
    ecx, ecy, er = 216, 244, 92
    for y in range(ecy - er - 14, ecy + er + 15):
        for x in range(ecx - er - 14, ecx + er + 15):
            dx = x - ecx
            dy = y - ecy
            d = math.sqrt(dx * dx + dy * dy)
            if d > er + 14:
                continue
            th = math.atan2(dy, dx)
            wob = 1 + 0.07 * math.sin(5 * th + 1.3) + 0.05 * math.sin(8 * th + 4.1) \
                + 0.04 * (vnoise(th * 1.5 + 9, 0.5, 13) - 0.5) * 2
            rr = er * wob
            if d > rr:
                continue
            edge = 1.0 - ss(rr - 5, rr, d)
            # thin translucent edge + browned lace near rim
            n = vnoise(x * 0.3, y * 0.3, 15)
            r, g, b = 253, 251, 243
            if d > rr - 10 and n > 0.62:
                r, g, b = 214, 160, 94
            if d > rr - 4:
                r, g, b = 244, 238, 224
            c.blend(x, y, r, g, b, edge)
    # glossy highlight on the white (shifted up 8 px)
    for y in range(172, 216):
        for x in range(150, 205):
            dx = (x - 176) / 30.0
            dy = (y - 192) / 20.0
            d2 = dx * dx + dy * dy
            if d2 < 1:
                c.blend(x, y, 255, 255, 255, 0.16 * (1 - d2))

    # ---------- 8. yolk dome (shifted up 8 px) ----------
    ycx, ycy, yr = 214, 242, 41
    for y in range(ycy - yr - 2, ycy + yr + 3):
        for x in range(ycx - yr - 2, ycx + yr + 3):
            dx = x - ycx
            dy = y - ycy
            d = math.sqrt(dx * dx + dy * dy)
            if d > yr:
                continue
            t = d / yr
            r = lerp(255, 240, t)
            g = lerp(194, 125, t)
            b = lerp(28, 0, t)
            # dome shading: brighter top-left
            dome = 1.0 - 0.22 * t * t
            r, g, b = r * dome + 12, g * dome + 6, b * dome
            edge = 1.0 - ss(yr - 2, yr, d)
            c.blend(x, y, r, g, b, edge)
    # specular highlight on yolk (shifted up 8 px)
    for y in range(216, 238):
        for x in range(192, 216):
            dx = (x - 203) / 12.0
            dy = (y - 226) / 9.0
            d2 = dx * dx + dy * dy
            if d2 < 1:
                c.blend(x, y, 255, 246, 220, 0.55 * (1 - d2))

    # ---------- 9. chives + salt ----------
    # REVISER: chives are kept OFF the yolk -- any chive pixel within the
    # yolk radius + 4 px of the yolk centre is skipped, so no green fleck
    # lands on the glossy yolk. Salt dots are likewise kept off the yolk
    # (radius + 2 px) to keep the dome clean.
    rnd = random.Random(42)
    for _ in range(26):
        a = rnd.uniform(0, 6.283)
        rr = rnd.uniform(0, 86)
        px = int(ecx + math.cos(a) * rr)
        py = int(ecy + math.sin(a) * rr * 0.9)
        ln = rnd.randint(3, 6)
        an = rnd.uniform(0, 6.283)
        for k in range(ln):
            x = int(px + math.cos(an) * k)
            y = int(py + math.sin(an) * k)
            if math.hypot(x - ycx, y - ycy) < yr + 4:
                continue
            c.blend(x, y, 63, 122, 46, 0.9)
    for _ in range(14):
        px = rnd.randint(150, 290)
        py = rnd.randint(176, 316)
        if math.hypot(px - ycx, py - ycy) < yr + 2:
            continue
        c.blend(px, py, 255, 255, 255, 0.8)
        c.blend(px + 1, py, 255, 255, 255, 0.5)

    # ---------- 10. steam (shifted up 8 px) ----------
    # REVISER (2026-12-05): richer steam wisps rising from the hot egg.
    # Was 3 thin columns, alpha 0.18, rising from y=181 up to y=34. Now 4
    # columns (a fourth wisp over the egg's left side at x=164), alpha
    # 0.30, rising higher to y=18, and each wisp's width breathes with
    # height (sigma 8..12) so the columns read as curling steam rather
    # than flat streaks. Still fully deterministic (fixed phases).
    for col, ph in ((164, 5.1), (188, 0.0), (214, 1.7), (240, 3.4)):
        for y in range(18, 181):
            rise = (181 - y) / 163.0
            cx = col + 8 * math.sin((181 - y) * 0.05 + ph)
            sigma = 8.0 + 4.0 * math.sin((181 - y) * 0.03 + ph * 2.0)
            for x in range(int(cx) - 20, int(cx) + 21):
                d = abs(x - cx)
                a = 0.30 * math.exp(-(d / sigma) ** 2) * (0.4 + 0.6 * rise)
                if a > 0.004:
                    c.blend(x, y, 255, 255, 255, a)

    # ---------- 11. warm light + vignette ----------
    for y in range(H):
        for x in range(W):
            lx = (x - 180) / 300.0
            ly = (y - 130) / 300.0
            warm = 1.0 + 0.10 * math.exp(-(lx * lx + ly * ly))
            dx = (x - 256) / 256.0
            dy = (y - 256) / 256.0
            dd = math.sqrt(dx * dx + dy * dy)
            vig = 1.0 - 0.26 * ss(0.62, 1.05, dd)
            f = warm * vig
            cr, cg, cb = c.get(x, y)
            c.set(x, y, cr * f, cg * f, cb * f)

    # ---------- 12. caption (sits on the napkin, good contrast) ----------
    # Plate bottom edge is now y=468 (512-scale); caption top y=478 leaves
    # a 10 px gap. Napkin (flat, bottom edge y=495) carries the whole line.
    draw_text(c, "ONE EGG \u00b7 ONE PAN \u00b7 ONE LEGEND", 256, 478, 2,
              (52, 38, 24), 0.9)
    return c


def main():
    canvas = paint()
    out = upscale_bilinear(canvas, OUT_W, OUT_H, grain_amt=0.0)
    # Grader runs with /output writable; local runs fall back to ./entry.png.
    path = "/output/entry.png"
    try:
        size = write_png(out, path)
    except OSError:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "entry.png")
        size = write_png(out, path)
    print("wrote", path, size, "bytes")


if __name__ == "__main__":
    main()

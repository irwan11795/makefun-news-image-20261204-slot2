#!/usr/bin/env python3
"""The World in One Day -- Painted Real. News-image entry for make.fun.

A single-file, standard-library-only program. It draws a 1024x1024
front page for Friday 4 December 2026: masthead, red ticker, numbers
strip, 15 illustrated news cards in a painted-real watercolour style,
a pinned world map, an ALSO list, a DATE CHECK box and a chip legend.

Everything is drawn by hand in this file: a tiny TrueType reader and a
4x4-supersampling glyph rasteriser, a scanline polygon filler, a PNG
encoder, painterly scene painters and a hand-written coastline set.
No third-party modules, no network, no clock, no environment input
other than MAKEFUN_OUTPUT_DIR. Two runs from any directory produce
byte-identical output.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
PAPER = (250, 246, 238)      # warm newsprint
PAPER2 = (244, 238, 226)     # slightly deeper panel
INK = (24, 22, 20)           # near-black text
BLACK = (16, 14, 13)
RED = (178, 34, 28)          # masthead red / ticker red / pin red
RED_DK = (140, 22, 20)
GOLD = (198, 152, 60)        # masthead kicker gold
NAVY = (31, 58, 95)          # pin navy / map sea dark
SEA = (214, 230, 235)        # map sea
LAND = (216, 200, 158)       # map land
LAND_EDGE = (150, 128, 84)
GREY = (110, 104, 96)
LINE = (190, 180, 166)
BLUE_CHIP = (36, 84, 160)
GREEN_CHIP = (34, 120, 70)
AMBER_CHIP = (176, 124, 18)
CARD_BG = (255, 253, 248)
WHITE = (255, 255, 255)

# ---------------------------------------------------------------- RNG
class Rng:
    """Deterministic xorshift32; one stream per painted region."""

    def __init__(self, seed):
        self.s = (seed * 2654435761 + 40503) & 0xFFFFFFFF or 1

    def next(self):
        s = self.s
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        self.s = s & 0xFFFFFFFF
        return self.s

    def below(self, n):
        return self.next() % n

    def jitter(self, n):
        return self.below(2 * n + 1) - n


def _hash2(x, y, seed):
    h = (x * 374761393 + y * 668265263 + seed * 974634211) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return h


# ---------------------------------------------------------------- canvas
class Img:
    def __init__(self, w, h, bg=PAPER):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)
        r, g, b = bg
        for i in range(0, len(self.buf), 3):
            self.buf[i] = r
            self.buf[i + 1] = g
            self.buf[i + 2] = b

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i] = c[0]
            self.buf[i + 1] = c[1]
            self.buf[i + 2] = c[2]

    def blend(self, x, y, c, a):
        """Blend colour c over pixel (x, y); a in 0..255."""
        if a <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        i = (y * self.w + x) * 3
        if a >= 255:
            self.buf[i] = c[0]
            self.buf[i + 1] = c[1]
            self.buf[i + 2] = c[2]
            return
        inv = 255 - a
        self.buf[i] = (c[0] * a + self.buf[i] * inv) // 255
        self.buf[i + 1] = (c[1] * a + self.buf[i + 1] * inv) // 255
        self.buf[i + 2] = (c[2] * a + self.buf[i + 2] * inv) // 255

    def fill(self, x0, y0, x1, y1, c):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.h, y1)
        for y in range(y0, y1):
            base = (y * self.w + x0) * 3
            for x in range(x0, x1):
                i = base + (x - x0) * 3
                self.buf[i] = c[0]
                self.buf[i + 1] = c[1]
                self.buf[i + 2] = c[2]

    def hline(self, x0, x1, y, c):
        if y < 0 or y >= self.h:
            return
        if x0 > x1:
            x0, x1 = x1, x0
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        for x in range(x0, x1 + 1):
            i = (y * self.w + x) * 3
            self.buf[i] = c[0]
            self.buf[i + 1] = c[1]
            self.buf[i + 2] = c[2]

    def vline(self, x, y0, y1, c):
        if x < 0 or x >= self.w:
            return
        if y0 > y1:
            y0, y1 = y1, y0
        y0 = max(0, y0)
        y1 = min(self.h - 1, y1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x) * 3
            self.buf[i] = c[0]
            self.buf[i + 1] = c[1]
            self.buf[i + 2] = c[2]

    def line(self, x0, y0, x1, y1, c):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.px(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def line_w(self, x0, y0, x1, y1, c, wdt=2):
        for k in range(-(wdt // 2), wdt // 2 + 1):
            self.line(x0 + k, y0, x1 + k, y1, c)
            self.line(x0, y0 + k, x1, y1 + k, c)

    def circle(self, cx, cy, r, c):
        for y in range(cy - r, cy + r + 1):
            dy = y - cy
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.hline(cx - dx, cx + dx, y, c)

    def ring(self, cx, cy, r, c, t=1):
        for k in range(t):
            rr = r - k
            for a in range(0, 360):
                th = a * math.pi / 180.0
                self.px(int(cx + rr * math.cos(th)), int(cy + rr * math.sin(th)), c)

    def ellipse(self, cx, cy, rx, ry, c):
        for y in range(cy - ry, cy + ry + 1):
            dy = (y - cy) / float(ry)
            dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
            self.hline(cx - dx, cx + dx, y, c)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        h = max(1, y1 - y0)
        for y in range(y0, y1):
            t = (y - y0) / float(h)
            c = (int(top[0] + (bot[0] - top[0]) * t),
                 int(top[1] + (bot[1] - top[1]) * t),
                 int(top[2] + (bot[2] - top[2]) * t))
            self.hline(x0, x1 - 1, y, c)

    def poly(self, pts, c):
        """Scanline even-odd fill of a polygon given as [(x, y), ...]."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for y in range(y0, y1):
            xs = []
            for i in range(n):
                x0, yy0 = pts[i]
                x1, yy1 = pts[(i + 1) % n]
                if (yy0 <= y < yy1) or (yy1 <= y < yy0):
                    if yy1 != yy0:
                        xs.append(x0 + (y - yy0) * (x1 - x0) / float(yy1 - yy0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.hline(int(math.ceil(xs[k])), int(math.floor(xs[k + 1])), y, c)

    def poly_outline(self, pts, c):
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            self.line(int(x0), int(y0), int(x1), int(y1), c)

    def rrect(self, x0, y0, x1, y1, r, c):
        self.fill(x0 + r, y0, x1 - r, y1, c)
        self.fill(x0, y0 + r, x1, y1 - r, c)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, c)

    def speckle(self, x0, y0, x1, y1, seed, amt=7):
        """Painterly grain: deterministic per-pixel ±amt noise."""
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                n = (_hash2(x, y, seed) % (2 * amt + 1)) - amt
                if n:
                    i = (y * self.w + x) * 3
                    self.buf[i] = max(0, min(255, self.buf[i] + n))
                    self.buf[i + 1] = max(0, min(255, self.buf[i + 1] + n))
                    self.buf[i + 2] = max(0, min(255, self.buf[i + 2] + n))

    def streaks(self, x0, y0, x1, y1, seed, c, alpha=26, count=14):
        """Faint horizontal brush streaks across a region."""
        rng = Rng(seed)
        for _ in range(count):
            y = y0 + rng.below(max(1, y1 - y0))
            xa = x0 + rng.below(max(1, (x1 - x0) // 2))
            xb = xa + (x1 - x0) // 2 + rng.below(max(1, (x1 - x0) // 2))
            for x in range(xa, min(x1, xb)):
                self.blend(x, y, c, alpha)
                if rng.below(3) == 0:
                    self.blend(x, y + 1, c, alpha // 2)


def png_bytes(img):
    raw = bytearray()
    stride = img.w * 3
    for y in range(img.h):
        raw.append(0)
        raw += img.buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", img.w, img.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- TrueType
def _u16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def _i16(b, o):
    return struct.unpack_from(">h", b, o)[0]


def _u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


class TTF:
    """Minimal TrueType reader: cmap (fmt 4/12), glyf outlines, hmtx."""

    def __init__(self, path):
        with open(path, "rb") as fh:
            self.data = fh.read()
        d = self.data
        ntab = _u16(d, 4)
        self.tables = {}
        for i in range(ntab):
            off = 12 + i * 16
            tag = d[off:off + 4].decode("latin-1")
            self.tables[tag] = (_u32(d, off + 8), _u32(d, off + 12))
        head = self.tables["head"][0]
        self.upem = _u16(d, head + 18)
        cmap_off = self.tables["cmap"][0]
        self.cmap = {}
        nsub = _u16(d, cmap_off + 2)
        best = None
        for i in range(nsub):
            plat, enc = _u16(d, cmap_off + 4 + i * 8), _u16(d, cmap_off + 6 + i * 8)
            sub = _u32(d, cmap_off + 8 + i * 8)
            fmt = _u16(d, cmap_off + sub)
            if plat == 3 and enc in (1, 10):
                best = cmap_off + sub
                break
            if plat == 0 and best is None:
                best = cmap_off + sub
        if best is None:
            raise ValueError("no cmap in " + path)
        fmt = _u16(d, best)
        if fmt == 4:
            seg2 = _u16(d, best + 6) // 2
            end_off = best + 14
            start_off = end_off + 2 * seg2 + 2
            delta_off = start_off + 2 * seg2
            range_off = delta_off + 2 * seg2
            for s in range(seg2):
                end = _u16(d, end_off + 2 * s)
                start = _u16(d, start_off + 2 * s)
                delta = _i16(d, delta_off + 2 * s)
                ro = _u16(d, range_off + 2 * s)
                if end == 0xFFFF and start == 0xFFFF:
                    break
                for cp in range(start, end + 1):
                    if ro == 0:
                        g = (cp + delta) & 0xFFFF
                    else:
                        go = range_off + 2 * s + ro + 2 * (cp - start)
                        g = _u16(d, go)
                        if g:
                            g = (g + delta) & 0xFFFF
                    if g:
                        self.cmap[cp] = g
        elif fmt == 12:
            n = _u32(d, best + 12)
            for i in range(n):
                o = best + 16 + i * 12
                s, e, g = _u32(d, o), _u32(d, o + 4), _u32(d, o + 8)
                for cp in range(s, e + 1):
                    self.cmap[cp] = g + (cp - s)
        else:
            raise ValueError("unsupported cmap format %d" % fmt)
        hhea = self.tables["hhea"][0]
        self.ascent = _i16(d, hhea + 4)
        self.descent = _i16(d, hhea + 6)
        self.nhmtx = _u16(d, hhea + 34)
        hmtx = self.tables["hmtx"][0]
        self.adv = []
        for i in range(self.nhmtx):
            self.adv.append(_u16(d, hmtx + i * 4))
        self.loca = self.tables["loca"][0]
        self.glyf = self.tables["glyf"][0]
        self.maxp = self.tables["maxp"][0]
        self.nglyphs = _u16(d, self.maxp + 4)
        self.index_fmt = _i16(d, head + 50)
        self._glyph_cache = {}

    def _glyph_off(self, gid):
        if self.index_fmt == 0:
            o = self.loca + gid * 2
            a, b = _u16(self.data, o) * 2, _u16(self.data, o + 2) * 2
        else:
            o = self.loca + gid * 4
            a, b = _u32(self.data, o), _u32(self.data, o + 4)
        return self.glyf + a, self.glyf + b

    def advance(self, ch):
        gid = self.cmap.get(ord(ch), 0)
        if gid < len(self.adv):
            return self.adv[gid]
        return self.adv[0] if self.adv else 0

    def outline(self, ch):
        """Return (advance_units, [contour, ...]); contour = [(x, y), ...]
        already flattened to line segments in font units, y up."""
        gid = self.cmap.get(ord(ch), 0)
        if gid in self._glyph_cache:
            return self._glyph_cache[gid]
        out = self._outline_gid(gid, 0)
        self._glyph_cache[gid] = out
        return out

    def _outline_gid(self, gid, depth):
        if depth > 3 or gid >= self.nglyphs:
            return (0, [])
        a, b = self._glyph_off(gid)
        if b <= a:
            adv = self.adv[gid] if gid < len(self.adv) else 0
            return (adv, [])
        d = self.data
        ncont = _i16(d, a)
        adv = self.adv[gid] if gid < len(self.adv) else 0
        if ncont < 0:  # composite glyph
            p = a + 10
            contours = []
            while True:
                flags, comp = _u16(d, p), _u16(d, p + 2)
                p += 4
                dx = dy = 0
                if flags & 0x0001:
                    dx, dy = _i16(d, p), _i16(d, p + 2)
                    p += 4
                else:
                    dx, dy = d[p], d[p + 1]
                    p += 2
                sub_adv, sub = self._outline_gid(comp, depth + 1)
                for cont in sub:
                    contours.append([(x + dx, y + dy) for x, y in cont])
                if not (flags & 0x0020):
                    break
            return (adv, contours)
        if ncont == 0:
            return (adv, [])
        ends = [_u16(d, a + 10 + 2 * i) for i in range(ncont)]
        p = a + 10 + 2 * ncont + 2
        npts = ends[-1] + 1
        flags = []
        while len(flags) < npts:
            f = d[p]
            p += 1
            flags.append(f)
            if f & 0x08:
                for _ in range(d[p]):
                    flags.append(f)
                p += 1
        xs = []
        x = 0
        for f in flags:
            if f & 0x02:
                v = d[p]
                p += 1
                x += v if (f & 0x10) else -v
            elif not (f & 0x10):
                x += _i16(d, p)
                p += 2
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 0x04:
                v = d[p]
                p += 1
                y += v if (f & 0x20) else -v
            elif not (f & 0x20):
                y += _i16(d, p)
                p += 2
            ys.append(y)
        contours = []
        start = 0
        for ci in range(ncont):
            end = ends[ci]
            pts = [(xs[i], ys[i], bool(flags[i] & 0x01))
                   for i in range(start, end + 1)]
            start = end + 1
            contours.append(self._flatten(pts))
        return (adv, contours)

    @staticmethod
    def _flatten(pts):
        """TrueType contour -> polyline of (x, y) in font units."""
        if not pts:
            return []
        # rotate so the contour starts on-curve
        if not pts[0][2]:
            if pts[-1][2]:
                pts = [pts[-1]] + pts[:-1]
            else:
                mx = (pts[0][0] + pts[-1][0]) // 2
                my = (pts[0][1] + pts[-1][1]) // 2
                pts = [(mx, my, True)] + pts
        out = [(pts[0][0], pts[0][1])]
        i = 1
        n = len(pts)
        while i < n:
            x, y, on = pts[i]
            if on:
                out.append((x, y))
                i += 1
                continue
            # quadratic: control (x, y); endpoint is next point or midpoint
            cx, cy = x, y
            if i + 1 < n:
                nx, ny, non = pts[i + 1]
                if non:
                    ex, ey = nx, ny
                    i += 2
                else:
                    ex, ey = (cx + nx) // 2, (cy + ny) // 2
                    i += 1
            else:
                ex, ey = out[0]
                i += 1
            sx, sy = out[-1]
            seg = max(2, int(math.hypot(ex - sx, ey - sy) / 24) + 1)
            for k in range(1, seg + 1):
                t = k / float(seg)
                mt = 1.0 - t
                out.append((mt * mt * sx + 2 * mt * t * cx + t * t * ex,
                            mt * mt * sy + 2 * mt * t * cy + t * t * ey))
        return out


SS = 4  # glyph supersampling factor


class Font:
    def __init__(self, path):
        self.ttf = TTF(path)
        self._bmp = {}

    def _bitmap(self, ch, size):
        key = (ch, size)
        if key in self._bmp:
            return self._bmp[key]
        adv_u, contours = self.ttf.outline(ch)
        scale = size / float(self.ttf.upem)
        # glyph bounds in pixels
        minx = miny = 1 << 30
        maxx = maxy = -(1 << 30)
        for cont in contours:
            for x, y in cont:
                px, py = x * scale, y * scale
                minx = min(minx, px)
                maxx = max(maxx, px)
                miny = min(miny, py)
                maxy = max(maxy, py)
        if minx > maxx:  # empty glyph (e.g. space)
            res = (int(round(adv_u * scale)), 0, 0, 0, 0, b"")
            self._bmp[key] = res
            return res
        pad = 2
        bx0 = int(math.floor(minx)) - pad
        by0 = int(math.floor(miny)) - pad
        bw = int(math.ceil(maxx)) - bx0 + 2 * pad
        bh = int(math.ceil(maxy)) - by0 + 2 * pad
        # render at SSx into a coverage grid, then average down
        sw, sh = bw * SS, bh * SS
        cov = bytearray(sw * sh)
        # all contours together, one even-odd pass per scanline: the inner
        # contour of a counter (o, d, g ...) must punch a hole, not refill
        polys = []
        for cont in contours:
            pts = [((x * scale - bx0) * SS, (by0 + bh - y * scale) * SS)
                   for x, y in cont]
            if len(pts) >= 3:
                polys.append(pts)
        for yy in range(sh):
            yc = yy + 0.5
            xs = []
            for pts in polys:
                n = len(pts)
                for i in range(n):
                    x0, y0p = pts[i]
                    x1, y1p = pts[(i + 1) % n]
                    if (y0p <= yc < y1p) or (y1p <= yc < y0p):
                        xs.append(x0 + (yc - y0p) * (x1 - x0) / (y1p - y0p))
            if not xs:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(sw, int(math.floor(xs[k + 1])))
                for xx in range(xa, xb):
                    cov[yy * sw + xx] = 1
        alpha = bytearray(bw * bh)
        for gy in range(bh):
            for gx in range(bw):
                s = 0
                for sy in range(SS):
                    row = cov[(gy * SS + sy) * sw + gx * SS:(gy * SS + sy) * sw + gx * SS + SS]
                    s += sum(row)
                alpha[gy * bw + gx] = (s * 255) // (SS * SS)
        res = (int(round(adv_u * scale)), bx0, by0, bw, bh, bytes(alpha))
        self._bmp[key] = res
        return res

    def width(self, text, size):
        scale = size / float(self.ttf.upem)
        total = 0.0
        for ch in text:
            if ch == "→":
                total += size * 0.74
            else:
                total += self.ttf.advance(ch) * scale
        return total

    def draw(self, img, x, y, text, size, color, align="left"):
        """Draw text with its baseline at (x, y). align: left/center/right."""
        w = self.width(text, size)
        if align == "center":
            x -= w / 2.0
        elif align == "right":
            x -= w
        cx = int(round(x))
        for ch in text:
            if ch == "→":  # not in the subset fonts: draw a vector arrow
                aw = int(size * 0.62)
                ay = int(y) - int(size * 0.32)
                img.line_w(cx + 1, ay, cx + aw - 3, ay, color, max(1, size // 9))
                hx, hy = cx + aw - 1, ay
                img.line(hx, hy, hx - int(size * 0.28), hy - int(size * 0.22), color)
                img.line(hx, hy, hx - int(size * 0.28), hy + int(size * 0.22), color)
                cx += aw + int(size * 0.12)
                continue
            adv, bx0, by0, bw, bh, alpha = self._bitmap(ch, size)
            if bw and bh:
                top = int(y) - by0 - bh
                for gy in range(bh):
                    row = gy * bw
                    yy = top + gy
                    if yy < 0 or yy >= img.h:
                        continue
                    for gx in range(bw):
                        a = alpha[row + gx]
                        if a:
                            img.blend(cx + bx0 + gx, yy, color, a)
            cx += adv
        return cx

    def draw_outline(self, img, x, y, text, size, color, edge, align="left"):
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1),
                       (-1, 1), (1, 1)):
            self.draw(img, x + dx, y + dy, text, size, edge, align)
        self.draw(img, x, y, text, size, color, align)


def wrap_text(font, text, size, maxw):
    """Greedy word wrap; returns list of lines (never splits a word)."""
    words = text.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if font.width(trial, size) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines

# ---------------------------------------------------------------- scenes
# Painted-real: warm natural colour, full backgrounds (sky/sea/land),
# soft shapes with jittered edges, grain + brush streaks, small labels
# painted inside the picture. Each painter fills exactly its rect.

def _label(img, font, x, y, text, size, fg, edge):
    font.draw_outline(img, x, y, text, size, fg, edge)


def _ridge(img, x0, x1, base, peak, color, seed, jag=6):
    rng = Rng(seed)
    n = max(3, (x1 - x0) // 7)
    pts = [(x0, base)]
    for i in range(n + 1):
        px = x0 + (x1 - x0) * i / float(n)
        py = base - peak * (0.35 + 0.65 * abs(math.sin(i * 1.7 + seed))) \
            + rng.jitter(jag)
        pts.append((px, py))
    pts.append((x1, base))
    img.poly(pts, color)


def _sea(img, x, y, w, h, top, bot, seed):
    img.vgrad(x, y, x + w, y + h, top, bot)
    rng = Rng(seed)
    for _ in range(h // 3):
        wy = y + rng.below(h)
        xa = x + rng.below(w // 2)
        xb = xa + w // 3 + rng.below(w // 3)
        for px in range(xa, min(x + w, xb)):
            img.blend(px, wy, WHITE, 22)
    img.streaks(x, y, x + w, y + h, seed + 5, WHITE, 14, 8)


def _cloud(img, cx, cy, rx, ry, color, alpha=150):
    for k, (ox, oy, rr) in enumerate(((-rx // 2, 0, rx // 2),
                                      (0, -ry // 3, rx // 3),
                                      (rx // 2, 0, rx // 2))):
        for yy in range(cy + oy - rr, cy + oy + rr + 1):
            dy = yy - (cy + oy)
            dx = int(math.sqrt(max(0, rr * rr - dy * dy)))
            for xx in range(cx + ox - dx, cx + ox + dx + 1):
                img.blend(xx, yy, color, alpha)


def _jet(img, cx, cy, s, color):
    # F-16 silhouette, nose up-right
    pts = [(cx - 3.2 * s, cy + 0.4 * s), (cx - 1.2 * s, cy + 0.1 * s),
           (cx + 0.6 * s, cy - 0.7 * s), (cx + 3.4 * s, cy - 1.5 * s),
           (cx + 2.6 * s, cy - 0.4 * s), (cx + 1.4 * s, cy + 0.2 * s),
           (cx + 2.2 * s, cy + 1.0 * s), (cx + 0.4 * s, cy + 0.7 * s),
           (cx - 1.6 * s, cy + 1.2 * s), (cx - 2.8 * s, cy + 1.4 * s)]
    img.poly([(int(px), int(py)) for px, py in pts], color)


def _parachute(img, cx, cy, r, color):
    for a in range(180, 361, 4):
        th = a * math.pi / 180.0
        img.px(int(cx + r * math.cos(th)), int(cy + r * math.sin(th) * 0.62), color)
    img.ellipse(cx, cy, r, int(r * 0.62), color)
    for k in (-2, -1, 0, 1, 2):
        img.line(cx + k * r // 3, cy + int(r * 0.5), cx + k * r // 6, cy + int(r * 1.5),
                 (60, 50, 44))
    img.circle(cx, cy + int(r * 1.6), max(1, r // 6), (60, 50, 44))


def _candle(img, x, y, h, color):
    img.fill(x, y - h, x + 3, y, color)
    img.ellipse(x + 1, y - h - 3, 2, 4, (255, 196, 66))
    img.ellipse(x + 1, y - h - 2, 1, 2, (255, 232, 150))


def scene_f16(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (232, 150, 84), (246, 196, 128))
    img.circle(x + int(w * 0.78), y + int(h * 0.30), max(6, h // 5),
               (255, 226, 170))
    _cloud(img, x + int(w * 0.3), y + int(h * 0.28),
           min(w // 6, max(12, h // 2)), 5, (255, 240, 214))
    _sea(img, x, y + int(h * 0.62), w, h - int(h * 0.62),
         (52, 110, 138), (30, 74, 102), 11)
    # distant shore line
    img.hline(x, x + w - 1, y + int(h * 0.62), (120, 96, 70))
    _jet(img, x + int(w * 0.42), y + int(h * 0.34), max(4, h // 7), (52, 44, 40))
    img.line(x + int(w * 0.42) - 3 * max(4, h // 7), y + int(h * 0.34) + 2,
             x + int(w * 0.16), y + int(h * 0.20), (250, 240, 222))
    _parachute(img, x + int(w * 0.62), y + int(h * 0.22), max(6, h // 6),
               (250, 244, 238))
    # uncrewed drone boat
    bx, by = x + int(w * 0.72), y + int(h * 0.78)
    img.poly([(bx - 12, by), (bx + 12, by), (bx + 8, by + 4), (bx - 8, by + 4)],
             (40, 44, 48))
    img.fill(bx - 3, by - 5, bx + 3, by, (200, 206, 210))
    _label(img, F["sansb"], x + 28, y + 13, "F-16", 11, WHITE, (40, 30, 22))
    _label(img, F["sansb"], x + 6, y + h - 6, "IRAN", 9, (250, 240, 224),
           (40, 30, 22))
    _label(img, F["sansb"], x + w - 34, y + h - 6, "OMAN", 9, (250, 240, 224),
           (40, 30, 22))
    img.speckle(x, y, x + w, y + h, 101, 6)
    img.streaks(x, y, x + w, y + h, 102, (255, 220, 170), 18, 10)


def scene_kyiv(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (24, 34, 66), (52, 62, 104))
    img.circle(x + int(w * 0.82), y + int(h * 0.22), max(4, h // 8),
               (232, 226, 200))
    # city silhouette
    rng = Rng(21)
    bx = x
    while bx < x + w - 8:
        bw2 = 8 + rng.below(12)
        bh2 = h // 4 + rng.below(h // 3)
        img.fill(bx, y + h - bh2, bx + bw2, y + h, (16, 20, 40))
        for wy in range(y + h - bh2 + 3, y + h - 2, 5):
            for wx in range(bx + 2, bx + bw2 - 2, 4):
                if rng.below(3) == 0:
                    img.px(wx, wy, (255, 214, 120))
        bx += bw2 + 2
    # flag at half-mast
    fx = x + int(w * 0.16)
    img.vline(fx, y + int(h * 0.18), y + int(h * 0.88), (200, 200, 200))
    img.fill(fx + 1, y + int(h * 0.30), fx + 26, y + int(h * 0.38), (0, 87, 183))
    img.fill(fx + 1, y + int(h * 0.38), fx + 26, y + int(h * 0.46), (255, 213, 0))
    _label(img, F["sansb"], fx + 30, y + int(h * 0.42), "HALF-MAST", 9,
           (255, 240, 200), (10, 12, 30))
    # fourteen candles along the bottom
    for i in range(14):
        cx = x + int(w * 0.52) + i * ((w // 3) // 14)
        _candle(img, cx, y + h - 3, 7, (240, 230, 210))
    img.speckle(x, y, x + w, y + h, 201, 6)


def scene_papua(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (168, 198, 220), (226, 232, 214))
    _ridge(img, x, x + w, y + int(h * 0.62), int(h * 0.52), (74, 110, 66), 31)
    _ridge(img, x, x + w, y + int(h * 0.78), int(h * 0.38), (52, 88, 52), 32)
    img.vgrad(x, y + int(h * 0.78), x + w, y + h, (96, 130, 74), (70, 102, 58))
    # red-roof houses
    for hx, hy, s in ((0.16, 0.74, 7), (0.34, 0.80, 6), (0.66, 0.76, 7),
                      (0.82, 0.82, 6)):
        px, py = x + int(w * hx), y + int(h * hy)
        img.fill(px - s, py, px + s, py + s, (232, 220, 196))
        img.poly([(px - s - 2, py), (px, py - s), (px + s + 2, py)], (178, 52, 40))
    # pale haze wisps (light, warm — no grey smudge)
    _cloud(img, x + int(w * 0.5), y + int(h * 0.30), w // 8, 6, (255, 246, 226), 80)
    _cloud(img, x + int(w * 0.78), y + int(h * 0.42), w // 10, 5, (255, 246, 226), 70)
    _label(img, F["sansb"], x + 28, y + 13, "JAYAPURA", 9, WHITE, (30, 44, 30))
    _label(img, F["sansb"], x + w - 46, y + h - 6, "WAMENA", 9, WHITE, (30, 44, 30))
    img.speckle(x, y, x + w, y + h, 301, 6)
    img.streaks(x, y, x + w, y + h, 302, (255, 255, 240), 16, 10)


def scene_sarov(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (216, 208, 188), (226, 220, 204))
    # pale warm haze (light — no grey smudge)
    _cloud(img, x + int(w * 0.62), y + int(h * 0.26), w // 6, 7, (250, 240, 222), 90)
    _cloud(img, x + int(w * 0.30), y + int(h * 0.16), w // 8, 5, (250, 240, 222), 80)
    # institute block
    bx, by = x + int(w * 0.14), y + int(h * 0.42)
    img.fill(bx, by, bx + int(w * 0.62), y + int(h * 0.88), (138, 132, 120))
    img.fill(bx, by - int(h * 0.08), bx + int(w * 0.62), by, (112, 106, 96))
    for wy in range(by + 4, y + int(h * 0.86), 7):
        for wx in range(bx + 4, bx + int(w * 0.62) - 4, 8):
            img.fill(wx, wy, wx + 4, wy + 4, (255, 220, 130))
    # chimney + fire glow
    img.fill(bx + int(w * 0.52), y + int(h * 0.18), bx + int(w * 0.56),
             y + int(h * 0.42), (88, 84, 80))
    img.ellipse(x + int(w * 0.68), y + int(h * 0.30), 10, 5, (255, 150, 60))
    img.ellipse(x + int(w * 0.68), y + int(h * 0.30), 5, 3, (255, 210, 90))
    _label(img, F["sansb"], x + 28, y + 13, "SAROV", 10, (40, 36, 32),
           (250, 244, 230))
    img.speckle(x, y, x + w, y + h, 401, 6)


def scene_shiveluch(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (150, 178, 204), (214, 224, 228))
    _cloud(img, x + int(w * 0.2), y + int(h * 0.2), w // 8, 5, WHITE, 170)
    # ash column — light warm puffs, white cap (no dark grey smear)
    ax = x + int(w * 0.5)
    for i in range(5):
        yy = y + 4 + i * (h // 8)
        img.ellipse(ax + (i % 2) * 3 - 1, yy, 8 - i, 5, (176, 166, 152))
    img.ellipse(ax, y + 3, 6, 4, (245, 244, 240))
    # volcano cone
    img.poly([(x + int(w * 0.16), y + h), (ax, y + int(h * 0.34)),
              (x + int(w * 0.84), y + h)], (96, 74, 60))
    img.poly([(ax - 12, y + int(h * 0.34)), (ax, y + int(h * 0.30)),
              (ax + 12, y + int(h * 0.34)), (ax + 7, y + int(h * 0.42)),
              (ax - 7, y + int(h * 0.42))], (240, 238, 232))
    img.poly([(ax - 4, y + int(h * 0.36)), (ax, y + int(h * 0.62)),
              (ax + 10, y + h), (ax - 10, y + h)], (150, 90, 60))
    _label(img, F["sansb"], x + w - 58, y + h - 6, "KAMCHATKA", 10, WHITE,
           (40, 40, 44))
    img.speckle(x, y, x + w, y + h, 501, 6)
    img.streaks(x, y, x + w, y + h, 502, WHITE, 16, 8)


def scene_payrolls(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (238, 234, 222), (226, 220, 204))
    base = y + int(h * 0.62)
    img.hline(x + 4, x + w - 5, base, (90, 84, 76))
    vals = (0.55, 0.42, 0.62, 0.34, -0.30)
    cols = ((52, 110, 138), (52, 110, 138), (52, 110, 138), (52, 110, 138),
            (178, 34, 28))
    bw = (w - 16) // 6
    for i, v in enumerate(vals):
        bx = x + 8 + i * (bw + 2)
        if v >= 0:
            img.fill(bx, base - int(v * h * 0.9), bx + bw, base, cols[i])
        else:
            img.fill(bx, base, bx + bw, base - int(v * h * 0.9), cols[i])
    img.line(x + 6, y + 4, x + w - 6, y + int(h * 0.30), (178, 34, 28))
    _label(img, F["sansb"], x + 6, y + h - 6, "NOVEMBER", 11, RED_DK, WHITE)
    img.speckle(x, y, x + w, y + h, 601, 5)


def scene_airout(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (240, 236, 226), (228, 222, 208))
    base = y + int(h * 0.72)
    for gy in range(3):
        yy = y + 6 + gy * (h // 4)
        for xx in range(x + 4, x + w - 4, 4):
            img.px(xx, yy, (170, 162, 148))
    pts = []
    n = 7
    for i in range(n):
        px = x + 6 + (w - 12) * i / float(n - 1)
        py = y + 8 + (h * 0.72) * (i / float(n - 1)) ** 1.4
        pts.append((int(px), int(py)))
    for i in range(len(pts) - 1):
        img.line_w(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                   (178, 34, 28), 2)
    img.circle(pts[-1][0], pts[-1][1], 3, RED_DK)
    _label(img, F["sansb"], x + 28, y + 12, "SEOUL", 10, RED_DK, WHITE)
    _label(img, F["sansb"], x + w - 52, y + h - 6, "NASDAQ -2.4%", 9, INK, WHITE)
    img.speckle(x, y, x + w, y + h, 701, 5)


def scene_rbi(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (232, 226, 210), (214, 204, 184))
    bx, by = x + int(w * 0.30), y + int(h * 0.30)
    bw = int(w * 0.40)
    img.poly([(bx - 6, by), (bx + bw // 2, by - int(h * 0.16)),
              (bx + bw + 6, by)], (96, 88, 76))
    for i in range(4):
        cx = bx + 4 + i * (bw // 4)
        img.fill(cx, by + 2, cx + 5, y + int(h * 0.88), (236, 230, 214))
        img.fill(cx - 1, by, cx + 6, by + 2, (200, 192, 172))
    img.fill(bx - 4, y + int(h * 0.88), bx + bw + 4, y + int(h * 0.92), (96, 88, 76))
    # rising rate line
    img.line_w(x + int(w * 0.06), y + int(h * 0.72), x + int(w * 0.26),
               y + int(h * 0.34), (34, 120, 70), 2)
    _label(img, F["sansb"], x + 28, y + 12, "MUMBAI", 11, (20, 90, 50), WHITE)
    img.speckle(x, y, x + w, y + h, 801, 5)

def scene_hormuz_claim(img, x, y, w, h, F):
    _sea(img, x, y, w, h, (62, 122, 148), (30, 78, 108), 91)
    img.circle(x + int(w * 0.80), y + int(h * 0.26), max(5, h // 7),
               (255, 224, 164))
    # tanker
    tx, ty = x + int(w * 0.18), y + int(h * 0.55)
    img.fill(tx, ty, tx + int(w * 0.46), ty + int(h * 0.16), (52, 48, 44))
    img.fill(tx + int(w * 0.46), ty + int(h * 0.06), tx + int(w * 0.52),
             ty + int(h * 0.16), (52, 48, 44))
    img.fill(tx + int(w * 0.06), ty - int(h * 0.10), tx + int(w * 0.10),
             ty, (200, 60, 40))
    img.fill(tx + int(w * 0.20), ty - int(h * 0.08), tx + int(w * 0.24),
             ty, (220, 210, 190))
    # mines: spiked circles
    for mx, my in ((0.72, 0.72), (0.86, 0.62), (0.60, 0.84)):
        cx, cy = x + int(w * mx), y + int(h * my)
        img.circle(cx, cy, 4, (30, 30, 32))
        for a in range(0, 360, 45):
            th = a * math.pi / 180.0
            img.line(cx, cy, int(cx + 7 * math.cos(th)), int(cy + 7 * math.sin(th)),
                     (30, 30, 32))
    _label(img, F["sansb"], x + 28, y + 13, "TANKER", 10, WHITE, (20, 40, 54))
    _label(img, F["sansb"], x + w - 40, y + h - 6, "MINES", 9, WHITE, (20, 40, 54))
    img.speckle(x, y, x + w, y + h, 901, 6)


def scene_woolworths(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (240, 234, 220), (228, 218, 200))
    # shelves with colourful goods
    cols = ((178, 60, 40), (52, 110, 60), (220, 160, 40), (52, 90, 150),
            (150, 60, 120), (60, 140, 140))
    rng = Rng(1001)
    for row in range(3):
        sy = y + 6 + row * (h // 3)
        img.fill(x + 4, sy + int(h * 0.22), x + w - 4, sy + int(h * 0.22) + 2,
                 (120, 100, 78))
        xx = x + 6
        while xx < x + w - 10:
            cw = 6 + rng.below(8)
            img.fill(xx, sy + 2, xx + cw, sy + int(h * 0.22),
                     cols[rng.below(len(cols))])
            xx += cw + 2
    # price tag
    tx, ty = x + int(w * 0.62), y + int(h * 0.55)
    img.poly([(tx, ty), (tx + 26, ty), (tx + 30, ty + 10), (tx + 26, ty + 20),
              (tx, ty + 20), (tx - 4, ty + 10)], (255, 250, 230))
    img.poly_outline([(tx, ty), (tx + 26, ty), (tx + 30, ty + 10),
                      (tx + 26, ty + 20), (tx, ty + 20), (tx - 4, ty + 10)],
                     RED_DK)
    _label(img, F["sansb"], x + 28, y + 13, "PRICE TAG", 10, RED_DK, WHITE)
    img.speckle(x, y, x + w, y + h, 1001, 5)


def scene_tunisia(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (190, 208, 224), (240, 226, 200))
    img.circle(x + int(w * 0.84), y + int(h * 0.24), max(5, h // 7),
               (255, 220, 150))
    _sea(img, x, y + int(h * 0.52), w, h - int(h * 0.52),
         (58, 118, 150), (34, 82, 120), 111)
    # small migrant boat, listing
    bx, by = x + int(w * 0.30), y + int(h * 0.62)
    img.poly([(bx, by), (bx + int(w * 0.34), by + 2), (bx + int(w * 0.28), by + 8),
              (bx + 4, by + 8)], (96, 62, 40))
    img.line(bx + int(w * 0.16), by, bx + int(w * 0.16), by - int(h * 0.30),
             (70, 52, 36))
    img.poly([(bx + int(w * 0.16), by - int(h * 0.30)), (bx + int(w * 0.16), by),
              (bx + int(w * 0.30), by)], (232, 220, 196))
    for i in range(4):
        img.circle(bx + 4 + i * 7, by - 3, 2, (40, 36, 32))
    _label(img, F["sansb"], x + 28, y + 13, "MAHDIA", 10, (30, 44, 60), WHITE)
    img.speckle(x, y, x + w, y + h, 1101, 6)


def scene_saudi(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (16, 22, 48), (44, 52, 92))
    rng = Rng(121)
    for _ in range(26):
        img.px(x + rng.below(w), y + rng.below(int(h * 0.6)), (240, 238, 220))
    img.circle(x + int(w * 0.82), y + int(h * 0.22), max(4, h // 9),
               (226, 220, 196))
    # interceptor streak + burst
    x0, y0 = x + int(w * 0.12), y + int(h * 0.78)
    x1, y1 = x + int(w * 0.58), y + int(h * 0.30)
    img.line_w(x0, y0, x1, y1, (255, 210, 110), 2)
    img.line_w(x0 + 4, y0 + 2, x1 + 4, y1 + 2, (255, 240, 180), 1)
    for a in range(0, 360, 30):
        th = a * math.pi / 180.0
        img.line(x1, y1, int(x1 + 9 * math.cos(th)), int(y1 + 9 * math.sin(th)),
                 (255, 200, 90))
    img.circle(x1, y1, 3, (255, 240, 190))
    # sea horizon
    img.fill(x, y + int(h * 0.86), x + w, y + h, (20, 40, 66))
    _label(img, F["sansb"], x + 28, y + 13, "RED SEA", 10, (255, 240, 200),
           (10, 12, 30))
    img.speckle(x, y, x + w, y + h, 1201, 5)


def scene_syria(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (226, 204, 168), (240, 226, 200))
    _ridge(img, x, x + w, y + int(h * 0.66), int(h * 0.44), (150, 118, 82), 131)
    _ridge(img, x, x + w, y + int(h * 0.84), int(h * 0.30), (120, 94, 64), 132)
    img.vgrad(x, y + int(h * 0.84), x + w, y + h, (104, 84, 58), (88, 70, 48))
    # pale dust columns (light — no grey smudge)
    _cloud(img, x + int(w * 0.34), y + int(h * 0.30), w // 9, 6, (240, 226, 198), 90)
    _cloud(img, x + int(w * 0.62), y + int(h * 0.40), w // 10, 5, (240, 226, 198), 80)
    # small houses in the valley
    for hx in (0.22, 0.46, 0.72):
        px, py = x + int(w * hx), y + int(h * 0.80)
        img.fill(px - 5, py, px + 5, py + 5, (228, 216, 188))
        img.poly([(px - 6, py), (px, py - 5), (px + 6, py)], (150, 90, 60))
    _label(img, F["sansb"], x + 28, y + 13, "YARMOUK", 10, WHITE, (60, 48, 34))
    img.speckle(x, y, x + w, y + h, 1301, 6)


def scene_yoon(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (228, 222, 206), (206, 196, 176))
    bx, by = x + int(w * 0.08), y + int(h * 0.34)
    bw = int(w * 0.34)
    img.poly([(bx - 4, by), (bx + bw // 2, by - int(h * 0.14)),
              (bx + bw + 4, by)], (92, 84, 72))
    for i in range(3):
        cx = bx + 3 + i * (bw // 3)
        img.fill(cx, by + 2, cx + 4, y + int(h * 0.90), (232, 226, 210))
    img.fill(bx - 3, y + int(h * 0.90), bx + bw + 3, y + int(h * 0.94), (92, 84, 72))
    # big 30 -> 23 painted on the wall
    _label(img, F["sansb"], x + int(w * 0.48), y + int(h * 0.52), "30", 20,
           (60, 54, 46), WHITE)
    ax = x + int(w * 0.48) + 30
    ay = y + int(h * 0.52) - 7
    img.line_w(ax, ay, ax + 16, ay, (178, 34, 28), 2)
    img.line(ax + 16, ay, ax + 10, ay - 4, (178, 34, 28))
    img.line(ax + 16, ay, ax + 10, ay + 4, (178, 34, 28))
    _label(img, F["sansb"], ax + 20, y + int(h * 0.52), "23", 20, RED_DK, WHITE)
    _label(img, F["sansb"], x + 28, y + 13, "SEOUL HIGH COURT", 9, (60, 54, 46),
           WHITE)
    img.speckle(x, y, x + w, y + h, 1401, 5)


def scene_sydney(img, x, y, w, h, F):
    img.vgrad(x, y, x + w, y + h, (250, 176, 96), (250, 214, 150))
    img.circle(x + int(w * 0.76), y + int(h * 0.28), max(6, h // 6),
               (255, 236, 180))
    img.circle(x + int(w * 0.76), y + int(h * 0.28), max(9, h // 4),
               (255, 220, 140))
    # skyline
    rng = Rng(151)
    bx = x
    while bx < x + w - 6:
        bw2 = 7 + rng.below(10)
        bh2 = h // 4 + rng.below(h // 3)
        img.fill(bx, y + h - bh2, bx + bw2, y + h, (90, 60, 52))
        bx += bw2 + 2
    # thermometer
    tx = x + int(w * 0.10)
    img.fill(tx, y + int(h * 0.30), tx + 4, y + int(h * 0.82), (240, 240, 230))
    img.fill(tx + 1, y + int(h * 0.52), tx + 3, y + int(h * 0.82), (200, 40, 30))
    img.circle(tx + 2, y + int(h * 0.84), 4, (200, 40, 30))
    _label(img, F["sansb"], x + 90, y + 13, "HEATWAVE", 11, (120, 30, 20),
           (255, 240, 210))
    img.speckle(x, y, x + w, y + h, 1501, 6)
    img.streaks(x, y, x + w, y + h, 1502, (255, 200, 120), 18, 10)


SCENES = [scene_f16, scene_kyiv, scene_papua, scene_sarov, scene_shiveluch,
          scene_payrolls, scene_airout, scene_rbi, scene_hormuz_claim,
          scene_woolworths, scene_tunisia, scene_saudi, scene_syria,
          scene_yoon, scene_sydney]

# ---------------------------------------------------------------- cards
CHIP_COLORS = {"OFFICIAL": BLUE_CHIP, "CONFIRMED": GREEN_CHIP,
               "REPORTED": AMBER_CHIP, "CLAIM": RED}

CARDS = [
    # n, kicker, headline, deck, source, chip, banner, scene
    (1, "IRAN · STRAIT OF HORMUZ", "US F-16 goes down over Strait of Hormuz",
     "Pilot ejected and was picked up by an uncrewed drone boat; cause under investigation.",
     "Fri 4 Dec · WSJ · CENTCOM · Reuters", "REPORTED", "PILOT RESCUED"),
    (2, "UKRAINE · WAR", "Kyiv mourns 14 killed in Russian strikes",
     "Flags at half-mast; events cancelled for the civilians killed in the 2–3 December strikes.",
     "Fri 4 Dec · Kyiv City Prosecutor · Reuters", "OFFICIAL", "DAY OF MOURNING"),
    (3, "INDONESIA · PAPUA", "Papua riot toll rises to 62 dead, 69 hurt",
     "Police raised the toll from the unrest in Jayapura and Paniai after days of violence.",
     "Fri 4 Dec · Indonesian police · Reuters", "OFFICIAL", "62 DEAD"),
    (4, "RUSSIA · NUCLEAR", "Accident at Sarov nuclear institute",
     "Five killed at the research centre, authorities said Friday; no leak reported.",
     "NBC · Reuters", "REPORTED", "5 KILLED"),
    (5, "RUSSIA · KAMCHATKA", "Shiveluch volcano erupts",
     "Ash column 10 km high after months of seismic unrest.",
     "KVERT · Tokyo VAAC", "CONFIRMED", "10 KM ASH"),
    (6, "USA · JOBS", "US payrolls shrink by 6,000",
     "−6,000 vs +90,000 forecast; jobless rate 4.0%.",
     "BLS", "OFFICIAL", "−6,000"),
    (7, "MARKETS · AI", "AI-stock rout from Seoul to New York",
     "KOSPI −5,01%; Nasdaq −2,37%; Nvidia −7,81% to $138,81.",
     "WSJ · Reuters", "CONFIRMED", "KOSPI −5%"),
    (8, "INDIA · ECONOMY", "RBI lifts repo rate by half a point",
     "Hike from 5.50% to 6.00% as inflation runs above target.",
     "RBI · Reuters", "OFFICIAL", "6.00%"),
    (9, "IRAN · CLAIM", "Iran claims three tankers hit by mines",
     "No ship named; CENTCOM says shipping lanes are clear.",
     "IRGC · Reuters", "CLAIM", "3 TANKERS"),
    (10, "AUSTRALIA · COURTS", "Woolworths misled on 'Prices Dropped'",
     "Federal Court: 266 products' discounts misled shoppers.",
     "ACCC · Federal Court", "OFFICIAL", "266 PRODUCTS"),
    (11, "TUNISIA · MIGRATION", "Migrant boat sinks off Tunisia",
     "At least 23 African migrants dead on the route to Italy.",
     "Reuters · AFP", "CONFIRMED", "23 DEAD"),
    (12, "SAUDI ARABIA · DEFENCE", "Saudis intercept missile over Red Sea",
     "Houthi missile downed at 01:04 GMT; no damage reported.",
     "Reuters", "CONFIRMED", "01:04 GMT"),
    (13, "SYRIA · STRIKES", "Six killed in strikes on Yarmouk Basin",
     "IDF strikes in southern Syria; no affiliation claimed.",
     "IDF · Reuters", "CONFIRMED", "6 KILLED"),
    (14, "S. KOREA · COURTS", "Yoon's sentence cut from 30 to 23 years",
     "Court: drone flights to Pyongyang justified martial law.",
     "AFP · Yonhap", "OFFICIAL", "30 → 23"),
    (15, "AUSTRALIA · WEATHER", "Sydney swelters at 41.7°C",
     "First heatwave of summer; total fire bans declared.",
     "BoM · Reuters", "OFFICIAL", "41.7°C"),
]

ALSO = [
    "Canada adds 23,900 jobs; jobless 6.4% — StatCan",
    "Madagascar warrant for Rajoelina and Ntsay — Reuters",
    "Woolworths breach: ~14m records in database — ASX",
    "Austria backs 6→9-month service; vote Wednesday — Reuters",
    "Uzbekistan: Saida Mirziyoyeva to lead new party — Reuters",
    "USA: Bolton 6 months, $2.25m fine; surrenders 8 Feb — DOJ",
    "SpaceX CHORUS lifts off 12:55 UTC; B1090's 15th — SpaceX",
    "Italy hit by 24-hour general strike — US Embassy",
    "NROL-132 scrubbed; delayed to 5 Dec 19:48 UTC — SpaceX",
    "Paris: 40 nations meet on Russia's shadow fleet — AP",
    "Gambia on election eve — Xinhua, 4 Dec",
    "Uruguay hands Mercosur chair to Milei — Reuters",
    "Lebanon detains 13 (11 Lebanese, 1 Syrian, 1 Palestinian)",
    "Cuba leaflets fall over Havana; L-39 jet seen 10:55",
    "Colombia detains 3 in Cali, Operation Firmeza — 4 Dec",
    "Faith: first Hanukkah candle lit at sundown — 4 Dec",
    "Uganda farewell Mass for Chameleone, Rubaga 14:00",
    "Philippines: Sara's trial, day 49 — AsiaToday · Rappler",
    "OECD sees 3.2% growth in 2026 — OECD, 10:00 UTC",
    "Kazakhstan central bank holds rate at 15.75% — NBK",
    "Ukraine: Kyiv evening strikes kill 2, hurt 11+ — Reuters",
]

DATE_CHECK_ITEMS = [
    "India quota — 3 Dec", "El Nino — 3 Dec", "Huang hearing — 3 Dec",
    "Europa Clipper — 3 Dec", "Nepal 3,915 — 3 Dec", "Darfur drone — 3 Dec",
    "Gaza force — 3 Dec", "Riyadh debris — 3 Dec",
    "Bitcoin 14% plunge — 3 Dec", "Buffett dies, 96 — 1 Dec",
    "Gonzalez lands — 3 Dec", "Kim-Xi summit — 1 Dec",
    "Pantone Aqua Splash — 1 Dec", "Mexico M6.8 — 30 Nov",
    "Trump 50% tariff — Apr 2026", "GivingTuesday — 2 Dec",
    "Kim's train home — 3 Dec UTC",
]

NUMBERS = [
    ("62", "Papua riot dead"),
    ("14", "mourned in Kyiv"),
    ("−5,0%", "KOSPI, one day"),
    ("−6,000", "US jobs in November"),
    ("6,00%", "India repo, +0.5 pt"),
    ("30→23", "Yoon's term cut, years"),
    ("10 km", "Shiveluch ash column"),
]

TICKER = ("US F-16 goes down over Hormuz · Kyiv mourns 14 · Papua toll hits 62 · "
          "AI-stock rout · US jobs −6,000 · Yoon term cut")


def _chip(img, F, x_right, y, text, size):
    w = int(F["sansb"].width(text, size)) + 10
    h = size + 6
    x0 = x_right - w
    img.rrect(x0, y, x_right, y + h, 2, CHIP_COLORS[text])
    F["sansb"].draw(img, x0 + 5, y + size + 2, text, size, WHITE)
    return w


def _banner(img, F, x_right, y, text, size):
    w = int(F["sansb"].width(text, size)) + 10
    h = size + 5
    x0 = x_right - w
    img.fill(x0, y, x_right, y + h, BLACK)
    F["sansb"].draw(img, x0 + 5, y + size + 1, text, size, WHITE)
    return w


def _disc(img, F, cx, cy, r, num):
    img.circle(cx, cy, r, RED)
    img.ring(cx, cy, r, (255, 255, 255), 1)
    F["sansb"].draw(img, cx, cy + r // 2 + 1, str(num), r + 2, WHITE, "center")


def draw_card(img, F, x, y, w, h, card, lead):
    n, kicker, head, deck, src, chip, banner = card
    img.fill(x, y, x + w, y + h, CARD_BG)
    img.poly_outline([(x, y), (x + w - 1, y), (x + w - 1, y + h - 1),
                      (x, y + h - 1)], (200, 190, 174))
    sh = int(h * 0.40) if lead else int(h * 0.30)
    SCENES[n - 1](img, x + 1, y + 1, w - 2, sh - 1, F)
    # number disc, top-left over the scene
    r = 11 if lead else 9
    _disc(img, F, x + r + 4, y + r + 4, r, n)
    # stat banner, top-right over the scene
    _banner(img, F, x + w - 2, y + 2, banner, 10 if lead else 9)
    ty = y + sh + (13 if lead else 9)
    F["sansb"].draw(img, x + 8, ty, kicker, 10 if lead else 9, RED)
    hy = ty + (11 if lead else 9)
    hs = 20 if lead else 13
    hlh = 22 if lead else 14
    maxw = w - 16
    lines = wrap_text(F["serif"], head, hs, maxw)[:2]
    for ln in lines:
        F["serif"].draw(img, x + 8, hy + hs, ln, hs, INK)
        hy += hlh
    ds = 10 if lead else 10
    dlh = 12 if lead else 12
    dlines = wrap_text(F["sans"], deck, ds, maxw)[:2]
    dy = hy + 2
    for ln in dlines:
        F["sans"].draw(img, x + 8, dy + ds, ln, ds, (52, 48, 44))
        dy += dlh
    # source bottom-left, chip bottom-right
    ss = 8 if lead else 7
    F["sans"].draw(img, x + 8, y + h - 5, src, ss, GREY)
    _chip(img, F, x + w - 6, y + h - 5 - (ss + 6), chip, 8 if lead else 7)

# ---------------------------------------------------------------- page driver
# Layout (1024x1024): masthead 0-56, ticker 56-76, numbers 76-126,
# lead card 132-280, card grid 288-776 (rows 0-2 full, last row two
# double-width cards 14-15), map+ALSO 784-938,
# DATE CHECK + legend 942-1024. All text drawn with real TTF fonts.

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_fonts():
    return {
        "serif": Font(os.path.join(BASE, "fonts", "LiberationSerif-Bold.ttf")),
        "sans": Font(os.path.join(BASE, "fonts", "LiberationSans-Regular.ttf")),
        "sansb": Font(os.path.join(BASE, "fonts", "LiberationSans-Bold.ttf")),
    }


# ---------------------------------------------------------------- map data
# Hand-written simplified coastlines, (lon, lat). Coarse but recognisable
# at 480x138; the map is drawn from these, not from a schematic polygon.
MAP_X, MAP_Y, MAP_W, MAP_H = 16, 800, 480, 138
MAP_LAT_TOP, MAP_LAT_BOT = 75.0, -56.0


def _mx(lon):
    return MAP_X + (lon + 180.0) * MAP_W / 360.0


def _my(lat):
    return MAP_Y + (MAP_LAT_TOP - lat) * MAP_H / (MAP_LAT_TOP - MAP_LAT_BOT)


COAST = [
    # North America
    [(-168, 66), (-162, 60), (-155, 58), (-148, 61), (-140, 60), (-135, 57),
     (-130, 54), (-126, 49), (-124, 42), (-121, 35), (-117, 32), (-112, 28),
     (-108, 24), (-105, 20), (-100, 17), (-95, 16), (-92, 14), (-88, 13),
     (-85, 11), (-82, 9), (-80, 8), (-79, 9), (-81, 13), (-84, 16),
     (-87, 15), (-89, 18), (-91, 19), (-97, 26), (-94, 29), (-90, 29),
     (-85, 30), (-82, 28), (-80, 31), (-77, 35), (-75, 38), (-73, 41),
     (-70, 43), (-67, 45), (-64, 44), (-60, 46), (-55, 47), (-59, 50),
     (-64, 58), (-68, 58), (-75, 62), (-80, 63), (-85, 66), (-90, 66),
     (-95, 69), (-100, 68), (-110, 68), (-120, 69), (-130, 70), (-140, 70),
     (-150, 71), (-160, 71), (-165, 68), (-168, 66)],
    # Greenland
    [(-55, 60), (-48, 60), (-42, 61), (-40, 64), (-32, 68), (-25, 70),
     (-20, 73), (-22, 76), (-30, 79), (-40, 80), (-50, 79), (-58, 76),
     (-60, 72), (-56, 68), (-53, 64), (-55, 60)],
    # South America
    [(-79, 9), (-77, 5), (-79, 1), (-80, -3), (-81, -6), (-78, -10),
     (-75, -15), (-71, -18), (-70, -23), (-70, -30), (-72, -37), (-73, -44),
     (-74, -50), (-70, -52), (-66, -55), (-68, -51), (-65, -45), (-62, -40),
     (-58, -35), (-57, -30), (-52, -28), (-48, -26), (-42, -23), (-38, -17),
     (-35, -10), (-35, -7), (-38, -4), (-42, -2), (-46, -1), (-50, 0),
     (-52, 4), (-55, 6), (-59, 8), (-62, 10), (-66, 11), (-70, 12),
     (-75, 11), (-77, 8), (-79, 9)],
    # Africa
    [(-17, 15), (-17, 20), (-16, 25), (-12, 28), (-9, 31), (-5, 35),
     (-1, 35), (3, 37), (8, 37), (11, 34), (15, 33), (20, 32), (25, 32),
     (30, 31), (33, 29), (35, 27), (37, 23), (38, 20), (40, 16), (43, 12),
     (46, 11), (50, 11), (51, 10), (48, 6), (45, 2), (42, -1), (40, -4),
     (40, -8), (39, -12), (38, -16), (36, -20), (34, -24), (32, -28),
     (29, -31), (26, -34), (21, -35), (18, -34), (16, -30), (14, -25),
     (13, -20), (12, -15), (13, -10), (12, -6), (10, -1), (9, 4), (6, 5),
     (2, 6), (-4, 5), (-8, 5), (-12, 8), (-15, 11), (-17, 15)],
    # Eurasia
    [(-9, 37), (-9, 43), (-3, 44), (-1, 46), (-4, 48), (-1, 49), (2, 51),
     (4, 53), (7, 55), (8, 57), (10, 59), (6, 61), (8, 63), (12, 66),
     (16, 69), (21, 70), (26, 71), (30, 70), (34, 68), (38, 67), (43, 68),
     (48, 68), (53, 69), (58, 69), (63, 69), (68, 71), (73, 73), (78, 73),
     (83, 74), (88, 75), (93, 76), (98, 76), (103, 77), (108, 76),
     (113, 74), (118, 73), (123, 73), (128, 72), (133, 72), (138, 72),
     (143, 72), (148, 71), (153, 70), (158, 69), (162, 67), (167, 66),
     (172, 66), (177, 65), (178, 64), (173, 62), (169, 60), (164, 60),
     (161, 57), (158, 53), (156, 51), (152, 56), (148, 59), (143, 59),
     (141, 54), (140, 48), (138, 44), (135, 43), (131, 42), (129, 38),
     (127, 35), (127, 33), (129, 31), (126, 30), (122, 29), (120, 26),
     (117, 24), (113, 22), (110, 21), (108, 19), (106, 16), (104, 9),
     (102, 7), (100, 6), (99, 8), (98, 12), (97, 16), (94, 17), (92, 21),
     (90, 22), (87, 22), (85, 20), (82, 17), (80, 14), (78, 8), (76, 10),
     (74, 14), (72, 20), (70, 22), (67, 23), (65, 25), (62, 25), (59, 25),
     (57, 26), (58, 23), (59, 22), (57, 19), (55, 17), (52, 15), (49, 14),
     (46, 13), (43, 12), (42, 15), (40, 18), (39, 21), (38, 24), (37, 27),
     (36, 29), (35, 31), (35, 33), (36, 36), (33, 36), (30, 36), (27, 37),
     (26, 38), (24, 37), (23, 36), (22, 37), (21, 38), (19, 40), (18, 40),
     (16, 39), (15, 38), (13, 41), (12, 44), (10, 44), (8, 44), (6, 43),
     (3, 42), (0, 40), (-1, 38), (-2, 37), (-5, 36), (-6, 36), (-9, 37)],
    # United Kingdom
    [(-5, 50), (-3, 53), (-5, 55), (-4, 57), (-2, 58), (0, 57), (1, 53),
     (1, 51), (-3, 50)],
    # Japan
    [(130, 31), (131, 33), (133, 34), (135, 34), (137, 35), (139, 35),
     (140, 36), (140, 38), (141, 40), (141, 42), (141, 44), (143, 42),
     (145, 44), (143, 44), (141, 42), (140, 40)],
    # Taiwan
    [(120, 22), (120, 24), (121, 25), (122, 25), (121, 23)],
    # Philippines
    [(120, 18), (122, 18), (122, 16), (121, 14), (122, 12), (124, 11),
     (126, 8), (126, 6), (124, 6), (122, 7), (121, 10), (120, 12),
     (120, 15)],
    # Borneo
    [(109, 1), (110, 2), (112, 4), (115, 6), (117, 6), (119, 2), (118, 0),
     (117, -2), (116, -4), (113, -4), (111, -3), (110, -1)],
    # Sumatra
    [(95, 5), (97, 4), (99, 2), (101, 0), (103, -2), (105, -4), (106, -6),
     (105, -5), (103, -3), (101, 1), (98, 3), (96, 5)],
    # Java
    [(105, -6), (107, -7), (110, -7), (113, -7), (114, -8), (112, -8),
     (108, -7), (106, -6)],
    # Sulawesi
    [(119, 0), (121, 1), (122, 0), (121, -1), (120, -3), (122, -4),
     (121, -5), (120, -4), (119, -2)],
    # New Guinea
    [(131, -1), (133, -2), (136, -2), (138, -2), (140, -3), (141, -3),
     (143, -4), (145, -5), (146, -6), (147, -7), (146, -8), (144, -8),
     (142, -8), (140, -8), (138, -7), (136, -5), (134, -4), (132, -3),
     (131, -2)],
    # Australia
    [(113, -22), (114, -28), (115, -33), (117, -35), (120, -34), (124, -33),
     (128, -32), (131, -32), (134, -33), (136, -35), (138, -35), (140, -38),
     (142, -39), (145, -38), (148, -38), (150, -37), (152, -35), (153, -31),
     (153, -28), (151, -24), (149, -21), (146, -19), (144, -16), (142, -14),
     (142, -11), (140, -13), (137, -12), (136, -15), (135, -12), (133, -12),
     (131, -12), (129, -14), (127, -14), (125, -15), (122, -17), (119, -19),
     (116, -20), (114, -21)],
    # Tasmania
    [(145, -41), (147, -41), (148, -42), (147, -43), (146, -43), (145, -42)],
    # New Zealand (two islands)
    [(174, -37), (176, -38), (178, -38), (176, -39), (174, -40), (173, -39),
     (174, -37)],
    [(167, -45), (169, -44), (171, -42), (173, -41), (172, -40), (170, -42),
     (168, -44), (167, -45)],
    # Madagascar
    [(44, -16), (46, -15), (49, -15), (50, -16), (49, -19), (47, -22),
     (45, -25), (44, -24), (44, -20), (43, -17)],
    # Sri Lanka
    [(80, 6), (81, 7), (81, 9), (80, 9), (79, 8)],
    # Iceland
    [(-22, 64), (-20, 64), (-18, 63), (-16, 64), (-14, 65), (-16, 66),
     (-20, 66), (-22, 65)],
]

# Pins: (num, site_lon, site_lat, disc_lon, disc_lat, colour).
# Disc offset + 1px leader + r=2 dot for the three collisions:
# 9 Hormuz claim (disc in the Arabian Sea), 10 Woolworths (disc on the
# South Australian coast, dot on Sydney), 14 Yoon (disc north, dot Seoul).
PINS = [
    (1, 56.5, 26.5, 56.5, 26.5, RED),
    (2, 30.5, 50.4, 30.5, 50.4, RED),
    (3, 141.0, -4.0, 141.0, -4.0, RED),
    (4, 43.0, 54.9, 43.0, 54.9, NAVY),
    (5, 158.0, 56.0, 158.0, 56.0, NAVY),
    (6, -75.0, 39.0, -75.0, 39.0, NAVY),
    (7, 127.0, 37.5, 127.0, 37.5, NAVY),
    (8, 72.8, 19.0, 72.8, 19.0, NAVY),
    (9, 56.5, 26.5, 60.0, 8.0, NAVY),
    (10, 151.0, -33.8, 138.0, -35.0, NAVY),
    (11, 10.0, 35.8, 10.0, 35.8, NAVY),
    (12, 38.0, 18.0, 38.0, 18.0, NAVY),
    (13, 36.0, 32.7, 36.0, 32.7, NAVY),
    (14, 127.0, 37.5, 127.0, 52.0, NAVY),
    (15, 151.0, -33.8, 151.0, -33.8, NAVY),
]


def _pin_disc(img, F, cx, cy, num, color):
    img.circle(cx, cy, 8, color)
    img.ring(cx, cy, 8, WHITE, 1)
    F["sansb"].draw(img, cx, cy + 5, str(num), 10, WHITE, "center")


def draw_map(img, F):
    x0, y0, w, h = MAP_X, MAP_Y, MAP_W, MAP_H
    img.fill(x0, y0, x0 + w, y0 + h, SEA)
    for poly in COAST:
        pts = [(int(round(_mx(lon))), int(round(_my(lat)))) for lon, lat in poly]
        img.poly(pts, LAND)
    for poly in COAST:
        pts = [(int(round(_mx(lon))), int(round(_my(lat)))) for lon, lat in poly]
        img.poly_outline(pts, LAND_EDGE)
    img.poly_outline([(x0, y0), (x0 + w - 1, y0), (x0 + w - 1, y0 + h - 1),
                      (x0, y0 + h - 1)], LINE)
    for num, slon, slat, dlon, dlat, color in PINS:
        dx, dy = int(round(_mx(dlon))), int(round(_my(dlat)))
        sx, sy = int(round(_mx(slon))), int(round(_my(slat)))
        if (dx, dy) != (sx, sy):
            img.line(dx, dy, sx, sy, color)
            img.circle(sx, sy, 2, color)
        _pin_disc(img, F, dx, dy, num, color)


def draw_page(img, F):
    # ---- masthead (black) ----
    img.fill(0, 0, W, 56, BLACK)
    F["serif"].draw(img, W // 2, 38, "THE WORLD IN ONE DAY", 30,
                    (250, 246, 238), "center")
    F["sans"].draw(img, W // 2, 52,
                   "FRIDAY 4 DECEMBER 2026 · 36 STORIES FROM ONE DAY", 9,
                   GOLD, "center")
    img.hline(0, W - 1, 56, GOLD)
    # ---- red ticker ----
    img.fill(0, 57, W, 76, RED)
    F["sansb"].draw(img, 20, 70, "TOP STORIES", 10, WHITE)
    F["sans"].draw(img, 135, 70, TICKER, 10, WHITE)
    # ---- FRIDAY IN NUMBERS strip ----
    F["sansb"].draw(img, 16, 86, "FRIDAY IN NUMBERS", 8, RED)
    cw = 992.0 / 7
    for i, (num, label) in enumerate(NUMBERS):
        cx = 16 + cw * i + cw / 2.0
        F["serif"].draw(img, int(cx), 107, num, 22, INK, "center")
        F["sans"].draw(img, int(cx), 120, label, 9, GREY, "center")
        if i:
            img.vline(int(16 + cw * i), 90, 122, LINE)
    img.hline(16, 1007, 126, LINE)
    # ---- lead card + grid (cards 2-15; card 1 is the lead above) ----
    draw_card(img, F, 16, 132, 992, 148, CARDS[0], True)
    for row in range(3):
        for col in range(4):
            idx = 1 + row * 4 + col
            draw_card(img, F, 16 + col * 250, 288 + row * 128, 242, 116,
                      CARDS[idx], False)
    # last row: cards 14 and 15 span two columns each
    draw_card(img, F, 16, 288 + 3 * 128, 492, 116, CARDS[13], False)
    draw_card(img, F, 516, 288 + 3 * 128, 492, 116, CARDS[14], False)
    # ---- map + ALSO row ----
    F["sansb"].draw(img, 16, 796,
                    "WHERE IT HAPPENED — RED = THE THREE LEAD STORIES", 10,
                    INK)
    F["sansb"].draw(img, 512, 796, "ALSO — IN BRIEF", 10, INK)
    draw_map(img, F)
    for k, item in enumerate(ALSO):
        col = 0 if k < 11 else 1
        r = k if k < 11 else k - 11
        F["sans"].draw(img, 512 + col * 255, 812 + r * 11, item, 8,
                       (52, 48, 44))
    # ---- DATE CHECK + legend ----
    F["sansb"].draw(img, 16, 954,
                    "DATE CHECK — DATED EARLIER, NOT 4 DECEMBER", 9, RED)
    for k, item in enumerate(DATE_CHECK_ITEMS):
        col, r = k % 4, k // 4
        F["sans"].draw(img, 16 + col * 248, 966 + r * 11, item, 9,
                       (52, 48, 44))
    F["sans"].draw(img, 16, 1021,
                   "OFFICIAL = the authority's own words · CONFIRMED = 2+ "
                   "outlets · REPORTED = one source · CLAIM = one side, "
                   "unverified · Drawings are illustrations, not photos",
                   8, GREY)


def main():
    F = _load_fonts()
    img = Img(W, H)
    draw_page(img, F)
    out = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.path.join(BASE, "output")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png_bytes(img))
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()

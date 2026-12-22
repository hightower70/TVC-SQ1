"""Reads the resources of an AGI v2 game (directories + VOL files).

    game = Game('D:/Projects/Retro/TVC/agi/sq1')
    game.raw('PIC', 1)                -> bytes of picture 1
    vis, pri = render_picture(data)   -> 160x168 lists of colour / priority

The picture renderer follows ScummVM's AGI PictureMgr (lines, corners,
fill, pen patterns), so the result is what the PC interpreter draws.
"""
import os

WIDTH, HEIGHT = 160, 168
DIRS = {'LOGIC': 'LOGDIR', 'PIC': 'PICDIR', 'VIEW': 'VIEWDIR', 'SOUND': 'SNDDIR'}


class Game:
    def __init__(self, folder):
        self.folder = folder
        self.vols = {}
        self.dirs = {}
        for kind, name in DIRS.items():
            d = self._file(name)
            entries = {}
            for i in range(len(d) // 3):
                b = d[i * 3:i * 3 + 3]
                if b[0] >> 4 == 15:
                    continue
                entries[i] = (b[0] >> 4, ((b[0] & 15) << 16) | (b[1] << 8) | b[2])
            self.dirs[kind] = entries

    def _file(self, name):
        for cand in (name, name.lower()):
            path = os.path.join(self.folder, cand)
            if os.path.exists(path):
                return open(path, 'rb').read()
        raise FileNotFoundError(name)

    def _vol(self, n):
        if n not in self.vols:
            self.vols[n] = self._file('VOL.%d' % n)
        return self.vols[n]

    def ids(self, kind):
        return sorted(self.dirs[kind])

    def raw(self, kind, num):
        vol, off = self.dirs[kind][num]
        v = self._vol(vol)
        if v[off] != 0x12 or v[off + 1] != 0x34:
            raise ValueError('%s %d: bad resource header' % (kind, num))
        length = v[off + 3] | (v[off + 4] << 8)
        return v[off + 5:off + 5 + length]


# ---------------------------------------------------------------- pictures

_BINARY = [0x8000 >> i for i in range(16)]
_CIRCLE_LIST = [0, 1, 4, 9, 16, 25, 37, 50]
_CIRCLE_DATA = [
    0x8000,
    0xE000, 0xE000, 0xE000,
    0x7000, 0xF800, 0xF800, 0xF800, 0x7000,
    0x3800, 0x7C00, 0xFE00, 0xFE00, 0xFE00, 0x7C00, 0x3800,
    0x1C00, 0x7F00, 0xFF80, 0xFF80, 0xFF80, 0xFF80, 0xFF80, 0x7F00, 0x1C00,
    0x0E00, 0x3F80, 0x7FC0, 0x7FC0, 0xFFE0, 0xFFE0, 0xFFE0, 0x7FC0, 0x7FC0, 0x3F80, 0x1F00, 0x0E00,
    0x0F80, 0x3FE0, 0x7FF0, 0x7FF0, 0xFFF8, 0xFFF8, 0xFFF8, 0xFFF8, 0xFFF8, 0x7FF0, 0x7FF0, 0x3FE0, 0x0F80,
    0x07C0, 0x1FF0, 0x3FF8, 0x7FFC, 0x7FFC, 0xFFFE, 0xFFFE, 0xFFFE, 0xFFFE, 0xFFFE, 0x7FFC, 0x7FFC, 0x3FF8, 0x1FF0, 0x07C0,
]


def _agi_round(value, direction):
    import math
    frac = value - math.floor(value)
    if direction < 0:
        return math.floor(value) if frac <= 0.501 else math.ceil(value)
    return math.floor(value) if frac < 0.499 else math.ceil(value)


class _Pic:
    def __init__(self):
        self.vis = [[15] * WIDTH for _ in range(HEIGHT)]
        self.pri = [[4] * WIDTH for _ in range(HEIGHT)]
        self.scr_on = False
        self.pri_on = False
        self.scr_col = 15
        self.pri_col = 4
        self.pat_code = 0
        self.pat_num = 0

    def put(self, x, y):
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            if self.scr_on:
                self.vis[y][x] = self.scr_col
            if self.pri_on:
                self.pri[y][x] = self.pri_col

    def line(self, x1, y1, x2, y2):
        x1 = min(max(x1, 0), WIDTH - 1)
        x2 = min(max(x2, 0), WIDTH - 1)
        y1 = min(max(y1, 0), HEIGHT - 1)
        y2 = min(max(y2, 0), HEIGHT - 1)
        if x1 == x2:
            if y1 > y2:
                y1, y2 = y2, y1
            for y in range(y1, y2 + 1):
                self.put(x1, y)
            return
        if y1 == y2:
            if x1 > x2:
                x1, x2 = x2, x1
            for x in range(x1, x2 + 1):
                self.put(x, y1)
            return
        # AGI specs algorithm: float steps, rounding depends on the direction
        height = y2 - y1
        width = x2 - x1
        add_x = width / abs(height)
        add_y = height / abs(width)
        if abs(width) > abs(height):
            y = float(y1)
            add_x = 1 if width > 0 else -1
            x = x1
            while x != x2:
                self.put(x, _agi_round(y, add_y))
                y += add_y
                x += add_x
        else:
            x = float(x1)
            add_y = 1 if height > 0 else -1
            y = y1
            while y != y2:
                self.put(_agi_round(x, add_x), y)
                x += add_x
                y += add_y
        self.put(x2, y2)

    def fill_ok(self, x, y):
        if not self.scr_on and not self.pri_on:
            return False
        if not self.pri_on and self.scr_on and self.scr_col != 15:
            return self.vis[y][x] == 15
        if self.pri_on and not self.scr_on and self.pri_col != 4:
            return self.pri[y][x] == 4
        return self.scr_on and self.vis[y][x] == 15 and self.scr_col != 15

    def fill(self, x, y):
        if not self.fill_ok(x, y):
            return
        stack = [(x, y)]
        while stack:
            x, y = stack.pop()
            if not self.fill_ok(x, y):
                continue
            # scan line span
            l = x
            while l > 0 and self.fill_ok(l - 1, y):
                l -= 1
            r = x
            while r < WIDTH - 1 and self.fill_ok(r + 1, y):
                r += 1
            for xx in range(l, r + 1):
                self.put(xx, y)
            for ny in (y - 1, y + 1):
                if 0 <= ny < HEIGHT:
                    inside = False
                    for xx in range(l, r + 1):
                        ok = self.fill_ok(xx, ny)
                        if ok and not inside:
                            stack.append((xx, ny))
                        inside = ok

    def plot_pattern(self, x, y):
        size = self.pat_code & 7
        circle = _CIRCLE_LIST[size]
        pen_x = x * 2 - size
        if pen_x < 0:
            pen_x = 0
        t16 = WIDTH * 2 - 2 * size
        if pen_x >= t16:
            pen_x = t16
        pen_x //= 2
        final_x = pen_x
        pen_y = y - size
        if pen_y < 0:
            pen_y = 0
        t16 = 167 - 2 * size
        if pen_y >= t16:
            pen_y = t16
        t = (self.pat_num | 1) & 0xFF
        height = size * 2 + 1
        final_y = pen_y + height
        pen_width = height * 2
        rect = (self.pat_code & 0x10) != 0
        splatter = (self.pat_code & 0x20) != 0
        while pen_y < final_y:
            word = _CIRCLE_DATA[circle]
            circle += 1
            counter = 0
            while counter <= pen_width:
                if rect or (_BINARY[counter >> 1] & word):
                    if splatter:
                        bit = t & 1
                        t >>= 1
                        if bit:
                            t ^= 0xB8
                    if not splatter or (t & 3) == 2:
                        self.put(pen_x, pen_y)
                pen_x += 1
                counter += 4
            pen_x = final_x
            pen_y += 1


def render_picture(data, pic=None):
    """Draws an AGI picture. Returns (vis, pri), each HEIGHT rows of WIDTH."""
    p = pic or _Pic()
    i = 0
    n = len(data)

    def coords():
        nonlocal i
        if i + 1 < n and data[i] < 0xF0 and data[i + 1] < 0xF0:
            x, y = data[i], data[i + 1]
            i += 2
            return min(x, WIDTH - 1), min(y, HEIGHT - 1)
        return None

    while i < n:
        cmd = data[i]
        i += 1
        if cmd == 0xFF:
            break
        if cmd == 0xF0:
            p.scr_col = data[i] & 15
            p.scr_on = True
            i += 1
        elif cmd == 0xF1:
            p.scr_on = False
        elif cmd == 0xF2:
            p.pri_col = data[i] & 15
            p.pri_on = True
            i += 1
        elif cmd == 0xF3:
            p.pri_on = False
        elif cmd in (0xF4, 0xF5):
            c = coords()
            if c is None:
                continue
            x1, y1 = c
            p.put(x1, y1)
            horizontal = cmd == 0xF5
            while i < n and data[i] < 0xF0:
                v = min(data[i], WIDTH - 1 if horizontal else HEIGHT - 1)
                i += 1
                if horizontal:
                    p.line(x1, y1, v, y1)
                    x1 = v
                else:
                    p.line(x1, y1, x1, v)
                    y1 = v
                horizontal = not horizontal
        elif cmd == 0xF6:
            c = coords()
            if c is None:
                continue
            x1, y1 = c
            p.put(x1, y1)
            while True:
                c = coords()
                if c is None:
                    break
                p.line(x1, y1, c[0], c[1])
                x1, y1 = c
        elif cmd == 0xF7:
            c = coords()
            if c is None:
                continue
            x1, y1 = c
            p.put(x1, y1)
            while i < n and data[i] < 0xF0:
                b = data[i]
                i += 1
                dx = (b >> 4) & 7
                if b & 0x80:
                    dx = -dx
                dy = b & 7
                if b & 8:
                    dy = -dy
                x2, y2 = x1 + dx, y1 + dy
                p.line(x1, y1, x2, y2)
                x1, y1 = min(max(x2, 0), WIDTH - 1), min(max(y2, 0), HEIGHT - 1)
        elif cmd == 0xF8:
            while True:
                c = coords()
                if c is None:
                    break
                p.fill(*c)
        elif cmd == 0xF9:
            p.pat_code = data[i]
            i += 1
        elif cmd == 0xFA:
            while i < n and data[i] < 0xF0:
                if p.pat_code & 0x20:
                    p.pat_num = (data[i] >> 1) & 0x7F
                    i += 1
                c = coords()
                if c is None:
                    break
                p.plot_pattern(*c)
        else:
            # unknown command: skip its arguments
            while i < n and data[i] < 0xF0:
                i += 1
    return p.vis, p.pri


# ---------------------------------------------------------------- colours

EGA_RGB = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170), (170, 0, 0), (170, 0, 170),
           (170, 85, 0), (170, 170, 170), (85, 85, 85), (85, 85, 255), (85, 255, 85),
           (85, 255, 255), (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255)]


def ega_to_tvc(c):
    """EGA index (bits I R G B) -> TVC 16-colour value (bits I G R B)."""
    return (c & 9) | ((c & 2) << 1) | ((c & 4) >> 1)


# ---------------------------------------------------------------- views

def decode_view(data):
    """Returns a list of loops; each loop is a list of cels
    (width, height, transparent colour, rows of EGA colours). Mirrored loops
    (AGI shares the cel data and flips it) come out already flipped."""
    nloops = data[2]
    loop_offs = [data[5 + 2 * j] | (data[6 + 2 * j] << 8) for j in range(nloops)]
    loops = []
    for j, lo in enumerate(loop_offs):
        cels = []
        for c in range(data[lo]):
            co = lo + (data[lo + 1 + 2 * c] | (data[lo + 2 + 2 * c] << 8))
            w, h, tr = data[co], data[co + 1], data[co + 2]
            tc = tr & 15
            mirror = bool(tr & 0x80) and ((tr >> 4) & 7) != j
            p = co + 3
            rows = []
            for _ in range(h):
                row = []
                while data[p] != 0:
                    row += [data[p] >> 4] * (data[p] & 15)
                    p += 1
                p += 1
                row = (row + [tc] * w)[:w]
                if mirror:
                    row.reverse()
                rows.append(row)
            cels.append((w, h, tc, rows))
        loops.append(cels)
    return loops

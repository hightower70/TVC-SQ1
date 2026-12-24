"""The column maps against what each room's logic needs on screen.

    python tools/colcheck.py [manifest]       (default: allrooms/manifest.json)
    python tools/colcheck.py --room N         one room in detail

The screen shows 128 of AGI's 160 columns: AGI x MAP_OFFSET .. +127, per
picture (manifest "pictures"). A room's logics (the room's own and those it
calls) say where things must be seen, in AGI x:

  * position / reposition.to / move.obj: an object's place or target, as
    wide as the widest cel of the views the room gives it (set.view)
  * add.to.pic: the cel's columns
  * posn / obj.in.box / center.posn / right.posn on an object: the box it
    must stand in (on ego: where the player must walk to do something)

Needs that touch the picture's edges (x <= 1 or >= 158: exits, entrances)
are listed apart: the hidden strip (object.a80, HIDDEN_STRIP) walks ego
through them. For every picture: the window, what lies outside it, the
offsets that would show all of it (even, 0..32), and the best (nearest to
the present one). Values from variables (.v commands) are not known here.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402
import logic2z80 as L  # noqa: E402
import roomunits  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE_L, EDGE_R = 1, 158


class Views:
    def __init__(self, game):
        self.game = game
        self.cache = {}

    def loops(self, n):
        if n not in self.cache:
            try:
                self.cache[n] = agiread.decode_view(self.game.raw('VIEW', n))
            except Exception:
                self.cache[n] = None
        return self.cache[n]

    def width(self, n, loop=None, cel=None):
        lp = self.loops(n)
        if not lp:
            return 8
        if loop is not None and cel is not None:
            try:
                return lp[loop][cel][0]
            except IndexError:
                pass
        return max((c[0] for cels in lp for c in cels), default=8)


def items_of(game, num):
    data = game.raw('LOGIC', num)
    length = data[0] | data[1] << 8
    c = L.Compiler(num, data[2:2 + length], L.messages_of(data, 2 + length))
    return c.scan()


def tests_of(terms):
    for t in terms:
        if t[0] == 'or':
            yield from t[1]
        else:
            yield t


def rooms_of(terms):
    """The rooms an and-term list requires (v0 == N), or None."""
    req = None
    for t in terms:
        if t[0] == 'equaln' and t[1][0] == 0 and not t[2]:
            req = {t[1][1]} if req is None else req & {t[1][1]}
    return req


def guarded(items):
    """Each item with the rooms its enclosing ifs (and an if's own terms)
    require: None for any room, an empty set for none."""
    out = []
    for it in items:
        req = None
        for o in items:
            if o[1] == 'if' and (o[0] < it[0] < o[3] or o is it):
                r = rooms_of(o[2])
                if r is not None:
                    req = r if req is None else req & r
        out.append((it, req))
    return out


def room_needs(game, views, logics, room):
    """[(x0, x1, what, kind, width)] in AGI x, for the room."""
    items = []
    for n in logics:
        items += [(n, it) for it, req in guarded(items_of(game, n)) if req is None or room in req]
    obj_views = {}
    for n, it in items:
        if it[1] == 'act' and it[2] == 'set.view':
            obj_views.setdefault(it[3][0], set()).add(it[3][1])
    obj_views.setdefault(0, set()).add(0)

    def w_of(o):
        if o == 0:                      # ego: its walking view (not the deaths)
            return views.width(0)
        vs = obj_views.get(o)
        return max(views.width(v) for v in vs) if vs else 8

    needs = []
    for n, it in items:
        if it[1] == 'act':
            name, a = it[2], it[3]
            if name in ('position', 'reposition.to'):
                needs.append((a[1], a[1] + w_of(a[0]) - 1, 'L%d %s(o%d, %d, %d)' % (n, name, a[0], a[1], a[2]), 'obj', 0))
            elif name == 'move.obj':
                needs.append((a[1], a[1] + w_of(a[0]) - 1, 'L%d move.obj(o%d, %d, %d)' % (n, a[0], a[1], a[2]), 'obj', 0))
            elif name == 'add.to.pic':
                v, lp, cel, x, y = a[:5]
                needs.append((x, x + views.width(v, lp, cel) - 1, 'L%d add.to.pic(v%d, %d, %d, x %d, y %d)'
                              % (n, v, lp, cel, x, y), 'pic', 0))
        elif it[1] == 'if':
            for name, a, neg in tests_of(it[2]):
                if neg or name not in ('posn', 'obj.in.box', 'center.posn', 'right.posn'):
                    continue
                o, x1, y1, x2, y2 = a
                w = w_of(o)
                if name == 'center.posn':
                    lo, hi = x1 - w // 2, x2 + w // 2
                elif name == 'right.posn':
                    lo, hi = x1 - w + 1, x2
                else:
                    lo, hi = x1, x2 + w - 1
                needs.append((max(0, lo), min(159, hi), 'L%d %s(o%d, %d, %d, %d, %d)' % (n, name, o, x1, y1, x2, y2),
                              'box', w))
    return needs


def miss(n, off):
    """How badly need n is missed at offset off: (hard, pixels hidden)."""
    x0, x1, _w, kind, ow = n
    if kind == 'box':                   # somewhere in the box the object is fully seen
        return (0, 0) if x0 <= off + 128 - ow and x1 - ow + 1 >= off else (1, 0)
    hidden = max(0, off - x0) + max(0, x1 - (off + 127))
    hidden = min(hidden, x1 - x0 + 1)
    if kind == 'obj' and hidden * 2 > x1 - x0 + 1:
        return (1, hidden)              # more than half of the object unseen
    return (0, hidden)


def score(needs, off):
    h = p = 0
    for n in needs:
        a, b = miss(n, off)
        h += a
        p += b
    return h, p


def check(manifest_path, only=None):
    manifest = json.load(open(manifest_path))
    game = agiread.Game(os.path.join(os.path.dirname(manifest_path), manifest['game']))
    views = Views(game)
    rooms = roomunits.contents(game, manifest['build'])
    per_pic = {}
    for r, (logics, _v, pics) in sorted(rooms.items()):
        if only is not None and r != only:
            continue
        needs = room_needs(game, views, logics, r)
        if r in pics:                   # its own picture: the others (rooms 8, 10, 64, 67:
            pics = [r]                  # a scene's backdrop) are checked by hand
        for p in pics:
            per_pic.setdefault(p, []).extend((x0, x1, 'room %d %s' % (r, w), k, ow) for x0, x1, w, k, ow in needs)
    out = []
    for p in sorted(per_pic):
        spec = dict(manifest['default'])
        spec.update(manifest.get('pictures', {}).get(str(p), {}))
        off = spec.get('offset', 16)
        needs = sorted(set(per_pic[p]))
        inner = [n for n in needs if n[0] > EDGE_L and n[1] < EDGE_R]
        edge = [n for n in needs if not (n[0] > EDGE_L and n[1] < EDGE_R)]
        lo = min((n[0] for n in inner), default=None)
        hi = max((n[1] for n in inner), default=None)
        outside = [n for n in inner if miss(n, off) != (0, 0)]
        scores = {o: score(inner, o) for o in range(0, 33, 2)}
        ok = [o for o in scores if scores[o] == (0, 0)]
        best = min(scores, key=lambda o: (scores[o], abs(o - off), abs(o - 16)))
        out.append((p, off, spec.get('why', ''), lo, hi, outside, ok, best, inner, edge, scores))
    return out


def sheet(res, game, out):
    """One row per picture: the full 160 columns (x2), the hidden columns
    dimmed, the best offset's window outlined, the needs as bars below."""
    from PIL import Image, ImageDraw
    rows = [r for r in res if r[5]]
    W, H = 160 * 2, 168 + 40
    img = Image.new('RGB', (W * 2, H * ((len(rows) + 1) // 2)), (40, 40, 40))
    d = ImageDraw.Draw(img)
    for i, (p, off, _why, _lo, _hi, outside, ok, best, inner, edge, scores) in enumerate(rows):
        ox, oy = (i % 2) * W, (i // 2) * H
        vis, _pri = agiread.render_picture(game.raw('PIC', p))
        pic = Image.new('RGB', (160, 168))
        pic.putdata([agiread.EGA_RGB[c] for row in vis for c in row])
        pic = pic.resize((320, 168))
        dim = Image.eval(pic, lambda v: v // 3)
        for x0, x1 in ((0, off), (off + 128, 160)):
            if x1 > x0:
                pic.paste(dim.crop((x0 * 2, 0, x1 * 2, 168)), (x0 * 2, 0))
        img.paste(pic, (ox, oy))
        d.rectangle((ox + best * 2, oy, ox + best * 2 + 255, oy + 167), outline=(255, 255, 0))
        for j, n in enumerate([n for n in inner if miss(n, off) != (0, 0)][:6]):
            y = oy + 170 + j * 5
            d.rectangle((ox + n[0] * 2, y, ox + n[1] * 2 + 1, y + 3),
                        fill=(255, 80, 80) if miss(n, off)[0] else (255, 170, 0))
        d.text((ox + 2, oy + 2), 'pic %d: %d -> %d' % (p, off, best), fill=(255, 255, 255))
    img.save(out)


def main():
    args = sys.argv[1:]
    out = None
    if '--sheet' in args:
        i = args.index('--sheet')
        out = args[i + 1]
        del args[i:i + 2]
    only = None
    if '--room' in args:
        i = args.index('--room')
        only = int(args[i + 1])
        del args[i:i + 2]
    path = args[0] if args else os.path.join(ROOT, 'allrooms', 'manifest.json')
    res = check(path, only)
    if out:
        manifest = json.load(open(path))
        sheet(res, agiread.Game(os.path.join(os.path.dirname(path), manifest['game'])), out)
    for p, off, why, lo, hi, outside, ok, best, inner, edge, scores in res:
        if not outside:
            state = 'ok'
        elif ok:
            state = 'MOVE to %d' % best
        else:
            state = 'CONFLICT best %d (%d hard, %d px)' % ((best,) + scores[best])
        span = '-' if lo is None else '%d..%d' % (lo, hi)
        print('pic %3d  offset %2d %s needs x %-8s %-12s %s' % (p, off, scores[off], span, state,
              ('fits: %d..%d' % (ok[0], ok[-1])) if ok else ''))
        if outside or only is not None:
            for n in (inner if only is not None else [n for n in inner if miss(n, best) != (0, 0)]):
                print('           %3d..%3d  %s  %s' % (n[0], n[1], n[2], miss(n, best)))
            if only is not None and edge:
                print('         at the edges:')
                for n in edge:
                    print('           %3d..%3d  %s' % n[:3])


if __name__ == '__main__':
    main()

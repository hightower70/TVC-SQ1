"""Where ego, coming into a room from a side, stops in the hidden columns.

    python tests/walk/entryscan.py [ROOM ...]

The screen shows 128 of AGI's 160 columns (the picture's offset, manifest.json). Ego comes into
a room at its edge (x 0 from the left, 160 - w from the right) on the row it walked on, and the
engine walks it sideways through the hidden columns (HIDDEN_STRIP) until it is in view. Where
something stops it first, it stands in the hidden columns and the player cannot see what stops
it. For every side the room has an exit on (its logics test v2), every row ego can stand on at
the edge is walked in; the rows where it stops hidden are printed with what stops it:
  wall      the picture's control lines (0, and 1 the barrier)
  pic       an add.to.pic's control box (margin 0..3; tools/pic2tvc.add_to_pic)
  oN        object N's base line (position/reposition.to in the room's logics; AGI's collision:
            the same base line row and overlapping columns; it may not be drawn then)
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import json  # noqa: E402
import agiread  # noqa: E402
import pic2tvc as P  # noqa: E402
import roomunits  # noqa: E402
import colcheck as C  # noqa: E402

MAN = os.path.join(ROOT, 'allrooms', 'manifest.json')     # the full game's (.\build.ps1 -AllRooms)
manifest = json.load(open(MAN))
game = agiread.Game(os.path.normpath(os.path.join(os.path.dirname(MAN), manifest['game'])))
views = C.Views(game)
rooms = roomunits.contents(game, manifest['build'])
W = views.width(0)
only = {int(a) for a in sys.argv[1:]}


def runs(rows):
    out = []
    for y in rows:
        if out and out[-1][1] == y - 1:
            out[-1][1] = y
        else:
            out.append([y, y])
    return ', '.join('%d' % a if a == b else '%d..%d' % (a, b) for a, b in out)


for r, (logics, _v, pics) in sorted(rooms.items()):
    if (only and r not in only) or r not in pics:
        continue
    items = []
    for n in logics:
        items += [(n, it) for it, req in C.guarded(C.items_of(game, n)) if req is None or r in req]
    acts = [(n, it[2], it[3]) for n, it in items if it[1] == 'act']
    left = right = False
    hz = 36
    for n, it in items:
        if it[1] == 'if':
            for name, a, neg in C.tests_of(it[2]):
                if name == 'equaln' and a[0] == 2 and not neg:
                    left |= a[1] == 4
                    right |= a[1] == 2
    for n, name, a in acts:
        if name == 'set.horizon':
            hz = a[0]
    if not (left or right):
        continue
    pri = [list(row) for row in agiread.render_picture(game.raw('PIC', r))[1]]
    for n, name, a in acts:
        if name == 'add.to.pic':
            v, lp, cel, x, y, p, m = a[:7]
            try:
                P.add_to_pic(pri, agiread.decode_view(game.raw('VIEW', v))[lp][cel], x, y, p, m)
            except Exception:
                pass
    pic_pri = [list(row) for row in agiread.render_picture(game.raw('PIC', r))[1]]
    obj_views = {}
    for n, name, a in acts:
        if name == 'set.view':
            obj_views.setdefault(a[0], set()).add(a[1])
    objs = []
    for n, name, a in acts:
        if name in ('position', 'reposition.to') and a[0] != 0:
            vs = obj_views.get(a[0])
            w = max(views.width(v) for v in vs) if vs else 8
            objs.append((a[0], a[1], a[1] + w - 1, a[2]))
    off = manifest['pictures'].get(str(r), manifest['default']).get('offset', 16)

    def hidden(x):
        return not 0 <= x + W // 2 - off < 128

    def stop(x, y):
        """What stops ego at x, y, or None."""
        if x < 0 or x + W > 160:
            return 'edge'
        cols = range(x, x + W)
        if any(pri[y][i] in (0, 1) for i in cols):
            return 'wall' if any(pic_pri[y][i] in (0, 1) for i in cols) else 'pic'
        for o, x0, x1, oy in objs:
            if oy == y and x0 <= x + W - 1 and x <= x1:
                return 'o%d' % o
        return None

    found = []
    for side, x, d in (('left', 0, 1), ('right', 160 - W, -1)):
        if not (left if side == 'left' else right) or not hidden(x):
            continue
        by = {}
        for y in range(hz + 1, 168):
            if stop(x, y):
                continue                # ego cannot stand there at the edge
            while hidden(x):
                s = stop(x + d, y)
                if s:
                    by.setdefault((s, x), []).append(y)
                    break
                x += d
            x = 0 if side == 'left' else 160 - W
        for (s, sx), rows in sorted(by.items(), key=lambda kv: kv[1][0]):
            found.append('%s side: rows %s stop at x %d (%s)' % (side, runs(rows), sx, s))
    if found:
        print('room %2d (offset %2d): %s' % (r, off, '\n                    '.join(found)))

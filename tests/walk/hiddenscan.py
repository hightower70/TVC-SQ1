"""Ego position tests that the screen's 128 columns can make unreachable.

While ego's centre (x + 3) is off the screen and ego walks sideways, the
engine repeats the steps until it is back in view (object.a80,
HIDDEN_STRIP): ego never stands there. A test whose whole x range lies
there (and not at an edge, where a slide stops) can only hold while
ego walks up or down from such a place.
Prints those, with the room's picture offset (manifest.json; picture =
room number). python hiddenscan.py
"""
import json
import re

LOGIC = 'D:/Projects/Retro/TVC/agi/AgiPlayer/sq1extract/logic/%d_logic.txt'
manifest = json.load(open('D:/Projects/Retro/TVC/agi/TVCAGI/manifest.json'))
pics = manifest.get('pictures', {})
TEST = re.compile(r'\b(posn|obj\.in\.box|right\.posn|center\.posn)\(o0, (\d+), (\d+), (\d+), (\d+)\)')
W = 7
for room in range(1, 100):
    try:
        text = open(LOGIC % room, encoding='utf-8', errors='replace').read()
    except OSError:
        continue
    off = pics.get(str(room), {}).get('offset', manifest.get('offset', 16))
    seen = set()
    for n, line in enumerate(text.splitlines(), 1):
        for kind, x1, y1, x2, y2 in TEST.findall(line):
            x1, y1, x2, y2 = map(int, (x1, y1, x2, y2))
            # the left x values the test accepts
            if kind == 'posn':
                xs = range(x1, x2 + 1)
            elif kind == 'obj.in.box':
                xs = range(x1, x2 - W + 2)
            elif kind == 'right.posn':
                xs = range(x1 - W + 1, x2 - W + 2)
            else:
                xs = range(x1 - W // 2, x2 - W // 2 + 1)
            if not xs:
                continue
            # in view, or at an edge (where a slide stops)
            if any(off <= x + 3 <= off + 127 or x in (0, 160 - W) for x in xs):
                continue
            key = (kind, x1, y1, x2, y2)
            if key in seen:
                continue
            seen.add(key)
            print('room %2d (offset %2d) line %4d: %s(o0, %d, %d, %d, %d)' % (room, off, n, kind, x1, y1, x2, y2))

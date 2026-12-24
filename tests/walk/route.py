"""Where ego can walk in a room: a breadth-first search over the picture's priority screen.

python route.py PIC X Y X0 Y0 X1 Y1 [--adds "v,l,c,x,y,p,m;..."] [--width W] [--blocked 0,1]

From ego at X,Y (its base line, left end) to any place in the box X0..X1, Y0..Y1, as AGI moves
it: the base line (W pixels from X) may not touch a blocked control line (0, and 1 the
barrier unless the room says ignore.blocks). Prints the route as legs for a .walk script
(key Dir / until x>=.. / halt), or "no way" and how far the reachable area goes.
"""
import argparse
import sys
from collections import deque

sys.path.insert(0, 'D:/Projects/Retro/TVC/agi/TVCAGI/tools')
import agiread
import pic2tvc as P

ap = argparse.ArgumentParser()
ap.add_argument('pic', type=int)
ap.add_argument('coords', type=int, nargs=6)
ap.add_argument('--adds', default='')
ap.add_argument('--width', type=int, default=7)
ap.add_argument('--blocked', default='0,1')
ap.add_argument('--area', default=None, help='x0,y0,x1,y1: ego stays inside')
ap.add_argument('--avoid', action='append', default=[], help='x0,y0,x1,y1: ego (its x, y as posn tests) never there; may repeat')
ap.add_argument('--horizon', type=int, default=None, help='default: set.horizon in the room\'s logic, else 36')
ap.add_argument('--offset', type=int, default=None, help='the screen shows columns offset..offset+127 (default: the build\'s)')
a = ap.parse_args()
x, y, x0, y0, x1, y1 = a.coords
game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
pri = [list(r) for r in agiread.render_picture(game.raw('PIC', a.pic))[1]]
for add in filter(None, a.adds.split(';')):
    v, l, c, ax, ay, p, m = map(int, add.split(','))
    P.add_to_pic(pri, agiread.decode_view(game.raw('VIEW', v))[l][c], ax, ay, p, m)
blocked = set(int(b) for b in a.blocked.split(','))
if a.horizon is None:
    import re
    try:
        m = re.search(r'set\.horizon\((\d+)\)', open('D:/Projects/Retro/TVC/agi/AgiPlayer/sq1extract/logic/%d_logic.txt' % a.pic).read())
        a.horizon = int(m.group(1)) if m else 36
    except OSError:
        a.horizon = 36
W = a.width


if a.offset is None:  # the manifest's choice for the picture
    import json
    man = json.load(open('D:/Projects/Retro/TVC/agi/TVCAGI/manifest.json'))
    a.offset = man.get('pictures', {}).get(str(a.pic), man.get('default', {})).get('offset', 16)


def hidden(px):
    return not 0 <= px + W // 2 - a.offset < 128


def step(pos, d):
    """Where one step in direction d takes ego, or None. Sideways steps that end with ego's centre off the
    screen go on (the engine's HIDDEN_STRIP, up to 40 more) until it is blocked, at an edge or in view."""
    nx, ny = pos[0] + d[0], pos[1] + d[1]
    if not free(nx, ny):
        return None
    if d[0]:
        for _ in range(40):
            if not hidden(nx) or nx == 0 or nx + W == 160 or not free(nx + d[0], ny):
                break
            nx += d[0]
    return (nx, ny)


AREA = tuple(map(int, a.area.split(','))) if a.area else (0, 0, 159, 167)


AVOID = [tuple(map(int, b.split(','))) for b in a.avoid]


def free(px, py):
    if any(b[0] <= px <= b[2] and b[1] <= py <= b[3] for b in AVOID):
        return False
    if not (AREA[0] <= px and px + W - 1 <= AREA[2] and AREA[1] <= py <= AREA[3]):
        return False
    if px < 0 or px + W > 160 or py <= a.horizon or py > 167:
        return False
    return not any(pri[py][i] in blocked for i in range(px, px + W))


if not free(x, y):
    print('start %d,%d is not free' % (x, y))
# fewest turns first, then the shortest: states (place, direction), Dijkstra on (turns, steps)
import heapq
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
start = (x, y)
best = {}
prev = {}
heap = []
for d in DIRS:
    best[(start, d)] = (0, 0)
    prev[(start, d)] = None
    heapq.heappush(heap, (0, 0, start, d))
goal = None
seen = set()
while heap:
    t, n, pos, d = heapq.heappop(heap)
    if best.get((pos, d)) != (t, n):
        continue
    seen.add(pos)
    if x0 <= pos[0] <= x1 and y0 <= pos[1] <= y1:
        goal = (pos, d)
        break
    for nd in DIRS:
        np_ = step(pos, nd)
        if np_ is None:
            continue
        cost = (t + (nd != d), n + abs(np_[0] - pos[0]) + abs(np_[1] - pos[1]))
        if cost < best.get((np_, nd), (1 << 30, 0)):
            best[(np_, nd)] = cost
            prev[(np_, nd)] = (pos, d)
            heapq.heappush(heap, (cost[0], cost[1], np_, nd))
if goal is None:
    xs = [p[0] for p in seen]
    ys = [p[1] for p in seen]
    print('no way; reachable x %d..%d y %d..%d (%d places)' % (min(xs), max(xs), min(ys), max(ys), len(seen)))
    sys.exit(1)
path = []
st = goal
while st:
    path.append(st[0])
    st = prev[st]
path.reverse()
goal = goal[0]
# legs: runs of one direction
names = {(1, 0): ('Right', 'x>='), (-1, 0): ('Left', 'x<='), (0, 1): ('Down', 'y>='), (0, -1): ('Up', 'y<=')}
legs = []
for (ax_, ay_), (bx, by) in zip(path, path[1:]):
    d = ((bx > ax_) - (bx < ax_), (by > ay_) - (by < ay_))
    if legs and legs[-1][0] == d:
        legs[-1][1] = (bx, by)
    else:
        legs.append([d, (bx, by)])
for d, (ex, ey) in legs:
    name, cmp = names[d]
    print('key %s 10\nuntil %s%d 900\nhalt' % (name, cmp, ex if d[1] == 0 else ey))
print('# ends at %d,%d' % goal)

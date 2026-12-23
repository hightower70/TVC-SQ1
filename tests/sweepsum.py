"""Sums a probe sweep (tests/nsd, PROBE G@SU_COMPOSE:D_Y0, O@BAND_OPEN, C@BAND_CLOSE,
JUMPS): per room the largest group rectangle (bytes) and the most hidden play rows
at once (a window copy: 256 bytes a row). python tests/sweepsum.py sweep.txt..."""
import re, sys
ROW_PLAY0, ROW_PLAY1 = 3, 44
per = {}
for fn in sys.argv[1:]:
    room, opened = None, []
    for l in open(fn, errors='replace'):
        m = re.match(r'jump to room (\d+) at \d+: (\w+)', l)
        if m:
            room = int(m.group(1)) if m.group(2) in ('AddressReached', 'Breakpoint') else None
            opened = []
            continue
        m = re.match(r'H (\w) (\d+) BC=([0-9A-F]{4}) mem=(.*)', l)
        if not m or room is None: continue
        k, bc = m.group(1), int(m.group(3), 16)
        d = per.setdefault(room, {'g': 0, 'gr': None, 'rows': 0, 'n': 0})
        if k == 'G':
            y0, y1, x0, x1 = (int(x, 16) for x in m.group(4).split())
            if x1 >= x0 and y1 >= y0:
                s = (x1 - x0 + 1) * (y1 - y0 + 1)
                d['n'] += 1
                if s > d['g']: d['g'], d['gr'] = s, (x1 - x0 + 1, y1 - y0 + 1)
        elif k == 'O':
            opened.append((bc >> 8, bc & 255))
        elif k == 'C':
            b = (bc >> 8, bc & 255)
            if b in opened: opened.remove(b)
        rows = set()
        for r0, r1 in opened:
            rows |= {r for r in range(r0, r1) if ROW_PLAY0 <= r <= ROW_PLAY1}
        d['rows'] = max(d['rows'], len(rows))
print('room  groups  largest(bytes, w x lines)  window rows (bytes)')
for r in sorted(per):
    d = per[r]
    print('%3d %6d %8d %-10s %4d (%5d)' % (r, d['n'], d['g'], '%dx%d' % d['gr'] if d['gr'] else '-', d['rows'], d['rows'] * 256))
g = sorted(((d['g'], r) for r, d in per.items()), reverse=True)[:6]
w = sorted(((d['rows'], r) for r, d in per.items()), reverse=True)[:6]
print('largest groups:', g)
print('most window rows:', [(n, n * 256, r) for n, r in w])
print('rooms:', len(per))

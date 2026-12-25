"""What fills a room under the planned memory model (tests/budget.py), piece
by piece: the priority data, each logic's code and messages, each view
(in the unit or from a V file), the pictures, the sound card's streams and
the loop cache's need. The heap starts at PROGRAM_END (the group buffer in
U3, as planned), not at today's PRI_BUF.
python tests/roomparts.py ROOM... (after .\\build.ps1 -AllRooms)"""
import os, re, sys, json
import os, sys  # noqa: E401 (for tests/paths.py, also under python -I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, S, TOOLS, GAME, yate  # noqa: E402,F401
B = ROOT + '/allrooms'
sys.path.insert(0, ROOT + '/tools')
os.chdir(B)
import agiread, roomunits as RU

COMPOSE, GROUP = 10752, 1536
size = lambda f: os.path.getsize(f) - 2 if os.path.exists(f) else 0
MSG0 = size('M000.BIN')
U3_ROOM = COMPOSE - GROUP - MSG0
sym = {}
for l in open(B + '/agi.sym'):
    m = re.match(r'(\S+): EQU 0x([0-9A-F]+)', l)
    if m: sym[m.group(1)] = int(m.group(2), 16)
HEAP = 0xC000 - sym['PROGRAM_END']

game = agiread.Game(GAME)
build = json.load(open('manifest.json'))['build']
refs = RU.logic_refs(game)
rooms = RU.contents(game, build, refs)
disk = RU.disk_views(game, build, rooms, refs)

for r in map(int, sys.argv[1:]):
    p = 'R%03d.' % r
    src = open(B + '/gen/build/room_%03d.a80' % r).read()
    logics, views, pics = rooms[r]
    # the unit's pieces in address order
    marks = sorted([(sym[p + 'LOGIC_%03d' % n], 'logic %d' % n) for n in logics if p + 'LOGIC_%03d' % n in sym] +
                   [(sym[p + 'VIEW_%d' % v], 'view %d' % v) for v in views if p + 'VIEW_%d' % v in sym] +
                   [(sym[p + 'PIC_DATA'], 'pictures')] + [(sym[p + 'UNIT_END'], 'end')])
    first = marks[0][0]
    pieces = {}
    for (a, n), (b, _) in zip(marks, marks[1:]):
        pieces[n] = b - a
    header = first - sym[p + 'UNIT']
    pri = sym[p + 'UNIT'] - sym['PRI_BUF']
    praw = int(re.search(r'after the priority data \((\d+)\)', src).group(1))
    big = max(int(x) for x in re.findall(r'PIC_DATA \+ (\d+) \+ 1536', src) or ['0'])
    need = max(big + RU.HEAP_OTHERS, int(re.search(r'LOOP_NEED\s+equ\s+(\d+)', src).group(1)))
    snd = max(size('S%03d.BIN' % r) - 8, 0)
    dviews = [(v, size('V%03d.BIN' % v)) for v in disk[r]]
    msgs = [(n, size('M%03d.BIN' % n)) for n in logics]
    print('=== room %d: logics %s, views %s, pictures %s' % (r, logics, views, pics))
    rows = [('priority data (unpacked %d + add.to.pic room %d)' % (praw, pri - praw), pri, 'low')]
    rows += [('unit header and tables', header, 'low')]
    for n in logics:
        rows.append(('logic %d code' % n, pieces.get('logic %d' % n, 0), 'low'))
    for v in views:
        if 'view %d' % v in pieces:
            rows.append(('view %d (in the unit)' % v, pieces['view %d' % v], 'low'))
    for v, s in dviews:
        rows.append(('view %d (V file today)' % v, s, 'low'))
    for n, s in msgs:
        rows.append(('logic %d messages' % n, s, 'either'))
    rows.append(('pictures, packed', pieces['pictures'], 'U3'))
    rows.append(('SN streams', snd, 'either'))
    rows.append(('loop cache: need (largest loop %d)' % big, need, 'either'))
    total = sum(x[1] for x in rows)
    for name, s, where in sorted(rows, key=lambda x: -x[1]):
        print('  %6d  %-6s %s' % (s, where, name))
    have = HEAP + U3_ROOM
    print('  %6d  total; room for it: heap $%04X-$C000 %d + U3 %d = %d -> %+d'
          % (total, sym['PROGRAM_END'], HEAP, U3_ROOM, have, have - total))
    cats = {}
    for name, s, where in rows:
        k = name.split(' (')[0].split(' ')[0] if not name.startswith('logic') else ('messages' if 'messages' in name else 'logic code')
        k = {'view': 'views', 'priority': 'priority data', 'pictures,': 'pictures', 'SN': 'SN streams',
             'loop': 'loop cache', 'unit': 'tables'}.get(k, k)
        cats[k] = cats.get(k, 0) + s
    print('  by kind: ' + ', '.join('%s %d' % kv for kv in sorted(cats.items(), key=lambda x: -x[1])))

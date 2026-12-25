"""Memory budget of every room of the full build (.\\build.ps1 -AllRooms) under
the planned memory model:
  - no compose buffer: U3 gets a group buffer (GROUP) and logic 0's
    messages (resident, read at every print today), the rest is the room's
  - the room's packed pictures in U3 (unpacked into the video RAM, which
    pages in over U2)
  - every view of the room packed in memory from room entry (also those
    read from V files today), with the priority data and the logics below
    $C000
  - kept if they fit, in this order: each logic's messages (M file, one
    piece per logic), the sound card's streams (S file, one piece)
  - the loop cache in what is left (the largest loop in one piece, all of
    them in the two areas)
  - a message window borrows the loop cache (the game waits while it is up):
    the play rows it can copy are compared with the sweep's largest window
    (tests/nsd/sweepsum.txt, from tests/sweepsum.py); a larger one closes by
    unpacking the picture again
python tests/budget.py [GROUP]; SOUND_FIRST=1: the streams before the messages"""
import os, re, sys, json, itertools
import os, sys  # noqa: E401 (for tests/paths.py, also under python -I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, S, TOOLS, GAME, yate  # noqa: E402,F401
B = ROOT + '/allrooms'
sys.path.insert(0, ROOT + '/tools')
os.chdir(B)
import agiread, roomunits as RU

COMPOSE = 10752
GROUP = int(sys.argv[1]) if len(sys.argv) > 1 else 1536
ROW = 256                                   # a play row: 4 lines of 64 bytes
size = lambda f: os.path.getsize(f) - 2 if os.path.exists(f) else 0
MSG0 = size('M000.BIN')
U3_ROOM = COMPOSE - GROUP - MSG0
sym = {}
for l in open(B + '/agi.sym'):
    m = re.match(r'(\S+): EQU 0x([0-9A-F]+)', l)
    if m: sym[m.group(1)] = int(m.group(2), 16)
HEAP = 0xC000 - sym['PRI_BUF']

measured = {}
sw = ROOT + '/tests/nsd/sweepsum.txt'
if os.path.exists(sw):
    for l in open(sw):
        m = re.match(r'\s*(\d+)\s+\d+\s+\d+\s+\S+\s+(\d+)', l)
        if m: measured[int(m.group(1))] = int(m.group(2))

game = agiread.Game(GAME)
build = json.load(open('manifest.json'))['build']
refs = RU.logic_refs(game)
rooms = RU.contents(game, build, refs)
disk = RU.disk_views(game, build, rooms, refs)


def loops_fit(low, u3, big, need):
    return low >= 0 and u3 >= 0 and max(low, u3) >= big and low + u3 >= need


def place(low, u3, big, need, msgs, snd):
    """The best placement: most message bytes, then the streams.
    Returns (message bytes kept, logics left out, streams kept, low, u3 left)."""
    best = None
    items = [m for m in msgs if m[1]]
    for keep in itertools.product((None, 0, 1), repeat=len(items)):   # left out, low, U3
        for s in ((None, 0, 1) if snd else (None,)):
            a = [low, u3]
            for (n, sz), k in zip(items, keep):
                if k is not None: a[k] -= sz
            if s is not None: a[s] -= snd
            if not loops_fit(a[0], a[1], big, need): continue
            kept = sum(sz for (n, sz), k in zip(items, keep) if k is not None)
            score = ((s is not None, kept) if os.environ.get("SOUND_FIRST") else (kept, s is not None))
            if best is None or score > best[0]:
                out = [n for (n, sz), k in zip(items, keep) if k is None]
                best = (score, (kept, out, s is not None, a[0], a[1]))
    return best[1] if best else None


rows = []
for r in sorted(rooms):
    p = 'R%03d.' % r
    if p + 'UNIT' not in sym: continue
    src = open(B + '/gen/build/room_%03d.a80' % r).read()
    big = max(int(x) for x in re.findall(r'PIC_DATA \+ (\d+) \+ 1536', src) or ['0'])
    need = max(big + RU.HEAP_OTHERS, int(re.search(r'LOOP_NEED\s+equ\s+(\d+)', src).group(1)))
    pri = sym[p + 'UNIT'] - sym['PRI_BUF']
    unit = sym[p + 'PIC_DATA'] - sym[p + 'UNIT']
    pics = sym[p + 'UNIT_END'] - sym[p + 'PIC_DATA']
    dv = sum(size('V%03d.BIN' % v) for v in disk[r])
    snd = max(size('S%03d.BIN' % r) - 8, 0)
    msgs = [(n, size('M%03d.BIN' % n)) for n in rooms[r][0]]
    low = HEAP - pri - unit - dv
    u3 = U3_ROOM - pics
    res = place(low, u3, big, need, msgs, snd)
    rows.append((r, pri, unit, dv, pics, low, u3, big, need, sum(m[1] for m in msgs), snd, res))

print('U3 %d = compose %d - group %d - logic 0\'s messages %d; heap $%04X-$C000 %d bytes'
      % (U3_ROOM, COMPOSE, GROUP, MSG0, sym['PRI_BUF'], HEAP))
print('room  pri  unit  disk  pics |  low    u3 | loops big/need | msgs  snd | kept: msgs snd | spare | window rows (measured)')
stats = {'fit': 0, 'no': 0, 'all msgs': 0, 'snd': 0, 'snd rooms': 0, 'win ok': 0, 'win big': 0, 'win ?': 0}
for r, pri, unit, dv, pics, low, u3, big, need, msg, snd, res in sorted(
        rows, key=lambda x: (x[11][3] + x[11][4] - x[8]) if x[11] else -99999):
    if not res:
        stats['no'] += 1
        print('%3d %5d %5d %5d %5d | %5d %5d | %5d/%5d | %5d %4d | does not fit' % (r, pri, unit, dv, pics, low, u3, big, need, msg, snd))
        continue
    kept, out, sk, a, b = res
    stats['fit'] += 1
    stats['all msgs'] += not out
    stats['snd rooms'] += bool(snd)
    stats['snd'] += sk
    rows_can = a // ROW + b // ROW              # the loop cache flushed: the window's copy
    m = measured.get(r)
    w = '?' if m is None else ('ok' if m <= rows_can else 'big')
    stats['win ' + w] += 1
    print('%3d %5d %5d %5d %5d | %5d %5d | %5d/%5d | %5d %4d | %s %s | %5d | %3d %s' % (
        r, pri, unit, dv, pics, low, u3, big, need, msg, snd,
        ('all ' if not out else 'not %s' % ','.join(map(str, out))).ljust(9), ('yes' if sk else ('-' if not snd else 'no ')),
        a + b - need, rows_can, '(%d %s)' % (m, w) if m is not None else ''))
print(stats)

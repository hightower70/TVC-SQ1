"""The views a room can load when v0 (the room's number) is known: the
blocks of its logics whose conditions are false in that room are skipped
(an if on v0 false: its body; true: its else). roomunits.py counts every
load.view / set.view of every logic the room includes; shared logics (the
Sarien ship's 119) load different views in different rooms.
python tests/liveviews.py [ROOM...]: per room the views counted today and
those left, with their packed sizes (after .\\build.ps1 -AllRooms)"""
import os, re, sys, json
import os, sys  # noqa: E401 (for tests/paths.py, also under python -I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, S, TOOLS, GAME, yate  # noqa: E402,F401
B = ROOT + '/allrooms'
sys.path.insert(0, ROOT + '/tools')
os.chdir(B)
import agiread, roomunits as RU, logic2z80 as L

game = agiread.Game(GAME)
build = json.load(open('manifest.json'))['build']
refs = RU.logic_refs(game)
rooms = RU.contents(game, build, refs)

# packed view sizes: from a room unit's labels, else the V file
sym = {}
for l in open(B + '/agi.sym'):
    m = re.match(r'(\S+): EQU 0x([0-9A-F]+)', l)
    if m: sym[m.group(1)] = int(m.group(2), 16)
vsize = {}
for r in rooms:
    p = 'R%03d.' % r
    if p + 'PIC_DATA' not in sym: continue
    marks = sorted(a for k, a in sym.items() if k.startswith(p) and re.match(r'(VIEW_\d+|LOGIC_\d+|PIC_DATA)$', k[len(p):]))
    for k, a in sym.items():
        m = re.match(re.escape(p) + r'VIEW_(\d+)$', k)
        if m:
            nxt = min(b for b in marks if b > a)
            vsize[int(m.group(1))] = nxt - a
for f in os.listdir('.'):
    m = re.match(r'V(\d{3})\.BIN$', f)
    if m and int(m.group(1)) not in vsize:
        vsize[int(m.group(1))] = os.path.getsize(f)


def truth(test, room):
    name, args, neg = test
    v = None
    if name in ('equaln', 'lessn', 'greatern') and args[0] == 0:
        v = {'equaln': room == args[1], 'lessn': room < args[1], 'greatern': room > args[1]}[name]
    return None if v is None else (v != neg)


def cond(terms, room):
    vals = []
    for t in terms:
        if t[0] == 'or':
            g = [truth(x, room) for x in t[1]]
            vals.append(True if True in g else (False if all(x is False for x in g) else None))
        else:
            vals.append(truth(t, room))
    if False in vals: return False
    if all(v is True for v in vals): return True
    return None


def live_views(n, room):
    d = game.raw('LOGIC', n)
    ln = d[0] | d[1] << 8
    items = L.Compiler(n, d[2:2 + ln], L.messages_of(d, 2 + ln)).scan()
    dead = []                                   # [start, end) offsets skipped
    starts = [it[0] for it in items]
    isdead = lambda at: any(a <= at < b for a, b in dead)
    for i, it in enumerate(items):
        if it[1] != 'if' or isdead(it[0]): continue
        c = cond(it[2], room)
        nxt = items[i + 1][0] if i + 1 < len(items) else it[3]
        if c is False:
            dead.append((nxt, it[3]))
        elif c is True:                         # the else after the body
            j = max((k for k in range(len(items)) if items[k][0] < it[3]), default=None)
            if j is not None and items[j][1] == 'goto' and items[j][2] > it[3]:
                dead.append((it[3], items[j][2]))
    views = set()
    for it in items:
        if it[1] != 'act' or isdead(it[0]): continue
        if it[2] == 'load.view': views.add(it[3][0])
        elif it[2] == 'set.view' and SETVIEW: views.add(it[3][1])
    return views


SETVIEW = os.environ.get('SETVIEW') == '1'      # count set.view too (AGI needs load.view first)
want = list(map(int, sys.argv[1:])) or sorted(rooms)
tot_now = tot_live = 0
for r in want:
    logics, views, pics = rooms[r]
    live = set()
    for n in logics:
        live |= live_views(n, r)
    live |= set(views) & RU.EGO_VIEWS           # ego's views: it may come in with one
    live &= set(views)
    gone = sorted(set(views) - live)
    now = sum(vsize.get(v, 0) for v in views)
    left = sum(vsize.get(v, 0) for v in live)
    tot_now += now; tot_live += left
    if len(sys.argv) > 1 or gone:
        print('room %2d: views %5d -> %5d (%+d): not loaded here: %s' % (r, now, left, left - now,
              ' '.join('%d(%d)' % (v, vsize.get(v, 0)) for v in gone)))
print('all: %d -> %d' % (tot_now, tot_live))

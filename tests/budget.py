"""Memory budget of every room of the full build (.\\build.ps1 -AllRooms) under
the planned model: no compose buffer (a group buffer and a window copy in U3
instead), the packed pictures in U3, every view of the room packed in memory
from room entry (those now read from V files too), the loop cache in what is
left below $C000 and in U3, and the sound card's streams (S file).
python tests/budget.py [U3_FREE]"""
import os, re, sys, json
ROOT = 'D:/Projects/Retro/TVC/agi/TVCAGI'
B = ROOT + '/allrooms'
sys.path.insert(0, ROOT + '/tools')
os.chdir(B)
import agiread, roomunits as RU

COMPOSE, GROUP, WINDOW = 10752, 2560, 2048
U3_FREE = int(sys.argv[1]) if len(sys.argv) > 1 else COMPOSE - GROUP - WINDOW
sym = {}
for l in open(B + '/agi.sym'):
    m = re.match(r'(\S+): EQU 0x([0-9A-F]+)', l)
    if m: sym[m.group(1)] = int(m.group(2), 16)
HEAP = 0xC000 - sym['PRI_BUF']

game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
build = json.load(open('manifest.json'))['build']
refs = RU.logic_refs(game)
rooms = RU.contents(game, build, refs)
disk = RU.disk_views(game, build, rooms, refs)
size = lambda f: os.path.getsize(f) - 128 if os.path.exists(f) else 0
users119 = {v for v in refs[119][1]}

rows = []
for r in sorted(rooms):
    p = 'R%03d.' % r
    if p + 'UNIT' not in sym: continue
    src = open(B + '/gen/build/room_%03d.a80' % r).read()
    big = max(int(x) for x in re.findall(r'PIC_DATA \+ (\d+) \+ 1536', src) or ['0'])
    loop_need = max(big + RU.HEAP_OTHERS, int(re.search(r'LOOP_NEED\s+equ\s+(\d+)', src).group(1)))
    pri = sym[p + 'UNIT'] - sym['PRI_BUF']
    unit = sym[p + 'PIC_DATA'] - sym[p + 'UNIT']
    pics = sym[p + 'UNIT_END'] - sym[p + 'PIC_DATA']
    dv = sum(size('V%03d.CAS' % v) for v in disk[r])
    wand = sum(size('V%03d.CAS' % v) for v in disk[r] if v in users119 and 119 in rooms[r][0])
    snd = max(size('S%03d.CAS' % r) - 4, 0)
    msg = sum(size('M%03d.CAS' % n) for n in rooms[r][0])
    low = HEAP - pri - unit - dv
    u3 = U3_FREE - pics
    rows.append((r, pri, unit, dv, wand, pics, low, u3, big, loop_need, snd, msg))

def verdict(low, u3, big, need, snd):
    """loops: the largest in one piece, all of them in the two areas; the
    streams in one piece in whichever area is left over"""
    if low < 0 or u3 < 0: return 'no'
    if max(low, u3) < big or low + u3 < need: return 'no'
    if not snd: return 'yes'
    for a, b in ((low, u3), (u3, low)):           # streams in a, the loops in b plus a's rest
        if a >= snd and max(a - snd, b) >= big and a - snd + b >= need: return 'yes+snd'
    return 'yes, no snd'

print('U3 free %d (compose %d - group %d - window %d), heap $%04X-$C000 %d bytes' % (U3_FREE, COMPOSE, GROUP, WINDOW, sym['PRI_BUF'], HEAP))
print('room  pri  unit  disk(wand) pics |  low   u3 | loop big/need  snd  msgs | verdict | with msgs')
count = {}
cm = {}
for r, pri, unit, dv, wand, pics, low, u3, big, need, snd, msg in sorted(rows, key=lambda x: x[6] + x[7] - x[9] - x[10] - x[11]):
    v = verdict(low, u3, big, need, snd)
    v2 = ''
    if v in ('no', 'yes, no snd') and wand:
        v2 = ' (aliens: %s with %d bytes less)' % (verdict(low + wand - 1100, u3, big, need, snd), wand - 1100)
    count[v] = count.get(v, 0) + 1
    vm = 'msgs' if verdict(low - msg, u3, big, need, snd) == v or verdict(low, u3 - msg, big, need, snd) == v else 'no msgs'
    cm[vm] = cm.get(vm, 0) + 1
    print('%3d %5d %5d %5d(%4d) %5d | %5d %5d | %5d/%5d %5d %5d | %s | %s%s' % (r, pri, unit, dv, wand, pics, low, u3, big, need, snd, msg, v, vm, v2))
print(count, cm)
print('messages of all rooms: %d bytes, logic 0: %d, logic 104: %d' % (sum(x[11] for x in rows), size('M000.CAS'), size('M104.CAS')))
allsnd = sum(x[10] for x in rows)
print('all rooms: S blocks %d bytes in total' % allsnd)

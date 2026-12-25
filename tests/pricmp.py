# pricmp.py DUMP PIC "adds;..." : the engine's priority data vs pic2tvc's after the adds
import sys
import os, sys  # noqa: E401 (for tests/paths.py, also under python -I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, S, TOOLS, GAME, yate  # noqa: E402,F401
sys.path.insert(0, TOOLS)
import agiread, pic2tvc as P
game = agiread.Game(GAME)
dump = open(sys.argv[1], 'rb').read()
pri = [list(r) for r in agiread.render_picture(game.raw('PIC', int(sys.argv[2])))[1]]
before = P.priority_rle(pri)
for a in filter(None, sys.argv[3].split(';')):
    v, l, c, x, y, p, m = map(int, a.split(','))
    P.add_to_pic(pri, agiread.decode_view(game.raw('VIEW', v))[l][c], x, y, p, m)
ref = P.priority_rle(pri)
got = dump[:len(ref)]
print('reference %d bytes (picture alone %d)' % (len(ref), len(before)))
diff = [i for i in range(len(ref)) if got[i] != ref[i]]
print('differ: %d bytes' % len(diff), ['%d:%02x/%02x' % (i, got[i], ref[i]) for i in diff[:12]])
print('same as the picture alone:', dump[:len(before)] == before)

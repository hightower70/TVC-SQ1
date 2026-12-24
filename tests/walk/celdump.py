"""Prints a view's cel as characters (transparent: '.'): python celdump.py VIEW [LOOP CEL]"""
import sys

sys.path.insert(0, 'D:/Projects/Retro/TVC/agi/TVCAGI/tools')
import agiread

game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
v = int(sys.argv[1])
lp = int(sys.argv[2]) if len(sys.argv) > 2 else 0
c = int(sys.argv[3]) if len(sys.argv) > 3 else 0
w, h, tc, rows = agiread.decode_view(game.raw('VIEW', v))[lp][c]
print('view %d loop %d cel %d: %dx%d transparent %d' % (v, lp, c, w, h, tc))
for row in rows:
    print(''.join('.' if p == tc else '%x' % p for p in row))

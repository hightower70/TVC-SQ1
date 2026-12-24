"""Cel widths and heights of a view's loops: python viewsize.py VIEW"""
import sys

sys.path.insert(0, 'D:/Projects/Retro/TVC/agi/TVCAGI/tools')
import agiread

game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
for i, loop in enumerate(agiread.decode_view(game.raw('VIEW', int(sys.argv[1])))):
    print('loop %d:' % i, ' '.join('%dx%d' % (c[0], c[1]) for c in loop))

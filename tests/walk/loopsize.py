"""Heap need (unpacked size) of each loop of some views: python loopsize.py VIEW..."""
import sys

sys.path.insert(0, 'D:/Projects/Retro/TVC/agi/TVCAGI/tools')
import agiread
import view2tvc

game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
tables = view2tvc.game_tables(game)
for v in map(int, sys.argv[1:]):
    needs = []
    for lp in agiread.decode_view(game.raw('VIEW', v)):
        raw = view2tvc.packed_loop(lp, tables)
        if len(raw) > view2tvc.SPLIT_LOOP:
            cels = [view2tvc.packed_loop([c], tables)[3:] for c in lp]
            needs.append('%d split' % (1 + 2 * len(lp) + max(len(c) for c in cels)))
        else:
            needs.append(str(len(raw)))
    print('view %d:' % v, ', '.join(needs))

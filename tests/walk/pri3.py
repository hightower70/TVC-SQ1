"""Room 3's priority screen after the body's add.to.pic, around the body (the AGI reference).

python pri3.py [PIC] [x0 x1 y0 y1]
"""
import sys
sys.path.insert(0, 'D:/Projects/Retro/TVC/agi/TVCAGI/tools')
import agiread
import pic2tvc as P

game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
pic = int(sys.argv[1]) if len(sys.argv) > 1 else 3
x0, x1, y0, y1 = map(int, sys.argv[2:6]) if len(sys.argv) > 5 else (95, 150, 52, 82)
pri = [list(r) for r in agiread.render_picture(game.raw('PIC', pic))[1]]
if pic == 3:
    P.add_to_pic(pri, agiread.decode_view(game.raw('VIEW', 28))[0][1], 126, 71, 6, 0)
print('     ' + ''.join('%d' % (x // 10 % 10) if x % 10 == 0 else ' ' for x in range(x0, x1)))
for y in range(y0, y1):
    print('%3d  ' % y + ''.join('%x' % pri[y][x] for x in range(x0, x1)))
ego = agiread.decode_view(game.raw('VIEW', 0))
print('ego view 0 cel widths:', [len(c[0]) if c and c[0] else 0 for c in ego[0]][:4])

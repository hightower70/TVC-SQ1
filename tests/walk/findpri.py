"""Where a picture's priority screen holds a value (2: signal lines, 3: water).

python findpri.py PIC [VALUE]   prints each row's runs of that value: y x0..x1
"""
import sys
sys.path.insert(0, 'D:/Projects/Retro/TVC/agi/TVCAGI/tools')
import agiread

game = agiread.Game('D:/Projects/Retro/TVC/agi/sq1')
pic = int(sys.argv[1])
value = int(sys.argv[2]) if len(sys.argv) > 2 else 2
pri = agiread.render_picture(game.raw('PIC', pic))[1]
for y, row in enumerate(pri):
    runs, x = [], 0
    while x < len(row):
        if row[x] == value:
            x0 = x
            while x < len(row) and row[x] == value:
                x += 1
            runs.append('%d..%d' % (x0, x - 1))
        else:
            x += 1
    if runs:
        print('%3d  %s' % (y, ' '.join(runs)))

"""Rows of a dumped priority data block (PRI_BUF) as the engine reads them.

python prirow.py DUMP Y [Y...] : control code (0-3, . none) per column, then priorities
"""
import sys

d = open(sys.argv[1], 'rb').read()
for y in map(int, sys.argv[2:]):
    off = d[1680 + 2 * y] | (d[1681 + 2 * y] << 8)
    vals = []
    p = off
    while len(vals) < 160 and p + 1 < len(d):
        n, v = d[p], d[p + 1]
        if n == 0:
            vals += ['?'] * (160 - len(vals))
            break
        vals += [v] * n
        p += 2
    ctrl = ''.join('?' if v == '?' else ('.' if v >> 4 == 0 else str((v >> 4) - 1)) for v in vals[:160])
    pri = ''.join('?' if v == '?' else '%x' % (v & 15) for v in vals[:160])
    print('%3d @%5d %s' % (y, off, ctrl))
    print('          %s' % pri)

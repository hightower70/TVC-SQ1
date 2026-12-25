"""The rooms' memory margins in the full build (.\\build.ps1 -AllRooms, allrooms\\agi.sym):
how much of the loop heap (PIC_DATA .. HEAP_END) each room unit leaves past what it must
keep free (LOOP_NEED: its largest loop, the others, the overlays; tools/roomunits.py), and the
blocks it left in their files (messages and views that did not fit below LOW_LIMIT).
Usage: python tests/short_all.py [N]   (the N tightest rooms, default 30)"""
import re
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402 (tests/paths.py)

HEAP_END = 0xC000
sym = {}
for line in open(ROOT + '/allrooms/agi.sym'):
    m = re.match(r'(\S+): EQU 0x([0-9A-F]+)', line)
    if m:
        sym[m.group(1)] = int(m.group(2), 16)
rows = []
for name in sym:
    m = re.match(r'R(\d{3})\.LOOP_NEED$', name)
    if not m:
        continue
    r = int(m.group(1))
    pd, need = sym['R%03d.PIC_DATA' % r], sym[name]
    left = sorted(k.split('.')[1] for k, v in sym.items()
                  if k.startswith('R%03d.' % r) and re.match(r'(VIEW|MSG)_\d+$', k.split('.')[1]) and v == 0)
    rows.append((HEAP_END - pd - need, r, pd, need, left))
rows.sort()
n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
print('room  margin  PIC_DATA  heap   LOOP_NEED  in their files')
for margin, r, pd, need, left in rows[:n]:
    print('%4d  %6d  %04X     %5d  %5d      %s' % (r, margin, pd, HEAP_END - pd, need, ' '.join(left)))
print('%d rooms, the tightest leaves %d bytes, %d leave under 512'
      % (len(rows), rows[0][0], sum(1 for x in rows if x[0] < 512)))

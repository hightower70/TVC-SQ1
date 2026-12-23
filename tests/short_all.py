import re, glob
sym = {}
for line in open('D:/Projects/Retro/TVC/agi/TVCAGI/allrooms/agi.sym'):
    m = re.match(r'(\S+): EQU 0x([0-9A-F]+)', line)
    if m: sym[m.group(1)] = int(m.group(2), 16)
rows = []
for f in sorted(glob.glob('D:/Projects/Retro/TVC/agi/TVCAGI/allrooms/gen/build/room_*.a80')):
    r = int(f[-7:-4]); t = open(f).read()
    a = re.search(r'PIC_DATA \+ (\d+) \+ (\d+) <= HEAP_END', t)
    loop = int(a.group(1))
    pd = sym.get('R%03d.PIC_DATA' % r); ue = sym.get('R%03d.UNIT_END' % r)
    if pd is None: continue
    rows.append((pd + loop + 1536 - 0xC000, r, pd, ue, loop))
rows.sort(reverse=True)
for s, r, pd, ue, loop in rows[:30]:
    print('room %2d short %5d  PIC_DATA %04X UNIT_END %04X  loop %d  heap-after-pic %d' % (r, s, pd, ue, loop, 0xC000 - pd))
print('fit with 0 others:', sum(1 for s, r, pd, ue, loop in rows if s - 1536 <= 0), 'of', len(rows))

"""Counts the groups of a probe sweep by where they were composed (probe T at
SU_TARGET_SET + 3 with GROUP_IN_BUF: 1 the group buffer, 0 the compose buffer),
and reports crashes. python tests/groupcount.py sweep files..."""
import re, sys
buf = full = 0
rooms_full = {}
for fn in sys.argv[1:]:
    room = None
    for l in open(fn, errors='replace'):
        m = re.match(r'jump to room (\d+) at \d+: (\w+)', l)
        if m:
            room = int(m.group(1))
        if 'Unhandled' in l:
            print(fn, 'crashed:', l.strip())
        m = re.match(r'H T \d+ BC=\w+ mem=(\w\w)', l)
        if m:
            if m.group(1) == '01':
                buf += 1
            else:
                full += 1
                rooms_full[room] = rooms_full.get(room, 0) + 1
print('groups in the group buffer: %d, too big (compose buffer): %d' % (buf, full))
print('too big, by room:', dict(sorted(rooms_full.items(), key=lambda x: str(x[0]))))

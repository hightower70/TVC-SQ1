import sys, re, bisect
sym, prof = sys.argv[1], sys.argv[2]
labels = []
for line in open(sym):
    m = re.match(r'^([A-Za-z_][\w.]*): EQU 0x([0-9A-F]+)', line)
    if m and '.' not in m.group(1) and not m.group(1).startswith(('L0','O0','L1','O1')):
        v = int(m.group(2), 16)
        if v < 0x10000: labels.append((v, m.group(1)))
labels.sort(); addrs = [a for a, _ in labels]
tot = 0; sums = {}
for line in open(prof):
    if line.startswith('total'): tot = int(line.split()[1]); continue
    a, t = line.split(); a = int(a, 16); t = int(t)
    i = bisect.bisect_right(addrs, a) - 1
    name = labels[i][1] if i >= 0 else '?'
    sums[name] = sums.get(name, 0) + t
print('total T', tot, '=', round(tot / 3125000, 2), 's of CPU')
for n, t in sorted(sums.items(), key=lambda x: -x[1])[:int(sys.argv[3]) if len(sys.argv) > 3 else 30]:
    print('%6.2f%%  %s' % (100.0 * t / tot, n))
import json
json.dump(sums, open(prof + ".json", "w"))

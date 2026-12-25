# memdump.py STATE LABEL LEN [LABEL LEN ...]: memory at symbols of agi.sym
import re, subprocess, sys
import os, sys  # noqa: E401 (for tests/paths.py, also under python -I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, S, TOOLS, GAME, yate  # noqa: E402,F401
Y = yate()
syms = {}
for line in open(ROOT + '/agi.sym'):
    m = re.match(r'^([\w.]+): EQU 0x([0-9A-F]+)', line)
    if m:
        syms[m.group(1)] = int(m.group(2), 16)
args = sys.argv[2:]
cmds = []
for i in range(0, len(args), 2):
    a = syms[args[i]] if args[i] in syms else int(args[i], 16)
    cmds.append('m %X %X' % (a, a + int(args[i + 1]) - 1))
open(S + '/md.txt', 'w').write('\n'.join(cmds) + '\nquit\n')
out = subprocess.run([Y, 'debug', sys.argv[1], '--commands', S + '/md.txt', '--console'],
                     stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60).stdout
for line in out.splitlines():
    if re.match(r'^[0-9A-F]{4} ', line):
        print(line)

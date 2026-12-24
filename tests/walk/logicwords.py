"""Prints a room logic's parser checks, exits and messages with the words spelled out.

python logicwords.py ROOM [ROOM...]   (reads AgiPlayer/sq1extract)
"""
import json
import re
import sys

BASE = 'D:/Projects/Retro/TVC/agi/AgiPlayer/sq1extract/'
words = {int(k): v[0] for k, v in json.load(open(BASE + 'words.json', encoding='utf-8')).items()}


def word(m):
    n = int(m.group(1))
    return words.get(n, 'w%d' % n) if n != 1 else 'anyword'


for room in sys.argv[1:]:
    print('==== logic', room)
    text = open(BASE + 'logic/%s_logic.txt' % room, encoding='utf-8').read().splitlines()
    msgs = {}
    try:
        for line in open(BASE + 'logic/%s_messages.txt' % room, encoding='utf-8'):
            m = re.match(r'\s*#?(\d+)[:=\s]+(.*)', line)
            if m:
                msgs[int(m.group(1))] = m.group(2)
    except FileNotFoundError:
        pass
    for i, line in enumerate(text, 1):
        if re.search(r'said\(|new\.room|ego_edge|posn\(o0|print\(|has\(|get\(|isset\(f\d+\)\s*\)\s*\{', line):
            out = re.sub(r'\bw(\d+)\b', word, line.rstrip())
            pm = re.search(r'print\(m(\d+)\)', out)
            if pm and int(pm.group(1)) in msgs:
                out += '    // ' + msgs[int(pm.group(1))][:110]
            print('%4d %s' % (i, out))

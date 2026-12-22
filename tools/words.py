"""The parser's vocabulary (WORDS.TOK) for the TVC.

Word groups are renumbered into one byte for the whole game: 0 the words
the parser ignores ("the", "a" ...), 1 anyword, 255 rol (the rest of the
line), 2.. the groups said tests anywhere in the game, in AGI order. said's
arguments in the compiled logics are these bytes (tools/logic2z80.py), and
the map is kept in gen/wordgroups.json so every build numbers alike.

A room unit carries only the words its logics and the resident logics
test, plus the ignored ones (decided 2026-12-22: a word SQ1 knows but no
loaded logic tests counts as unknown). Format, sorted by text:
    db  prefix length (characters shared with the word before)
    db  the other characters, the last one with bit 7 set
    db  group (one byte, as above)
and db $ff at the end (no word shares 255 characters).

    python tools/words.py       sizes of the lists of the build's rooms
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import agiread

ANYWORD = 1
ROL = 9999
G_ROL = 255


def read_words(game):
    """WORDS.TOK -> {word (bytes): AGI group}."""
    d = open(os.path.join(game.folder, 'WORDS.TOK'), 'rb').read()
    words = {}
    p = 52
    prev = b''
    while p < len(d) - 3:
        keep = d[p]
        p += 1
        w = bytearray(prev[:keep])
        while True:
            c = d[p]
            p += 1
            w.append((c & 0x7f) ^ 0x7f)
            if c & 0x80:
                break
        words[bytes(w)] = d[p] << 8 | d[p + 1]
        p += 2
        prev = bytes(w)
    return words


def said_groups(game):
    """logic number -> the AGI groups its said tests name."""
    import logic2z80 as L
    out = {}
    for n in game.ids('LOGIC'):
        dd = game.raw('LOGIC', n)
        ln = dd[0] | dd[1] << 8
        c = L.Compiler(n, dd[2:2 + ln], [])
        used = set()

        def walk(terms):
            for t in terms:
                if t[0] == 'or':
                    walk(t[1])
                elif t[0] == 'said':
                    used.update(t[1])
        for it in c.scan():
            if it[1] == 'if':
                walk(it[2])
        out[n] = used
    return out


def group_map(game):
    """AGI group -> byte (cached in gen/wordgroups.json)."""
    path = os.path.join(ROOT, 'gen', 'wordgroups.json')
    if os.path.exists(path):
        return {int(k): v for k, v in json.load(open(path)).items()}
    used = set()
    for g in said_groups(game).values():
        used |= g
    used -= {0, ANYWORD, ROL}
    order = sorted(used)
    assert len(order) <= 253, 'more word groups than a byte holds'
    m = {0: 0, ANYWORD: 1, ROL: G_ROL}
    for i, g in enumerate(order):
        m[g] = i + 2
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({str(k): v for k, v in sorted(m.items())}, open(path, 'w'), indent=0)
    return m


def unit_words(words, gmap, groups):
    """The words of the given AGI groups and the ignored ones, packed."""
    keep = sorted(w for w, g in words.items() if g == 0 or (g in groups and g in gmap))
    out = bytearray()
    prev = b''
    for w in keep:
        k = 0
        while k < min(len(prev), len(w), 254) and prev[k] == w[k]:
            k += 1
        rest = w[k:]
        if not rest:            # a word that is the start of the one before: cannot be (sorted)
            raise ValueError('word list: %r' % w)
        out.append(k)
        out += rest[:-1]
        out.append(rest[-1] | 0x80)
        out.append(gmap[words[w]])
        prev = w
    out.append(0xff)
    return bytes(out), len(keep)


def unit_asm(data, label='WORDS'):
    lines = ['%s:                          ; parser words (tools/words.py), %d bytes' % (label, len(data))]
    for i in range(0, len(data), 24):
        lines.append('        db      ' + ', '.join(str(b) for b in data[i:i + 24]))
    return lines


def main():
    import roomunits
    manifest = json.load(open(os.path.join(ROOT, 'manifest.json')))
    game = agiread.Game(os.path.join(ROOT, manifest['game']))
    words = read_words(game)
    gmap = group_map(game)
    said = said_groups(game)
    build = manifest['build']
    resident = set()
    for n in build['resident_logics']:
        resident |= said.get(n, set())
    rooms = roomunits.contents(game, build)
    for r, (logics, views, pics) in sorted(rooms.items()):
        groups = set(resident)
        for n in logics:
            groups |= said.get(n, set())
        data, count = unit_words(words, gmap, groups)
        print('words: room %d: %d groups, %d words, %d bytes' % (r, len(groups), count, len(data)))
    print('words: %d groups in said, %d words in all' % (len(gmap) - 3, len(words)))


if __name__ == '__main__':
    main()

"""Message packing: byte-pair encoding with one table for the whole game.

Codes 0..127 are characters (SQ1's text is 7-bit), 128..255 stand for a
pair of codes (each may be a pair again). The table (gen/msgpairs.json,
made once from every message of the game) is 128 pairs, 256 bytes in the
engine (BPE_TABLE, 256-aligned: first, second for each code). Every
message stays a 0-terminated string of its own, so any one can be decoded
without the others (engine/message.a80). Packs SQ1's 100 KB of text to 56%.

    python tools/msgpack.py           (re)make the table, print the ratio
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(ROOT, 'gen', 'msgpairs.json')
CODES = 128


def all_messages(game):
    import logic2z80 as L
    out = []
    for n in game.ids('LOGIC'):
        d = game.raw('LOGIC', n)
        ln = d[0] | d[1] << 8
        out += [t for t in L.messages_of(d, 2 + ln) if t]
    return out


def replace_pair(seq, a, b, code):
    out, j = [], 0
    while j < len(seq):
        if j + 1 < len(seq) and seq[j] == a and seq[j + 1] == b:
            out.append(code)
            j += 2
        else:
            out.append(seq[j])
            j += 1
    return out


def train(texts):
    seqs = [list(t) for t in texts]
    for s in seqs:
        assert max(s) < 128, 'a message with an 8-bit character'
    pairs = []
    for code in range(128, 128 + CODES):
        count = collections.Counter()
        for s in seqs:
            count.update(zip(s, s[1:]))
        if not count:
            break
        (a, b), k = max(count.items(), key=lambda kv: (kv[1], -kv[0][0], -kv[0][1]))
        if k < 2:
            break
        pairs.append((a, b))
        seqs = [replace_pair(s, a, b, code) for s in seqs]
    return pairs


def table(game=None):
    """The pairs, made from the game's messages the first time."""
    if os.path.exists(TABLE):
        return [tuple(p) for p in json.load(open(TABLE))]
    if game is None:
        manifest = json.load(open(os.path.join(ROOT, 'manifest.json')))
        game = agiread.Game(os.path.join(ROOT, manifest['game']))
    pairs = train(all_messages(game))
    os.makedirs(os.path.dirname(TABLE), exist_ok=True)
    json.dump(pairs, open(TABLE, 'w'))
    return pairs


def encode(text, pairs):
    seq = list(text)
    for i, (a, b) in enumerate(pairs):
        seq = replace_pair(seq, a, b, 128 + i)
    return bytes(seq)


def decode(data, pairs):
    out = []

    def put(c):
        if c < 128:
            out.append(c)
        else:
            a, b = pairs[c - 128]
            put(a)
            put(b)
    for c in data:
        put(c)
    return bytes(out)


def table_asm(pairs):
    """BPE_TABLE (the caller aligns it to 256)."""
    flat = [x for p in pairs for x in p] + [0] * (2 * (CODES - len(pairs)))
    lines = ['BPE_TABLE:                      ; per code 128..255: first, second (tools/msgpack.py)']
    for k in range(0, len(flat), 16):
        lines.append('        db      ' + ', '.join('$%02x' % b for b in flat[k:k + 16]))
    return lines


def main():
    if os.path.exists(TABLE):
        os.remove(TABLE)
    manifest = json.load(open(os.path.join(ROOT, 'manifest.json')))
    game = agiread.Game(os.path.join(ROOT, manifest['game']))
    texts = all_messages(game)
    pairs = table(game)
    raw = sum(len(t) + 1 for t in texts)
    packed = sum(len(encode(t, pairs)) + 1 for t in texts)
    for t in texts[:50]:
        assert decode(encode(t, pairs), pairs) == t
    print('msgpack: %d pairs, %d messages %d -> %d bytes (%.0f%%)' % (len(pairs), len(texts), raw, packed,
                                                                     100.0 * packed / raw))


if __name__ == '__main__':
    main()

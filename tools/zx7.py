"""ZX7 compressor / decompressor (Einar Saukas' ZX7 format), optimal parse.

Output is unpacked by dzx7_turbo / dzx7_standard (engine/zx7.a80).

    python zx7.py input.bin [output.zx7]     compress a file
    import zx7; zx7.compress(data); zx7.decompress(data)

Parse: for every position p the longest match with a short offset
(1..128, 8 offset bits) and with a long one (129..2176, 12 bits) is found
(numpy, one pass per offset). Any shorter length is available with the same
offset, so a shortest-path over positions gives the optimal stream.
"""
import sys
import numpy as np

MAX_OFFSET = 2176
SHORT_OFFSET = 128


def _gamma_bits(value):
    bits = 1
    while value > 1:
        bits += 2
        value >>= 1
    return bits


def _longest_matches(d):
    n = len(d)
    m_short = np.zeros(n, np.int32)
    o_short = np.zeros(n, np.int32)
    m_long = np.zeros(n, np.int32)
    o_long = np.zeros(n, np.int32)
    for o in range(1, min(MAX_OFFSET, n - 1) + 1):
        eq = d[o:] == d[:-o]                    # eq[k]: byte k+o equals byte k
        m = len(eq)
        k = np.arange(m)
        nxt_false = np.minimum.accumulate(np.where(eq, m, k)[::-1])[::-1]
        run = nxt_false - k                     # match length starting at p = k+o
        if o <= SHORT_OFFSET:
            dst_m, dst_o = m_short[o:], o_short[o:]
        else:
            dst_m, dst_o = m_long[o:], o_long[o:]
        better = run > dst_m
        dst_m[better] = run[better]
        dst_o[better] = o
    return m_short, o_short, m_long, o_long


def _parse(data):
    n = len(data)
    d = np.frombuffer(data, np.uint8)
    m_s, o_s, m_l, o_l = _longest_matches(d)
    gamma = np.array([0] + [_gamma_bits(v) for v in range(1, n + 1)], np.int64)
    big = 1 << 50
    cost = np.full(n + 1, big, np.int64)
    plen = np.zeros(n + 1, np.int32)
    poff = np.zeros(n + 1, np.int32)
    cost[1] = 8                                 # first byte is stored raw
    for p in range(1, n):
        c = int(cost[p])
        if c + 9 < cost[p + 1]:
            cost[p + 1] = c + 9
            plen[p + 1] = 0
        ms, ml = int(m_s[p]), int(m_l[p])
        top = min(max(ms, ml), n - p, 65536)
        if top < 2:
            continue
        lens = np.arange(2, top + 1)
        short = lens <= ms
        cc = c + 1 + gamma[lens - 1] + np.where(short, 8, 12)
        seg = cost[p + 2:p + top + 1]
        better = np.nonzero(cc < seg)[0]
        if len(better):
            seg[better] = cc[better]
            plen[p + 2 + better] = lens[better]
            poff[p + 2 + better] = np.where(short[better], int(o_s[p]), int(o_l[p]))
    tokens = []
    i = n
    while i > 1:
        length = int(plen[i])
        if length == 0:
            tokens.append((i - 1, 0, 0))
            i -= 1
        else:
            tokens.append((i - length, length, int(poff[i])))
            i -= length
    tokens.reverse()
    return tokens


class _BitWriter:
    def __init__(self):
        self.out = bytearray()
        self.mask = 0
        self.bit_index = 0

    def byte(self, v):
        self.out.append(v & 0xFF)

    def bit(self, v):
        if self.mask == 0:
            self.mask = 128
            self.bit_index = len(self.out)
            self.out.append(0)
        if v:
            self.out[self.bit_index] |= self.mask
        self.mask >>= 1

    def gamma(self, value):
        i = 2
        while i <= value:
            self.bit(0)
            i <<= 1
        i >>= 1
        while i > 0:
            self.bit(value & i)
            i >>= 1


def compress(data):
    data = bytes(data)
    if not data:
        raise ValueError("empty input")
    w = _BitWriter()
    w.byte(data[0])
    for pos, length, offset in _parse(data):
        if length == 0:
            w.bit(0)
            w.byte(data[pos])
        else:
            w.bit(1)
            w.gamma(length - 1)
            o = offset - 1
            if o < 128:
                w.byte(o)
            else:
                o -= 128
                w.byte((o & 127) | 128)
                mask = 1024
                while mask > 127:
                    w.bit(o & mask)
                    mask >>= 1
    w.bit(1)                                    # end marker
    for _ in range(16):
        w.bit(0)
    w.bit(1)
    return bytes(w.out)


def decompress(src):
    src = bytes(src)
    out = bytearray([src[0]])
    pos = 1
    mask = 0
    cur = 0

    def bit():
        nonlocal pos, mask, cur
        if mask == 0:
            cur = src[pos]
            pos += 1
            mask = 128
        b = 1 if cur & mask else 0
        mask >>= 1
        return b

    while True:
        if bit() == 0:
            out.append(src[pos])
            pos += 1
            continue
        zeros = 0
        while bit() == 0:
            zeros += 1
        if zeros >= 16:
            return bytes(out)
        value = 1
        for _ in range(zeros):
            value = (value << 1) | bit()
        length = value + 1
        o = src[pos]
        pos += 1
        if o & 128:
            hi = 0
            for _ in range(4):                  # bits 10..7 of (offset - 129)
                hi = (hi << 1) | bit()
            o = ((hi << 7) | (o & 127)) + 128
        offset = o + 1
        for _ in range(length):
            out.append(out[-offset])


if __name__ == '__main__':
    raw = open(sys.argv[1], 'rb').read()
    packed = compress(raw)
    assert decompress(packed) == raw
    dst = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1] + '.zx7'
    open(dst, 'wb').write(packed)
    print('%s: %d -> %d bytes' % (sys.argv[1], len(raw), len(packed)))

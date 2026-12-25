"""AGI sounds -> PSG streams for an SN76489 sound card (engine/psg.a80).

The PSG format is PSGTools' (github.com/hightower70/PSGTools, VGM2PSG): a
log of the chip's port writes, one 50 Hz frame after another:
    %1cct xxxx  latch / data byte for channel c, type t (written as is)
    %01xx xxxx  data byte for the latched channel
    %0011 1nnn  end of the frame, nnn frames more (0-7)
    %0000 1xxx, %0001 xxxx, %0010 xxxx, %0011 0xxx  (8 - $37)
                the block of 4-51 bytes at dw offset (from the stream's
                start) is played here: compression
    %0000 0000  the end (AGI's sounds do not loop: no loop marker, $01)

AGI's sound resource is already written for the PCjr's SN76489: per note,
dw duration (1/60 s), the tone's data byte and latch byte, the volume
latch byte. A note's bytes go into the frame it starts in (1/60 s ticks
rounded to 50 Hz frames from the sound's start, so nothing drifts); a byte
the chip has already is left out. At the end all four voices are muted.

The tone latch is always followed by its data byte: the player corrects
the pitch for a card with another clock from that pair (the Game Card:
3.125 MHz; the data are for 3.579545 MHz).

A room's file S<nnn> (roomunits.py, its sounds only):
    dw  length of the streams' block (from the count on)
    dw  the room's views from files: their bytes (psg.a80 loads the block
        only if they all still fit below it)
    dw  the table and the largest stream: their bytes (a room whose block
        does not fit in the video RAM reads one stream at a time)
    dw  the table's bytes (1 + 3 * count + 3)
    db  count
    count * (db number, dw offset from the count)
    db  $ff, dw the block's length (the last stream's end: psg.a80 takes a
        stream's end from the entry after it)
    the streams
"""

TICKS_PER_SECOND = 60
FRAMES_PER_SECOND = 50
SUB_MIN, SUB_MAX = 4, 51


def voices(data):
    out = []
    for v in range(4):
        p = data[v * 2] | data[v * 2 + 1] << 8
        notes = []
        while p + 4 < len(data) and not (data[p] == 0xff and data[p + 1] == 0xff):
            notes.append((data[p] | data[p + 1] << 8, data[p + 2], data[p + 3], data[p + 4]))
            p += 5
        out.append(notes)
    return out


def stream(data):
    """The sound's writes, frame by frame, uncompressed."""
    writes = {}                                 # frame -> bytes
    end = 0
    for v, notes in enumerate(voices(data)):
        t = 0
        tone = vol = None
        for dur, b2, b3, b4 in notes:
            f = (t * FRAMES_PER_SECOND + TICKS_PER_SECOND // 2) // TICKS_PER_SECOND
            w = []
            if v < 3:
                nt = (0x80 | v << 5 | b3 & 0x0f, 0x40 | b2 & 0x3f)     # (PSG: a data byte is %01xx xxxx)
            else:
                nt = (0xe0 | b3 & 0x07,)
            nv = 0x90 | v << 5 | b4 & 0x0f
            if nt != tone:
                w += nt
            if nv != vol:
                w.append(nv)
            tone, vol = nt, nv
            writes.setdefault(f, []).extend(w)
            t += dur
        end = max(end, (t * FRAMES_PER_SECOND + TICKS_PER_SECOND // 2) // TICKS_PER_SECOND)
    writes.setdefault(end, []).extend([0x9f, 0xbf, 0xdf, 0xff])
    out = []
    frames = sorted(writes)
    for i, f in enumerate(frames):
        out += writes[f]
        if i + 1 < len(frames):
            gap = frames[i + 1] - f
            while gap > 0:
                n = min(gap, 8)
                out.append(0x38 + n - 1)
                gap -= n
    out.append(0)
    return bytes(out)


def compress(raw):
    """Greedy: at each place the longest earlier run of literal bytes of
    the output (a block is never inside another), 4 bytes or more."""
    out = bytearray()
    lit = []
    i = 0
    while i < len(raw):
        best_len, best_at = 0, 0
        for j in range(len(out)):
            n = 0
            while (n < SUB_MAX and i + n < len(raw) and j + n < len(out) and lit[j + n]
                   and out[j + n] == raw[i + n]):
                n += 1
            if n > best_len:
                best_len, best_at = n, j
        if best_len >= SUB_MIN:
            out.append(0x08 + best_len - SUB_MIN)
            out += best_at.to_bytes(2, 'little')
            lit += [False] * 3
            i += best_len
        else:
            out.append(raw[i])
            lit.append(True)
            i += 1
    return bytes(out)


def expand(data):
    """compress()'s inverse, as the player reads it (for the check)."""
    out = bytearray()
    p = 0
    while True:
        b = data[p]
        p += 1
        if 0x08 <= b <= 0x37:
            n = b - 0x08 + SUB_MIN
            at = data[p] | data[p + 1] << 8
            p += 2
            out += data[at:at + n]
        else:
            out.append(b)
            if b == 0:
                return bytes(out)


_cache = {}


def psg(game, n):
    if n not in _cache:
        raw = stream(game.raw('SOUND', n))
        packed = compress(raw)
        assert expand(packed) == raw, 'sound %d' % n
        _cache[n] = packed
    return _cache[n]


def room_block(game, numbers):
    """The room's sounds: count, the table, the streams (offsets from the count)."""
    numbers = sorted(numbers)
    at = 1 + 3 * len(numbers) + 3
    table = bytearray([len(numbers)])
    body = bytearray()
    for n in numbers:
        table += bytes([n]) + (at + len(body)).to_bytes(2, 'little')
        body += psg(game, n)
    table += bytes([0xff]) + (at + len(body)).to_bytes(2, 'little')
    return bytes(table + body)


def block_need(block):
    """room_block()'s table length, and that plus its largest stream."""
    count = block[0]
    at = [block[2 + 3 * i] | block[3 + 3 * i] << 8 for i in range(count + 1)]
    assert at[-1] == len(block)
    table = 1 + 3 * count + 3
    return table, table + max(b - a for a, b in zip(at, at[1:]))

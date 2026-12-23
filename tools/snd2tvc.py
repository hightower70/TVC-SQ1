"""AGI sounds -> the TVC's one tone generator (engine/sound.a80).

AGI's sound resource has four voices for the PCjr chip (three tones and
noise); its PC-speaker driver played voice 0 alone, and so does this,
except that a sound whose voice 0 is silent plays the first tone voice
that is not, and a sound with only noise plays the noise voice (the
generator's pitch changed at random every frame: a rough hiss).

A converted sound:
    db  flags               bit 0: noise
    db  n                   entries in the table
    dw  n entries           pitch (12 bits, ports $04/$05) | volume << 12
    the notes:
    db  frames              1..127: a rest of so many frames (50 Hz)
    db  $80 | frames, i     a note of so many frames, table entry i
    db  0                   the end

The PCjr's tone is 111860 Hz / divider; the TVC's 3125000 / 16 /
(4096 - pitch). Durations are in AGI ticks (1/60 s); the fractions are
carried, so a sound lasts as long as AGI's. Volume: AGI's attenuation is
2 dB a step; the TVC's 16 levels are linear.

The sounds a room's logics play go into the room's word file (W<nnn>,
roomunits.py), which the loader copies into the free video RAM:
    dw  offset of the sound block from the file start (0: none)
    the word list
    the sound block:
    db  count
    count * (db number, dw offset from the file start)
    the sounds
"""
import math

PCJR_CLOCK = 111860.0
TVC_TONE = 3125000.0 / 16
NOISE_BASE = (0xf00, 0xe00, 0xc00, 0xd00)    # PCjr noise rates: high, middle, low, voice 2's


def voices(data):
    out = []
    for c in range(4):
        p = data[2 * c] | data[2 * c + 1] << 8
        notes = []
        while p + 5 <= len(data) and not (data[p] == 0xff and data[p + 1] == 0xff):
            notes.append((data[p] | data[p + 1] << 8,
                          (data[p + 2] & 0x3f) << 4 | (data[p + 3] & 0x0f),
                          data[p + 4] & 0x0f, data[p + 3]))
            p += 5
        out.append(notes)
    return out


def tvc_volume(att):
    return max(1, min(15, int(round(15 * 10 ** (-att / 10.0)))))


def tvc_pitch(divider):
    return max(0, min(0xffe, int(round(4096 - TVC_TONE * divider / PCJR_CLOCK))))


def convert(data):
    vs = voices(data)
    audible = [sum(1 for d, div, att, _ in v if d and att != 15 and (div or c == 3))
               for c, v in enumerate(vs)]
    voice = next((c for c in range(3) if audible[c]), 3 if audible[3] else None)
    if voice is None:
        return bytes([0, 0, 0])
    noise = voice == 3
    table, stream = [], bytearray()
    acc = 0
    rest = 0
    for dur, div, att, b3 in vs[voice]:
        acc += dur * 50
        frames = acc // 60
        acc -= frames * 60
        if not frames:
            continue
        if att == 15 or (not div and not noise):
            rest += frames
            continue
        while rest:
            k = min(rest, 127)
            stream.append(k)
            rest -= k
        entry = (NOISE_BASE[b3 & 3] if noise else tvc_pitch(div)) | tvc_volume(att) << 12
        if entry not in table:
            table.append(entry)
        i = table.index(entry)
        assert i < 256
        while frames:
            k = min(frames, 127)
            stream += bytes([0x80 | k, i])
            frames -= k
    out = bytearray([1 if noise else 0, len(table)])
    for e in table:
        out += e.to_bytes(2, 'little')
    return bytes(out + stream + b'\0')


def sound_block(game, numbers, base):
    """The sound block for sounds `numbers`, placed `base` bytes into the
    file (the offsets count from the file start)."""
    numbers = [n for n in sorted(numbers) if n in game.ids('SOUND')]
    head = 1 + 3 * len(numbers)
    out = bytearray([len(numbers)])
    body = bytearray()
    for n in numbers:
        out += bytes([n]) + (base + head + len(body)).to_bytes(2, 'little')
        body += convert(game.raw('SOUND', n))
    return bytes(out + body)

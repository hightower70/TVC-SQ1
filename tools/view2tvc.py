"""Views -> TVC cel data (gen/views.a80).

Cel: db width, height, transparent colour (TVC); then per row run bytes
(colour << 4 | length 1..15), 0 ends the row; the trailing transparent run
of a row is left out. Colours are TVC IGRB values; AGI's mirrored loops are
written out flipped, so the engine never mirrors.

Byte cels (views in manifest "byte_views"): db width, height, $80 | table,
dw size of the even rows; then the rows as screen bytes for an even screen x (h rows of (w + 1) / 2
bytes), then for an odd screen x (h rows of w / 2 + 1 bytes; the first
byte's left pixel is before the cel). Pixels outside the cel and
transparent ones hold the transparent colour; BYTE_MASKS + 256 * table gives
for any byte the screen bits to keep (the pixels with that colour). The
tables are built by the engine at start from BYTE_TABLE_COLOURS.

Packed views (the game: tools/roomunits.py): see convert_packed and packed_loop.

    python tools/view2tvc.py              views listed in manifest.json "views"
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402
import zx7  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tvc_colour(ega, dark_grey):
    return dark_grey if ega == 8 else agiread.ega_to_tvc(ega)


def encode_row(row, tc):
    end = len(row)
    while end > 0 and row[end - 1] == tc:
        end -= 1
    out = bytearray()
    x = 0
    while x < end:
        c = row[x]
        n = 1
        while x + n < end and row[x + n] == c and n < 15:
            n += 1
        out.append((c << 4) | n)
        x += n
    out.append(0)
    return bytes(out)


def tvc_byte(left, right):
    v = 0
    for bit in range(4):
        v |= ((left >> bit) & 1) << (bit * 2 + 1)
        v |= ((right >> bit) & 1) << (bit * 2)
    return v


def mask_table(tc):
    out = bytearray()
    for d in range(256):
        left = sum(((d >> (b * 2 + 1)) & 1) << b for b in range(4))
        right = sum(((d >> (b * 2)) & 1) << b for b in range(4))
        out.append((0xaa if left == tc else 0) | (0x55 if right == tc else 0))
    return bytes(out)


def byte_rows(rows, w, tc, odd):
    out = bytearray()
    for row in rows:
        px = ([tc] if odd else []) + row
        if len(px) % 2:
            px.append(tc)
        for k in range(0, len(px), 2):
            out.append(tvc_byte(px[k], px[k + 1]))
    return out


def convert(game, num, dark_grey=7, byte_tables=None):
    loops = agiread.decode_view(game.raw('VIEW', num))
    # before the label: the largest save buffer a cel can need (screen bytes,
    # even, from an even byte: (w + 7) / 4 * 2, times h) and its priority
    # cache ((w + 1) * h), for the engine's save buffer pool
    save = max(((w + 7) // 4 * 2) * h for cels in loops for (w, h, tc, rows) in cels)
    cache = max((w + 1) * h for cels in loops for (w, h, tc, rows) in cels)
    lines = ['        dw      %d, %d             ; largest save buffer, priority cache' % (save, cache),
             'VIEW_%d:' % num, '        db      %d' % len(loops)]
    lines.append('        dw      ' + ', '.join('VIEW_%d_L%d' % (num, j) for j in range(len(loops))))
    size = 5 + 2 * len(loops)
    for j, cels in enumerate(loops):
        lines.append('VIEW_%d_L%d:' % (num, j))
        lines.append('        db      %d' % len(cels))
        lines.append('        dw      ' + ', '.join('VIEW_%d_L%d_C%d' % (num, j, c) for c in range(len(cels))))
        size += 1 + 2 * len(cels)
        for c, (w, h, tc, rows) in enumerate(cels):
            ttc = tvc_colour(tc, dark_grey)
            trows = [[tvc_colour(p, dark_grey) for p in row] for row in rows]
            if byte_tables is not None:
                if ttc not in byte_tables:
                    byte_tables.append(ttc)
                even = byte_rows(trows, w, ttc, False)
                data = bytearray((w, h, 0x80 | byte_tables.index(ttc), len(even) & 255, len(even) >> 8))
                data += even + byte_rows(trows, w, ttc, True)
            else:
                data = bytearray((w, h, ttc))
                for row in trows:
                    data += encode_row(row, ttc)
            lines.append('VIEW_%d_L%d_C%d:' % (num, j, c))
            for k in range(0, len(data), 16):
                lines.append('        db      ' + ', '.join('$%02x' % b for b in data[k:k + 16]))
            size += len(data)
    return lines, size


def packed_loop(loop, tables, dark_grey=7):
    """One loop, unpacked form: db cels, dw offset of each cel from the loop's
    start; each cel: db width, height, $80 | table, transparent byte (both
    pixels the transparent colour), 0; then its rows for an even screen x
    (h rows of (w + 1) / 2 bytes). The engine makes the odd-x rows when it
    needs them (ODD_CEL)."""
    cels = []
    for (w, h, tc, rows) in loop:
        ttc = tvc_colour(tc, dark_grey)
        trows = [[tvc_colour(p, dark_grey) for p in row] for row in rows]
        data = bytearray((w, h, 0x80 | tables.index(ttc), tvc_byte(ttc, ttc), 0))
        data += byte_rows(trows, w, ttc, False)
        cels.append(bytes(data))
    out = bytearray((len(cels),))
    off = 1 + 2 * len(cels)
    for c in cels:
        out += bytes((off & 255, off >> 8))
        off += len(c)
    for c in cels:
        out += c
    return bytes(out)


def mirrored_loops(data):
    """AGI view: {mirrored loop: its source loop} (loops that share cel data)."""
    out, seen = {}, {}
    for j in range(data[2]):
        lo = data[5 + 2 * j] | data[6 + 2 * j] << 8
        cels = tuple(lo + (data[lo + 1 + 2 * k] | data[lo + 2 + 2 * k] << 8) for k in range(data[lo]))
        if cels in seen:
            out[j] = seen[cels]
        else:
            seen[cels] = j
    return out


def convert_packed(game, num, tables):
    """A view of the game: before the label dw largest odd-x cel, save area,
    priority cache; VIEW_n: db loops; per loop dw packed data, dw unpacked
    size, dw its cel sizes (db cels, then width, height of each: an object
    that is not drawn needs only these); then each loop ZX7-packed
    (packed_loop). A mirrored loop shares its source loop's packed data:
    bit 15 of its unpacked size says "flip every cel after unpacking"
    (LOOP_FLIP)."""
    loops = agiread.decode_view(game.raw('VIEW', num))
    mirror = mirrored_loops(game.raw('VIEW', num))
    cels = [c for lp in loops for c in lp]
    odd = max((w // 2 + 1) * h for (w, h, tc, rows) in cels)
    save = max(((w + 7) // 4 * 2) * h for (w, h, tc, rows) in cels)
    cache = max((w + 1) * h for (w, h, tc, rows) in cels)
    lines = ['        dw      %d, %d, %d        ; largest odd-x cel, save buffer, priority cache' % (odd, save, cache),
             'VIEW_%d:' % num, '        db      %d' % len(loops)]
    body = []
    size = 7 + 6 * len(loops)
    biggest = 0
    for j, lp in enumerate(loops):
        raw = packed_loop(lp, tables)
        biggest = max(biggest, len(raw))
        if j in mirror:
            k = mirror[j]
            lines.append('        dw      VIEW_%d_P%d, %d | $8000, VIEW_%d_S%d   ; loop %d flipped'
                         % (num, k, len(raw), num, k, k))
            continue
        z = zx7.compress(raw)
        lines.append('        dw      VIEW_%d_P%d, %d, VIEW_%d_S%d' % (num, j, len(raw), num, j))
        body.append('VIEW_%d_S%d:' % (num, j))
        body.append('        db      %d, ' % len(lp) + ', '.join('%d, %d' % (w, h) for (w, h, tc, rows) in lp))
        size += 1 + 2 * len(lp)
        body.append('VIEW_%d_P%d:                     ; %d -> %d bytes' % (num, j, len(raw), len(z)))
        for k in range(0, len(z), 16):
            body.append('        db      ' + ', '.join('$%02x' % b for b in z[k:k + 16]))
        size += len(z)
    return lines + body, size, biggest


def game_tables(game):
    """The transparent colours of every view of the game, in order of first use."""
    tables = []
    for v in game.ids('VIEW'):
        for lp in agiread.decode_view(game.raw('VIEW', v)):
            for (w, h, tc, rows) in lp:
                t = tvc_colour(tc, 7)
                if t not in tables:
                    tables.append(t)
    return tables


def main():
    manifest = json.load(open(os.path.join(ROOT, 'manifest.json')))
    game = agiread.Game(os.path.join(ROOT, manifest['game']))
    out = ['; generated by tools/view2tvc.py - do not edit']
    total = 0
    tables = []
    byte_views = manifest.get('byte_views', [])
    for num in manifest['views']:
        lines, size = convert(game, num, byte_tables=tables if num in byte_views else None)
        out += lines + ['']
        total += size
    out += ['BYTE_TABLES     equ     %d              ; mask tables, built at start (BYTE_MASKS_INIT)' % len(tables),
            'BYTE_TABLE_COLOURS:             ; their transparent colours']
    if tables:
        out.append('        db      ' + ', '.join(str(t) for t in tables))
    with open(os.path.join(ROOT, 'gen', 'views.a80'), 'w') as f:
        f.write('\n'.join(out) + '\n')
    print('view2tvc: %d views, %d bytes' % (len(manifest['views']), total))


if __name__ == '__main__':
    main()

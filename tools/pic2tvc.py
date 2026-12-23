"""Pictures -> TVC data.

For each picture: the 160x168 AGI render is cut to 128 columns by the room's
column map (manifest.json), turned into TVC 16-colour bytes (64 bytes a
line, 168 lines = 10752 bytes, the play field of the screen) and packed with
ZX7. The priority/control screen is stored as row RLE over the full 160
columns (the game logic works in AGI coordinates).

    python tools/pic2tvc.py                    build gen/pics.a80 + gen/pic_*.zx7
    python tools/pic2tvc.py --preview DIR      also write PNG previews (what the TVC shows)
    python tools/pic2tvc.py --stats            sizes of every picture

Column map (manifest "pictures" / "default"):
    {"offset": 16}                 AGI columns 16..143
    {"offset": 0} / {"offset": 32}
    {"cut": [[a, b], ...], "offset": n}  drop AGI columns a..b-1, then take 128 from n
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402
import zx7      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCREEN_W = 128


def column_map(spec):
    """List of 128 AGI x coordinates shown on screen columns 0..127."""
    cols = list(range(agiread.WIDTH))
    for a, b in spec.get('cut', []):
        cols = [c for c in cols if not (a <= c < b)]
    off = spec.get('offset', 16)
    cols = cols[off:off + SCREEN_W]
    if len(cols) != SCREEN_W:
        raise ValueError('column map %r gives %d columns' % (spec, len(cols)))
    return cols


def tvc_pixel(ega, x, y):
    """EGA colour of an AGI pixel -> TVC colour; dark grey (8) has no TVC
    colour and becomes a black / grey checker."""
    if ega == 8:
        return 7 if (x + y) & 1 else 0
    return agiread.ega_to_tvc(ega)


def tvc_byte(left, right):
    """Two TVC colours -> one 16-colour mode byte: P0I P1I P0G P1G P0R P1R P0B P1B."""
    v = 0
    for bit in range(4):
        v |= ((left >> bit) & 1) << (bit * 2 + 1)
        v |= ((right >> bit) & 1) << (bit * 2)
    return v


def visual_bytes(vis, cols):
    out = bytearray()
    for y in range(agiread.HEIGHT):
        row = vis[y]
        for sx in range(0, SCREEN_W, 2):
            out.append(tvc_byte(tvc_pixel(row[cols[sx]], sx, y),
                                tvc_pixel(row[cols[sx + 1]], sx + 1, y)))
    return bytes(out)


BLOCK_W = 16


def priority_rle(pri):
    """Row RLE of the priority/control screen over 160 columns.

    Value byte: low nibble = priority to draw with (control pixels 0-3 get
    the first priority >= 4 below them, as AGI looks it up), high nibble =
    control code + 1 (0: none, 1: blocked, 2: conditional, 3: water,
    4: signal). Layout: block map (168 rows * 10 blocks of 16 columns:
    lowest priority << 4 | highest), 168 row offsets (from the start of the
    data), row data: (length, value) pairs."""
    h, w = agiread.HEIGHT, agiread.WIDTH
    eff = [[0] * w for _ in range(h)]
    for x in range(w):
        below = 15
        for y in range(h - 1, -1, -1):
            p = pri[y][x]
            if p >= 4:
                below = p
                eff[y][x] = p
            else:
                eff[y][x] = below
    rows = []
    for y in range(h):
        vals = [(eff[y][x] | (((pri[y][x] + 1) << 4) if pri[y][x] < 4 else 0)) for x in range(w)]
        data = bytearray()
        x = 0
        while x < w:
            v = vals[x]
            n = 1
            while x + n < w and vals[x + n] == v:
                n += 1
            data += bytes((n, v))
            x += n
        rows.append(bytes(data))
    # block map: per row and 16 columns, lowest priority << 4 | highest
    blocks = bytearray()
    for y in range(h):
        for k in range(0, w, BLOCK_W):
            span = eff[y][k:k + BLOCK_W]
            blocks.append((min(span) << 4) | max(span))
    table = bytearray()
    pos = len(blocks) + 2 * h
    for r in rows:
        table += pos.to_bytes(2, 'little')
        pos += len(r)
    return bytes(blocks) + bytes(table) + b''.join(rows)


def priority_band(y):
    """AGI's priority of a line: 4 above line 48, then 5..14 every 12 lines."""
    return 4 if y < 48 else 5 + (y - 48) // 12


def add_to_pic(pri, cel, x, y, p, margin):
    """add.to.pic on the raw priority screen, as AGI 2 does it (ScummVM's
    addToPic): an opaque cel pixel writes priority p (0: from y) where
    the screen holds 3..p (control lines 0-2 stay); then, for margin
    0-3, the outline of a box of that control value at the cel's base,
    as tall as the rows above y in y's priority band (at most the cel).
    engine/addpic.a80 does the same on the row RLE."""
    w, h, tc, rows = cel
    if p == 0:
        p = priority_band(y)
    top = y - h + 1
    w = min(w, agiread.WIDTH - x)
    for i, row in enumerate(rows):
        yy = top + i
        if not 0 <= yy < agiread.HEIGHT:
            continue
        for j in range(min(len(row), w)):
            if row[j] != tc and 2 < pri[yy][x + j] <= p:
                pri[yy][x + j] = p
    if margin > 3:
        return
    band, bh, cy = priority_band(y), 0, y
    while True:
        bh += 1
        if cy <= 0:
            break
        cy -= 1
        if priority_band(cy) != band:
            break
    bh = min(bh, h)
    btop = y - bh + 1
    for yy in range(btop, y + 1):
        xs = range(x, x + w) if yy in (y, btop) else (x, x + w - 1)
        for xx in xs:
            pri[yy][xx] = margin


def tvc_rgb(c):
    """Approximate RGB of a TVC colour for previews."""
    i, g, r, b = (c >> 3) & 1, (c >> 2) & 1, (c >> 1) & 1, c & 1
    lvl = 255 if i else 170
    return (r * lvl, g * lvl, b * lvl)


def preview(vis, cols, path):
    from PIL import Image
    im = Image.new('RGB', (SCREEN_W, agiread.HEIGHT))
    im.putdata([tvc_rgb(tvc_pixel(vis[y][cols[x]], x, y))
                for y in range(agiread.HEIGHT) for x in range(SCREEN_W)])
    im.resize((SCREEN_W * 4, agiread.HEIGHT * 2), Image.NEAREST).save(path)


def ego_start(pri, cols, horizon, w=7, h=33):
    """A free place for the ego in AGI coordinates: baseline without control
    pixels, the whole cel on screen, below the horizon."""
    xs = [cols[64 - w // 2]] + [cols[i] for i in range(8, SCREEN_W - w - 8, 4)]
    for x in xs:
        if x + w - 1 not in cols:
            continue
        for y in range(agiread.HEIGHT - 2, max(horizon, h - 1), -1):
            if all(4 <= pri[y][x + i] < 15 for i in range(w)):
                return x, y
    return cols[64 - w // 2], agiread.HEIGHT - 2


def load_manifest():
    with open(os.path.join(ROOT, 'manifest.json')) as f:
        return json.load(f)


def picture_spec(manifest, num):
    spec = dict(manifest['default'])
    spec.update(manifest.get('pictures', {}).get(str(num), {}))
    return spec


def main():
    args = sys.argv[1:]
    manifest = load_manifest()
    game = agiread.Game(os.path.join(ROOT, manifest['game']))
    prev_dir = args[args.index('--preview') + 1] if '--preview' in args else None
    if prev_dir:
        os.makedirs(prev_dir, exist_ok=True)
    gen = os.path.join(ROOT, 'gen')
    os.makedirs(gen, exist_ok=True)
    stats = '--stats' in args
    build = False                               # the game's pictures: tools/roomunits.py
    wanted = manifest['demo_pictures']
    out_dir = gen
    nums = game.ids('PIC') if (stats or prev_dir) else wanted
    built = []
    for n in nums:
        vis, pri = agiread.render_picture(game.raw('PIC', n))
        spec = picture_spec(manifest, n)
        cols = column_map(spec)
        packed = zx7.compress(visual_bytes(vis, cols))
        prle = priority_rle(pri)
        if prev_dir:
            preview(vis, cols, os.path.join(prev_dir, 'pic_%03d.png' % n))
        if stats:
            print('pic %3d  visual %5d  priority %5d  %s' % (n, len(packed), len(prle), spec))
        if n in wanted:
            ppacked = zx7.compress(prle)
            with open(os.path.join(gen, 'pic_%03d.zx7' % n), 'wb') as f:
                f.write(packed)
            with open(os.path.join(gen, 'pri_%03d.zx7' % n), 'wb') as f:
                f.write(ppacked)
            ego = ego_start(pri, cols, spec.get('horizon', manifest.get('horizon', 36)))
            built.append((n, spec, len(packed), len(ppacked), len(prle), ego))
    if not stats:
        with open(os.path.join(out_dir, 'pics.a80'), 'w') as f:
            f.write('; generated by tools/pic2tvc.py - do not edit\n')
            f.write('PIC_COUNT equ %d\n' % len(built))
            f.write('PIC_ENTRY equ 8   ; dw visual, dw priority, db number, offset, ego x, ego y\n')
            f.write('PRI_MAX equ %d    ; largest unpacked priority data\n\n' % max(b[4] for b in built))
            f.write('PIC_TABLE:\n')
            for n, spec, size, psize, praw, ego in built:
                f.write('        dw      PIC_%03d, PRI_%03d\n' % (n, n))
                f.write('        db      %d, %d, %d, %d\n' % (n, spec.get('offset', 16), ego[0], ego[1]))
            # test objects per picture (manifest "demo_objects"): animated in place
            objs = {} if build else manifest.get('demo_objects', {})
            f.write('\nPIC_OBJECTS:                    ; per picture: count, then dw view, db x, y, priority, loop\n')
            for n, spec, size, psize, praw, ego in built:
                f.write('        dw      OBJS_%03d\n' % n)
            for n, spec, size, psize, praw, ego in built:
                lst = objs.get(str(n), [])
                f.write('OBJS_%03d:\n        db      %d\n' % (n, len(lst)))
                for o in lst:
                    f.write('        dw      VIEW_%d\n        db      %d, %d, %d, %d\n'
                            % (o['view'], o['x'], o['y'], o.get('priority', 0), o.get('loop', 0)))
            f.write('\nPIC_LABELS:\n')
            for n, spec, size, psize, praw, ego in built:
                label = ('cut ' if spec.get('cut') else '') + 'offset %d' % spec.get('offset', 16)
                f.write('        db      "%-10s", 0\n' % label[:10])
            f.write('\n')
            for n, spec, size, psize, praw, ego in built:
                f.write('PIC_%03d: incbin "pic_%03d.zx7"   ; %d bytes\n' % (n, n, size))
                f.write('PRI_%03d: incbin "pri_%03d.zx7"   ; %d bytes (%d unpacked)\n' % (n, n, psize, praw))
        print('pic2tvc: %d pictures, %d + %d bytes packed' % (len(built), sum(b[2] for b in built), sum(b[3] for b in built)))


if __name__ == '__main__':
    main()

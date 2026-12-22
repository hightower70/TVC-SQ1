"""Checks the sprite engine: composes the picture and the objects as AGI
would (priority per pixel, far objects first) and compares with a dump of
the play field from the TVC.

    python tools/spritecheck.py play.bin objects.bin PICTURE [tvcagi.sym]
    python tools/spritecheck.py --game play.bin objects.bin PICTURE
    python tools/spritecheck.py --game --hide rows.bin play.bin objects.bin PICTURE

--game: the game's objects (64 bytes, the AGI view number at offset 32;
hidden objects, OF_HIDE, and objects without a loop, O_LOOPP = 0, are
not drawn). --hide: ROW_HIDEC (48 bytes, one a CRTC row): the play lines
of rows a text band hides are not compared.

play.bin: 168 * 64 bytes from VRAM line 12; objects.bin: OBJ_TABLE (32 bytes
an object, the layout of engine/sprite.a80); PICTURE: AGI picture number;
the symbol file names the views (VIEW_n labels; default tvcagi.sym).
Prints the differing bytes (line, byte) and exits 1 if there are any."""
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402
import pic2tvc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OBJ_SIZE = 32


def priority_of_y(y):
    return 4 if y < 48 else 5 + (y - 48) // 12


def main():
    global OBJ_SIZE
    hide = bytes(48)
    if '--hide' in sys.argv:
        i = sys.argv.index('--hide')
        hide = open(sys.argv[i + 1], 'rb').read()
        del sys.argv[i:i + 2]
    game_mode = '--game' in sys.argv
    if game_mode:
        sys.argv.remove('--game')
        OBJ_SIZE = 64
    play = open(sys.argv[1], 'rb').read()
    view_at = {}
    if not game_mode:
        symfile = sys.argv[4] if len(sys.argv) > 4 else os.path.join(ROOT, 'tvcagi.sym')
        for line in open(symfile):
            m = re.match(r'VIEW_(\d+): EQU 0x([0-9A-F]+)', line)
            if m:
                view_at[int(m.group(2), 16)] = int(m.group(1))
    objs = open(sys.argv[2], 'rb').read()
    pic = int(sys.argv[3])
    manifest = pic2tvc.load_manifest()
    game = agiread.Game(os.path.join(ROOT, manifest['game']))
    vis, pri = agiread.render_picture(game.raw('PIC', pic))
    spec = pic2tvc.picture_spec(manifest, pic)
    cols = pic2tvc.column_map(spec)
    off = spec.get('offset', 16)
    # effective priority as the engine's table has it
    eff = [[0] * 160 for _ in range(168)]
    for x in range(160):
        below = 15
        for y in range(167, -1, -1):
            if pri[y][x] >= 4:
                below = pri[y][x]
            eff[y][x] = below
    screen = [[pic2tvc.tvc_pixel(vis[y][cols[sx]], sx, y) for sx in range(128)] for y in range(168)]
    views = {}
    lst = []
    for i in range(len(objs) // OBJ_SIZE):
        o = objs[i * OBJ_SIZE:(i + 1) * OBJ_SIZE]
        if not (o[0] & 1):
            continue
        if game_mode and (o[0] & 0x40 or not (o[30] | o[31])):
            continue
        lst.append((o[2], i, o))
    lst.sort()
    for y0, i, o in lst:
        x, y, loop, cel, opri = o[1], o[2], o[5], o[6], o[7]
        vnum = o[32] if game_mode else view_at[o[3] | (o[4] << 8)]
        if vnum not in views:
            views[vnum] = agiread.decode_view(game.raw('VIEW', vnum))
        w, h, tc, rows = views[vnum][loop][cel]
        p = opri or priority_of_y(y)
        print('object %d: x %d y %d loop %d cel %d priority %d' % (i, x, y, loop, cel, p))
        for r in range(h):
            line = y - h + 1 + r
            for c in range(w):
                col = rows[r][c]
                if col == tc or eff[line][x + c] > p:
                    continue
                sx = x + c - off
                if 0 <= sx < 128:
                    screen[line][sx] = 7 if col == 8 else agiread.ega_to_tvc(col)
    bad = 0
    hidden = 0
    for line in range(168):
        if hide[3 + line // 4]:
            hidden += 1
            continue
        for b in range(64):
            want = pic2tvc.tvc_byte(screen[line][2 * b], screen[line][2 * b + 1])
            got = play[line * 64 + b]
            if want != got:
                if bad < 20:
                    print('line %3d byte %2d: want %02x got %02x' % (line, b, want, got))
                bad += 1
    print('%d bytes differ' % bad + (' (%d lines under text bands not compared)' % hidden if hidden else ''))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()

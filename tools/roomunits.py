"""Room units of the game (manifest "build": "rooms", "resident_logics").

For each room: the logics it calls that are not resident (its call tree),
the views they load or set plus ego's view 0, and the room's picture. Writes

  gen/build/room_NNN.a80    the unit: module RNNN, output RNNN.BIN
  gen/build/rooms.a80       includes them all (agi.a80 includes it)
  gen/build/viewtables.a80  mask table colours of all views (resident)
  gen/build/pic_NNN.zx7, pri_NNN.zx7
  wNNN.bin (gen/build)      the room's word list and sounds (loader.a80 copies
                            them into the video RAM)

A unit file is a plain binary file: dw the length of the rest, dw length and
the words and sounds, dw length and the U3 part (assembled for ROOM_U3: the
pictures, then the messages and shared views that fit), then dw load
address and the unit (header: see engine/loader.a80). The unit is
assembled right after its room's priority data (PRI_BUF + the largest
unpacked priority data of its pictures), so every room has its own address.

    python tools/roomunits.py
    python tools/roomunits.py --list      only print what each room holds
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402
import agi2psg as PSG  # noqa: E402
import logic2z80 as L  # noqa: E402
import pic2tvc as P  # noqa: E402
import view2tvc as V  # noqa: E402
import snd2tvc as SND  # noqa: E402
import words as W  # noqa: E402
import zx7  # noqa: E402

# The loop heap is a cache (emptied and filled again when a loop does not
# fit): it must hold the largest loop and what the other objects show
# meanwhile.
HEAP_OTHERS = 1536

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EGO_VIEW = 0
REGION_ROOMS = 3        # a logic in this many rooms or more: the views only it uses are files
DISK_SLACK = 256        # loaded views leave the room's largest loop and this much to the heap
OVL_NEED = 1536         # ... and at least this much: the overlay AGIUI runs there (engine/overlay.a80)
ADD_NEED = 1536         # with add.to.pic: the overlay AGIPIC after the loop it draws (engine/addpic.a80)
U3_STORE = 0xea00 - 0xc800      # agi.a80: PIC_STORE .. PRI_SPAN, logic 0's messages first
EXTRA_SLACK = 512       # messages and views taken in leave the heap this much past LOOP_NEED


def write_bin(path, data):
    """A game file: dw the length of the rest, then data (the engine reads
    the length with two character reads, the rest with block reads:
    engine/loader.a80, FILE_OPEN)."""
    with open(path, 'wb') as f:
        f.write(len(data).to_bytes(2, 'little') + data)


def msg_data(n):
    """Logic n's packed messages (its M file, tools/logic2z80.py), or b''."""
    path = os.path.join(ROOT, 'M%03d.BIN' % n)
    if not os.path.exists(path):
        return b''
    return open(path, 'rb').read()[2:]


def play_views(game, n):
    """The views logic n loads outside its isset(f5) blocks (f5: the room's
    first cycle): loaded during play, not at the room change."""
    d = game.raw('LOGIC', n)
    ln = d[0] | d[1] << 8
    items = L.Compiler(n, d[2:2 + ln], L.messages_of(d, 2 + ln)).scan()
    entry = []
    for it in items:
        if it[1] == 'if' and len(it[2]) == 1 and it[2][0][0] == 'isset' and list(it[2][0][1]) == [5] \
                and not it[2][0][2]:
            entry.append((it[0], it[3]))
    out = set()
    for it in items:
        if it[1] == 'act' and it[2] == 'load.view' and not any(a <= it[0] < b for a, b in entry):
            out.add(it[3][0])
    return out


def msg_size(n):
    return len(msg_data(n))


def logic_refs(game):
    """Per logic: the logics it calls, the views it loads or sets (constants),
    the pictures it loads or draws other than the room's own (v0): through a
    variable, the number last given to it before (SQ1: assignn(64, 42) then
    load.pic(64) or draw.pic(64))"""
    refs = {}
    for n in game.ids('LOGIC'):
        d = game.raw('LOGIC', n)
        ln = d[0] | d[1] << 8
        c = L.Compiler(n, d[2:2 + ln], L.messages_of(d, 2 + ln))
        calls, views, pics, last = set(), set(), set(), {}
        for it in c.scan():
            if it[1] != 'act':
                continue
            name, args = it[2], it[3]
            if name == 'assignn':
                last[args[0]] = args[1]
            elif name in ('load.pic', 'draw.pic', 'overlay.pic') and args[0] != 0:
                if args[0] in last:
                    pics.add(last[args[0]])
                else:
                    print('roomunits: logic %d: %s(v%d) without a number before' % (n, name, args[0]))
            elif name == 'call':
                calls.add(args[0])
            elif name == 'load.view':
                views.add(args[0])
            elif name == 'set.view':
                views.add(args[1])
                if args[0] == 0:
                    EGO_VIEWS.add(args[1])
        refs[n] = (calls, views, pics)
    return refs


EGO_VIEWS = {EGO_VIEW}  # views a logic gives ego (logic_refs fills it): ego keeps its
                        # view through new.room, into rooms whose units lack it


ADD_SLACK = 32          # room for the priority data's growth: past what the room's add.to.pic calls need
ADD_VAR_SLACK = 512     # ... and this much when one takes its arguments from variables


def show_obj_files(game, tables):
    """show.obj (engine/pic.a80): for each view with a description, file
    O<nnn>: dw length, the description (0-terminated), then loop 0's cel 0
    as a loop of one cel (db 1, dw its offset from there, the byte cel)."""
    count = 0
    for v in game.ids('VIEW'):
        d = game.raw('VIEW', v)
        at = d[3] | d[4] << 8
        text = d[at:d.index(0, at)] if at else b''
        if not text:
            continue
        cel = agiread.decode_view(d)[0][0]
        data = text + b'\0' + V.packed_loop([cel], tables)
        w, h = cel[0], cel[1]
        assert len(data) + (w // 2 + 1) * h + ((w + 3) // 4 * 2 + 2) * h <= 3072, v   # the save pool
        write_bin(os.path.join(ROOT, 'O%03d.BIN' % v), data)
        count += 1
    return count


sounds = {}     # per logic: the sounds it plays (logic_adds fills it)


def logic_adds(game):
    """Per logic: its add.to.pic calls (argument tuples), whether it has an add.to.pic.v."""
    adds = {}
    for n in game.ids('LOGIC'):
        snds = set()
        d = game.raw('LOGIC', n)
        ln = d[0] | d[1] << 8
        c = L.Compiler(n, d[2:2 + ln], L.messages_of(d, 2 + ln))
        consts, var = [], False
        for it in c.scan():
            if it[1] == 'act' and it[2] == 'add.to.pic':
                consts.append(tuple(it[3]))
            elif it[1] == 'act' and it[2] == 'add.to.pic.v':
                var = True
            elif it[1] == 'act' and it[2] == 'sound':
                snds.add(it[3][0])
        adds[n] = (consts, var)
        sounds[n] = snds
    return adds


def priority_room(game, pri, adds, cels):
    """Size of a picture's priority data after every add.to.pic of adds."""
    pri = [list(r) for r in pri]
    for view, loop, cel, x, y, p, margin in adds:
        if view not in cels:
            cels[view] = agiread.decode_view(game.raw('VIEW', view))
        loops = cels[view]
        if loop < len(loops) and cel < len(loops[loop]):
            P.add_to_pic(pri, loops[loop][cel], x, y, p, margin)
    return len(P.priority_rle(pri))


def contents(game, build, refs=None):
    """room -> (logics, views, pictures)."""
    refs = refs or logic_refs(game)
    resident = set(build['resident_logics'])
    have_views = set(game.ids('VIEW'))
    have_pics = set(game.ids('PIC'))
    rooms = {}
    for r in build['rooms']:
        tree, todo = set(), [r]
        while todo:
            n = todo.pop()
            if n in tree or n in resident or n not in refs:
                continue
            tree.add(n)
            todo += sorted(refs[n][0])
        views, pics = {EGO_VIEW}, {r}
        for n in tree:
            views |= refs[n][1]
            pics |= refs[n][2]
        rooms[r] = (sorted(tree), sorted(v for v in views if v in have_views),
                    sorted(p for p in pics if p in have_pics))
    return rooms


def disk_views(game, build, rooms, refs):
    """room -> the views it loads from files at run time (engine: VIEW_LOAD):
    those only logics shared by REGION_ROOMS rooms or more use (counted over
    every room of the game). SQ1's wandering aliens (logic 119) choose among
    many views by room and at random: one visit needs a few of them.
    build["disk_views"] {"room": [views]} adds views of a room's own."""
    every = dict(build)
    every['rooms'] = [n for n in game.ids('LOGIC') if 1 <= n < 100 and n not in build['resident_logics']]
    uses = {}
    for logics, views, pics in contents(game, every, refs).values():
        for n in logics:
            uses[n] = uses.get(n, 0) + 1
    out = {}
    for r, (logics, views, pics) in rooms.items():
        own = {EGO_VIEW}
        for n in logics:
            if uses.get(n, 0) < REGION_ROOMS:
                own |= refs[n][1]
        forced = set(build.get('disk_views', {}).get(str(r), []))     # (manifest: a room's choice)
        out[r] = sorted(v for v in views if v not in own or v in forced)
    return out


def build_logics(game, build):
    """Every logic the build compiles: the resident ones and those of the rooms."""
    nums = set(build['resident_logics'])
    for logics, views, pics in contents(game, build).values():
        nums |= set(logics)
    return sorted(nums)


def main():
    manifest = json.load(open(os.path.join(ROOT, 'manifest.json')))
    build = manifest['build']
    game = agiread.Game(os.path.join(ROOT, manifest['game']))
    rooms = contents(game, build)
    if '--list' in sys.argv:
        for r, (logics, views, pics) in rooms.items():
            print('room %d: logics %s views %s pictures %s' % (r, logics, views, pics))
        return
    out_dir = os.path.join(ROOT, 'gen', 'build')
    os.makedirs(out_dir, exist_ok=True)
    tables = V.game_tables(game)
    V.SPLIT_VIEWS = set(build.get('split_views', []))
    V.FOUR_COLOUR = {int(v): {int(c): q for c, q in m.items()} for v, m in build.get('four_colour_views', {}).items()}
    four = sorted(V.FOUR_COLOUR) or [255]
    assert four == list(range(four[0], four[-1] + 1)), 'the 4-colour views: one run of numbers (SET_VIEW)'
    assert len(tables) <= 3, tables
    print('roomunits: %d show.obj files' % show_obj_files(game, tables))
    with open(os.path.join(out_dir, 'viewtables.a80'), 'w') as f:
        f.write('; generated by tools/roomunits.py - do not edit\n')
        f.write('BYTE_TABLES     equ     %d              ; mask tables, built at start (BYTE_MASKS_INIT)\n' % len(tables))
        f.write('BYTE_TABLE_COLOURS:             ; their transparent colours (all views of the game)\n')
        f.write('        db      ' + ', '.join(str(t) for t in tables) + '\n')
        f.write('VIEW4_FIRST     equ     %d              ; 4-colour views (set.view opens their bands: VIEW4_ON)\n' % four[0])
        f.write('VIEW4_LAST      equ     %d\n' % four[-1])
        f.write('VIEW4_ROWS      equ     %d              ; display rows 1..this\n' % build.get('four_colour_rows', 1))
    vocab = W.read_words(game)
    gmap = W.group_map(game)
    said = W.said_groups(game)
    resident_said = set()
    for n in build['resident_logics']:
        resident_said |= said.get(n, set())
    pic_done = {}
    includes = []
    on_disk = disk_views(game, build, rooms, logic_refs(game))
    files_done = {}
    ladds = logic_adds(game)
    pri_raw = {}
    cels = {}
    play_done = {}
    skip_pics = {int(k): set(v) for k, v in build.get('skip_pictures', {}).items()}
    l0 = msg_size(0)
    global U3_ROOM
    U3_ROOM = U3_STORE - l0
    for r, (logics, views, pics) in rooms.items():
        disk = on_disk[r]
        views = [v for v in views if v not in disk]
        carried = sorted(v for v in EGO_VIEWS if v not in views and v not in disk
                         and v in game.ids('VIEW'))     # ego may come in with these: files too
        disk_loop = 0
        for v in disk + carried:
            if v not in files_done:
                data, big = V.packed_view_file(game, v, tables)
                write_bin(os.path.join(ROOT, 'V%03d.BIN' % v), data[2:])    # (data: dw length first)
                files_done[v] = (len(data), big)
            disk_loop = max(disk_loop, files_done[v][1])
        name = 'R%03d' % r
        pics = [p for p in pics if p not in skip_pics.get(r, ())]      # (drawn over before shown)
        lines = ['; generated by tools/roomunits.py - room %d: logics %s, views %s, pictures %s - do not edit'
                 % (r, logics, views, pics),
                 '        module  %s' % name,
                 '        output  "%s.BIN"' % name,
                 'FILE_LEN        equ     2 + WORDS_LEN + 2 + U3_LEN + 2 + UNIT_END - UNIT',
                 '        dw      FILE_LEN                ; the length of the rest (loader.a80: FILE_OPEN)',
                 '        dw      WORDS_LEN               ; words and sounds first (loader.a80: into the video RAM)',
                 '        incbin  "w%03d.bin"' % r]
        pri_max = 0
        pic_lines = []
        pri_lines = []
        pic_offset = {}
        u3_used = 0
        own = manifest.get('room_pictures', {}).get(str(r), {})     # this room's own crop of a picture
        for p in pics:
            key = (p, r) if str(p) in own else p
            tag = '%03d_r%03d' % key if str(p) in own else '%03d' % p
            if key not in pic_done:
                vis, pri = agiread.render_picture(game.raw('PIC', p))
                spec = P.picture_spec(manifest, p)
                spec.update(own.get(str(p), {}))
                packed = zx7.compress(P.visual_bytes(vis, P.column_map(spec)))
                prle = P.priority_rle(pri)
                ppacked = zx7.compress(prle)
                open(os.path.join(out_dir, 'pic_%s.zx7' % tag), 'wb').write(packed)
                open(os.path.join(out_dir, 'pri_%03d.zx7' % p), 'wb').write(ppacked)
                pic_done[key] = (len(prle), spec.get('offset', 16), len(packed), len(ppacked))
                pri_raw[p] = pri
            praw, offset, vsize, psize = pic_done[key]
            pic_offset[p] = offset
            pri_max = max(pri_max, praw)
            u3_used += vsize + psize
            pic_lines += ['PIC_%03d: incbin "build/pic_%s.zx7"   ; %d bytes' % (p, tag, vsize)]
            pri_lines += ['PRI_%03d: incbin "build/pri_%03d.zx7"   ; %d bytes (%d unpacked)' % (p, p, psize, praw)]
        pri_low = u3_used > U3_ROOM     # (room 27) the priority data below: draw.pic unpacks it from anywhere
        if pri_low:
            u3_used -= sum(pic_done[(p, r) if str(p) in own else p][3] for p in pics)
        else:
            pic_lines += pri_lines
        # add.to.pic grows the priority data in place (engine/addpic.a80):
        # room for all the room's calls on any of its pictures
        adds = [a for n in logics for a in ladds[n][0]]
        var = any(ladds[n][1] for n in logics)
        pri_cap = pri_max
        if adds or var:
            for p in pics:
                if p not in pri_raw:
                    pri_raw[p] = agiread.render_picture(game.raw('PIC', p))[1]
                pri_cap = max(pri_cap, priority_room(game, pri_raw[p], adds, cels))
            pri_cap += ADD_SLACK + (ADD_VAR_SLACK if var else 0)
        # What the room may carry beyond its logics and views: the messages
        # of its logics (read during play otherwise: a print reads its M
        # file), then the views of the shared logics (read at room entry
        # otherwise). In U3 after the pictures while they fit, then below
        # the heap where they fit (the assembler decides: only it knows the
        # logics' size); a block left out stays in its file.
        extra = []
        carried = [n for n in build['resident_logics'] if n != 0 and n not in build.get('file_messages', [])]
        for n in sorted(list(logics) + carried,
                        key=lambda n: (n != r, msg_size(n))):     # its own logic's first, then the smallest
            size = msg_size(n)
            if size:
                with open(os.path.join(out_dir, 'msg_%03d.bin' % n), 'wb') as f:
                    f.write(msg_data(n))
                extra.append(('MSG_%03d' % n, size, ['MSG_%03d: incbin "build/msg_%03d.bin"' % (n, n)], n))
        live = set()
        for n in logics:
            if n not in play_done:
                play_done[n] = play_views(game, n)
            live |= play_done[n]
        dv = []
        for v in disk:
            vl, size, big = V.convert_packed(game, v, tables)
            dv.append((v not in live, size, ('VIEW_%d' % v, size, vl, None)))
        extra += [e for k0, k1, e in sorted(dv, key=lambda t: t[:2])]     # those loaded during play first

        u3_part, low_part = [], []
        for e in extra:
            if u3_used + e[1] <= U3_ROOM:
                u3_part.append(e)
                u3_used += e[1]
            else:
                low_part.append(e)
        msgs = [e for e in extra if e[3] is not None]
        # the U3 part next (loader.a80: read into PRI_BUF, copied to ROOM_U3 before the unit is read)
        lines += ['U3_LEN          equ     %d' % u3_used,
                  '        dw      U3_LEN',
                  '        disp    ROOM_U3',
                  'U3_START:']
        lines += pic_lines
        for label, size, body, n in u3_part:
            lines += body
        lines += ['U3_END:',
                  '        ent',
                  '        assert  U3_END - U3_START == U3_LEN     ; (roomunits.py counted it)',
                  '        assert  U3_END <= ROOM_U3 + ROOM_U3_SIZE',
                  '        assert  PRI_BUF + U3_LEN <= HEAP_END',
                  '        dw      UNIT                    ; load address']
        lines += ['        org     PRI_BUF + %d            ; after the priority data (%d) and room for add.to.pic'
                  % (pri_cap, pri_max),
                  'UNIT:',
                  '        dw      ROOM_MAGIC',
                  '        db      %d' % r,
                  '        dw      LOGICS, VIEWS, PICS',
                  '        db      %d' % len(pics),
                  '        dw      UNIT_END',
                  '        dw      LOOP_NEED               ; loaded views leave PIC_DATA + this to the heap',
                  '        dw      PIC_DATA',
                  '        dw      MSGS',
                  'LOGICS: db      %d' % len(logics)]
        lines += ['        db      %d\n        dw      LOGIC_%03d' % (n, n) for n in logics]
        lines.append('VIEWS:  db      %d' % (len(views) + len(disk)))
        lines += ['        db      %d\n        dw      VIEW_%d' % (v, v) for v in views + disk]
        lines.append('MSGS:   db      %d' % len(msgs))
        lines += ['        db      %d\n        dw      %s' % (e[3], e[0]) for e in msgs]
        lines.append('PICS:')
        for p in pics:
            lines += ['        dw      PIC_%03d, PRI_%03d' % (p, p),
                      '        db      %d, %d, 0, 0' % (p, pic_offset[p])]
        lines += ['        include "logic/logic_%03d.a80"' % n for n in logics]
        loop_max = 0
        vsize = 0
        bigs = {v: files_done[v][1] for v in disk}
        for v in views:
            vl, size, big = V.convert_packed(game, v, tables)
            lines += vl
            vsize += size
            loop_max = max(loop_max, big)
            bigs[v] = big
        groups = set(resident_said)
        for n in logics:
            groups |= said.get(n, set())
        wdata, wcount = W.unit_words(vocab, gmap, groups)
        rsounds = set()
        for n in list(logics) + list(build['resident_logics']):
            rsounds |= sounds.get(n, set())
        sblock = SND.sound_block(game, rsounds, 2 + len(wdata)) if rsounds else b''
        wdata = (2 + len(wdata) if sblock else 0).to_bytes(2, 'little') + bytes(wdata) + sblock
        psg_block = PSG.room_block(game, rsounds) if rsounds else b''      # an SN76489 card's (psg.a80)
        spath = os.path.join(ROOT, 'S%03d.BIN' % r)
        disk_total = sum(files_done[v][0] for v in disk)                    # (psg.a80 leaves them room)
        if psg_block:
            table, need = PSG.block_need(psg_block)
            write_bin(spath, b''.join(x.to_bytes(2, 'little') for x in (len(psg_block), disk_total, need, table))
                      + psg_block)
        elif os.path.exists(spath):
            os.remove(spath)
        with open(os.path.join(out_dir, 'w%03d.bin' % r), 'wb') as f:      # words, sounds: in the R file, before the unit
            f.write(bytes(wdata))
        stale = os.path.join(ROOT, 'W%03d.CAS' % r)                         # (their own file until 2026-12)
        if os.path.exists(stale):
            os.remove(stale)
        need = max(max(loop_max, disk_loop) + 6 + DISK_SLACK, OVL_NEED)
        if adds or var:     # the loop add.to.pic draws, then AGIPIC
            add_loop = max([bigs.get(a[0], max(loop_max, disk_loop)) for a in adds] +
                           [max(loop_max, disk_loop) if var else 0])
            need = max(need, add_loop + 6 + ADD_NEED)
        need = max(need, loop_max + HEAP_OTHERS)
        # the low blocks: while the heap keeps LOOP_NEED + EXTRA_SLACK
        if pri_low:
            lines += pri_lines
        lines.append('LOW_LIMIT       equ     HEAP_END - %d' % (need + EXTRA_SLACK))
        for label, size, body, n in low_part:
            lines += ['        if      $ + %d <= LOW_LIMIT' % size] + body + \
                     ['        else', '%-15s equ     0               ; (in its file)' % label, '        endif']
        lines += ['PIC_DATA:                       ; the heap starts here',
                  'LOOP_NEED       equ     %d' % need,
                  'UNIT_END:',
                  '        assert  UNIT_END <= HEAP_END    ; the file must load below U3',
                  '        assert  PIC_DATA + LOOP_NEED <= HEAP_END   ; the largest loop, the others, AGIPIC, AGIUI',
                  'WORDS_LEN       equ     %d' % len(wdata),
                  '        assert  WORDS_LEN <= WORDS_MAX   ; the word list and sounds',
                  '        outend',
                  '        endmodule']
        with open(os.path.join(out_dir, 'room_%03d.a80' % r), 'w') as f:
            f.write('\n'.join(lines) + '\n')
        includes.append('        include "build/room_%03d.a80"' % r)
        print('roomunits: room %d: %d logics, %d views (%d bytes packed), %d shared (%d bytes), %d pictures, '
              'priority %d bytes (+%d), %d words (%d bytes), U3 %d bytes, %d messages and views maybe below'
              % (r, len(logics), len(views), vsize, len(disk), sum(files_done[v][0] for v in disk), len(pics),
                 pri_max, pri_cap - pri_max, wcount, len(wdata), u3_used, len(low_part)))
    with open(os.path.join(out_dir, 'rooms.a80'), 'w') as f:
        f.write('; generated by tools/roomunits.py - do not edit\nOVL_NEED        equ     %d\nADD_NEED        equ     %d\n'
                'L0_MSG_SIZE     equ     %d              ; logic 0\'s messages, resident in U3 (agi.a80)\n'
                'L0_MSGS         equ     PIC_STORE\n'
                'ROOM_U3         equ     PIC_STORE + L0_MSG_SIZE   ; a room file\'s U3 part (loader.a80: ROOM_U3_PART)\n'
                'ROOM_U3_SIZE    equ     PRI_SPAN - ROOM_U3\n'
                '        assert  PRI_SPAN - PIC_STORE == %d\n'
                % (OVL_NEED, ADD_NEED, l0, U3_STORE) + '\n'.join(includes) + '\n')


if __name__ == '__main__':
    main()

"""The game's deployments, from the full build (.\\build.ps1 -AllRooms, allrooms\\):

  deploy\\sd\\         the files for a NanoSD / SD card: SQ1.CAS and the .BIN files the
                     engine opens (the M files of message blocks the rooms carry are not)
  deploy\\SQ1.ROM      a 1 MB MegaCart image (MegaCartImageBuilder, github.com/hightower70/
                     MegaCart): SQ1.CAS starts, the rest are its files (uncompressed: the
                     engine reads files in pieces and skips through them)
  deploy\\SQ1_1.dsk,   two 720 KB FAT12 floppies for VT-DOS (tools/mkdisk: YATE's format).
  deploy\\SQ1_2.dsk    A floppy's root holds 112 files: each disk has the files of its own
                     rooms (DISK2_ROOMS on the second, BOTH_ROOMS on both, the rest on the
                     first), the overlays, and the pack SQ1PACK.BIN: the files any room may
                     need (show.obj's O files, ego's views that come with him into a room).
                     A file not on the disk the engine looks for in the pack, then asks
                     for the other disk (engine/loader.a80, FILE_OPEN).

python tools/deploy.py [--builder PATH]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = os.path.join(ROOT, 'allrooms')
OUT = os.path.join(ROOT, 'deploy')
MKDISK = os.path.join(ROOT, 'tools', 'mkdisk', 'bin', 'Release', 'net10.0', 'mkdisk.exe')
BUILDER = r'D:\Projects\Retro\TVC\MegaCart\MegaCartImageBuilder\x64\Release\MegaCartImageBuilder.exe'

OVERLAYS = ['AGIUI.BIN', 'AGITXT.BIN', 'AGIPIC.BIN']
# Ulence Flats, the ship, space, the Deltaur, the end (the walk's order: tests/walk/sq1.walk)
DISK2_ROOMS = {34, 35, 36, 37, 38, 39, 41, 42, 43, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56,
               57, 58, 59, 60, 61, 62, 63, 64, 65, 70, 71, 75}
BOTH_ROOMS = {0, 13, 77, 92}        # start and restart, the escape pod (also on the way back), the death screens
ROOM0_FILES = ['M104.BIN',          # room 0 has no unit: logic 0 calls logic 104 there, its messages from the file
               'M100.BIN']     # (and in every room the death: manifest build.file_messages; the help's are in agi.a80)
SAVE_SLOTS = 9                      # root entries left for saved games (AGISAVE1..9)
ROOT_ENTRIES = 112
DISK_KB = 713                       # data clusters of 1 KB


def size(name):
    return os.path.getsize(os.path.join(GAME, name))


def room_files():
    """Room -> the files it opens: R, S, the V files of its views left in their files,
    the M files of its message blocks left in theirs (the assembler decided: agi.sym)."""
    sym = open(os.path.join(GAME, 'agi.sym')).read()
    rooms = {}
    build = os.path.join(GAME, 'gen', 'build')
    for f in sorted(os.listdir(build)):
        m = re.match(r'room_(\d{3})\.a80$', f)
        if not m:
            continue
        r = int(m.group(1))
        src = open(os.path.join(build, f)).read()
        files = ['R%03d.BIN' % r]
        if os.path.exists(os.path.join(GAME, 'S%03d.BIN' % r)):
            files.append('S%03d.BIN' % r)
        for v in sorted(set(int(x) for x in re.findall(r'VIEW_(\d+)\s+equ\s+0\s+; \(in its file\)', src))):
            files.append('V%03d.BIN' % v)
        for n in re.findall(r'^R%03d\.MSG_(\d+): EQU 0x00000000$' % r, sym, re.M):
            files.append('M%s.BIN' % n)
        rooms[r] = files
    rooms[0] = list(ROOM0_FILES)
    return rooms


def game_files(pattern):
    return sorted(f for f in os.listdir(GAME) if re.match(pattern, f))


def pack(names):
    """SQ1PACK.BIN: dw length, db count, count * (4 characters, dw offset from the count,
    dw length), the files (each without its length word)."""
    datas = [open(os.path.join(GAME, n), 'rb').read()[2:] for n in names]
    at = 1 + 8 * len(names)
    table = bytearray([len(names)])
    body = bytearray()
    for n, d in zip(names, datas):
        assert len(n) == 8 and n.endswith('.BIN')
        table += n[:4].encode() + (at + len(body)).to_bytes(2, 'little') + len(d).to_bytes(2, 'little')
        body += d
    data = bytes(table + body)
    return len(data).to_bytes(2, 'little') + data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--builder', default=BUILDER)
    args = ap.parse_args()

    rooms = room_files()
    used = set(f for fs in rooms.values() for f in fs)
    views = game_files(r'V\d{3}\.BIN$')
    objs = game_files(r'O\d{3}\.BIN$')
    runtime = (['SQ1.CAS'] + OVERLAYS + sorted(f for f in used) + sorted(v for v in views if v not in used)
               + objs)
    runtime = list(dict.fromkeys(runtime))

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    # SD card
    sd = os.path.join(OUT, 'sd')
    os.makedirs(sd)
    for f in runtime:
        shutil.copy(os.path.join(GAME, f), sd)
    print('sd: %d files, %d bytes' % (len(runtime), sum(size(f) for f in runtime)))

    # MegaCart
    rom = os.path.join(OUT, 'SQ1.ROM')
    p = subprocess.run([args.builder, '-o', rom] + [os.path.join(GAME, f) for f in runtime],
                       capture_output=True, text=True)
    stats = [l for l in p.stdout.splitlines() if 'bytes used' in l]
    if p.returncode != 0 or not os.path.exists(rom) or 'Compressed' in p.stdout:
        sys.exit('MegaCart: the image did not build uncompressed:\n' + p.stdout + p.stderr)
    print('megacart: %d files;%s' % (len(runtime), stats[-1].split(':', 1)[-1] if stats else ''))

    # floppies
    loose = [v for v in views if v not in used] + objs
    packed = pack(loose)
    for d in (1, 2):
        rs = {r for r in rooms if (r in DISK2_ROOMS) == (d == 2) or r in BOTH_ROOMS}
        files = (['SQ1.CAS'] if d == 1 else []) + OVERLAYS
        files += sorted(set(f for r in rs for f in rooms[r]) - set(files))
        folder = os.path.join(OUT, 'disk%d' % d)
        os.makedirs(folder)
        for f in files:
            shutil.copy(os.path.join(GAME, f), folder)
        with open(os.path.join(folder, 'SQ1PACK.BIN'), 'wb') as f:
            f.write(packed)
        names = files + ['SQ1PACK.BIN']
        kb = sum((os.path.getsize(os.path.join(folder, f)) + 1023) // 1024 for f in names)
        if len(names) + SAVE_SLOTS > ROOT_ENTRIES:
            sys.exit('disk %d: %d files, no room for %d saved games in %d root entries'
                     % (d, len(names), SAVE_SLOTS, ROOT_ENTRIES))
        img = os.path.join(OUT, 'SQ1_%d.dsk' % d)
        p = subprocess.run([MKDISK, img] + [os.path.join(folder, f) for f in names], capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit('disk %d: %s' % (d, p.stdout + p.stderr))
        print('disk %d: %d files (%d root entries free), %d of %d KB; rooms %s'
              % (d, len(names), ROOT_ENTRIES - len(names), kb, DISK_KB, sorted(rs)))
    print('pack: %d files, %d bytes: %s' % (len(loose), len(packed), ' '.join(n[:4] for n in loose)))


if __name__ == '__main__':
    main()

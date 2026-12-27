"""AGI logic bytecode -> Z80 (sjasmplus) for the TVC engine.

    python tools/logic2z80.py [n ...]       logics n (default: manifest "logics")
    python tools/logic2z80.py --all         every logic, with a size report
    --text4                                 the display texts laid out for 32
                                            columns (tools/layout32.py; report in
                                            gen/layout32.txt)

Writes gen/logic_NNN.a80. The code it makes runs against the engine's
interface (engine/logic.a80):

  VARS            256 bytes, page aligned: v0..v255
  FLAGS           32 bytes: flag f is bit f % 8 of FLAGS + f / 8
  CUR_MSGS        the running logic's message table (set at its entry)
  A_xxx           action routines: CALL A_xxx, then the arguments as DB
                  bytes; the routine reads them through its return address
                  and returns after them
  T_xxx           test routines, called the same way; carry set = true

A logic is a subroutine (LOGIC_NNN); "return" is RET. Jumps (if, else,
goto) go to labels at their bytecode offsets, so the compiled code has the
same shape as the bytecode. Messages are decrypted here and written as
plain text (packing comes later).

Unknown commands stop the build; commands without an engine routine are
listed by --all (the engine needs an A_/T_ label for each one used).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread  # noqa: E402
import tvckeys  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# opcode -> (name, argument types). v variable, f flag, n number, o object,
# s string, c controller, m message; '*' said words
TESTS = {
    1: ('equaln', 'vn'), 2: ('equalv', 'vv'), 3: ('lessn', 'vn'),
    4: ('lessv', 'vv'), 5: ('greatern', 'vn'), 6: ('greaterv', 'vv'),
    7: ('isset', 'f'), 8: ('issetv', 'v'), 9: ('has', 'o'),
    10: ('obj.in.room', 'ov'), 11: ('posn', 'onnnn'), 12: ('controller', 'c'),
    13: ('have.key', ''), 14: ('said', '*'), 15: ('compare.strings', 'ss'),
    16: ('obj.in.box', 'onnnn'), 17: ('center.posn', 'onnnn'),
    18: ('right.posn', 'onnnn'),
}

ACTIONS = {
    0: ('return', ''), 1: ('increment', 'v'), 2: ('decrement', 'v'),
    3: ('assignn', 'vn'), 4: ('assignv', 'vv'), 5: ('addn', 'vn'),
    6: ('addv', 'vv'), 7: ('subn', 'vn'), 8: ('subv', 'vv'),
    9: ('lindirectv', 'vv'), 10: ('rindirect', 'vv'), 11: ('lindirectn', 'vn'),
    12: ('set', 'f'), 13: ('reset', 'f'), 14: ('toggle', 'f'),
    15: ('set.v', 'v'), 16: ('reset.v', 'v'), 17: ('toggle.v', 'v'),
    18: ('new.room', 'n'), 19: ('new.room.v', 'v'), 20: ('load.logics', 'n'),
    21: ('load.logics.v', 'v'), 22: ('call', 'n'), 23: ('call.v', 'v'),
    24: ('load.pic', 'v'), 25: ('draw.pic', 'v'), 26: ('show.pic', ''),
    27: ('discard.pic', 'v'), 28: ('overlay.pic', 'v'), 29: ('show.pri.screen', ''),
    30: ('load.view', 'n'), 31: ('load.view.v', 'v'), 32: ('discard.view', 'n'),
    33: ('animate.obj', 'o'), 34: ('unanimate.all', ''), 35: ('draw', 'o'),
    36: ('erase', 'o'), 37: ('position', 'onn'), 38: ('position.v', 'ovv'),
    39: ('get.posn', 'ovv'), 40: ('reposition', 'ovv'), 41: ('set.view', 'on'),
    42: ('set.view.v', 'ov'), 43: ('set.loop', 'on'), 44: ('set.loop.v', 'ov'),
    45: ('fix.loop', 'o'), 46: ('release.loop', 'o'), 47: ('set.cel', 'on'),
    48: ('set.cel.v', 'ov'), 49: ('last.cel', 'ov'), 50: ('current.cel', 'ov'),
    51: ('current.loop', 'ov'), 52: ('current.view', 'ov'),
    53: ('number.of.loops', 'ov'), 54: ('set.priority', 'on'),
    55: ('set.priority.v', 'ov'), 56: ('release.priority', 'o'),
    57: ('get.priority', 'ov'), 58: ('stop.update', 'o'), 59: ('start.update', 'o'),
    60: ('force.update', 'o'), 61: ('ignore.horizon', 'o'),
    62: ('observe.horizon', 'o'), 63: ('set.horizon', 'n'),
    64: ('object.on.water', 'o'), 65: ('object.on.land', 'o'),
    66: ('object.on.anything', 'o'), 67: ('ignore.objs', 'o'),
    68: ('observe.objs', 'o'), 69: ('distance', 'oov'), 70: ('stop.cycling', 'o'),
    71: ('start.cycling', 'o'), 72: ('normal.cycle', 'o'), 73: ('end.of.loop', 'of'),
    74: ('reverse.cycle', 'o'), 75: ('reverse.loop', 'of'), 76: ('cycle.time', 'ov'),
    77: ('stop.motion', 'o'), 78: ('start.motion', 'o'), 79: ('step.size', 'ov'),
    80: ('step.time', 'ov'), 81: ('move.obj', 'onnnf'), 82: ('move.obj.v', 'ovvvf'),
    83: ('follow.ego', 'onf'), 84: ('wander', 'o'), 85: ('normal.motion', 'o'),
    86: ('set.dir', 'ov'), 87: ('get.dir', 'ov'), 88: ('ignore.blocks', 'o'),
    89: ('observe.blocks', 'o'), 90: ('block', 'nnnn'), 91: ('unblock', ''),
    92: ('get', 'o'), 93: ('get.v', 'v'), 94: ('drop', 'o'), 95: ('put', 'ov'),
    96: ('put.v', 'vv'), 97: ('get.room.v', 'vv'), 98: ('load.sound', 'n'),
    99: ('sound', 'nf'), 100: ('stop.sound', ''), 101: ('print', 'm'),
    102: ('print.v', 'v'), 103: ('display', 'nnm'), 104: ('display.v', 'vvv'),
    105: ('clear.lines', 'nnn'), 106: ('text.screen', ''), 107: ('graphics', ''),
    108: ('set.cursor.char', 'm'), 109: ('set.text.attribute', 'nn'),
    110: ('shake.screen', 'n'), 111: ('configure.screen', 'nnn'),
    112: ('status.line.on', ''), 113: ('status.line.off', ''),
    114: ('set.string', 'sm'), 115: ('get.string', 'smnnn'),
    116: ('word.to.string', 'ns'), 117: ('parse', 's'), 118: ('get.num', 'mv'),
    119: ('prevent.input', ''), 120: ('accept.input', ''), 121: ('set.key', 'nnc'),
    122: ('add.to.pic', 'nnnnnnn'), 123: ('add.to.pic.v', 'vvvvvvv'),
    124: ('status', ''), 125: ('save.game', ''), 126: ('restore.game', ''),
    127: ('init.disk', ''), 128: ('restart.game', ''), 129: ('show.obj', 'n'),
    130: ('random', 'nnv'), 131: ('program.control', ''), 132: ('player.control', ''),
    133: ('obj.status.v', 'v'), 134: ('quit', 'n'), 135: ('show.mem', ''),
    136: ('pause', ''), 137: ('echo.line', ''), 138: ('cancel.line', ''),
    139: ('init.joy', ''), 140: ('toggle.monitor', ''), 141: ('version', ''),
    142: ('script.size', 'n'), 143: ('set.game.id', 'm'), 144: ('log', 'm'),
    145: ('set.scan.start', ''), 146: ('reset.scan.start', ''),
    147: ('reposition.to', 'onn'), 148: ('reposition.to.v', 'ovv'),
    149: ('trace.on', ''), 150: ('trace.info', 'nnn'), 151: ('print.at', 'mnnn'),
    152: ('print.at.v', 'vnnn'), 153: ('discard.view.v', 'v'),
    154: ('clear.text.rect', 'nnnnn'), 155: ('set.upper.left', 'nn'),
    156: ('set.menu', 'm'), 157: ('set.menu.item', 'mc'), 158: ('submit.menu', ''),
    159: ('enable.item', 'c'), 160: ('disable.item', 'c'), 161: ('menu.input', ''),
    162: ('show.obj.v', 'v'), 163: ('open.dialogue', ''), 164: ('close.dialogue', ''),
    165: ('mul.n', 'vn'), 166: ('mul.v', 'vv'), 167: ('div.n', 'vn'),
    168: ('div.v', 'vv'), 169: ('close.window', ''),
}

AVIS_DURGAN = b'Avis Durgan'
INVERT = {'z': 'nz', 'nz': 'z', 'c': 'nc', 'nc': 'c'}


def label_name(name, prefix):
    return prefix + name.upper().replace('.', '_')


def messages_of(data, msg_start):
    sec = data[msg_start:]
    if len(sec) < 3:
        return []
    count = sec[0]
    text_start = 3 + count * 2
    plain = bytes(b ^ AVIS_DURGAN[i % 11] for i, b in enumerate(sec[text_start:]))
    out = []
    for i in range(count):
        off = struct.unpack_from('<H', sec, 3 + i * 2)[0]
        if off == 0:
            out.append(None)
            continue
        p = 1 + off - text_start
        end = plain.find(0, p)
        out.append(plain[p:end if end >= 0 else len(plain)])
    return out


class Compiler:
    with_text = True                            # False: message tables empty (no text yet)
    pairs = None                                # msgpack pairs: messages packed (else plain text)
    vram_logics = set()                         # their message tables go to the free video RAM
    gmap = None                                 # tools/words.py: said's word groups as bytes
    text4 = False                               # display texts for 32 columns (layout32.py)

    def __init__(self, num, bytecode, messages):
        self.num = num
        self.bc = bytecode
        self.messages = tvckeys.apply(num, messages)   # (the TVC's keys in the texts)
        self.out = []
        self.targets = set()
        self.used = set()
        self.uniq = 0

    def lab(self, pos):
        return 'L%03d_%04X' % (self.num, pos)

    def emit(self, line):
        self.out.append('        ' + line)

    # ---------------------------------------------------------------- scan
    def scan(self):
        """Decode once: the instruction list and the jump targets."""
        bc, p, items = self.bc, 0, []
        while p < len(bc):
            start, b = p, bc[p]
            if b == 0xff:
                p += 1
                terms, neg, group = [], False, None
                while bc[p] != 0xff:
                    t = bc[p]
                    if t == 0xfd:
                        neg = not neg
                        p += 1
                        continue
                    if t == 0xfc:
                        if group is None:
                            group = []
                        else:
                            terms.append(('or', group))
                            group = None
                        p += 1
                        continue
                    if t not in TESTS:
                        raise ValueError('logic %d @%04x: unknown test %d' % (self.num, p, t))
                    name, types = TESTS[t]
                    p += 1
                    if types == '*':
                        n = bc[p]
                        args = [bc[p + 1 + 2 * i] | bc[p + 2 + 2 * i] << 8 for i in range(n)]
                        p += 1 + 2 * n
                    else:
                        args = list(bc[p:p + len(types)])
                        p += len(types)
                    test = (name, args, neg)
                    neg = False
                    (group if group is not None else terms).append(test)
                p += 1
                off = bc[p] | bc[p + 1] << 8
                p += 2
                target = p + off
                self.targets.add(target)
                items.append((start, 'if', terms, target))
            elif b == 0xfe:
                off = struct.unpack_from('<h', bc, p + 1)[0]
                p += 3
                target = p + off
                self.targets.add(target)
                items.append((start, 'goto', target))
            else:
                if b not in ACTIONS:
                    raise ValueError('logic %d @%04x: unknown action %d' % (self.num, p, b))
                name, types = ACTIONS[b]
                args = list(bc[p + 1:p + 1 + len(types)])
                p += 1 + len(types)
                items.append((start, 'act', name, args))
        self.end = len(bc)
        return items

    # ---------------------------------------------------------------- tests
    def test_code(self, name, args):
        """Code for one test; returns the condition that means true."""
        V, F = 'VARS + %d', 'FLAGS + %d'
        if name == 'equaln':
            self.emit('ld      a, (%s)' % (V % args[0]))
            self.emit('cp      %d' % args[1])
            return 'z'
        if name == 'equalv':
            self.emit('ld      a, (%s)' % (V % args[0]))
            self.emit('ld      hl, %s' % (V % args[1]))
            self.emit('cp      (hl)')
            return 'z'
        if name == 'lessn':
            self.emit('ld      a, (%s)' % (V % args[0]))
            self.emit('cp      %d' % args[1])
            return 'c'
        if name == 'greatern':                      # n < v
            self.emit('ld      a, (%s)' % (V % args[0]))
            self.emit('ld      b, a')
            self.emit('ld      a, %d' % args[1])
            self.emit('cp      b')
            return 'c'
        if name == 'lessv':
            self.emit('ld      a, (%s)' % (V % args[0]))
            self.emit('ld      hl, %s' % (V % args[1]))
            self.emit('cp      (hl)')
            return 'c'
        if name == 'greaterv':
            self.emit('ld      a, (%s)' % (V % args[1]))
            self.emit('ld      hl, %s' % (V % args[0]))
            self.emit('cp      (hl)')
            return 'c'
        if name == 'isset':
            self.emit('ld      a, (%s)' % (F % (args[0] // 8)))
            self.emit('bit     %d, a' % (args[0] % 8))
            return 'nz'
        routine = label_name(name, 'T_')
        self.used.add(routine)
        self.emit('call    %s' % routine)
        if name == 'said':
            self.emit('db      %d' % len(args))
            if self.gmap is not None:       # one byte a word group (tools/words.py)
                self.emit('db      ' + ', '.join(str(self.gmap[w]) for w in args))
            else:
                self.emit('dw      ' + ', '.join(str(w) for w in args))
        elif args:
            self.emit('db      ' + ', '.join(str(a) for a in args))
        return 'c'

    def cond(self, terms, fail):
        for term in terms:
            if term[0] == 'or':
                tests = term[1]
                self.uniq += 1
                ok = 'O%03d_%d' % (self.num, self.uniq)
                for i, (name, args, neg) in enumerate(tests):
                    c = self.test_code(name, args)
                    if neg:
                        c = INVERT[c]
                    if i < len(tests) - 1:
                        self.emit('jp      %s, %s' % (c, ok))
                    else:
                        self.emit('jp      %s, %s' % (INVERT[c], fail))
                self.out.append(ok + ':')
            else:
                name, args, neg = term
                c = self.test_code(name, args)
                if neg:
                    c = INVERT[c]
                self.emit('jp      %s, %s' % (INVERT[c], fail))

    # ---------------------------------------------------------------- actions
    def action(self, name, args):
        V, F = 'VARS + %d', 'FLAGS + %d'
        if name == 'return':
            self.emit('ret')
        elif name == 'assignn':
            self.emit('ld      a, %d' % args[1])
            self.emit('ld      (%s), a' % (V % args[0]))
        elif name == 'assignv':
            self.emit('ld      a, (%s)' % (V % args[1]))
            self.emit('ld      (%s), a' % (V % args[0]))
        elif name in ('set', 'reset', 'toggle') and name != 'toggle':
            self.emit('ld      hl, %s' % (F % (args[0] // 8)))
            self.emit('%-7s %d, (hl)' % ('set' if name == 'set' else 'res', args[0] % 8))
        elif name == 'increment':                   # stops at 255
            self.emit('ld      hl, %s' % (V % args[0]))
            self.emit('ld      a, (hl)')
            self.emit('inc     a')
            self.emit('jr      z, $ + 3')
            self.emit('ld      (hl), a')
        elif name == 'decrement':                   # stops at 0
            self.emit('ld      hl, %s' % (V % args[0]))
            self.emit('ld      a, (hl)')
            self.emit('or      a')
            self.emit('jr      z, $ + 3')
            self.emit('dec     (hl)')
        elif name in ('addn', 'subn'):
            self.emit('ld      hl, %s' % (V % args[0]))
            self.emit('ld      a, (hl)')
            self.emit('%-7s a, %d' % ('add' if name == 'addn' else 'sub', args[1]))
            self.emit('ld      (hl), a')
        elif name in ('addv', 'subv'):
            self.emit('ld      a, (%s)' % (V % args[1]))
            self.emit('ld      b, a')
            self.emit('ld      hl, %s' % (V % args[0]))
            self.emit('ld      a, (hl)')
            self.emit('%-7s a, b' % ('add' if name == 'addv' else 'sub'))
            self.emit('ld      (hl), a')
        else:
            routine = label_name(name, 'A_')
            self.used.add(routine)
            self.emit('call    %s' % routine)
            if args:
                self.emit('db      ' + ', '.join(str(a) for a in args))

    # ---------------------------------------------------------------- logic
    def compile(self):
        items = self.scan()
        n = self.num
        self.screens = []
        if self.text4:
            import layout32
            self.screens = layout32.apply(n, items, self.targets, self.messages)
        self.out.append('; logic %d: %d bytes of bytecode, %d messages - generated by tools/logic2z80.py'
                        % (n, len(self.bc), len(self.messages)))
        self.out.append('LOGIC_%03d:' % n)
        self.emit('ld      hl, LOGIC_%03d_MSGS' % n)
        self.emit('ld      (CUR_MSGS), hl')
        for item in items:
            pos = item[0]
            if pos in self.targets:
                self.out.append(self.lab(pos) + ':')
            if item[1] == 'if':
                self.cond(item[2], self.lab(item[3]))
            elif item[1] == 'goto':
                self.emit('jp      %s' % self.lab(item[2]))
            else:
                self.action(item[2], item[3])
        for t in sorted(self.targets):
            if t >= self.end:
                self.out.append(self.lab(t) + ':')
        self.emit('ret')
        self.out = relax(self.out)
        code = self.out
        self.out = []
        self.message_table()
        if n in self.vram_logics:
            self.vram_text = '\n'.join(self.out) + '\n'
            self.out = code
        else:
            self.vram_text = None
            self.out = code + self.out
        return '\n'.join(self.out) + '\n'

    def message_table(self):
        """LOGIC_nnn_MSGS: db count, db logic number, then count + 1 dw
        offsets into the logic's message file M<nnn> (message i, 1-based,
        is bytes offset[i - 1] .. offset[i]; none if they are equal). The
        file (self.msg_data) holds the messages BPE-packed with
        Compiler.pairs, each 0-terminated; engine/message.a80 reads one
        when it is printed."""
        n = self.num
        self.out.append('LOGIC_%03d_MSGS:' % n)
        self.emit('db      %d, %d' % (len(self.messages), n))
        if not self.with_text:
            self.messages = [None] * len(self.messages)
        data = bytearray()
        offsets = [0]
        for m in self.messages:
            if m is not None:
                data += (m if self.pairs is None else self.msgpack.encode(m, self.pairs)) + b'\0'
            offsets.append(len(data))
        assert len(data) < 65536
        for k in range(0, len(offsets), 16):
            self.emit('dw      ' + ', '.join(str(o) for o in offsets[k:k + 16]))
        self.msg_data = bytes(data)


def insn_size(line):
    """Size of one line the compiler emits (code lines only)."""
    t = line.split(';')[0].strip()
    if not t or t.endswith(':'):
        return 0
    op, _, rest = t.partition(' ')
    rest = rest.strip()
    if op == 'db':
        return len(rest.split(','))
    if op == 'dw':
        return 2 * len(rest.split(','))
    if op in ('call', 'jp'):
        return 3
    if op == 'jr':
        return 2
    if op in ('ret', 'inc', 'dec', 'or') or rest in ('b', '(hl)', 'a, b', 'a, (hl)', 'b, a', '(hl), a'):
        return 1
    if op in ('bit', 'set', 'res'):
        return 2
    if op == 'ld' and ('(VARS' in rest or '(FLAGS' in rest or '(CUR_MSGS' in rest or rest.startswith('hl,')):
        return 3
    return 2                                    # ld a, n / cp n / add a, n / sub n


def relax(lines):
    """JP -> JR where the target is in range; repeated until nothing changes."""
    short = [False] * len(lines)
    jumps = {}
    for i, line in enumerate(lines):
        t = line.strip()
        if t.startswith('jp ') and '$' not in t:
            jumps[i] = t[3:].strip().split(', ')
    while True:
        addr, pos, labels = 0, [], {}
        for i, line in enumerate(lines):
            pos.append(addr)
            if line.endswith(':') and not line.startswith(' '):
                labels[line[:-1]] = addr
            addr += 2 if short[i] else insn_size(line)
        changed = False
        for i, parts in jumps.items():
            target = labels.get(parts[-1])
            ok = target is not None and -126 <= target - pos[i] <= 129
            if ok and not short[i]:
                short[i] = changed = True
        if not changed:
            break
    for i, parts in jumps.items():
        if short[i]:
            lines[i] = '        jr      ' + ', '.join(parts)
    return lines


PATCHES = {}    # logic -> {offset: (old, new)}: manifest build.logic_patches (main)


def compile_logic(game, num):
    data = bytearray(game.raw('LOGIC', num))
    length = data[0] | data[1] << 8
    for at, (old, new) in PATCHES.get(num, {}).items():
        assert data[2 + at] == old, 'logic %d at %#x: %d, not %d' % (num, at, data[2 + at], old)
        data[2 + at] = new
    c = Compiler(num, data[2:2 + length], messages_of(data, 2 + length))
    return c.compile(), c


def main():
    game = agiread.Game(os.path.join(ROOT, json.load(open(os.path.join(ROOT, 'manifest.json')))['game']))
    args = sys.argv[1:]
    if '--text4' in args:
        args.remove('--text4')
        Compiler.text4 = True
    report = '--all' in args
    args = [a for a in args if a != '--all']
    if report:
        nums = game.ids('LOGIC')
    elif args:
        nums = [int(a) for a in args]
    else:
        build = json.load(open(os.path.join(ROOT, 'manifest.json')))['build']
        import roomunits
        nums = roomunits.build_logics(game, build)   # resident + the rooms' (call trees)
        Compiler.with_text = build.get('messages', True)
        for n, p in build.get('logic_patches', {}).items():
            PATCHES[int(n)] = {int(at, 16): tuple(v) for at, v in p['bytes'].items()}
        import msgpack
        Compiler.msgpack = msgpack
        Compiler.pairs = msgpack.table(game)
        Compiler.vram_logics = set(build.get('vram_messages', []))
        import words
        Compiler.gmap = words.group_map(game)
        os.makedirs(os.path.join(ROOT, 'gen', 'logic'), exist_ok=True)
        with open(os.path.join(ROOT, 'gen', 'logic', 'msgtable.a80'), 'w') as f:
            f.write('; generated by tools/logic2z80.py - do not edit\n' + '\n'.join(msgpack.table_asm(Compiler.pairs)) + '\n')
    used = set()
    os.makedirs(os.path.join(ROOT, 'gen', 'logic'), exist_ok=True)
    vram = ['; generated by tools/logic2z80.py - message tables in the free video RAM (offsets)']
    screens = []
    for num in nums:
        text, c = compile_logic(game, num)
        used |= c.used
        if c.screens:
            screens.append((num, c.screens))
        with open(os.path.join(ROOT, 'gen', 'logic', 'logic_%03d.a80' % num), 'w') as f:
            f.write(text)
        if not report:
            write_bin(os.path.join(ROOT, 'M%03d.BIN' % num), c.msg_data)
        if getattr(c, 'vram_text', None):
            vram.append(c.vram_text)
    if not report:
        with open(os.path.join(ROOT, 'gen', 'logic', 'vmsgs.a80'), 'w') as f:
            f.write('\n'.join(vram) + '\n')
    print('logic2z80: %d logics, %d engine routines used' % (len(nums), len(used)))
    if Compiler.text4:
        import layout32
        with open(os.path.join(ROOT, 'gen', 'layout32.txt'), 'w', encoding='utf-8') as f:
            f.write('; generated by tools/logic2z80.py --text4: display texts, 40 columns -> 32\n\n'
                    + layout32.report(screens))
        print('logic2z80: %d screens laid out for 32 columns (gen/layout32.txt)'
              % sum(len(s) for _, s in screens))
    with open(os.path.join(ROOT, 'gen', 'logic', 'routines.txt'), 'w') as f:
        f.write('\n'.join(sorted(used)) + '\n')
    if not report:
        link(nums, used, build['resident_logics'])


def write_bin(path, data):
    """A game file: dw the length of the rest, then data (engine/loader.a80,
    FILE_OPEN)."""
    with open(path, 'wb') as f:
        f.write(len(data).to_bytes(2, 'little') + data)


# Commands that are right as nothing (their arguments skipped), and why
NO_OPS = {
    'A_LOAD_LOGICS': 'the room units hold the logics',
    'A_LOAD_PIC': 'the room units hold the pictures',
    'A_DISCARD_PIC': 'the room units hold the pictures',
    'A_LOAD_VIEW': 'the room units hold the views (or VIEW_LOAD reads them)',
    'A_LOAD_VIEW_V': 'the room units hold the views (or VIEW_LOAD reads them)',
    'A_DISCARD_VIEW': 'the views go with the room',
    'A_LOAD_SOUND': 'the sounds come with the room\'s word file',
    'A_OPEN_DIALOGUE': 'only the PC versions\' echo of get.string',
    'A_CLOSE_DIALOGUE': 'only the PC versions\' echo of get.string',
    'A_SET_MENU': 'no menu: keys instead',
    'A_SET_MENU_ITEM': 'no menu: keys instead',
    'A_SUBMIT_MENU': 'no menu: keys instead',
    'A_MENU_INPUT': 'no menu: keys instead',
    'A_ENABLE_ITEM': 'no menu: keys instead',
    'A_DISABLE_ITEM': 'no menu: keys instead',
    'A_INIT_JOY': 'no joystick calibration',
    'A_SET_GAME_ID': 'save files are checked by the build instead',
    'A_CONFIGURE_SCREEN': 'SQ1 asks for the layout the engine has (1, 22, 0)',
    'A_SHOW_MEM': 'debug command',
    'A_TRACE_INFO': 'debug command',
    'A_TOGGLE_MONITOR': 'debug command',
    'A_OBJ_STATUS_V': 'debug command (logic 99)',
    'A_SHOW_PRI_SCREEN': 'debug command (logic 99)',
}


def engine_labels():
    """A_/T_ labels the engine defines (engine/*.a80, agi.a80)."""
    import glob
    import re
    found = set()
    for path in glob.glob(os.path.join(ROOT, 'engine', '*.a80')) + [os.path.join(ROOT, 'agi.a80')]:
        if os.path.exists(path):
            found |= set(re.findall(r'^([AT]_[A-Z0-9_]+):', open(path).read(), re.M))
    return found


def link(nums, used, resident):
    """gen/logic/logics.a80: the resident logics and LOGIC_TABLE (the
    resident ones; the others are in the room units, tools/roomunits.py);
    gen/logic/stubs.a80: a routine for each command the engine does not
    have yet, which skips the arguments (tests: false)."""
    lines = ['; generated by tools/logic2z80.py - do not edit']
    for n in nums:
        if n in resident:
            lines.append('        include "logic/logic_%03d.a80"' % n)
    lines.append('LOGIC_TABLE:                    ; the resident logics: db count, then db number, dw code')
    present = [n for n in nums if n in resident]
    lines.append('        db      %d' % len(present))
    for n in present:
        lines.append('        db      %d\n        dw      LOGIC_%03d' % (n, n))
    open(os.path.join(ROOT, 'gen', 'logic', 'logics.a80'), 'w').write('\n'.join(lines) + '\n')
    args = {}
    for name, types in list(TESTS.values()) + list(ACTIONS.values()):
        pre = 'T_' if (name, types) in TESTS.values() else 'A_'
        args[label_name(name, pre)] = len(types)
    have = engine_labels()
    lines = ['; generated by tools/logic2z80.py - commands without an engine routine:',
             '; those of NO_OPS on purpose (the reason beside), the others not yet']
    missing = sorted(used - have)
    for r in missing:
        if r in NO_OPS:
            lines.append('; %s: %s' % (r, NO_OPS[r]))
        if r == 'T_SAID':
            lines.append('T_SAID:         jp      STUB_SAID')
        elif r.startswith('T_'):
            lines.append('%-15s ld      a, %d\n                jp      STUB_FALSE' % (r + ':', args[r]))
        else:
            lines.append('%-15s ld      a, %d\n                jp      STUB_SKIP' % (r + ':', args[r]))
    open(os.path.join(ROOT, 'gen', 'logic', 'stubs.a80'), 'w').write('\n'.join(lines) + '\n')
    todo = [r for r in missing if r not in NO_OPS]
    print('logic2z80: %d of %d routines are empty on purpose, %d missing%s'
          % (len(missing) - len(todo), len(used), len(todo), (': ' + ' '.join(todo)) if todo else ''))


if __name__ == '__main__':
    main()

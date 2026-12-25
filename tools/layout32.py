"""The 32-column text of build.ps1 -Text4: AGI's 40-column display texts
laid out again, at build time, in the bytecode's own arguments and messages
(nothing is inserted, so the jumps stay as they are).

Called by logic2z80.py for each logic (Compiler.text4). Rules:

  * Every display moves 4 columns left (centred text stays centred): from
    its column first, then from its leading spaces. Trailing, then leading
    spaces go where the line would pass column 32, then the column.
  * A block (displays one after another in the code, on consecutive rows)
    with a line still too long is wrapped again to 32: its lines joined into
    paragraphs (a line break stays where the next word would have fitted on
    the line: the author broke it there), centred if the block was. The
    whole block goes into the first display's message, lines apart by "\\n"
    (DISPLAY_MSG starts each on the next row, at the first one's column);
    the others print an empty message. Blocks below a grown one move down,
    and the whole run up if it no longer fits (never into row 22, the input
    band). clear.lines over a grown text's rows clears its new rows too.
  * get.string: its prompt and the typed text (max) moved as one line.
  * OVERRIDES: texts shortened by hand where wrapping cannot help.
  * Texts with % (variables) are left to the engine (DISPLAY_MSG keeps
    a line inside the 32 columns at run time), and so is a blank text
    (an eraser) at a column where the logic shows one: it has to cover
    what it erases (the slot machine's "You Bet $%v" at 13: its eraser
    moved to 9 left the bet's last digit). Also left: display.v and
    print.at (TX_PRINT_AT), except the display.v texts below: the
    engine can only move a line left, which does not help a line longer
    than 32 (its end is lost).
  * DISPLAY_V_PAGES: the intro (logic 68: one message a row, a page
    after a clear.lines) wrapped again to 32 per page, centred; a page
    with more lines than messages gets the rest in its last message
    (lines apart by "\n": the rows below). DISPLAY_V_TEXTS: shortened
    by hand.

report(): every changed screen as text, before and after (gen/layout32.txt).
"""

COLS = 32
SHIFT = 4                                       # (40 - 32) / 2

# (logic, message) -> text: where wrapping cannot help
OVERRIDES = {
    (33, 4): '     Warning: Damage Critical!',  # row 0 (and 23): one row only
    (8, 23): 'of the vehicle bay into space.',  # rows 23, 24 (and 1, 2): 2 rows, not 3
}


# display.v texts, laid out here: logic -> pages (first message, last message, first row)
DISPLAY_V_PAGES = {
    68: ((1, 16, 4), (17, 32, 4), (33, 47, 5)),   # the intro: rows v231 + 1 .., clear.lines(1, 21) between
}
DISPLAY_V_TEXTS = {
    (64, 4): 'Thanks for playing Space Quest',  # the credits, at column 3: 33 characters do not fit
}
LAST_TEXT_ROW = 21                              # the text screen's play rows: 1..21

# logic -> variables that hold a display.v column beside moved display texts:
# each assignn of them moves SHIFT left too
DISPLAY_V_COLUMNS = {
    106: (62,),     # room 11's countdown (17..21) between ">>" (14) and "<<" (23): the
}                   # digits stayed and covered "<<" once the markers had moved


def text_of(b):
    return b.decode('latin-1')


def fit_line(col, text):
    """(col, text) moved SHIFT left and kept inside COLS; text may still be
    too long (then col is 0)."""
    take = min(col, SHIFT)
    col -= take
    lead = len(text) - len(text.lstrip(' '))
    text = text[min(lead, SHIFT - take):]
    if not text.strip():                        # a blank line: it erases a row
        return col, text[:COLS - col]
    while col + len(text) > COLS and text.endswith(' '):
        text = text[:-1]
    while col + len(text) > COLS and text.startswith(' '):
        text = text[1:]
    if col + len(text) > COLS:
        col = max(0, COLS - len(text))
    return col, text


def centred(col, text):
    s = text.strip()
    if not s:
        return False
    left = col + len(text) - len(text.lstrip(' '))
    return left > 0 and abs(left + len(s) / 2 - 20) <= 2   # (a long line at 0 is no sign)


def reflow(entries):
    """entries: [(row, col, text)] on consecutive rows -> lines, col."""
    paras, cur = [], []
    for i, (row, col, text) in enumerate(entries):
        s = text.strip()
        if not s:
            if cur:
                paras.append(cur)
                cur = []
            paras.append([])
            continue
        cur.append(s)
        if i + 1 < len(entries):
            nxt = entries[i + 1][2].strip()
            word = nxt.split(' ')[0] if nxt else ''
            width = col + len(text.rstrip())
            if not word or width + 1 + len(word) <= 36:   # it would have fitted: a hard break
                paras.append(cur)
                cur = []
    if cur:
        paras.append(cur)
    is_centred = sum(centred(c, t) for _, c, t in entries) * 2 > len(entries)
    left = 0 if is_centred else max(0, min(c + len(t) - len(t.lstrip(' ')) for _, c, t in entries
                                           if t.strip()) - SHIFT)
    width = COLS - left
    lines = []
    for p in paras:
        if not p:
            lines.append('')
            continue
        line = ''
        for word in ' '.join(p).split():
            if not line:
                line = word
            elif len(line) + 1 + len(word) <= width:
                line += ' ' + word
            else:
                lines.append(line)
                line = word
        lines.append(line)
    if is_centred:
        lines = [' ' * ((COLS - len(s)) // 2) + s if s else '' for s in lines]
    return lines, left


class Layout:
    def __init__(self, num, items, targets, messages):
        self.num = num
        self.items = items
        self.targets = targets
        self.messages = messages                # bytes or None, message k at [k - 1]
        self.want = []                          # (item, arg index, text)
        self.screens = []                       # (before, after): [(row, col, text)]
        self.grown = []                         # (old rows, new rows)

    def msg(self, k):
        m = self.messages[k - 1] if 0 < k <= len(self.messages) else None
        if m is None:
            return None
        return OVERRIDES.get((self.num, k), text_of(m))

    def run(self):
        self.var_cols = set()                   # columns of texts with %: their erasers stay
        for it in self.items:
            if it[1] == 'act' and it[2] == 'display':
                m = self.msg(it[3][2])
                if m is not None and '%' in m:
                    self.var_cols.add(it[3][1])
        for it in self.items:
            if it[1] == 'act' and it[2] == 'assignn' and it[3][0] in DISPLAY_V_COLUMNS.get(self.num, ()):
                it[3][1] -= SHIFT
        runs, cur = [], []
        for it in self.items:
            if it[1] == 'act' and it[2] == 'display' and not (cur and it[0] in self.targets):
                cur.append(it)
            else:
                if cur:
                    runs.append(cur)
                cur = [it] if it[1] == 'act' and it[2] == 'display' else []
            if it[1] == 'act' and it[2] == 'get.string':
                self.get_string(it)
        if cur:
            runs.append(cur)
        for r in runs:
            self.layout_run(r)
        self.clears()
        self.commit()

    def clears(self):
        """clear.lines over a grown text's rows: over its new rows too (a
        shorter text there later must not leave the longer one's last row)."""
        for it in self.items:
            if it[1] != 'act' or it[2] != 'clear.lines':
                continue
            a, b, c = it[3]
            rows = set(range(a, b + 1))
            for old, new in self.grown:
                if rows & old:
                    rows |= new
            it[3][0], it[3][1] = min(rows), max(rows)

    def get_string(self, it):
        s, k, row, col, mx = it[3]
        t = self.msg(k)
        if t is None or '%' in t:
            return
        c2, t2 = fit_line(col, t + 'x' * mx)
        if c2 != col:
            it[3][3] = c2

    def layout_run(self, run):
        """Rows 23, 24 are over play rows 20, 21 and 22 is the input band,
        at the bottom: a text there may grow into 24, never into 22."""
        rows = {it[3][0] for it in run}
        new = self.layout_rows(run)
        if 22 in new and 22 not in rows:
            raise ValueError('logic %d: a text would grow into row 22 (the input band): '
                             'shorten it in OVERRIDES' % self.num)
        if new - rows:
            self.grown.append((rows, new))

    def layout_rows(self, run):
        ents = []
        for it in run:
            row, col, k = it[3]
            t = self.msg(k)
            ents.append((it, row, col, t))
        fixed = [e for e in ents if e[3] is None or '%' in e[3]
                 or (not e[3].strip() and e[2] in self.var_cols)]
        todo = [e for e in ents if e not in fixed]
        # blocks: consecutive rows, in code order
        blocks, cur = [], []
        for e in todo:
            if cur and e[1] != cur[-1][1] + 1:
                blocks.append(cur)
                cur = []
            cur.append(e)
        if cur:
            blocks.append(cur)
        before = [(e[1], e[2], e[3]) for e in todo]
        after = []
        prev_old_end = prev_new_end = None
        placed = []
        for b in blocks:
            fits = [fit_line(e[2], e[3]) for e in b]
            long_ = any(c + len(t) > COLS for c, t in fits)
            old_start, old_end = b[0][1], b[-1][1]
            start = old_start
            if prev_new_end is not None and old_start > prev_old_end:   # below the last: keep a gap
                gap = old_start - prev_old_end - 1
                start = max(old_start, prev_new_end + 1 + min(gap, 1))
            if not long_ and start == old_start:
                placed.append(('lines', b, fits, start))
                n = len(b)
            else:
                if long_:
                    lines, left = reflow([(e[1], e[2], e[3]) for e in b])
                else:
                    lines, left = None, None
                placed.append(('flow', b, (lines, left, fits), start))
                n = len(lines) if lines is not None else len(b)
            prev_old_end, prev_new_end = old_end, start + n - 1
        # the run back up if it grew past its rows
        top = min(e[1] for e in todo) if todo else 0
        low = max(e[1] for e in todo) if todo else 24
        limit = 24 if low >= 23 else max(21, low)  # (rows 23, 24: below the input line)
        over = (prev_new_end or 0) - limit
        lift = 0
        if over > 0:
            lift = min(over, top - (1 if top >= 1 else 0))
            if over > lift:
                raise ValueError('logic %d: a screen needs %d rows more than there are (rows %d..%d)'
                                 % (self.num, over - lift, top, limit))
        for kind, b, data, start in placed:
            start -= lift
            if kind == 'lines':
                for i, (e, (c, t)) in enumerate(zip(b, data)):
                    self.set(e[0], start + i, c, t)
                    after.append((start + i, c, t))
            else:
                lines, left, fits = data
                if lines is None:                   # only moved down
                    for i, (e, (c, t)) in enumerate(zip(b, fits)):
                        self.set(e[0], start + i, c, t)
                        after.append((start + i, c, t))
                    continue
                self.set(b[0][0], start, left, '\n'.join(lines))
                for e in b[1:]:
                    self.set(e[0], e[1], 0, '')
                for i, s in enumerate(lines):
                    after.append((start + i, left, s))
        if before != after:
            self.screens.append((before, after))
        return {r for r, _, t in after if t.strip()}

    def set(self, it, row, col, text):
        it[3][0] = row
        it[3][1] = col
        self.want.append((it, text))

    def commit(self):
        """The wanted texts into the messages: in place where every user of
        the message wants the same text, else a new message."""
        users = {}
        for it in self.items:
            if it[1] != 'act':
                continue
            from logic2z80 import ACTIONS
            types = next(t for n, t in ACTIONS.values() if n == it[2])
            for a, ty in zip(it[3], types):
                if ty == 'm':
                    users.setdefault(a, []).append(it)
        wanted = {}
        for it, text in self.want:
            wanted.setdefault(it[3][2], []).append((it, text))
        added = {}
        for k, lst in wanted.items():
            texts = {t for _, t in lst}
            others = len(users.get(k, [])) > len(lst)
            orig = self.messages[k - 1]
            orig = None if orig is None else text_of(orig)
            if len(texts) == 1 and not others:
                self.messages[k - 1] = next(iter(texts)).encode('latin-1')
                continue
            for it, t in lst:
                if t == orig:
                    continue
                if t not in added:
                    self.messages.append(t.encode('latin-1'))
                    added[t] = len(self.messages)
                it[3][2] = added[t]
        if len(self.messages) > 255:
            raise ValueError('logic %d: more than 255 messages' % self.num)


def apply(num, items, targets, messages):
    lay = Layout(num, items, targets, messages)
    lay.run()
    display_v(num, messages, lay.screens)
    return lay.screens


def display_v(num, messages, screens):
    """The display.v texts of DISPLAY_V_PAGES and DISPLAY_V_TEXTS into the
    messages (bytes, message k at [k - 1]); their screens to screens."""
    import textwrap
    for (n, k), t in DISPLAY_V_TEXTS.items():
        if n == num:
            screens.append(([(0, 3, text_of(messages[k - 1]))], [(0, 3, t)]))
            messages[k - 1] = t.encode('latin-1')
    for a, b, row in DISPLAY_V_PAGES.get(num, ()):
        texts = [text_of(messages[k - 1] or b' ') for k in range(a, b + 1)]
        paras, cur = [], []
        for t in texts:
            if t.strip():
                cur.append(t.strip())
                continue
            if cur:
                paras.append(' '.join(cur))
                cur = []
            paras.append('')
        if cur:
            paras.append(' '.join(cur))
        lines = []
        for para in paras:
            lines += [l.center(COLS).rstrip() for l in textwrap.wrap(para, COLS, break_on_hyphens=False)] if para else [' ']
        while len(lines) > 1 and lines[-1] == ' ':
            lines.pop()
        if row + len(lines) - 1 > LAST_TEXT_ROW:
            raise ValueError('logic %d: the page of messages %d..%d needs rows past %d' % (num, a, b, LAST_TEXT_ROW))
        m = b - a + 1
        shown = lines
        if len(lines) > m:
            lines = lines[:m - 1] + ['\n'.join(lines[m - 1:])]
        lines += [' '] * (m - len(lines))
        for i, t in enumerate(lines):
            messages[a - 1 + i] = t.encode('latin-1')
        screens.append(([(row + i, 0, t) for i, t in enumerate(texts)], [(row + i, 0, t) for i, t in enumerate(shown)]))


def report(screens_by_logic):
    """Before and after, as text: 40 and 32 columns side by side."""
    out = []
    for num, screens in screens_by_logic:
        for before, after in screens:
            rows = sorted({r for r, _, _ in before} | {r for r, _, _ in after})
            out.append('logic %d' % num)
            grid_b, grid_a = {}, {}
            for r, c, t in before:
                line = grid_b.setdefault(r, [' '] * 40)
                for i, ch in enumerate(t[:40 - c]):
                    line[c + i] = ch
            for r, c, t in after:
                line = grid_a.setdefault(r, [' '] * 34)
                for i, ch in enumerate(t):
                    if c + i < 34:
                        line[c + i] = ch
            for r in range(rows[0], rows[-1] + 1):
                b = ''.join(grid_b.get(r, [' '] * 40))
                a = ''.join(grid_a.get(r, [' '] * 34))
                out.append('%2d |%s| |%s|' % (r, b, a[:32]) + (' OVER' if a[32:].strip() else ''))
            out.append('')
    return '\n'.join(out) + '\n'

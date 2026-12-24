"""A first 6-pixel version of the SQ1 font, for the 4-colour text mode.

Reads Fonts/sq1_font.txt (8x8) and writes fonts/sq1_font6.txt (in the project): the same
format with 6-column rows, 5 for ink and the right one for spacing. A glyph
wider than 5 columns loses one column of a doubled stroke (two equal
neighbouring columns) at a time; only where there is none are the two
columns that differ least merged (OR). Narrower glyphs are centred in the 5.
The output is a draft to be touched up by hand: it is written only if it
does not exist yet (--force to overwrite).

    python tools/font6.py [--force] [--preview out.png]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, '..', 'Fonts')
INK = 5


def read_font(path, width):
    glyphs, names = {}, {}
    lines = open(path, encoding='utf-8').read().splitlines()
    for i, line in enumerate(lines):
        m = re.match(r'char:\s*\[(.*)\]\s*\((\d+)\)', line)
        if m:
            code = int(m.group(2))
            names[code] = m.group(1)
            glyphs[code] = [row[:width].ljust(width, '.') for row in lines[i + 1:i + 9]]
    return glyphs, names


def condense(rows):
    cols = [''.join(r[c] for r in rows) for c in range(len(rows[0]))]
    while cols and '*' not in cols[0]:
        cols.pop(0)
    while cols and '*' not in cols[-1]:
        cols.pop()
    while len(cols) > INK:
        twins = [i for i in range(len(cols) - 1) if cols[i] == cols[i + 1] and '*' in cols[i]]
        if twins:
            # the doubled stroke nearest the middle goes first (keeps the outline)
            i = min(twins, key=lambda i: abs(i + 0.5 - (len(cols) - 1) / 2))
            del cols[i]
            continue
        diff = lambda i: sum(a != b for a, b in zip(cols[i], cols[i + 1]))
        i = min(range(len(cols) - 1), key=diff)
        cols[i:i + 2] = [''.join('*' if '*' in (a, b) else '.' for a, b in zip(cols[i], cols[i + 1]))]
    pad = INK - len(cols)
    cols = ['.' * 8] * (pad // 2) + cols + ['.' * 8] * (pad - pad // 2) + ['.' * 8]
    return [''.join(c[r] for c in cols) for r in range(8)]


def preview(old, new, path):
    """Both fonts as they look on the TVC: a 512-mode pixel is half as wide
    as a 4-colour one; the screen is 4:3 for 512 x 240 / 256 x 240."""
    from PIL import Image, ImageDraw
    text = ['Score:194 of 202          Sound:on',
            'You see a large, black metal sphere',
            'falling out of the sky. ABCDEFGHIJKLM',
            'NOPQRSTUVWXYZ 0123456789 !?.,:;\'"-+()',
            'abcdefghijklmnopqrstuvwxyz  >push rock']
    sx, sy = 3, 5                                   # one 512-mode pixel: 3 x 5 (4:3 overall)
    w, h = 512 * sx, (len(text) * 2 * 10 + 16) * sy
    img = Image.new('RGB', (w, h), (0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 4
    for glyphs, cw, scale, colour in ((old, 8, 1, (255, 255, 255)), (new, 6, 2, (255, 255, 160))):
        for line in text:
            x = (512 - len(line) * cw * scale) // 2
            for ch in line:
                rows = glyphs.get(ord(ch))
                for r, row in enumerate(rows or []):
                    for c, bit in enumerate(row[:cw]):
                        if bit == '*':
                            x0 = (x + c * scale) * sx
                            d.rectangle([x0, (y + r) * sy, x0 + scale * sx - 1, (y + r) * sy + sy - 1], fill=colour)
                x += cw * scale
            y += 10
        y += 8
    img.save(path)


def main():
    old, names = read_font(os.path.join(FONTS, 'sq1_font.txt'), 8)
    out = os.path.join(ROOT, 'fonts', 'sq1_font6.txt')   # in the project (versioned)
    if os.path.exists(out) and '--force' not in sys.argv:
        new, _ = read_font(out, 6)
        print('font6: %s exists (kept; --force makes a new draft)' % out)
    else:
        new = {c: condense(rows) for c, rows in old.items()}
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write('# sq1_font6 - the SQ1 font in 6 x 8 cells for the 4-colour text mode\n')
            f.write('# (5 ink columns, the 6th spacing). Drafted by tools/font6.py from sq1_font.txt,\n')
            f.write('# then touched up by hand. 8 rows of 6 pixels: * = set, . = clear\n#\n\n')
            for c in sorted(new):
                f.write('char: [%s] (%d)\n%s\n\n' % (names[c], c, '\n'.join(new[c])))
        print('font6: %d glyphs -> %s' % (len(new), out))
    if '--preview' in sys.argv:
        preview(old, new, sys.argv[sys.argv.index('--preview') + 1])


if __name__ == '__main__':
    main()

# TVCAGI — Space Quest I on the Videoton TV Computer (64k)

Status (2026-12-23): **milestones 1 and 2 done** (screen with raster splits,
SQ1 pictures, 8×8 text; sprites with priority, control lines and the stack
copy, optimised 1.85×; see §14); milestone 3 steps 1–7 done (logic
compiler, AGI cycle and objects; packed views, see *Memory map*; room
units loaded from files, rooms 1 ⇄ 2, see *Room units*); milestone 4
done (messages, popups, status line, input line, parser, menus and
`set.key`; see *Text and parser*); milestone 5 (rest of the semantics)
started with the memory for all rooms. This document is the architecture and the tool
chain for the port; the numbers in it were measured from the SQ1 files in
`agi/sq1` (see *Sources*).

Build and run:
```
.\build.ps1                 # -> TVCAGI.CAS  (-StartPic n: first picture, -AutoWalk: scripted ego walk for tests)
yate run TVCAGI.CAS --frames 400 --screenshot shot.png --debug-info tvcagi.lst
python tools\pic2tvc.py --stats --preview gen\preview   # sizes + PNG of every picture
```

---

## 1. What we have

### 1.1 Folders

| Folder | What it is | Use for the port |
|---|---|---|
| `agi/sq1` | SQ1 PC data, AGI v2 (1987): `LOGDIR PICDIR VIEWDIR SNDDIR VOL.0-2 WORDS.TOK OBJECT` | the source of everything |
| `agi/ExtractAGI` | Python exporters: dir, logic (+ decompiler, analyser), messages, pic, view, sound, words, objects | base of the build tools (front end). `config.json` still points to `d:/Shared/...`: fix |
| `agi/AgiPlayer/sq1extract` | output of ExtractAGI: `pic/*_pic_raw.png` (160×168) and `*_pri_raw.png`, views as PNG per cel, `logic/*_logic.txt` (decompiled), `analysis.json` (per room: resources, objects, **crop recommendation**), `vocab.json`, `messages.json` | reference data; `analysis.json` is the seed of the room planner |
| `agi/AgiPlayer` | Woohoo AGI Player (C#, from NAGI) + games (KQ1, LSL, SQ1, SQ2) | reference interpreter for behaviour checks |
| `agi/nagi` | NAGI (C, SDL) + `docs` (AGI specs) | reference interpreter and spec |
| `agi/agikit-0.8.3` | TypeScript AGI toolkit: logic language + compiler, pic/view codecs | reference for the bytecode / pic / view formats |
| `agi/AGIextract` | C tools: `AGIlistvol`, `AGIextract`, `AGIsnd2vgm` (AGI sound → VGM for SN76489) | sound conversion reference |
| `agi/AGIStudio`, `agi/VisualAGI` | Windows editors | inspection only |
| `agi/Emu/AppleWin`, `agi/Emu/Disk` | Apple II emulator + SQ1 Apple II disks (4 × 2 sides) | look at how the Apple II port clipped the 160 px picture |
| `agi/Fonts` | SQ1 8×8 font extracted (`sq1_font.txt/.asm`), `font_to_asm.py` | text font, used as it is in 512 px mode (see 4.4) |
| `agi/TVCAGI` | the port (milestone 1, §14); the original skeleton (BASIC stub, CRTC setup, one ZX7 picture, paging helpers, unfinished IRQ) is in `backup/skeleton/`, and `definitions.a80`, `interrupt.a80`, `tvcfunctions.a80` are no longer used | |
| `TVC/Galaxian` | finished TVC game: own IRQ (frame counter, sound), compiled sprites drawn with `PUSH` and SP tricks, tone/noise sound, `build.ps1` + Python asset tool | patterns to copy: IRQ, SP blits with short DI windows, sound, build script |
| `YATE` | emulator, CLI and MCP server; expansions HBF (floppy), SDDual/NanoSD/SDCart, MegaCart (64 × 16 KB at `$C000`, page register written at cart `$3C00-$3FFF`), GameCard and SoundMagic (SN76489) | test platform; per-scanline rendering already supports raster mode splits |

The YATE MCP server is registered with `--folder D:\Projects\Retro\TVC\Galaxian`
only: it refuses to load `TVCAGI.CAS`. Milestone 1 was tested with the YATE
CLI (`yate run`); for interactive tests re-register the server with
`--folder D:\Projects\Retro\TVC\agi\TVCAGI` as well.

Note on the skeleton: its CRTC table sets R1 = 80 characters and R6 = 50 rows,
i.e. a **160 × 200** 16-colour screen (80 bytes/line, 16000 bytes of VRAM),
the full AGI geometry in overscan. This plan follows the 128 px decision; see
decision D1 at the end, the column map (4.3) makes the width a build parameter.

### 1.2 SQ1 in numbers

| Resource | Count | Size (AGI) | Notes |
|---|---|---|---|
| Logic | 101 | 176.5 KB | 71.5 KB bytecode + 104.8 KB messages (encrypted text) |
| Picture | 73 | 111.9 KB | vectors; rendered 160 × 168 |
| View | 238 | 216.6 KB | 1652 cels, biggest 115 × 70; 351 KB if unpacked to 4 bpp |
| Sound | 50 | 19.2 KB | most < 300 B; 4 voices (3 tone + noise), SN76489 style |
| WORDS.TOK | | 4.8 KB | parser vocabulary |
| OBJECT | | 331 B | inventory |

Measured for the TVC formats:
- Picture, clipped to 128 × 168, TVC 16-colour bytes, ZX7 (`pic2tvc`, all
  73): 1.2 KB average, 2.7 KB worst (picture 27), 85.6 KB in all.
- Priority/control screen as row RLE over 160 columns, `(length, value)`
  byte pairs + row table (`pic2tvc`): 2.2 KB average, 5.5 KB worst, 155 KB
  in all — more than the pictures; a denser run format (or ZX7 on disk,
  unpacked into the room area) is worth trying when rooms are packed.
- Global part (logic 0 and the logics it calls: 0, 92, 95, 98, 99, 100, 104):
  5.2 KB bytecode + 12.6 KB messages (logic 0 alone 6.5 KB of them).
- Per room (86 rooms; room logic + its own sub-logics + views it may load):
  average 1.45 KB bytecode, 2.2 KB messages, 13.5 KB views unpacked;
  worst rooms (53, 57): ~5 KB bytecode, 7.3 KB messages, 21–22 views
  (~37 KB unpacked).
- Crop recommendation from `analysis.json`: 50 rooms crop 16 px both sides,
  18 crop the right 32 px, 11 crop the left 32 px, **22 conflict** (objects or
  exits on both edges).
- Commands that matter for the design: `add.to.pic` 48, `draw.pic` 76,
  `show.pic` 75, `load.view` 319 but `discard.view` only 3, `display` 279,
  `print.at` 2, `text.screen` 8, `shake.screen` 12, `said` 1230,
  `call` 152, `configure.screen(1, 22, 0)` (status row 0, play field from row
  1, input on row 22).

Conclusion: the views decide the memory budget, not pictures or code. A room
cannot hold all the views it may ever load; views must be loaded on demand
(as AGI itself does) and kept in a compact run-length form that is drawn
directly.

---

## 2. Target machine (what the design leans on)

- Z80 at 3.125 MHz, 312 lines × 200 T-states a frame (62 500 T), 50 Hz.
  VRAM accesses are stretched: draw into normal RAM, write VRAM once.
- TVC 64k: U0–U3 (4 × 16 KB) + 16 KB video RAM. Paging port `$02`
  (mirror at `$0003`, the system IRQ restores paging from it):
  - LAP0 `$0000`: SYS / CART / U0 / U3 / VID — U0 must stay here while IRQs are on
  - LAP1 `$4000`: U1 / VID
  - LAP2 `$8000`: VID / U2
  - LAP3 `$C000`: CART / SYS(EXT ROM) / U3 / IOMEM (disk ROMs live here)
- Video: 64 bytes per line at the default R1 = 64. Mode in port `$06`
  bits 0–1 (bits 2–5 are the **sound volume**: every mode write must keep
  the volume bits, keep a shadow byte). 16-colour pixel byte:
  `P0I P1I P0G P1G P0R P1R P0B P1B` — left pixel mask `$AA`, right `$55`;
  colours are direct IGRB, so there are two blacks and **no dark grey**.
  2-colour (512 px) mode: 8 pixels a byte, MSB left, pixel 0/1 → palette
  registers `$60`/`$61`; the palette can be rewritten at any split.
- Interrupt: the 6845 cursor interrupt, once a frame at the cursor address
  (R14/R15), shared latch with the sound timer, acknowledge `OUT ($07)`.
  Several splits a frame = reprogram R14/R15 inside the handler.
- Sound: one tone channel, 12-bit pitch (`$04`/`$05`), 4-bit volume
  (`$06` bits 2–5).
- SN76489 cards: GameCard (port `$x0`, enabled by bit 3 of its page register
  `$xF`), SoundMagic (`$x0`/`$x1`).
- Storage: HBF floppy, SD cards (SDDual, NanoSD, SDCart) through their ROM at
  `$C000`; later MegaCart 1 MB ROM.

---

## 3. Overall architecture

```
 build time (PC, Python)                              run time (TVC)
 ─────────────────────────                            ─────────────────────────────
 sq1/VOL.*  ─► extract ─► room planner ─► converters ─► room units  ─┐
                  │            │  (manifest.json:                    │  loader (disk / cart)
                  │            │   crop, cuts, budgets)              ▼
                  │            ├─► pic → ZX7 visual + priority RLE   room area (U1+U2)
                  │            ├─► views → TVC run-length cels       view heap
                  │            ├─► logic → Z80 asm (compiler)        compiled logic
                  │            ├─► messages → packed text            messages
                  │            └─► sounds → tone / SN streams
                  └─► words, objects, font ─► global unit ─────────► resident (U0, U3)
 engine/*.a80 ──────────────────── sjasmplus ────────────────────────► engine (U0, U3)
```

The engine is a hand-written Z80 runtime (the "interpreter services"); the
game scripts are compiled to Z80 that calls it. The simulation (positions,
motion, priority and control checks) runs in **original AGI coordinates**
(160 × 168); only drawing maps x to the screen. That keeps every script and
every `if (posn(...))` test unchanged, whatever was cropped.

---

## 4. Screen

### 4.1 Layout (CRTC: 4 lines per character row, 48 rows = 192 lines)

| Lines | Char rows | Mode | Contents |
|---|---|---|---|
| 0–7 | 0–1 | 2-colour, 512 px | status line (score, sound) / menu bar |
| 8–11 | 2 | 2 → 16 split | black guard row |
| 12–179 | 3–44 | 16-colour, 128 px | play field, 168 lines |
| 180–183 | 45 | 16 → 2 split | black guard row |
| 184–191 | 46–47 | 2-colour, 512 px | input line (`>` prompt) |

- 192 lines use 12 288 bytes of VRAM: **4 KB of VRAM stay free**
  (`VID:$3000-$3FFF`) for the popup save area.
- Two cursor interrupts a frame: at row 2 switch to 16 colours, at row 45
  switch to 2 colours (that mode holds through the bottom, the vertical
  blank and the status line). The handler reprograms R14/R15 for the next
  split, and at a split into a text band also writes that band's palette
  register `$61`. Byte 0 is black in both modes (rule: **palette `$60` is
  always black**), so a mode or palette switch that lands anywhere in the
  guard row is invisible; this absorbs the interrupt latency and short DI
  windows (see 5.4).
- The text height is a parameter: an 8×10 font in 12-line bands (10 + 2
  spacing) gives 12 + 4 + 168 + 4 + 12 = 200 lines (3.2 KB VRAM free); only
  the band heights, the split rows and the font table change.
- The same handler: frame counter, AGI clock (v11–v13), the 1/20 s AGI tick
  (2.5 frames: alternate 2 and 3), keyboard matrix scan (the ROM's own scan is
  gone with our handler), joystick, sound step.

### 4.2 Colours

AGI EGA → TVC IGRB: 0–7 map to the dark set (brown = dark yellow), 9–15 to
the bright set. Dark grey (8) has no TVC colour: pictures are pre-rendered,
so the converter dithers it (black/light grey checker) for free; in views it
becomes light grey or black per view (a manifest option).

Text bands have two colours each: `$60` black always, `$61` per band, set by
the split interrupt. Light areas (status bar, box background) are drawn as
set bits with the text as clear bits, so they need no palette change.
- status line and input line: `$61` = white (both, so no split is needed in
  the vertical blank to change it);
- popup band: `$61` = white — the AGI box's dark red frame becomes black;
- coloured text (`set.text.attribute` with white 15, green 2 or cyan 3 on
  black, only in logics 11, 13, 37, 106, 111): `$61` = that colour for the
  band. One text colour per band, which is how SQ1 uses it.

### 4.3 128 px out of 160: the column map

Each room gets a column map from screen x (0–127) to AGI x (0–159), chosen
in the manifest:
- `crop_left 32` / `crop_right 32` / `crop_both 16` — a plain offset.
- `cut a..b` — a corridor band removed from the middle (or several bands);
  the picture converter drops those columns, objects inside a band are not
  drawn, an object over a band edge is drawn in two parts.
- `pan` — for conflict rooms where nothing else works: two offsets and an
  ego-x threshold; crossing it redraws the picture with the other offset
  (the room keeps its full 160-wide ZX7 picture for this, ~1 KB more).

The planner proposes a map from `analysis.json` (edge objects, exits,
`position`/`move.obj` targets) and from the picture (runs of identical
columns = corridor), a human confirms it in `manifest.json`, and a preview
PNG per room shows the result. Motion, `posn` tests, control lines, horizon
and edges all stay in AGI coordinates, so a cut only changes what is seen.
Edge exits (`v2` border codes) still trigger at the AGI edges 0/159, which
are on screen with every offset mode once the map keeps the exit side.

### 4.4 Text: status, prompt, popups

- 2-colour 512 px mode with the **SQ1 8×8 font** (`Fonts/sq1_font.txt`, 95
  glyphs, already in this format: 8 bytes a character, MSB left). A glyph row
  is one byte, a character cell one byte wide: printing is 8 `LD`s (or `CPL`
  for inverse) with the line stride, no shifting, no colour expansion.
  64 columns fit across the screen.
- AGI's 40-column layout is kept in a **centred 40-column area**
  (columns 12–51, x = 96–415): `display(row, col, ...)` (SQ1 uses up to
  column 28), `print.at`, the status line text and the input line map
  `col → col + 12`. The status bar fill and the band background span the
  full 512 px.
- Popup (`print`, message boxes): messages are word-wrapped at run time,
  so boxes are wrapped **wider than AGI's ~30 columns (up to ~56)**: fewer
  text lines, a shorter band, less of the play field covered. Text rows
  cannot be mixed with 16-colour pixels on one line, so the box's lines
  become a full-width 2-colour band (rounded to 4-line character rows, a
  black guard row above and below):
  1. copy those VRAM lines to the popup save area (free VRAM 4 KB + the
     compose buffer → ~110 lines);
  2. convert the band in place through a table: one 16-colour byte (2
     pixels) → one 512 px byte (8 pixels, 4 per original pixel), a dither
     pattern by brightness (two 256-byte tables, even/odd lines): the
     picture stays visible beside the box as a dimmed monochrome image;
  3. add a split pair (with the band's `$61`) to the interrupt list (4
     splits that frame), draw the box and text;
  4. on close copy the lines back and drop the splits.
  A box taller than the save area falls back to the redraw path (4.5).
- `text.screen` (inventory, help): the whole screen in 2-colour mode, no
  splits, CRTC R6 = 50 (200 lines = AGI's 25 text rows, 12.8 KB VRAM);
  `graphics()` then restores R6 and redraws: unpack the room's ZX7 picture
  again (kept in the room unit), replay the `add.to.pic` list, redraw the
  objects.

### 4.5 Picture redraw

`draw.pic`/`show.pic` (76/75 uses, several pictures per room for close-ups)
unpack a ZX7 picture straight into VRAM (play field rows, clipped by the
column map at build time) and its priority RLE into the room area. The
compressed pictures of the room stay in memory (~1 KB each) so `graphics()`
and `pan` can redraw without the disk.

---

## 5. Sprites (animated objects)

### 5.1 Data

- **Priority/control map**: per row RLE over the full 160 columns, with a
  row offset table (1.9 KB average). Control lines (0 = blocked,
  1 = conditional block, 2 = water, 3 = signal) are kept in the same runs;
  the converter also stores the "effective priority" under control pixels,
  so drawing never has to scan downwards as AGI does.
- **Cels**: TVC run-length format close to AGI's: per row a list of
  `(colour, length)` nibble runs, transparent runs skip, row end marker,
  plus a row offset table (to start at a clipped top row). Colours already
  remapped to IGRB, **mirrored loops generated at build time** (AGI's
  mirror flag disappears; ~11 % more data). Size ≈ AGI size + mirrors,
  ~0.6 of unpacked 4 bpp. A run of colour c becomes `(c·$11)` pattern
  bytes masked with the pixel masks, so long runs draw fast and odd x needs
  no pre-shifted copies.
- Per object: AGI object table fields (x, y, view/loop/cel, priority, step,
  motion, flags) + a **background save buffer** (w × h bytes of the last
  drawn cel rectangle) from a pool (~3 KB).

### 5.2 Two lists (as AGI)

- *Static* objects (`stop.update`, and `add.to.pic` done at run time) are
  part of the background once drawn.
- *Updating* objects are erased and redrawn each cycle in priority (y)
  order.

### 5.3 One cycle of drawing

```
dirty = union of old and new rectangles of every updating object that
        changed (cel, position, priority, visibility), grown to include
        any updating object that overlaps it (transitive)
for each dirty rectangle (byte aligned, clipped by the column map):
  1. read the VRAM rectangle into the compose buffer (only read of VRAM)
  2. erase: put back each affected object's saved background, in reverse
     drawing order  -> compose buffer = pure background
  3. draw: for each affected object in priority order
       save the background under its new rectangle into its save buffer
       draw its cel: pixel drawn if colour != transparent and
       object priority >= priority map (per run: mask table x priority)
  4. blit the compose buffer to VRAM with stack operations
```

The background exists only in VRAM and in the save buffers, as specified.
The compose buffer is sized for the largest dirty rectangle the game needs
(planner reports it; ego 7 × 33 px gives ~6 bytes × 35 lines); a bigger
area is processed in horizontal strips.

### 5.4 Stack blit

As in Galaxian: `LD SP,src / POP ×n / LD SP,dst / PUSH ×n` per row (or
unrolled `POP`/`PUSH` with the row stride added), interrupts off only for
one row at a time (≤ 600 T ≈ 3 lines); the guard rows of 4.1 hide the
latency this adds to a split. Rows are blitted top-down from right after
the beam has passed them where possible (the frame counter gives the beam
phase) to avoid tearing.

### 5.5 Cost estimate

Compose + draw ~80–120 T a byte, blit ~12 T a byte. Ego walking: ~200 bytes
→ ~25 000 T, under half a frame. AGI "normal" speed gives 2.5–5 frames per
cycle, so 6–10 moving objects fit; big close-up cels are mostly static and
drawn once.

### 5.6 `add.to.pic`

48 uses. The planner checks each: unconditional in the room's first cycle →
**baked into the picture and priority map at build time**. Conditional →
run time: drawn into VRAM through the compose path, its priority rectangle
written into the RLE map (rebuild the touched rows), and the call logged
for `graphics()` and save/restore (AGI keeps the same log).

---

## 6. Logic compiler (AGI bytecode → Z80)

Input: the raw logic bytecode (not the decompiled text). Output: one
sjasmplus `.a80` per logic, assembled into its room unit.

- Variables v0–v255 at a page-aligned table: `LD A,(VARS+n)`; flags as 32
  bytes: `LD A,(FLAGS+n/8) / BIT n%8,A`.
- `if` with `||`, `!`, nesting → straight Z80 compares and short-circuit
  jumps; `goto`/`else` → `JP`/`JR`.
- Small actions inline (`assignn`, `assignv`, `increment` saturating at 255,
  `decrement` stopping at 0, `addn/subn`, `set/reset/toggle`, flag tests);
  everything else `CALL ACT_xxx` followed by the arguments in `DB` bytes
  (the routine reads them through the return address) — native speed for
  the per-cycle work, compact for the rare.
- `said(...)`: `CALL T_SAID / DB n / DW word groups`; the room's `said`
  blocks only run when an input line is waiting (AGI flag 2 not set), so a
  table form costs no speed.
- `new.room` restarts the cycle from the engine (resets SP), as AGI stops
  the current logic there. `call(n)` / `call.v` go through the room's entry
  table; logic 0 and the global logics are resident.
- Indirect forms (`*.v`) use the same routines with a variable lookup.
- Messages: decrypted at build time ("Avis Durgan"), packed per logic with a
  small dictionary (common words/pairs, ~55–60 %), unpacked into a line
  buffer when shown; `%v`, `%s`, `%m`, `%w`, `%o` expanded at run time.
- Sizes: target ≤ 1.5 × bytecode → logic 0 ~6 KB, average room ~2.2 KB.
- Unknown/unused commands are reported at build time, not at run time.

---

## 7. Engine modules (Z80, hand written)

| Module | Job |
|---|---|
| `irq` | splits, frame/AGI ticks, clock, keyboard + joystick, sound step |
| `cycle` | AGI main loop: input → logic 0 (→ room logic) → motion → animate → draw → status/flags housekeeping |
| `object` | object table, `animate.obj`, `set.view/loop/cel`, cycling (normal/end.of.loop/reverse), `position`, `stop/start.update` |
| `motion` | `move.obj`, `follow.ego`, `wander`, ego by keys/joystick, step size/time, horizon, `block`, control lines, edge detection (v2/v5), `ignore.objs/blocks/horizon`, collisions |
| `sprite` | 5.3: dirty rectangles, compose, cel draw with priority, save buffers, stack blit |
| `pic` | ZX7 into VRAM, priority RLE, `add.to.pic`, `graphics()` redraw |
| `text` | 8×8 font in 512 px mode, band palettes, status line, input line editing, `display`, popups, `text.screen` |
| `parser` | words dictionary, synonym groups, `said` matching (`anyword`, `rol`) |
| `menu` | `set.menu`, menu bar on the status line, `set.key` controllers |
| `inventory` | `OBJECT` names, `show.obj`, inventory screen |
| `save` | save/restore/restart (vars, flags, objects, strings, `add.to.pic` log) to disk |
| `sound` | tone player (internal), SN76489 player (card), `sound/stop.sound` + done flag |
| `loader` | room units, view-on-demand, the DOS (or MegaCart paging) trampoline |
| `util` | ZX7 (`dzx7_turbo`, already in the skeleton), multiply tables, paging |

Rarely used modules (inventory screen, save/restore, menu, `get.string`,
help) can be overlays loaded into the view heap while the game waits for
the player, if the resident budget overflows.

---

## 8. Memory (disk version)

Paging while the game runs: LAP0 U0, LAP1 U1, LAP2 U2, LAP3 U3. VRAM is paged
into LAP2 only for blits and text (so blit code and the compose buffer live
outside `$8000-$BFFF`); the disk ROM is paged into LAP3 only inside the
loader (so disk data lands in U1/U2, never U3; resident U3 data is staged
through U2 at boot).

| Area | Size | Contents (estimate) |
|---|---|---|
| U0 `$0000-$19FF` | 6.5 KB | system variables, stack, DOS workspace (what the disk ROM needs must be measured; reclaim the BASIC part) |
| U0 `$1A00-$3FFF` | 9.5 KB | engine core: irq, cycle, sprite, pic, motion, loader, ZX7, keyboard |
| U3 `$C000-$FFFF` | 16 KB | engine part 2 (text, parser, menu, sound) ~4.5 KB, logic 0 + globals ~6 KB, vars/flags/objects/strings ~1.5 KB, words ~3.5 KB, font 760 B + dither tables 512 B (outside LAP2: read while VRAM is paged in) |
| U1+U2 `$4000-$BFFF` | 32 KB | **room area**: room code + sub-logics, packed messages, picture(s) ZX7, priority RLE, then the **view heap** (ego view first) |
| VID `$3000-$3FFF` | 4 KB | popup save area |
| (inside the above) | ~5 KB | compose buffer + save-buffer pool (U3 or U0, outside LAP2) |

Things that do not fit and how they are handled:
- **Global messages** (12.6 KB raw, ~7 KB packed): first choice in the room
  area's top as a fixed block; if the budget fails, logic 0's messages are
  read on demand from the global file (fine on SD, slow on floppy).
- **Views**: room init loads what the room logic loads unconditionally;
  later `load.view` reads from the room file into the heap; when the heap is
  full, views not used by any object are evicted (LRU). The planner
  simulates each room's worst case and fails the build if a room cannot
  hold its simultaneous views.
- The budget table above is an estimate; the first deliverable of the
  planner is the real per-room table.

MegaCart version: engine part 2, all room code, messages, pictures and views
are in ROM pages mapped at `$C000` (page register at cart `$3C00-$3FFF`).
Room code is assembled a second time at `ORG $C000`; RAM keeps only state,
the priority map, the compose and save buffers and the ego view. U3 then is
only reachable by paging (cart and U3 share LAP3), so RAM data the room code
touches goes to U0–U2. 1 MB holds the whole game uncompressed several
times over.

---

## 9. Load units and files

- `SQ1` (BASIC stub + boot loader, `.CAS` on the disk), `ENGINE.BIN`,
  `GLOBAL.BIN` (logic 0 + globals, words, objects, font, ego view,
  global messages).
- `R<nnn>.BIN` per room: header (offsets/lengths) + always part (room logic
  and its sub-logics, messages, pictures, priority RLE) + view part (each
  view a separately loadable block, offset in the header) + sounds.
- Room change: fade/clear the play field, keep status/prompt, load the
  always part, unpack the picture, start the room logic (`v0` = room).
- To find out: the DOS / SD card file API of the TVC (open, read, **seek**,
  write for saves). If there is no seek, each view block becomes its own
  file (`R053V12.BIN`).

---

## 10. Sound

AGI sound resource: up to 4 voices, notes of `(duration in 1/60 s,
SN76489 divider, attenuation)`; the PC speaker plays voice 0 only.

- **Internal (PC speaker equivalent)**: voice 0 → TVC pitch
  `p = 4096 − round(195 312.5 / f)` with `f = 3 579 545 / (32 · divider)`,
  attenuation → 4-bit volume, durations re-timed from 60 Hz to 50 Hz with
  error carry; played one step a frame from the interrupt, written through
  the port `$06` shadow so the raster splits keep the volume.
- **SN76489 card** (GameCard / SoundMagic): all 4 voices, a per-frame
  register-write stream at 50 Hz, dividers rescaled if the card's clock is
  not 3.58 MHz. `AGIsnd2vgm.c` is the reference for parsing.
- Sound done → set the flag given to `sound(n, f)`. Card and port chosen at
  start (detect the card ID on port `$5A`, else internal).

---

## 11. Tool chain (Python 3, one `build.ps1` like Galaxian)

| Tool | In | Out |
|---|---|---|
| `agiread.py` | `sq1/*` | one in-memory model of all resources (from ExtractAGI's readers; replaces its PNG round trip) |
| `planner.py` | model + `analysis.json` heuristics | `manifest.json` per room: column map, baked `add.to.pic`, resident views, budget report; `--preview` PNGs |
| `pic2tvc.py` | pictures + manifest | ZX7 visual (TVC bytes, dithered dark grey, clipped), priority/control RLE (160 wide) |
| `view2tvc.py` | views | TVC run-length cels, mirrored loops, loop/cel tables |
| `logic2z80.py` | logic bytecode | `.a80` per logic + entry tables, packed messages, list of used commands |
| `words2tvc.py` | `WORDS.TOK`, `OBJECT` | packed dictionary, inventory names |
| `snd2tvc.py` | sounds | internal tone streams, SN76489 streams |
| `font2tvc.py` | `Fonts/sq1_font.txt` | 8×8 font (from `font_to_asm.py`; an 8×10 variant adds the spacing rows), popup dither tables |
| `zx7` | binary | ZX7 (Einar Saukas' compressor; the skeleton's picture was made with it, the exe is not in the folder yet) |
| `pack.py` | assembled units | room files, disk image / SD folder, MegaCart 1 MB image |
| sjasmplus, TVCTape | | already in `TVCAGI` |

Tests:
- Unit images per converter (PNG of what the TVC will show, from the same
  bytes).
- YATE MCP: load, run, screenshot, read `VARS`/`FLAGS` by symbol; a
  walkthrough script (typed commands with checkpoints on score v3 and room
  v0) replayed against each build.
- Behaviour reference: NAGI / Woohoo AGI Player on the PC with the same
  input script; compare room, score and flags at checkpoints.

---

## 12. Milestones

1. **Screen**: status / play field / prompt with the two raster splits,
   room 1 picture from ZX7 clipped by its column map, 8×8 text in 512 px
   bands with per-band palette. Tools:
   `agiread`, `pic2tvc`, `font2tvc`, `zx7`.
2. **Sprites**: ego walking in room 1 with keys (hand-written test driver):
   compose buffer, priority RLE, save buffers, stack blit, control lines.
   Tool: `view2tvc`.
3. **Compiler + core**: logic 0 + one room compiled and running;
   `new.room` between two rooms loaded from disk (HBF and SD in YATE).
4. **Text and parser**: input line, `said`, popups with the band, status
   line, menus.
5. **Rest of the semantics**: all motion types, cycling, `add.to.pic`,
   inventory, save/restore, `shake.screen`.
6. **Sound**: internal and SN76489.
7. **Whole game**: planner budget green for all 86 rooms, column maps (done, section 18)
   checked, walkthrough passes, timing.
8. **MegaCart build**.

---

## 13. Decisions to make

- **D1 — width**: 128 px with cropping (this plan), or the skeleton's
  160 × 200 overscan screen (R1 = 80: no cropping, 80 text columns in 640-px
  2-colour mode, but 15–16 KB VRAM, no free VRAM, 80-byte line stride,
  and the edges may be cut on a real monitor).
- **D2 — text** (decided 2026-12-22): 512 px 2-colour mode, SQ1 8×8 font,
  AGI's 40 columns centred, popups wrapped up to ~56 columns, `$61` per band.
  Still open: 8×8 in 8-line bands (192 lines) or 8×10 in 12-line bands (200
  lines, better on a TV, popups 50 % taller per text line) — try both in
  milestone 1.
- **D3 — global messages**: resident packed, or read on demand.
- **D4 — conflict rooms** (22): cut bands, `pan`, or manual offsets — per
  room in the manifest after the preview.
- **D5 — DOS**: which card(s) first (HBF floppy, an SD card); depends on the
  file API (seek).

## 14. Progress

### Milestone 1 — screen (done 2026-12-22)

Files:
| File | What it does |
|---|---|
| `tvcagi.a80` | demo main: paging (VRAM at `$8000`), CRTC (R6 = 48, R7 = 60), status and input bands, picture viewer: Right/Space next, Left previous |
| `engine/defs.a80` | ports, paging values, screen layout, split positions, keyboard bits |
| `engine/irq.a80` | IM 1 handler at `$0038` walking the split list (mode, `$61` ink, next cursor, frame flag); `WAIT_FRAME` |
| `engine/text.a80` | `PRINT_AT` (8×8 glyph = 8 byte writes, `TEXT_INVERSE` for the status bar), `FILL_LINES`, `PRINT_NUM3` |
| `engine/zx7.a80` | `dzx7_turbo` (from the skeleton) |
| `tools/agiread.py` | directories, VOL resources, picture renderer (AGI specs line algorithm, ScummVM fill/pen rules) |
| `tools/zx7.py` | optimal ZX7 packer (numpy; ~0.2 s a picture) + decoder for round trips |
| `tools/pic2tvc.py` | column map, EGA → IGRB (dark grey dithered), TVC 16-colour bytes, ZX7, priority RLE, previews, `gen/pics.a80` |
| `tools/colcheck.py` | the column maps against the logics: what each room must show (positions, moves, `add.to.pic`, `posn` boxes, by `v0` conditions), the offsets that show it, `--room N`, `--sheet out.png` (section 18) |
| `tools/font2tvc.py` | `Fonts/sq1_font.txt` → `gen/font.a80` |
| `manifest.json` | default column map + one per picture from `analysis.json` (conflict rooms: offset 16 for now) |
| `backup/skeleton/` | the original skeleton sources |

Checked in YATE (`yate run`, also with `--clock-stretching`):
- the two splits land in the guard rows: status band lines 0–7, black 8–11,
  play field 12–179 (a picture with a full-width top row shows it on line
  12), black 180–183, input band 184–191;
- unpacking a picture into VRAM takes ~480 000 T (~0.15 s) with clock
  stretching;
- the renderer matches ExtractAGI's visual screens on all 73 pictures (one
  pixel apart in picture 28). Their priority screens differ where ExtractAGI
  fills the priority screen on its own; ours follows AGI (with both screens
  on, the visual screen decides; a white fill does nothing).

Seen on screen: SQ1's brown becomes the TVC's dark yellow (olive), the
nearest colour the TVC has.

Not done in this milestone: the 8×10 text variant (D2), measuring the real
interrupt latency margin inside the guard row (the theory: interrupt at the
right edge of line 7, mode written ~90 T later, so ~3.5 lines are spare).

### Milestone 2 — sprites (done 2026-12-22)

Cursor keys walk the ego (view 0) while held; a second object (also view 0)
walks left and right and turns where it is blocked; Space shows the next
picture. The input band shows the ego's AGI x and y.

Files:
| File | What it does |
|---|---|
| `tools/view2tvc.py` | views → `gen/views.a80`: per cel `w, h, transparent colour`, rows of `colour<<4 \| length` runs ending in 0 (trailing transparent run left out), IGRB colours, AGI's mirrored loops written out flipped |
| `tools/agiread.py` | + `decode_view` |
| `tools/pic2tvc.py` | + priority RLE packed with ZX7 (`gen/pri_NNN.zx7`), 8-byte `PIC_TABLE` entries (visual, priority, number, column offset, ego start x/y), `PRI_MAX` |
| `engine/sprite.a80` | object table, `SPRITE_UPDATE` (dirty rectangle, screen → compose buffer, saved backgrounds back in reverse order, save + draw in order), `DRAW_CEL` (priority test per pixel against `PRI_SPAN`), `PRI_SPAN_FILL` (one row of the priority RLE for x..x+w-1), `SPRITE_BLIT` (stack copy, or LDI with `-DBLIT_STACK=0`) |
| `tvcagi.a80` | test driver: `EGO_STEP`, `WALKER_STEP`, `TRY_MOVE` (picture edges, horizon 36, control 0/1 under the baseline block), loops 0 right / 1 left / 2 down / 3 up, cel cycling |

Memory: compose buffer `$C000–$E9FF` (U3, 168 × 64, same stride as the
screen so a compose address and its screen address differ by a constant),
`PRI_SPAN` `$EA00`, 4 save buffers of 768 bytes; the unpacked priority data
(`PRI_BUF`) sits in the program. (Layout after the optimisation: below.)

Checked in YATE:
- the ego goes behind the bed in picture 1 (priority 12 there; ego priority
  from y), the second object hides in the priority-15 band at the bottom,
  overlapping objects are restored and redrawn correctly, no trails;
- the column offset works (picture 53, offset 32: an object left of AGI
  x 32 is clipped);
- stack copy and LDI copy give the same screen. The blit runs right after
  the interrupt of line 180, which leaves ~140 lines before the play field
  starts again; one blit of the test (≤ 30 bytes × 33 rows) takes ~11 000 T
  (~56 lines).

Found on the way: in the stack copy, byte 0 of each 14-byte chunk travels
in AF, and `ADD IX/IY,SP` change F before the `PUSH AF`; the popped AF is now
parked in AF'.

### Sprite optimisation (done 2026-12-22)

Benchmark: updates 3–42 of the `-AutoWalk` script (two objects, both
moving), with clock stretching, timed with `yate debug` (run to the routine,
`ret`, compare `clock`):

| Engine | `SPRITE_UPDATE` avg | max | `SPRITE_BLIT` avg |
|---|---|---|---|
| milestone 2 (one union rectangle, per-pixel cels) | 168 800 T | 180 300 T | 19 100 T |
| now | 91 500 T | 100 900 T | 20 800 T |

What changed:
- **groups instead of one union**: a changed object plus everything whose
  drawn or new rectangle overlaps the group's rectangle; untouched objects
  stay untouched, far apart objects are separate groups with separate blit
  rectangles (`BLIT_LIST`);
- **the compose buffer mirrors the play field**: a picture is unpacked into
  it and copied to the screen once (`SHOW_PICTURE`), so an update no longer
  copies the screen into it (no VRAM reads at all during an update);
- **AGI draw order**: members are drawn by y (far first); saved backgrounds go
  back in the reverse of the order they were last drawn (`DRAW_ORDER`), so
  objects that change places in depth restore correctly;
- **priority block map**: the priority data starts with 168 × 10 bytes
  (lowest << 4 | highest priority per 16 columns). One or two lookups per
  row decide: object priority ≥ highest → fast row, < lowest → row
  skipped, else pixel by pixel against `PRI_SPAN` (also for objects that
  cross a screen edge);
- **fast rows**: the compose address and the pixel parity run through the
  row; opaque runs write whole bytes (`COLOUR16[c << 4]`), half bytes only
  at the ends; the run pointer lives in HL';
- save/restore and the narrow part of the stack blit use the unrolled
  `LDI_CHAIN` instead of `LDIR`.

Check: `tools/spritecheck.py` composes the picture and the objects as AGI
does (priority per pixel, far objects first) and compares with a VRAM dump.
At six moments of the walk (overlapping objects, an object behind the bed,
one clipped at the right edge) 0 bytes differ.

Where the time goes now (one update, two objects): `DRAW_CEL` ~31 000 T per
7×33 cel (~940 T a row), save + restore ~10 000 T per object, group
bookkeeping ~13 000 T. The ego's rows have 1.9 opaque runs of 1.7 pixels
and 1.2 transparent runs on average, so decoding the runs costs more than
writing the pixels.

Next step was a byte-wise cel format for chosen views: done, see "Byte
cels" below.

AGI moves objects once a cycle (10 a second at normal speed, 20 at fast):
at ~1.5 frames per two-object update there are ~3.5 frames a cycle left
for the logic at normal speed.

### Sprites that animate in place (done 2026-12-22)

Room 1's test objects (manifest `demo_objects`, set up from `PIC_OBJECTS`):
the ceiling lights (view 12, 11×2, priority 15, like the room's `o8`) and
the door (view 3, 7×46, `o2`'s place) cycle their cels every second step
without moving.

- **No save for an unmoved object alone in its group**: the restore has
  just put its saved background back, so the save buffer is still right
  (`GROUP_ALONE`, rectangle unchanged). Saves ~6 300 T per door frame.
- **What is known about the place is kept per object** (`O_FX/FY/FH/FW`,
  `O_FMODE`): where the cel was drawn last time and what was found there.
  - priority 15, or every row was fast there with the same priority → all
    rows drawn fast without any look (the lights);
  - the second draw at the same place builds a cache after the save data
    in the object's save buffer: per row a class byte (0 fast, 1 hidden,
    2 mixed) and, for mixed rows, the priorities under the cel; later
    draws read the class and copy the priorities instead of walking the
    priority runs (`DC_CACHE_FITS`: only if it fits in the 768 bytes);
  - another place → remembered, rows decided as before.
- **Exact row decisions**: where the 16-column block map is not sure, the
  exact priority span of the row decides (fast, hidden or mixed) before
  falling back to pixel by pixel. At the door the block includes the wall
  at x 140+, so all 46 rows were "mixed" by the blocks; exactly, most are
  fast.

Measured (`yate debug`, clock stretching; `-DNO_STILL` switches the
shortcuts off, `-DSTILL_TEST` stops the ego and the walker):

| | without | with |
|---|---|---|
| door `DRAW_CEL` (per frame) | 118 000 T (before the exact rows), 86 000 T | 47 000 T |
| only the lights and the door animate: update, max | 136 900 T | 95 200 T |
| 40-update walk benchmark with all four objects: avg / max | 167 200 / 251 600 T | 140 400 / 209 200 T |

All checks with `tools/spritecheck.py` (now with views from the symbol
file, 32-byte objects): 0 bytes differ at five moments with four objects.

What still cost: the door's rows are nearly opaque but change colour
every 1.5 pixels (2.3 runs a row), so decoding runs dominated there too.

### Byte cels (done 2026-12-22)

Views listed in manifest `byte_views` (now 0, 3, 12) are written by
`tools/view2tvc.py` as screen bytes instead of runs:

- Cel: `db w, h, $80 | table`, `dw` size of the even rows, then every row
  as `(w + 1) / 2` screen bytes for an even screen x, then every row as
  `w / 2 + 1` bytes for an odd x (shifted by a pixel at build time). So no
  shifting at draw time, and no separate mask: transparent pixels hold the
  cel's transparent colour, and a 256-byte table per transparent colour
  gives for any byte the screen bits to keep. Bit 7 of the third header
  byte tells byte cels from run cels.
- Only three transparent colours occur in all of SQ1's views (TVC 0, 5, 2),
  so at most three tables. `BYTE_MASKS_INIT` builds them at start at U3
  `$F800` from `BYTE_TABLE_COLOURS`, so they take no program memory.
- Drawing a byte: no transparent pixel → store; all transparent → skip;
  otherwise `((screen ^ data) & keep) ^ data`. ~73 T a byte in the fast
  loop.
- Row paths for byte cels: fast (`DB_FAST`), hidden (`DB_HIDDEN`), and
  per pixel against `PRI_SPAN` (`DB_MIXED`, also for the screen edges).
- At a known place (all fast, or the cache built) and inside the screen,
  the whole cel goes through one loop (`DB_WHOLE`) that keeps its data,
  compose and cache pointers in registers between rows: ~500 T for a
  fast 7-pixel row with everything included, instead of ~350 T just to
  choose the row path in the general loop.
- Smaller fixes on the way: `MUL8` for the cache size check (it looped
  over the rows twice: ~2 000 T a draw), the stack moved to U3 `$FB00`.

Measured on the same build (RLE = `byte_views` empty):

| | RLE | byte cels |
|---|---|---|
| door `DRAW_CEL` (per frame, cache built) | 26 000–66 000 T, avg 46 800 | 35 600 T |
| only the lights and the door animate: update avg / max | 38 500 / 94 900 T | 32 800 / 63 600 T |
| 40-update walk benchmark: avg / max | 141 400 / 210 200 T | 127 300 / 176 000 T |
| memory of views 0, 3, 12 | 4 748 bytes | 9 478 bytes |

The gain is smaller than the per-byte numbers promise because for a
moving object choosing each row's path (block map, exact span) costs as
much as drawing it. All checks with `tools/spritecheck.py`: 0 bytes differ
at five moments in room 1 (four objects), and in picture 53 (offset 32)
with the walker across the left screen edge at an even and an odd x
(`-DWALKER_GAP=12` / `11`).

Demo memory: 3 pictures now (1, 17, 53), program ends at `$7DE9`. Objects
are 32 bytes. U3: compose buffer `$C000–$E9FF`, `PRI_SPAN` `$EA00`,
`COLOUR16` `$EB00`, save buffers (with the priority caches)
`$EC00–$F7FF`, byte mask tables `$F800–$FAFF`, stack `$FB00–$FBFF`.

### Milestone 3 — compiler + core (started 2026-12-22)

Steps:
1. **Logic compiler** (`tools/logic2z80.py`) — done.
2. Interpreter semantics written down (`docs/agi_semantics.md`, from
   ScummVM's AGI engine) — done.
3. Paging: U2 as RAM; the video RAM paged into LAP2 only for the blit, text
   and picture copies (code and data they use stay outside `$8000–$BFFF`) — done.
4. Logic runtime: vars, flags, the AGI cycle, argument reading; every
   routine not yet written is a stub that skips its arguments (tests:
   false), so any logic runs — done.
5. Objects, motion, cycling, positions and control lines on top of the
   sprite engine (AGI coordinates, as in milestone 2) — done.
6. Logic 0 + room 1 running in YATE — done (packed views, loop heap).
7. Room units loaded from disk (HBF, SD); `new.room` 1 → 2 — done in
   YATE (files beside the program); not yet tried on HBF or SD.

**Compiler.** Reads the bytecode, not the decompiled text. Each jump target
becomes a label (`Lnnn_oooo`), so `if`/`else`/`goto` keep the bytecode's
shape: a condition is a chain of compares that jump to the `if`'s target
when false (`||` groups jump to the group's end when true). Inline: the
variable and flag tests (`equaln`, `lessn`, `greatern`, `…v`, `isset`) and
`assignn/v`, `set`, `reset`, `increment` (stops at 255), `decrement` (at 0),
`addn/v`, `subn/v`, `return`. All other commands: `CALL A_xxx` / `T_xxx`
with the arguments as `DB` (said: `DB n` + `DW` words); tests return carry.
Messages are decrypted and written as text with a table per logic
(`LOGIC_nnn_MSGS`, set into `CUR_MSGS` on entry). `JP` is relaxed to `JR`
where in range (the compiler sizes its own output).

All 101 SQ1 logics compile and assemble: 71 477 bytes of bytecode → 102 467
bytes of code, 1.43× (logic 0: 4 175 → 5 561, 1.33×; room 1: 1.41×).
Message text: 100 KB in all (logic 0: 6.1 KB, room 1: 3.5 KB). 139
different engine routines are used; 41 commands never occur in SQ1.

Room 1 needs logic 0, logic 1, 13 views (12.7 KB as runs), a picture
(1.8 KB packed): ~33 KB without messages, so it cannot be one tape
program below `$8000` — the room units come from disk (step 7).

**Objects (step 5, `engine/object.a80`).** An object is 64 bytes: the sprite
engine's 32, then the AGI fields (view number, loops/cels count, flags,
motion and cycle kind, step size/time, cycle time, direction, move.obj and
follow data, previous place, height). 20 objects (`OBJ_MAX`, SQ1 uses up
to o18). AGI "drawn" = the sprite shown (`OF_HIDE` clear); a hidden or
viewless object costs nothing. Save buffers come per room from a pool in
U3 (`$EC00–$F7FF`): `view2tvc` writes before each view the largest save
area and cache its cels need (`dw save, cache`); an object takes save +
cache if the pool has room, else the save buffer alone (no cache). Done:
the cycle hooks (`CHECK_MOTIONS`: wander, follow.ego, move.obj, block;
`UPDATE_OBJECTS`: loop from direction with loop tables 2/4, the four
cycling kinds, step time, borders → v2/v4/v5, collisions, control lines
via `PRI_SPAN_FILL` with flags 0/3 for ego, the `fixPosition` spiral),
`draw.pic`/`show.pic` and ~60 commands and tests.

First run (logic 0 + room 1, messages left out): the room's picture is
drawn and shown, ego stands at 100,109 (`get.posn` works, so room 1 no
longer bounces to room 4), 56 cycles in 300 frames at v10 = 2. With v6 = 7
ego walks west, facing left, cels cycling, drawn over the console without
leftovers.

### Memory map (decided 2026-12-22)

| Region | Address | What |
|---|---|---|
| system | `$0000–$19EE` | interrupt vectors, ROM variables, BASIC stub |
| **static** | `$19EF–` (below `$8000`) | loader, engine (drawing, objects, logic runtime, text, sound, input), resident logics (logic 0 and the sub-logics it always calls), AGI variables, flags, object table, font, mask colours |
| **transient** | after static, to `$BFFF` | one screen: the **priority data** of its picture (`PRI_BUF`, at the start), then the **room unit** (room logics, pictures, packed views of the room, the ego view in use included, word list later), then the **loop heap** up to `$C000` |
| U3 | `$C000–$FFFF` | compose buffer (`$C000`, 10.5 KB, the double buffer), priority span, colour table, save pool (`$EC00–$F7FF`), mask tables (`$F800`), stack (`$FB00`) |
| video RAM | paged in at `$8000` | 192 of its 256 lines are the screen; 4 KB free |

The static part must stay below `$8000`: `VID_IN` pages the video RAM over
U2, and everything the blit and the text code use is static. Nothing in the
transient area is read while the video RAM is in.

**Why the views are packed.** Room views as runs are 11 KB for room 1, and
up to 34 KB for the rooms with logic 119 (48–62); even AGI's own files
for room 53 add up to 27 KB, and none of these logics calls
`discard.view`. Ego is not static: SQ1 has ~30 ego views and a screen uses
one or two, so ego's view is part of the room unit like any other.
Survey (`docs/views/large_views.png`: the largest views): 71 screens,
median 11 KB of views as runs, 34 over 12 KB, 18 over 16 KB. The red
uniform pairs 169/187, 182/211 and 183/184 differ in only 5–12% of their
pixels (candidates for sharing if needed).

**Packed views** (`view2tvc.convert_packed`, used by `roomunits.py`). Byte cels for one pixel parity
(even x), ZX7-packed **per loop** (the cels of a loop share most of their
pixels: per loop 22% of plain, per cel 46%). For the 10 largest views:
40.5 KB as runs, 101 KB as byte cels for both parities, **11 KB packed**
(8 KB if mirrored loops were flipped while unpacking instead of stored:
not done yet). Format:

```
        dw  odd, save, cache        ; largest odd-x cel, save area, priority cache
VIEW_n: db  loops
        dw  packed, size, sizes     ; per loop: ZX7 data, unpacked size, cel sizes
VIEW_n_Sj: db cels, w0, h0, w1, h1, ...
VIEW_n_Pj: ZX7 of: db cels; dw cel offsets; cels: db w, h, $80|table, transparent byte, 0; rows for even x
```

**Loop heap** (`engine/object.a80`). An object that is not drawn needs only
the cel sizes. When an object is drawn, its loop is unpacked into the heap
(`LOOP_GET`, before each update in `ENSURE_LOOPS`) and shared with every
object showing the same view and loop; loops stay there after a loop change,
so turning back costs nothing. When the heap is full it is emptied and the
drawn objects unpack again; new.room empties it. Unpacking measured in
YATE: 63–65 T per byte (ego's largest loop: 68 000 T, about 1.1 frames).
For an odd screen x, `ODD_CEL` shifts the cel by one pixel into the
object's odd-x buffer (from the save pool, sized by the view's largest
cel), only when the cel or the parity changes (~75 T per byte). Drawing
then uses the byte cel paths for every object.

**Room 1 when step 6 was done**: static 17.7 KB; room unit 11.5 KB (logic 1 2.9 KB, picture
1.8 KB, 14 packed views with their size lists 6.0 KB); priority data
4.2 KB; loop heap 8.8 KB, of which the drawn objects use 3.2 KB (4.2 KB
once ego has walked in a second direction). All of room 1's
objects are drawn (the screen on the console, both doors with their
lights, the ceiling light, ego): the play field matches `spritecheck
--game` (the reference composition, priority per pixel) byte for byte,
also with ego walking west through even and odd x and a loop change.

### Room units (step 7)

**Build.** `tools/roomunits.py` makes one unit per room in manifest
`build.rooms`. The unit holds the logics of the room's call tree that are
not resident, the views those logics load or set (constant arguments) plus
ego's view 0, and the room's picture. A unit is assembled as an sjasmplus
`module RNNN` (its labels do not clash; engine labels resolve to the static
part) and written by `output` straight to `RNNN.CAS`: a buffered CAS file
(the 128-byte UPM header, then `dw` load address, then the unit). Each
unit is placed right after its own picture's priority data, so every room
has its own address. `agi.a80` writes `agi.bin` (the static part only)
itself. `logic2z80.py` compiles the resident logics plus those of the
rooms; `LOGIC_TABLE` lists only the resident ones.

Unit header (`engine/loader.a80`): `"RM"`, room number, then pointers to
three lists (logics and views: count, then number + address each;
pictures: `PIC_ENTRY` records), the picture count, and the end of the
unit, where the loop heap starts. `CALL_LOGIC` looks in `LOGIC_TABLE`,
then in the unit; `VIEW_ADDR` and `draw.pic` look only in the unit.

**Loading.** `new.room(n)` calls `ROOM_LOAD`, which builds the name `R` +
three digits and uses the operating system's file calls (`RST 30h`:
`CAS_OPEN` `D3h`, `CAS_BKIN` `D2h`, `CAS_CLOSE` `D4h`). Tape, VT-DOS and
the SD DOSes all serve these calls, so one loader works from every medium.
It reads the 2-byte load address, then the rest up to `$C000`; an
end-of-file error there is the usual case. The ROM pages itself over U3
during the call, so the loader switches to a 64-byte stack in the static
part. Our interrupt routine stays in place: it uses only ports and static
variables. A room whose file is missing keeps the old unit unloaded
(`MISSING_LOGIC` = room); with `-RoomFallback n` it loads room n instead.
After loading, `OBJECTS_NEW_ROOM` looks up ego's view again in the new
unit (ego keeps its view number across rooms, as in AGI).

**The screen while the floppy reads.** VT-DOS reads with interrupts off
and with its own interrupt routine, so the mode splits stop and half of
the screen is shown in the wrong mode. With a VT-DOS card the interrupt
sets a single mode at every split while a file is read (`MODE_HOLD`: the
mode byte is ANDed with `$FC` and the held mode ORed in), so the mode left
on screen is always that one. At start `IDOS_HOOK` turns the loader's two
hooks (`LS_HOOK`, `RS_HOOK`: `LD BC,nn`) into calls when it finds the card;
on SD cards, NanoSD and the MegaCart nothing changes.
- A room change (`ROOM_SCREEN`) clears the play field (0 is black in every
  mode), draws a 16 × 15 disk icon in it in the 4-colour format, and holds
  the text bands' mode (mask `$FD`) until the new picture is on the screen
  (`PIC_REDRAW` calls `MODE_FREE`). The icon stays while the new room reads
  its views and sounds.
- Any other read (`LOAD_SCREEN`, from `FILE_OPEN`) holds 16 colours, so the
  picture stays right and only the thin text bands look scrambled for a
  moment. There is none while a popup is open, on the text screen (one mode
  anyway) or over the room's hold. It ends with the ROM call (`ROM_DONE`:
  `LOAD_FREE`) and in `DISK_ERR` (its prompt is on the input band).

The routines take no room memory: they sit in free bytes copied there at
start (`hold.a80` after the SN76489 player, up to `$16AC`; `holdlow.a80`
after LOW_A's buffers; `diskscr.a80` in U3 between AGIPIC's variables and
the pending codes). The program keeps only the hooks, 15 bytes. A first
version kept the routines in the program (164 bytes): room 54's loop heap
then overflowed twice a cycle (`HEAP_FLUSHES`) and the game ran at half
speed there, so the walkthrough timed out.

**Run.** `yate run AGI.CAS --cassette <folder of the R*.CAS files>`. The
units are also found beside the program without `--cassette`. Sizes:
`agi.bin` 18.0 KB (`AGI.CAS`); `R001.CAS` 11.1 KB (unit `$7166–$9C58`
after 4.2 KB priority data); `R002.CAS` 12.1 KB (logics 2, 94, 103, 108,
13 views 7.3 KB, unit `$6C9C–$9B81`).

**Checked in YATE** (`-RoomFallback 1`, since logic 0's first room is the
intro, room 67, which is not built):
- Start: `R067` is missing, `R001.CAS` is read, and room 1 is pixel-exact.
- With ego walking east, it reaches x 135 and logic 1 calls `new.room(2)`.
  `R002.CAS` is read, and ego enters at the left edge. The play field with
  its 4 objects matches `spritecheck` for picture 2 byte for byte.
- Walking west, room 2 → 1 reads `R001.CAS` again (a unit at another
  address). All 6 objects are pixel-exact.
- With the intro skipped, logic 0's self-destruct countdown (v73–v77) is
  zero. Once room 2 starts it, the countdown runs out at once and calls
  `new.room(77)`; the test sets v77 = 9 first.

Not done yet: real HBF/SD (the interrupt routine stays active during the
DOS calls, which is untested); `load.view.v`/`set.view.v` and pictures
other than the room's own are not found by the call-tree scan; logic 0's
other ego views (132, 163, 166, 169, 187) are only in a unit if a room
logic loads them.

### Milestone 4 — text and parser (done 2026-12-23)

**Budget** (measured): all messages 100 KB raw. BPE with one 128-pair
table over the whole game (256 bytes, resident) packs to 56% and keeps
every message randomly accessible. Logic 0: 6.1 KB → 3.5 KB; the resident
logics 0 and 92–104: 11.5 KB → 7.2 KB; room 1: 3.5 → 1.9 KB; room 2:
0.8 KB; largest rooms (35, 53, 57) ~4 KB; median 1.1 KB. Longest message
477 characters (13 over 255). Escapes: `%m` 69, `%s` 40, `%v` 44, `%w`
12; `\n` 10 times. `WORDS.TOK` 4.8 KB: 738 words in 312 groups, 242 groups
(647 words) used by `said`, so the whole list stays.

**Placement** (decided 2026-12-22: all in RAM):
- Logic 0's messages go into the 4 KB of free VRAM (lines 192–255). A
  popup needs no save area: the compose buffer holds the play field, so
  closing a box copies those lines back. A message table whose address is
  below `$1000` is an offset into that VRAM area.
- Room messages are in the room units, the word list (packed) is static.
- Space is won back where needed: mirrored loops flipped while unpacking
  instead of stored, and a short list instead of the 512-byte
  `LOGIC_TABLE`.

Steps:
1. Messages: BPE packer, decoder into a static text buffer with the
   escapes expanded, room messages in the units, logic 0's in VRAM — done.
2. `print`/`print.v` popups: word wrap, the box in a 2-colour band (split
   pair in the interrupt list), closed by a key or by the next cycle when
   flag 15 asks for it (`close.window`); `display`, `clear.lines`, `status`
   line (score, sound) updated — done.
3. Keyboard: ASCII from the matrix scan, the input line (`accept.input`,
   `prevent.input`, `cancel.line`, `echo.line`), Enter → the parser —
   done.
4. Parser: packed word list, `parse` / `said` (`anyword` 1, `rol` 9999),
   v9 unknown word, flags 2 and 4 — done.
5. Menus (`set.menu`, `set.menu.item`, `submit.menu`, `menu.input`) and
   `set.key` controllers — done.
6. Test in YATE: typing in room 1 and 2 (`look`), the popups, the status
   line — done.

**Messages (step 1).** `tools/msgpack.py` trains the pair table once
(`gen/msgpairs.json`, deepest pair 4 levels). `logic2z80` packs every
message and writes `BPE_TABLE` (`gen/logic/msgtable.a80`, just before
`VARS`, so both stay 256-aligned). The tables of the logics in manifest
`build.vram_messages` (logic 0) go to `gen/logic/vmsgs.a80`: assembled with
`disp 0` after `PROGRAM_END` inside `agi.bin`, and copied at start to the
video RAM at `$3000` (3.8 of its 4 KB), where the area is transient again.
`engine/message.a80`: `MSG_TEXT` (A = message of the running logic) →
`TEXT_BUF` (U3 `$FC00`, 512 bytes) with `%v` (width skipped), `%s`
(`STRINGS`: s0–s4), `%w` (the parser, step 4) and `%m` (nested on the same
pending stack, up to 4 deep). A video RAM byte is read with the page
switched for that byte only. Test build `-MsgTest`
(`msgtest.a80`): every message 1–255 of logics 0 and 104 formatted at
start; all 7 094 bytes match Python's formatting of the original text.
Cost: static +768 bytes (code, table, strings), room 1's unit +1.9 KB
(loop heap now 6.4 KB), room 2's +0.8 KB.

**Text on screen (step 2).** `engine/window.a80`. A text band is a run of
CRTC rows (4 lines) in the 2-colour 512-pixel mode with one ink: its first
row and the row after it are black guards, so the mode switches happen on
black lines. Per row a text count, a hide count and an ink; overlapping
bands merge. Every change rebuilds the whole split list into the free one
of two buffers; the interrupt takes it at the frame wrap (`SPLIT_NEW`) and
writes the first cursor from the 2-byte header before the list. Opening a
band blanks its rows, then switches them, then draws; closing blanks,
rebuilds, then copies the rows back from the compose buffer. The blit
(`BLIT_CLIPPED`) and `show.pic` skip hidden rows, so objects go on moving
under a box that stays.
- `print`/`print.v`: wrapped to 50 columns (19 lines at most), centred,
  white box with a frame, inverse text. Without flag 15 it waits v21 × ½ s
  or for a key (released, pressed, released) and closes; v21 := 0.
- `display`: AGI row t (1–21) is play row t (line 8t + 4); rows 23 and 24
  (the game's hints) go onto rows 20 and 21; row 0 is the status band, row
  22 the input band. `%v` with `|width` now pads with zeros (the clock).
- `clear.lines`, `set.text.attribute` (2 green, 3 cyan, else white),
  `status.line.on/off`: score and sound drawn again when they change.
- Space: room 1's unit no longer fitted (loop heap below 2 × 2 524 bytes).
  `LOGIC_TABLE` is a list now (`db n, dw address` for the resident
  logics), and a mirrored loop stores no data of its own: its entry points
  at the source loop's packed data with bit 15 of the size set, and
  `LOOP_FLIP` mirrors every cel after unpacking (odd widths keep their pad
  pixel on the right). Rooms 1 / 2 packed views 5 524 → 4 545 and 6 750 →
  5 045 bytes; the loop heap is 6.0 KB in room 1, 8.2 KB in room 2.
- Test build `-WinTest` (`wintest.a80`): at cycle 50 a staying popup
  (logic 0's message 49) and the clock line at row 1 while ego walks west
  (a flipped loop); at cycle 70 a popup closed by v21. The play field
  outside the bands is pixel-exact against `spritecheck` (it skips the
  hidden rows now, `--hide`) the whole time, and after the boxes close.
- Not yet: `text.screen`/`graphics` (room 1's console and the help),
  `display` text lost under a box that closes over it, the prompt redrawn
  after `clear.lines` of row 22 (step 3).

**Keyboard and input line (step 3).** `engine/input.a80`. `KEY_SCAN` runs
every frame after the blit: matrix rows 0–7, a key that went down is
queued (8 keys) as an AGI key code: ASCII from two 64-byte tables (with
and without SHIFT; the Hungarian accented letters give nothing), CTRL +
letter 1–26, RETURN 13, DEL 8, ESC 27, ALT + 1…9, 0 the PC's F1…F10 (scan
codes 59…68) for `set.key` in step 5. The cursor keys stay with the ego.
Each cycle `INPUT_KEYS` takes the queue before the logics: v19 := the key;
with `accept.input` a text key goes onto the line at row 22 (the input
band) after the prompt, string 0 (`set.string` is real now: logic 104 sets
it to `>`), with the `set.cursor.char` character after it, 36 characters
at most; DEL takes one back. RETURN keeps the line for `echo.line` and
calls `PARSE_LINE` (step 4; for now flag 2 only). `prevent.input` blanks
the row, `clear.lines` over row 22 draws it again next cycle, and a box
that waited empties the queue (the keys typed under it do not count).
`have.key` too. Tested in room 2: typing with SHIFT, DEL (put into the
queue), RETURN ("Look Around" kept, logic 0 answers "I don't understand
your request."), the closing key of that box not typed, the play field
pixel-exact after it. Not tested yet: `echo.line` and `cancel.line`,
reached through `set.key` controllers (step 5). Not done: `get.string`,
`get.num` (modal input in a box; room 1's archive console uses
`get.string`).

Cost: static +768 bytes. Room 1's loop heap is 5 327 bytes, 279 over the
2 × 2 524 it needs: the parser's word list (4.8 KB raw) does not fit in
the static part as it is; step 4 has to find its room first.

**Parser (step 4).** Placement decided 2026-12-22: each room unit carries
only the words its logics and the resident logics test, plus the ignored
ones; a word SQ1 knows but no loaded logic tests counts as unknown.
`tools/words.py` renumbers the word groups into one byte for the whole
game (0 ignored, 1 anyword, 255 rol, 2… the 240 groups `said` tests, kept
in `gen/wordgroups.json`), so `said` takes one byte a word in the compiled
logics, and packs the unit's list: sorted, prefix count, characters (last
with bit 7), group; `$ff` ends it (unit header +12). Room 1: 368 words,
2 163 bytes; room 2: 332 words, 1 932 bytes.
`engine/parser.a80`: the line is cleaned as AGI does (lower case;
`, . ? ! ( ) ; : [ ] { }` are spaces; `' ` - "` go; single spaces), then
each word is the longest entry that matches there and ends at a space
(entries with a space, "closet door", work so). One pass over the sorted
list, with no decoded copy: the count of matching characters carries from
an entry to the next. Ignored words are skipped, 10 words at most; an
unknown word sets v9 to its number and ends the parse. `said` (anyword,
rol, flag 4), `parse(s)`, `%w<n>` (the word as cleaned).
Room for it:
- the loop heap rule is now the largest loop + 1.5 KB for the others
  (`HEAP_OTHERS`; the heap is a cache that flushes when full), not twice
  the largest loop;
- the packed pictures are the unit's last part (header +14): once
  `draw.pic` has unpacked them the heap may grow down over them
  (`HEAP_LOW`, taken at the next flush, so the heap walk stays valid). A
  later `draw.pic` with the heap there reads the unit again (the same
  bytes, so the room logic that runs is not disturbed) and flushes the
  heap. Room 1: heap 4 822 bytes once the picture is drawn (needs 4 060),
  2 978 before; room 2: 6 494 / 5 311.
- static part +256 bytes (parser in, `said` arguments halved).
The keyboard scan moved into the frame interrupt (a cycle can take several
frames: fast typing lost keys); the rest of the engine reads its snapshot
`KEY_NOW` instead of the ports.
Tested in room 2: "look" (logic 0: "You'll have to be more specific."),
"look around" and "look at the room" (the hallway), "Look, ELEVATOR!",
"open the closet door" (the two-word entry), "xyzzy" (`I don't understand
"xyzzy"`). Room 1's archive console re-reads the unit through `draw.pic`;
the room comes back pixel-exact. Rooms 1 and 2 pixel-exact; the heap
flushed once at the start of each room and not while walking.

**Menus and controllers (step 5).** `engine/menu.a80`. `set.key(ascii,
scan, c)` maps a key code to controller c (40 mappings; SQ1 makes 26);
`INPUT_KEYS` gives a mapped key to its controller instead of the line,
and the controllers are cleared when the logics have run, so
`controller(c)` is true for one cycle. `set.menu` / `set.menu.item` keep
message numbers and the logic's message table, `enable.item` /
`disable.item` mark every item of a controller. `menu.input` (flag 14)
opens the menu when the cycle ends: the titles over the status line (the
open one white on black), the items in a popup box under its title at the
top of the play field; cursor keys move (left and right wrap over the
menus, up and down over the items), RETURN sets the item's controller
(seen the next cycle), ESC leaves. A disabled item is drawn dithered
(`TEXT_DIM` in `PUT_GLYPH`) and cannot be chosen.
Memory: the static part grew ~1 KB, and room 1 was short again. Got back:
- the menu's tables and the parser's line buffer live in U3 above the
  text buffer (`$FE00`, 367 of 384 bytes; `MENU_INIT` clears them at
  start), the open menu's item texts in the text buffer's second half;
- the room area (`PRI_BUF`) starts right at `PROGRAM_END`, no longer
  rounded to a page (nothing needed that);
- the page-aligned tables (`BPE_TABLE`, `VARS`, then `FLAGS`, which
  `AGI_START` clears with them) moved to `$1B00`, just after the entry
  point; the fixed gap before them holds the load stack and `ROW_TEXTC`,
  `ROW_HIDEC`, `ROW_INK`, so no padding moves with the code;
- the sprite demo's status drawing is left out of the game.
Room 1: `PIC_DATA` `$B000`, 36 bytes to spare under the heap rule.
Found on the way: logic 0's message image (copied into the video RAM at
start) now reaches over `$8000`, which the copy read with the video RAM
paged in; it is staged through the compose buffer now (messages 158 on
were zeros: menu titles missing).
Tested in room 2 (keys put into the key queue, cursor keys into the menu's
key read, through the YATE debugger): Esc opens the menu, left wraps to
Speed, RETURN on "About SQ" prints logic 0's credits, RETURN on the
disabled separator does nothing, Esc leaves with the play field
pixel-exact; F2 (`set.key(0, 60, k16)`) switches the status line to
"Sound:off"; F3 (`echo.line`) brings "look around" back, Ctrl+C
(`cancel.line`) clears it. Rooms 1 and 2 pixel-exact, room 1's walk west
too.
Not done: `get.string`, `get.num`, `text.screen`, the inventory (Tab),
save/restore/restart (their items set controllers nothing answers yet);
restart.game will have to clear the menus and key mappings.

**Test (step 6).** Room 1 as the player meets it: walked into from room 2
(the build enters room 1 first through the intro's fallback, and SQ1 turns
the status line and the input on in room 2, so room 1 straight from the
start has neither). Typed there: "look" (logic 0: "You'll have to be more
specific."; room 1 tests only look + a noun), "look room" (a three-line
popup), "look at the cartridges", "look at the console" ("You can't see it
well from here."), "take cartridge", "sleep" ("You've already had your
nap!"), "xyzzy" (`I don't understand "xyzzy"`); "look at elevator" shows
the per-room catch: a real word, but no logic loaded in room 1 tests it,
so it is not understood. Room 2: "look around", "open the closet door",
"look at the ceiling". Status line: the score set to 12 redraws as
"Score:12 of 202", F2 gives "Sound:off". The menu and the controllers:
step 5. Nothing failed.
Left for later (stubs): `get.string`, `text.screen`, `graphics` (room 1's
archive console, which is also where rooms 1 and 2 give their first
points), `status` (the inventory), `pause`, `version`, `show.obj`,
`quit`, `save.game`, `restore.game`, `restart.game`; and the free memory
for them: room 1 has 36 bytes left under the heap rule.

### Milestone 5 — rest of the semantics (started 2026-12-23)

Motion kinds and cycling were done in milestone 3. Left: `add.to.pic`,
the inventory, save/restore/restart, `shake.screen`, the text commands
milestone 4 left (`get.string`, `text.screen`, `graphics`, `pause`, ...),
and every room built.

**All rooms (measured 2026-12-23).** Built with all 82 room logics, only
56 units fitted under `$C000` (room 53: 10 KB over). Per room the bulk:
logic code 3–7 KB (compiling to Z80 costs little: room 53's 4.9 KB of
bytecode is 6.7 KB of code), packed messages 1–4 KB, packed views up to
9 KB, the word list ~2 KB, priority data 3–7 KB. U3 has no room to give:
only the save pool's optional priority caches (~1 KB, at a speed cost).
Decided: messages and word lists out of the units first.

**Step 1: messages and words out of the units.**
- Messages: each logic's packed messages (BPE as before) are a file
  `M<nnn>`; the logic keeps a table: db count, db logic, count + 1 dw
  offsets (`logic2z80.message_table`). A print reads the one message:
  `MSG_LOAD` opens the file and reads up to it into the free part of
  `MSG_BUF` (272 bytes, below U3: the ROM reads into it; the largest
  packed message is 263), as the cassette-class calls have no seek; a
  nested `%m` is read in after the outer message. Logic 0's table stays in
  the video RAM (offsets only now, 354 bytes).
- Words: each room's list is a file `W<nnn>`, read into `PRI_BUF` before
  the unit (free then) and copied into the video RAM (`WORDS_VADDR`,
  `$3200`, up to `WORDS_MAX` 2 432 bytes; the largest is 2 347). The parser
  reads it with the video RAM paged in. `COPY_TO_VRAM` copies through
  `MSG_BUF` 256 bytes at a time, as the source may be in U2.
- Menu texts: decoded once by `set.menu` / `set.menu.item` into the video
  RAM (`MENU_VSTORE`, after the words: SQ1's 22 texts take 279 bytes), so
  the menu reads no file when it opens. That is 22 reads of `M000` at
  start, one per text: to be timed on a real disk.
- Video RAM `$3000–$3FFF` now: logic 0's table, the room's words, the
  menu texts. Unit header +12 is no longer used.
Result: room 1's packed pictures start at `$A2BD` (was `$B000`), 3.4 KB
more loop heap; the static part grew ~0.6 KB (buffer, loader). With all
rooms, 74 of 82 fit. Still short: 49 (185 bytes), 50 (127), 18 (585), 20
(1.3 KB), 19 (2.6 KB), 24 (4.0 KB, its file too), 57 (2.8 KB), 53
(4.9 KB, its file too). 18, 19, 20 and 24 hold the game's largest loop
(5 119 bytes); 53 and 57 have 24 and 25 views.
Tested: rooms 1 and 2 pixel-exact; prints from room 2's and room 1's
logics and logic 0's (with a nested `%m`: `I don't understand "xyzzy"`),
each room parsed with its own list after walking 2 -> 1; the menu.
A measuring build leaves unit, message and word files of every room:
with them beside the game, a room that should fall back is loaded from a
stale file (seen: R067 crashed the start); delete them after measuring.

**Step 2: every room fits (2026-12-23).**
- Split loops: a loop larger than 2 KB unpacked (`view2tvc.SPLIT_LOOP`)
  is packed cel by cel (bit 14 of its size; the packed data is a dw per
  cel). Its heap entry holds the loop table and one cel; a cel change
  (`SET_CEL` -> `SC_SPLIT`) unpacks the new cel over it when no other
  object shows that entry, else into an entry of its own. Heap entries
  are now dw view, db loop, db cel, dw size. The game's largest loops
  (5 KB: views 69, 192, 109, ...) need at most ~2 KB of heap now.
- Save pool: an object the pool has no room for (seen: room 1's alien
  shot, `draw(o7)` right after `erase(o0)`) waits (`OF_PEND`, hidden);
  after the update `POOL_RETRY` packs the pool (`POOL_PACK`: buffers of
  objects neither drawn nor about to be are dropped, the rest moved down)
  and shows it, drawn one cycle late. If packing is not enough, it packs
  again without the other objects' priority caches (`PK_NOCACHE`). It
  packs only after buffers were left (an object came off the screen, or
  changed to a bigger view) or for a first wait, not every cycle.
- Views from files: the views only "region" logics use (in 3+ rooms:
  SQ1's wandering aliens, logic 119, choose among 15 views by room and
  at random) are files `V<nnn>` (`view2tvc.packed_view_file`: dw length,
  the view with offsets, relocated at load, `VIEW_RELOC`); manifest
  `build.disk_views` adds a room's own (rooms 24 and 53: views shown only
  by events; room 1: views 3, 30, 41, for the tests). A view not in the
  unit is read when an object is given it (`SET_VIEW` -> `VIEW_LOAD`;
  `load.view` stays a no-op), below `VIEW_LOW`, which goes down from
  `$C000` and ends the loop heap, until new.room. A view is loaded only
  if it leaves the heap `PIC_DATA` + `LOOP_NEED` (unit header +12: the
  room's largest loop + 262) and stays above the unit; else it is not
  drawn.
Result: all 82 rooms build (tightest: room 67, 1.0 KB under the heap
rule; rooms 24 and 53, 1.8 and 1.9 KB). The full build (no fallback)
starts with the title screen (room 67). Static code grew 1.0 KB
(`PROGRAM_END` `$789F`). Files: 82 units, 99 message files, 82 word
lists, 43 views; 1.3 MB with AGI.CAS.
Tested: rooms 1 and 2 pixel-exact with views 3, 41 loaded from files;
the alien shot in room 1 (v36 = 2, f46: view 30's split loop, from its
file, through a pool retry) cel by cel; typing and the menu as before.
Not tested in play: rooms 48-62 and their aliens (logic 119), rooms 24
and 53's event views; disk time of the loads on a real machine.

**Step 3: inventory items (2026-12-23).** `tools/objects.py` decrypts
OBJECT ("Avis Durgan"): `ITEM_START` (each item's first room) and the
names (`gen/build/objnames.a80`, copied at start into the video RAM at
`ITEM_VNAMES`, just below `VMSG_END`; the menu texts end there now).
`engine/inventory.a80`: `ITEM_ROOM` (255 = carried), get, get.v, drop,
put, put.v, get.room.v, has, obj.in.room.

**Step 4: inventory screen, save, restore, restart (2026-12-23).**
- The overlay `AGIUI` (`engine/ui.a80`, its own file): status and the
  boxes and file work of save.game, restore.game and restart.game, 1.3
  KB that the static part would not have room for (it grew 1.7 KB and 5
  rooms stopped fitting). `engine/overlay.a80` (`OVL_RUN`) empties the
  loop heap, reads the overlay to its start and relocates it (assembled
  at 0 in module UI between `RELOCATE_START` and `RELOCATE_END`; the
  file: dw size, dw count, the code, sjasmplus's `RELOCATE_TABLE`).
  Units leave the heap at least `OVL_NEED` (1536) after views loaded
  from files (`LOOP_NEED`). The heap is in U2, where the video RAM pages
  in: the overlay never pages it in itself (`PRINT_BUF`,
  `ITEM_NAME_BUF` do, resident). Cost: one read of 1.3 KB per command.
- status: a text band over the whole play field, "You are carrying:",
  the items in two columns; with flag 13 (logic 0's "see object") the
  cursor keys choose one, RETURN puts it into v25, ESC 255.
- save.game: a box asks for a slot (1-9, ESC); file `AGISAVE<n>`
  (buffered: the ROM's flag `$0B6B` before CREATE, `$53`; `$52` block
  out, `$54` close): "AGS" + dw `PROGRAM_END` (another build is refused),
  then variables and flags, items, the object table, horizon and block,
  player control, status line, text attribute, input, cursor, strings,
  and the picture script (1937 bytes).
- Picture script (`PIC_SCRIPT`, resident): draw.pic starts it again with
  its picture; add.to.pic will append to it. new.room empties it.
- restore.game (`RESTORE_ROOM`, resident, as it loads the room over the
  overlay): the unit read again, the script played, show.pic; each
  object's sprite fields and pointers cleared, `SET_VIEW` again for
  those that had a view (loop and cel kept; views from files read
  again), `SHOW_SPRITE` for the drawn ones; status and input lines drawn
  again, the typed line dropped, controllers cleared (or the F7 that
  asked would ask again), flags 2 and 4 off, flag 12 on, then logic 0.
- restart.game: RETURN / ESC; then items, controllers, variables, flags
  and objects as at the start (`AGI_RESET`), flag 6, the cycle again.
  submit.menu now locks the menu, so logic 0 does not add it twice.
Result: all 82 rooms build again; static part `PROGRAM_END` `$7C12`
(+0.9 KB over step 2). Tightest: room 67's unit ends 73 bytes below
`$C000` (114 under the heap rule), room 24's 134 bytes. The full build
starts with the title screen.
Tested (rooms 1 and 2 build): Ctrl+I (Tab) shows the cartridge; with
flag 13 and four items, RETURN on the third gives v25 = 3; the picture
comes back. F5, slot 1: 2065-byte file; from an earlier state F7, slot 1:
items, score, room and objects as saved, and running on gives the same
objects as running the saved state on. F7 on an empty slot: "There is
no game saved in that slot." F9, RETURN: room 2 (SQ1 skips the intro),
score 0, items back. Rooms 1, 2 still pixel-exact.
Not tested: the cursor keys in the inventory (the test tools type only
text); the boxes' look on a real TVC; saving to a real disk.

**Step 5: no menu (2026-12-23).** The menu went for memory:
`engine/menu.a80` is now `engine/control.a80` with set.key and the
controllers only; set.menu, set.menu.item, submit.menu, disable.item and
menu.input are stubs (ESC, SQ1's menu key, does nothing). SQ1's own keys
reach every item but "About SQ": manifest `build.extra_keys` maps keys
at start, before the game's (`EXTRA_KEYS`, gen/build/keys.a80 from
tools/objects.py): Ctrl+A -> controller 21. On the TVC the F keys are
Alt+1 .. Alt+0 (F5 save, F7 restore, F9 restart, F2 sound, F1 help),
Tab is Ctrl+I, quit Alt+Z. Static part -890 bytes (`PROGRAM_END`
`$785C` in the full build); the video RAM's menu store and 1 KB of U3
are free too. Tightest rooms now: 67 (unit ends 1023 bytes below
`$C000`, 1064 under the heap rule), 24 (1084), 27 (1244).
Tested: Ctrl+A in room 1 shows the About text; inventory, save, restore,
restart and rooms 1, 2 as before; the full build starts.

**Step 6: add.to.pic (2026-12-23).** Every call at run time (none baked
in at build time, unlike 5.6's first idea: one path, and draw.pic of
another picture or a restore needs it anyway). AGI 2's rules (ScummVM's
addToPic): an opaque pixel writes priority p (0: from y) where the screen
holds 3..p, control lines 0-2 stay; margin 0-3 adds the outline of a box
of that control line at the cel's base, as tall as the rows above y in
y's band (at most the cel); margin 4+ none.
- Resident (`engine/addpic.a80`, 282 bytes): the commands, the picture
  script entry (SCR_ADD + the 7 arguments; SCRIPT_REPLAY replays it),
  the scratch object ADD_OBJ (U3, after the controller tables) and its
  loop in the heap.
- Overlay AGIPIC (`engine/pic.a80`, 951 bytes + table), read in just
  above the heap's last loop (the heap emptied first if it does not fit):
  the drawn objects' backgrounds back, the cel by DRAW_CEL into the
  compose buffer (its odd-x rows after the overlay's code), blitted once
  the picture is shown (`PIC_SHOWN`); then the priority data. The game's
  cels are byte cels: a pixel is opaque where it is not the transparent
  byte's.
- The priority data is changed in place: the rows after the cel move to
  the top of the room left (up to the room unit), the touched rows are
  unpacked, changed and packed again bottom-up (a control pixel's
  priority is the one below it, so changes climb above the cel while
  they change something) and written downwards, then everything moves
  down; offsets and block map rows again. A row that does not fit ends
  the change. roomunits.py simulates every constant call of the room on
  each of its pictures (`pic2tvc.add_to_pic` on the raw screen) and
  reserves the growth + 32 (+512 with add.to.pic.v): +32 .. +628 bytes,
  room 64 +4164 (priority 15 cels with holes). Rooms with add.to.pic
  also leave add's loop + 6 + ADD_NEED (1280) to the heap.
- Two overlays: sjasmplus writes one relocation table of all RELOCATE
  blocks, each from the previous pass. So AGIPIC is assembled at $4000
  (its header gives the address; the loader takes only entries inside
  the file and adds load - address), and both tables are padded to
  OVL_RELOCS (128) $ffff entries so nothing moves in the last pass.
- Margins (full build): room 67 794 bytes under the heap rule, 70 1155,
  57 1371, 24 1643.
Tested: room 2 entered with flag 86 (the dead body) and add.to.pic run
mid-room twice (over the ego: drawn behind the body's priority, no
leftovers): the priority data equals pic2tvc's byte for byte; a save
with the add restored from room 1 and from room 2 replays it (same
data); inventory, save, restore, restart, rooms 1, 2 as before; the full
build starts. Not tested: rooms other than 2, add.to.pic.v, a margin box
seen by the ego's walking.

**Step 7: shake.screen, show.obj (2026-12-23).**
- shake.screen(n) (`engine/screen.a80`, resident): AGI's 8 * n moves
  every 66 ms, here every 3 frames, by the 6845: R2 (horizontal sync)
  75 -> 73 moves the picture 2 characters (4 pixels) right, R7 (vertical
  sync) 60 -> 59 one row (4 lines) down; nothing in the video RAM
  changes and the splits (cursor addresses) move with the picture. Each
  register pair is written with interrupts off (the split interrupt
  uses the address register too). R2 = 75 is what ROMs 1.2, 2.1 and 2.2
  all write at start (their 16-byte CRTC table; YATE's power-on default
  82 is overwritten), R7 is ours.
- show.obj(view) (AGIPIC entry 1): the heap emptied, AGIPIC at its start
  (room units leave OVL_NEED). File O<nnn> (roomunits.py, the 20 views
  with a description, 193 characters at most): dw length, the
  description, loop 0's cel 0 as a one-cel loop. The drawn objects'
  backgrounds go back into the compose buffer only (the screen keeps
  them), which frees the 3 KB save pool for the file (read 128 bytes at a
  time through a buffer after the code: the ROM writes below U3 only),
  DRAW_CEL's odd-x rows and the compose buffer under the cel (the build
  asserts all three fit). The cel at x = (159 - w) / 2, y = 167, priority
  15; the description by BOX_OPEN / PRINT_WAIT; then the compose buffer
  under the cel back and the whole play field copied to the screen
  (A_SHOW_PIC: the objects' old places too; they are drawn again at the
  update).
- Overlay loader: the relocation table is read from the file an entry at
  a time (it stops at the $ffff padding), so an overlay takes only its
  code: AGIUI 1104 bytes (was 1360 with its table), AGIPIC 1441 with
  show.obj's buffer. OVL_RELOCS 160 (107 entries now). ADD_NEED 1536.
- Margins (full build): room 67 755, 70 1116, 57 1332, 24 1604.
Tested: shake.screen(1) in room 1: the picture 16 screen pixels right and
4 lines down on alternate 3-frame steps, home at the end. show.obj(215)
in room 1 (cartridge taken): the close-up at the bottom and the
description box; after a key the play field equals that of the same
game without show.obj 100 frames later; inventory, save, restore,
restart, add.to.pic, rooms 1, 2 as before; the full build starts. Not
tested: shake on a real TV (vertical sync moved by 4 lines at ~8 Hz),
show.obj.v from the inventory screen.

**Step 8: the text screen and the commands that wait (2026-12-23).**
- text.screen / graphics (`engine/window.a80`, resident, 142 bytes with
  the stubs below): the text screen is a text band over the whole play
  field (CRTC rows 2..45; the status and input bands are text already)
  in set.text.attribute's ink, the status row blanked. display, the
  input line and popups work on it as over the play field. The game goes
  on under it: the compose buffer keeps picture and objects (hidden rows
  are not blitted), so graphics closes the band (the play field comes
  back from the compose buffer) and has the status and input lines drawn
  again. On the text screen clear.lines blanks the glyph lines (the band
  stays) and a closed popup leaves its rows blank (the text under it is
  not kept; SQ1's text screens print nothing).
- Overlay AGITXT (`engine/txt.a80`, 501 bytes, assembled at $6000 so the
  shared relocation table's other entries fall outside it; 133 of 160
  entries used), loaded like AGIUI into the emptied heap by TXT_RUN,
  which first copies the arguments to ADD_ARGS:
  - a line editor at any AGI row/column (DISPLAY_CHAR: bands open as
    needed): RETURN ends, ESC empties and ends, DEL, the cursor char;
  - get.string(s, m, row, col, max): the prompt, the line into string s;
  - get.num(m, v): the prompt on the input row, 3 characters, atoi -> v;
  - pause, version: a box until a key;
  - quit(0) asks (RETURN quits, ESC goes on), quit(1) at once: port 2 :=
    0 (as after reset: the system ROM at 0) from a copy in U1, then RST 0;
    the ROM starts BASIC.
- Margins (full build): room 67 618, 70 979, 57 1195, 24 1467.
Tested: room 1's archive terminal ("look screen" at the terminal): the
text screen, "Title : " and typing (get.string), "Searching ...", the
reply, and RETURN on an empty line back to the room with the status and
input lines; pause, version, get.num (123 -> v200), quit(0) with ESC
(goes on) and RETURN (BASIC answers "print 1+1"); rooms 1, 2, the UI and
show.obj tests as before; the full build starts. Not tested: the other
text screens (escape pod, endings: full build only), set.text.attribute
colours on the text screen.

**Step 9: sound (2026-12-23).**
- One voice on the TVC's tone generator: 3125000 / 16 / (4096 - pitch)
  Hz, pitch in ports $04/$05 (bit 4 of $05: the tone out), volume in
  port $06 bits 2-5, which the split interrupt writes with every mode
  change (VOLUME_BITS). As AGI's PC-speaker driver: voice 0; a sound
  whose voice 0 is silent plays its first audible tone voice; a sound
  with noise only plays the noise voice as a pitch changed at random
  every frame (high byte by the noise rate).
- `tools/snd2tvc.py`: per sound a table of (pitch, volume) pairs and
  notes of 1 byte (rest) or 2 (note: frames, table entry), durations
  from 1/60 s ticks to 50 Hz frames with the fractions carried; AGI's 2
  dB attenuation steps to the linear volume.
- Where: the sounds a room's logics play (sound(n, f), constants) go
  into the room's word file W<nnn> after the words, which the loader
  copies to the free video RAM anyway: dw offset of the sound block, the
  words (WORDS_VADDR is now 2 bytes on), the block (count, number /
  offset pairs, the sounds). WORDS_MAX became the whole space up to the
  item names (3280); the largest file is 2737 (room 70). No heap cost.
- `engine/sound.a80` (resident, about 310 bytes; 342 with the hooks):
  sound finds the sound in the block and starts it (stopping the one
  before, whose flag is set); the frame interrupt plays it (SOUND_TICK,
  reading the video RAM with P_SAVE restored after). Off the game's
  stack (SP below $C000: a ROM call with its own paging) a note waits.
  The end flag is set by the cycle (SOUND_POLL): flag bytes are changed
  by read-modify-write. stop.sound, a new word file (new room, restore)
  and restart stop it; flag 9 off stops it, and sound then sets the flag
  at once. GB_VRAM (message reading from the video RAM) now keeps
  P_SAVE right, as the interrupt pages too.
- Margins (full build): room 67 276, 70 637, 57 853, 24 1125.
Tested: sound 3 in room 1 (the recorded frequencies follow AGI's sweep
466 -> 333 Hz with the volume falling, 0.5 s, then the flag);
stop.sound in the middle (silence, flag); flag 9 off (no sound, flag at
once); a room load in the middle (stops, flag, words still found); the
noise sound 21 in room 31 (full build). Rooms 1, 2, the UI, show.obj
and add.to.pic tests as before. Cutscenes that wait for a sound's flag
now take the sound's time (room 1's scientist comes a little later after
a show.obj). Not tested: long melodies by ear (60, the theme), sound
during disk loads.

**Step 10: print.at and the commands left (2026-12-23).**
- print.at(m, row, col, width) (AGITXT entry 5, 605 bytes now; 5 bytes
  resident): print's box with its text from AGI row and column, lines of
  width at most (0: 30, AGI's; never past column 39). The band of text
  row t starts at CRTC row 2t - 1, so the first line is where display
  would put it; a box that would reach below the play field moves up.
  BOX_SHOW (the box from WIN_R0/R1, BOX_C0, BOX_W) and PRINT_HOLD (flag
  15, the wait, the close) are print's own tails. SQ1: logic 33 (row 2,
  column 3, width 36), logic 53 (row 16, column 2).
- The other commands without a routine are right as nothing; NO_OPS in
  logic2z80.py lists them with the reason, and the build reports "empty
  on purpose" apart from "missing" (now 0 of 139 in the full build):
  load/discard of logics, pictures, views and sounds (the room units and
  word files hold them), open/close.dialogue (the PC versions' echo), the
  menu commands and enable/disable.item (no menu: keys), init.joy,
  set.game.id (the build checks save files), configure.screen (SQ1's
  1, 22, 0 is the engine's layout) and the debug commands (show.mem,
  trace.info, toggle.monitor, obj.status.v, show.pri.screen).
Tested: print.at with a logic 0 message at logic 33's and logic 53's
places and at row 20, column 30 (10 wide, moved up); closed by a key.
Rooms 1, 2, UI and add.to.pic tests as before; the full build starts.
Seen while testing: with --clock-stretching an occasional single
screenshot shows the play field in the 2-colour mode, also with the
sound interrupt off and without print.at; the port log shows the mode
switch in every frame, so this looks like the CLI's screenshot timing.

**NanoSD card (2026-12-23).** Started from a NanoSD card (YATE's emulated
card, ROM v0.33) the game stopped at the intro. Two causes:
- The card prints "Searching" / "Found: name" through the editor (RST 30h,
  ED_CHOUT) on every OPEN. That scrolled the screen, moved the CRTC cursor
  and wiped the free video RAM (logic 0's messages, the word list). START
  sets the editor's output device (OS_EDITOR_OUT, $0B0A) to $FF, so class 2
  output does nothing; quit puts 2 back before the reset. A tape or a DOS
  that prints is muted the same way.
- A read past the end of a file gives $FD from the card, not the tape's
  $EC. ROOM_LOAD, which reads a unit up to the end of the transient area,
  now also takes the ROM's EOF flag ($0B6E, set by both) as the end.
Tested with the card emulation (a harness with the YATE core and the card,
the full build on the card): the menu starts AGI.CAS, the title, the name
prompt, room 1; save writes AGISAVE1.CAS on the card, restore reads it;
quit returns to BASIC, which prints again. Rooms 1, 2, UI, add.to.pic tests
as before.

**ALT + letter (2026-12-23).** KEY_PUSH dropped ALT with anything but a
digit, so quit (ALT+Z, set.key(0, 44, 1) in logic 104) could not be
typed. ALT + letter now queues the PC's scan code (ALT_SCANS, a..z, 26
bytes; +41 bytes resident) with ASCII 0, as the PC's BIOS does; SQ1 also
maps ALT+D (32). Tested from the NanoSD card: ALT+Z, RETURN quits to BASIC.
Room 67's margin is now 222 bytes.

**Buffers below the program (2026-12-23).** The TVC ROM book lists system
RAM the game does not need: $0100-$0AFF (the editor's screen copy, a free
64 bytes, the user-defined characters: only the editor uses them, and its
output is off), $0EAC-$16AB (the ROM's stack: its calls run on ours) and
$1700-$19EE (BASIC's work area). engine/lowram.a80 now holds the resident
buffers there, outside agi.bin's output, so they take no room in the file:
- $0100: BPE_TABLE (copied at start from a transient image, like logic 0's
  messages), VARS, FLAGS, the blit lists, OBJ_TABLE, STRINGS, MSG_BUF,
  PIC_SCRIPT (to $0AF0);
- $0EAC: the window, key, input, parser, view and inventory tables, then
  LOAD_STACK (to $11FF).
START clears both (the file's ds were zeros); it runs after VID_IN, since
the stack is in U3. $1700-$19EE and the rest of $0EAC-$16AB are still free
(about 2 KB). The static part is 3323 bytes shorter (PROGRAM_END $6E69);
room 67's margin went from 222 to 3599 bytes.
Tested: rooms 1, 2, UI (save/restore give the same state), add.to.pic,
show.obj; the full build from the NanoSD card (name, rooms 1-3, save,
restore) with the unused low RAM filled with a pattern: still intact.

**Quit after the move (2026-12-23).** Tested with the rebuilt YATE (Alt
passes digits now) from the NanoSD card: ALT+5, ALT+7, ALT+2, ALT+Z work.
Quitting showed two problems from the buffers in system RAM:
- BASIC 2.2 keeps $0EB8-$0EC3 through a reset (the book counts it as
  stack); garbage there gives a line number to what is typed ("7197 PRINT
  12*3"). LOW_B starts at $0F00 now.
- A warm reset keeps more of what the game used and left a black screen.
  Quit sets COLD-FLAG ($0B22 = $ff): the reset is as power on (with the
  card: its boot menu, if it is set to come up), and the editor's output
  is set up again by it.
After any cold reset the ROM (or YATE) drops the first key or two typed,
also without the game.

**The font at $1700 (2026-12-23).** BASIC's work area ($1700-$19EE, 751
bytes) now holds the font, copied at start from a transient image like
BPE_TABLE (LOW_C). 95 glyphs (760 bytes) do not fit, so the game's font
ends at '|' (define FONT_SHORT, 744 bytes): SQ1's messages have no { } ~,
and typed ones print as '?'. font2tvc.py wraps glyphs 123..126 in
"if FONT_LAST >= n"; the sprite demo keeps the whole font. PROGRAM_END
$6B7C (757 bytes less); room 67's margin is 4348 bytes.
The sprite demo (tvcagi.a80) had not built since the buffers moved: it
declares the four it uses (NUM_BUFFER, BLIT_LIST, DRAW_ORDER, OBJ_TABLE).

**Ego's view through new.room (2026-12-23).** Ego keeps its view when it
walks into another room, but the units hold only the views their own
logics use plus view 0. SQ1 starts in room 2, whose logic gives ego view
1; walking out to room 4 (whose unit lacks view 1, and no file had it)
left ego without a view: invisible. roomunits.py now collects every view
a logic gives ego (set.view(0, n): EGO_VIEWS), writes a V file for each,
and counts them in the LOOP_NEED of every room whose unit lacks them, so
SET_VIEW's VIEW_LOAD finds them. The tightest rooms' margins stayed.

**The hidden strip (2026-12-23).** The screen shows 128 of AGI's 160
columns (MAP_OFFSET), while the edges (v2) and the logics' posn tests
stay AGI's: ego walked up to 16 px unseen before the room changed, and
came into the next room unseen. HIDDEN_STRIP (object.a80, after ego's
step): while the player walks ego (MT_NORMAL, player control) sideways
and its centre is off the screen, its step is repeated (walls, control
lines and other objects still checked, at most 40 times) until it is in
view, at an edge or blocked. Leaving room 2: x 14 -> 0 in one cycle, the
room changes; room 1 brings it in from x 153 to 131 at once.

**Game speed (2026-12-23).** Profiled 10 s of walking (harness PROF):
44% of the CPU waited in WF_LOOP, yet normal speed made 5.3 cycles a
second (AGI: 10) and fast 7.2 (AGI: 20). The timer added a frame per
pass of the main loop, so a pass with a cycle that took 2 frames lost
one. Now (cycle.a80):
- it counts the frames gone by (FRAME_COUNT), at most 4 a pass: longer
  is a wait (a box, a load), which AGI does not count either;
- the time past a cycle's due counts for the next (at most one cycle
  more at once);
- a cycle due again with no wait since the last one is behind: it
  leaves the sprites (DRAW_SKIP: no ENSURE_LOOPS/SPRITE_UPDATE; the
  objects keep OF_CHANGED for the next), never two in a row. Motion,
  collisions and the logics run every cycle; in fast mode drawing was
  57% of the CPU.
Walking in room 2: slow 5.0, normal 9.8, fast 14.6 cycles a second.
SQ1's own words set the speed (fast, fastest, normal, slow); the Speed
menu's controllers have keys now: Ctrl+F fast, Ctrl+N normal, Ctrl+L
slow (manifest extra_keys). Fastest is fast here (v10 = 0 counts as 1).
Then 20 in fast mode: the profile still showed 26% waiting, because
every pass of the loop waited for a frame first, also when a cycle was
already due. Now only a pass without a cycle waits (CL_WAIT); a due
cycle blits the last one's sprites at once and runs. Walking in room 2:
slow 5.0, normal 10.0, fast 20.0 cycles a second; no memory used.
(Test note: gcheck.sh stops after the last "call FRAME_WORK" of the
listing now; the first one's next address is CYCLE_LOOP, which a cycle
also jumps to before its sprites are blitted. At the real speed the
scientist's messages came over the tests' fixed frame counts: quiet.sh
runs a state on, closing popups, until none has been up for two checks;
svrs.sh and showtest.sh make c1x quiet that way, so save/restore,
inventory, selection, no-file/restart and show.obj start from a calm
moment. All pass; showtest's two runs differ only in the 2-row light at
the top, one cycle apart: the show.obj box holds the game.)

**One file per room (2026-12-23).** A room change opened R<nnn> and then
W<nnn> (the words and sounds). R<nnn> now holds both: after the UPM
header, dw the length of the words and sounds, those bytes
(gen/build/w<nnn>.bin, incbin), then dw UNIT and the unit as before.
ROOM_LOAD opens the file once: ROOM_WORDS reads the first part into
PRI_BUF and copies it into the video RAM before the unit is read (it may
cover PRI_BUF). A room change opens one file less; the full build has
263 files instead of 345 (old W files are removed by roomunits.py).
Measured from the card, a room change stalled about 2.2 s, two thirds
of it in the card's routines. Messages (M) and views from files (V)
stay their own files: the ROM reads sequentially, so inside a bigger
file every message would read past the unit first.

**SN76489 sound cards (2026-12-23).** With a Game Card or SoundMagic the
sounds play in all four voices, from PSG streams (tools/agi2psg.py, the
format of PSGTools: github.com/hightower70/PSGTools). AGI's note bytes
are SN76489 writes already: they are grouped into 50 Hz frames, with
the repeated-block compression of PSGTools (all 50 sounds: 6.7 KB; the
largest 1.6 KB). A tone's data byte gets bit 6 set (PSG: %01xx xxxx; the
chip ignores it). Each room with sounds has a file S<nnn>: dw length,
dw the room's views from files (their bytes), the count, (number,
offset) per sound, the streams.
engine/psg.a80, after PSGTools' player: the card found at start from
its name in the cards' buffers ($0040 + $30 * (slot - 1)), the port =
slot * 16; the Game Card's clock enabled ($x0F = 15). Copied at start to
LOW_D ($1253-$1441, the ROM's stack area above LOAD_STACK_TOP), as the
font is: no heap. PSG_ROOM (new.room, restore) loads S<nnn> right under
VIEW_LOW only if the room's views from files all still fit below it
(rooms 24 and 53: they do not, their sounds stay on the TVC's generator);
a room without sounds (ROOM_SOUNDS, from the words' first word) opens
nothing. sound() plays a stream if the room's block has it, else the
one-voice TVC sound as before; the interrupt (PSG_TICK) writes a
frame's bytes, waiting while a ROM call runs. The Game Card's clock
(3.125 MHz) gets each tone's divider * 7/8, rounded, worked out from
the latch and data byte pair. Checked in YATE: SoundMagic gets the
intro in three voices; with the player in Game Card mode every one of
326 tone writes was 7/8 of SoundMagic's; no card: all tests as before.

**Cards in any slot (2026-12-23).** A NanoSD card in slot 1 crashed the
game at its first file call. Three fixes: ROM_ENTER / ROM_LEAVE
(defs.a80) wrap every RST $30 call and put the page value from before
the call back into P_SAVE and port 2; the load stack went from 64 to 256
bytes (the card's calls go 66 bytes deep and overwrote ITEM_ROOM); and
the cause of the crash: KEY_SCAN (interrupt, also during a file call)
wrote the bare row number to port 3, whose bits 6-7 select the card at
page 3, so slot 0 was mapped in under the card's own code. It now keeps
the upper bits of the ROM's copy ($0B11) and writes the copy back.
Tested: NanoSD in slot 0 and 1, a room change from slot 1, the Game Card
in slot 0 with NanoSD in slot 1 (tones 960, 278, 1008 written as 840,
243, 882).

**Pictures drawn through a variable (2026-12-23).** A room file held only
the picture with the room's number, so draw.pic of another picture did
nothing (rooms 63 and 78 kept the previous room's screen; room 8's
picture 80, the scene changes of rooms 64 and 67, the black picture 104
of rooms 10 and 69 were missing). logic_refs collects, for load.pic /
draw.pic / overlay.pic of a variable, the number last assigned to it.
Counted over all logics: 79 room logics draw their picture once (new
room); only room 67 draws the same picture again (flag 231).

## 15. Memory redesign (planned 2026-12-23)

### 15.1 Why

On a floppy every file read stops the game for seconds. Today files are
read in the middle of play: a view the room's file does not hold
(VIEW_LOAD, V<nnn>), every message (M<nnn>, read at each print, logic
0's too) and a redraw after the loop cache overwrote the packed picture
(the whole R<nnn>). Goal: read files only at a room change, save and
restore. Room changes are pauses the player expects.

### 15.2 The model

- **No compose buffer.** COMPOSE ($C000-$E9FF, 10,752 bytes) is a second
  play field that sprites, windows, show.obj and add.to.pic draw into;
  the clean background under each object is already in its save buffer
  (SAVE_POOL), so only the flicker-free drawing needs it. Instead each
  group (sprite.a80) is composed in a **group buffer** of 1.5 KB in U3:
  the group's rectangle is copied from the screen, the members' saved
  backgrounds put back (last drawn first), the cels drawn far to near,
  then the rectangle copied to the screen after the frame interrupt. A
  group larger than the buffer is done in horizontal strips.
- **Windows borrow the loop cache.** While a message window is up the
  game waits: the loop cache is flushed, the hidden play rows (256 bytes
  each) are copied into its space, and put back when the window closes;
  the loops are unpacked again when drawn (as for the overlays). A
  window larger than that space, and the text screens, close by
  unpacking the picture again. Bands that stay up while the game runs
  (display) are small: a fixed reserve or the group buffer's spare.
  While a window is up, objects under its rows compose into its copy,
  not the screen (the copy stands in for the screen in those rows).
- **The packed picture stays for the whole visit, in U3.** show.pic,
  closing large windows and text screens unpack it straight into the
  video RAM (which pages in over U2, so it may not sit in U2), then
  draw the add.to.pic cels again from a list (view, loop, cel, x, y,
  priority, margin), then the objects. Room 67's second draw.pic uses
  it too: no re-read of the room file.
- **All views of the room packed in memory from room entry**, those read
  from V files today too, below $C000 after the priority data and the
  logics. VIEW_LOAD reads nothing in the middle of play.
- **Messages in memory where they fit**, per logic (its M file is one
  piece; a logic left out reads its messages from the file as now).
  Logic 0's messages (3,488 bytes, used in every room) are resident in
  U3.
- **The card streams (S file)** in the video RAM, in place of the speaker
  sounds (15.7); in the heap only where they do not fit there.
- **The loop cache** in what is left below $C000 and in U3 (the largest
  loop in one piece). Files cannot be read into U3 (the ROM call maps it
  out), so U3 holds what is copied or unpacked there: pictures, logic
  0's messages, loops, possibly streams.

### 15.3 The figures (tests/budget.py, full build of 2026-12-23)

U3: 10,752 - group buffer 1,536 - logic 0's messages 3,488 = 5,728 bytes
for the room. Heap $6CA3-$C000: 21,341 bytes. Messages before streams
(`SOUND_FIRST=1` the other way).

| | Rooms |
|---|---|
| fit with all their views in memory | 82 of 82 |
| keep all their messages | 80 (53 and 57 leave out the aliens' logics) |
| keep their card streams | 62 of 65 (not 24, 53, 57); all 65 with the streams in the video RAM (15.7) |
| largest measured window fits the borrowed loop space | 65 of 66 measured (room 67's text screen: unpack again) |

The tightest: room 24 (22 bytes spare), 57 (153), 53 (183), 50 (1,354).
Measured with the probe sweep (tests/sweepsum.py, 66 of 82 rooms):
groups up to 1,428 bytes except room 63's ship (2,820: strips);
windows up to 8 rows in 48 rooms, 9-12 in 11, 18-20 in 5, the whole
play field in rooms 67 and 68 (text screens).

### 15.4 Steps

1. **Measure the baseline.** Profile (harness PROF) walking in room 2
   and a busy room (63, 11): cycles per frame, so the group buffer's
   extra copy can be compared.
2. **Group buffer.** sprite.a80: compose groups in GROUP_BUF with the
   group's own stride instead of the COMPOSE offset (CADDR and every
   address computation that assumes a full play field); fill it from
   the screen; strips for large groups; SPRITE_BLIT from it. COMPOSE
   still exists in this step (windows, show.pic use it), so each part
   can be checked against the old screens (spritecheck, states.sh).
3. **Sprites off COMPOSE** (done first: the order changed, see 15.5).
   The group buffer filled from the screen and blitted from; strips;
   COMPOSE holds the picture and the add.to.pic cels only; a closing
   band, add.to.pic and show.pic take the objects off the screen and
   forget them.
4. **Picture redraw without COMPOSE.** The packed pictures to U3 (room
   file layout: roomunits.py; ROOM_LOAD copies them up); draw.pic and
   show.pic unpack into the video RAM; the add.to.pic list and its
   redraw; objects re-saved and drawn after it.
5. **Windows.** Copy the hidden rows into the flushed loop cache when a
   band opens, put them back when it closes; objects under an open band
   compose into the copy; the fallback (unpack again) for large ones;
   show.obj's box from its own small save.
6. **Remove COMPOSE.** U3 map: GROUP_BUF, logic 0's messages, the
   pictures, the loop cache's second area. Check the tests and every
   room's screens (the probe sweep with screenshots).
7. **The room file (15.7).** roomunits.py writes one plain binary file
   per room: the 16-byte header, then the blocks; ROOM_LOAD reads the
   header byte by byte, the blocks with BKIN; the priority unpacked first,
   the pictures and logic 0's messages copied to U3. Picture 80 left out
   of room 8.
8. **Views.** The room's views in its file; ego's view moves with ego
   through new.room; the views that depend on the game state read at
   room entry from V files; VIEW_LOAD finds everything else in memory;
   the loop heap spans both areas.
9. **Messages and streams.** The room file carries the messages of the
   logics that fit (roomunits.py decides with the budget), MSG_LOAD reads
   from memory when they are there, from the M file otherwise. With a
   sound card the SN streams are read over the speaker sounds in the
   video RAM (15.7); psg.a80's PSG_TICK pages the video RAM in to read
   them; rooms 64, 67 and 70 keep theirs in the heap.
10. **Check.** All tests (states, uitest, add2, showtest), the NanoSD
   runs in slots 0 and 1, the floppy and the Game Card, the budget
   against the real build (short_all.py extended), and a count of file
   reads during play (PORTLOG / a probe on RST $30) in the sweep: none
   between room changes.

### 15.5 Progress

**Step 1: the baseline (2026-12-23).** tests/profroom.sh: the full build
in fast mode (Ctrl+F, v10 = 1), ego walking, 10 s profiled; probes count
the logic cycles (CYCLE_LOGIC0) and the groups (SU_COMPOSE, with their
rectangles).

| Room | Cycles/s | Groups in 10 s | Group bytes | sprite.a80 | object.a80 | zx7 | Idle |
|---|---|---|---|---|---|---|---|
| 2 (start, walking) | 16.5 | 277 | 40,344 | 46% | 22% | 2% | 15% |
| 6 (most groups in the sweep) | 10.6 | 190 | 61,286 | 34% | 21% | 3% | 28% |
| 42 | 13.4 | 265 | 45,346 | 30% | 16% | 5% | 36% |

The group buffer's extra copy (screen to buffer, about 16 T a byte with
LDI, plus the paging) would cost about 0.65 M T per 10 s in room 2 and
1 M T in room 6: 2-3% of the CPU, against 15-36% idle. Fast mode stays
below 20 cycles a second with idle time left: the cycles are paced by the
due times, and a cycle that runs long (unpacking loops) delays the next;
not the drawing's limit. (The 20.0 of "Game speed" was the 2-room build;
the full build's start room makes 16.5. To look at separately.) Rooms 63
and 11 were not useful here: 63 was at its ending message in the
profiled window (the ship's flight comes at a different time after a
jump), 11's bridge had almost nothing moving.

**Step 2: the group buffer (2026-12-23).** sprite.a80 composes a group
in GROUP_BUF (1,536 bytes, for now at $BA00 below the heap's end, which
went down from $C000 to $BA00; every room still fits). The drawing
target is GBASE / GSTRIDE / GY0 / GBX0: GADDR replaces CADDR for the
restores, the saves and DRAW_CEL's rows; the stride is the smallest of
8, 16, 32, 64 that holds the group's width, so a line never crosses a
256-byte page and DRAW_CEL's "low byte of the row + screen byte" stays
an 8-bit add (DC_ROWLO keeps the row's low byte minus GBX0, the add
wraps inside the page; `or` became `add`). COPY_TO/FROM_LINEAR and
DB_WHOLE take the stride from GSTRIDE. Outside SPRITE_UPDATE the target
is the compose buffer (TARGET_COMPOSE), so add.to.pic and show.obj are
unchanged.

Differences from the step as planned: the group buffer is filled from
the compose buffer and copied back to it after the group (RECT_COPY),
and SPRITE_BLIT still blits from the compose buffer. Filling from the
screen must wait: SPRITE_BLIT runs after the frame interrupt, so while a
group is composed the screen can still be behind the compose buffer.
A group too large for the buffer is composed in the compose buffer as
before (no strips yet).

Checked: the 2-room tests unchanged (rooms 1 and 2 0 bytes differ,
save/restore/inventory/restart, add2 0 differ, show.obj); a sweep of all
rooms (tests/groupcount.py, probe at SU_TARGET_SET): 11,056 groups in
the group buffer, 16 too large, in rooms 11 (3), 33 (2), 41 (1),
46 (7), 63 (3); no crash, the screens looked right.

| Room | Cycles/s (step 1) | Groups | LDI_CHAIN (step 1) | WF_LOOP wait (step 1) | Idle |
|---|---|---|---|---|---|
| 2 | 14.8 (16.5) | 247 | 6.1% (3.5%) | 9.8% (15.1%) | 10% |
| 6 | 9.7 (10.6) | 174 | 4.4% (2.5%) | 19.9% (24.7%) | 23% |
| 42 | 11.8 (13.4) | 238 | 5.4% (2.2%) | 23.8% (31.9%) | 27% |

This step pays two copies a group (in and back), 2-3 points of CPU in
LDI_CHAIN plus the setup, and 9-12% fewer cycles a second: a cycle that
misses its frame waits for the next one, so the loss in cycles is larger
than in CPU. In the end design the copy back goes (the group buffer is
blitted to the screen instead of the compose buffer) and the copy in
reads the screen, so one copy remains. Still to do: the fill from the
screen after the pending blits, and strips (or another place) for the
16 large groups.

**Step 3: sprites off the compose buffer (2026-12-24).** The plan's
step 3 (pictures in U3) needs U3, which the compose buffer fills until
it goes; and the windows restore from the compose buffer. So the
order changed: this step takes the sprites off the compose buffer, the
picture redraw, the windows and the removal follow (15.4 renumbered).

- **The group buffer** is filled from the screen (VID_IN, RECT_COPY)
  and blitted from: BLIT_TAB (8 bytes an entry: the rectangle, its
  source, its stride) replaces lowram's BLIT_LIST; SB_RECT and both
  blitters take the source's stride (the stack copy's delta grows by
  64 - stride a line). Groups share the buffer (GB_TAKE, at a multiple
  of their stride); a group that does not fit waits for a frame and
  blits what is pending. The update starts by blitting anything still
  pending (the screen must be current).
- **Strips.** A group taller than the buffer holds at its stride goes
  in strips of lines: CLIP_Y0..CLIP_Y1 clip the restores and saves
  (CLIP_ROWS) and DRAW_CEL (DC_VCLIP: rows outside are skipped as
  hidden, no fast paths or row cache then); only the last strip keeps
  the books (DRAW_ORDER, NEW_IS_DRAWN). Its first strip takes what is
  left of the buffer, the strips after it blit without a frame wait.
- **The compose buffer** holds the picture and the add.to.pic cels,
  no objects. show.pic copies it and forgets the objects (drawn at the
  next update); updates wait for show.pic after draw.pic (PIC_SHOWN). A
  band that closes over a drawn object first takes all the objects off
  the screen (ERASE_ALL: their saved backgrounds back, last drawn
  first, around rows bands hide; no cel drawn, the loops may be gone)
  and forgets them; add.to.pic does the same (pic.a80's ERASE_DRAWN);
  show.obj only forgets them (show.pic follows). So the objects vanish
  for an update when a window closes: step 5 (rows saved) ends that.
- **Where.** The group buffer sits after the program (64-aligned:
  strides <= 64 never cross a page), PRI_BUF after it, HEAP_END back to
  $C000; it has to stay below $8000 (the screen pages in over U2).
  1,536 bytes cost two add.to.pic cels in the sweep (room 34's sign,
  one after room 65: "no room", now counted by a probe on ADD_NO_ROOM);
  1,024 bytes cost none. This is the temporary price of having both
  buffers: step 6 moves the group buffer into U3.

Checked: the 2-room tests unchanged (add2.sh now reads the priority
data across $8000 from the U2 bank: it starts at $7540 now); show.obj's
two screens differ in two animated objects (drawn an update later after
show.obj, so a cel apart). Sweep of all rooms: no crash, 11,023 groups
in 11,222 strips, 60 erases, no add.to.pic cel left out; the screens
looked right. (tvcagi.a80, the sprite demo, has not fitted below $8000
since step 2: $815A.)

| Room | Cycles/s (step 2, step 1) | Groups | LDI_CHAIN | WF_LOOP wait | Idle |
|---|---|---|---|---|---|
| 2 | 14.8 (14.8, 16.5) | 248 | 5.0% | 10.0% | 11% |
| 6 | 8.7 (9.7, 10.6) | 158 | 4.2% | 17.7% | 20% |
| 42 | 11.5 (11.8, 13.4) | 232 | 4.3% | 23.9% | 27% |

Room 6 has a group of 53 lines x 30 bytes (1,696 bytes at stride 32),
larger than the buffer, every cycle: two strips and a frame wait for
the first (19 waits in 85 cycles; 32 before the first strip used the
room left). A buffer of at least 1.7 KB in U3 (step 6) avoids it.

**Steps 4 to 6: windows, the picture redraw, no compose buffer
(2026-12-24).** The windows went first (they needed the compose buffer
least), then the redraw and the removal together.

- **Windows (window.a80).** A band saves each play row it newly hides
  (256 bytes) into a slot taken from the top of the loop heap
  (VIEW_LOW moves down; the heap is flushed when loops are in the
  way). The floor is the room's loops (LOOP_FLOOR), or the heap's
  start while a print waits or the inventory screen is up (SLOT_DEEP).
  The drawn objects' saved backgrounds go into the copy
  (ROW_UNDER_OBJECTS), so a slot holds the clean picture. A closing
  band puts its rows back (ROW_BACK); a row without a slot asks for a
  redraw. Slots are dropped on new.room and restore.
- **The pictures in U3.** ROOM_LOAD copies the room file's pictures to
  PIC_STORE ($C800..$EA00) and relocates their entries (PICS_UP); the
  heap starts where they were. draw.pic unpacks only the priority data
  (PRI_BUF, after the program) and remembers the picture (PIC_VISUAL).
- **The redraw (PIC_REDRAW).** show.pic, and a band closing over a row
  it has no slot for: the objects blitted and forgotten, the hidden
  rows swapped with their slots (or saved first: SLOTS_ENSURE), the
  picture unpacked straight into the video RAM, the add.to.pic list
  replayed (ADD_REPLAY: the room's script, each cel drawn onto the
  screen through the group buffer, CEL_TO_SCREEN), the hidden rows
  swapped back. add.to.pic on a shown picture draws its cel the same
  way (ADD_ONTO_SCREEN). show.obj saves the screen under its cel and
  puts it back.
- **U3.** GROUP_BUF $C000 (2 KB: room 6's large group fits in one
  strip), PIC_STORE, PRI_SPAN, COLOUR16, SAVE_POOL. Code that pages the
  video RAM in stays in the main program: overlays run from the heap,
  which can reach U2 (show.obj's screen copies are RECT_SAVE and
  RECT_RESTORE in sprite.a80).

Checked: the 2-room tests (states, uitest, add2) unchanged; show.obj's
screens differ only in the animated objects. Sweep of all rooms: no
crash, the screens looked right (room 99 ends in the game's restart as
before).

**Steps 7 to 9: the room file carries the messages and views
(2026-12-24).** With the compose buffer gone every room had at least
2.6 KB spare below $C000 and 3 KB in U3, so the measurements changed
the plan:

- **Kept from 15.7:** one file per room, read in one pass at the room
  change; picture 80 left out of room 8 (manifest "skip_pictures").
- **Changed:** the file stays a buffered CAS file (tape, NanoSD and disk
  all read it; YATE reads plain files too, but nothing gains from it).
  The packed priority data stays with the picture in U3, not first in
  the file (U3 has room for it; draw.pic unpacks it from there). Room
  27's pictures (5,611 bytes) overflow U3: its priority data goes to the
  low part. The SN streams stay in their S file, read at the room change
  into the heap (no room is short of heap now); the video RAM place for
  them is not needed.
- **Logic 0's messages** (3,488 bytes) live in U3 from start (L0_MSGS,
  PIC_STORE's start; copied from an image in AGI.CAS). A room file's U3
  part follows them (ROOM_U3, 5,216 bytes).
- **The file:** words and sounds, then the U3 part (read into PRI_BUF,
  copied up between two ROM calls with the paging put back:
  ROOM_U3_PART), then the unit. The U3 part is assembled for ROOM_U3
  (disp): no relocation at the load.
- **What a room carries** (roomunits.py, the order is the priority):
  its pictures; then its own logic's messages, the other logics'
  messages (smallest first), the shared logics' views loaded during
  play (outside an isset(f5) block), the shared views loaded at entry.
  Each goes to U3 while it fits (python counts), else below the heap
  where the heap keeps LOOP_NEED + 512 (the assembler decides there:
  only it knows the logics' size), else stays in its M or V file. The
  unit's lists say where (RH_MSGS, new: db logic, dw address; address 0:
  the file); MF_FIND copies a message from memory, MSG_LOAD reads the
  file as before; VIEW_ADDR goes to the files for an address 0.
- **Ego's view** is still read from its V file when the room lacks it,
  at the room change (OBJECTS_NEW_ROOM gives ego its view again).
  Carrying every view ego may wear (EGO_VIEWS: the alien uniforms) into
  every room was tried and dropped: it bloats each file for views
  rarely worn.

The full build: 251 of 252 message blocks in memory (room 70 leaves its
own, 2.1 KB, in M070); the shared views left in files are in rooms 19,
24, 34, 49, 50, 53, 55 and 57, mostly the alien views logic 119 loads at
entry (room 53 still reads view 169 during play).

Checked: the 2-room tests unchanged; the sweep of all rooms (no crash,
the screens as before); NanoSD in slot 1 (rooms 1, 2, 3, 24, 53, 27);
the SN card. A probe on MSG_LOAD and on VIEW_LOAD's file open over the
whole sweep: messages read from files only in the intro (before the
first room) and in room 70; every view read is at a room change (the
read follows the room file's, which takes about 100 frames on the
card). The 2-colour play field seen in single frames of the slot
machine (room 75) was not the game: those screenshots were taken one
instruction past the end of a frame, where YATE's Screenshot.Take draws
the video RAM in the mode set at that moment. The mode writes (PORTLOG
with the beam line) are at the right lines in every frame. The test
harness now saves the last completed frame.

### 15.6 Risks

- **Room 24 has 22 bytes spare** (budget.py; roomparts.py, counting the
  engine as built now, finds it 1,534 short: see 15.7). The new code grows the engine and moves
  the heap's start up (removing the COMPOSE code wins some back). If it
  ends up larger, room 24 leaves out logic 110's messages (266 bytes).
- **Speed.** The group buffer adds one copy (screen to buffer) per group;
  fast mode's 20 cycles a second must still hold (step 1's baseline).
- **The video RAM over U2.** Copying from the screen and unpacking into
  it need U2 out: the source must be in U0, U1 or U3, never in the heap
  above $8000.
- **A room's file grows** by its views and messages: one longer read at
  the room change instead of several during play.
- **add.to.pic redraw** needs its views: they are all in memory now
  (step 8), so step 4's list redraw relies on step 8 for rooms whose
  added cels came from V files.

### 15.7 The room file (decided 2026-12-24)

One file per room, plain binary (no CAS/UPM header; as MegaCartMenu's
LoadBinaryFile: the first bytes read one by one, the rest with block
reads). It replaces today's R (unit, words, sounds), V, M and S files for
the room. Separate files stay for: show.obj's O files, AGIPIC, logic 0's
messages (read once at start), the state-dependent views (below) and the
M files of the logics a tight room leaves out.

**Header, 16 bytes**, read with single-byte reads: a magic/version byte,
the room number, then the length of each block (dw), 0 for a block the
room does not have; spare bytes up to 16.

**Blocks, in this order:**

1. **Packed priority data.** Read into scratch space at the top of the
   free heap and unpacked to the fixed PRI_BUF (with its add.to.pic
   room). Putting it first keeps PRI_BUF and everything after it at fixed
   addresses per room (the logics are assembled for them), and the packed
   copy never takes space in the final layout. (The user's idea had it
   last, expanded to the end of memory; first gives the same memory with
   fixed addresses.)
2. **Compiled logics**, read straight after the unpacked priority data.
3. **Packed views**: the views the room loads during play and the
   always-loaded ones of the first cycle.
4. **Packed messages** of the logics that fit.
5. **Packed picture(s).** Read below $C000, then copied to U3 (the ROM
   maps U3 out during file reads; the picture is unpacked into the video
   RAM, which pages over U2, so its source cannot stay at $8000-$BFFF).
6. **The word list** (into the video RAM, as now).
7. **Speaker sounds**, into the video RAM after the word list.
8. **SN music streams**, read only when a sound card is present, into
   the same video RAM place as the speaker sounds, over them; without a
   card the file is closed after block 7.

**Sound in the video RAM.** The word list and the speaker sounds live
in a spare part of the video RAM, $B200-$BECF (WORDS_MAX, 3,280 bytes),
copied there through PRI_BUF as now: the speaker sounds take no heap,
so dropping them in SN mode frees nothing by itself. The gain comes from
putting the SN streams in their place: with a card the SN block is read
after the speaker block to the same address (no copy; at most 680 bytes
of speaker sounds read for nothing, against up to 2,123 of SN streams
without a card if SN came first). Then the streams take no heap:

| | Rooms |
|---|---|
| word list + SN streams fit in the 3,280 bytes | 62 of 65 rooms with streams, 24 (2,224), 53 (2,572) and 57 (2,586) among them |
| over | 64 and 67 (by 80), 70 (by 898): streams in the heap as now |

The SN player (PSG_TICK, in the frame interrupt) reads its stream from
the video RAM: it pages the video RAM in for the tick's bytes and
restores the paging (P_SAVE) before returning. Safe: the interrupt code
and the stack are outside $8000-$BFFF; a few dozen cycles a frame. Where
a room's streams stay in the heap, the player reads them there as now (a
flag per room).

After the load the memory holds only what the room uses; U3 holds the
group buffer, logic 0's messages, the packed picture and the loop cache's
second area.

**What fills the tightest rooms** (tests/roomparts.py; the model's
25,839 bytes of heap and U3):

| | Room 24 | Room 53 | Room 57 |
|---|---|---|---|
| Views | 9,471 | 8,963 | 8,772 |
| Logic code | 3,276 | 6,994 | 6,098 |
| Priority data (unpacked) | 5,566 | 4,726 | 3,700 |
| Picture (packed) | 3,934 | 1,817 | 1,628 |
| Loop cache | 3,105 | 2,625 | 3,418 |
| Messages | 1,637 | 3,930 | 3,911 |
| SN streams | 326 | 462 | 462 |
| Short by | 1,534 | 3,763 | 2,234 |

Room 24 is the cave (the most detailed picture, five views of 1.2-2.1
KB); rooms 53 and 57 share the Sarien ship's logics 119 (guard droid),
121 (vent, trunk) and 122 (the guards' talk, 1.6 KB of messages).

**Three changes that shrink the rooms** (tests/liveviews.py):

- **Ego's view moves with ego.** Today a room includes every view ego
  could wear when it walks in (EGO_VIEWS: the Sarien uniforms and the
  rest); ego brings only one. On new.room ego's current view (packed
  loops) is carried into the new room's heap, and the room files leave
  out the views that are there only for that: 2,104 bytes in room 53,
  1,464 in 57, some in many rooms. The carried view takes the room of
  the largest of them (about 700 bytes).
- **State-dependent views read at room entry.** Most views are loaded in
  the room's first cycle (the f5 block), and which ones depends on the
  story: room 24 loads the Orat or the spider droid's views (v82, f97;
  about 1 KB never needed together), rooms 53 and 57 load by the guard
  picked at random (v160), ego's costume (v81) and has(o14). Those views
  stay in V files read during the first cycle, which is part of the room
  change, so play still reads nothing. A view loaded during play (room
  53: 159, 169, 190, 1,247 bytes) must be in the room file. roomunits.py
  tells them apart (load.view inside the f5 block or not, with v0 known;
  liveviews.py has the scan) and the budget counts the largest state
  combination, not the sum (still to work out per room).
- **Picture 80 left out of room 8.** Room 8 draws picture 80 and then
  picture 8 before anything is shown; draw.pic starts the picture
  again, so 80 is never seen: about 2.6 KB saved in room 8.

With the first two the gaps become roughly 2.4 KB (room 53), 1.5 KB
(57) and 0.5 KB (24), estimates until the state combinations are
counted. What is left is covered by logic 122's messages (back to its M
file) and the state-dependent views of rooms 53 and 57; the SN streams
no longer count (they go into the video RAM), which wins 326 (room 24)
and 462 bytes (53, 57).

**Rooms with two pictures:** 10 (picture 104, 398 bytes, after a timed
event), 64 and 67 (picture 42, 678 bytes, after an event) switch during
play to a small picture, which stays in the room file; room 8's second
picture is the one left out. No room needs two large pictures, so no
room is split by picture. Splitting room 24 by state (before and after
the spider droid) would work, but the state-dependent views do the same
without a second room file.

## 16. Milestone 7 — the whole game, played (started 2026-12-24)

A scripted walkthrough, `tests/walk/sq1.walk`, played by `tests/walk` (see
tests/README.md) on the full build from the NanoSD card. It types, presses keys,
waits for variables, flags, rooms and ego's place, checks the score, dismisses
the message boxes and saves states, so each stretch can be replayed from the
last one (`--from`). A random roll that goes against the player (a Sarien in
the doorway) is tried again from a checkpoint, as a player would restore.

**Progress:** the whole game, start to "THE END", 194 of 202, in stretches
replayed from saved states: Arcada; Kerona (the caves, Orat, the skimmer, the
boulders); Ulence Flats (the bar, the slot machine, the ship and the droid);
space (sector HH, the asteroids, the jetpack to the Deltaur); the Deltaur
(trunk, laundry, uniform, armory, the guard gassed from the walkway, the
self-destruct code, the escape). **Done 2026-12-24: the whole script plays
from boot to the end in one run** (152 528 frames, about 51 minutes of game
time, 145 tries again from checkpoints where the game rolls against the
player).

What makes it repeatable: every random roll that can go against the player
is checked once the room has rolled it and the stretch is tried again
(Sariens in Arcada's rooms 2, 4, 5, 7; the Deltaur's enemy per room after
the lift trip; the corridor Sarien wanted for his 3 points); waits are for
conditions, not times; ego's stops are checked where the margin is small
(room 70's slot machine: 122..124, between its line and the hidden
columns). Kerona's spider droid: room 15's droid timer (restarted by the
hologram's trip there) is waited out before the rock, else its droid comes
after the rock and Orat's water does nothing with a droid along.

Harness features grown on the way: `label`/`goto`/`if COND then CMD` (with a
guard against a loop that never ends), `keep NAME VALUE` and named sides in
conditions, `typeword` (typed, Enter later), checkpoint/`require` with
spread-out retry delays, `poke` (an engine fix into an old state), and the
values `control`, `pc`, `sp`, `cN` (a byte as the CPU sees it), `mN`, `bN`.

**Found and fixed on the way:**
- `random` gave the same numbers in every game: the seed was fixed. It is
  stirred with the frame counter at every call now (AGI seeds from the clock).
- Loops are fetched lazily (CEL_PTR at draw time, cel sizes for placement
  from the view tables); AS_NEW carries the background over when a drawn
  object gets a bigger save buffer.
- Room 20's picture offset is 24: Orat's cave mouth (ego x 148..150) was in
  the hidden columns. `tests/walk/hiddenscan.py` checks every room's ego
  position tests against its hidden columns; room 20 was the only one.
- A `move.obj` ends at a border for ego too, not only for other objects
  (room 61's airlock moves ego up to its horizon and waits for the flag).
- The game clock (v11 seconds .. v14 days) was never counted; room 65's
  keypad waits 15 seconds by it. Counted from the frame counter now.
- `wander` turned only at walls: when its count ran out, the decrement left
  255 and the new-count loop kept it. A fresh 6..50 count each turn now
  (room 19's droid had paced one ledge for ever).

**Testing note:** a saved state holds the engine it was made with, but the
room files are read from the build folder: after a rebuild, an old state
must run with the old build's files (a worktree of that commit), or the
room code calls the new engine's addresses and crashes (seen as a stack
underflow on the next room change).

**Not bugs, but worth knowing when playing the port:**
- The screen shows 128 of AGI's 160 columns. While ego's centre is off the
  screen and it walks sideways, the engine repeats its steps until it is back
  in view, at an edge or blocked (`HIDDEN_STRIP`): ego cannot be stopped in
  the hidden columns (room 9's airlock route goes through them).
  `tests/walk/route.py` plans walks with that rule. Since 2026-12-26 ego is never
  unseen: where it stops in those columns (an edge without an exit, a wall,
  walking up or down there) it is drawn with its centre at the screen's
  edge, half of it showing (EGO_IN_VIEW moves O_X for SPRITE_UPDATE only and
  puts it back: edges, posn tests and walls stay AGI's). Keeping ego out of
  the hidden columns instead was tried and dropped: rooms 9, 28, 51, 53, 57
  and 62 have their ways between on-screen places through them (room 9's
  airlock). `tests/walk/edges.walk` checks room 5's left side.
  `tests/walk/entryscan.py` lists where ego coming in from a side stops in
  the hidden columns: mostly sloped walls (as in AGI, now drawn at the
  edge); an add.to.pic in rooms 3 and 5 (the dead crewman, ego stops at it
  at x 150 / 147); one base-line row of an object in rooms 4, 6, 18 and 19.
  Room 3's offset is 32 since (22..32 fit): ego at the crewman is in view.
  Room 5 allows 20..22 only: ego there is drawn half at the edge.
- Priority data reaches over `$8000` in big rooms (room 9: 5238 bytes from
  `$75BC`); it is read with U2 paged in, as it must be. A memory read from a
  debugger at a frame boundary may see the video RAM there instead.
- Decompiled logics label flag 3 `said_accepted`; it is AGI's "ego touches a
  signal line" (control 2): Kerona's cliff path falls and the arch's beam.
  The decompiler also shows some `||` as `&&` and nests code wrongly at its
  "stray FE" marks; `gen/logic/logic_NNN.a80` shows what really runs.
- Room 48 (the Deltaur's lift): 20 cycles after entering, walking left on
  the upper floor with the pulseray always trips Roger (he loses the helmet
  and the Sariens shoot on sight). It is the game's design; the corridor
  Sarien is then shot while he is still walking in.

## 17. Text in the 4-colour mode (the default since 2026-12-24)

`build.ps1` (also `-AllRooms`) assembles with `TEXT4`: the text bands use
the 4-colour mode (256 px across) with the same 8 x 8 font, two bytes a
glyph row: 32 columns; the display texts are laid out for them at build
time (below). `build.ps1 -Text2` builds the old text instead: the
2-colour 512 px mode, 64 columns, AGI's 40 centred (`TEXT_COL0` 12),
byte-for-byte the build from before section 17.

**Chosen (2026-12-24): the 4-colour text.** It looks better at 4:3. A
6 x 8 font (42 columns) was tried first and dropped: the squeezed glyphs
looked bad. The 2-colour text stays as `-Text2`, for comparison.

- **The screen at 4:3.** The CRTC's R0 is 99: a 64 us line of 100 bytes,
  80 ns a 512-mode pixel. YATE's 640 x 288 frame (51.2 us x one field) is
  about the visible PAL screen, so on a CRT a 512-mode pixel is 0.6 as
  wide as a line is high. Raw screenshots look squashed to 60 % of their
  height; scale them to 640 x 480 (or 960 x 720) to judge text.
- **Next to the PC.** A 4-colour character is 2.5 % of the screen's width,
  the same as AGI's on the PC (8 of 320). It is 2.8 % of the height
  (PC: 4 %). The port shows 128 of the picture's 160 columns, so 32 text
  columns cover the visible picture the way 40 cover it on the PC. A
  2-colour character is half as wide.
- **Glyphs** (`text.a80`, `PUT_GLYPH`): ink is colour 1 only (the high
  nibble), so a band's ink is still `PORT_PAL1`; the interrupt and the
  split list are unchanged apart from `MODE_TEXT`. Columns from 32 are
  not drawn.
- **Pop-ups:** 29 columns of text (AGI: 30). The box is 31 columns,
  248 pixels: its width stays a byte. The frame is drawn with pixel spans
  (`SPAN4`). Solid fills (the status bar) use `TEXT_SOLID` ($f0).
- "Sound:" moves to column 22 (`SOUND_COL`). The inventory's names go
  in columns 0 and 16 (the longest, "Xenon Army Knife", is 16), its
  headings centred in 32; "Press a key to return to game" (33 was too
  long).

**The layout** (`tools/layout32.py`, run by `logic2z80.py --text4`).
93 display texts went past column 32 (84 placed, 9 `display.v`). They are
laid out again in the bytecode's own arguments and messages: nothing is
inserted, so the jumps stay as they are.
- Every `display` moves 4 columns left, from its column and then from
  its leading spaces, so centred text stays centred. Spaces beyond
  column 32 go. A row of 38 spaces (it erases a row) becomes 32.
- A block (displays one after another on consecutive rows) with a line
  still too long is wrapped again to 32: its lines joined into
  paragraphs, with a line break kept where the next word would have
  fitted (the author broke the line there), centred if the block was.
  The block goes into the first display's message, lines apart by "\n";
  the other displays print an empty message (one added message).
  Blocks below a grown one move down (keeping a free row), the whole
  run up if it no longer fits. A text may grow from row 23 into 24,
  never into row 22: that is the input band, at the bottom of the
  screen, while 23 and 24 are over play rows 20 and 21.
- `clear.lines` over a grown text's rows clears its new rows too (logic
  70's lines take turns on row 1; the short one must not leave the
  long one's second row).
- `get.string`: its prompt and the typed text move as one line (the
  log-on screen's "First Name:" at column 5, 18 characters).
- `OVERRIDES`, where wrapping cannot help: logic 33's "Warning: Damage
  Situation Critical!" (row 0, the status row: "Warning: Damage
  Critical!"), logic 75's bet keys on row 24 (single spaces), logic 8's
  escape-pod text ("of the vehicle bay into space.": two rows, not
  three).
- `gen/layout32.txt`: every changed screen, 40 and 32 columns side by
  side (105 screens). Logic 31's cartridge pages grow by about 2 rows.
- At run time (`DISPLAY_MSG`): wraps at column 32, and a line that would
  pass it starts further left (`DM_FIT`): `display.v`, the clock and
  texts with `%` variables. `print.at` moves 4 columns left too (at
  least 1, for the frame), its width kept inside the 32 columns.

Checked in the emulator (then still built with a `-Text4` switch): the credits in `set.text.attribute` colours, the log-on screen,
the status line, pop-ups, the input line; with the layout: the log-on
screen, the Data Archive's screens (logic 1) and room 31's cartridge
pages, the inventory, all inside the 32 columns. The whole walkthrough
plays on it to THE END, score 194 as with the 2-colour text (entering
room 50 includes the walk across room 49: 910 frames against 798, so its
limit is now 1500). The saved states in `tests/walk/full` were made again
with the 4-colour build; `-Text2` builds need their own. `tests/regress.sh`
builds with `-Text2`: its reference screenshots have the 2-colour text.

The sprite demo (`build.ps1` without `-Game`, `tvcagi.a80`) no longer fit
below the video RAM (it ended at $82BA, and its group buffer came after):
its priority buffer and group buffer moved to U3 at $C000, as in the
game. The compose buffer there holds a new picture only until it is on
the screen, so the visual data is unpacked first, then the priority data
over it. It ends at $7046 now. Its input-band line has 32-column places
with TEXT4.

## 18. The column maps checked (2026-12-24)

The 22 rooms the analysis left as "conflict, to decide (cut/pan)" had
offset 16 as a placeholder, and the others had analysis.json's crop
guess. `tools/colcheck.py` checks every picture against what its room's
logics need to show, in AGI x:
- `position` / `reposition.to` / `move.obj`: the object's columns, as
  wide as the widest view the room gives it (ego: view 0, not its
  deaths); a miss is "hard" when over half of it is hidden;
- `add.to.pic`: the cel's columns;
- `posn` / `obj.in.box` / `center.posn` / `right.posn`: hard when no
  place in the box shows the whole object (the player must be able to
  stand there in view).

A command counts only in the rooms its enclosing ifs allow (`v0 == N`:
logic 110, Kerona's droid, places it per room), and a room's needs count
against its own picture (rooms 8, 10, 64, 67 also draw a scene's
backdrop: checked by hand). Needs at the picture's edges (x <= 1 or
>= 158) are left out: the hidden strip walks ego through them.

What it found, and what was done (each picture's `why` in manifest.json):
- Moved where something was cut that another offset shows: 3, 5 → 22
  (room 5's door and ego placed at x 27), 4, 6, 8 + 80, 27, 31, 53, 65 →
  26 (room 27's acid drip at x 146 was wholly hidden; room 65's keypad
  digits), 29 → 10, 42 → 28 (space: room 42's flights to x 142, room
  63's debris), 43 → 18, 51 → 14 (the wall panel), 54 → 28, 57 → 24,
  58 → 4, 64 → 6, 67 → 22, 73 → 30. A before/after sheet of the full
  pictures showed no scenery lost that the rooms use.
- Kept: ego's entrances at the far edges (16, 18, 19, 23, 26, 49, 50,
  2), objects that walk out at an edge (1, 2, 10, 17, 24), misses of 1–3
  px (9, 11, 37, 47, 52, 55, 56, 60), the symmetric cockpit (41), and the
  hand-chosen 20 (the mesa path and Orat's cave) and 70 (the walkthrough's
  slot-machine stop, x 122..124).
- No room needs a `cut` or `pan`: in none does a thing the player must
  see or reach lie hidden at the best offset.

Values from variables (`position.v`, `move.obj.v`) are not seen by the
checker; the walkthrough plays them.

The walkthrough, played again, needed these of its steps changed: room 4
(ego now in view at x 147: it walks left past the frame's post before
going down), room 6 (the hidden strip leaves ego at another x, so the
walk up to the button may end above its line: it steps back down), room
26 (a margin on the signal box stop). Room 33 then failed every time:
the offsets change the timing before it, so the rocks fall elsewhere,
and the dodge's tap on Right was lost, because the cursor keys were read
only at the start of a cycle (about 9 frames there) and a 5-frame tap
fell between two reads. The frame interrupt now keeps the cursor keys
that went down (`CURSOR_DOWN`, input.a80) and `READ_INPUT` takes them, so
no tap is lost; the walk also tries room 33 again from a checkpoint after
a hit. `KEY_FLUSH` emptied the key queue no more since the memory
redesign moved `KEY_PREV` to low RAM (it zeroed two bytes of the buffer
instead of the head and tail): fixed with it.

With no tap lost, the harness changed too: `key` gives no press when ego
already walks that way (it would stop it, as on the PC: the old script
leant on that press being lost), and it waits until a cycle has taken
the tap before it looks at v6 and tries again. `require COND tries N`
sets how many goes a checkpoint gets: 200 for room 33 (about one go in
twenty passes without a hit) and the slot machine (about one spin in
fifteen wins). Room 70 now waits at the bar for the patron at the slot
machine to leave (f40) before ego walks up to it: ego standing at the
machine blocked his way back, and he never left. Room 48 (the
Deltaur's lift) is tried again from a checkpoint when its droid stands
between ego and the lift.

## 19. One CAS file, the rest plain binaries; the whole walk checked (2026-12-25)

**The files.** Only the program is a CAS file now: `SQ1.CAS` (made by
TVCTape from agi.bin; `LOAD "SQ1"`, or picked in the NanoSD menu). Every
other game file is a plain binary, `[dw N][N bytes]`: `Rnnn.BIN` (room
units), `Mnnn.BIN` (messages), `Vnnn.BIN` (views read at room entry),
`Snnn.BIN` (sound card streams), `Onnn.BIN` (add.to.pic pictures) and the
overlays `AGIUI.BIN`, `AGITXT.BIN`, `AGIPIC.BIN`. The engine opens a file
by its full name, reads N with two `CAS_CHIN` calls and the rest with
`CAS_BKIN` (`FILE_OPEN`, `FILE_BLOCK` in loader.a80; `FILE_LEFT` counts
down). A room unit is read with exactly N bytes after checking that it
fits below `HEAP_END`, so the read-to-end-of-file loop is gone. Saved
games are still written by the ROM as CAS files (`AGISAVEn.CAS`).

Storage (allrooms, 327 files, 1,030,855 bytes, about 1007 KB):

| files | count | bytes |
|---|---:|---:|
| SQ1.CAS (program) | 1 | 30,067 |
| Rnnn.BIN | 82 | 883,135 |
| Mnnn.BIN | 99 | 55,023 |
| Vnnn.BIN | 57 | 26,827 |
| Snnn.BIN | 65 | 18,924 |
| Onnn.BIN | 20 | 13,015 |
| overlays | 3 | 3,864 |

The largest room units are R057 (18,443), R053 (18,202) and R062.

**The message check.** The walk harness now checks every print box
against the text: it reads the glyphs back from the video RAM (TEXT4:
2 bytes a glyph row, inverse ink) and compares them with `TEXT_BUF`
wrapped by a reference wrap (break at the last space that fits, the
spaces at a break skipped, long words cut, at most 19 lines). It found
two faults in `WRAP_TEXT`: a line of exactly 29 characters followed by
a space was broken a word early ("You are startled by the sound"), and
a double space at a break began the next line with a space. Both fixed.
It writes messages.log (every box), score.log (every point, with its
room and script line) and rooms.log (per room: sounds, and with `--sn`
whether the SN streams loaded).

Display texts are not boxes: the intro (logic 68) shows pre-spaced
40-column lines with `display.v`, which the build left to the engine;
the engine can only move a line left, so lines up to 36 long lost their
ends. layout32.py now wraps the three intro pages again to 32 columns,
centred (`DISPLAY_V_PAGES`; page 2 needs 17 rows for 16 messages, so its
last message carries two lines), and shortens the credits' first line
(`DISPLAY_V_TEXTS`). The slot machine's and the timer's `display.v`
texts fit already. The intro also stopped after its first page:
`sound(n, f)` did not reset f when the sound started, so once the title
music had ended, logic 67 restarted it every cycle and skipped the rest
of its logic (logic 68 among it). It resets f now, as AGI does.

**All 202 points.** The walk now takes the 8 points it left out: the
guard conversation in room 54 in the Sarien uniform (logic 122: "talk
sarien" +1, "yes" to the King's Quest question +5, "kiss sarien" +1)
and a second gas grenade in the armory (logic 51: show the card again;
wait at the counter until the droid is back, or it shoots ego as a
thief). Final runs from boot, one go each: 202 of 202 without a card
(132 boxes, none wrong) and with the SN card (139 boxes, none wrong).

Harness: it boots with the NanoSD menu off and types `LOAD "SQ1"` /
`RUN`. `--sn` puts a SoundMagic card in slot 1 (the Game Card starts
its own cartridge), waits 900 frames and sends an empty line first.
`halt` waits until a cycle has taken its tap: room 3 runs no cycle for
about 30 frames after its entry, and a second tap then started ego
again. A failure prints the debugger log (`watch`, `when`).

**Not in memory.** With the SN card, 19 rooms played their sounds on
the TVC's own tone generator because their SN streams did not fit
beside the room in the heap: 17, 18, 19, 20, 23, 24, 27, 34, 48, 49, 51,
53, 54, 62, 64, 67 (the title music), and partly 35, 50, 70. Fixed by
the streams in the video RAM (below). Room 70 reads its messages from
M070.BIN; room 8 leaves out picture 80 (never seen); some views are
read from V files at room entry.

**The SN streams in the video RAM (2026-12-25).** PSG_ROOM now reads a
room's S file into the free video RAM where the room's word file
already is (SND_VBASE .. ITEM_VNAMES): after the word list and speaker
sounds, or, where that is too short, over the speaker sounds (their
offset at SND_VBASE is cleared: every sound of the room is in the
streams). The ROM cannot read into the video RAM, so the file comes in
256-byte pieces through MSG_BUF (low RAM; PRI_BUF is empty in rooms 93
and 94), each copied with the video RAM paged into page 2 and the rest
of the ROM's paging kept (P_SAVE too, for the interrupt). PSG_PAGE is
the paging that shows the streams: PSG_TICK pages it in for the frame's
bytes, PSG_FIND for the table. Where they fit in neither place (room 70:
900 bytes short then) they went into the heap as before (now: one at a time, below). The word file's place
starts right after logic 0's table now (WORDS_VOFF = VMSG_SIZE: 158
bytes more, 3,438 in all), which is what rooms 64 and 67 needed.

| streams | rooms (of 65 with an S file) |
|---|---:|
| after the word file | 62 |
| over the speaker sounds | 2 (64, 67) |
| one stream at a time | 1 (70) |
| in the heap, if there is room | 0 |

The SN walk now loads the streams in every room it visits but 70 (two
of its four visits). Two script margins changed with the new timing:
room 33 allows two hits (five end the ride; the damage counts nowhere
else, and the retries from the checkpoint before room 78 vary little,
since room 78 swallows a delay of up to 330 frames), and the walk to
room 49 gets 1,500 frames. Both walks from boot: 202 of 202, no box
wrong (169 boxes without a card, 154 with it).

**Room 70's streams one at a time (2026-12-25).** Room 70's three
streams (2,126 bytes) were 745 bytes short even over the speaker
sounds, and the heap had room for them on two of four visits. Where
the whole block fits nowhere in the video RAM but the table and the
largest stream do, PSG_ROOM now loads only the table there (over the
speaker sounds) and PSG_FIND reads a stream from S070.BIN into the
place after it when its sound starts (PSG_HELD: the one there, so a
sound played again is not read again). The S file's header has two
more words for it (the table and the largest stream: 1,033 bytes in
room 70; the table's length), and the table ends with an entry $FF
whose offset is the block's end (a stream's end is the next entry's
offset). A read takes 13-20 frames; room 70's first cycle reads two
(its logic starts 62 or 63, then at once the music, 65). The room
for the code below the program: the card detection runs once from
the transient part after PROGRAM_END (psgdetect.a80) and the player's
variables are in the cleared buffers below $0B00 (lowram.a80): 9
bytes left below $16AC. A probe in the bar (with `dumpv`, the walk's
new video RAM dump) found sounds 65 and 62 in the video RAM byte for
byte as in the file and playing their full length (1,035 and 708
frames). The SN walk loads the streams in every room it visits with
an S file (room 70: four of four visits); both walks from boot: 202 of
202, no box wrong.

## 20. Deployment: SD card, MegaCart, two 720K disks (2026-12-25)

`python tools/deploy.py` (after `build.ps1 -AllRooms`) writes `deploy/`:

- **SD card** (`deploy/sd`, NanoSD and the like): the 231 files the game
  opens, 980 KB: SQ1.CAS, the three overlays, every R and S file, the V
  files of views left in their files, the O files, and only the M files
  the assembler left out of the units (`Rnnn.MSG_nnn: EQU 0` in agi.sym)
  plus M104 (room 0 has no unit: logic 0 calls logic 104 there).
- **MegaCart** (`deploy/SQ1.ROM`, 1 MB): the same files, SQ1.CAS first,
  through MegaCartImageBuilder (github.com/hightower70/MegaCart) in
  uncompressed mode: the engine reads files in pieces and skips through
  them. deploy.py stops if the builder had to compress. 68 KB free; the
  card starts SQ1.CAS itself. The card replaces only the tape reads, so
  save.game still goes to tape.
- **Two 720K disks** (`deploy/SQ1_1.dsk`, `SQ1_2.dsk`, VT-DOS; made by
  `tools/mkdisk` with YATE's FAT12 writer; `LOAD "SQ1"` starts it). FAT12
  720K has 112 root entries and no sub-directories, so:
  - The rooms are split. Disk 2 has the Deltaur and the Sarien ship
    (DISK2_ROOMS: 34-65, 70, 71, 75); disk 1 has the rest and SQ1.CAS.
    Rooms 0, 13, 77 and 92 (start/restart, the pod, death screens) are on
    both. Each disk has the overlays.
  - The files any room may need (the O files and the V files of no room's
    list: views ego can carry) would take 49 entries on each disk. They
    go into **SQ1PACK.BIN** on both disks: `dw length, db count, count ×
    (4 name characters, dw offset, dw length)`, then the files.
  - Disk 1: 99 files (13 entries free), 603 KB; disk 2: 93 files (19
    free), 511 KB. deploy.py keeps 9 entries free for saved games.

**Opening a file** (`FILE_OPEN`, loader.a80): the file itself; if VT-DOS
answers A1h (not found), the pack (`FO_PACK`, resident: show.obj runs
AGIPIC from the heap and opens O files, so AGIUI cannot be read in for
it); then AGIUI's `OVL_DISK` entry: "Please insert disk n and press a
key." (n the other disk, `DISK_NOW`), and the file is tried again. The
overlay runs on the game's stack and paging while the outer ROM call is
on hold; OVL_LOAD's `ROM_ENTER` writes its stack pointer into an
instruction (`OVL_NEST`) so the overlay's ROM calls go below the
waiting ones, and the stub does not nest (AGIUI.BIN itself missing:
the error comes back). After two prompts (both disks tried, the first
one back in: `FO_ASKS`) the file counts as not found, as on an SD card.
A file from the pack gives its length in HL like any other (a missing
`ld hl, (FILE_LEFT)` gave ego view 193 in room 1).

**VT-DOS and the interrupt.** VT-DOS puts its own handler at $0038
during its calls. The first interrupt after a call then ran the ROM's
handler with the game's stack in U3, which the ROM pages out: a crash.
`ROM_LEAVE` now calls `ROM_DONE`: our `JP INTERRUPT_ROUTINE` back at
$0038 and `ROM_PAGE` = 0. The interrupt's sound code (SOUND_TICK,
PSG_TICK) used to test "SP in U3" to know the game was running; it
tests `ROM_PAGE` = 0 now (a DOS may put its stack anywhere).
Writing the three bytes of the vector is a race: an interrupt after the
address bytes but before the JP ran VT-DOS's first byte (a one-byte
instruction) and then our address as code, which ended in the ROM's
reset at room 70. `ROM_DONE` now leaves the vector alone when it is
already ours (SD, MegaCart) and otherwise writes it with interrupts off,
restoring their state from IFF2 (`ld a, i`, read twice: an interrupt
taken during the first read shows IFF2 as 0). An unconditional EI there
broke start-up.

**new.room and the old picture.** NEW_ROOM loads the new unit, then
closes the popup (WIN_PLAY_CLEAR), which redrew the old picture with its
add.to.pic cels, whose views were the old unit's. Leaving room 37 for 13
asked for V107.BIN (silently missing on SD). PIC_SHOWN is cleared first
now, as show.pic already did.

**Room for it.** The disk code cost 272 bytes at first, and the walk
failed in room 54 (ego's armed view no longer fitted). START, CRTC_INIT,
IRQ_INIT, CTRL_INIT and the extra keys run once and now sit after
PROGRAM_END (`engine/init.a80`), read over by the room units; the disk
prompt and its text are in AGIUI. PROGRAM_END is $7753 (the build before the disk
work: $775A).

**The harness.** `walk.exe ... --disk DIR` boots with the HBF card
(VT-DOS 1.2, DIR/SQ1_1.dsk in drive A) and types LOAD "SQ1"; when
DISK_NOW changes it saves `disk_NN.png`, puts the other image in and
presses a key, and prints the file asked for. `--megacart ROM` boots the
cartridge. `stopat ADDR FRAMES FILE [CONDITION]` runs to an address (a
YATE condition, e.g. `a==107` or `sp>=0x1680 && sp<0x16B0`) with a
30000-instruction trace, dismissing boxes and swapping disks meanwhile
(how the crashes were found). The harness reads the game's variables
from the RAM itself: during a DOS call the CPU sees a ROM at page 0, and
reading through it gave false disk swaps.

**The MegaCart loader** (github.com/hightower70/MegaCart, a fix in that
repository: MegaCartLoader/ramfunctions.a80). Each 16K page of the image
starts with an 8-byte header ("MOPS" and the page switch). The block
read, `NONCOMPRESSED_COPY`, returned when the count ran out before it
checked for the page end: a block ending with a page's last byte left
the address at 0 of the old page, and the next read began with its
header. Room 14's unit (its U3 part ended there) gave "MO" as its load
address and the room did not load. Fixed by checking the page end
first; tested with an image padded so that R014.BIN sits as it did
(fails with the old loader, loads with the new). The loader is in the
image (MegaCartImageBuilder embeds it), so the builder was rebuilt.

**Result** (2026-12-25): the walkthrough 202/202 on SD with the SN card,
on the MegaCart, and from the two disks. The disk walk asks once: for
disk 2 on reaching Ulence Flats (R035.BIN); the rest of the walk (the
flats, space, the Deltaur) is disk 2 rooms, its pack and BOTH_ROOMS.

**Saved games and the way back to disk 1** (tests/walk/saves.walk,
tests/walk/disk1.walk). saves.walk saves in slot 1 in room 2, walks to
room 1, restores (ego back where it was, the parser takes a command),
asks for a slot never saved, cancels a save with ESC and restarts from
room 1. It passes on SD, from the disks (AGISAVE1 lands in the image of
the disk in the drive) and on the MegaCart, where the save goes to the
tape (about 40 s of ROM writing) and restore, which reads the cartridge,
says "There is no game saved in that slot". The tape writing left the
ROM's border colour: SV_BORDER sets it black again after a save.
disk1.walk resumes sq1.walk's state at Ulence Flats (disk 2 in), saves
in slot 2 (onto disk 2), restarts: "Please insert disk 1" for R002.BIN,
and the game begins in room 2. Restoring slot 2 then asks for disk 2
and the game is back at Ulence Flats: UI_RESTORE, given VT-DOS's A1h,
asks for the other disk (UI_DISK) and tries again; not there either, it
asks for the first disk back and says there is no such game (slot 9 in
disk1.walk). On SD and the MegaCart a missing save is another error:
no prompt.

Room 27's acid drips: sq1.walk waited for drips 2 and 3 to start over
at once; their timers are random, and after the restore change shifted
the timing, the SD walk did not get it in 41 tries. It now crosses in
two steps, stopping in the gap between them (x 102..108).

The harness's autook answers a box the frame it opens; a walk that types
a command just after an autook'd box must wait for it to close first, or
the first key typed closes it instead (the "ave game" of the first
version). New conditions: box, rom, megacart, disk, drive.

## 21. The help screen with the TVC's keys; the death screen (2026-12-25)

**The keys in the texts.** The help screen (logic 92: F1, or "help") and a
few texts in play named PC keys. `tools/tvckeys.py` gives those messages
the TVC's keys (Alt + 1..9, 0 for F1..F10, Ctrl+I for Tab), applied where
`logic2z80.Compiler` takes a logic's messages, so both text modes get them.
The help rows that named keys doing nothing here (ESC's menus, Ctrl-J,
Ctrl-R, + and -) name working ones instead: Alt+4 (see object), Ctrl+C
(clear the line), Alt+Z (quit). In play: "Alt+6 to fire Pulseray" (rooms
0, 51, 119 and the message in 51), "Alt+6 to Select Key" (65), the slot
machine's "Alt+0 To Quit", "Alt+4 bets $1 Alt+6 $2 Alt+8 $3" and "Press
Alt+0" (75; its layout32 override is gone, the new text fits 32 columns).

**Logics 92 and 100 were never loaded.** A room unit carries its own
call tree; logic 0 is resident, so what only logic 0 calls was in no
unit: 92 (help), 98 (Sierra's error print), 99 (debug commands) and 100,
the death. CALL_LOGIC skips a missing logic, so help did nothing and a
death froze the game: once v130 is set, logic 0 runs `call(100); return`
every cycle, and logic 100 shows the death's text, "Thank you for
playing", then takes only restore, restart, help or quit. sq1.walk never
died (`require v130=0`). 92 and 100 are resident now (`resident_logics`,
+725 bytes: PROGRAM_END $7A28); 98 and 99 stay out (no engine error
codes, no debug mode). Their messages are in no room (`file_messages`:
1.4 KB in every room file overflowed the MegaCart's 1 MB uncompressed and
would not fit disk 1): read from M092/M100.BIN when shown, which deploy
puts with room 0's files on both disks (11 and 17 root entries left).

**The start ran video RAM.** START began with VID_IN (video at $8000),
but the PSG player's image and PSG_DETECT come after START_END, and with
the longer program they lay past $8000: the start copied and ran the
BASIC screen and hung after "Found: SQ1.CAS". START now runs with all RAM
(VID_OUT) and pages the video in just before clearing it.

**Tests.** tests/walk/help.walk: Alt+1 and "help" show the screen, Ctrl+I
the status screen, the room comes back. tests/walk/death.walk (from
sq1.walk's arcada3.st): saves, enters room 7 until a Sarien comes (v64
above 50, his countdown v138 ending with ego right of x 80: tried again
from a checkpoint) and shoots, checks the three boxes, opens help while
dead and restores the saved game (on the MegaCart: not found, the save
is on the tape). sq1.walk: entering Ulence Flats on the disks may wait
for the arrival's text: `enter 35` gets 600 frames. Results on this
build: sq1.walk 202/202 on SD+SN, MegaCart and disks; saves.walk,
help.walk and death.walk on all three; disk1.walk.

**The keys walked** (tests/walk/controls.walk): Alt+2 and Ctrl+S turn the
sound off and on (f9, the status line); Alt+3 puts the last line back,
Ctrl+C clears it; Alt+4 and Ctrl+I open the status screen (a text band:
harness condition `band`); Alt+5, Alt+7 and Alt+9 open their boxes and
ESC goes back; Alt+Z asks to quit and ESC keeps playing; "pause game"
waits for a key; ESC alone (the PC's menus) does nothing. Then all 9
slots saved (slot 1 twice), and restoring 2, 9 and 1 gives each its
place (not on the MegaCart: the tape). Passes on SD, MegaCart and disks
(AGISAVE1-9 in disk 1's root with the game's 101 files). New harness
conditions: text, input, band.

## 22. A save onto a write-protected disk (2026-12-25)

**What happened.** VT-DOS answers a disk error (here "Write protected
disk") with "Abort, Retry or Ignore (A/R/I)?" and waits for a key. The
game's screen is not the ROM's editor screen, so the player saw red
stripes over the picture and a game that seemed frozen; A did give
"The game could not be saved.", but nothing said so.

**VT-DOS's disk-error routine** (the VT-DOS book, 4.4.46, function 83H):
a program's routine that VT-DOS calls instead of asking, with B = the
error, C = the drive (A = $FF if Ignore may be offered), and that answers
A = 0 (ask as usual), 1 Abort, 2 Retry, 3 Ignore. Abort gives the error to
the call (CAS_CREATE / CAS_BKOUT), no message. The game cannot call
function 83H (it is VT-BDOS through $0005, which the game's page 0 does
not have), so the engine writes the routine's address where VT-DOS keeps
it: the word at $DFF8 of the card's RAM (VT-DOS 1.1 and 1.2: `ld hl,($DFF8)
/ ld a,h / or l` at ROM page 1 $CACB before the question at $CB01). The
HBF card shows 4K of ROM at $C000 and its 4K RAM at $D000 when page 3 is
EXT ($C0 in port 2) and port 3's bits 6-7 hold its slot (EXT ROM 2.1:
OS_PORT3 $0B11). The slot is the one whose entry in the ROM's card table
($0040 + slot * $30, page 0 below the game's $0100) reads 4,"DISK",0,0,0,
"VT-DOS".

**The engine** (ui.a80): UI_SAVE sets the routine (SV_HOOK, SV_ABORT: A =
1) after ROM_ENTER and puts the reads' routine (section 23) back before
ROM_LEAVE on both ends. Other errors while saving (no disk, a bad sector)
fail the same way. No card table entry (SD cards, MegaCart, UPM): nothing
is written.

**Test** (tests/walk/savefail.walk, --disk; new harness command `protect
on|off`: the drive's "Write-Protected" menu item): save onto the
protected disk gives "The game could not be saved." at once, the screen
whole; restore slot 1 asks for both disks and finds no game; protection
off, the same save and restore work. Also `disasm ADDR [N]` (the memory
as the CPU sees it) and `disfile PATH BASE ADDR [N]` (a ROM image) in the
harness. saves.walk on SD, MegaCart and disks and disk1.walk pass on this
build.

## 23. The missing-disk prompt while reading (2026-12-25)

**What happened.** A read with no disk in the drive (VT-DOS: "Not
ready"; also a bad sector) asked VT-DOS's invisible "Abort, Retry or
Ignore". VT-DOS works with interrupts off and its own vector at $0038,
so the screen's bands (each band's mode and palette: our interrupt)
stopped too and the whole screen showed in one mode: the red stripes.

**DISK_ERR** (loader.a80, resident: it may come during any read), the
disk-error routine from the start (agi.a80 sets it with init.a80's copy
of DOS_HOOK; UI_SAVE swaps SV_ABORT in for its while and back). VT-DOS
jumps to it from its ROM page 0 ($CDDC: `ld a,($D06D) / or a / jp (hl)`)
with page 3 its card's and SP on our load stack. No transfer runs then,
so for the while it puts our interrupt back at $0038 (JP
INTERRUPT_ROUTINE) and enables interrupts: the bands, WAIT_FRAME and the
key scan work again, and the routine keeps the paging (P_SAVE). "Insert
disk N and press a key." (N: DISK_NOW + 1) on the input line, every key
up, a key, every key up again (the key does not reach the game), the
input line drawn again (INPUT_SHOW), interrupts off, VT-DOS's three
bytes at $0038 and its paging back, A = 2: retry. Still no disk: VT-DOS
calls it again. Only Retry: an aborted read would leave a room half
loaded.

**Memory.** DOS_HOOK is not resident (start: init.a80, transient; save:
the UI overlay), DISK_ERR and its text are 158 bytes (PROGRAM_END $7A28 -> $7AC6). Room 27 had
less spare than that: its view 127 (2524 bytes, loaded once
at the room's start) is now read from V127.BIN (manifest disk_views
"27"; disk 1 has 102 files).

**Test** (tests/walk/diskerr.walk, --disk; new harness commands `eject`
and `insert N`; `discard ADDR [N]` disassembles the floppy card's own
memory): with the drive empty, walking into room 1 shows the prompt over
the whole picture; a key with no disk shows it again; disk 1 in and a
key, room 1 is read and drawn, the input line empty. Then help (M092.BIN)
with the drive empty: the prompt on the help's text screen, then the help.

**Results.** diskerr.walk, savefail.walk, saves.walk on SD, MegaCart and
disks; sq1.walk 202/202 on all three from the start up to kerona3.st and
from there to the end (with the wait below).

**Open: two timing-dependent failures on the disks** (this build moves
the code by 158 bytes and room 27 reads V127.BIN: every frame count after
that shifts a little).
- sq1.walk, room 19: the spider droid (logic 110: lands after a random
  countdown, v239) landed in room 19 with ego already on the mesa and
  never came under the bridge: all 41 tries of the rock failed. The walk
  now waits in room 18 until it is down (`until f97=1`: 0 before, 1 once
  it follows; f191 is not set on that path). From kerona3.st that passes
  on all three; the whole walk from the start on the disks still failed
  at the rock once (the droid landed in room 18, ego went on 170 frames
  later, and it still did not come). Not solved.
- disk1.walk: saved on disk 2, restart (disk 1 asked for and put in),
  restore slot 2 (disk 2 asked for and put in): VT-DOS does not find
  AGISAVE2 on disk 2, though it is in the image (directory, FAT, data;
  sector writes go straight to the file). Same with the load routine off
  (built without DOS_HOOK at start, 0 after a save) and with different
  volume serials in the boot sectors; DISK_ERR is not called. The builds
  of 7c88447 and 114770a pass it with their own states. So VT-DOS keeps
  disk 1's directory across the swap when the timing falls one way: how
  it decides that a disk may have changed is not known yet (the HBF card
  has no disk-change line; VT-DOS's interrupt routine at $DB99 only
  passes on to the ROM's, which our interrupt replaces while the game
  runs; the ROM's tick counter $0B1D is not read by VT-DOS). On a real
  TVC the same restore after a swap may fail. Found and fixed: section 24.

## 24. VT-DOS and a disk swap: its stale sectors (2026-12-25)

**What happened** (disk1.walk, restore slot 2 after a restart). Logged
with the harness's new `fdclog` (every command to the floppy controller,
with track, sector and drive port): VT-DOS looks for AGISAVE2 on disk 1
(boot sector, then the 7 directory sectors), the engine asks for disk 2,
and VT-DOS reads disk 2's directory again, but only 6 of its 7 sectors:
the last one (track 0, side 1, sector 5: entries 96-111) it still had
in its buffer from disk 1, read just before. This build's disk 2 has one
file more (room 27's V127.BIN), so AGISAVE2 is entry 96, in that sector;
on the older builds' disks it was entry 95, in the sector before: they
passed by luck. The boot sectors' volume IDs do not matter: VT-DOS does
not read the boot sector at all after the swap.

**How VT-DOS decides to look at a disk again.** Each drive's table (A:
card RAM $D0EE) has a countdown at +9. Every access sets it to 100
(page 1 $C01B); VT-DOS's tick (page 0 $CF17, from its interrupt routine)
counts it down; at the next access, below 2 (page 0 $C158 ff.), VT-DOS
forgets the head's track (restore, then the boot sector) and its kept
sectors. Its routine at page 0 $C07A sets every drive's countdown to 1;
VT-DOS runs it (internal function 0EH, B = $FF: buffers written, then
$C07A) when a file is closed. While the game runs, the interrupt is the
game's, so the countdown never falls: after "Please insert disk n" no
time has passed for VT-DOS, however long the swap took, and the file
search before the prompt closed nothing. The same on a real TVC.

**Fix.** UI_DISK (both prompts: a game file, the restore's file) ends
with DOS_FRESH: the card paged in as for DOS_HOOK (the two now share
DOS_CARD) and $C07A called through VT-DOS's trampoline in card RAM
(`call $DB2E / dw $C07A`: the word's bits 12-13 pick the ROM page). The
routine and its helpers ($C095, $C0B3) are byte for byte the same at the
same addresses in VT-DOS 1.1 and 1.2. The trampoline needs a stack and
the game's is in U3 (the card's ROM while it is paged in), so DOS_CARD
switches to 32 bytes inside the overlay (it is in the heap, below
$C000). AGIUI: UI_END $563 -> $5A8 (1448 of OVL_NEED 1536); nothing
resident.

**Results.** disk1.walk passes (restore from disk 2 after the swap,
slot 9 on neither disk); after the swap the controller log shows the
  restore and the boot sector before the directory. diskerr.walk,
  savefail.walk, saves.walk on SD, MegaCart and disks pass. The room 19
  rock: section 25.

## 25. The room 19 rock in the walk (2026-12-25)

**What failed.** The whole walk from the start on the disks: in room 19
the spider droid never came into the walk's box under the bridge (x
40..54, y 141..147) in 12000 frames, 41 tries in a row. Kerona's thirst
reminder comes up 7035 frames into each try (autook closes it).

**What the droid does** (logged from kerona3.st with ego reaching the
mesa at different frames, and with v236/v239 set by hand): it lands
(v239, then the v236 countdown: f97) and follows ego into room 19, where
ego is on the mesa (f92), so it wanders below. Sampled every 5 frames
for 7000 frames: mostly along y 167; in the walk's box 2% of the time,
in the logic's box (36..58 x 137..151) 4%. Every try behaved like that;
the failed run's state was overwritten, so its exact droid is not
known.

**Why 41 tries did not help.** The checkpoint was after the landing, so
every try started with the same droid in the same place. The random
numbers take in the frame counter (logic.a80 RANDOM), so a later try
wanders differently, but always from that one start.

**Walk.** The checkpoint is now at kerona3.st, before room 18: a try that
waits in vain goes back before the landing and lands the droid at
another frame. The box is the logic's with 3 pixels' margin (39..55 x
140..148: the droid moves a step or two before the logic looks).
**Results.** The whole walk from the start: 202/202 on SD (with the SN
card), MegaCart and disks; the rock on the first try each time (the
droid in the box after 6175, 1435 and 1840 frames).

## 26. The rooms the main walk never shows (2026-12-25)

sq1.walk wins the game but never enters rooms 11, 36, 46, 47, 52, 55, 56,
58, 59, 60, 73, 77, 81, 82, 83, nor shows the intro story (logic 68).
`tests/walk/offpath.walk` does, from sq1.walk's states (the harness's new
`load STATE`; `autook on` after each, a state does not keep it):

* **A** the intro story (boot, no key: f168 after the title's 4th round,
  three pages, back to the title when the theme ends); room 11 (room 4's
  blown door, `look at screen`: the self-destruct warning); 12 and 73
  (`press dont touch button` with f79: the Daventry Zone, a death).
* **B** the desert: 82 (room 30's top), 81 (30's left and bottom, 23's
  right), 83 (22's and 23's bottom); eaten (83 entered at x 130: logic 83's
  band ends at 135, ego is 7 wide; the original's rule) and the flesh piton
  (about 250 cycles in one desert room).
* **C** room 36: the powder, the mugger (needs Tiny's greeting first, f52;
  let go, and shot for walking on), the cheap droid blowing up and its wreck
  drawn into the picture.
* **D** the ducts from room 57's vent (56, 60, 47, 52, out into 53) and the
  hallways from 54 in the uniform (58, 59, 55, back to 54).
* **E** room 46 (the Deltaur's guns) with `restart game`; room 77 with both
  texts: the Star Generator's real timer from armed.st, and Arcada's clock
  (poked from 17:18 to 0:15 instead of waiting 54000 frames).

Not reachable in play: room 17 off the mesa (so 17 -> 81/82). Not tested:
logic 46's other branch (ego leaving at x 60..80).

**Found and fixed:**

* **A split loop's cels at an odd x** (the death animations, views 90 and
  104, drew as slanted stripes). A split loop is unpacked one cel at a time
  into the same heap entry (LG_REUSE), so every cel has the same address;
  ODD_CEL's cache (A_ODDCEL) is keyed by that address and kept cel 0's
  odd-x rows, read at the new cel's width. SC_SPLIT now drops it too.
* **Room 11's countdown** (logic 106: display.v at v62 = 17..21 between
  ">>" at 14 and "<<" at 23): layout32 moved the markers 4 left, not the
  digits, which then covered "<<". DISPLAY_V_COLUMNS: logic 106's assignn
  to v62 moves 4 left too.
* **The slot machine's bet** ("You Bet $30" for $3): the blank eraser at
  column 13 was moved to 9 with the other constant texts, while the "%v"
  texts it erases stay at 13 (left to the engine); now a blank text at a
  column where the logic shows a "%" text keeps its column.

Walk fixes for other media: room 35's start from flats.st can leave ego
beside the skimmer (Down blocked: round it); at the bar door ego stops
at a wall short of it above y 113 or below 117 (into its rows from
either side); on disk keys typed while room 10 still loads are lost
(wait first); a guard may block room 58's way to 59 and ego may pass the
door in room 59 (from 58 the walk waits for the room with Right held,
retrying when a guard blocks room 58: then back to x 62..64).

**Results.** sq1.walk on the new build: 202/202 on SD (SN), MegaCart and
disks. offpath.walk on each from those states: no failure, 95 boxes, 0
differ (about 82000-87000 frames). Room 36's 1-pixel black bar beside
the droid (seen once in a probe at x 115) did not show again.

## 27. Every death, the speed words, the inventory and quitting (2026-12-25)

The logics set v130 (a death) in 34 places. sq1.walk, death.walk and
offpath.walk covered 7 (logic 103's Sarien, 36's mugger, 46, 73, 77
twice, 93 twice); `tests/walk/deaths.walk` does the rest, each from one
of sq1.walk's states: the room's own text, logic 100's text for that
v130 if it has one, v130 = 8 and "Thank you for playing", and a shot.

* **Arcada:** room 1, `insert cartridge` at the console: the alien
  (32); room 8 with the bay open, off the platform's back edge into space
  (27); the platform lowered, into the shaft (3); into the bay without
  the flight suit ("Oops! Forgot my suit.", 4).
* **Kerona's cliffs (logic 107, rooms 15-20 and 26-28):** off the path in
  rooms 20 and 15 (27).
* **Kerona's surface:** the pod without the autonav (logic 13, 12);
  "look at hole" in room 18 (18); room 26's grate (11); room 28's beams
  without the glass (7); the spider droid off the mesa (logic 110, 10);
  thirst (logic 0, 33: v147/v148 poked short). The border stripes after
  such a death are the NanoSD ROM's loading indicator (port 0 written at
  $D698-$D6F3), not the engine.
* **The caves:** room 27's pool and its acid drop (27); room 33's
  boulders (14); Tiny's old ship (room 34, 28); room 24 with Orat (20),
  with the spider droid along (10), and the droid blowing Orat up (its
  v130 27 needs the droid to have caught ego first, which stops Orat: not
  reachable in the logic).
* **Ulence Flats and the Deltaur:** three skulls on the slot machine
  (logic 70, 15: a $3 bet tried until it rolls them); off the Deltaur
  without the jetpack (logic 43, 27); room 46's second branch; room 51 four
  ways (the grenade, the card shown three times, fired at twice, the
  thief); logic 119's Sarien, droid and grenade; logic 62 (26). Logic
  70's v130 30 (f34 is never set in room 70) and logic 123's 29 (nothing
  calls logic 123) are dead code.

Fixed on the way:

* **Room 24's file views** (Orat's 128 and 129, the droid's blast 69):
  VIEW_LOAD wanted each to leave the room's largest loop (LOOP_NEED,
  3105 bytes in room 24) between the unit and the views. With the
  shared views and messages that had gone below the heap, 128 never
  fitted: set.view left O_VIEW 0, Orat vanished, end.of.loop never came
  and the game stood still. VL_ROOM now falls back to OVL_NEED (1536) above
  PIC_DATA, the least the overlays need; a loop that then does not fit
  only goes undrawn for a moment (the heap is emptied and unpacked
  again), and cycling never needed the loop (A_NCELS).
* **Display text in hidden rows** (room 51's "Alt+6 to fire Pulseray" at
  row 24, play row 21): when a message box closes and a row comes back
  without its slot, BAND_CLOSE redraws the picture (PIC_REDRAW). That
  unpacked the whole picture over the play area, put back the text of
  rows with a slot, and blanked the rest: the line's lower half went.
  PIC_REDRAW now keeps up to 8 such rows' bytes in the group buffer
  (free there: nothing pending, the objects forgotten) through the
  unpacking (NS_KEEP); only rows past 8 are still blanked.

`tests/walk/misc.walk`: the speed words set v10 (fastest 0, fast 1,
normal 2, slow 4); in 40 frames ego walks 4, 9 and 19 pixels at slow,
normal and fast; fastest is fast (cycle.a80 takes a delay of 0 as 1).
"clock" toggles the time (f184). Tab with nine things carried: two
columns. "inventory" is not in the game's words (as in the original).
"quit": ESC goes on, RETURN is a cold reset: the NanoSD menu, the
MegaCart's game again (room 67), the machine's start screen with a disk.
The harness's new `gone` stops reading message boxes after it (the RAM
is no longer the game's).

The harness got `load STATE` (a part from any state), `gone` (above),
`portlog PORT FRAMES` (writes to a port with the PC) and a bank prefix
for `romwrites` (VID0:2C40).

offpath.walk: room 36's droid stops at random, and at x 125 (seen once
on SD without the SN card) it blows up in the hidden columns; the walk
now tries again from a checkpoint until it stops left of them.

**Results.** sq1.walk on the new build: 202/202 on SD (with and without
the SN card), MegaCart and disks. deaths.walk from those states: no
failure, 0 boxes differ (179 boxes with SN; 126, 140 and 137 on SD,
MegaCart and disk); offpath.walk and misc.walk pass on all of them.


## 28. Room speed, the mirror, the door and a second drive (2026-12-27)

**Measuring.** The walk harness's `--heapstats` prints, per room, the
frames per game cycle while ego walks and how often the loop heap was
emptied; `profile on` / `profile FILE` use YATE's profiler by routine.
Normal rooms walk at 5-8 frames a cycle. Room 54 had fallen to about 11:
the resident code had grown, its unit no longer carried ego's view 169,
and ego's loop and the door's (view 121, one loop of 1516 bytes) took
turns in the heap every cycle. The `margin` of short_all.py does not see
this (it leaves out the views loaded from files).

**Fixes.** The message tables of logics 92, 100 and 104 went to the free
video RAM (162 resident bytes). View 121 is packed cel by cel
(`split_views` in the manifest, view2tvc.py): it stands still nearly
always and now keeps one cel (about 300 bytes) in the heap; room 54's
LOOP_NEED fell from 3052 to 2625, and rooms 48, 49, 55 and 62 gain too
(room 48: the heap emptied 1.6 times in 1000 frames, was 53). Room 54
walks at 6.7 frames a cycle.

**The mirror** (CEL_FLIP): an even width is reversed in place from both
ends; a byte's two pixels are swapped with one spare register (C: the
bits $AA take A rotated right twice, then rotated left once); odd widths
keep the copy through CF_TMP. 35% less time a cel; room 24 with Orat
walking (view 49: its 2143-byte loops are split, so each cel is unpacked
and mirrored when shown) 8.55 -> 8.09 frames a cycle. The unpacked
mirrored loops in the heap were checked byte for byte against
view2tvc.py's (views 0 and 76).

**A second drive.** VT-DOS takes a drive in a file name ("B:R034.BIN",
the book's 3.2: A: to D:). At start (init.a80, DRIVE_PROBE, floppy
only) the engine opens B:SQ1PACK.BIN (on both disks) with VT-DOS's
disk-error routine answering "abort" (no question on an empty or missing
drive); if it opens, DRIVE_LETTER = "A" and FO_PLAIN puts the drive in
front of every name (in CF_TMP). A file not on the drive's disk: AGIUI's
UI_FDISK first switches to the other drive (and DISK_NOW to the other
disk) without a word; only a second miss goes back and asks as before.
Saves and restores keep VT-DOS's default drive. The walk harness's
`--drive2 SQ1_2.dsk|empty` puts a second drive in; sq1.walk with disk 2
in B: reads it from room 35 on and shows no prompt. YATE answers an
empty drive at once; a real drive's time-out is not measured.


## 29. The Sarien at Arcada's cropped edges (2026-12-27)

Logic 103 brings a Sarien in to shoot ego in rooms 2, 4, 5 and 7: he is
placed at x 1 or 150 and walks 6 columns in, which in AGI's 160 columns
is just inside the screen. With the crops (offsets 16, 26 and 22) he
stood in the hidden columns, shot from there, and only the bolt and the
death were seen. The manifest's new `logic_patches` changes bytes of a
logic's code before logic2z80.py compiles it (each with the old value,
checked): logic 103's entry x values become offset + 1 and offset + 118,
as far inside the shown 128 columns as AGI's were inside its 160 (room 2:
17 / 134, room 4: 27 / 144, room 5: 140). Room 7 (offset 0) brings him
from x 1 only. The logic tests the room before each value, so one patch
serves every room's copy; no run-time cost.

sarien.walk tries each room until the Sarien comes (v64 rolled above 50
on entry; room 4 rolls only for ego coming in below y 80 and not from
room 1, so it is tried on the way back from room 2) and checks his x 40
frames after he is drawn: rooms 2 and 4 then die by his shot, room 5's
ego is still in the elevator, so he "is unable to see anyone" and leaves
(the game's own ending there).


## 30. Room 6's console, the Sarien's gun and the planet screen (2026-12-28)

**Room 6's console** (the bay door): ego walking along the console left
his leg's white on its front. His group there (ego, the console's
screen, two pods: 36 bytes wide, so a 64-byte stride and 32-line strips)
is drawn in two strips each cycle. A save area holds its rectangle's
rows from the top at its width; strip 1 saved the new rows before strip
2 restored the old ones, and when the rectangle grew (a 33-line cel after
a 32-line one, 6 bytes wide after 4) the new rows landed on old rows not
yet restored. STRIP_ORDER (sprite.a80) compares, per member, the bytes the
first strip saves, (S + 1 - NY) * NBW, with where the old rows after it
start, (S + 1 - OY) * OBW; if they overlap the group goes through the same
strips bottom up, which is then safe. 144 bytes.

**The Sarien raising his gun** (view 14 -> 15): view 15 needs bigger
buffers; the pool's top had no room, so he was hidden and got them only
after the next update, about 12 frames unseen. SHOW_SPRITE now packs the
pool at once and tries again, then without the priority caches (what
POOL_RETRY did after the update); ALLOC_SAVE already carries the saved
background into the new buffer, so he stays on the screen.

**The planet screen** (logic 111 in the pod): its texts alternate cyan
and green row by row. Each band had one ink (palette entry 1), so every
colour change was a split: 12 interrupts, more than MAX_SPLITS, and the
title and the last line lost their bands (shown as 16-colour bytes).
display's green and cyan now draw in colours 2 and 3 of the 4-colour
mode (PORT_PAL2/3, set at start; PUT_GLYPH's PG_INK, set.text.attribute's
TEXT_NIB) and every display band is white in entry 1, so the screen is two
bands. SQ1 uses only white, green and cyan for display.

**Bytes**: VID_IN / VID_OUT in the resident engine became calls to
VIDEO_IN / VIDEO_OUT (screen.a80), ARG_VAR and ARG_OBJ call ARG_VAR_R /
OBJ_ARG: about 370 bytes. Room 67's margin: 161 -> 320 with all of it.

**Two bugs the bigger heap showed** (the game start on SN and the
MegaCart: room 8, score 148, garbage variables):
- With more heap, room 67's psg music went to the heap's top through
  VL_ROOM's fallback, below the room's LOOP_NEED; the heap thrashed and
  memory broke. PR_HEAP now uses VL_ABOVE_LOOPS (object.a80): music only
  where the room's loops keep their room, else none.
- A bottom-up group (STRIP_ORDER) stepped its strips up by STRIP_MAX
  below D_Y0: the top strip started above the group, and GROUP_FILL
  copied with a wrapped address into the variables (the credits' views).
  The step now stops at D_Y0 (SU_NEXT_UP).
- SHOW_SPRITE packs the pool at once only for an object on the screen;
  a new one waits for POOL_RETRY as before (less packing).

**Walks**: sq1.walk saved flats.st the moment the score reached 115,
sometimes before the dealer's box opened (the next key only closed it);
it waits now. offpath.walk took the droid's wreck at x 89..100; at 104
it stood above ego's way up, so it retries for x < 101. In the armory
sq1.walk now walks down to y 126 (the water strip) before the counter:
at y 125 the counter stopped ego on the MegaCart.


## 31. The planet screen's globe and grid (2026-12-28)

Logic 111 shows a wireframe grid (view 82, growing to 50x70) and a turning
globe (84, then 83) beside its texts. Both were never seen: the texts' rows
are 4-colour bands, and the TVC's mode is per line, so the sprite blit
left those rows out. The grid also never got save buffers: its odd-x rows
(1820 bytes) and save area (1960) were more than the 3 KB pool.

- Build: manifest build.four_colour_views gives each such view's AGI
  colours a band ink (grid 10 -> 2 green, globe red 4 -> 1 white).
  view2tvc.py game_loops writes them as the 16-colour value whose byte
  bits are that ink in 4-colour pixels (q & 1) * 12 + (q >> 1) * 3: an AGI
  pixel is 4-colour pixels 0 and 2 (left) or 1 and 3 (right) of its byte.
  Drawn so, every 1-pixel vertical line was two thin ones with a gap, so
  packed_loop then swaps bits 5, 6 and 1, 2 of each byte (four_bits): the
  two pixels sit side by side (0, 1 or 2, 3). They get no odd-x buffer
  (they stand at even screen x: -6 and 6).
- Engine: set.view of one (VIEW4_FIRST..VIEW4_LAST) runs VIEW4_ON
  (object.a80): display's bands of rows 1..VIEW4_ROWS (16) open before
  anything is drawn there, the mask tables are swapped the same way
  (MASKS_SWAP: entry d := P(entry P(d)); NEW_ROOM swaps them back), and
  SPRITE_BLIT draws into the bands until the next room (VIEW4). 101
  bytes; room 67's margin 320 -> 219. The priority-masked blit (DBM_ROW)
  still uses $AA/$55 for covered pixels: the planet screen's picture
  covers nothing there.
- deaths.walk waits up to 4000 frames for room 23's droid: on the floppy
  it came from y 98, ran into the rocks and wandered (follow.ego).

## Sources

Numbers from `agi/sq1` with scratch scripts (directory and view parsing, a
ZX7 size estimate, row RLE of the priority PNGs) and from
`AgiPlayer/sq1extract/analysis.json` and the decompiled logic texts.

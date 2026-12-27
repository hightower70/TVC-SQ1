# TVC-SQ1

Space Quest I (Sierra's AGI version) on the Videoton TV Computer (TVC 64k), with an
interpreter of its own written in Z80 assembly.

![Room 51 aboard the Deltaur](screenshots/room51.png) ![Room 24, Orat's cave](screenshots/room24.png)

This repository holds the engine and the tools that convert the game. **It does not hold
the game.** You need your own copy of Space Quest I's AGI data files; the build reads them
and makes the TVC files from them.

## What it does

- The AGI game scripts (logics) are compiled to Z80 code that calls the engine. They are not
  interpreted at run time.
- The pictures, views, sounds, messages, words and objects are converted on the PC into
  compact TVC formats: ZX7-packed pictures, run-length cels, tone and SN76489 sound streams.
- The game logic runs in AGI's own 160 × 168 coordinates, so every script's position test
  stays the same; only the drawing maps the picture onto the TVC screen.
- Text uses the 4-colour mode with 32 columns by default. AGI's display texts are laid out
  again to fit (`tools/layout32.py`).
- Each room is a load unit read from the medium when you enter it. The engine, the resident
  logics and the buffers share the 64 KB.
- Sound comes from the TVC's own tone channel, or from an SN76489 card (GameCard, SoundMagic)
  if one is fitted.
- Saving and restoring use 9 slots. The help screen (F1 in AGI) lists the TVC's keys.
- The AGI menu bar is left out on purpose, to save memory. Its commands are on keys.

## Media

`tools/deploy.py` makes three deployments from one build:

| Medium | File | Notes |
| --- | --- | --- |
| SD card (NanoSD and the like) | `deploy/sd/` | Copy the folder's files to the card and start `SQ1.CAS`. |
| MegaCart (1 MB cartridge) | `deploy/SQ1.ROM` | The card starts the game itself. Saved games go to tape. |
| Two 720 KB floppies (VT-DOS) | `deploy/SQ1_1.dsk`, `deploy/SQ1_2.dsk` | `LOAD "SQ1"` from disk 1. The game asks for the other disk when it needs it. With a second drive, put disk 2 in B: before you start: the game then reads each disk from its drive and never asks. While a room loads, the play field is black with a disk icon. |

## Keys

| Key | Does |
| --- | --- |
| Arrow keys | Walk (two arrows together walk diagonally) |
| Return | Enter the typed command; close a message |
| Alt+1 | Help |
| Alt+2, Ctrl+S | Sound on and off |
| Alt+3 | Bring back the last command |
| Alt+4, Ctrl+I | Inventory |
| Alt+5 / Alt+7 / Alt+9 | Save game / Restore game / Restart |
| Alt+6, Alt+8, Alt+0 | What the game's own texts say they do (fire, bet, ...) |
| Alt+Z | Quit |
| Ctrl+C | Clear the command line |

The speed words work as in the original: `slow`, `normal`, `fast` and `fastest`.

## Building

You need:

- Windows with PowerShell
- Python 3 with NumPy and Pillow
- `sjasmplus.exe` and `TVCTape.exe` (both included)
- Space Quest I's AGI files in `../sq1` (the path is set in `manifest.json`)
- To make the disk images: .NET 10, to build `tools/mkdisk`
- To make the MegaCart image: MegaCartImageBuilder from
  [hightower70/MegaCart](https://github.com/hightower70/MegaCart). Its path is set at the top
  of `tools/deploy.py`.

Then build the whole game and make the media:

```powershell
.\build.ps1 -AllRooms
python tools/deploy.py
```

`build.ps1 -AllRooms` builds every room in `allrooms\`. `-Text2` builds the 2-colour,
64-column text mode instead. `build.ps1` with no switch builds the sprite demo
(`TVCAGI.CAS`).

## Tests

`tests/walk` is a test harness. It runs the game in the
[YATE](https://github.com/hightower70/YATE) emulator and follows scripts (`*.walk`): keys,
typed commands, waits on game variables and rooms, checks, screenshots and saved states. It
also logs every message box and compares it with the game's text. Every script runs on SD,
MegaCart and disk:

| Script | Covers |
| --- | --- |
| `sq1.walk` | The whole game, start to end, for 202 of 202 points. It saves states the other scripts start from. |
| `offpath.walk` | The rooms the main walk never shows. |
| `deaths.walk`, `death.walk` | Every death the game's logic can reach. |
| `saves.walk`, `controls.walk`, `help.walk`, `misc.walk` | Saving, the keys, the help screen, the speed words, the inventory, quitting. |
| `logon.walk` | The log-on screen, reached from the title and from the intro story. |
| `edges.walk` | Ego in the hidden columns (a room has no exit there) is still drawn at the screen edge. |
| `sarien.walk` | The Sarien who comes in to shoot ego in Arcada's rooms 2, 4 and 5 stops inside the shown columns. |
| `disk1.walk`, `diskerr.walk`, `savefail.walk` | Disk swaps, a missing disk, saving onto a write-protected disk. |

To build the harness, check out YATE in a folder named `YATE` beside this repository (or
in any folder above it). Or point the build at your checkout with the `YATE_DIR`
environment variable, or with `-p:YateDir=PATH`. Then build the harness and run a script:

```powershell
dotnet build tests/walk -c Release -o walkbin
```

```powershell
walkbin\walk.exe FOLDER tests\walk\sq1.walk --sn
```

`FOLDER` holds the build's files. Pass `--sn` for an SD card with an SN76489 card,
`--megacart SQ1.ROM` for the MegaCart, or `--disk DIR` for the disks (add `--drive2 SQ1_2.dsk`
for a second drive with disk 2, or `--drive2 empty`). `--heapstats` prints each room's speed and how
often its loop heap was emptied.

## Documents

- `PLAN.md`: the design and the whole history of the port. It covers the screen, the
  sprites, memory, the logic compiler, the media, and every bug found and fixed.
- `docs/agi_semantics.md`: how the engine reads AGI's commands.

## License

GPL v3, see `LICENSE`. This covers the engine and the tools only. Space Quest is Sierra's;
the game data is not part of this repository.

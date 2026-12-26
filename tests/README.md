# Tests

Scripts that build states in YATE and check the game. Run them from Git Bash
after a build of the project (they read `agi.sym` / `agi.lst` of the build in
the project folder). Outputs (states, screenshots, dumps) are written here and
ignored by git. They use YATE's command line tool (YATE.Cli, a Release build), found by
`paths.sh` (`paths.py` for the Python scripts):

- the `YATE` environment variable, the path of `yate.exe` itself, or else
- `YATE_DIR`, the YATE checkout: `$YATE_DIR/YATE.Cli/bin/Release/net10.0/yate.exe`, or else
- that path under a folder named `YATE` in the project's folder or any folder above it (YATE
  checked out beside this repository).

The same scripts find the project from their own place, and the Python scripts read the game's
folder from `manifest.json` (`"game"`). The harnesses `nsd/` and `walk/` find YATE's sources the
same way at build time: `-p:YateDir=PATH`, `YATE_DIR`, or a `YATE` folder above.

After `.\build.ps1 -Game -RoomFallback 1 -Text2` (rooms 1 and 2; the game starts in room 67,
which falls back to room 1; the references were made in the 2-colour text mode). `regress.sh`
makes that build and runs all four (each line should read 0 bytes / `None` differing, and
"walk west" should reach room 1, `{0: 1`):

| Script | Checks |
|---|---|
| `states.sh` | base states; rooms 1 and 2 drawn as `tools/spritecheck.py` expects; walking west |
| `uitest.sh` | save/restore (`svrs.sh`, `rs.sh`), inventory, selection (`sel.sh`), no file and restart (`rst.sh`) |
| `add2.sh` | add.to.pic |
| `showtest.sh` | show.obj's box and what is left after it (room 1's blinking alarm light left out) |

Helpers: `game2.sh` (run the game), `say.sh` (type text), `key.sh` (queue an AGI key),
`cmd.sh` (run a logic command), `quiet.sh` (run on until no popup is up), `cart.sh`,
`room2.sh`, `gcheck.sh` / `gcheckn.sh` (the screen against the objects, at the next / Nth blit),
`memdump.py`, `msgtext.py`, `showvars.py`, `pricmp.py`.

`nsd/`: a harness that runs the full game (`.\build.ps1 -AllRooms`) from an emulated NanoSD
card or a folder, with typed keys at given frames, screenshots, memory dumps and profiling:
`nsd.exe FOLDER FRAMES "typed" shot.png state [true|false|folder]` (see the environment
variables in `Program.cs`: LATE, SHOTS, DUMP, POKE, FILL, BRK, RESET, PROF/PROFOUT, STEP/WATCH).
In LATE, `!Key` presses one key (`!Escape*40`: held 40 frames). `CARD=magic` or `CARD=game` adds a
sound card in slot 1 (port `$20`); `SNLOG=file` writes its chip's bytes, one `frame byte` per line.
The Game Card's ROM opens its own menu at power-on: `LATE='300:!Escape*40;...'` leaves it.
`profsum.py` / `proffile.py` sum a profile by routine / by engine file; `short_all.py [N]` lists
the N tightest rooms of the full build: the heap each leaves past its LOOP_NEED, and the
messages and views it left in their files.

`walk/`: plays the game from a script on the full build (`walk/sq1.walk`, the walkthrough):
`walk.exe FOLDER SCRIPT [--from state] [--save state] [--shot out.png]` (writes `last.st` after
every run). Commands: `wait N`, `type TEXT`, `key NAME [N]`, `until COND [N]`, `enter ROOM [N]`,
`expect COND`, `require COND` (else back to the last `checkpoint` and again, a little later),
`halt`, `autook on|off` (dismiss message boxes), `show NAMES`, `shot FILE`, `same FILE` (the screen
as in an earlier shot), `save FILE`,
`dump SYMBOL LEN FILE`, `watch SYMBOL[+N] [LEN]` / `when SYMBOL [CONDITION]` + `log` (memory writes
and code runs, through the debugger). Names: `vN fN x y room score xN yN bN mN`, `seen` (ego's
centre on the screen), `drawn` (its drawn rectangle not empty).
A video of a walk (YATE's recorder: Windows' H.264 and AAC, or ffmpeg if it is found): a run with
`--tries FILE` notes the tries each checkpoint took, then the same run with `--tries FILE --video
OUT.mp4` goes at once to the try that worked, so the video holds no failed go
(`walk/sq1.tries` is the walkthrough's with the SN76489 card, `--sn`).
`route.py PIC X Y X0 Y0 X1 Y1` plans a walk over a picture's control lines (fewest turns, the hidden
columns' slide); `logicwords.py ROOM` prints a logic's parser checks with the words; `pri3.py`
and `prirow.py` print reference and engine priority rows; `entryscan.py [ROOM ...]` lists where ego,
coming in from a side, stops in the hidden columns (walls, add.to.pic boxes, objects). nsd's
`FROM=state` starts from a state.

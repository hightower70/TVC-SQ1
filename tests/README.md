# Tests

Scripts that build states in YATE and check the game. Run them from Git Bash
after a build of the project (they read `agi.sym` / `agi.lst` of the build in
the project folder). Outputs (states, screenshots, dumps) are written here and
ignored by git. They use the YATE CLI at `D:\Projects\Retro\YATE\YATE.Cli\bin\Release\net10.0\yate.exe`.

After `.\build.ps1 -Game -RoomFallback 1` (rooms 1 and 2):

| Script | Checks |
|---|---|
| `states.sh` | base states; rooms 1 and 2 drawn as `tools/spritecheck.py` expects; walking west |
| `uitest.sh` | save/restore (`svrs.sh`, `rs.sh`), inventory, selection (`sel.sh`), no file and restart (`rst.sh`) |
| `add2.sh` | add.to.pic |
| `showtest.sh` | show.obj's box and what is left after it |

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
`profsum.py` / `proffile.py` sum a profile by routine / by engine file; `short_all.py` lists
the rooms' memory margins of the full build.

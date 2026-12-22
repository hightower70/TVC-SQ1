# AGI v2 interpreter semantics (reference for the TVC engine)

Notes on how a v2 interpreter behaves, taken from reading ScummVM's AGI
engine (`engines/agi/cycle.cpp`, `op_cmd.cpp`, `motion.cpp`, `checks.cpp`,
`view.cpp`, master, 2026-12-22). They describe behaviour, not code; the TVC
engine follows them. Variable and flag numbers are the standard AGI ones.

## Variables and flags

| v | meaning | f | meaning |
|---|---|---|---|
| 0 | current room | 0 | ego on water |
| 1 | previous room | 1 | ego invisible |
| 2 | ego touched border (1 top, 2 right, 3 bottom, 4 left) | 2 | player entered a line |
| 3 | score | 3 | ego touched a trigger (priority 2) |
| 4 | object that touched a border | 4 | `said` accepted the input |
| 5 | its border code | 5 | new room (first cycle) |
| 6 | ego direction (0 stop, 1 N, 2 NE … 8 NW) | 6 | restart |
| 7 | max score | 7 | script buffer blocked |
| 8 | free memory pages | 9 | sound on |
| 9 | word not found | 11 | logic 0 first time |
| 10 | cycle delay (1/20 s) | 12 | restore just ran |
| 11–14 | seconds, minutes, hours, days | 13 | inventory select |
| 16 | ego view | 14 | menus accessible |
| 19 | key | 15 | print windows wait / close |
| 20 | computer type | | |
| 24 | max input length | | |

## The cycle

Once at start: horizon 36, program control, flags 11, 5 and 9 set.

Each cycle (when v10 × 50 ms have passed; v10 = 0 counts as 1):
1. Keyboard: a key that is not a controller goes to v19 and the prompt.
2. Ego direction: under program control v6 := ego direction, under player
   control ego direction := v6.
3. **Motions** for objects that are animated, updated and drawn, with step
   time count 1: wander, follow.ego, move.obj (ego by keys behaves as a
   normal object here); then, with a block active and not ignored, a step
   that would cross the block's edge stops the object (direction 0).
4. **Logic 0**. If a `new.room` happened in it, logic 0 runs again at once
   in the new room (same cycle), after clearing v9, v5, v4, flag 2 and the
   controllers.
5. Ego direction := v6. Status line if score or sound changed.
6. v5 := 0, v4 := 0, flags 5, 6, 12 reset.
7. **Objects** (animated, updated, drawn): loop from direction unless fixed
   (2–3 loops: E side → 0, W side → 1, N/S/stop keep; 4 loops: N → 3,
   E side → 0, S → 2, W side → 1, stop keeps; 1 or 5+ loops: none), only
   when the step time count is 1. Cycling when the cycle time counter runs
   out. Then positions (below), then drawing.
8. After the cycle: flags 2 and 4, v9 and v19 cleared.

## new.room(n)

Stop sound; every object: not animated, not drawn, update on, step time,
cycle time and step size 1. Resources dropped. Player control, block off,
horizon 36. v1 := v0, v0 := n, v4 := v5 := 0, v16 := ego view. Load logic n.
Ego by v2: 1 → y 167, 2 → x 0, 3 → y horizon + 1 (37), 4 → x 160 − width.
v2 := 0, flag 5 set, status line and prompt redrawn, the running logics
end (back to step 4).

## Positions (each object, after its step time count runs out)

New x, y from direction × step size (not if repositioned this cycle).
Left edge: x < 0 → 0, border 4. Right: x + w > 160 → 160 − w, border 2. Top:
y − h < −1 → h − 1, border 1; bottom: y > 167 → 167, border 3; horizon (not
ignored): y ≤ horizon → horizon + 1, border 1. Then if it collides with
another object or the priority check fails: back to the old place, no
border, `fixPosition`. A border on ego → v2; on another object → v4 = its
number, v5 = border; a move.obj then stops.

- **Collision** (not ignoring objects, against animated drawn others not
  ignoring objects): x ranges overlap and either the same baseline or the
  baselines crossed since the last cycle.
- **Priority check** (object priority ≠ 15): along the baseline, control 0
  blocks; 1 blocks unless ignoring blocks; 2 sets the trigger flag (ego:
  flag 3); a baseline all 3 is water (ego: flag 0); `object.on.water` /
  `object.on.land` restrict to water / land.
- **fixPosition**: below the horizon if needed, then a spiral search (W 1,
  S 1, E 2, N 2, W 3 …) until the place is valid.
- Directions: dx = 0, 0, 1, 1, 1, 0, −1, −1, −1; dy = 0, −1, −1, 0, 1, 1, 1, 0, −1.
  `getDirection` compares each axis against the step size (≤ −step,
  between, ≥ step) and picks from { 8, 1, 2, 7, 0, 3, 6, 5, 4 }.

## Cycling

Normal: next cel, wrapping. End of loop: forward to the last cel, then set
its flag, stop cycling. Reverse loop: back to cel 0, same end. Reverse:
backwards, wrapping. A cel set this cycle (`set.cel`, `end.of.loop`) is not
advanced once (the "don't update" flag).

## Commands (behaviour beyond the obvious)

- `animate.obj`: only if not animated; flags := animated, update, cycling
  (drawn cleared), normal motion and cycle, direction 0.
- `draw`: if not drawn: update on, fix the position, drawn.
- `erase`: if drawn: not drawn.
- `position`: x, y (and the previous x, y) directly. `reposition`: add the
  signed vars (not below 0), fix the position.
- `set.view` keeps the loop if it exists, else loop 0; `set.loop` clips to
  the last loop and keeps the cel if it exists; `set.cel` clips.
- `stop.update` / `start.update`: the object leaves / joins the moving
  set (the engine's static/dynamic lists).
- `end.of.loop(o, f)` / `reverse.loop(o, f)`: cycling on with the mode,
  flag f reset.
- `move.obj(o, x, y, step, f)`: motion move.obj to x, y; step size
  overridden if non-zero (restored at the end), f reset, set when arrived;
  ego → program control.
- `stop.motion`: direction 0, normal motion; ego: v6 := 0, program
  control. `start.motion`: normal motion; ego: v6 := 0, player control.
- `follow.ego(o, step, f)`, `wander(o)`: motions above; wander on ego →
  program control.
- `distance(a, b, v)`: |Δx of centres| + |Δy|, max 254; 255 if either is
  not drawn.
- `random(lo, hi, v)`: lo + random(hi − lo).
- `call(n)`: run logic n, then back. `load.logics(n)`: make it present.

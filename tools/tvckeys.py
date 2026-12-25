"""The game's texts that name PC keys, with the TVC's keys instead.

The TVC has no function keys: Alt + 1..9, 0 give F1..F10 (engine/input.a80,
KEY_PUSH), and Ctrl+I gives Tab's code. ESC's menus, Ctrl-J (joystick),
Ctrl-R (monitor modes) and + / - (volume) do nothing here, so the help
screen (logic 92) names the keys that work instead: F4 (see object),
Ctrl-C (clear the line) and Alt-Z (quit), from logic 104's set.key list.

Applied to every logic's messages as the compiler takes them (logic2z80.py:
Compiler), before the 32-column layout (layout32.py), so both text modes
get them. The texts keep the old ones' places: a help line stays on its
row, the slot machine's line inside its 32 columns.
"""

# (logic, message) -> text
TEXTS = {
    # The help screen (F1, or "help"): rows 6..11, 14..17, 19; at column 1
    (92, 3): 'Alt+1  displays this message.',
    (92, 17): 'Alt+1  displays this message.',     # (another computer's row 6)
    (92, 4): 'Alt+2  turns the sound off/on.',
    (92, 5): 'Alt+3  retypes the last line.',
    (92, 7): 'Alt+5  saves your game.',
    (92, 9): 'Alt+7  restores a saved game.',
    (92, 11): 'Alt+9  restarts the game.',
    (92, 13): 'Ctrl+I shows the status screen.',
    (92, 18): 'Ctrl+I shows the status screen.',   # (another computer's row 14)
    (92, 14): 'Alt+4  shows an object.',          # was: ESC pops up menus
    (92, 15): 'Ctrl+C clears the typed line.',    # was: Ctrl-J sets up your joystick
    (92, 23): 'Ctrl+C clears the typed line.',    # (another computer's row 16)
    (92, 16): 'Alt+Z  quits the game.',           # was: Ctrl-R toggles RGB monitor modes
    (92, 22): 'Alt+6  fires the Pulseray.',       # (once ego has it)
    # In the game
    (0, 108): 'Alt+6 to fire Pulseray',
    (51, 6): 'Alt+6 to fire Pulseray',
    (119, 1): 'Alt+6 to fire Pulseray',
    (51, 34): 'Press Alt+6 when you want to fire the Pulseray.',
    (65, 3): 'Alt+6 to Select Key',
    (75, 59): 'Alt+0 To Quit',
    (75, 60): 'Alt+4 bets $1 Alt+6 $2 Alt+8 $3',  # row 24 (and 2): one row, 32 columns
    (75, 14): '  Press Alt+0  ',                 # (as long as the old one)
}


def apply(num, messages):
    """messages (bytes or None, message k at [k - 1]) with the TVC texts."""
    return [TEXTS[(num, k + 1)].encode('latin-1') if (num, k + 1) in TEXTS and m is not None else m
            for k, m in enumerate(messages)]

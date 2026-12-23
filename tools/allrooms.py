"""Makes a manifest build every room: allrooms.py SOURCE_MANIFEST TARGET_MANIFEST.

The target is the manifest of the copy that build.ps1 -AllRooms builds in. Its
room list becomes every room logic of the game (1..99, not resident), and the
game folder an absolute path, since the copy is one folder deeper.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agiread

source, target = sys.argv[1], sys.argv[2]
manifest = json.load(open(source))
game_dir = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(source)), manifest['game']))
game = agiread.Game(game_dir)
build = manifest['build']
build['rooms'] = sorted(n for n in game.ids('LOGIC') if 1 <= n < 100 and n not in build['resident_logics'])
manifest['game'] = game_dir.replace('\\', '/')
json.dump(manifest, open(target, 'w'), indent=2)
print(f"allrooms: {len(build['rooms'])} rooms")

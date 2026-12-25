# showtest.sh: after a build: states, c1x; show.obj(215) at c1x's next logic 0 (so1: box up),
# closed with a space (so3) vs c1x with a space (so_r2); then 100 frames more of both (sp_a, sp_b)
. "$(dirname "$0")/paths.sh"
cd "$ROOT"
TW=$(cygpath -m $(pwd))
bash $S/states.sh
bash $S/cart.sh > /dev/null
bash $S/say.sh $S/c1.tvcstate c1x ' ' 100 > /dev/null
bash $S/quiet.sh $S/c1x.tvcstate > /dev/null      # (no popup up: show.obj and the space are read)
bash $S/cmd.sh $S/c1x.tvcstate A_SHOW_OBJ "D7" so0
$Y run $S/so0.tvcstate --frames 100 --clock-stretching --cassette $TW --save-state $S/so1.tvcstate --screenshot $S/so1.png > /dev/null 2>&1
bash $S/say.sh $S/so1.tvcstate so3 ' ' 100 > /dev/null 2>&1
bash $S/say.sh $S/c1x.tvcstate so_r2 ' ' 100 > /dev/null 2>&1
$Y run $S/so3.tvcstate --frames 100 --clock-stretching --cassette $TW --screenshot $S/sp_a.png > /dev/null 2>&1
$Y run $S/so_r2.tvcstate --frames 100 --clock-stretching --cassette $TW --screenshot $S/sp_b.png > /dev/null 2>&1
cd $S
# (room 1's alarm light on the top shelf blinks every 20 frames or so, and the two runs are not
# at the same frame: its rows, screen y 76..83 at x 300..379, are left out of the comparison)
python -c "
from PIL import Image, ImageChops, ImageDraw
def shot(n):
    im = Image.open(n + '.png').convert('RGB')
    ImageDraw.Draw(im).rectangle((300, 76, 379, 83), fill=(0, 0, 0))
    return im.crop((0, 60, 640, 220))
for a, b in (('so3', 'so_r2'), ('sp_a', 'sp_b')):
    print(a, b, 'differ in', ImageChops.difference(shot(a), shot(b)).getbbox())
"

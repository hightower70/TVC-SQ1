# showtest.sh: after a build: states, c1x; show.obj(215) at c1x's next logic 0 (so1: box up),
# closed with a space (so3) vs c1x with a space (so_r2); then 100 frames more of both (sp_a, sp_b)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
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
python -c "
from PIL import Image, ImageChops
for a, b in (('so3', 'so_r2'), ('sp_a', 'sp_b')):
    x = Image.open(a + '.png').convert('RGB'); y = Image.open(b + '.png').convert('RGB')
    print(a, b, 'differ in', ImageChops.difference(x.crop((0, 60, 640, 220)), y.crop((0, 60, 640, 220))).getbbox())
"

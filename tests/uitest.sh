# uitest.sh: after a build: pixel checks, inventory (inv1/inv2), selection (sel), save + restore (svrs),
# no-file + restart (rst)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
SW=$(cygpath -m $S)
bash $S/svrs.sh
echo "== inventory"
bash $S/key.sh $S/c1x.tvcstate inv1 9 0 150
bash $S/say.sh $S/inv1.tvcstate inv2 ' ' 100 > /dev/null
python $S/memdump.py $SW/inv2.tvcstate BAND_COUNT 1
echo "== selection"
bash $S/sel.sh
echo "== no file, restart"
bash $S/rst.sh

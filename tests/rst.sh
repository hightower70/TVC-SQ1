# rst.sh: from c1x: F7 + slot 5 (no file: a box), then F9 + RETURN (restart): rt2.png, items, flag 6
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
SW=$(cygpath -m $S)
bash $S/key.sh $S/c1x.tvcstate nf1 0 65 60
bash $S/say.sh $S/nf1.tvcstate nf2 '5' 100
bash $S/say.sh $S/nf2.tvcstate nf3 ' ' 60 > /dev/null
bash $S/key.sh $S/nf3.tvcstate rt1 0 67 60
bash $S/say.sh $S/rt1.tvcstate rt2 '\n' 400
python $S/memdump.py $SW/rt2.tvcstate ITEM_ROOM 3
python $S/memdump.py $SW/rt2.tvcstate VARS 4

# rs.sh SLOT: from r1b (before the cartridge): F7, the slot; rs2.png; items, score, room, ego's x y
# beside those of c1x (the state that was saved)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
SW=$(cygpath -m $S)
g(){ grep "^$1: " agi.sym | sed 's/.*0x0000//'; }
V=$(g VARS)
O=$(g OBJ_TABLE)
bash $S/say.sh $S/r1b.tvcstate r1c ' ' 60 > /dev/null
bash $S/key.sh $S/r1c.tvcstate rs1 0 65 60
bash $S/say.sh $S/rs1.tvcstate rs2 "$1" 200
for st in c1x rs2; do
  echo "== $st"
  python $S/memdump.py $SW/$st.tvcstate ITEM_ROOM 3
  python $S/memdump.py $SW/$st.tvcstate $(printf %X $((0x$V+3))) 1
  python $S/memdump.py $SW/$st.tvcstate $V 1
  python $S/memdump.py $SW/$st.tvcstate $(printf %X $((0x$O+1))) 2
done

# sel.sh: from c1x (cartridge carried): flag 13, items 2, 3, 9 carried too; Ctrl+I (sel1.png),
# then INV_CUR := 2 and RETURN: v25 should be 3 (Gadget? list: 1, 2, 3, 9 -> index 2 = item 3)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
SW=$(cygpath -m $S)
Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
g(){ grep "^$1: " agi.sym | sed 's/.*0x0000//'; }
F=$(g FLAGS)
I=$(g ITEM_ROOM)
V=$(g VARS)
FB=$(printf %X $((0x$F+1)))
fl=$(python $S/memdump.py $SW/c1x.tvcstate $FB 1 | awk '{print $2}')
printf '> %s %02X\n> %X FF\n> %X FF\n> %X FF\ndump "%s/sel0.tvcstate"\nquit\n' $FB $((0x$fl|0x20)) $((0x$I+2)) $((0x$I+3)) $((0x$I+9)) $SW > $S/pc.txt
timeout 60 $Y debug $S/c1x.tvcstate --clock-stretching --commands $S/pc.txt --console < /dev/null > /dev/null 2>&1
bash $S/key.sh $S/sel0.tvcstate sel1 9 0 150
HB=$(python $S/memdump.py $SW/sel1.tvcstate HEAP_BASE 2 | awk '{print $3 $2}')
C=$(printf %X $((0x$HB + 0x$(g UI.INV_CUR))))
printf '> %s 02\ndump "%s/sel1b.tvcstate"\nquit\n' $C $SW > $S/pc.txt
timeout 60 $Y debug $S/sel1.tvcstate --clock-stretching --commands $S/pc.txt --console < /dev/null > /dev/null 2>&1
bash $S/key.sh $S/sel1b.tvcstate sel2 13 0 100
python $S/memdump.py $SW/sel2.tvcstate $(printf %X $((0x$V+25))) 1

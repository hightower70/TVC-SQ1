# cart.sh: from r1b.tvcstate: v50 = 2, flag 35, ego at the cartridge slot; take the cartridge, then try to
# put it down, then take it again (item 1: get / has)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
g(){ grep "^$1: " agi.sym | sed 's/.*0x0000//'; }
V=$(g VARS); F=$((0x$(g FLAGS)+4)); O=$(g OBJ_TABLE)
cur=$(python $S/memdump.py $SW/r1b.tvcstate $(printf %X $F) 1 | awk '{print $2}')
ofl=$(python $S/memdump.py $SW/r1b.tvcstate $O 1 | awk '{print $2}')   # (OF_CHANGED: ego is redrawn at its new place)
printf '> %X 00\n> %X 02\n> %X %02X\n> %X %02X\n> %X 50\n> %X 6E\ndump "%s/c0.tvcstate"\nquit\n' $((0x$V+6)) $((0x$V+50)) $F $((0x$cur | 0x08)) $((0x$O)) $((0x$ofl | 0x04)) $((0x$O+1)) $((0x$O+2)) $SW > $S/cc.txt
timeout 60 $Y debug $S/r1b.tvcstate --clock-stretching --commands $S/cc.txt --console < /dev/null > /dev/null 2>&1
bash $S/say.sh $S/c0.tvcstate c1 'take cartridge\n' 300
python $S/memdump.py $SW/c1.tvcstate ITEM_ROOM 3 $(printf %X $((0x$V+3))) 1
bash $S/say.sh $S/c1.tvcstate c2 ' drop cartridge\n' 300
bash $S/say.sh $S/c2.tvcstate c3 ' take cartridge\n' 300

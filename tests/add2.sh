# add2.sh: room 2 entered with flag 86 (add.to.pic(28,0,1,72,148,13,0)) -> add2.tvcstate, add2.png, pri2.bin
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S)
Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
V=$(grep "^VARS: " agi.sym | sed 's/.*0x0000//'); FL=$(grep "^FLAGS: " agi.sym | sed "s/.*0x0000//")
printf '> %X 03\n> %X 09\n> %X 40\ndump "%s/f86.tvcstate"\nquit\n' $((0x$V+6)) $((0x$V+77)) $((0x$FL+10)) $SW > $S/cw.txt
timeout 60 $Y debug $S/r1.tvcstate --clock-stretching --commands $S/cw.txt --console < /dev/null > /dev/null 2>&1
bash $S/game2.sh 400 $S/f86.tvcstate | grep vars
cp $S/agi.tvcstate $S/add2.tvcstate; cp $S/agi.png $S/add2.png
P=$(grep "^PROGRAM_END: " agi.sym | sed 's/.*0x0000//')
printf 'bsave "%s/pri2.bin" %s %X\nquit\n' $SW $P $((0x$P+0x1000)) > $S/cp.txt
timeout 60 $Y debug $S/add2.tvcstate --clock-stretching --commands $S/cp.txt --console < /dev/null > /dev/null 2>&1
python $S/pricmp.py $SW/pri2.bin 2 "28,0,1,72,148,13,0"

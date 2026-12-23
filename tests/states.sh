# states.sh: after a build, the base states again and the picture checks
# r1.tvcstate (start, room 1), room2.tvcstate (room 2), r1b.tvcstate (room 1 entered from room 2)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
bash $S/game2.sh 300 > /dev/null; cp $S/agi.tvcstate $S/r1.tvcstate; echo "room 1: $(bash $S/gcheck.sh $S/r1.tvcstate 1 | tail -1)"
bash $S/room2.sh > /dev/null; echo "room 2: $(bash $S/gcheck.sh $S/room2.tvcstate 2 | tail -1)"
V=$(grep "^VARS: " agi.sym | sed 's/.*0x0000//')
printf '> %X 07\ndump "%s/w0.tvcstate"\nquit\n' $((0x$V+6)) $SW > $S/cw.txt
timeout 60 $Y debug $S/room2.tvcstate --clock-stretching --commands $S/cw.txt --console < /dev/null > /dev/null 2>&1
echo "walk west: $(bash $S/game2.sh 700 $S/w0.tvcstate | grep -o '{0: [0-9]*')"; cp $S/agi.tvcstate $S/r1b.tvcstate

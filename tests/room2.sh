# room2.sh: boots the game build, walks into room 2 (countdown running) -> room2.tvcstate
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
bash $S/game2.sh 300 > /dev/null
V=$(grep "^VARS: " agi.sym | sed 's/.*0x0000//')
printf '> %X 03\n> %X 09\ndump "%s/f0.tvcstate"\nquit\n' $((0x$V+6)) $((0x$V+77)) $(cygpath -m $S) > $S/cw.txt
timeout 60 $Y debug $S/agi.tvcstate --clock-stretching --commands $S/cw.txt --console < /dev/null > /dev/null 2>&1
bash $S/game2.sh 400 $S/f0.tvcstate | grep vars
cp $S/agi.tvcstate $S/room2.tvcstate

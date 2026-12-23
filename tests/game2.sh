# usage: game2.sh FRAMES [STATE] -> run (AGI.CAS, or STATE) FRAMES; units from the folder; then VARS/loader state
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
TW=$(cygpath -m $(pwd))
g(){ grep "^$1: " agi.sym | sed 's/.*0x0000//'; }
IN=${2:-AGI.CAS}
$Y run $IN --frames $1 --clock-stretching --cassette $TW --save-state $S/agi.tvcstate --screenshot $S/agi.png > $S/o2.txt 2>&1
grep -i cassette $S/o2.txt | sort | uniq -c
V=$(g VARS); C=$(g CYCLE_COUNT); M=$(g MISSING_LOGIC); H=$(g ROOM_HDR)
printf 'bsave "%s/vars.bin" %s %X\nbsave "%s/cc.bin" %s %X\nbsave "%s/ml.bin" %s %s\nm %s 8\nr\nquit\n' $SW $V $((0x$V+287)) $SW $C $((0x$C+1)) $SW $M $M $H > $S/c.txt
timeout 60 $Y debug $S/agi.tvcstate --clock-stretching --commands $S/c.txt --console </dev/null > $S/o.txt 2>&1
grep -i "PC=\|^$H\|^ *$H" $S/o.txt | head -3
python $S/showvars.py $S

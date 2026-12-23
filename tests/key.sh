# key.sh STATE OUT ASCII SCAN [FRAMES] [TYPE]: queues one AGI key (E = ASCII, D = scan code: Ctrl+I = 9 0,
# F5 = 0 63) in KEY_BUF, runs FRAMES (default 150), then types TYPE if given; OUT.tvcstate, OUT.png
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
g(){ grep "^$1: " agi.sym | sed 's/.*0x0000//'; }
B=$(g KEY_BUF); H=$(g KEY_HEAD); T=$(g KEY_TAIL)
printf '> %s %02X\n> %X %02X\n> %s 00\n> %s 02\ndump "%s/k0.tvcstate"\nquit\n' $B $3 $((0x$B+1)) $4 $H $T $SW > $S/kc.txt
timeout 60 $Y debug $1 --clock-stretching --commands $S/kc.txt --console < /dev/null > /dev/null 2>&1
if [ -n "$6" ]; then TY=(--type "$6"); else TY=(); fi
$Y run $S/k0.tvcstate --frames ${5:-150} "${TY[@]}" --clock-stretching --cassette $(cygpath -m $(pwd)) --save-state $S/$2.tvcstate --screenshot $S/$2.png > /dev/null 2>&1
echo "$2 done"

# usage: gcheck.sh [STATE] -> the play field after the next blit vs the reference (picture 1)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
A=$(grep 'call    FRAME_WORK' agi.lst | tail -1 | awk '{print $2}'); A=$(printf '%X' $((0x$A + 3)))
O=$(grep '^OBJ_TABLE: ' agi.sym | sed 's/.*0x0000//'); OE=$(printf '%X' $((0x$O + 64 * 20 - 1)))
H=$(grep '^ROW_HIDEC: ' agi.sym | sed 's/.*0x0000//'); HE=$(printf '%X' $((0x$H + 47)))
printf 'until %s\nbsave "%s/play.bin" VID0:0300 VID0:2CFF\nbsave "%s/gobj.bin" %s %s\nbsave "%s/hide.bin" %s %s\nquit\n' $A $SW $SW $O $OE $SW $H $HE > $S/c7.txt
: > $S/play.bin; : > $S/gobj.bin; : > $S/hide.bin
timeout 60 $Y debug ${1:-$S/agi.tvcstate} --clock-stretching --commands $S/c7.txt --console </dev/null >/dev/null 2>&1
if [ ! -s $S/play.bin ]; then echo "gcheck: the blit was not reached (a box waiting for a key?)"; exit 1; fi
python tools/spritecheck.py --game --hide $S/hide.bin $S/play.bin $S/gobj.bin ${2:-1}

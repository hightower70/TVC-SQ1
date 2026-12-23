# gcheckn.sh STATE PIC N: like gcheck.sh, at the Nth blit
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
A=$(grep 'call    FRAME_WORK' agi.lst | tail -1 | awk '{print $2}'); A=$(printf '%X' $((0x$A + 3)))
O=$(grep '^OBJ_TABLE: ' agi.sym | sed 's/.*0x0000//'); OE=$(printf '%X' $((0x$O + 64 * 20 - 1)))
H=$(grep '^ROW_HIDEC: ' agi.sym | sed 's/.*0x0000//'); HE=$(printf '%X' $((0x$H + 47)))
: > $S/c7n.txt
for i in $(seq $3); do echo "until $A" >> $S/c7n.txt; done
printf 'bsave "%s/comp.bin" U3:0540 U3:05BF\n' $SW >> $S/c7n.txt
printf 'bsave "%s/skip.bin" 28CF 28CF\n' $SW >> $S/c7n.txt
printf 'bsave "%s/play.bin" VID0:0300 VID0:2CFF\nbsave "%s/gobj.bin" %s %s\nbsave "%s/hide.bin" %s %s\nquit\n' $SW $SW $O $OE $SW $H $HE >> $S/c7n.txt
: > $S/play.bin
timeout 60 $Y debug $1 --clock-stretching --commands $S/c7n.txt --console </dev/null >/dev/null 2>&1
python tools/spritecheck.py --game --hide $S/hide.bin $S/play.bin $S/gobj.bin $2 | tail -1

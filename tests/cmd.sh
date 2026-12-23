# cmd.sh STATE ROUTINE "hex arg bytes" OUT: at the next logic 0, ROUTINE runs as a logic command
# with those argument bytes (then logic 0 as usual) -> OUT.tvcstate, the machine at the command's start
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
SW=$(cygpath -m $S)
Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
TW=$(cygpath -m $(pwd))
g() { grep "^$1: " agi.sym | sed 's/.*0x0000//'; }
L0=$(g CYCLE_LOGIC0)
LO=${L0:2:2}
HI=${L0:0:2}
{ echo "until $L0"; echo "r"; echo "dump \"$SW/cmd0.tvcstate\""; echo "quit"; } > $S/cc1.txt
timeout 300 $Y debug $1 --clock-stretching --cassette $TW --commands $S/cc1.txt --console < /dev/null > $S/cc1.out 2>&1
SP=$(grep -o 'SP=[0-9A-F]*' $S/cc1.out | head -1 | cut -d= -f2)
NSP=$(printf %04X $((0x$SP - 2)))
{
  echo "> FF40 $3 C3 $LO $HI"
  echo "> $NSP 40 FF"
  echo "r SP=$NSP PC=$(g $2)"
  echo "dump \"$SW/$4.tvcstate\""
  echo "quit"
} > $S/cc2.txt
timeout 120 $Y debug $S/cmd0.tvcstate --clock-stretching --cassette $TW --commands $S/cc2.txt --console < /dev/null > $S/cc2.out 2>&1
ls $S/$4.tvcstate > /dev/null

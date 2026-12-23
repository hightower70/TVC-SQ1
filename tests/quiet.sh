# quiet.sh STATE: runs the game on from STATE (in place) until no popup has been up for two checks
# in a row, closing each one with a space (the game runs at AGI's speed: a cutscene's messages come
# at their own time, not at the frame counts the tests were written for)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; SW=$(cygpath -m $S); Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
TW=$(cygpath -m $(pwd))
calm=0
for i in $(seq 12); do
  open=$(python $S/memdump.py $(cygpath -m $1) WIN_OPEN 1 | awk '{print $2}')
  if [ "$open" = "00" ]; then
    calm=$((calm + 1))
    [ $calm -ge 2 ] && { echo "quiet after $i checks"; exit 0; }
    $Y run $1 --frames 150 --clock-stretching --cassette $TW --save-state $S/q0.tvcstate > /dev/null 2>&1
  else
    calm=0
    $Y run $1 --type ' ' --frames 100 --clock-stretching --cassette $TW --save-state $S/q0.tvcstate > /dev/null 2>&1
  fi
  cp $S/q0.tvcstate $1
done
echo "quiet.sh: still a popup after 12 checks"; exit 1

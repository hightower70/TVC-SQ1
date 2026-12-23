# say.sh STATE OUT "text" [FRAMES]: types the text (\n = RETURN), runs FRAMES (default 250);
# OUT.tvcstate, OUT.png; prints the last message (TEXT_BUF)
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests; Y=/d/Projects/Retro/YATE/YATE.Cli/bin/Release/net10.0/yate.exe
$Y run $1 --type "$3" --frames ${4:-250} --clock-stretching --cassette $(cygpath -m $(pwd)) --save-state $S/$2.tvcstate --screenshot $S/$2.png > /dev/null 2>&1
python $S/msgtext.py $(cygpath -m $S/$2.tvcstate)

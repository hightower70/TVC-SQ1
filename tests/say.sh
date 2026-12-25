# say.sh STATE OUT "text" [FRAMES]: types the text (\n = RETURN), runs FRAMES (default 250);
# OUT.tvcstate, OUT.png; prints the last message (TEXT_BUF)
. "$(dirname "$0")/paths.sh"
cd "$ROOT"
$Y run $1 --type "$3" --frames ${4:-250} --clock-stretching --cassette $(cygpath -m $(pwd)) --save-state $S/$2.tvcstate --screenshot $S/$2.png > /dev/null 2>&1
python $S/msgtext.py $(cygpath -m $S/$2.tvcstate)

# profroom.sh NAME ROOM KEYS: the full build in fast mode, 10 s profiled from frame P (default 3700),
# ROOM 0: the start room, else jumped to at 3300; KEYS pressed at 3550 (default !Right: walk).
# Prints cycles a second, groups and their bytes (probes), the profile by routine and by file
cd /d/Projects/Retro/TVC/agi/TVCAGI/tests/nsd
g(){ grep "^$1: " ../../allrooms/agi.sym | sed 's/.*0x0000//'; }
N=$1; R=$2; W=${3:-!Right}
J=""; [ "$R" != 0 ] && J="3300:$R"
P=${P:-3700}; E=$((P+500))
JUMPS="$J" JUMPAT="$(g CYCLE_LOGIC0):$(g NEW_ROOM)" PROBE="${XPROBE}Y@$(g CYCLE_LOGIC0),G@$(g SU_COMPOSE):$(g D_Y0)" \
 LATE="1500:Roger\n;3100:\n;3150:\n;3200:!Ctrl+F;3500:\n;3550:$W" PROF=$P PROFOUT=prof_$N.txt \
 ./bin/Release/net10.0/nsd.exe "D:/Projects/Retro/TVC/agi/TVCAGI/allrooms" $E 'yyyy\n' prof_$N.png x.st true > probe_$N.txt 2>&1
cy=$(awk -v p=$((P+150)) -v e=$((E+150)) '/^H Y/ && $3>p && $3<=e' probe_$N.txt | wc -l); gr=$(awk -v p=$((P+150)) -v e=$((E+150)) '/^H G/ && $3>p && $3<=e' probe_$N.txt | wc -l)
gb=$(awk -v p=$((P+150)) -v e=$((E+150)) '/^H G/ && $3>p && $3<=e {split($0,m,"mem="); split(m[2],b," "); s=(strtonum("0x" b[4])-strtonum("0x" b[3])+1)*(strtonum("0x" b[2])-strtonum("0x" b[1])+1); if (s>0) t+=s} END {print t+0}' probe_$N.txt)
echo "== $N: $((cy/10)).$((cy%10)) cycles/s, $gr groups in 10 s, $gb group bytes"
python ../profsum.py ../../allrooms/agi.sym prof_$N.txt 12 | head -9
python ../proffile.py prof_$N.txt.json | head -8

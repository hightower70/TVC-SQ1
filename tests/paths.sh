# paths.sh: sourced by the test scripts (Git Bash). Sets
#   S     this folder (tests), SW its Windows form (for YATE's arguments)
#   ROOT  the project folder
#   Y     YATE's command line tool (YATE.Cli): the YATE environment variable (the exe itself),
#         else YATE_DIR/YATE.Cli/bin/Release/net10.0/yate.exe, else that path under a folder
#         named YATE in the project's folder or any folder above it
S=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SW=$(cygpath -m "$S")
ROOT=$(cd "$S/.." && pwd)
YATE_CLI=YATE.Cli/bin/Release/net10.0/yate.exe
if [ -n "$YATE" ]; then
    Y=$YATE
elif [ -n "$YATE_DIR" ]; then
    Y=$(cygpath -u "$YATE_DIR")/$YATE_CLI
else
    Y=""
    d=$ROOT
    while :; do
        if [ -f "$d/YATE/$YATE_CLI" ]; then Y=$d/YATE/$YATE_CLI; break; fi
        p=$(dirname "$d"); [ "$p" = "$d" ] && break; d=$p
    done
fi
if [ ! -f "$Y" ]; then
    echo "paths.sh: YATE's yate.exe not found ('$Y'): build YATE.Cli (Release), then check YATE out" \
         "beside this repository, or set YATE_DIR (the checkout) or YATE (the exe)" >&2
    exit 1
fi

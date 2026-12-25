# regress.sh: build the 2-room game (the 2-colour text: the references were made with it) and run the regression tests (summary lines)
. "$(dirname "$0")/paths.sh"
cd "$ROOT"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File build.ps1 -Game -RoomFallback 1 -Text2 2>&1 | grep -aE "error|Error:|OK ->" | grep -av "Errors: 0"
{ bash tests/states.sh; bash tests/uitest.sh; bash tests/add2.sh; bash tests/showtest.sh; } 2>&1 | grep -E "differ|done|room [12]:|walk|crash|reached|Error|error"

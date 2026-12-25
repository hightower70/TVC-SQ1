# Build: convert the game data, assemble, wrap into a TVC .CAS file.
# Usage: .\build.ps1                    sprite demo (tvcagi.a80 -> TVCAGI.CAS)
#        .\build.ps1 -Game              the game: the program SQ1.CAS (agi.a80), and the game's files,
#                                      plain binary with the length first (R<room>.BIN: the room
#                                      units; M, V, S, O<n>.BIN; AGIUI, AGITXT, AGIPIC.BIN)
#        .\build.ps1 -AllRooms          the whole game, every room, in allrooms\ (a copy of the sources;
#                                      the manifest's room list here stays as it is)
#        -Text2                        text in the 2-colour 512-pixel mode, 64 columns (AGI's 40 centred);
#                                      without it the 4-colour mode, 32 columns (TEXT4: tools/layout32.py
#                                      lays the display texts out)
param([int]$StartPic = -1, [switch]$AutoWalk, [switch]$Game, [int]$RoomFallback = -1, [switch]$MsgTest, [switch]$WinTest,
      [switch]$AllRooms, [switch]$Text2)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
# The files a game build writes (also the CAS files of the builds before 2026-12-25), not the saved games
$gameFiles = '^([RMVSOW]\d{3}|AGI|SQ1|AGIUI|AGITXT|AGIPIC)\.(CAS|BIN)$'

if ($AllRooms) {
    $out = Join-Path $PSScriptRoot "allrooms"
    if (Test-Path $out) { Get-ChildItem $out -File | Where-Object { $_.Name -match $gameFiles } | Remove-Item }
    robocopy $PSScriptRoot $out /E /XD .git allrooms backup screenshots docs gen __pycache__ /XF *.CAS *.bin *.lst *.sym /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "copying the sources failed" }
    & python tools\allrooms.py manifest.json "$out\manifest.json"
    if ($LASTEXITCODE -ne 0) { throw "allrooms failed" }
    & "$out\build.ps1" -Game -Text2:$Text2
    Write-Host "The whole game is in $out"
    return
}

& python tools\pic2tvc.py
if ($LASTEXITCODE -ne 0) { throw "pic2tvc failed" }
& python tools\font2tvc.py
if ($LASTEXITCODE -ne 0) { throw "font2tvc failed" }
& python tools\view2tvc.py
if ($LASTEXITCODE -ne 0) { throw "view2tvc failed" }

$defs = @()
if ($Game) {
    $l2z = @(); if (-not $Text2) { $l2z += "--text4" }     # (the display texts laid out for 32 columns)
    Get-ChildItem $PSScriptRoot -File | Where-Object { $_.Name -match $gameFiles } | Remove-Item    # (none left over)
    & python tools\logic2z80.py @l2z
    if ($LASTEXITCODE -ne 0) { throw "logic2z80 failed" }
    & python tools\roomunits.py                 # (after logic2z80: the room files carry the M files' messages)
    if ($LASTEXITCODE -ne 0) { throw "roomunits failed" }
    & python tools\objects.py
    if ($LASTEXITCODE -ne 0) { throw "objects failed" }
    $src = "agi"; $cas = "SQ1.CAS"
    if ($RoomFallback -ge 0) { $defs += "-DROOM_FALLBACK=$RoomFallback" }
    if ($MsgTest) { $defs += "-DMSG_TEST" }
    if ($WinTest) { $defs += "-DWIN_TEST" }
} else {
    $src = "tvcagi"; $cas = "TVCAGI.CAS"
    if ($StartPic -ge 0) { $defs += "-DSTART_PIC=$StartPic" }
    if ($AutoWalk) { $defs += "-DAUTO_WALK" }
}
if (-not $Text2) { $defs += "-DTEXT4" }      # (the 4-colour text: the default)
$inc = @()
$raw = @("--raw=$src.bin")
if ($Game) { $raw = @() }                       # agi.a80 writes agi.bin and the game's BIN files itself
& .\sjasmplus.exe -Wno-rdlow --nologo @raw --syntax=abf --lst="$src.lst" --lstlab --sym="$src.sym" @inc --inc=gen @defs "$src.a80"
if ($LASTEXITCODE -ne 0) { throw "sjasmplus failed" }

if (Test-Path $cas) { Remove-Item $cas }
& .\TVCTape.exe "$src.bin" $cas -a 1 | Out-Null
if (-not (Test-Path $cas)) { throw "TVCTape failed" }
Write-Host "OK -> $cas"

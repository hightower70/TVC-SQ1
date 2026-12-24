# Build: convert the game data, assemble, wrap into a TVC .CAS file.
# Usage: .\build.ps1                    sprite demo (tvcagi.a80 -> TVCAGI.CAS)
#        .\build.ps1 -Game              the game (agi.a80 -> AGI.CAS, R<room>.CAS: the room units)
#        .\build.ps1 -AllRooms          the whole game, every room, in allrooms\ (a copy of the sources;
#                                      the manifest's room list here stays as it is)
#        -Text4                        text in the 4-colour mode with the 6-pixel font (42 columns);
#                                      without it the 2-colour 512-pixel mode, 8-pixel font
#        -Text4 -Font8                 the 4-colour mode with the 8-pixel font: 32 columns (a look test)
param([int]$StartPic = -1, [switch]$AutoWalk, [switch]$Game, [int]$RoomFallback = -1, [switch]$MsgTest, [switch]$WinTest,
      [switch]$AllRooms, [switch]$Text4, [switch]$Font8)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

if ($AllRooms) {
    $out = Join-Path $PSScriptRoot "allrooms"
    if (Test-Path $out) { Get-ChildItem $out -Filter *.CAS | Where-Object { $_.Name -notlike "AGISAVE*" } | Remove-Item }
    robocopy $PSScriptRoot $out /E /XD .git allrooms backup screenshots docs gen __pycache__ /XF *.CAS *.bin *.lst *.sym /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "copying the sources failed" }
    & python tools\allrooms.py manifest.json "$out\manifest.json"
    if ($LASTEXITCODE -ne 0) { throw "allrooms failed" }
    & "$out\build.ps1" -Game -Text4:$Text4 -Font8:$Font8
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
    & python tools\logic2z80.py
    if ($LASTEXITCODE -ne 0) { throw "logic2z80 failed" }
    & python tools\roomunits.py                 # (after logic2z80: the room files carry the M files' messages)
    if ($LASTEXITCODE -ne 0) { throw "roomunits failed" }
    & python tools\objects.py
    if ($LASTEXITCODE -ne 0) { throw "objects failed" }
    $src = "agi"; $cas = "AGI.CAS"
    if ($RoomFallback -ge 0) { $defs += "-DROOM_FALLBACK=$RoomFallback" }
    if ($MsgTest) { $defs += "-DMSG_TEST" }
    if ($WinTest) { $defs += "-DWIN_TEST" }
} else {
    $src = "tvcagi"; $cas = "TVCAGI.CAS"
    if ($StartPic -ge 0) { $defs += "-DSTART_PIC=$StartPic" }
    if ($AutoWalk) { $defs += "-DAUTO_WALK" }
}
if ($Text4) { $defs += "-DTEXT4" }
if ($Text4 -and $Font8) { $defs += "-DFONT8" }      # (a look test: the 8-pixel font in the 4-colour mode)
$inc = @()
$raw = @("--raw=$src.bin")
if ($Game) { $raw = @() }                       # agi.a80 writes agi.bin and the R*.CAS files itself
& .\sjasmplus.exe -Wno-rdlow --nologo @raw --syntax=abf --lst="$src.lst" --lstlab --sym="$src.sym" @inc --inc=gen @defs "$src.a80"
if ($LASTEXITCODE -ne 0) { throw "sjasmplus failed" }

if (Test-Path $cas) { Remove-Item $cas }
& .\TVCTape.exe "$src.bin" $cas -a 1 | Out-Null
if (-not (Test-Path $cas)) { throw "TVCTape failed" }
Write-Host "OK -> $cas"

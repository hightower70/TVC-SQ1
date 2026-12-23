# Build: convert the game data, assemble, wrap into a TVC .CAS file.
# Usage: .\build.ps1                    sprite demo (tvcagi.a80 -> TVCAGI.CAS)
#        .\build.ps1 -Game              the game (agi.a80 -> AGI.CAS, R<room>.CAS: the room units)
param([int]$StartPic = -1, [switch]$AutoWalk, [switch]$Game, [int]$RoomFallback = -1, [switch]$MsgTest, [switch]$WinTest)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

& python tools\pic2tvc.py
if ($LASTEXITCODE -ne 0) { throw "pic2tvc failed" }
& python tools\font2tvc.py
if ($LASTEXITCODE -ne 0) { throw "font2tvc failed" }
& python tools\view2tvc.py
if ($LASTEXITCODE -ne 0) { throw "view2tvc failed" }

$defs = @()
if ($Game) {
    & python tools\roomunits.py
    if ($LASTEXITCODE -ne 0) { throw "roomunits failed" }
    & python tools\logic2z80.py
    if ($LASTEXITCODE -ne 0) { throw "logic2z80 failed" }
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
$inc = @()
$raw = @("--raw=$src.bin")
if ($Game) { $raw = @() }                       # agi.a80 writes agi.bin and the R*.CAS files itself
& .\sjasmplus.exe -Wno-rdlow --nologo @raw --syntax=abf --lst="$src.lst" --lstlab --sym="$src.sym" @inc --inc=gen @defs "$src.a80"
if ($LASTEXITCODE -ne 0) { throw "sjasmplus failed" }

if (Test-Path $cas) { Remove-Item $cas }
& .\TVCTape.exe "$src.bin" $cas -a 1 | Out-Null
if (-not (Test-Path $cas)) { throw "TVCTape failed" }
Write-Host "OK -> $cas"

using System.Text.RegularExpressions;
using YATE.Automation;
using YATE.Automation.Capture;
using YATE.AvaloniaExpansion;
using YATE.Core.Emulation.Files;
using YATE.Core.Platform;
using YATE.Core.Emulation.Expansions;
using YATE.Expansion.NanoSD;

// walk FOLDER SCRIPT [--from state] [--save state] [--shot out.png] [--sn] [--disk DIR | --megacart ROM]
//   --disk DIR: a floppy card (HBF, VT-DOS 1.2) in slot 0 with DIR\SQ1_1.dsk in drive A instead of
//     the NanoSD card; when the engine asks for the other disk (DISK_NOW changes) it gets
//     DIR\SQ1_<n>.dsk and a key. --megacart ROM: the MegaCart image in the cartridge port (it
//     starts the game itself). FOLDER still gives agi.sym.
//
// Plays the full game (.\build.ps1 -AllRooms) from an emulated NanoSD card with a script, one command a line
// ('#' starts a comment):
//   wait N                 run N frames
//   type TEXT              type TEXT and Return, then run until the keys are in (and 25 frames more)
//   key NAME [N]           press a key (Up, Left, F1, Escape, Return, ...), then run N frames (default 10)
//   until COND [N]         run until COND holds, at most N frames (default 1500); fails if it does not
//   expect COND            fails if COND does not hold now
//   checkpoint [off]       a state to go back to; require COND [tries N]: if COND does not hold, back
//                          to the checkpoint and on a little later, at most N times (default 40)
//   shot FILE              screenshot
//   same FILE              fails if the screen is not as in FILE (an earlier shot; FILE.now.png then)
//   save FILE              machine state
//   load FILE              on from that state (made on the same medium); the checkpoint is dropped
//   gone                   the game has left (quit): message boxes are no longer read
//   mark TEXT              print TEXT with the frame and the game's state
//   eject, insert N        (--disk) drive A empty; SQ1_N.dsk in it (no key pressed)
//   protect on|off         (--disk) drive A's disk write-protected or not (it stays for the next disk)
//   disasm ADDR [N]        N instructions (default 20) from ADDR (hex) as the CPU sees memory now
//   pokecard ADDR VALUE    (--disk) a byte of the floppy card's memory (hex)
//   discard ADDR [N]       (--disk) the same from the floppy card's memory ($C000 its ROM page, $D000 its RAM)
//   disfile PATH BASE ADDR [N]  the same from a ROM image file loaded at BASE (hex)
//   portlog PORT FRAMES [MAX]  run FRAMES, printing each write to PORT (hex): frame, value, PC
//   fdclog FRAMES          (--disk) run FRAMES, printing every floppy controller command and its registers
// Every message box is read off the screen (its glyphs matched against the font) and checked against
// the message (TEXT_BUF): the characters, and the lines against a word wrap at WRAP_W columns; the
// boxes go to messages.log, every change of the score (room, script line) to score.log.
// COND: vN, fN (a flag, = 1 / = 0), x, y (ego), room, score, box (a message box open), rom (a ROM
// call running), megacart, disk (the medium), drive (the disk in it), text (the text screen), input
// (the characters typed on the input line), band (text bands open: the status screen), seen (ego's
// centre on the screen: 128 of 160 columns), drawn (ego's drawn rectangle not empty), with = != <
// > <= >=; "and" joins conditions.
// Each command prints a line; at the end (or at a failure) the text screen, the state and a screenshot.
string folder = args[0];
string[] script = File.ReadAllLines(args[1]);
string from = Option("--from"), saveAt = Option("--save"), shotAt = Option("--shot") ?? "walk.png";

var machine = new TvcMachine();
var host = new Host();
string diskDir = Option("--disk"), megaRom = Option("--megacart");
string drive2 = Option("--drive2");     // (--disk) drive B: SQ1_N.dsk from DIR, or "empty" (a drive, no disk)
IPortableTvcExpansion card = diskDir != null
    ? new YATE.Expansion.HBF.HbfExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string>
    {
        ["SlotIndex"] = "0", ["ROMType"] = "3", ["Drive1.EmulationMode"] = "1",
        ["Drive1.DiskImageFile"] = Path.GetFullPath(Path.Combine(diskDir, "SQ1_1.dsk")), ["Drive1.WriteProtected"] = "False",
        ["Drive2.EmulationMode"] = drive2 != null ? "1" : "0",
        ["Drive2.DiskImageFile"] = drive2 is null or "empty" ? "" : Path.GetFullPath(Path.Combine(diskDir, drive2)),
    }, host)
    : megaRom != null
    ? new YATE.Expansion.MegaCart.MegaCartExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string>
    {
        ["ROMFileName"] = Path.GetFullPath(megaRom)
    }, host)
    : new NanoSDExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string>
    {
        ["SlotIndex"] = "0", ["FilesystemFolder"] = folder, ["MenuStatus"] = "false"
    }, host);
int diskSwaps = 0;
if (args.Contains("--sn"))   // a SoundMagic card in slot 1: the SN streams of each room (rooms.log)
{
    machine.Core.Expansions.SetInstalledExpansions([card, new YATE.Expansion.SoundMagic.SoundMagicExpansionPlugin()
        .CreateRuntimeExpansion(new Dictionary<string, string> { ["SlotIndex"] = "1" }, host)]);
}
else
{
    machine.Core.Expansions.SetInstalledExpansions([card]);
}
machine.Core.ClockStretchingEnabled = true;
machine.PowerOn();
if (from != null)
{
    machine.Session.LoadState(File.ReadAllBytes(from));
}
else
{
    await machine.RunAsync(args.Contains("--sn") ? 900 : diskDir != null ? 400 : 150);   // (a sound card, DOS: BASIC is ready later)
    if (megaRom == null && !args.Contains("--bootonly"))   // (the MegaCart starts SQ1.CAS itself; --bootonly: nothing typed)
    {
        if (args.Contains("--sn")) { machine.Session.TypeKeys(KeyboardText.Parse("\n")); while (machine.Session.IsTyping) { await machine.RunAsync(5); } await machine.RunAsync(50); }
        machine.Session.TypeKeys(KeyboardText.Parse("LOAD \"SQ1\"\n"));   // (the card's menu off: the program by name)
        while (machine.Session.IsTyping) { await machine.RunAsync(5); }
        await machine.RunAsync(150);
        if (diskDir == null) { machine.Session.TypeKeys(KeyboardText.Parse("RUN\n")); }   // (from a disk it is running: RUN would be keys to the game)
    }
}
// --video FILE.mp4: YATE's recorder (Windows' H.264 and AAC, or ffmpeg). --tries FILE: the tries each
// checkpoint took, written by a run without the file; a run with it goes at once to the try that worked
// (the machine is deterministic: the same state, the same delay), so the video holds no failed go.
bool heapStatsOn = args.Contains("--heapstats");
Dictionary<int, (long Frames, int Flushes, long WalkFrames, int WalkCycles)> heapStats = [];
int heapFlushes = -1, heapCycles = 0;
long heapFrame = 0;
string triesPath = Option("--tries");
Queue<int> triesKnown = triesPath != null && File.Exists(triesPath) ? new(File.ReadAllLines(triesPath).Select(int.Parse)) : null;
List<int> triesTaken = [];
var recorder = Option("--video") is string videoPath ? VideoRecorder.Start(machine.Session, videoPath) : null;

const ushort Vars = 0x0200, Flags = 0x0300, Ego = 0x0348;
string loopLabel = "";                  // the label jumped to last, and how often in a row
int loopJumps = 0;                      // (a runaway loop fails)
var symbols = File.ReadLines(Path.Combine(folder, "agi.sym"))
    .Select(l => Regex.Match(l, @"^([\w.]+): EQU 0x([0-9A-F]+)")).Where(m => m.Success)
    .GroupBy(m => m.Groups[1].Value).ToDictionary(g => g.Key, g => Convert.ToInt32(g.First().Groups[2].Value, 16));
bool gameRuns = true;                       // (false after `gone`: the RAM is not the game's)
int winOpen = symbols["WIN_OPEN"], roomNow = symbols["ROOM_NOW"], diskNow = symbols["DISK_NOW"];
int diskIn = from != null ? Read(diskNow) : 0;  // the disk in the drive (0: the first)
if (diskDir != null && from != null)
{
    ((IPortableTvcConfigurableExpansion)card).GetMenuItems()[0].Items!.Single(i => i.Text == "Insert Disk Image...")
        .InvokeWithPath!(Path.GetFullPath(Path.Combine(diskDir, $"SQ1_{diskIn + 1}.dsk")));
}
int foName = Sym("FO_NAME", -1);
int modeHoldAt = Sym("IR_MODE_AND", -1);
const int LoadingMax = 20000;
string lastFile = "";                   // the last game file FILE_OPEN had (the disk prompts')
int rsAsked = Sym("UI.RS_ASKED", -1), sgName = Sym("UI.SG_NAME", -1), ovlDelta = Sym("OVL_DELTA", -1);
const int DiskWatchFrom = 1500;         // (before the game has cleared it, DISK_NOW holds what BASIC left)
bool autoOk = false;
string okKey = "Return";                // autook's key (another: a typed line stays unsent)
int oks = 0;
long frame = 0;
int lineNo = 0;
bool failed = false;
int lastScore = -1;
string lastBox = "";
Dictionary<ulong, char> glyphs = null;
var scoreLog = new List<(long Frame, string Text)>();
var roomLog = new List<(long Frame, int Room, bool Sounds, bool Sn, bool Card)>();
int lastRoom = -1;
var boxLog = new List<(long Frame, int Room, bool Ok, string Text, List<string> Seen, List<string> Wanted)>();
byte[] checkpoint = null;
Dictionary<string, int> kept = [];
int checkpointLine = 0, attempts = 0;
bool checkpointAutoOk = false;
long checkpointFrame = 0;
// --resume (with --from STATE): on after the script's `save STATE` line, the one that made it
int start = 0;
if (args.Contains("--resume") && from != null)
{
    start = Array.FindIndex(script, s => s.Split('#')[0].Trim() == "save " + Path.GetFileName(from)) + 1;
    if (start == 0)
    {
        Console.WriteLine($"--resume: no `save {Path.GetFileName(from)}` in the script");
        return 1;
    }
}

foreach (string skipped in script.Take(start))   // the settings the skipped lines made
{
    string setting = skipped.Split('#')[0].Trim();
    if (setting.StartsWith("autook "))
    {
        autoOk = setting != "autook off";
        okKey = setting is "autook on" or "autook off" ? "Return" : setting[7..];
    }
}

for (int index = start; index < script.Length && !failed; index++)
{
    lineNo = index + 1;
    string line = script[index].Split('#')[0].Trim();
    if (line.Length == 0)
    {
        continue;
    }

    // if CONDITION then COMMAND: the command only while the condition holds
    Match ifThen = Regex.Match(line, @"^if\s+(.+?)\s+then\s+(.+)$");
    if (ifThen.Success)
    {
        if (!Holds(ifThen.Groups[1].Value))
        {
            continue;
        }

        line = ifThen.Groups[2].Value;
    }

    string[] w = line.Split(' ', 2);
    string rest = w.Length > 1 ? w[1].Trim() : "";
    switch (w[0])
    {
        case "label":
            break;
        case "goto":
        {
            // goto NAME: on after `label NAME` (loops: let each pass wait, or it never ends)
            int to = Array.FindIndex(script, s => s.Split('#')[0].Trim() == "label " + rest);
            if (to < 0)
            {
                Fail($"goto {rest}: no such label");
                break;
            }

            loopJumps = rest == loopLabel ? loopJumps + 1 : 1;
            loopLabel = rest;
            if (loopJumps > 3000)       // a loop whose way out never comes
            {
                Fail($"goto {rest}: 3000 times in a row");
                break;
            }

            index = to;
            continue;
        }
        case "wait":
            await RunGame(int.Parse(rest));
            break;
        case "type":
        case "typeword":                // without Enter: `key Return` sends it when the time is right
            await ClearBoxes();
            machine.Session.TypeKeys(KeyboardText.Parse(w[0] == "type" ? rest + "\n" : rest));
            while (machine.Session.IsTyping)
            {
                await Run(5);
            }

            await Run(25);
            break;
        case "key":
        {
            string[] k = rest.Split(' ');
            if (k[0] != "Return")
            {
                await ClearBoxes();
            }

            // an arrow: ego walks that way (v6); a press can be lost (or stop a walk the same way:
            // so none while ego already goes that way under the keys' control)
            int wanted = k[0] switch { "Up" => 1, "Right" => 3, "Down" => 5, "Left" => 7, _ => 0 };
            if (wanted == 0 || Read(Vars + 6) != wanted || Read(symbols["PLAYER_CONTROL"]) == 0)
            {
                machine.Session.TypeKeys([KeyboardText.ParseKey(k[0], 5)]);
            }

            await Run(k.Length > 1 ? int.Parse(k[1]) : 10);
            await ArrowTaken(wanted);

            for (int tries = 0; wanted != 0 && tries < 3 && Read(Vars + 6) != wanted; tries++)
            {
                await ClearBoxes();
                machine.Session.TypeKeys([KeyboardText.ParseKey(k[0], 5)]);
                await Run(15);
                await ArrowTaken(wanted);
            }

            break;
        }
        case "until":
        {
            Match m = Regex.Match(rest, @"^(.*?)(?:\s+(\d+))?$");
            string cond = m.Groups[1].Value;
            int limit = m.Groups[2].Success ? int.Parse(m.Groups[2].Value) : 1500;
            int waited = 0;
            for (int all = 0; !Holds(cond) && waited < limit && all < limit + LoadingMax; all++)
            {
                bool loading = Loading();
                await Run(1);           // every frame: ego is stopped where the condition first holds
                waited += loading ? 0 : 1;   // (a floppy's reads do not count: Loading)
            }

            if (!Holds(cond) && checkpoint != null)
            {
                rest = cond;            // inside a checkpoint: tried again from it, as require does
                goto case "require";
            }

            if (!Holds(cond))
            {
                Fail($"until {cond}: not after {limit} frames");
            }

            break;
        }
        case "enter":
        {
            // until room N has been read and its first cycle has run (f5, new room, cleared)
            string[] e = rest.Split(' ');
            int room = int.Parse(e[0]), limit = e.Length > 1 ? int.Parse(e[1]) : 1500, waited = 0;
            // (the room is read before f5 is set: mid-load v0 and ROOM_NOW are already it and f5
            // still 0. CL_WAITED is set only between cycles; f5 seen set covers a room that never waits)
            bool sawNew = false;
            bool In() => Read(Vars) == room && Read(roomNow) == room && Value("f5") == 0
                && (sawNew || Read(symbols["CL_WAITED"]) != 0);
            for (int all = 0; !In() && waited < limit && all < limit + LoadingMax; all++)
            {
                bool loading = Loading();
                await Run(1);
                waited += loading ? 0 : 1;
                sawNew |= Read(Vars) == room && Value("f5") != 0;
            }

            if (!In())
            {
                Fail($"enter {room}: not after {limit} frames");
            }

            break;
        }
        case "expect":
            if (!Holds(rest))
            {
                Fail($"expect {rest}");
            }

            break;
        case "shot":
            File.WriteAllBytes(rest, Screenshot.Take(machine.Core).ToPng());
            break;
        case "same":
            // same FILE: the screen as in an earlier shot (the same image, so the same PNG bytes)
            if (!Screenshot.Take(machine.Core).ToPng().AsSpan().SequenceEqual(File.ReadAllBytes(rest)))
            {
                File.WriteAllBytes(Path.ChangeExtension(rest, ".now.png"), Screenshot.Take(machine.Core).ToPng());
                Fail($"same {rest}: the screen differs");
            }

            break;
        case "save":
            File.WriteAllBytes(rest, machine.Session.SaveState());
            break;
        case "load":
        {
            // load STATE: on from another state of this medium (a checkpoint is dropped); --disk: the
            // disk the state had in the drive goes in
            machine.Session.LoadState(File.ReadAllBytes(rest));
            checkpoint = null;
            if (diskDir != null)
            {
                diskIn = Read(diskNow);
                ((IPortableTvcConfigurableExpansion)card).GetMenuItems()[0].Items!.Single(i => i.Text == "Insert Disk Image...")
                    .InvokeWithPath!(Path.GetFullPath(Path.Combine(diskDir, $"SQ1_{diskIn + 1}.dsk")));
            }
            Console.WriteLine($"     loaded {rest}: room {Read(roomNow)}");
            break;
        }
        case "poke":
        {
            // poke SYMBOL|hex BYTE...: writes the RAM (an engine fix into an old state)
            string[] d = rest.Split(' ');
            int at = symbols.TryGetValue(d[0], out int pv) ? pv : Convert.ToInt32(d[0], 16);
            for (int i = 1; i < d.Length; i++)
            {
                machine.Core.Memory.Poke(UserRam(at + i - 1), Convert.ToByte(d[i], 16));
            }

            break;
        }
        case "keep":
        {
            // keep NAME VALUE: remembers a value now; conditions can name it (v124>had)
            string[] k = rest.Split(' ');
            kept[k[0]] = Value(k[1]);
            break;
        }
        case "mark":
            break;
        case "watch":
        {
            // watch SYMBOL|hex [LENGTH]: every write there goes to the debugger's log (log prints it)
            string[] d = rest.Split(' ');
            int at = symbols.TryGetValue(d[0].Split('+')[0], out int wv) ? wv + (d[0].Contains('+') ? int.Parse(d[0].Split('+')[1]) : 0) : Convert.ToInt32(d[0], 16);
            machine.Debugger.Add(new YATE.Core.Emulation.Debugging.Breakpoint
            {
                Kind = YATE.Core.Emulation.Debugging.BreakpointKind.MemoryWrite,
                Address = new YATE.Core.Emulation.Debugging.TvcAddress((ushort)at),
                Length = d.Length > 1 ? int.Parse(d[1]) : 1,
                Trace = true,
            });
            break;
        }
        case "when":
        {
            // when SYMBOL|hex CONDITION: logs each time the code there runs while the condition holds
            // (the debugger's syntax: [address], [U2:0x0960], registers)
            int sp = rest.IndexOf(' ');
            string where = sp < 0 ? rest : rest[..sp];
            int at = symbols.TryGetValue(where, out int xv) ? xv : Convert.ToInt32(where, 16);
            machine.Debugger.Add(new YATE.Core.Emulation.Debugging.Breakpoint
            {
                Kind = YATE.Core.Emulation.Debugging.BreakpointKind.Execute,
                Address = new YATE.Core.Emulation.Debugging.TvcAddress((ushort)at),
                Condition = sp < 0 ? null : rest[(sp + 1)..],
                LogMessage = where + " frame {frame:d} ret={w[SP]} ix={IX} x={[0x349]:d} y={[0x34A]:d}",
            });
            break;
        }
        case "log":
            foreach (string l in machine.Debugger.Log.TakeLast(rest.Length > 0 ? int.Parse(rest) : 40))
            {
                Console.WriteLine("     " + l);
            }

            machine.Debugger.ClearLog();
            break;
        case "dump":
        {
            // dump SYMBOL|hex LENGTH FILE: memory as the CPU sees it now
            string[] d = rest.Split(' ');
            int dumpAt = symbols.TryGetValue(d[0], out int sv) ? sv : Convert.ToInt32(d[0], 16);
            File.WriteAllBytes(d[2], Enumerable.Range(0, int.Parse(d[1])).Select(i => machine.Core.Memory.Peek(UserRam(dumpAt + i))).ToArray());
            break;
        }
        case "dumpv":
        {
            // dumpv SYMBOL|hex LENGTH FILE: the video RAM from that CPU address (as paged in at $8000)
            string[] d = rest.Split(' ');
            int dumpAt = symbols.TryGetValue(d[0], out int sv) ? sv : Convert.ToInt32(d[0], 16);
            File.WriteAllBytes(d[2], Enumerable.Range(0, int.Parse(d[1])).Select(i => machine.Core.Memory.Peek(
                new YATE.Core.Emulation.Debugging.TvcAddress((ushort)((dumpAt + i) & 0x3fff), YATE.Core.Emulation.Debugging.TvcBank.Vid0))).ToArray());
            break;
        }
        case "romwrites":
        {
            // romwrites hex LENGTH FRAMES: for FRAMES, every write there by code at $C000 and up (the ROM,
            // a cartridge or card): its instruction and address, each once
            string[] d = rest.Split(' ');
            // (hex, or BANK:hex for a bank wherever it is paged in: VID0:2C40)
            YATE.Core.Emulation.Debugging.TvcBank? bank = d[0].Contains(':')
                ? Enum.Parse<YATE.Core.Emulation.Debugging.TvcBank>(d[0].Split(':')[0], true) : null;
            int at = Convert.ToInt32(d[0].Split(':').Last(), 16);
            var bp = machine.Debugger.Add(new YATE.Core.Emulation.Debugging.Breakpoint
            {
                Kind = YATE.Core.Emulation.Debugging.BreakpointKind.MemoryWrite,
                Address = new YATE.Core.Emulation.Debugging.TvcAddress((ushort)at, bank),
                Length = int.Parse(d[1]),
            });
            var seen = new HashSet<string>();
            long until = frame + int.Parse(d[2]);
            ulong end = machine.Core.TotalTStates + (ulong)int.Parse(d[2]) * 59904UL;
            while (machine.Core.TotalTStates < end)
            {
                var stop = await machine.RunAsync(1);
                if (stop.Reason == YATE.Core.Emulation.Debugging.DebugStopReason.Breakpoint && stop.InstructionAddress >= (d.Length > 3 ? Convert.ToInt32(d[3], 16) : 0xc000))
                {
                    string s = $"{stop.InstructionAddress:X4} {stop.Location} -> {stop.Access}";
                    if (seen.Add(s)) Console.WriteLine("     write: " + s);
                }
            }
            machine.Debugger.Remove(bp.Id);
            frame = until;
            break;
        }
        case "fdclog":
        {
            // fdclog FRAMES: for FRAMES, every command to the floppy card's controller (slot 0: ports $10-$14)
            // with the track, sector and data registers and the drive/side port as last written, and the PC
            var bps = new[] { 0x10, 0x11, 0x12, 0x13, 0x14 }.Select(port => machine.Debugger.Add(new YATE.Core.Emulation.Debugging.Breakpoint
            {
                Kind = YATE.Core.Emulation.Debugging.BreakpointKind.PortWrite,
                Number = port,
            })).ToArray();
            var reg = new byte[5];
            long until = frame + int.Parse(rest);
            ulong end = machine.Core.TotalTStates + (ulong)int.Parse(rest) * 59904UL;
            ulong frameStart = machine.Core.TotalTStates;
            while (machine.Core.TotalTStates < end)
            {
                var stop = await machine.RunAsync(1);
                if (stop.Reason == YATE.Core.Emulation.Debugging.DebugStopReason.Breakpoint && stop.Access is { } acc)
                {
                    reg[(acc.Address & 0xff) - 0x10] = acc.Value;
                    if ((acc.Address & 0xff) == 0x10)
                    {
                        long f = frame + (long)((machine.Core.TotalTStates - frameStart) / 59904UL);
                        Console.WriteLine($"     fdc {f}: cmd {reg[0]:X2} trk {reg[1]} sec {reg[2]} data {reg[3]} drv {reg[4]:X2} pc {stop.InstructionAddress:X4} disk {(diskDir != null ? diskIn : 0)}");
                    }
                }
                else if (machine.Core.TotalTStates - frameStart >= 59904UL * 5)
                {
                    frame += 5;
                    frameStart = machine.Core.TotalTStates;
                    if (diskDir != null && Read(diskNow) != diskIn)
                    {
                        await SwapDisk();
                    }
                    await Watch();
                    if (autoOk && Read(winOpen) != 0 && !machine.Session.IsTyping)
                    {
                        await PressOk();
                    }
                }
            }
            foreach (var bp in bps)
            {
                machine.Debugger.Remove(bp.Id);
            }
            frame = until;
            break;
        }
        case "portlog":
        {
            // portlog PORT(hex) FRAMES [MAX]: for FRAMES, every write to that port: frame, value, PC (at most MAX lines,
            // default 40)
            string[] d = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            int port = Convert.ToInt32(d[0], 16);
            int max = d.Length > 2 ? int.Parse(d[2]) : 40;
            var pbp = machine.Debugger.Add(new YATE.Core.Emulation.Debugging.Breakpoint
            {
                Kind = YATE.Core.Emulation.Debugging.BreakpointKind.PortWrite,
                Number = port,
            });
            long until = frame + int.Parse(d[1]);
            ulong end = machine.Core.TotalTStates + (ulong)int.Parse(d[1]) * 59904UL;
            ulong frameStart = machine.Core.TotalTStates;
            int shown = 0;
            while (machine.Core.TotalTStates < end)
            {
                var stop = await machine.RunAsync(1);
                if (stop.Reason == YATE.Core.Emulation.Debugging.DebugStopReason.Breakpoint && stop.Access is { } acc)
                {
                    if (shown++ < max)
                    {
                        long f = frame + (long)((machine.Core.TotalTStates - frameStart) / 59904UL);
                        Console.WriteLine($"     port {port:X2} {f}: {acc.Value:X2} pc {stop.InstructionAddress:X4}");
                    }
                }
                else if (machine.Core.TotalTStates - frameStart >= 59904UL * 5)
                {
                    frame += 5;
                    frameStart = machine.Core.TotalTStates;
                    await Watch();
                    if (autoOk && Read(winOpen) != 0 && !machine.Session.IsTyping)
                    {
                        await PressOk();
                    }
                }
            }
            machine.Debugger.Remove(pbp.Id);
            Console.WriteLine($"     port {port:X2}: {shown} writes");
            frame = until;
            break;
        }
        case "profile":
        {
            // profile on: measure every instruction from here; profile FILE: the routines (the nearest
            // symbol below each address), the slowest first, by their own time and with what they call
            if (rest == "on")
            {
                machine.Debugger.ClearProfile();
                machine.Debugger.IsProfiling = true;
                break;
            }
            machine.Debugger.IsProfiling = false;
            var named = symbols.Where(e => !e.Key.Contains('.') && e.Value < 0x10000).GroupBy(e => e.Value)
                .Select(g => (At: g.Key, Name: g.OrderBy(e => e.Key.Length).First().Key)).OrderBy(e => e.At).ToArray();
            int[] ats = named.Select(e => e.At).ToArray();
            string Group(YATE.Core.Emulation.Debugging.TvcAddress a)
            {
                int i = Array.BinarySearch(ats, (int)a.Address);
                i = i >= 0 ? i : ~i - 1;
                return i >= 0 ? named[i].Name : "?";
            }
            var prof = machine.Debugger.Profiler;
            var outp = new List<string> { $"T-states {prof.TotalTStates}, interrupts {prof.GetInterruptTStates()}", "-- own time" };
            outp.AddRange(prof.GetEntries(40, Group).Select(e => $"{e.Percent,6:F2}% {e.TStates,12} {e.Count,7} {e.Name}"));
            outp.Add("-- with what they call");
            outp.AddRange(prof.GetEntries(40, Group, YATE.Core.Emulation.Debugging.ProfileOrder.Total)
                .Select(e => $"{e.TotalPercent,6:F2}% {e.TotalTStates,12} {e.Count,7} {e.Name}"));
            File.WriteAllLines(rest, outp);
            break;
        }
        case "stopat":
        {
            // stopat SYMBOL|hex FRAMES FILE [CONDITION]: runs until the code there runs (or FRAMES), then the last
            // 30000 instructions go to FILE (pc, bytes, registers)
            string[] d = rest.Split(' ');
            int at = symbols.TryGetValue(d[0], out int sv2) ? sv2 : Convert.ToInt32(d[0], 16);
            machine.Debugger.TraceCapacity = 30000;
            var bp = machine.Debugger.Add(new YATE.Core.Emulation.Debugging.Breakpoint
            {
                Kind = YATE.Core.Emulation.Debugging.BreakpointKind.Execute,
                Address = new YATE.Core.Emulation.Debugging.TvcAddress((ushort)at),
                Condition = d.Length > 3 ? string.Join(' ', d[3..]) : null,
            });
            var stop = await machine.RunAsync(0);
            for (int left = int.Parse(d[1]); left > 0; left -= 5)   // (in steps: boxes are dismissed, disks swapped)
            {
                stop = await machine.RunAsync(Math.Min(5, left));
                if (stop.Reason == YATE.Core.Emulation.Debugging.DebugStopReason.Breakpoint)
                {
                    break;
                }
                frame += Math.Min(5, left);
                if (diskDir != null && Read(diskNow) != diskIn)
                {
                    await SwapDisk();
                }
                await Watch();
                if (autoOk && Read(winOpen) != 0 && !machine.Session.IsTyping)
                {
                    await PressOk();
                }
            }
            Console.WriteLine($"     stopat: {stop.Reason} pc={machine.Core.Cpu.Registers.PC:X4} frame {frame}");
            File.WriteAllLines(d[2], machine.Debugger.GetTrace().Select(e =>
                $"{e.PC:X4} {e.Bytes & 0xff:X2}{e.Bytes >> 8 & 0xff:X2}{e.Bytes >> 16 & 0xff:X2}{e.Bytes >> 24:X2} {e.Location} af={e.AF:X4} bc={e.BC:X4} de={e.DE:X4} hl={e.HL:X4} sp={e.SP:X4}"));
            machine.Debugger.Remove(bp.Id);
            machine.Debugger.TraceCapacity = 0;
            break;
        }
        case "checkpoint" when rest == "off":
            checkpoint = null;
            break;
        case "checkpoint":
            checkpoint = machine.Session.SaveState();
            (checkpointLine, checkpointAutoOk, checkpointFrame, attempts) = (index, autoOk, frame, 0);
            triesTaken.Add(0);
            if (triesKnown != null && triesKnown.TryDequeue(out int known) && known > 0)
            {
                attempts = known;           // (as require does it, with the try that worked)
                triesTaken[^1] = known;
                machine.Session.LoadState(checkpoint);
                Rewind();
                Console.WriteLine($"     checkpoint: on with try {attempts + 1} (--tries)");
                await Run(7 * attempts * attempts % 997 + attempts);
            }
            break;
        case "require":
            // require COND [tries N]: at most N goes again from the checkpoint (default 40)
            Match rq = Regex.Match(rest, @"^(.*?)\s+tries\s+(\d+)$");
            if (rq.Success)
            {
                rest = rq.Groups[1].Value;
            }

            if (!Holds(rest))
            {
                if (checkpoint == null || attempts >= (rq.Success ? int.Parse(rq.Groups[2].Value) : 40))
                {
                    Fail($"require {rest}" + (checkpoint == null ? "" : $": not in {attempts + 1} tries"));
                    break;
                }

                // as a player would: back to the checkpoint, a little later this time
                attempts++;
                triesTaken[^1] = attempts;
                machine.Session.LoadState(checkpoint);
                (autoOk, frame) = (checkpointAutoOk, checkpointFrame);
                Rewind();
                Console.WriteLine($"     require {rest}: no, try {attempts + 1} from line {checkpointLine + 1}");
                await Run(7 * attempts * attempts % 997 + attempts);   // spread out: nearby frames can roll alike
                index = checkpointLine;
                continue;
            }

            break;
        case "gone":
            // gone: the game has left the machine (quit: a cold reset); its RAM is not read for
            // message boxes any more
            gameRuns = false;
            break;
        case "autook":
            autoOk = rest != "off";
            okKey = rest is "on" or "off" ? "Return" : rest;   // autook on | off | KEY
            break;
        case "ok":
            // dismiss the message box, if one is up, and run until it has gone
            for (int tries = 0; tries < 10 && Read(winOpen) != 0; tries++)
            {
                await PressOk();
            }

            break;
        case "eject":
        case "insert":
        {   // (the engine's own disk prompt: the walk takes the disk out and puts one in itself)
            if (diskDir == null) { Fail(w[0] + ": no floppy card (--disk)"); break; }
            var items = ((IPortableTvcConfigurableExpansion)card).GetMenuItems()[0].Items!;
            if (w[0] == "eject") items.Single(i => i.Text == "Eject").Invoke!();
            else items.Single(i => i.Text == "Insert Disk Image...").InvokeWithPath!(Path.GetFullPath(Path.Combine(diskDir, $"SQ1_{rest}.dsk")));
            break;
        }
        case "protect":
        {
            if (diskDir == null)
            {
                Fail("protect: no floppy card (--disk)");
                break;
            }

            bool want = rest == "on";
            var item = ((IPortableTvcConfigurableExpansion)card).GetMenuItems()[0].Items!.Single(i => i.Text == "Write-Protected");
            if (item.IsChecked != want)
                item.Invoke!();
            break;
        }
        case "pokecard":
        {   // pokecard ADDR VALUE (hex): a byte of the floppy card's memory ($D000-$DFFF: its RAM)
            string[] d = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            machine.Core.Memory.Poke(new YATE.Core.Emulation.Debugging.TvcAddress((ushort)Convert.ToInt32(d[0], 16), YATE.Core.Emulation.Debugging.TvcBank.Card0), (byte)Convert.ToInt32(d[1], 16));
            break;
        }
        case "discard":
        {   // discard ADDR [N]: the floppy card's memory as page 3 shows it ($C000: its ROM page now, $D000: its RAM)
            string[] d = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            var mem = machine.Core.Memory;
            var zd = new YATE.Emulator.Z80CPU.Z80Disassembler { ReadByte = a => mem.Peek(new YATE.Core.Emulation.Debugging.TvcAddress(a, YATE.Core.Emulation.Debugging.TvcBank.Card0)) };
            ushort pa = (ushort)Convert.ToInt32(d[0], 16);
            for (int n = d.Length > 1 ? int.Parse(d[1]) : 20; n > 0; n--)
            {
                var ins = zd.Disassemble(pa);
                Console.WriteLine($"     {pa:X4}  {ins.Bytes,-12} {ins.Asm}");
                pa += ins.Length;
            }
            break;
        }
        case "disfile":
        {   // disfile PATH BASE ADDR [N]: a ROM image loaded at BASE (all hex)
            string[] d = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            byte[] img = File.ReadAllBytes(d[0]); int fb = Convert.ToInt32(d[1], 16);
            var zd = new YATE.Emulator.Z80CPU.Z80Disassembler { ReadByte = a => a - fb >= 0 && a - fb < img.Length ? img[a - fb] : (byte)0 };
            ushort pa = (ushort)Convert.ToInt32(d[2], 16);
            for (int n = d.Length > 3 ? int.Parse(d[3]) : 20; n > 0; n--)
            {
                var ins = zd.Disassemble(pa);
                Console.WriteLine($"     {pa:X4}  {ins.Bytes,-12} {ins.Asm}");
                pa += ins.Length;
            }
            break;
        }
        case "disasm":
        {
            string[] d = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            var dis = new YATE.Core.Emulation.Debugging.TvcDisassembler(machine.Core.Memory, new YATE.Core.Emulation.Debugging.SymbolTable());
            foreach (var dl in dis.Disassemble((ushort)Convert.ToInt32(d[0], 16), d.Length > 1 ? int.Parse(d[1]) : 20))
                Console.WriteLine("     " + dl);
            break;
        }
        case "show":
            Console.WriteLine("     " + string.Join(" ", rest.Split(' ', StringSplitOptions.RemoveEmptyEntries).Select(n => $"{n}={Value(n)}")));
            break;
        case "halt":
        {
            // ego stops: its direction (v6: 1 up, 3 right, 5 down, 7 left) pressed again
            string[] arrows = ["", "Up", "Up", "Right", "Right", "Down", "Down", "Left", "Left"];
            int modeHold = Sym("IR_MODE_AND", -1);
            for (int f = 0; f < 3000 && (Read(symbols["ROM_PAGE"]) != 0 || modeHold >= 0 && Read(modeHold + 1) != 0xff); f++)
            {
                await Run(1);           // a room still being read (a floppy's: its access times; the
            }                           // screen is held until its picture is shown, diskscr.a80)

            for (int f = 0; f < 600 && Read(symbols["PLAYER_CONTROL"]) == 0; f++)
            {
                await Run(1);           // the game walks ego (a room's entrance): the keys wait for it
            }

            for (int tries = 0; tries < 6 && Read(Vars + 6) != 0; tries++)
            {
                for (int f = 0; f < 600 && Read(Vars + 6) != 0 && Read(symbols["PLAYER_CONTROL"]) == 0; f++)
                {
                    await Run(1);       // the game walks ego (a room's entrance): the keys wait for it
                }

                if (Read(Vars + 6) == 0)
                {
                    break;
                }

                machine.Session.TypeKeys([KeyboardText.ParseKey(arrows[Read(Vars + 6)], 5)]);
                await ArrowTaken(1);    // a cycle has taken the tap (a room just entered may run none
                                        // for 30 frames: a second tap then would start ego again)
                for (int f = 0; f < 20 && Read(Vars + 6) != 0; f++)
                {
                    await Run(1);
                }
            }

            await Run(6);               // a logic cycle or two see ego standing there

            if (Read(Vars + 6) != 0)
            {
                Fail("halt: ego does not stop");
            }

            break;
        }
        default:
            Fail($"unknown command {w[0]}");
            break;
    }

    Console.WriteLine($"{lineNo,4} {frame,7} {State()}  {line}");
}

Console.WriteLine(string.Join('\n', machine.ReadTextScreen()).TrimEnd('\n'));
Console.WriteLine(State());
WriteLogs();
if (heapStatsOn)
{
    Console.WriteLine("heap: room, frames there, loop heap emptied, per 1000 frames; frames walking, cycles then, frames a cycle (the slowest first)");
    foreach (var (room, (f, c, wf, wc)) in heapStats.Where(e => e.Value.Frames > 0).OrderByDescending(e => e.Value.WalkCycles > 0 ? e.Value.WalkFrames / (double)e.Value.WalkCycles : 0))
    {
        Console.WriteLine($"heap: {room,3} {f,7} {c,5} {c * 1000.0 / f,7:F1}   {wf,7} {wc,6} {(wc > 0 ? wf / (double)wc : 0),6:F2}");
    }
}
File.WriteAllBytes(shotAt, Screenshot.Take(machine.Core).ToPng());
File.WriteAllBytes("last.st", machine.Session.SaveState()); // where it ended, also after a failure
if (recorder != null)
{
    recorder.Stop();
    Console.WriteLine($"video: {recorder.Path}, {recorder.Duration}, {recorder.EncoderName}, {recorder.RepeatedPictures} pictures repeated" + (recorder.Error != null ? $", {recorder.Error.Message}" : ""));
}
if (triesPath != null && triesKnown == null)
{
    File.WriteAllLines(triesPath, triesTaken.Select(t => t.ToString()));
}
if (saveAt != null && !failed)
{
    File.WriteAllBytes(saveAt, machine.Session.SaveState());
}

return failed ? 1 : 0;

// the user RAM at a CPU address (U0..U3), whatever is paged in there now
static YATE.Core.Emulation.Debugging.TvcAddress UserRam(int at) =>
    new((ushort)(at & 0x3fff), (YATE.Core.Emulation.Debugging.TvcBank)((int)YATE.Core.Emulation.Debugging.TvcBank.U0 + ((at >> 14) & 3)));

// A floppy read is running (a ROM call, or a room's screen held until its picture is shown,
// diskscr.a80): YATE gives the drives their access times, so a room takes far longer than from
// an SD card. Frames read like that do not count for wait, until and enter (at most LoadingMax
// of them, so a read that never ends still fails): the scripts' frames are the game's.
bool Loading() => diskDir != null && (Read(symbols["ROM_PAGE"]) != 0 || modeHoldAt >= 0 && Read(modeHoldAt + 1) == 0xfd);

async Task RunGame(int frames)
{
    for (int all = 0; frames > 0 && all < frames + LoadingMax; all++)
    {
        bool loading = Loading();
        await Run(1);
        frames -= loading ? 0 : 1;
    }
}

async Task Run(int frames)
{
    for (int left = frames; left > 0; left -= 5)
    {
        await machine.RunAsync(Math.Min(5, left));
        frame += Math.Min(5, left);
        if (diskDir != null && foName >= 0)
        {
            string name = FileName();
            if (!name.StartsWith("AGI") && !name.StartsWith("SQ1"))
                lastFile = name;
        }
        if (diskDir != null && (from != null || frame >= DiskWatchFrom) && Read(diskNow) != diskIn)
        {
            await SwapDisk();
        }

        await Watch();
        if (autoOk && Read(winOpen) != 0 && !machine.Session.IsTyping)
        {
            await PressOk();
        }
    }
}

// --- the score and the message boxes, watched ---------------------------------------------------

// each room entered: has it sounds, and (with --sn) were its SN streams loaded (at any time of the stay)?
// --heapstats: per room, the frames spent in it and how often the loop heap was emptied
// (HEAP_FLUSHES): a room whose objects' loops do not fit together empties it every cycle
// and runs slowly (room 54 did: ego's walk and a door's loop took turns)
void HeapStats(int room)
{
    int at = symbols["HEAP_FLUSHES"], n = Read(at) | Read(at + 1) << 8;
    if (heapFlushes >= 0)
    {
        var (f, c, wf, wc) = heapStats.GetValueOrDefault(room);
        int d = (n - heapFlushes) & 0xffff;
        int cc = Read(symbols["CYCLE_COUNT"]) | Read(symbols["CYCLE_COUNT"] + 1) << 8;
        int cycles = (cc - heapCycles) & 0xffff;
        cycles = cycles < 0x8000 ? cycles : 0;
        bool walking = Read(Vars + 6) != 0;             // ego's direction: walking
        heapStats[room] = (f + frame - heapFrame, c + (d < 0x8000 ? d : 0),   // (a state or a saved game loaded: the counter back)
                           wf + (walking ? frame - heapFrame : 0), wc + (walking ? cycles : 0));
    }
    heapFlushes = n;
    heapCycles = Read(symbols["CYCLE_COUNT"]) | Read(symbols["CYCLE_COUNT"] + 1) << 8;
    heapFrame = frame;
}

void WatchRoom()
{
    int room = Read(roomNow);
    if (heapStatsOn)
    {
        HeapStats(room);
    }
    if (room != lastRoom)
    {
        lastRoom = room;
        roomLog.Add((frame, room, false, false, Read(symbols["PSG_TYPE"]) != 0));
    }

    if (roomLog.Count > 0)
    {
        var e = roomLog[^1];
        bool sounds = Read(symbols["ROOM_SOUNDS"]) != 0;
        bool sn = Read(symbols["PSG_BLOCK"]) != 0 || Read(symbols["PSG_BLOCK"] + 1) != 0;
        roomLog[^1] = (e.Frame, e.Room, e.Sounds || sounds, e.Sn || sn, e.Card || Read(symbols["PSG_TYPE"]) != 0);
    }
}

// the score's changes and the boxes seen; dropped past the frame a checkpoint goes back to
async Task Watch()
{
    WatchRoom();
    int score = Read(Vars + 3);
    if (lastScore < 0)
    {
        lastScore = score;
    }
    else if (score != lastScore)
    {
        string what = $"{frame,7} room {Read(Vars),3}  {score - lastScore,3:+0;-0} -> {score,3}  line {lineNo}: {script[Math.Max(lineNo, 1) - 1].Split('#')[0].Trim()}";
        scoreLog.Add((frame, what));
        Console.WriteLine("     score " + what.TrimStart());
        lastScore = score;
    }

    if (!gameRuns || Read(winOpen) == 0)
    {
        lastBox = "";
        return;
    }

    if (BoxKey() != lastBox)
    {
        await CheckBox();
    }
}

void Rewind()
{
    scoreLog.RemoveAll(e => e.Frame > frame);
    boxLog.RemoveAll(e => e.Frame > frame);
    roomLog.RemoveAll(e => e.Frame > frame);
    lastRoom = -1;
    lastScore = Read(Vars + 3);
    lastBox = "";
}

byte Ram(int address) => machine.Core.Memory.Peek(UserRam(address));

int Sym(string name, int otherwise) => symbols.TryGetValue(name, out int at) ? at : otherwise;

string BoxText()
{
    var text = new System.Text.StringBuilder();
    for (int i = 0; i < 512 && Ram(0xfc00 + i) != 0; i++)
    {
        text.Append((char)Ram(0xfc00 + i));
    }

    return text.ToString();
}

string BoxKey() => $"{Ram(symbols["WIN_R0"])},{Ram(symbols["WIN_R1"])},{Ram(symbols["BOX_C0"])},{Ram(symbols["LINE_COUNT"])}|{BoxText()}";

// the box's lines read off the video RAM: glyph cells (2 bytes a row in the 4-colour mode, ink in
// the high nibbles) matched against the font
async Task CheckBox()
{
    lastBox = BoxKey();
    if (glyphs == null)
    {
        glyphs = [];
        int first = Sym("FONT_FIRST", 32), last = Sym("FONT_LAST", 126), font = symbols["FONT_DATA"];
        for (int c = first; c <= last; c++)
        {
            ulong key = 0;
            for (int r = 0; r < 8; r++)
            {
                key = key << 8 | Ram(font + 8 * (c - first) + r);
            }

            glyphs.TryAdd(key, (char)c);
        }
    }

    string text = BoxText();
    List<string> wanted = Wrap(text, Ram(symbols["WRAP_W"])).Select(l => l.TrimEnd()).ToList();
    List<string> seen = ReadBox();
    for (int same = 0, waited = 0; !seen.SequenceEqual(wanted) && same < 10 && waited < 150; waited++)
    {
        await machine.RunAsync(1);  // (still being drawn?)
        frame++;
        List<string> now = Read(winOpen) != 0 ? ReadBox() : seen;
        same = now.SequenceEqual(seen) ? same + 1 : 0;
        seen = now;
    }

    bool ok = seen.SequenceEqual(wanted);
    boxLog.Add((frame, Read(Vars), ok, text, seen, wanted));
    if (!ok)
    {
        Console.WriteLine($"     MESSAGE DIFFERS at {frame}: \"{text.Replace("\n", "\\n")}\"");
    }
}

List<string> ReadBox()
{
    int r0 = Ram(symbols["WIN_R0"]), c0 = Ram(symbols["BOX_C0"]), width = Ram(symbols["BOX_W"]) - 2;
    var seen = new List<string>();
    for (int i = 0; i < Ram(symbols["LINE_COUNT"]); i++)
    {
        var row = new System.Text.StringBuilder();
        for (int col = c0 + 1; col < c0 + 1 + width; col++)
        {
            row.Append(Glyph((r0 + 2) * 4 + 8 * i, col));
        }

        seen.Add(row.ToString().TrimEnd());
    }

    return seen;
}

char Glyph(int line, int col)
{
    ulong key = 0;
    for (int r = 0; r < 8; r++)
    {
        int at = (line + r) * 64 + 2 * col;
        byte a = machine.Core.Memory.Peek(new YATE.Core.Emulation.Debugging.TvcAddress((ushort)at, YATE.Core.Emulation.Debugging.TvcBank.Vid0));
        byte b = machine.Core.Memory.Peek(new YATE.Core.Emulation.Debugging.TvcAddress((ushort)(at + 1), YATE.Core.Emulation.Debugging.TvcBank.Vid0));
        if (((a | b) & 0x0f) != 0)
        {
            return '#';            // not a glyph
        }

        key = key << 8 | (byte)~(a | b >> 4);   // (black on white: inverse)
    }

    return glyphs.TryGetValue(key, out char c) ? c : '#';
}

// a word wrap at width columns: a line breaks at its last space that fits, the spaces there left
// out (a word longer than the line is cut), a line feed breaks it too; at most 19 lines
// (window.a80's PRINT_LINES)
static List<string> Wrap(string text, int width)
{
    var lines = new List<string>();
    int at = 0;
    while (at < text.Length && lines.Count < 19)
    {
        int feed = text.IndexOf('\n', at), end = feed < 0 ? text.Length : feed;
        if (end - at <= width)
        {
            lines.Add(text[at..end]);
            at = end + 1;
            continue;
        }

        int space = text.LastIndexOf(' ', at + width, width + 1);   // (one just past the width: the line fits)
        if (space <= at)
        {
            lines.Add(text.Substring(at, width));
            at += width;
        }
        else
        {
            lines.Add(text[at..space]);
            for (at = space; at < text.Length && text[at] == ' '; at++)
            {
                // (the spaces at a break left out)
            }
        }
    }

    return lines;
}

void WriteLogs()
{
    File.WriteAllLines("score.log", scoreLog.Select(e => e.Text).Append($"score {Read(Vars + 3)} of {Read(Vars + 7)}"));
    var log = new List<string>();
    int n = 0;
    foreach (var box in boxLog)
    {
        log.Add($"#{++n} frame {box.Frame} room {box.Room}: {(box.Ok ? "ok" : "DIFFERS")}");
        log.AddRange(box.Seen.Select(l => "  | " + l));
        if (!box.Ok)
        {
            log.Add("  wanted:");
            log.AddRange(box.Wanted.Select(l => "  > " + l));
        }
    }

    log.Add($"{boxLog.Count} boxes, {boxLog.Count(b => !b.Ok)} differ, {boxLog.Select(b => b.Text).Distinct().Count()} different texts");
    File.WriteAllLines("messages.log", log);
    File.WriteAllLines("rooms.log", roomLog.GroupBy(e => e.Room).OrderBy(g => g.Key)
        .Select(g => $"room {g.Key,3}: {(g.Any(e => e.Sounds) ? "sounds" : "no sounds")}" +
                     (g.Any(e => e.Card) && g.Any(e => e.Sounds) ? (g.All(e => e.Sn || !e.Sounds) ? ", SN streams loaded" : ", SN streams NOT loaded") : "") +
                     $" ({g.Count()} entries; sounds in {g.Count(e => e.Sounds)}, SN loaded in {g.Count(e => e.Sn)})"));
}

// with autook: a box still up would take the next key for itself
// An arrow tap is kept (CURSOR_DOWN) until a cycle takes it: wait for that before looking
// at v6, or a press again would stop the walk the first one started
async Task ArrowTaken(int wanted)
{
    for (int f = 0; wanted != 0 && f < 150 && (machine.Session.IsTyping || Read(symbols["CURSOR_DOWN"]) != 0); f++)
    {
        await Run(1);
    }
}

async Task ClearBoxes()
{
    for (int tries = 0; autoOk && tries < 10 && Read(winOpen) != 0; tries++)
    {
        await PressOk();
    }
}

// The engine asks for the other disk (loader.a80, DISK_ASK): that image into drive A, then a key
// FO_NAME's file (FILE_OPEN's; length first), as text
string FileName() => NameAt(Read(foName) | Read(foName + 1) << 8);

// The file a disk prompt is for: restore's saved game (ui.a80: UI_RESTORE asks from RS_ASKED, in
// AGIUI where it was read to: OVL_DELTA), or else the last game file
string PromptFile()
{
    if (rsAsked >= 0 && sgName >= 0 && ovlDelta >= 0)
    {
        int delta = Read(ovlDelta) | Read(ovlDelta + 1) << 8;
        int back = (rsAsked + delta) & 0xffff;
        int sp = machine.Core.Cpu.Registers.SP;
        for (int i = 0; i < 128; i += 2)
        {
            if ((ReadCpu(sp + i) | ReadCpu(sp + i + 1) << 8) == back)
                return NameAt((sgName + delta) & 0xffff);
        }
    }

    return lastFile;
}

// A name with its length first, as text
string NameAt(int at)
{
    int n = Read(at);
    if (n == 0 || n > 12)
        return "";
    return new string(Enumerable.Range(1, n).Select(i => (char)Read(at + i)).ToArray());
}

async Task SwapDisk()
{
    if (drive2 != null)
    {
        // two drives: the engine may have gone to the other drive without a prompt (UI_FDISK)
        await machine.RunAsync(10);
        frame += 10;
        if (Read(winOpen) == 0)
        {
            diskIn = Read(diskNow);
            char letter = (char)Read(symbols["DRIVE_LETTER"]);
            Console.WriteLine($"     drive {letter}: (disk {diskIn + 1}) at {frame}, no prompt ({lastFile})");
            return;
        }
        Console.WriteLine($"     PROMPT with two drives at {frame}");
    }

    diskIn = Read(diskNow);
    diskSwaps++;
    string file = PromptFile();
    await machine.RunAsync(10);
    frame += 10;
    File.WriteAllBytes($"disk_{diskSwaps:D2}.png", Screenshot.Take(machine.Core).ToPng());
    var insert = ((IPortableTvcConfigurableExpansion)card).GetMenuItems()[0].Items!.Single(i => i.Text == "Insert Disk Image...");
    insert.InvokeWithPath!(Path.GetFullPath(Path.Combine(diskDir, $"SQ1_{diskIn + 1}.dsk")));
    Console.WriteLine($"     disk {diskIn + 1} in at {frame} (disk_{diskSwaps:D2}.png, {file})");
    machine.Session.TypeKeys([KeyboardText.ParseKey("Return", 5)]);
    await machine.RunAsync(20);
    frame += 20;
}

async Task PressOk()
{
    if (BoxKey() != lastBox)
    {
        await CheckBox();
    }

    oks++;
    File.WriteAllBytes($"ok_{oks:D3}.png", Screenshot.Take(machine.Core).ToPng());
    Console.WriteLine($"     ok {oks} at {frame} (ok_{oks:D3}.png)");
    machine.Session.TypeKeys([KeyboardText.ParseKey(okKey, 5)]);
    await machine.RunAsync(20);
    frame += 20;
}

byte Read(int address) => machine.Core.Memory.Peek(UserRam(address));   // (the RAM: in a DOS call the CPU may see a ROM)
byte ReadCpu(int address) => machine.Core.Memory.Read((ushort)address);

int Value(string name) => name switch
{
    _ when kept.ContainsKey(name) => kept[name],
    "x" => EgoX(),
    "y" => Read(Ego + 2),
    "room" => Read(Vars),
    "score" => Read(Vars + 3),
    "pc" => machine.Core.Cpu.Registers.PC,
    "control" => Read(symbols["PLAYER_CONTROL"]), // 1: the keys steer ego
    "drawn" => Read(Ego + 9) != 0 ? 1 : 0,       // ego's drawn rectangle is not empty (O_OBW)
    "seen" => (byte)(EgoX() + Read(Ego + 20) / 2 - Read(symbols["MAP_OFFSET"])) < 128 ? 1 : 0, // ego's centre on the screen (128 of 160 columns)
    "typing" => machine.Session.IsTyping ? 1 : 0, // keys still queued
    "box" => Read(winOpen) != 0 ? 1 : 0,        // a message box is open
    "text" => Read(symbols["TEXT_MODE"]) != 0 ? 1 : 0, // the text screen (help, status)
    "input" => Read(symbols["INPUT_LEN"]),       // characters typed on the input line
    "band" => Read(symbols["BAND_COUNT"]),       // text bands open (the status screen, boxes)
    "rom" => Read(symbols["ROM_PAGE"]) != 0 ? 1 : 0, // a ROM call runs (a file, the tape)
    "megacart" => megaRom != null ? 1 : 0,       // the medium
    "disk" => diskDir != null ? 1 : 0,
    "drive" => diskIn + 1,                       // the disk image in the drive (--disk)
    _ when Regex.IsMatch(name, @"^c\d+$") => ReadCpu(int.Parse(name[1..])), // a byte as the CPU sees it now
    "sp" => machine.Core.Cpu.Registers.SP,
    _ when Regex.IsMatch(name, @"^[xy]\d+$") => Read(Ego + 64 * int.Parse(name[1..]) + (name[0] == 'x' ? 1 : 2)),
    _ when Regex.IsMatch(name, @"^b\d+$") => Read(Ego + 64 * int.Parse(name[1..])), // the object's first byte (flags)
    _ when Regex.IsMatch(name, @"^m\d+$") => machine.Core.Memory.Peek(UserRam(int.Parse(name[1..]))), // a byte of the RAM
    _ when name.StartsWith('v') => Read(Vars + int.Parse(name[1..])),
    _ when name.StartsWith('f') => Read(Flags + int.Parse(name[1..]) / 8) >> (int.Parse(name[1..]) % 8) & 1,
    _ => throw new ArgumentException($"line {lineNo}: what is {name}?")
};

bool Holds(string cond)
{
    foreach (string part in Regex.Split(cond, @"\s+and\s+"))
    {
        Match m = Regex.Match(part.Trim(), @"^(\w+)\s*(<=|>=|!=|=|<|>)\s*(\w+)$");
        if (!m.Success)
        {
            throw new ArgumentException($"line {lineNo}: cannot read {part}");
        }

        int a = Value(m.Groups[1].Value), b = int.TryParse(m.Groups[3].Value, out int n) ? n : Value(m.Groups[3].Value);
        bool ok = m.Groups[2].Value switch
        {
            "=" => a == b, "!=" => a != b, "<" => a < b, ">" => a > b, "<=" => a <= b, _ => a >= b
        };
        if (!ok)
        {
            return false;
        }
    }

    return true;
}

string State() => $"room={Read(Vars)} score={Read(Vars + 3)} ego={EgoX()},{Read(Ego + 2)}";

// ego's x: while the engine draws it moved into view (EGO_IN_VIEW, a frame waited out in the
// sprite update), its own x is in EGO_X
int EgoX() => symbols.TryGetValue("EGO_SHIFT", out int sh) && Read(sh) != 0 ? Read(symbols["EGO_X"]) : Read(Ego + 1);

void Fail(string why)
{
    Console.WriteLine($"FAILED at line {lineNo}: {why}");
    foreach (string l in machine.Debugger.Log.TakeLast(40))
    {
        Console.WriteLine("     " + l);   // what watch / when logged up to here
    }
    failed = true;
}

string Option(string name)
{
    int i = Array.IndexOf(args, name);
    return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
}

sealed class Host : IExpansionHostServices
{
    public IExpansionFileSystem FileSystem { get; } = new Fs();
    public IHostJoystickInput JoystickInput { get; } = new VirtualJoystick();
    public IReadOnlyList<ExpansionSerialPortInfo> GetAvailableSerialPorts() => [];
    public IFloppyDiskImageProvider CreateReadOnlyDiskImageProvider(ExpansionSharedDiskImageKind kind) => null;
}

sealed class Fs : IExpansionFileSystem
{
    public string ConfigurationDirectory => Path.GetTempPath();
    public string UserDataDirectory => Path.GetTempPath();
    public string GetExpansionDataDirectory(string id) { var d = Path.Combine(Path.GetTempPath(), "walk-" + id); Directory.CreateDirectory(d); return d; }
    public string ResolveConfiguredPath(string p) => string.IsNullOrWhiteSpace(p) ? "" : Path.GetFullPath(p);
    public bool FileExists(string p) => File.Exists(p);
    public bool DirectoryExists(string p) => Directory.Exists(p);
    public IReadOnlyList<ExpansionFileEntry> EnumerateFiles(string p) => Directory.Exists(p) ? new DirectoryInfo(p).GetFiles().Select(i => new ExpansionFileEntry(i.Name, i.Length)).ToList() : [];
    public IReadOnlyList<ExpansionFileSystemEntry> EnumerateEntries(string p) => Directory.Exists(p) ? new DirectoryInfo(p).GetFileSystemInfos().Select(i => new ExpansionFileSystemEntry(i.Name, i.FullName, i is DirectoryInfo, i is FileInfo fi ? fi.Length : 0)).ToList() : [];
    public void CreateDirectory(string p) => Directory.CreateDirectory(p);
    public void DeleteFile(string p) => File.Delete(p);
    public void DeleteDirectory(string p) => Directory.Delete(p);
    public byte[] ReadAllBytes(string p) => File.ReadAllBytes(p);
    public void WriteAllBytes(string p, ReadOnlySpan<byte> d) => File.WriteAllBytes(p, d.ToArray());
    public Stream OpenFile(string p, FileMode m, FileAccess a, FileShare s) => new FileStream(p, m, a, s);
    public IExpansionFileWatcher WatchFile(string p, TimeSpan d, Action<ExpansionFileChangedEvent> c) => new W();
    public IExpansionFileWatcher WatchDirectory(string p, TimeSpan d, Action<ExpansionFileChangedEvent> c) => new W();
}

sealed class W : IExpansionFileWatcher { public bool IsActive => false; public void Dispose() { } }

using System.Text.RegularExpressions;
using YATE.Automation;
using YATE.Automation.Capture;
using YATE.AvaloniaExpansion;
using YATE.Core.Emulation.Files;
using YATE.Core.Platform;
using YATE.Expansion.NanoSD;

// walk FOLDER SCRIPT [--from state] [--save state] [--shot out.png]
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
//   save FILE              machine state
//   mark TEXT              print TEXT with the frame and the game's state
// COND: vN, fN (a flag, = 1 / = 0), x, y (ego), room, score, with = != < > <= >=; "and" joins conditions.
// Each command prints a line; at the end (or at a failure) the text screen, the state and a screenshot.
string folder = args[0];
string[] script = File.ReadAllLines(args[1]);
string from = Option("--from"), saveAt = Option("--save"), shotAt = Option("--shot") ?? "walk.png";

var machine = new TvcMachine();
var host = new Host();
var card = new NanoSDExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string>
{
    ["SlotIndex"] = "0", ["FilesystemFolder"] = folder, ["MenuStatus"] = "true"
}, host);
machine.Core.Expansions.SetInstalledExpansions([card]);
machine.Core.ClockStretchingEnabled = true;
machine.PowerOn();
if (from != null)
{
    machine.Session.LoadState(File.ReadAllBytes(from));
}
else
{
    await machine.RunAsync(150);
    machine.Session.TypeKeys(KeyboardText.Parse("yyyy\n"));
}

const ushort Vars = 0x0200, Flags = 0x0300, Ego = 0x0348;
string loopLabel = "";                  // the label jumped to last, and how often in a row
int loopJumps = 0;                      // (a runaway loop fails)
var symbols = File.ReadLines(Path.Combine(folder, "agi.sym"))
    .Select(l => Regex.Match(l, @"^(\w+): EQU 0x([0-9A-F]+)")).Where(m => m.Success)
    .GroupBy(m => m.Groups[1].Value).ToDictionary(g => g.Key, g => Convert.ToInt32(g.First().Groups[2].Value, 16));
int winOpen = symbols["WIN_OPEN"], roomNow = symbols["ROOM_NOW"];
bool autoOk = false;
string okKey = "Return";                // autook's key (another: a typed line stays unsent)
int oks = 0;
long frame = 0;
int lineNo = 0;
bool failed = false;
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
            await Run(int.Parse(rest));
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
            while (!Holds(cond) && waited < limit)
            {
                await Run(1);           // every frame: ego is stopped where the condition first holds
                waited += 1;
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
            while (!In() && waited < limit)
            {
                await Run(1);
                waited += 1;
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
        case "save":
            File.WriteAllBytes(rest, machine.Session.SaveState());
            break;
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
        case "checkpoint" when rest == "off":
            checkpoint = null;
            break;
        case "checkpoint":
            checkpoint = machine.Session.SaveState();
            (checkpointLine, checkpointAutoOk, checkpointFrame, attempts) = (index, autoOk, frame, 0);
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
                machine.Session.LoadState(checkpoint);
                (autoOk, frame) = (checkpointAutoOk, checkpointFrame);
                Console.WriteLine($"     require {rest}: no, try {attempts + 1} from line {checkpointLine + 1}");
                await Run(7 * attempts * attempts % 997 + attempts);   // spread out: nearby frames can roll alike
                index = checkpointLine;
                continue;
            }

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
        case "show":
            Console.WriteLine("     " + string.Join(" ", rest.Split(' ', StringSplitOptions.RemoveEmptyEntries).Select(n => $"{n}={Value(n)}")));
            break;
        case "halt":
        {
            // ego stops: its direction (v6: 1 up, 3 right, 5 down, 7 left) pressed again
            string[] arrows = ["", "Up", "Up", "Right", "Right", "Down", "Down", "Left", "Left"];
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
File.WriteAllBytes(shotAt, Screenshot.Take(machine.Core).ToPng());
File.WriteAllBytes("last.st", machine.Session.SaveState()); // where it ended, also after a failure
if (saveAt != null && !failed)
{
    File.WriteAllBytes(saveAt, machine.Session.SaveState());
}

return failed ? 1 : 0;

// the user RAM at a CPU address (U0..U3), whatever is paged in there now
static YATE.Core.Emulation.Debugging.TvcAddress UserRam(int at) =>
    new((ushort)(at & 0x3fff), (YATE.Core.Emulation.Debugging.TvcBank)((int)YATE.Core.Emulation.Debugging.TvcBank.U0 + ((at >> 14) & 3)));

async Task Run(int frames)
{
    if (!autoOk)
    {
        await machine.RunAsync(frames);
        frame += frames;
        return;
    }

    for (int left = frames; left > 0; left -= 5)
    {
        await machine.RunAsync(Math.Min(5, left));
        frame += Math.Min(5, left);
        if (Read(winOpen) != 0 && !machine.Session.IsTyping)
        {
            await PressOk();
        }
    }
}

// with autook: a box still up would take the next key for itself
// An arrow tap is kept (CURSOR_DOWN) until a cycle takes it: wait for that before looking
// at v6, or a press again would stop the walk the first one started
async Task ArrowTaken(int wanted)
{
    for (int f = 0; wanted != 0 && f < 40 && (machine.Session.IsTyping || Read(symbols["CURSOR_DOWN"]) != 0); f++)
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

async Task PressOk()
{
    oks++;
    File.WriteAllBytes($"ok_{oks:D3}.png", Screenshot.Take(machine.Core).ToPng());
    Console.WriteLine($"     ok {oks} at {frame} (ok_{oks:D3}.png)");
    machine.Session.TypeKeys([KeyboardText.ParseKey(okKey, 5)]);
    await machine.RunAsync(20);
    frame += 20;
}

byte Read(int address) => machine.Core.Memory.Read((ushort)address);

int Value(string name) => name switch
{
    _ when kept.ContainsKey(name) => kept[name],
    "x" => Read(Ego + 1),
    "y" => Read(Ego + 2),
    "room" => Read(Vars),
    "score" => Read(Vars + 3),
    "pc" => machine.Core.Cpu.Registers.PC,
    "control" => Read(symbols["PLAYER_CONTROL"]), // 1: the keys steer ego
    "typing" => machine.Session.IsTyping ? 1 : 0, // keys still queued
    _ when Regex.IsMatch(name, @"^c\d+$") => Read(int.Parse(name[1..])), // a byte as the CPU sees it now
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

string State() => $"room={Read(Vars)} score={Read(Vars + 3)} ego={Read(Ego + 1)},{Read(Ego + 2)}";

void Fail(string why)
{
    Console.WriteLine($"FAILED at line {lineNo}: {why}");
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

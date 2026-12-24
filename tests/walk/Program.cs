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
var symbols = File.ReadLines(Path.Combine(folder, "agi.sym"))
    .Select(l => Regex.Match(l, @"^(\w+): EQU 0x([0-9A-F]+)")).Where(m => m.Success)
    .GroupBy(m => m.Groups[1].Value).ToDictionary(g => g.Key, g => Convert.ToInt32(g.First().Groups[2].Value, 16));
int winOpen = symbols["WIN_OPEN"];
bool autoOk = false;
int oks = 0;
long frame = 0;
int lineNo = 0;
bool failed = false;
byte[] checkpoint = null;
int checkpointLine = 0, attempts = 0;
bool checkpointAutoOk = false;
long checkpointFrame = 0;
for (int index = 0; index < script.Length && !failed; index++)
{
    lineNo = index + 1;
    string line = script[index].Split('#')[0].Trim();
    if (line.Length == 0)
    {
        continue;
    }

    string[] w = line.Split(' ', 2);
    string rest = w.Length > 1 ? w[1].Trim() : "";
    switch (w[0])
    {
        case "wait":
            await Run(int.Parse(rest));
            break;
        case "type":
            await ClearBoxes();
            machine.Session.TypeKeys(KeyboardText.Parse(rest + "\n"));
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

            machine.Session.TypeKeys([KeyboardText.ParseKey(k[0], 5)]);
            await Run(k.Length > 1 ? int.Parse(k[1]) : 10);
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
                await Run(5);
                waited += 5;
            }

            if (!Holds(cond))
            {
                Fail($"until {cond}: not after {limit} frames");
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
        case "mark":
            break;
        case "checkpoint":
            checkpoint = machine.Session.SaveState();
            (checkpointLine, checkpointAutoOk, checkpointFrame, attempts) = (index, autoOk, frame, 0);
            break;
        case "require":
            if (!Holds(rest))
            {
                if (checkpoint == null || attempts >= 20)
                {
                    Fail($"require {rest}" + (checkpoint == null ? "" : $": not in {attempts + 1} tries"));
                    break;
                }

                // as a player would: back to the checkpoint, a little later this time
                attempts++;
                machine.Session.LoadState(checkpoint);
                (autoOk, frame) = (checkpointAutoOk, checkpointFrame);
                Console.WriteLine($"     require {rest}: no, try {attempts + 1} from line {checkpointLine + 1}");
                await Run(7 * attempts);
                index = checkpointLine;
                continue;
            }

            break;
        case "autook":
            autoOk = rest != "off";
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
            for (int tries = 0; tries < 6 && Read(Vars + 6) != 0; tries++)
            {
                machine.Session.TypeKeys([KeyboardText.ParseKey(arrows[Read(Vars + 6)], 5)]);
                await Run(20);
            }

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
    machine.Session.TypeKeys([KeyboardText.ParseKey("Return", 5)]);
    await machine.RunAsync(20);
    frame += 20;
}

byte Read(int address) => machine.Core.Memory.Read((ushort)address);

int Value(string name) => name switch
{
    "x" => Read(Ego + 1),
    "y" => Read(Ego + 2),
    "room" => Read(Vars),
    "score" => Read(Vars + 3),
    _ when Regex.IsMatch(name, @"^[xy]\d+$") => Read(Ego + 64 * int.Parse(name[1..]) + (name[0] == 'x' ? 1 : 2)),
    _ when Regex.IsMatch(name, @"^b\d+$") => Read(Ego + 64 * int.Parse(name[1..])), // the object's first byte (flags)
    _ when name.StartsWith('v') => Read(Vars + int.Parse(name[1..])),
    _ when name.StartsWith('f') => Read(Flags + int.Parse(name[1..]) / 8) >> (int.Parse(name[1..]) % 8) & 1,
    _ => throw new ArgumentException($"line {lineNo}: what is {name}?")
};

bool Holds(string cond)
{
    foreach (string part in Regex.Split(cond, @"\s+and\s+"))
    {
        Match m = Regex.Match(part.Trim(), @"^(\w+)\s*(<=|>=|!=|=|<|>)\s*(\d+)$");
        if (!m.Success)
        {
            throw new ArgumentException($"line {lineNo}: cannot read {part}");
        }

        int a = Value(m.Groups[1].Value), b = int.Parse(m.Groups[3].Value);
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

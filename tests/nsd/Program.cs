using YATE.Core.Emulation.Debugging;
using YATE.Automation.Capture;
using YATE.Core.Emulation.Files;
using YATE.Automation;
using YATE.AvaloniaExpansion;
using YATE.Core.Platform;
using YATE.Expansion.NanoSD;

// nsd FOLDER FRAMES "typed text" [shot.png] [state]
string folder = args[0];
int frames = int.Parse(args[1]);
var machine = new TvcMachine();
var host = new Host();
var exp = new NanoSDExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string>
{
    ["SlotIndex"] = Environment.GetEnvironmentVariable("NSDSLOT") ?? "0", ["FilesystemFolder"] = folder, ["MenuStatus"] = args.Length > 5 ? args[5] : "false"
}, host);
// CARD=game|magic: a sound card in slot 1 (port $20); SNLOG=file: its chip's writes, "frame byte" per line
var cards = new List<YATE.Core.Emulation.Expansions.IPortableTvcExpansion>();
var card = Environment.GetEnvironmentVariable("CARD");
if (card == "game") cards.Add(new YATE.Expansion.GameCard.GameCardExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string> { ["SlotIndex"] = Environment.GetEnvironmentVariable("CARDSLOT") ?? "1" }, host));
if (card == "magic") cards.Add(new YATE.Expansion.SoundMagic.SoundMagicExpansionPlugin().CreateRuntimeExpansion(new Dictionary<string, string> { ["SlotIndex"] = Environment.GetEnvironmentVariable("CARDSLOT") ?? "1" }, host));
int frameNow = 0;
var snLog = Environment.GetEnvironmentVariable("SNLOG") is { } snPath ? new StreamWriter(snPath) : null;
if (args.Length > 5 && (args[5] == "folder" || args[5] == "bare")) { machine.Core.Cassette.Folder = folder; machine.Core.Expansions.SetInstalledExpansions(cards); } else
machine.Core.Expansions.SetInstalledExpansions([exp, .. cards]);
if (snLog != null) machine.Core.Ports.AddPortWriter((ushort)(0x10 * (1 + int.Parse(Environment.GetEnvironmentVariable("CARDSLOT") ?? "1"))), (a, d) => snLog.WriteLine($"{frameNow} {d:X2}"));
// PORTLOG=port: its writes, "frame PC byte" per line, to stdout as P lines
if (Environment.GetEnvironmentVariable("PORTLOG") is { } plp) { var pl = Convert.ToUInt16(plp, 16); machine.Core.Ports.AddPortWriter(pl, (a, d) => { var r = machine.Core.Cpu.Registers; Console.WriteLine($"P {frameNow} {machine.Core.Diagnostics.TotalFrames} L{machine.Core.Beam.Line} {r.PC:X4} {d:X2} SP={r.SP:X4} " + string.Join(" ", Enumerable.Range(0, 8).Select(i => (machine.Core.Memory.Read((ushort)(r.SP + 2 * i)) | machine.Core.Memory.Read((ushort)(r.SP + 2 * i + 1)) << 8).ToString("X4")))); }); }
machine.Core.ClockStretchingEnabled = true;
machine.PowerOn();
await machine.RunAsync(150);
if (Environment.GetEnvironmentVariable("FROM") is { } fromState)
{
    // FROM=state: go on from a saved machine (as written by the state argument), nothing typed
    machine.Session.LoadState(File.ReadAllBytes(fromState));
}
else if (args.Length > 5 && args[5] == "folder")
{
    machine.Core.Memory.LoadProgram(PortableTvcProgramFileLoader.Load(Path.Combine(folder, "AGI.CAS")));
    machine.Session.TypeKeys(KeyboardText.Parse("RUN\n"));
}
else
machine.Session.TypeKeys(KeyboardText.Parse(args[2].Replace("\\n", "\n")));
int step = int.Parse(Environment.GetEnvironmentVariable("STEP") ?? "50");
foreach (var b in (Environment.GetEnvironmentVariable("BRK") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries))
{
    var st = await machine.RunToAsync(machine.ParseAddress(b), 3000);
    var rg = machine.Core.Cpu.Registers;
    Console.WriteLine($"{b}: {st.Reason} PC={rg.PC:X4} AF={rg.AF:X4} BC={rg.BC:X4} DE={rg.DE:X4} HL={rg.HL:X4} SP={rg.SP:X4}");
}
// PROBE=name@addr[:memaddr],...: each time addr runs, "H name frame BC=.. mem=4 bytes at memaddr"
var probes = new Dictionary<ushort, (string Name, ushort Mem)>();
foreach (var pr in (Environment.GetEnvironmentVariable("PROBE") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries))
{
    var na = pr.Split('@'); var am = na[1].Split(':');
    ushort pa = Convert.ToUInt16(am[0], 16);
    probes[pa] = (na[0], am.Length > 1 ? Convert.ToUInt16(am[1], 16) : (ushort)0);
    machine.Debugger.AddExecute(machine.ParseAddress(am[0]));
}
for (int f = 0; f < frames; f += step)
{
    if (probes.Count == 0) await machine.RunAsync(step);
    else
    {
        ulong target = machine.Core.Diagnostics.TotalFrames + (ulong)step;
        while (machine.Core.Diagnostics.TotalFrames < target)
        {
            var st = await machine.RunAsync((int)(target - machine.Core.Diagnostics.TotalFrames));
            if (st.Reason != DebugStopReason.Breakpoint) break;
            var rg = machine.Core.Cpu.Registers;
            if (probes.TryGetValue(rg.PC, out var pb))
                Console.WriteLine($"H {pb.Name} {machine.Core.Diagnostics.TotalFrames} BC={rg.BC:X4} mem=" + string.Join(" ", Enumerable.Range(0, 4).Select(i => machine.Core.Memory.Read((ushort)(pb.Mem + i)).ToString("X2"))));
            await machine.StepAsync(StepKind.Into, false, 1);
        }
    }
    frameNow = f + step;
    // JUMP=frame:room:CYCLE_LOGIC0:NEW_ROOM (hex addresses): at the next logic cycle, new.room(room);
    // several jumps: JUMPS=frame:room;frame:room... with JUMPAT=CYCLE_LOGIC0:NEW_ROOM
    string? jp = Environment.GetEnvironmentVariable("JUMP");
    if (Environment.GetEnvironmentVariable("JUMPS") is { } jl)
        jp = jl.Split(';', StringSplitOptions.RemoveEmptyEntries).Where(e => int.Parse(e.Split(':')[0]) == f + step).Select(e => e + ":" + Environment.GetEnvironmentVariable("JUMPAT")).FirstOrDefault();
    if (jp is not null && int.Parse(jp.Split(':')[0]) == f + step)
    {
        var j = jp.Split(':');
        var st = await machine.RunToAsync(machine.ParseAddress(j[2]), 200);
        var rg = machine.Core.Cpu.Registers;
        if (st.Reason == DebugStopReason.AddressReached || st.Reason == DebugStopReason.Breakpoint) { rg.A = byte.Parse(j[1]);
        rg.PC = Convert.ToUInt16(j[3], 16); }
        Console.WriteLine($"jump to room {j[1]} at {f + step}: {st.Reason}");
    }
    if (Environment.GetEnvironmentVariable("WATCH") is { } wt && f + step >= int.Parse(Environment.GetEnvironmentVariable("WFROM") ?? "0"))
        Console.WriteLine($"W {f + step}: " + string.Join(" ", wt.Split(',').Select(a => machine.Core.Memory.Read(Convert.ToUInt16(a, 16)).ToString("X2"))));
    foreach (var e in (Environment.GetEnvironmentVariable("LATE") ?? "").Split(';', StringSplitOptions.RemoveEmptyEntries))
    {
        var kv = e.Split(':', 2);
        if (int.Parse(kv[0]) == f + step) machine.Session.TypeKeys(kv[1].StartsWith("!") ? [KeyboardText.ParseKey(kv[1][1..].Split('*')[0], kv[1].Contains('*') ? int.Parse(kv[1].Split('*')[1]) : 10)] : KeyboardText.Parse(kv[1].Replace("\\n", "\n")));
    }
    foreach (var e in (Environment.GetEnvironmentVariable("POKE") ?? "").Split(';', StringSplitOptions.RemoveEmptyEntries))
    {
        var kv = e.Split(':', 2);
        if (int.Parse(kv[0]) != f + step) continue;
        foreach (var w in kv[1].Split(','))
        {
            var ab = w.Split('=');
            ushort at = Convert.ToUInt16(ab[0], 16);
            foreach (var hx in ab[1].Split(' ')) machine.Core.Memory.Write(at++, Convert.ToByte(hx, 16));
        }
    }
    if (Environment.GetEnvironmentVariable("FILL") is { } fill && int.Parse(fill.Split(':')[0]) == f + step)
        foreach (var r in fill.Split(':')[1].Split(','))
        {
            var se = r.Split('-');
            for (int at = Convert.ToInt32(se[0], 16); at <= Convert.ToInt32(se[1], 16); at++) machine.Core.Memory.Write((ushort)at, (byte)(0xA5 ^ at));
        }
    if (Environment.GetEnvironmentVariable("PROF") is { } pf && int.Parse(pf) == f + step) { machine.Debugger.Profiler.Clear(); machine.Debugger.IsProfiling = true; }
    if (Environment.GetEnvironmentVariable("RESET") is { } rs && int.Parse(rs) == f + step) machine.Reset();
    if (Environment.GetEnvironmentVariable("SHOTS") is { } sh && (f + step) % int.Parse(sh) == 0)
        File.WriteAllBytes($"shot_{f + step}.png", YATE.Automation.Capture.PngWriter.Write(machine.Core.Video.GetCompletedFrame().Int32Pixels, Screenshot.Width, Screenshot.Height)); // the last whole frame, also when a run stopped just past its end
    Console.WriteLine($"{f + step}: PC={machine.Core.Cpu.Registers.PC:X4} IFF={machine.Core.Cpu.IFF1} P2={machine.Core.Memory.Read(3):X2} irq={machine.Core.Interrupt.IsInterruptActive()} req={machine.Core.Interrupt.TotalRequests}");
}
foreach (var a in Environment.GetEnvironmentVariable("DUMP")?.Split(',', StringSplitOptions.RemoveEmptyEntries) ?? [])
{
    ushort at = Convert.ToUInt16(a, 16);
    Console.WriteLine($"{at:X4}: " + string.Join(" ", Enumerable.Range(0, 16).Select(i => machine.Core.Memory.Read((ushort)(at + i)).ToString("X2"))));
}
if (Environment.GetEnvironmentVariable("FILL") is { } fl)
    foreach (var r in fl.Split(':')[1].Split(','))
    {
        var se = r.Split('-'); int a0 = Convert.ToInt32(se[0], 16), a1 = Convert.ToInt32(se[1], 16);
        int first = -1, last = -1, n = 0;
        for (int at = a0; at <= a1; at++)
            if (machine.Core.Memory.Read((ushort)at) != (byte)(0xA5 ^ at)) { n++; if (first < 0) first = at; last = at; }
        Console.WriteLine(n == 0 ? $"{r}: intact" : $"{r}: {n} bytes changed, {first:X4}..{last:X4}");
    }
Console.WriteLine(string.Join('\n', machine.ReadTextScreen()).TrimEnd('\n'));
if (args.Length > 3) File.WriteAllBytes(args[3], Screenshot.Take(machine.Core).ToPng());
if (args.Length > 4) File.WriteAllBytes(args[4], machine.Session.SaveState());
snLog?.Dispose();
// DIS=addr:count,...: disassembly with the paging at the end
foreach (var d in (Environment.GetEnvironmentVariable("DIS") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries))
{
    var dp = d.Split(':');
    var dis = new YATE.Core.Emulation.Debugging.TvcDisassembler(machine.Core.Memory, new YATE.Core.Emulation.Debugging.SymbolTable());
    foreach (var l in dis.Disassemble(Convert.ToUInt16(dp[0], 16), dp.Length > 1 ? int.Parse(dp[1]) : 20)) Console.WriteLine("D " + l);
}

if (Environment.GetEnvironmentVariable("PROFOUT") is { } po)
{
    using var w = new StreamWriter(po);
    w.WriteLine($"total {machine.Debugger.Profiler.TotalTStates}");
    for (int a = 0; a < 0x10000; a++)
    {
        ulong t = machine.Debugger.Profiler.GetTStates(machine.Core.Memory.Locate((ushort)a));
        if (t > 0) w.WriteLine($"{a:X4} {t}");
    }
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
    public string GetExpansionDataDirectory(string id) { var d = Path.Combine(Path.GetTempPath(), "nsd-" + id); Directory.CreateDirectory(d); return d; }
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